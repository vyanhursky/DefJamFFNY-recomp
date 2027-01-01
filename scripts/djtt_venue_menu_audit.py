#!/usr/bin/env python3
"""Audit the original FFNY venue selector and the five DJTT Map destinations."""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import re
import struct

from djtt_animation import private_output
from djtt_assets import MAX_BLOB, sha
from djtt_map_presentation import map_metadata
from djtt_native_map_transition import MOVIE, ORIGINAL_APT
from djtt_native_map_transition_v2 import ORIGINAL_CONST
from djtt_story_identity import declarations
from djtt_venue_inventory import ISO_SHA, package, verified
from djtt_venue_registry import SOURCE_HASHES
from hd_assets import archive_entries, unpack_refpack

IMPORTS = {
    6: ('djtt.red_hook', 'Red Hook Tire Co.'),
    20: ('djtt.terminal_offload', 'Terminal Offload'),
    21: ('djtt.barge', 'Barge'),
    22: ('djtt.bunker', 'Bunker'),
    23: ('djtt.dead_end', 'Dead End'),
}
TWIN_DECLARATIONS = 0xF207
TWIN_DISPATCH = (0xE4F0, 0xE4FF, 0xE50B, 0xE517, 0xE523)
PIN_NAME = re.compile(r'pin([0-9]+)')


def original_twins(apt, constants):
    """Cross-check the reviewed comparison and alternate-to-primary tables."""
    rows = {}
    for offset in range(TWIN_DECLARATIONS, TWIN_DECLARATIONS + 30, 6):
        op, index, push, primary, define = struct.unpack_from('<BHBBB', apt, offset)
        if (op, push, define) != (0xA3, 0xB5, 0x3C) or index >= len(constants):
            raise ValueError('unexpected original twin declaration')
        name = constants[index]
        match = re.fullmatch(r'feid(\d+)', name.value) if name.type == 1 else None
        if match is None or (alternate := int(match[1])) in rows or alternate == primary:
            raise ValueError('invalid original alternate-to-primary venue binding')
        rows[alternate] = primary
    compared = set()
    for offset in TWIN_DISPATCH:
        opcode, alternate = struct.unpack_from('<BB', apt, offset)
        if opcode != 0xB5:
            raise ValueError('unexpected original twin option comparison')
        compared.add(alternate)
    if set(rows) != compared:
        raise ValueError('original twin tables disagree')
    return rows


def original_pins(decoder, apt, entry_offset):
    movie = decoder.parse_character(apt, entry_offset)
    characters = decoder.read_characters_list(apt, movie)
    maps = [placement['character'] for frame in movie['frames'] for kind, placement in frame
            if kind == 'PlaceObject' and placement['name'] == 'map']
    if len(maps) != 1 or characters[maps[0]]['type'] != 'Sprite':
        raise ValueError('expected one original Map sprite')
    pins = {}
    for frame in characters[maps[0]]['frames']:
        for kind, placement in frame:
            if kind != 'PlaceObject' or not (match := PIN_NAME.fullmatch(placement['name'] or '')):
                continue
            identifier = int(match[1])
            matrix = placement['matrix']
            if identifier in pins or matrix is None or not all(math.isfinite(v) for v in matrix):
                raise ValueError('invalid original Map pin placement')
            pins[identifier] = matrix[4:]
    return pins


def import_groups(source_locations, red_hook_pin):
    """Keep option keys, source IDs and Map coordinates in separate domains."""
    groups = {}
    for source_id, (key, label) in IMPORTS.items():
        location = source_locations[source_id]
        identity = (location['borough'], location['x'], location['y'])
        group = groups.setdefault(identity, dict(source_position=identity, options=[]))
        group['options'].append(dict(key=key, label=label, source_id=source_id))
        if source_id == 6:
            group['host_pin'] = dict(fe_id=24, position=red_hook_pin)
            group['options'].insert(0, dict(key='ffny.inferno', label='Red Hook Tire Co. (Inferno)', host_fe_id=24))
    for group in groups.values():
        count = len(group['options'])
        if count > 2:
            raise ValueError('original selector only has two option cards')
        group['selection'] = 'native two-card selector' if count == 2 else 'native single selection'
    return list(groups.values())


def audit(host, psp, iso_manifest):
    audit_manifest = json.loads(iso_manifest.read_text())
    if audit_manifest['iso_sha256'] != ISO_SHA:
        raise ValueError('requires the audited DJTT ISO manifest')
    files = {row['path']: row for row in audit_manifest['files']}
    maestro = psp / 'PSP_GAME/USRDIR/assets/maestro'
    common = verified(maestro / 'FE_COMMON.gz', psp, files)
    labels = verified(maestro / 'venue_id.xml', psp, files)
    positions = package(common)['venue_pos.xml']
    source_locations = map_metadata(labels, positions)

    screens = host / 'screens/screens.viv'
    if not 1 <= screens.stat().st_size <= MAX_BLOB:
        raise ValueError('invalid native screen archive extent')
    archive = screens.read_bytes()
    entries = dict(archive_entries(archive))
    inner = dict(archive_entries(unpack_refpack(entries[MOVIE])))
    apt, const = inner['chsVenue.apt'], inner['chsVenue.const']
    if (sha(apt), sha(const)) != (ORIGINAL_APT, ORIGINAL_CONST):
        raise ValueError('requires the audited original FFNY venue selector')
    # Reuse the repository's read-only APT timeline decoder.
    spec = importlib.util.spec_from_file_location('apt_dump', Path(__file__).with_name('apt-dump.py'))
    decoder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(decoder)
    entry_offset, constants = decoder.parse_const(const)
    pins = original_pins(decoder, apt, entry_offset)
    twins = original_twins(apt, constants)

    declarations_raw = (host / 'venue.xml').read_bytes()
    if sha(declarations_raw) != SOURCE_HASHES['venue.xml']:
        raise ValueError('requires the audited FFNY venue declarations')
    venue_rows = declarations(declarations_raw, 'venuelist', 'venue', ('filename', 'dispname', 'feID'))
    rows = []
    for alternate, primary in sorted(twins.items()):
        if pins[alternate] != pins[primary]:
            raise ValueError('original twin Map positions differ')
        rows.append(dict(primary=primary, alternate=alternate, position=pins[primary],
                         primary_declarations=[r for r in venue_rows if int(r['feID']) == primary],
                         alternate_declarations=[r for r in venue_rows if int(r['feID']) == alternate]))

    folded = {name.casefold() for name in entries}
    preview = [f'screens/portrait/vp{name}.big' for name in ('11l', '27r', '25', '25l', '25r')]
    return dict(schema='djtt-venue-menu-audit-1',
                host=dict(screens_sha256=sha(archive), apt_sha256=sha(apt), const_sha256=sha(const),
                          declarations_sha256=sha(declarations_raw), pins=pins, original_twins=rows,
                          preview_present={name: name in folded for name in preview}),
                donor=dict(common_sha256=sha(common), labels_sha256=sha(labels), position_sha256=sha(positions)),
                groups=import_groups(source_locations, pins[24]),
                accepted_imports=[], scope='Static original selector and authored source geography audit.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('host', 'psp', 'iso-manifest', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    output = private_output(args.out)
    if any(root.resolve() in output.parents or root.resolve() == output for root in (args.host, args.psp)):
        parser.error('write the report outside the original dump')
    report = audit(args.host, args.psp, args.iso_manifest)
    with output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
        stream.write('\n')
    print(f"{len(report['host']['original_twins'])} stock pairs, {len(report['groups'])} planned Map pins")


if __name__ == '__main__':
    main()
