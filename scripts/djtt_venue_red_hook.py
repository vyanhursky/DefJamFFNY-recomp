#!/usr/bin/env python3
"""Read the audited Red Hook render and collision inputs for native import."""
import argparse
from collections import Counter
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
import struct

from djtt_animation import private_output
from djtt_frontend_assets import dictionary
from djtt_narration_assets import rw_chunks
from djtt_venue_inventory import ISO_SHA, package, summary, verified
from djtt_venue_material_probe import clump_placement, one_chunk, stage_topology
from djtt_venue_mesh_batches import VENUES, psp_batches
from djtt_venue_registry import SOURCE_HASHES
from hd_assets import archive_entries, morton_offset, shpx_images, unpack_refpack
from test_evidence import digest


@dataclass(frozen=True)
class Material:
    rgba: tuple
    surface: tuple
    texture: str | None
    sampler: int | None


@dataclass(frozen=True)
class Vertex:
    uv: tuple
    rgba: tuple
    position: tuple
    normal: tuple | None


@dataclass(frozen=True)
class Strip:
    material: Material
    vertices: tuple

    def triangles(self):
        for end in range(2, len(self.vertices)):
            a, b = (end - 1, end - 2) if end % 2 else (end - 2, end - 1)
            triangle = a, b, end
            if len({self.vertices[index].position for index in triangle}) == 3:
                yield triangle


def terminated_name(data):
    name, separator, fill = data.partition(b'\0')
    if not separator or any(fill) or not re.fullmatch(rb'[A-Za-z0-9_]{1,31}', name):
        raise ValueError('unsupported PSP material texture name')
    return name.decode('ascii')


def materials(data):
    children = list(rw_chunks(data))
    table = one_chunk(children, 1)
    records = [chunk for kind, chunk in children if kind == 7]
    if not records or table != struct.pack('<I', len(records)) + b'\xff' * (4 * len(records)):
        raise ValueError('unsupported PSP material references')
    decoded = []
    for record in records:
        children = list(rw_chunks(record))
        flags, rgba, _, textured, *surface = struct.unpack('<4I3f', one_chunk(children, 1))
        textures = [child for kind, child in children if kind == 6]
        if flags or textured not in (0, 1) or textured != len(textures) or not all(map(math.isfinite, surface)):
            raise ValueError('unsupported PSP material flags, texture assignment or surface values')
        name = sampler = None
        if textured:
            texture = list(rw_chunks(textures[0]))
            sampler, = struct.unpack('<I', one_chunk(texture, 1))
            strings = [value for kind, value in texture if kind == 2]
            if len(strings) != 2 or not strings[1] or any(strings[1]):
                raise ValueError('unsupported PSP material texture mask')
            name = terminated_name(strings[0])
        decoded.append(Material(tuple(rgba.to_bytes(4, 'little')), tuple(surface), name, sampler))
    return decoded


def native_strips(data, batches, material_table, *, world):
    """Decode only the two unindexed float strip layouts verified in Red Hook."""
    header_size = 24
    descriptor = struct.Struct('<8I')
    raw_vertex = struct.Struct('<2fI6f' if world else '<2fI3f')
    count = len(batches)
    minimum_offset = header_size + descriptor.size * count
    if not count or len(data) < minimum_offset:
        raise ValueError('truncated PSP vertex descriptor table')
    platform, length, packed_count = struct.unpack_from('<3I', data)
    limit = length + 4
    if platform != 10 or packed_count >> 16 != count or not minimum_offset <= limit <= len(data) <= limit + 3:
        raise ValueError('invalid PSP native vertex header')

    vertex_type = 0x1FF if world else 0x19F
    previous_end = minimum_offset
    strips = []
    for index, batch in enumerate(batches):
        primitive, layout, size, indices, offset, *_ = descriptor.unpack_from(data, header_size + index * descriptor.size)
        if (primitive, layout, size, indices) != (4, vertex_type, batch['index_count'], 0xFFFFFFFF):
            raise ValueError('PSP strip descriptor differs from the reviewed batch layout')
        start = offset + 4
        end = start + size * raw_vertex.size
        if start % 4 or not previous_end <= start <= end <= limit:
            raise ValueError('invalid PSP strip extent or alignment')
        previous_end = end
        vertices = []
        for u, v, rgba, *vectors in raw_vertex.iter_unpack(data[start:end]):
            if not all(map(math.isfinite, (u, v, *vectors))):
                raise ValueError('non-finite PSP vertex')
            vertices.append(Vertex((u, v), tuple(rgba.to_bytes(4, 'little')), tuple(vectors[-3:]),
                                   tuple(vectors[:3]) if world else None))
        strips.append(Strip(material_table[batch['material_slot']], tuple(vertices)))
    return strips


def geometry(parts, material_table, *, world):
    extensions = list(rw_chunks(one_chunk(parts, 3)))
    batches = psp_batches(one_chunk(extensions, 0x50E), len(material_table))['batches']
    native = list(rw_chunks(one_chunk(extensions, 0x510)))
    if len(native) != 1:
        raise ValueError('unexpected PSP native strip stream')
    if not world and one_chunk(extensions, 0x511) != struct.pack('<I', 0x10003073):
        raise ValueError('unsupported clump pipeline')
    return native_strips(one_chunk(native, 1), batches, material_table, world=world)


def container(data, kind):
    roots = list(rw_chunks(data))
    if len(roots) != 1:
        raise ValueError('expected a single PSP geometry container')
    return list(rw_chunks(one_chunk(roots, kind)))


def read_world(data):
    children = container(data, 11)
    table = materials(one_chunk(children, 8))
    roots = [(kind, payload) for kind, payload in children if kind in (9, 10)]
    if len(roots) != 1 or [kind for kind, _ in children if kind not in (9, 10)] != [1, 8, 3]:
        raise ValueError('unsupported PSP world sector envelope')

    def sector(kind, data, depth):
        parts = list(rw_chunks(data))
        if kind == 9:
            if [tag for tag, _ in parts] != [1, 3] or len(parts[0][1]) != 44:
                raise ValueError('unexpected PSP atomic sector layout')
            extensions = list(rw_chunks(parts[1][1]))
            if extensions == [(0x50E, bytes(12))]:
                if parts[0][1][4:12] != bytes(8):
                    raise ValueError('empty PSP sector declares render geometry')
                return []
            return geometry(parts, table, world=True)
        if (depth >= 32 or len(parts) != 3 or parts[0][0] != 1 or len(parts[0][1]) != 24
                or any(tag not in (9, 10) for tag, _ in parts[1:])):
            raise ValueError('unexpected PSP plane sector layout')
        axis, split, left_atomic, right_atomic, left_edge, right_edge = struct.unpack('<IfIIff', parts[0][1])
        if (axis not in (0, 4, 8) or not all(map(math.isfinite, (split, left_edge, right_edge)))
                or (left_atomic, right_atomic) != tuple(int(tag == 9) for tag, _ in parts[1:])):
            raise ValueError('PSP plane sector children disagree with split metadata')
        return [strip for tag, payload in parts[1:] for strip in sector(tag, payload, depth + 1)]

    result = sector(*roots[0], 0)
    if not result:
        raise ValueError('PSP world has no render geometry')
    return result


def read_clump(data):
    children = container(data, 16)
    placement = clump_placement(children)
    meshes = []
    for kind, data in rw_chunks(one_chunk(children, 26)):
        if kind == 15:
            parts = list(rw_chunks(data))
            meshes.append(geometry(parts, materials(one_chunk(parts, 8)), world=False))
    return placement, meshes


@dataclass(frozen=True)
class CollisionFace:
    flags: int
    corners: tuple
    tail: tuple
    group: int


def collision(data):
    """Decode the envelopes for the interaction and world collision tables."""
    group_layouts = {b'CLLI': struct.Struct('<12I'), b'CMCL': struct.Struct('<5I')}
    layout = group_layouts.get(data[:4])
    if len(data) < 12 or layout is None:
        raise ValueError('expected a CLLI or CMCL stream')
    groups, = struct.unpack_from('<I', data, 4)
    group_table_end = 8 + layout.size * groups
    if not groups or group_table_end + 4 > len(data):
        raise ValueError('invalid collision group table extent')
    face_count, = struct.unpack_from('<I', data, group_table_end)
    if not face_count or group_table_end + 4 + 72 * face_count != len(data):
        raise ValueError('invalid collision face table extent')
    group_records = list(layout.iter_unpack(data[8:group_table_end]))
    faces = []
    for flags, *payload, group in struct.iter_unpack('<I16fI', data[group_table_end + 4:]):
        if group >= groups or not all(map(math.isfinite, payload)):
            raise ValueError('invalid collision face group or coefficients')
        corners = tuple(tuple(payload[index:index + 3]) for index in range(0, 12, 3))
        faces.append(CollisionFace(flags, corners, tuple(payload[12:]), group))
    return group_records, faces


def bounds(points):
    axes = tuple(zip(*points, strict=True))
    return [[min(axis) for axis in axes], [max(axis) for axis in axes]]


def strip_report(strips):
    return dict(strips=len(strips), vertices=sum(len(strip.vertices) for strip in strips),
                triangles=sum(1 for strip in strips for _ in strip.triangles()),
                format_counts=dict(Counter('uv_rgba_xyz' if strip.vertices[0].normal is None else
                                           'uv_rgba_normal_xyz' for strip in strips)),
                texture_references=sorted({strip.material.texture for strip in strips if strip.material.texture}),
                untextured_strips=sum(strip.material.texture is None for strip in strips),
                bounds=bounds(vertex.position for strip in strips for vertex in strip.vertices))


def collision_report(data):
    groups, faces = collision(data)
    return dict(source=summary(data), groups=len(groups), faces=len(faces),
                group_face_counts=dict(Counter(face.group for face in faces)),
                face_flags=sorted({f'0x{face.flags:08x}' for face in faces}),
                bounds=bounds(corner for face in faces for corner in face.corners))


def shpx_pixel_probe(textures):
    """Exercise the native SHPX raster layout independently of EAGL attachments."""
    if not 1 <= len(textures) <= 9999:
        raise ValueError('invalid SHPX probe texture count')
    first = 16 + 8 * len(textures)
    data = bytearray(first)
    aliases = {}
    for index, (name, texture) in enumerate(sorted(textures.items())):
        width, height, rgba = texture['width'], texture['height'], texture['pixels']
        if (not 1 <= min(width, height) <= max(width, height) <= 1024 or
                width & (width - 1) or height & (height - 1) or len(rgba) != 4 * width * height):
            raise ValueError('invalid source raster extent or alignment')
        pixels = bytearray(len(rgba))
        for y in range(height):
            for x in range(width):
                source = 4 * (y * width + x)
                target = 4 * morton_offset(x, y, width, height)
                red, green, blue, alpha = rgba[source:source + 4]
                pixels[target:target + 4] = bytes((blue, green, red, alpha))
        data.extend(bytes((-len(data) - 16) % 128))
        alias = f'{index:04}'
        aliases[alias] = name
        struct.pack_into('<4sI', data, 16 + 8 * index, alias.encode('ascii'), len(data))
        data.extend(struct.pack('<IHHII', (len(pixels) + 16) << 8 | 0x7D, width, height, 0, 0x2000))
        data.extend(pixels)
    struct.pack_into('<4sII4s', data, 0, b'SHPX', len(data), len(textures), b'G359')
    return bytes(data), aliases


def check_shpx_pixels(textures):
    blob, aliases = shpx_pixel_probe(textures)
    decoded = {}
    for record, image in shpx_images(blob):
        name = aliases[record['name']]
        original = textures[name]
        if (image is None or image.size != (original['width'], original['height']) or
                image.tobytes() != original['pixels']):
            raise ValueError(f'SHPX raster round trip differs for {name}')
        decoded[record['name']] = dict(texture=name, width=image.width, height=image.height,
                                       alpha_values=sorted(set(original['pixels'][3::4])))
    if decoded.keys() != aliases.keys():
        raise ValueError('SHPX raster round trip did not decode every source texture')
    return dict(source=summary(blob), aliases=decoded)


def original_collision_probe(xbe, stock, donor):
    """Run the original Xbox CLLI fixup and floor query, with no game session."""
    from unicorn import __version__ as unicorn_version
    from unicorn.x86_const import UC_X86_REG_EAX

    from djtt_xbox_oracle import XboxOracle

    oracle = XboxOracle(xbe)
    load = 0x001ABCC0
    floor = 0x001AC360
    geometry_slot = 0x01008000
    positions = ((0., 0.), (24., -30.), (59., 59.), (61., 61.), (-61., 0.))

    def cdecl(entry, *args):
        oracle.words(oracle.sp, oracle.stop, *args)
        oracle.cpu.reg_write(oracle.esp, oracle.sp)
        oracle.cpu.emu_start(entry, oracle.stop, count=200_000)
        if oracle.cpu.reg_read(oracle.eip) != oracle.stop or oracle.cpu.reg_read(oracle.esp) != oracle.sp + 4:
            raise ValueError('original Xbox collision routine failed to return')
        return oracle.cpu.reg_read(UC_X86_REG_EAX)

    def put_fresh(address, data):
        if data[:4] != b'CLLI' or len(data) > 0x1000 - 32:
            raise ValueError('collision oracle requires a bounded serialized CLLI buffer')
        oracle.cpu.mem_write(address - 16, bytes([0xA5]) * 16 + data + bytes([0xA5]) * 16)

    def observe(address, data):
        groups, faces = collision(data)
        cdecl(load, address)
        if (bytes(oracle.cpu.mem_read(address - 16, 16)) != bytes([0xA5]) * 16 or
                bytes(oracle.cpu.mem_read(address + len(data), 16)) != bytes([0xA5]) * 16):
            raise ValueError('original Xbox CLLI fixup crossed the source extent')
        face_pointer, group_count, face_count = struct.unpack('<3I', oracle.cpu.mem_read(0x003BF1B8, 12))
        marker = bytes(oracle.cpu.mem_read(address, 4))
        actual_active = struct.unpack('<I', oracle.cpu.mem_read(0x003BF1C8, 4))[0]
        same_scene = actual_active == address
        queries = []
        if same_scene:
            expected_face_pointer = address + 12 + 48 * len(groups)
            if (marker, face_pointer, group_count, face_count) != (
                    b'CLLX', expected_face_pointer, len(groups), len(faces)):
                raise ValueError('Xbox CLLI fixup selected a different decoded extent')
            for index, face in enumerate(faces):
                expected_group = address + 8 + 48 * face.group
                (linked_group,) = struct.unpack('<I', oracle.cpu.mem_read(face_pointer + 72 * index + 68, 4))
                if linked_group != expected_group:
                    raise ValueError('Xbox CLLI fixup selected a different decoded collision group')
            for x, z in positions:
                oracle.cpu.mem_write(geometry_slot, struct.pack('<3f', x, 50., z))
                hit = cdecl(floor, geometry_slot, 0)
                face_index = None
                if hit:
                    face_index, remainder = divmod(hit - face_pointer, 72)
                    if remainder or not 0 <= face_index < len(faces):
                        raise ValueError('original floor query returned an unknown face')
                inside = abs(x) < 60 and abs(z) < 60
                if inside != (face_index is not None):
                    raise ValueError('original floor query differs from the source boundary')
                queries.append(dict(x=x, z=z, face=face_index))
        return dict(source=summary(data), original_marker=marker.decode('ascii'),
                    requested_buffer_active=same_scene, active_groups=group_count,
                    active_faces=face_count, floor_queries=queries)

    slots = (0x01001000, 0x01003000)
    sequence = []
    for index, (key, data) in enumerate((('inferno', stock), ('red_hook', donor),
                                         ('red_hook', donor), ('inferno', stock))):
        address = slots[index % 2]
        put_fresh(address, data)
        observation = observe(address, data)
        if not observation['requested_buffer_active']:
            raise ValueError('original collision loader retained a previous scene with a fresh source')
        sequence.append(dict(key=key, **observation))

    # After the last stock load, the other slot still contains a relocated donor
    # stream. Reusing it reproduces the original early fixup bypass.
    reused = observe(slots[0], donor)
    if reused['requested_buffer_active'] or reused['original_marker'] != 'CLLX':
        raise ValueError('original collision buffer reuse probe differs')
    return dict(xbe_sha256=digest(xbe), unicorn_version=unicorn_version, fresh_loads=sequence,
                relocated_buffer_reuse=reused)


def audit(psp, manifest_path, archive, original_xbe=None):
    manifest = json.loads(manifest_path.read_text())
    if manifest['iso_sha256'] != ISO_SHA or digest(archive) != SOURCE_HASHES['assets/v2bg.viv']:
        raise ValueError('requires the audited DJTT ISO and DJFFNY venue archive')
    filename, stem = VENUES['djtt.red_hook']
    files = {row['path']: row for row in manifest['files']}
    donor = verified(psp / 'PSP_GAME/USRDIR/assets/venue' / filename, psp, files)
    scene = package(package(donor)[stem + '.pak'])
    world = read_world(scene[stem + '.ppb'])
    clumps = {}
    used_textures = {strip.material.texture for strip in world}
    for member, data in scene.items():
        if member.startswith(stem) and member.endswith('.ppd'):
            placement, meshes = read_clump(data)
            strips = [strip for mesh in meshes for strip in mesh]
            used_textures.update(strip.material.texture for strip in strips)
            clumps[member] = dict(source=summary(data), meshes=len(meshes), placement=placement, **strip_report(strips))
    txd_metadata, textures = dictionary(scene[stem + '.txd'], allow_opaque_pal4=True)
    if txd_metadata['trailing_bytes'] or used_textures - (set(textures) | {None}):
        raise ValueError('PSP material texture resolution failed')
    host_scene = dict(archive_entries(archive.read_bytes()))
    host_cli = host_scene[stem + '.cli']
    host_cli = host_cli if host_cli[:4] == b'CLLI' else unpack_refpack(host_cli)
    host_textures = list(shpx_images(unpack_refpack(host_scene[stem + '.xsh'])))
    if not host_textures or any(image is None for _, image in host_textures):
        raise ValueError('could not decode the stock scene texture candidates')
    stock_rasters = {(image.size, image.tobytes()) for _, image in host_textures}
    exact_matches = sorted(name for name, texture in textures.items()
                           if ((texture['width'], texture['height']), texture['pixels']) in stock_rasters)
    report = dict(schema='djtt-red-hook-import-inputs-1', source=summary(donor),
                world=dict(source=summary(scene[stem + '.ppb']), **strip_report(world)), clumps=clumps,
                stage=stage_topology(scene[stem + '.xml'], clumps),
                textures=check_shpx_pixels(textures),
                stock_inferno_texture_comparison=dict(candidates=len(host_textures), exact_matches=exact_matches),
                psp_collision=collision_report(scene[stem + '.cli']),
                xbox_collision=collision_report(host_cli), psp_walls=collision_report(scene[stem + '.wcl']))
    if original_xbe is not None:
        report['original_collision_probe'] = original_collision_probe(original_xbe, host_cli, scene[stem + '.cli'])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('psp', 'iso-manifest', 'host-archive', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--original-xbe', type=Path, help='run the bounded original-Xbox collision probe')
    args = parser.parse_args()
    output = private_output(args.out)
    host_archive_parent = args.host_archive.resolve().parent
    source_roots = [args.psp.resolve(), host_archive_parent]
    if host_archive_parent.name == 'assets':
        source_roots.append(host_archive_parent.parent)
    if args.original_xbe is not None:
        source_roots.append(args.original_xbe.resolve().parent)
    if any(root == output or root in output.parents for root in source_roots):
        parser.error('write the report outside the original dumps')
    report = audit(args.psp, args.iso_manifest, args.host_archive, args.original_xbe)
    with output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
        stream.write('\n')
    strips = sum(row['strips'] for row in (report['world'], *report['clumps'].values()))
    print(f"Decoded {strips} original Red Hook strips and {report['psp_collision']['faces']} CLLI faces.")
    if args.original_xbe is not None:
        print('The original Xbox loader linked all four fresh collision buffers. Relocated-buffer reuse retained stock.')


if __name__ == '__main__':
    main()
