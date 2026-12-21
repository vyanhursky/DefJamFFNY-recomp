"""Lower supported Studio cloth batches into a fresh, aligned retail draw graph.

Only the donor supplies rendering controls. Studio supplies typed streams, palette,
strip, shape identities, rig transforms and ordered material membership.
"""
import re
import struct

from fighter_elf import Model, MAX_BYTES
from fighter_geometry import Geometry
from fighter_model_compile import require, texture_family, shape_bindings, serialize_model
from fighter_render import RenderProgram
from fighter_rig import RECORD_BYTES
from fighter_skin import Skin

CLOTH = 'emc4_cloth~DJIrradTextureEnvmap_Skin4'
SHAPE = re.compile(r'SHAPENAME=([A-Za-z0-9_]{4}),1;')


def compile_studio(source, geometry, donor, name):
    retail = Geometry(donor)
    groups = [group['name'] for group in geometry.groups]
    require(groups in ([CLOTH, 'Direction'], [CLOTH]), 'Unsupported Studio material sequence')
    templates = {group['name']: group['render_resources'] for group in retail.groups}
    require(all(k in templates for k in groups), 'Studio material absent from donor')
    rig, reference = Skin(source).skeleton, Skin(donor).skeleton
    require((rig.topology_sha256, rig.permutation) == (reference.topology_sha256, reference.permutation),
            'Studio rig differs from donor')
    require(re.fullmatch('[A-Za-z0-9_]{1,64}', name), 'Invalid Studio model identity')
    start, size = donor.sections[1][4:6]
    payload = bytearray(donor.data[start:start + size])
    pointers = dict(donor.pointers)
    symbols = [(k.replace(retail.name, name) if section else k, v, n, info, section)
               for k, v, n, info, section in donor.symbols if not k.startswith(('__RM:::', '__VB:::'))]
    require(('', 0, 0, 3, 1) in symbols, 'Unsupported Studio donor section symbol')
    section = symbols.index(('', 0, 0, 3, 1))
    root = donor.export_offset('__Model:::' + retail.name)
    bindings = {}
    aliases = {}
    source_keys = shape_bindings(source, geometry)
    for i, (_, _, imports) in enumerate(shape_bindings(donor, retail)):
        require(i < len(source_keys) and len(imports) == len(source_keys[i][2]) == 1,
                'Unsupported Studio donor texture table')
        _, key, incoming = source_keys[i]
        require(texture_family(imports[0]) == texture_family(incoming[0]),
                'Studio donor texture control mismatch')
        replacement = SHAPE.sub('SHAPENAME=' + key + ',1;', imports[0])
        aliases[imports[0]] = replacement
        bindings[key] = replacement
    symbols = [(aliases.get(k, k) if not sec else k, v, n, info, sec)
               for k, v, n, info, sec in symbols]
    draws = []
    expected = []

    def allocate(data):
        require(len(payload) + len(data) + 16 <= MAX_BYTES, 'Studio model exceeds byte budget')
        payload.extend(bytes(-len(payload) % 16))
        at = len(payload)
        payload.extend(data)
        return at

    def local(at, target):
        pointers[at] = dict(symbol='', imported=False, target=target)

    def word(at, value):
        struct.pack_into('<I', payload, at, value)

    def scalar(at, length):
        pos = geometry.scalars(at, length)
        return source.data[pos:pos + length]

    def export(key, offset):
        symbols.append((key, offset, 4, 17, 1))

    def texture(at, original, incoming):
        require(original and incoming and original['imported'] and incoming['imported'],
                'Studio texture needs a verified import')
        donor_symbol = original['symbol']
        match = SHAPE.search(incoming['symbol'])
        if texture_family(donor_symbol) != texture_family(incoming['symbol']):
            # A Studio atlas may use the retail plain TAR program even on a
            # donor with clamped textures. Only the verified plain expression
            # is synthesized here, with the donor's allocation identity.
            uid = re.match(r'__EAGL::TAR:::RUNTIME_ALLOC::UID=[0-9]+;', donor_symbol)
            require(uid and match and SHAPE.search(donor_symbol)
                    and texture_family(incoming['symbol']) ==
                    '__EAGL::TAR:::RUNTIME_ALLOC::UID=0;SHAPENAME=XXXX,1;',
                    'Studio texture state differs from donor')
            donor_symbol = uid[0] + match[0]
        if match:
            key = match[1]
            symbol = SHAPE.sub(match[0], donor_symbol)
            require(bindings.setdefault(key, symbol) == symbol, 'Studio atlas uses multiple control families')
            pointers[at] = dict(symbol=symbol, imported=True, target=None)

    def draw(index, template_index):
        old, incoming = retail.render_offsets[template_index], geometry.render_offsets[index]
        before, after = RenderProgram(donor, old), RenderProgram(source, incoming)
        require(before.sha256 == after.sha256 and donor.pointers[old + 28] == source.pointers[incoming + 28],
                'Studio draw needs a matching donor program and parent')
        mesh = geometry.meshes[index]
        require(mesh['strides'] == retail.meshes[template_index]['strides']
                and len(before.matching(2)) == len(before.matching(14)) == 1
                and [c.arguments for c in before.matching(9)] ==
                [(0, i, stride) for i, stride in enumerate(mesh['strides'])],
                'Unsupported Studio vertex or strip bindings')
        number = len(draws)
        rm = allocate(payload[old:before.parameter_end])
        for site in range(old, before.parameter_end, 4):
            if site in donor.pointers:
                pointers[rm + site - old] = donor.pointers[site]
        local(rm + 0x38, rm)
        local(rm + 0x30, allocate(f'__GP_RM_{name}_{number}'.encode() + b'\0'))
        export(f'__RM:::__GP_RM_{name}_{number}', rm)
        draws.append(rm)
        expected.append(mesh)
        for a, b in zip(before.commands, after.commands):
            if a.parameter is None or a.opcode == 1:
                continue
            dst = rm + a.parameter - old
            count = geometry.word(b.parameter)
            if a.opcode in (14, 31):
                length = count * (2 if a.opcode == 14 else 16)
                word(dst, count)
                local(dst + 4, allocate(scalar(source.local_pointer(b.parameter + 4, length), length)))
            elif a.opcode == 2:
                local(dst + 4, allocate(struct.pack('<4I', mesh['index_count'], 0, 0, 0)))
            elif a.opcode == 9:
                _, slot, stride = a.arguments
                require(count == mesh['vertex_count'], 'Studio vertex count mismatch')
                data = source.local_pointer(b.parameter + 4, count * stride)
                require(data - 20 == geometry.stream_offsets[index][slot],
                        'Studio draw must reference its own exported vertex stream')
                vb = geometry.vertex_buffer(data - 20)
                require(vb['data'] == data and vb['stride'] == stride and vb['bytes'] >= count * stride,
                        'Studio stream does not reference its typed buffer')
                raw = scalar(data, count * stride)
                header = allocate(struct.pack('<5I', 0, len(raw), stride, 1, 0) + raw)
                ref = allocate(struct.pack('<II', 1, 0))
                local(ref + 4, header + 20)
                local(header, ref)
                local(header + 16, header + 20)
                word(dst, count)
                local(dst + 4, header + 20)
                export(f'__VB:::__GPvb_{slot}_{number}_{name}', header)
            elif a.opcode == 15:
                texture(dst + 4, donor.pointers[a.parameter + 4], source.pointers.get(b.parameter + 4))
        return rm

    count = len(groups)
    names = allocate(bytes(4 * count))
    table = allocate(bytes(4 * (1 + count + sum(len(g['render_resources']) for g in geometry.groups))))
    cursor = table + 4
    for i, group in enumerate(geometry.groups):
        key = group['name']
        local(names + i * 4, allocate(key.encode() + b'\0'))
        members = group['render_resources']
        require(key != 'Direction' or len(members) == 1, 'Expected one Studio direction helper')
        word(cursor, len(members))
        cursor += 4
        for j, index in enumerate(members):
            slots = templates[key]
            require(j == 0 or len(slots) >= 2, 'Missing retail continuation draw')
            rm = draw(index, slots[min(j, 1)])
            local(cursor, rm + 0x38)
            cursor += 4
    word(root + 0x9c, count)
    local(root + 0xa0, names)
    local(root + 0xcc, table)
    local(root + 0xb4, allocate(name.encode() + b'\0'))
    # Studio's material lookup has one signed offset and a count per group,
    # followed by the terminal entry. Never copy an input lookup pointer.
    lookup = b''.join(struct.pack('<hH', count + 11 * (i - 1), 1) for i in range(count + 1))
    source_root = source.export_offset('__Model:::' + geometry.name)
    require(scalar(source.local_pointer(source_root + 0xc4, len(lookup)), len(lookup)) == lookup,
            'Studio material lookup differs from reviewed layout')
    local(root + 0xc4, allocate(lookup))
    keys = allocate(bytes(8 + 16 * len(bindings) + 4))
    local(root + 0xb8, keys)
    local(root + 0xbc, keys + 8)
    for i, (key, symbol) in enumerate(bindings.items()):
        at = keys + 8 + 16 * i
        local(at, allocate(key.encode() + b'\0'))
        word(at + 4, 1)
        pointers[at + 8] = dict(imported=True, symbol=symbol, target=None)
        word(at + 12, 1 | (1 << 16))
        if symbol not in aliases.values() and symbol not in donor.imports:
            symbols.append((symbol, 0, 0, 16, 0))
    for key, offset, length in [('__Skeleton:::root', 0, 16 + len(rig.rows) * RECORD_BYTES),
                                ('__Model:::', 12, 64)]:
        src = source.export_offset(key + (geometry.name if offset else '')) + offset
        dst = donor.export_offset(key + (retail.name if offset else '')) + offset
        payload[dst:dst + length] = scalar(src, length)
    result = serialize_model(donor, payload, pointers, symbols, section, aliases, {}, False)
    rebuilt = Geometry(result)
    require([g['name'] for g in rebuilt.groups] == groups
            and [i for g in rebuilt.groups for i in g['render_resources']] == list(range(len(draws)))
            and Skin(result).skeleton.pose_sha256 == rig.pose_sha256, 'Studio material order or pose changed')
    require(len(rebuilt.meshes) == len(expected)
            and all(dict(a, index=i) == b for i, (a, b) in enumerate(zip(expected, rebuilt.meshes)))
            and {k for _, k, _ in shape_bindings(result, rebuilt)} == set(bindings),
            'Studio geometry changed during compilation')
    return result
