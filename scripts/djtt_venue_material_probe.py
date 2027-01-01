#!/usr/bin/env python3
"""Decode main PSP fight-venue material dictionaries in memory.

This is a bounded import spike. Output contains format and hash evidence for the
local dumps. Pixel buffers are never exported by the probe.
"""
import argparse
import json
import math
import re
from pathlib import Path
import struct
from xml.etree import ElementTree

from djtt_animation import private_output
from djtt_assets import sha
from djtt_frontend_assets import dictionary
from djtt_narration_assets import VERSION, rw_chunks
from djtt_venue_inventory import ISO_SHA, package, summary, verified
from djtt_venue_registry import SOURCE_HASHES
from hd_assets import archive_entries, unpack_refpack
from test_evidence import digest


def one_chunk(chunks, kind):
    matches = [data for tag, data in chunks if tag == kind]
    if len(matches) != 1:
        raise ValueError(f'expected one geometry chunk of kind {kind}')
    return matches[0]


def clump_placement(children):
    """Read standard frame, geometry-list and atomic bindings around PSP mesh data."""
    frame_chunks = list(rw_chunks(one_chunk(children, 14)))
    frame_data = one_chunk(frame_chunks, 1)
    if len(frame_data) < 4:
        raise ValueError('truncated frame-list count')
    count, = struct.unpack_from('<I', frame_data)
    if len(frame_data) != 4 + 56 * count or not 1 <= count <= 4096:
        raise ValueError('invalid frame-list extent')
    frames = []
    for index, row in enumerate(struct.iter_unpack('<12fiI', frame_data[4:])):
        parent = row[12]
        if not -1 <= parent < index or not all(math.isfinite(value) for value in row[:12]):
            raise ValueError('unsupported frame parent order or non-finite transform')
        frames.append(dict(basis=[row[:3], row[3:6], row[6:9]], translation=row[9:12],
                           parent=parent, flags=row[13]))

    geometry = list(rw_chunks(one_chunk(children, 26)))
    geometry_count, = struct.unpack('<I', one_chunk(geometry, 1))
    if geometry_count != sum(kind == 15 for kind, _ in geometry):
        raise ValueError('geometry count differs from the physical geometry list')
    atomics = []
    for kind, data in children:
        if kind != 20:
            continue
        frame, mesh, flags, reserved = struct.unpack('<4I', one_chunk(list(rw_chunks(data)), 1))
        if frame >= count or mesh >= geometry_count:
            raise ValueError('atomic selects a missing frame or geometry')
        atomics.append(dict(frame=frame, geometry=mesh, flags=flags, reserved=reserved))
    atomic_count, _, _ = struct.unpack('<3I', one_chunk(children, 1))
    if atomic_count != len(atomics):
        raise ValueError('atomic count differs from the physical clump')
    return dict(frames=frames, geometry_count=geometry_count, atomics=atomics)


def geometry_sections(raw, expected):
    if len(raw) < 12:
        raise ValueError('truncated venue geometry container')
    tag, size, version = struct.unpack_from('<III', raw)
    if tag != expected or size + 12 != len(raw) or version != VERSION:
        raise ValueError('unsupported venue geometry container')
    children = list(rw_chunks(raw[12:]))
    report = dict(sections=[dict(kind=kind, **summary(data)) for kind, data in children])
    if tag == 16:
        try:
            report['placement'] = clump_placement(children)
        except (struct.error, ValueError) as ex:
            report['placement_error'] = str(ex)
    return report


def texture_report(txd):
    metadata, textures = dictionary(txd, allow_opaque_pal4=True)
    if metadata['trailing_bytes']:
        raise ValueError('unexpected bytes after venue texture dictionary')
    rows = {}
    for name, texture in textures.items():
        pixels = texture['pixels']
        rows[name] = {key: value for key, value in texture.items() if key != 'pixels'}
        rows[name].update(rgba_sha256=sha(pixels), rgba_bytes=len(pixels),
                          alpha_values=sorted(set(pixels[3::4])))
    return dict(dictionary=metadata, textures=rows)


def stage_topology(raw, geometry):
    """Validate explicit stage object references and retain opaque feature blocks."""
    if not 1 <= len(raw) <= 1024 * 1024:
        raise ValueError('stage document extent exceeds limit')
    try:
        document = ElementTree.fromstring(b'<venue>' + raw + b'</venue>')
        object_block = document.find('stageobjects')
        syntax_error = None
    except ElementTree.ParseError as ex:
        # Some original documents use engine-specific syntax outside the
        # object block. Parse an intact block and retain the full-doc failure.
        blocks = re.findall(rb'<stageobjects>.*?</stageobjects>', raw, re.S)
        if len(blocks) != 1:
            raise ValueError('cannot isolate the original stage-object block') from ex
        object_block = ElementTree.fromstring(blocks[0])
        document = None
        syntax_error = str(ex)
    if object_block is None:
        raise ValueError('stage-object block is missing')

    placements = []
    for object_record in object_block.findall('object'):
        name = object_record.findtext('name', '').strip()
        if not re.fullmatch(r'[A-Za-z0-9_]{1,48}', name) or name + '.ppd' not in geometry:
            raise ValueError(f'stage object references a missing or unsafe geometry: {name}')
        placements.append(dict(member=name + '.ppd',
                               selectors=[(row.text or '').strip() for row in object_record.findall('geometry')],
                               wall=(object_record.findtext('wall', '').strip() == 'on'),
                               transform_fields=sorted({row.tag for row in object_record.iter()
                                                        if row.tag in {'translate', 'rotate', 'morph'}})))
    report = dict(placements=placements, document_syntax_error=syntax_error)
    if document is not None:
        report.update(blocks=[row.tag for row in document],
                      environment_attacks=len(document.findall('./stageenvironment/environmentattack')),
                      camera_controls=[row.tag for row in document.findall('./camera/*')])
    return report


def probe(psp, archive, iso_manifest):
    manifest = json.loads(iso_manifest.read_text())
    if manifest['iso_sha256'] != ISO_SHA:
        raise ValueError('requires the audited DJTT ISO manifest')
    if digest(archive) != SOURCE_HASHES['assets/v2bg.viv']:
        raise ValueError('requires the audited DJFFNY venue archive')
    file_info = {row['path']: row for row in manifest['files']}
    xbox = dict(archive_entries(archive.read_bytes()))
    rows = []
    for number in range(1, 25):
        stem = f'V2BG_{number:02}A'
        path = psp / f'PSP_GAME/USRDIR/assets/venue/venue{number:02}.gz'
        donor = verified(path, psp, file_info)
        scene = package(package(donor)[stem + '.pak'])
        geometry = {member: geometry_sections(data, 11 if member.endswith('.ppb') else 16)
                    for member, data in scene.items() if member.startswith(stem) and member.endswith(('.ppb', '.ppd'))}
        donor_collision = scene[stem + '.cli']
        host_members = {}
        for suffix in ('.cli', '.o', '.xsh', '.xml', '_O.xml'):
            member = stem + suffix
            if member in xbox:
                packed = xbox[member]
                raw = unpack_refpack(packed) if int.from_bytes(packed[:2], 'big') & 0x3eff == 0x10fb else packed
                host_members[member] = summary(raw)
        rows.append(dict(package=summary(donor), stem=stem, geometry=geometry,
                         materials=texture_report(scene[stem + '.txd']),
                         topology=stage_topology(scene[stem + '.xml'], geometry),
                         donor_collision=summary(donor_collision),
                         donor_walls=summary(scene[stem + '.wcl']),
                         xbox_members=host_members,
                         collision_same_bytes=host_members.get(stem + '.cli') == summary(donor_collision)))
    return dict(schema='djtt-venue-material-probe-1', host_archive_sha256=SOURCE_HASHES['assets/v2bg.viv'], venues=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--psp', required=True, type=Path)
    parser.add_argument('--host-archive', required=True, type=Path)
    parser.add_argument('--iso-manifest', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    output = private_output(args.out)
    if any(root in output.parents or root == output for root in (args.psp.resolve(), args.host_archive.resolve().parent)):
        parser.error('write the report outside the original dump')
    report = probe(args.psp, args.host_archive, args.iso_manifest)
    with output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2, sort_keys=True)
        stream.write('\n')
    for row in report['venues']:
        print(f"{row['stem']} {len(row['materials']['textures'])} decoded textures, {len(row['geometry'])} geometry containers")


if __name__ == '__main__':
    main()
