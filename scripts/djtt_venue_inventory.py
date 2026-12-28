#!/usr/bin/env python3
"""Join audited DJTT fight-stage usage to venue packages and DJFFNY resources.

Writes only a private metadata report. File names, tags and shared hashes are
evidence for the conversion investigation, never scene-acceptance criteria.
"""
import argparse
from collections import Counter, defaultdict
from io import BytesIO
import json
from pathlib import Path
import re
import struct

from djtt_animation import private_output
from djtt_assets import MAX_BLOB, inflate, pak_entries, sha
from djtt_hub_venue_policy import source_exclusions
from djtt_native_map_projection import ARENAS, PINS
from djtt_story import STAGE_BYTES, STAGE_OFFSET, event_sequence
from djtt_story_conditions import condition_table, i8, i16, i32, venue_groups
from djtt_story_identity import declarations, venue_identities
from hd_assets import archive_entries, unpack_refpack

ISO_SHA = '46b5ad696561da4007d80aca34e3df1d533fe7000ce5ada976368e891f2788a8'
FIELDS = ('filename', 'dispname', 'ID', 'feID', 'coreID', 'checkID',
          'sounds', 'crowd', 'crowd2', 'ambient', 'ambient2')
FEATURE_TAGS = re.compile(rb'<([A-Za-z][A-Za-z0-9_]*)\b[^<>]*>')
STEM = re.compile(r'V2BG_(\d\d)A')


def verified(path, root, manifest):
    relative = path.relative_to(root).as_posix()
    expected = manifest.get(relative)
    if expected is None or path.stat().st_size != expected['size']:
        raise ValueError(f'PSP file extent differs from ISO inventory: {relative}')
    raw = path.read_bytes()
    if sha(raw) != expected['sha256']:
        raise ValueError(f'PSP extract differs from ISO inventory: {relative}')
    return raw


def package(blob):
    if len(blob) > MAX_BLOB:
        raise ValueError('venue package exceeds the input limit')
    data = inflate(blob)
    entries = list(pak_entries(data))
    names = [name.casefold() for name, _, _ in entries]
    if len(names) != len(set(names)) or any(':' in name for name in names):
        raise ValueError('unsafe or case-ambiguous venue package member')
    extents = sorted((offset, offset + size) for _, offset, size in entries if size)
    if any(left[1] > right[0] for left, right in zip(extents, extents[1:])):
        raise ValueError('overlapping venue package members')
    return {name: data[offset:offset + size] for name, offset, size in entries}


def summary(raw):
    return dict(size=len(raw), sha256=sha(raw), magic=raw[:4].hex())


def feature_tags(raw):
    return dict(sorted(Counter(tag.decode('ascii').lower() for tag in FEATURE_TAGS.findall(raw)).items()))


def donor_package(raw, stem):
    members = package(raw)
    scene = members.get(stem + '.pak')
    if scene is None:
        raise ValueError(f'expected scene {stem} in venue package')
    stage = package(scene)
    effects = members.get(stem + '_prt.pak')
    flyin = members.get('NIS_VI_' + stem.removeprefix('V2BG_') + '.pak')
    return dict(**summary(raw), members={name: summary(payload) for name, payload in members.items()},
                scene={name: summary(payload) for name, payload in stage.items()},
                stage_tags={name: feature_tags(payload) for name, payload in stage.items()
                            if name.lower() == stem.lower() + '.xml'},
                particle_members={name: summary(payload) for name, payload in package(effects).items()} if effects else {},
                flyin_members={name: summary(payload) for name, payload in package(flyin).items()} if flyin else {})


def comparable_label(label):
    label = re.sub(r'^\d+[A-Z]\s+', '', label)
    label = re.sub(r'\s*\([^()]*\)\s*$', '', label)
    return re.sub(r'^the\s+', '', label.strip().casefold())


def compact_mapping(xbe):
    address = 0x2DD978
    base, count, table = struct.unpack_from('<I20xII', xbe, 0x104)
    table -= base
    if table < 0 or table + count * 56 > len(xbe):
        raise ValueError('invalid XBE section directory')
    for index in range(count):
        virtual, _, offset, length = struct.unpack_from('<4I', xbe, table + index * 56 + 4)
        delta = address - virtual
        if 0 <= delta and delta + 104 <= length and offset + length <= len(xbe):
            return dict(struct.iter_unpack('<II', xbe[offset + delta:offset + delta + 104]))
    raise ValueError('13-entry compact venue table not file-backed')


def stage_usage(assets, read, excluded):
    story = assets / 'maestro/arisedata'
    groups = venue_groups(read(assets / 'maestro/venue_id.xml'))
    destinations = defaultdict(set)
    selections = []
    for area in range(5):
        rows = condition_table(read(story / f'evt{area}.bin'))
        for row in rows:
            target, direct, group = i16(row, 66), i8(row, 64), i8(row, 65)
            automatic = i32(row, 60) != 0
            if direct >= 0:
                candidates = [direct]
            elif group >= 0:
                entry = groups[group]
                candidates = [venue for index, (venue, base) in enumerate(entry.members)
                              if index != entry.shop_index and base == 1 and (automatic or venue not in excluded)]
            else:
                candidates = []
            destinations[target].update(candidates)
            selections.append(dict(area=area, sequence=target, automatic=automatic, destinations=candidates))
    usage = defaultdict(list)
    unresolved = []
    sequence_paths = sorted(story.glob('se[0-9][0-9][0-9][0-9].bin'))
    if len(sequence_paths) != 1270:
        raise ValueError('expected 1,270 audited SE records')
    for file in sequence_paths:
        raw = read(file)
        sequence = int(file.stem[2:])
        count = event_sequence(raw)['declared_stage_count']
        for stage in range(count):
            at = STAGE_OFFSET + STAGE_BYTES * stage
            if i32(raw, at) != 1:
                continue
            authored = i8(raw, at + 16)
            candidate_ids = [authored] if authored >= 0 else sorted(destinations[sequence])
            record = dict(sequence=sequence, stage=stage, stage_count=count, authored_venue=authored,
                          setup=[i8(raw, at + off) for off in (13, 24, 25)])
            if authored < 0 and (stage != 0 or not candidate_ids):
                unresolved.append(record)
                continue
            for venue in candidate_ids:
                usage[venue].append(record)
    return usage, unresolved, selections


def inventory(psp, host, iso_manifest, active_path=None):
    from elftools.elf.elffile import ELFFile

    audit = json.loads(iso_manifest.read_text())
    if audit['iso_sha256'] != ISO_SHA:
        raise ValueError('requires the audited DJTT ISO manifest')
    source = {row['path']: row for row in audit['files']}
    consumed = {}

    def read(path):
        raw = verified(path, psp, source)
        consumed[path.relative_to(psp).as_posix()] = source[path.relative_to(psp).as_posix()]
        return raw

    boot = psp / 'PSP_GAME/SYSDIR/BOOT.BIN'
    assets = psp / 'PSP_GAME/USRDIR/assets'
    program = [s for s in ELFFile(BytesIO(read(boot))).iter_segments() if s['p_type'] == 'PT_LOAD']
    mapping = struct.unpack_from('<29i', program[0].data(), 0x2CC9D4)
    excluded, proof = source_exclusions(boot)
    donor = declarations(read(assets / 'venue.xml'), 'venuelist', 'venue', FIELDS)
    host_blobs = {name: (host / name).read_bytes() for name in ('default.xbe', 'venue.xml', 'assets/v2bg.viv')}
    expected = json.loads((Path(__file__).resolve().parents[1] / 'config/dump-manifest.json').read_text())['xbe']
    if sha(host_blobs['default.xbe']) != expected['sha256']:
        raise ValueError('requires the supported DJFFNY XBE')
    xbox = declarations(host_blobs['venue.xml'], 'venuelist', 'venue', FIELDS)
    identities = venue_identities(donor, xbox, mapping)
    compact = compact_mapping(host_blobs['default.xbe'])
    archives = dict(archive_entries(host_blobs['assets/v2bg.viv']))
    usage, unresolved, selections = stage_usage(assets, read, excluded)
    active = None
    active_offers = defaultdict(list)
    if active_path:
        raw = active_path.read_bytes()
        snapshot = json.loads(raw)
        if snapshot.get('source_unchanged') is not True:
            raise ValueError('active reference did not preserve the protected source')
        active = dict(sha256=sha(raw), source=snapshot)
        for offer in snapshot['offers']:
            active_offers[offer['venue']].append(offer)

    venue_files = sorted((assets / 'venue').glob('*.gz'))
    expected_packages = {name for name in source if name.startswith('PSP_GAME/USRDIR/assets/venue/')}
    if {p.relative_to(psp).as_posix() for p in venue_files} != expected_packages:
        raise ValueError('PSP venue directory membership differs from ISO inventory')
    packages = {p.stem.casefold(): read(p) for p in venue_files}
    reports = []
    for identity in identities:
        i = identity.donor_id
        stem = identity.filename
        donor_row = donor[identity.donor_descriptor]
        target = next((row for row in xbox if row['filename'] == stem), None)
        label = comparable_label(donor_row['dispname'])
        name_candidates = [
            dict(declaration=row, compact_via_startgame=compact.get(int(row['feID']), 0))
            for row in xbox if comparable_label(row['dispname']) == label
        ]
        marker = STEM.fullmatch(stem)
        package_name = 'venue' + marker[1] if marker and i < 24 else stem.casefold()
        raw = packages[package_name]
        donor_report = donor_package(raw, stem) if i < 24 else dict(**summary(raw), members={n: summary(b) for n, b in package(raw).items()})
        donor_report['relative_path'] = f'PSP_GAME/USRDIR/assets/venue/{package_name}.gz'

        host_files = {}
        for member, packed in archives.items():
            if not member.casefold().startswith((stem.casefold(), stem.replace('_', '').casefold())):
                continue
            raw = unpack_refpack(packed) if int.from_bytes(packed[:2], 'big') & 0x3eff == 0x10fb else packed
            host_files[member] = dict(**summary(raw), **({'tags': feature_tags(raw)} if member.endswith('.xml') else {}))
        # Native replay demonstrates the physical scene; donor equivalence
        # remains a separate claim. Positive import cases are tracked explicitly.
        if i >= 24:
            disposition = 'shop/viewer'
        elif i == 6:
            disposition = 'shared-stem variant required'
        elif i == 0:
            disposition = 'shared-stem variant candidate'
        elif target is None:
            disposition = 'new geometry candidate'
        elif comparable_label(target['dispname']) != label:
            disposition = 'shared stem points to a different named host declaration'
        else:
            disposition = 'stock correspondence, equivalence open'
        native = ARENAS.get(identity.host_frontend_id)
        uses = usage[i]
        reports.append(dict(source_id=i, psp_descriptor_index=identity.donor_descriptor, donor=donor_row,
                            psp_package=donor_report, stage_uses=uses, disposition=disposition,
                            measured_offers=active_offers[i],
                            host=dict(declaration=target, files=host_files, name_candidates=name_candidates,
                                      compact_via_startgame=compact.get(identity.host_frontend_id, 0) if target else None),
                            projected_map_pin=PINS[i] if i < len(PINS) else None,
                            current_plan=dict(fe_id=identity.host_frontend_id if native else 6,
                                              match_type=(native or ARENAS[6])[1], temporary=native is None)
                            if i < 24 else None))
    return dict(schema='djtt-venue-inventory-1', iso_sha256=ISO_SHA,
                psp_inputs=[consumed[name] for name in sorted(consumed)],
                host_inputs={name: summary(raw) for name, raw in host_blobs.items()},
                host_compact_mapping=compact, source_venue_exclusions=proof,
                venue_packages={name + '.gz': summary(raw) for name, raw in packages.items()},
                selection_rows=selections, unresolved_stages=unresolved, venues=reports, active_reference=active)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--psp', type=Path, required=True, help='root containing PSP_GAME')
    parser.add_argument('--host', type=Path, required=True, help='verified extracted DJFFNY dump')
    parser.add_argument('--iso-manifest', type=Path, required=True)
    parser.add_argument('--active-reference', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    output = private_output(args.out)
    if any(root in output.parents or root == output for root in (args.psp.resolve(), args.host.resolve())):
        parser.error('write the report outside the original dump')
    report = inventory(args.psp, args.host, args.iso_manifest, args.active_reference)
    with output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2, sort_keys=True)
        stream.write('\n')
    print(f"{len(report['venues'])} declared venues, {len(report['unresolved_stages'])} unresolved stage rows: {output}")


if __name__ == '__main__':
    main()
