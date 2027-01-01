"""Convert the audited PSP Red Hook meshes and materials to native Xbox data."""
from dataclasses import replace
import json
import re
import string
import struct
from xml.etree import ElementTree as ET

from djtt_frontend_assets import dictionary
from djtt_venue_eagl import ElfData, template_meshes, translate, translate_many
from djtt_venue_inventory import ISO_SHA, package, summary, verified
from djtt_venue_red_hook import Material, Strip, VENUES, collision, container, one_chunk, read_clump, read_world, rw_chunks
from hd_assets import archive_entries, morton_offset, shpx_images, unpack_refpack
from langpack import refpack_store

NATIVE_STEM = 'V2BG_07R'


def load_donor(psp, manifest_path, key='djtt.red_hook'):
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if manifest['iso_sha256'] != ISO_SHA:
        raise ValueError('unverified PSP source')
    files = {row['path']: row for row in manifest['files']}
    filename, stem = VENUES[key]
    raw = verified(psp / 'PSP_GAME/USRDIR/assets/venue' / filename, psp, files)
    return stem, package(package(raw)[stem + '.pak'])


def textures_with_attachments(textures, template):
    count = len(textures)
    if not 1 <= count <= 16:
        raise ValueError('native texture dictionary count differs')
    atlas = bytearray(16 + 8 * count)
    aliases = {}
    _, shape = struct.unpack_from('<4sI', template, 16)
    reference_size = struct.unpack_from('<I', template, shape)[0] >> 8
    metadata = template[shape + reference_size:]
    if len(metadata) != 176 or metadata[0] != 0x69 or metadata[80] != 0x70 or metadata[96] != 0x6f:
        raise ValueError('unexpected stock SHPX attachment sequence')
    for index, (name, record) in enumerate(sorted(textures.items())):
        width, height, rgba = record['width'], record['height'], record['pixels']
        label = (name + '.rgba').encode('ascii')
        if len(label) > 65 or len(rgba) != 4 * width * height:
            raise ValueError('native texture name or raster extent differs')
        pixels = bytearray(len(rgba))
        for y in range(height):
            for x in range(width):
                source = 4 * (y * width + x)
                target = 4 * morton_offset(x, y, width, height)
                red, green, blue, alpha = rgba[source:source + 4]
                pixels[target:target + 4] = bytes((blue, green, red, alpha))
        atlas.extend(bytes((-len(atlas) - 16) % 128))
        alias = f'{index:04}'
        aliases[name] = alias
        struct.pack_into('<4sI', atlas, 16 + 8 * index, alias.encode(), len(atlas))
        atlas.extend(struct.pack('<IHHII', (len(pixels) + 16) << 8 | 0x7D, width, height, 0, 0x2000))
        atlas.extend(pixels)
        attachments = bytearray(metadata)
        attachments[84:88] = alias.encode()
        attachments[104:169] = label.ljust(65, b' ')
        atlas.extend(attachments)
    struct.pack_into('<4sII4s', atlas, 0, b'SHPX', len(atlas), count, b'G359')
    readback = {rec['name']: img for rec, img in shpx_images(bytes(atlas))}
    for name, alias in aliases.items():
        if readback[alias] is None or readback[alias].tobytes() != textures[name]['pixels']:
            raise ValueError('native texture runtime layout differs on readback')
    return bytes(atlas), aliases


def frame_names(raw):
    parts = container(raw, 16)
    extensions = list(rw_chunks(one_chunk(parts, 14)))
    names = []
    for tag, block in extensions:
        if tag == 3:
            match = re.findall(rb'(V2BG_[A-Za-z0-9_.]+_xform)\0', block)
            if len(match) > 1:
                raise ValueError('ambiguous PSP object-frame name')
            names.append(match[0].decode('ascii') if match else '')
    return names


def place(vertex, frames, index):
    point = vertex.position
    while index != -1:
        frame = frames[index]
        point = tuple(frame['translation'][axis] + sum(
            frame['basis'][direction][axis] * point[direction] for direction in range(3)) for axis in range(3))
        index = frame['parent']
    return replace(vertex, position=point)


def default_scene_strips(donor, stem):
    for strip in read_world(donor[stem + '.ppb']):
        yield 'world', strip
    for suffix in 'CDEFGH':
        tag = stem + '_' + suffix
        raw = donor[tag + '.ppd']
        placement, meshes = read_clump(raw)
        names = frame_names(raw)
        if len(names) != len(placement['frames']):
            raise ValueError('missing named atomic frame')
        static = placement['atomics']
        if len(static) != 1:
            raise ValueError('expected one source default object mesh')
        atom = static[0]
        for strip in meshes[atom['geometry']]:
            yield tag, replace(strip, vertices=tuple(
                place(v, placement['frames'], atom['frame']) for v in strip.vertices))


def stage_render_strips(donor, stem):
    for source, strip in default_scene_strips(donor, stem):
        if (source, strip.material.texture) != (stem + '_D', 'RH_01'):
            yield source, strip, False
            continue

        # The F9 contact at the east crates is beside donor CLLI face 6.
        # Keep the low, fight-facing portion visible. The high crates and
        # scenery from the same material still need the camera fade.
        low, background = [], []
        for triangle in strip.triangles():
            vertices = tuple(strip.vertices[i] for i in triangle)
            near_face = all(37 <= x <= 43 and -0.5 <= y <= 14 and 8 <= z <= 35
                            for x, y, z in (point.position for point in vertices))
            (low if near_face else background).append(vertices)
        if (len(low), len(background)) != (64, 186):
            raise ValueError('unexpected geometry at the Red Hook east crates')

        for triangles, keep_visible in ((background, False), (low, True)):
            vertices = []
            for triangle in triangles:
                if vertices:
                    # Degenerate bridges put each triangle at even parity.
                    vertices.extend([vertices[-1]] * (1 + len(vertices) % 2))
                    vertices.append(triangle[0])
                vertices.extend(triangle)
            part = replace(strip, vertices=tuple(vertices))
            if [tuple(part.vertices[i] for i in tri) for tri in part.triangles()] != triangles:
                raise ValueError('Red Hook visibility split changed triangle winding')
            yield source, part, keep_visible


def add_ambient_fill(strip, ambient):
    # The static Xbox material only receives baked vertex colors. Add a
    # fraction of the donor ambient to the shadows, keeping the authored
    # highlights and alpha. Full ambient on top of the prelight washes it out.
    def color(vertex):
        rgb = tuple(value + round((255 - value) * channel * 0.45)
                    for value, channel in zip(vertex.rgba[:3], ambient, strict=True))
        return replace(vertex, rgba=(*rgb, vertex.rgba[3]))

    return replace(strip, vertices=tuple(map(color, strip.vertices)))


def normal_scene_postfx(template):
    effect, separator, rest = template.partition(b'\r\n\r\n')
    normal, separator2, alternate = rest.partition(b'\r\n\r\n')
    if effect.strip() != b'NumVariance 5' or not separator or not separator2:
        raise ValueError('unexpected native post-effect variance layout')
    for original in (b'ScreenTintVignetteEnable\t1 ', b'ScreenTintEnable\t1 '):
        if normal.count(original) != 1:
            raise ValueError('unexpected neutral Red Hook post-effect switch')
        normal = normal.replace(original, original[:-2] + b'0 ')
    return effect + separator + normal + separator2 + alternate


def red_hook_wall_actions(source, inferno, generic_wall):
    groups, faces = collision(source)
    stock_props, _ = collision(inferno)
    stock_walls, _ = collision(generic_wall)
    # Corresponding sides of the two stock Xbox breakable props. Wider
    # perimeter faces retain their PSP vertices. Only their actions change.
    pillars = {0x42: 0x0E, 0x43: 0x0F, 0x44: 0x10, 0x45: 0x11}
    wall_pin = 0x49  # stock Crow's Office regular wall action
    if (not set(pillars.values()) <= {row[4] for row in stock_props if row[0] == 0x100F8} or
            wall_pin not in {row[4] for row in stock_walls if row[0] == 0x10058}):
        raise ValueError('audited Xbox wall action definitions differ')

    output = bytearray(source)
    bindings = {}
    for index, group in enumerate(groups):
        active, fallback = group[4:6]
        if not active:
            continue
        flags = group[0]
        if (group[2], *group[7:9]) != (flags, active, fallback):
            raise ValueError('donor wall backup record differs')
        if active in pillars and flags == 0x100F8 and active == fallback:
            action = pillars[active]
        elif active in (0x46, 0x48, 0x49, 0x4A) and flags == 0x10058 and active == fallback:
            action = wall_pin
        elif active in (0x47, 0x4B) and flags == 0x105F8 and fallback == 0x46:
            # The two PSP-only weapon interactions have no stock Xbox event
            # binding. Use their ordinary wall fallback until they are ported.
            action = wall_pin
            flags = 0x10058
        else:
            raise ValueError(f'unmapped Red Hook collision action {active:#x}/{fallback:#x}')
        updated = list(group)
        updated[0] = updated[2] = flags
        updated[4:6] = updated[7:9] = action, action
        struct.pack_into('<12I', output, 8 + index * 48, *updated)
        bindings[index] = dict(source=active, source_fallback=fallback, native=action)
    result = bytes(output)
    if {row['source'] for row in bindings.values()} != set(range(0x42, 0x4C)) or collision(result)[1] != faces:
        raise ValueError('Red Hook collision shape or action coverage differs')
    return result, bindings


def breakable(raw, template, source_name, name, uid, aliases, ambient):
    placement, meshes = read_clump(raw)
    frame_labels = frame_names(raw)
    poses = {}
    for atom in placement['atomics']:
        frame = atom['frame']
        match = re.fullmatch(re.escape(source_name) + r'\.(base|break[1-6])_xform', frame_labels[frame])
        if not match or match[1] in poses:
            raise ValueError('unresolved original breakable stage object state')
        strips = meshes[atom['geometry']]
        poses[match[1]] = {strip.material.texture: replace(strip, vertices=tuple(
            place(vertex, placement['frames'], frame) for vertex in strip.vertices)) for strip in strips}
        if len(strips) != len(poses[match[1]]):
            raise ValueError('source breakable state has duplicate material strips')
    shape_aliases = {'0001': 'White', '0002': 'RH_02', '0005': 'RH_w'}
    slots = []
    source_mesh = template_meshes(ElfData(template))
    for mesh in source_mesh:
        tag = mesh['group']
        shape = shape_aliases[mesh['texture']['name']]
        variants = poses[tag]
        strip = variants.get(None if shape == 'White' else shape)
        if strip is None:
            if shape != 'White':
                raise ValueError('missing original textured breakable state')
            # Some PSP break states omit the stock third render slot.
            vertex = next(iter(variants.values())).vertices[0]
            strip = Strip(Material((255,) * 4, (1.,) * 3, 'White', 0x11102), (vertex,) * 3)
        slots.append(add_ambient_fill(strip, ambient))
    remapped = {stock: aliases[donor] for stock, donor in shape_aliases.items()}
    return translate_many(template, slots, remapped, name, uid), poses


def verified_stage_weapons(host, donor, doc):
    """Keep original Xbox weapon models where the complete use record agrees."""
    stock = dict(archive_entries((host / 'assets/v2wp.viv').read_bytes()))

    def records(raw):
        # The original weapon database embeds exporter comments in native syntax.
        blocks = re.findall(rb'<weapon>.*?</weapon>', re.sub(rb'<\?[^>]*>', b'', raw), re.S)
        return {row.findtext('nm'): tuple((field.tag, field.text) for field in row)
                for row in map(ET.fromstring, blocks)}

    original, native = records(donor['weapon.xml']), records(unpack_refpack(stock['weapon.xml']))
    stage = doc.find('stageweapon')
    weapon_tags = {'weakcatch', 'strongcatch', 'drop', 'pass'}
    if any(row.tag not in weapon_tags | {'life', 'time'} for row in stage):
        raise ValueError('unqualified source stage weapon entry')
    ids = {row.text.split(',')[0] for row in stage if row.tag in weapon_tags}
    placed = {row.findtext('name').split('_')[-1][1:] for row in doc.findall('./weaponposition/weapon')}
    for item in sorted(ids | placed):
        stem = 'V2WP_0' + item
        so, no = original.get(item), native.get(item)
        if (not so or no != so or
                any(stem + extension not in stock for extension in ('.o', '_S.o', '.xsh'))):
            raise ValueError(f'unqualified stock weapon binding: {item}')
    return stage, sorted(ids | placed)


def build_geometry(host, psp, manifest):
    stem, donor = load_donor(psp, manifest)
    archive = dict(archive_entries((host / 'assets/v2bg.viv').read_bytes()))
    template = unpack_refpack(archive['V2BG_04A_N.o'])
    alpha_template = unpack_refpack(archive['V2BG_06A_J.o'])
    if b'SetTransparencyMethod=EAGL::TM_ALPHA;SetAlphaBlendMode=EAGL::ABM_BLEND;' not in alpha_template:
        raise ValueError('reviewed native alpha material state differs')
    texture_template = unpack_refpack(archive['V2BG_00A.xsh'])
    doc = ET.fromstring(b'<venue>' + donor[stem + '.xml'] + b'</venue>')
    ambient_text, = [light.findtext('colour') for light in doc.findall('./stagelight/light')
                     if light.findtext('type') == 'AMBIENT']
    ambient = tuple(float(channel) for channel in ambient_text.split(','))
    if len(ambient) != 3 or not all(0 <= channel <= 1 for channel in ambient):
        raise ValueError('unexpected donor ambient channels')
    _, textures = dictionary(donor[stem + '.txd'], allow_opaque_pal4=True)
    textures['White'] = dict(width=4, height=4, pixels=bytes([255]) * 64)
    nonopaque = {name for name, record in textures.items() if any(v != 255 for v in record['pixels'][3::4])}
    if nonopaque != {'RH_m_PNC'}:
        raise ValueError('audited PSP stage material alpha coverage differs')
    xsh, aliases = textures_with_attachments(textures, texture_template)
    cli, walls = red_hook_wall_actions(donor[stem + '.cli'], unpack_refpack(archive['V2BG_07A.cli']),
                                       unpack_refpack(archive['V2BG_15A.cli']))
    files = {NATIVE_STEM + '.cli': cli, NATIVE_STEM + '.xsh': xsh}
    stage = ET.Element('stageobjects')
    report = []
    for index, (source, strip, keep_visible) in enumerate(stage_render_strips(donor, stem)):
        if not strip.material.texture:
            raise ValueError('initial static scene uses an unexpected untextured surface')
        label = NATIVE_STEM + '_' + (string.digits + string.ascii_uppercase[2:])[index]
        member = NATIVE_STEM if index == 0 else label
        uid = 5000 + index
        material_template = alpha_template if strip.material.texture in nonopaque else template
        converted = translate(material_template, add_ambient_fill(strip, ambient),
                              aliases[strip.material.texture], label, uid)
        mesh, = template_meshes(ElfData(converted))
        if mesh['source_vertices'] != len(strip.vertices) or mesh['texture']['name'] != aliases[strip.material.texture]:
            raise ValueError('native geometry readback differs')
        files[member + '.o'] = converted
        ET.SubElement(ET.SubElement(stage, 'object'), 'name').text = member
        report.append(dict(source=source, native=member, texture=strip.material.texture, uid=uid,
                           keep_visible=keep_visible, **summary(converted)))
    object_variants = {}
    for suffix in 'AB':
        source_name = stem + '_' + suffix
        name = NATIVE_STEM + '_' + suffix
        uid = 5100 + ord(suffix)
        obj, states = breakable(donor[source_name + '.ppd'], unpack_refpack(archive[source_name + '.o']),
                                source_name, name, uid, aliases, ambient)
        files[name + '.o'] = obj
        record = ET.SubElement(stage, 'object')
        ET.SubElement(record, 'name').text = name
        ordered = ['base', *(f'break{index}' for index in range(1, 7))]
        if set(states) != set(ordered):
            raise ValueError('source state sequence missing')
        for tag in ordered:
            ET.SubElement(record, 'geometry').text = tag
        object_variants[name] = list(states)
    files[NATIVE_STEM + '_O.xml'] = ET.tostring(stage) + b'\r\n' + ET.tostring(doc.find('weaponposition')) + b'\r\n'
    environment = ET.Element('stageenvironment')
    stage_weapons, shared_weapons = verified_stage_weapons(host, donor, doc)
    for action in doc.find('stageenvironment'):
        geom = action.findtext('geometry')
        if geom and any(part.strip().endswith(('_A', '_B')) for part in geom.split(',')):
            command = ET.SubElement(environment, 'environmentattack')
            ET.SubElement(command, 'name').text = action.findtext('name')
            ET.SubElement(command, 'geometry').text = geom.replace(stem, NATIVE_STEM)
        weapon = action.findtext('venueweapon')
        if weapon:
            _, object_id, verb, _ = (field.strip() for field in weapon.split(','))
            if verb != 'delete' or object_id.split('_')[-1][1:] not in shared_weapons:
                raise ValueError('unqualified stage weapon action')
            environment.append(action)
    selected_config = [environment, stage_weapons, doc.find('camera'), doc.find('stagelight')]
    files[NATIVE_STEM + '.xml'] = b'\r\n'.join(ET.tostring(node) for node in selected_config) + b'\r\n'
    files[NATIVE_STEM + '.pfx'] = normal_scene_postfx(unpack_refpack(archive['V2BG_05A.pfx']))
    return ({name: refpack_store(payload) for name, payload in files.items()},
            dict(render=report, variants=object_variants, stock_weapons=shared_weapons,
                 donor_ambient=ambient, wall_actions=walls))
