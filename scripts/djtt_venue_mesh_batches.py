#!/usr/bin/env python3
"""Read PSP native clump material batches for the five requested venue imports."""
import argparse
import json
from pathlib import Path
import struct

from djtt_animation import private_output
from djtt_assets import sha
from djtt_narration_assets import rw_chunks
from djtt_venue_inventory import ISO_SHA, package, summary, verified
from djtt_venue_material_probe import one_chunk

# Explicit package joins from the original descriptor table.
VENUES = {
    'djtt.red_hook': ('venue07.gz', 'V2BG_07A'),
    'djtt.terminal_offload': ('venue21.gz', 'V2BG_21A'),
    'djtt.barge': ('venue22.gz', 'V2BG_22A'),
    'djtt.bunker': ('venue23.gz', 'V2BG_23A'),
    'djtt.dead_end': ('venue24.gz', 'V2BG_24A'),
}


def psp_batches(data, material_count):
    if len(data) < 12:
        raise ValueError('truncated PSP mesh batch header')
    flags, count, total = struct.unpack_from('<III', data)
    if flags != 0x101 or count == 0 or len(data) != 12 + 8 * count:
        raise ValueError('unsupported PSP native mesh batch extent or flags')
    batches = [dict(index_count=indices, material_slot=slot)
               for indices, slot in struct.iter_unpack('<II', data[12:])]
    if (sum(batch['index_count'] for batch in batches) != total or
            any(batch['index_count'] < 3 or batch['material_slot'] >= material_count for batch in batches)):
        raise ValueError('PSP mesh batch counts or material slots disagree')
    return dict(flags=flags, total_indices=total, batches=batches)


def mesh_layout(raw):
    parts = list(rw_chunks(raw))
    materials = list(rw_chunks(one_chunk(parts, 8)))
    material_table = one_chunk(materials, 1)
    if len(material_table) < 4:
        raise ValueError('truncated PSP mesh material list')
    material_count, = struct.unpack_from('<I', material_table)
    if len(material_table) != 4 + material_count * 4:
        raise ValueError('invalid PSP mesh material list extent')

    extensions = list(rw_chunks(one_chunk(parts, 3)))
    batches = psp_batches(one_chunk(extensions, 0x50E), material_count)
    native = list(rw_chunks(one_chunk(extensions, 0x510)))
    if len(native) != 1:
        raise ValueError('unexpected PSP native mesh stream')
    vertex_format, = struct.unpack('<I', one_chunk(extensions, 0x511))
    if vertex_format != 0x10003073:
        raise ValueError('unreviewed PSP native mesh vertex format')
    native_data = one_chunk(native, 1)
    return dict(material_count=material_count, vertex_format=vertex_format,
                gpu_payload=summary(native_data), **batches)


def inventory(psp, manifest):
    audit = json.loads(manifest.read_text())
    if audit['iso_sha256'] != ISO_SHA:
        raise ValueError('requires the audited DJTT ISO manifest')
    files = {row['path']: row for row in audit['files']}
    root = psp / 'PSP_GAME/USRDIR/assets/venue'
    venues = {}
    for key, (filename, stem) in VENUES.items():
        raw = verified(root / filename, psp, files)
        scene = package(package(raw)[stem + '.pak'])
        clumps = {}
        for member, blob in scene.items():
            if member.startswith(stem) and member.endswith('.ppd'):
                root_chunks = list(rw_chunks(blob))
                if len(root_chunks) != 1:
                    raise ValueError('unexpected non-clump resource')
                clump = list(rw_chunks(one_chunk(root_chunks, 16)))
                geometries = list(rw_chunks(one_chunk(clump, 26)))
                meshes = [mesh_layout(data) for kind, data in geometries if kind == 15]
                if not meshes or len(meshes) != struct.unpack('<I', one_chunk(geometries, 1))[0]:
                    raise ValueError('physical mesh count differs from the geometry list')
                clumps[member] = meshes
        if not clumps:
            raise ValueError('no supported geometry in the requested venue')
        venues[key] = dict(package_sha256=sha(raw), stem=stem, clumps=clumps)

    return dict(schema='djtt-venue-mesh-batches-1', venues=venues,
                scope='PSP clump material bindings and index counts. GPU payloads and BSP meshes remain for conversion.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('psp', 'iso-manifest', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    output = private_output(args.out)
    if args.psp.resolve() in output.parents:
        parser.error('write the report outside the original dump')
    report = inventory(args.psp, args.iso_manifest)
    with output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
        stream.write('\n')
    for key, row in report['venues'].items():
        meshes = [mesh for clump in row['clumps'].values() for mesh in clump]
        print(f"{key} {len(meshes)} meshes, {sum(len(m['batches']) for m in meshes)} material batches")


if __name__ == '__main__':
    main()
