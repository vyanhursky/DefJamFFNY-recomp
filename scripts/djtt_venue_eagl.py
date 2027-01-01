"""Read and write the reviewed native venue EAGL data-only mesh layouts."""
import io
import re
import struct

from djtt_venue_red_hook import bounds

from elftools.elf.elffile import ELFFile


class ElfData:
    def __init__(self, raw):
        if len(raw) < 52 or len(raw) > 4 * 1024 * 1024 or raw[:7] != b'\x7fELF\x01\x01\x01':
            raise ValueError('expected a bounded ELF32 scene template')
        elf = ELFFile(io.BytesIO(raw))
        if (elf.header.e_type, elf.header.e_machine) != ('ET_REL', 'EM_MIPS') or elf.num_sections() != 6:
            raise ValueError('unsupported EAGL resource header')
        sections = list(elf.iter_sections())
        if [s.name for s in sections] != ['', '.data', '.shstrtab', '.strtab', '.symtab', '.rel.data']:
            raise ValueError('unexpected EAGL data-only sections')
        if any(s.header.sh_flags & 4 for s in sections):
            raise ValueError('scene resource has an executable section')
        self.sections = [{'name': s.name} for s in sections]
        self.data_index = 1
        self.data = sections[self.data_index].data()
        self.symbols = [dict(name=s.name, value=s.entry.st_value, section=s.entry.st_shndx)
                        for s in sections[4].iter_symbols()]
        self.relocs = {}
        for relocation in sections[5].iter_relocations():
            r = relocation.entry
            offset = r.r_offset
            if r.r_info_type != 2 or offset in self.relocs or r.r_info_sym >= len(self.symbols):
                raise ValueError('unexpected EAGL relocation')
            self.u(offset)
            self.relocs[offset] = self.symbols[r.r_info_sym]

    @staticmethod
    def cut(blob, at, n):
        if at < 0 or n < 0 or at + n > len(blob):
            raise ValueError('EAGL scene record extent differs')
        return blob[at:at + n]

    @staticmethod
    def string(blob, at):
        end = blob.find(b'\0', at)
        if at < 0 or end < 0:
            raise ValueError('unterminated EAGL symbol string')
        return blob[at:end].decode('ascii')

    def u(self, at):
        return struct.unpack('<I', self.cut(self.data, at, 4))[0]

    def ptr(self, at):
        row = self.relocs.get(at)
        if row is None or row['section'] != self.data_index:
            raise ValueError('EAGL pointer lacks a local data relocation')
        offset = self.u(at) + row['value']
        self.cut(self.data, offset, 1)
        return offset

    def symbol(self, prefix):
        matches = [s['value'] for s in self.symbols if s['section'] == self.data_index and s['name'].startswith(prefix)]
        if len(matches) != 1:
            raise ValueError(f'ambiguous {prefix} symbol')
        return matches[0]


def template_meshes(e):
    meshes = {}
    for symbol in e.symbols:
        match = re.fullmatch(r'__RM:::__GP_RM_.+_(\d+)', symbol['name'])
        if match:
            number = int(match[1])
            if number in meshes:
                raise ValueError('duplicate native render mesh number')
            meshes[number] = symbol['value']
    if not 1 <= len(meshes) <= 32:
        raise ValueError('unsupported render mesh table extent')

    model = e.symbol('__Model:::')
    names, group_table = e.ptr(model + 0xA0), e.ptr(model + 0xCC) + 4
    group_count = e.u(model + 0x9C)
    if not 1 <= group_count <= len(meshes):
        raise ValueError('unexpected native render group count')
    group_by_mesh = {}
    for index in range(group_count):
        label = e.string(e.data, e.ptr(names + index * 4))
        count = e.u(group_table)
        group_table += 4
        if not 1 <= count <= len(meshes):
            raise ValueError('unexpected native render group extent')
        for i in range(count):
            mesh = e.ptr(group_table + i * 4) - 0x38
            if mesh in group_by_mesh:
                raise ValueError('duplicate native render group membership')
            group_by_mesh[mesh] = label
        group_table += 4 * count
    if set(group_by_mesh) != set(meshes.values()):
        raise ValueError('unassigned render mesh')

    slots = []
    for number, mesh in sorted(meshes.items()):
        first = next((s for s in e.symbols if s['name'].startswith(f'__VB:::__GPvb_7_{number}_')), None)
        if not first:
            raise ValueError('missing reviewed position buffer symbol')
        n = e.u(first['value'] + 4) // 12
        parent = e.relocs.get(mesh + 0x1C, {}).get('name')
        candidates = [s['name'] for at, s in e.relocs.items()
                      if mesh <= at < mesh + 0xE0 and s['name'].startswith('__EAGL::TAR:::')]
        if len(candidates) != 1:
            raise ValueError('unexpected native material reference count')
        match = re.search(r'SHAPENAME=(\d{4}),1;', candidates[0])
        if not match:
            raise ValueError('invalid native texture alias')
        index_fields = []
        for at, relocation in e.relocs.items():
            if not mesh <= at < mesh + 0xE0 or relocation['name'] or relocation['section'] != e.data_index:
                continue
            pair = e.relocs.get(at + 8, {})
            if pair.get('section') != e.data_index:
                continue
            count = e.u(at + 4)
            first_word = e.ptr(at)
            if not 3 <= count <= 65535 or e.ptr(at + 8) != first_word + 32:
                continue
            if e.u(first_word) == count and not any(e.cut(e.data, first_word + 4, 28)):
                indices = e.cut(e.data, first_word + 32, 2 * count)
                if all(index < n for (index,) in struct.iter_unpack('<H', indices)):
                    index_fields.append(at)
        if len(index_fields) != 1:
            raise ValueError('ambiguous native strip index descriptor')
        slots.append(dict(rm=number, group=group_by_mesh[mesh], source_vertices=n,
                          parent=parent, index_header=index_fields[0], texture={'name': match[1]}))
    return slots


def translate_many(template, slots, shape_names, label, uid):
    # Match the stock object’s single mesh, one group and static vertex layout.
    e = ElfData(template)
    model = e.symbol('__Model:::')
    bbox = e.symbol('__BBOX:::')
    original = template_meshes(e)
    if len(original) != len(slots) or any(mesh['parent'] != 'ParentRM_TextureDim' for mesh in original):
        raise ValueError('stock render slot topology differs')
    if len(e.sections) != 6 or [s['name'] for s in e.sections] != [
            '', '.data', '.shstrtab', '.strtab', '.symtab', '.rel.data']:
        raise ValueError('unexpected data-only template sections')
    if set(mesh['texture']['name'] for mesh in original) != set(shape_names):
        raise ValueError('unsupported stock texture binding')

    data = bytearray(e.data)

    def append(blob):
        data.extend(bytes((-len(data)) % 16))
        offset = len(data)
        data.extend(blob)
        return offset

    def set_word(offset, value):
        struct.pack_into('<I', data, offset, value)

    def rebind(offset, value):
        if e.relocs.get(offset, {}).get('section') != e.data_index or e.relocs[offset]['value'] != 0:
            raise ValueError('unexpected local pointer binding')
        set_word(offset, value)

    moved_symbols = {}
    moved_relocations = {}
    stream_ids = []
    for symbol in e.symbols:
        match = re.match(r'__VB:::__GPvb_(\d+)_(\d+)_', symbol['name'])
        if match:
            stream_ids.append((int(match[2]), (int(match[1]), symbol)))
    for mesh, strip in zip(original, slots, strict=True):
        n = len(strip.vertices)
        if not 3 <= n <= 65535:
            raise ValueError('native strip exceeds the 16-bit index range')

        index_ref = mesh['index_header']
        old_index_count = e.u(index_ref + 4)
        index_payload = struct.pack('<8I', n, *[0] * 7) + struct.pack('<' + 'H' * n, *range(n))
        header = append(index_payload)
        rebind(index_ref, header)
        set_word(index_ref + 4, n)
        rebind(index_ref + 8, header + 32)
        old = e.ptr(index_ref)
        data[old:old + 32 + 2 * old_index_count] = bytes(32 + 2 * old_index_count)

        arrays = [
            b''.join(struct.pack('<3f', *v.position) for v in strip.vertices),
            b''.join(struct.pack('<2f', *v.uv) for v in strip.vertices),
            b''.join(bytes((blue, green, red, alpha))
                     for red, green, blue, alpha in (v.rgba for v in strip.vertices)),
        ]
        streams = sorted((symbol for index, symbol in stream_ids if index == mesh['rm']),
                         key=lambda row: row[0])
        for index, ((_, symbol), stream, stride) in enumerate(zip(streams, arrays, (12, 8, 4), strict=True)):
            at = symbol['value']
            old_size = e.u(at + 4)
            old_array = e.ptr(at + 16)
            old_runtime = e.ptr(at)
            bindings = [index_ref + delta + 8 * index for delta in (0x0c, 0x1c)
                        if index_ref + delta + 8 * index + 4 in e.relocs
                        and e.relocs[index_ref + delta + 8 * index + 4]['section'] == e.data_index
                        and e.ptr(index_ref + delta + 8 * index + 4) == old_array
                        and e.u(index_ref + delta + 8 * index) == mesh['source_vertices']]
            if e.u(at + 8) != stride or len(bindings) != 1 or e.ptr(old_runtime + 4) != old_array:
                raise ValueError('unsupported native render mesh stream binding')
            bindings_at, = bindings
            if old_array != at + 20:
                raise ValueError('native stream descriptor is not directly before its data')
            new_header = append(bytes(data[at:old_array]) + stream)
            pointer = new_header + 20
            # The original D3D binding subtracts 20 bytes from the relocated
            # stream pointer to get the vertex buffer descriptor.
            moved_symbols[symbol['name']] = new_header
            moved_relocations[at] = new_header
            moved_relocations[at + 16] = new_header + 16
            data[at:old_array + old_size] = bytes(20 + old_size)
            set_word(new_header + 4, len(stream))
            set_word(new_header + 16, pointer)
            for ref_at, target in e.relocs.items():
                if ref_at == at + 16:
                    continue
                if target['section'] == e.data_index and target['value'] == 0:
                    value = e.u(ref_at)
                    if value == old_array:
                        rebind(ref_at, pointer)
                    elif value == at:
                        rebind(ref_at, new_header)
            set_word(bindings_at, n)

    low, high = bounds(v.position for strip in slots for v in strip.vertices)
    struct.pack_into('<6f', data, bbox, *low, *high)
    max_abs = [max(abs(lo), abs(hi)) for lo, hi in zip(low, high, strict=True)]
    middle = [(lo + hi) / 2 for lo, hi in zip(low, high, strict=True)]
    radius = sum(((hi - lo) / 2) ** 2 for lo, hi in zip(low, high, strict=True)) ** 0.5
    struct.pack_into('<20f', data, model + 0x4c, *(v * 4 for v in max_abs), 1.0,
                     *(v * 2 for v in max_abs), 0.0, *low, 1.0, *high, 1.0, *middle, radius)
    # Both static templates name their data in the same object identity.
    symbol = next(s['name'] for s in e.symbols if s['name'].startswith('__BBOX:::'))
    model_name = symbol.partition(':::')[2]
    template_key = model_name.partition('_branch')[0]
    if len(template_key) != len(label):
        raise ValueError('object label differs from template name width')
    data = data.replace(template_key.encode('ascii'), label.encode('ascii'))
    texture_table = e.ptr(model + 0xbc)
    references = []
    while e.u(texture_table):
        if len(references) >= len(shape_names):
            raise ValueError('native model shape table exceeds texture count')
        shape_at = e.ptr(texture_table)
        original_name = e.string(e.data, shape_at)
        shape_alias = shape_names[original_name].encode('ascii')
        if len(shape_alias) != 4:
            raise ValueError('invalid shape alias')
        data[shape_at:shape_at + 4] = shape_alias
        references.append(original_name)
        texture_table += 16
    if len(references) != len(shape_names):
        raise ValueError('missing texture residency record')

    data.extend(bytes((-len(data)) % 16))

    old_shoff, = struct.unpack_from('<I', template, 32)
    section = struct.Struct('<10I')
    table = [list(section.unpack_from(template, old_shoff + index * section.size))
             for index in range(len(e.sections))]
    old_data_at, old_data_size = table[1][4:6]
    data_end = old_data_at + old_data_size
    delta = len(data) - old_data_size
    out = bytearray(template[:old_data_at] + data + template[data_end:])
    new_shoff = old_shoff + delta
    struct.pack_into('<I', out, 32, new_shoff)
    table[1][5] = len(data)
    for values in table[2:]:
        if values[4] < data_end:
            raise ValueError('unexpected overlapping template sections')
        values[4] += delta
    for index, values in enumerate(table):
        section.pack_into(out, new_shoff + index * section.size, *values)
    symtab_at, symtab_size = table[4][4:6]
    if len(e.symbols) * 16 != symtab_size:
        raise ValueError('symbol table extent changed')
    for index, symbol in enumerate(e.symbols):
        if symbol['name'] in moved_symbols:
            struct.pack_into('<I', out, symtab_at + 16 * index + 4, moved_symbols[symbol['name']])
    rel_at, rel_size = table[5][4:6]
    new_relocs = sorted((moved_relocations.get(off, off), type_info)
                        for off, type_info in struct.iter_unpack('<II', out[rel_at:rel_at + rel_size]))
    for index, record in enumerate(new_relocs):
        struct.pack_into('<II', out, rel_at + 8 * index, *record)

    strings_at, strings_size = table[3][4:6]
    strings = bytes(out[strings_at:strings_at + strings_size])
    strings = re.sub(rb'(SHAPENAME=)(\d{4})(,1;)',
                     lambda m: m[1] + shape_names[m[2].decode('ascii')].encode('ascii') + m[3], strings)
    strings = strings.replace(template_key.encode('ascii'), label.encode('ascii'))
    ids = set(re.findall(rb'UID=(\d+);', strings))
    if len(ids) != 1:
        raise ValueError('inconsistent EAGL allocation identifiers')
    old_id = next(iter(ids))
    new_id = str(uid).encode('ascii')
    if len(new_id) != len(old_id):
        raise ValueError('allocation identifier differs from template width')
    out[strings_at:strings_at + strings_size] = strings.replace(b'UID=' + old_id + b';', b'UID=' + new_id + b';')
    result = bytes(out)
    checked = ElfData(result)
    for symbol in checked.symbols:
        if symbol['name'].startswith('__VB:::'):
            at = symbol['value']
            if checked.ptr(at + 16) != at + 20:
                raise ValueError('relocated native vertex descriptor is not adjacent to stream data')
    return result


def translate(template, strip, alias, label, uid):
    mesh, = template_meshes(ElfData(template))
    return translate_many(template, [strip], {mesh['texture']['name']: alias}, label, uid)
