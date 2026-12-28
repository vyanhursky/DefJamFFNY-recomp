"""Convert the four audited Staten Island venues into native Xbox resources."""
from copy import deepcopy
from dataclasses import dataclass, replace
import re
import string
import struct
from xml.etree import ElementTree as ET

from djtt_frontend_assets import dictionary
from djtt_venue_crowd import native_crowd
from djtt_venue_eagl import ElfData, template_meshes, translate, translate_many
from djtt_venue_inventory import summary
from djtt_venue_red_hook import collision, read_clump, read_world, strip_report
from djtt_venue_red_hook_geometry import (
    add_ambient_fill, frame_names, load_donor, normal_scene_postfx, place,
    textures_with_attachments, verified_stage_weapons,
)
from hd_assets import archive_entries, unpack_refpack
from langpack import refpack_store


@dataclass(frozen=True)
class Venue:
    key: str
    scene: str
    frontend: int
    title: str

    @property
    def descriptor_id(self):
        return self.frontend + 14


VENUES = (
    Venue('djtt.terminal_offload', 'V2BG_21R', 35, 'Terminal Offload'),
    Venue('djtt.barge', 'V2BG_22R', 36, 'Barge'),
    Venue('djtt.bunker', 'V2BG_23R', 37, 'Bunker'),
    Venue('djtt.dead_end', 'V2BG_24R', 38, 'Dead End'),
)

# The donor action index is private to the PSP. The exact reuse entries were
# joined by all 56 bytes of the action record and the native collision group.
# Fallbacks use ordinary wall interactions of the corresponding orientation.
# The weapon-only Dead End and Terminal faces use their non-event behavior.
WALL_ACTIONS = {
    168: (54, 0x8058, 'exact'), 169: (78, 0x8058, 'exact'),
    170: (54, 0x8058, 'exact'), 171: (73, 0x10058, 'fallback'),
    172: (54, 0x8058, 'exact'), 173: (73, 0x10058, 'fallback'),
    174: (73, 0x10058, 'fallback'), 175: (0, 0x10008, 'physical-only'),
    176: (73, 0x10058, 'fallback'),
    177: (73, 0x10058, 'exact'), 178: (54, 0x8058, 'exact'),
    179: (73, 0x10058, 'exact-pair'),
    180: (73, 0x10058, 'fallback'), 181: (73, 0x10058, 'fallback'),
    182: (73, 0x10058, 'fallback'), 183: (73, 0x10058, 'fallback'),
    185: (73, 0x10058, 'fallback'), 186: (73, 0x10058, 'exact'),
    187: (54, 0x8058, 'exact'), 188: (54, 0x8058, 'exact'),
    189: (73, 0x10058, 'fallback'), 190: (0, 0x8008, 'physical-only'),
    192: (73, 0x10058, 'fallback'), 193: (54, 0x8058, 'fallback'),
    194: (73, 0x10058, 'fallback'), 195: (54, 0x8058, 'fallback'),
}
# Keep low, fight-facing parts of the donor perimeter visible during wall
# fades. The surrounding scenery can still fade as the camera moves past it.
VISIBLE_BOUNDARY_TEXTURES = {
    36: {('A', 'TB_frm')},
    38: {('A', 'DS_PNC'), ('A', 'DS_a_PNC'), ('B', 'DS_cnk'), ('D', 'DS_obj')},
}
ACTION_IDS = {
    35: set(range(168, 177)), 36: {177, 178, 179},
    37: {180, 181, 182, 183, 185, 186},
    38: {187, 188, 189, 190, 192, 193, 194, 195},
}


def wall_actions(data, venue, archive):
    groups, faces = collision(data)
    candidates = {(row[4], row[0]) for name in ('V2BG_04A.cli', 'V2BG_15A.cli')
                  for row in collision(unpack_refpack(archive[name]))[0]}
    converted = bytearray(data)
    seen = {}
    for index, group in enumerate(groups):
        flags, active, fallback = group[0], group[4], group[5]
        if not active:
            if fallback:
                raise ValueError('unexpected collision fallback without a source action')
            continue
        if active not in ACTION_IDS[venue.frontend] or (group[2], *group[7:9]) != (flags, active, fallback):
            raise ValueError(f'unqualified {venue.key} collision action {active}/{fallback}')
        action, native_flags, coverage = WALL_ACTIONS[active]
        if action and (action, native_flags) not in candidates:
            raise ValueError(f'native wall interaction {action}/{native_flags:#x} differs')
        updated = list(group)
        updated[0] = updated[2] = native_flags
        updated[4:6] = updated[7:9] = action, action
        struct.pack_into('<12I', converted, 8 + index * 48, *updated)
        seen[index] = dict(source=active, source_fallback=fallback, source_flags=hex(flags),
                           native=action, native_flags=hex(native_flags), coverage=coverage)
    result = bytes(converted)
    if {entry['source'] for entry in seen.values()} != ACTION_IDS[venue.frontend] or collision(result)[1] != faces:
        raise ValueError('native collision cover or face geometry differs')
    return result, seen


def merge_sector_strips(strips):
    groups, prototypes = {}, {}
    for strip in strips:
        prototypes.setdefault(strip.material, strip)
        vertices = groups.setdefault(strip.material, [])
        if vertices:
            # Bridge disconnected sectors with degenerates. An even offset
            # preserves the first real triangle's winding in the next strip.
            vertices.extend([vertices[-1]] * (1 + len(vertices) % 2))
            vertices.append(strip.vertices[0])
        vertices.extend(strip.vertices)
    result = [replace(prototypes[material], vertices=tuple(vertices)) for material, vertices in groups.items()]
    if sum(sum(1 for _ in strip.triangles()) for strip in result) != sum(
            sum(1 for _ in strip.triangles()) for strip in strips):
        raise ValueError('sector strip merge changed the triangle count')
    return result


def surface(strip, ambient):
    if strip.material.texture is None:
        color = strip.material.rgba
        strip = replace(strip, material=replace(strip.material, texture='White'),
                        vertices=tuple(replace(vertex, rgba=tuple(
                            (channel * tint + 127) // 255 for channel, tint in zip(vertex.rgba, color, strict=True)
                        )) for vertex in strip.vertices))
    return add_ambient_fill(strip, ambient)


def xml_fragment(nodes):
    return b'\r\n'.join(ET.tostring(node) for node in nodes if node is not None) + b'\r\n'


def combat_postfx(template):
    separator = b'\r\n\r\n'
    variances = normal_scene_postfx(template).split(separator)
    if len(variances) not in (6, 7) or (len(variances) == 7 and variances[-1]):
        raise ValueError('unexpected native combat post-effect series')
    # Ordinary combat flickers between the base and fifth variances. Either
    # one can turn on the full-screen multiply while the two are blended.
    for tag in (b'ScreenTintVignetteEnable', b'ScreenTintEnable'):
        enabled = tag + b'\t1 '
        if variances[5].count(enabled) != 1:
            raise ValueError('unexpected native combat flicker tint switch')
        variances[5] = variances[5].replace(enabled, tag + b'\t0 ')
    return separator.join(variances)


def build_geometry(host, psp, manifest, venue):
    stem, donor = load_donor(psp, manifest, venue.key)
    archive = dict(archive_entries((host / 'assets/v2bg.viv').read_bytes()))
    opaque, alpha, breakable, shpx = (unpack_refpack(archive[name]) for name in
        ('V2BG_04A_N.o', 'V2BG_06A_J.o', 'V2BG_21A_G.o', 'V2BG_00A.xsh'))
    if b'SetTransparencyMethod=EAGL::TM_ALPHA;SetAlphaBlendMode=EAGL::ABM_BLEND;' not in alpha:
        raise ValueError('native alpha template differs')
    break_slots = template_meshes(ElfData(breakable))
    if [mesh['group'] for mesh in break_slots] != ['base', 'break1']:
        raise ValueError('native two-state prop template differs')
    template_shape, = {mesh['texture']['name'] for mesh in break_slots}

    scene = venue.scene
    doc = ET.fromstring(b'<venue>' + donor[stem + '.xml'] + b'</venue>')
    ambient_text, = [row.findtext('colour') for row in doc.findall('./stagelight/light')
                     if row.findtext('type') == 'AMBIENT']
    ambient = tuple(float(value) for value in ambient_text.split(','))
    if len(ambient) != 3 or not all(0 <= channel <= 1 for channel in ambient):
        raise ValueError('unexpected donor ambient channels')
    _, textures = dictionary(donor[stem + '.txd'], allow_opaque_pal4=True)
    textures['White'] = dict(width=4, height=4, pixels=b'\xff' * 64)
    nonopaque = {name for name, record in textures.items()
                 if any(value != 255 for value in record['pixels'][3::4])}
    xsh, aliases = textures_with_attachments(textures, shpx)
    cli, walls = wall_actions(donor[stem + '.cli'], venue, archive)
    files = {scene + '.cli': cli, scene + '.xsh': xsh}
    stage = ET.Element('stageobjects')
    alphaposition = ET.Element('alphaposition')
    count = ET.SubElement(alphaposition, 'counts')
    details = []
    variant_names = {}
    visible_boundaries = VISIBLE_BOUNDARY_TEXTURES.get(venue.frontend, set())
    native_labels = iter(string.digits + string.ascii_uppercase)
    uid = 6000 + 64 * (venue.frontend - VENUES[0].frontend)

    def add(label, data, source, texture, location=None, groups=()):
        nonlocal uid
        member = label if details else scene
        files[member + '.o'] = data
        meshes = template_meshes(ElfData(data))
        expected_textures = {aliases[texture]}
        if {mesh['texture']['name'] for mesh in meshes} != expected_textures:
            raise ValueError('native model texture readback differs')
        obj = ET.SubElement(stage, 'object')
        ET.SubElement(obj, 'name').text = member
        for group in groups:
            ET.SubElement(obj, 'geometry').text = group
        if location is not None:
            ET.SubElement(obj, 'alpha').text = 'on'
            row = ET.SubElement(alphaposition, 'alpha')
            ET.SubElement(row, 'name').text = 'alpha_' + member.removeprefix('V2BG_')
            ET.SubElement(row, 'translate').text = ','.join(f'{value:.3f}' for value in location)
            ET.SubElement(row, 'rotate').text = '0.00,0.00,0.00'
        details.append(dict(source=source, native=member, texture=texture, uid=uid, **summary(data)))
        uid += 1
        return member

    def single(strip, source, location=None):
        strip = surface(strip, ambient)
        texture = strip.material.texture
        label = scene + '_' + next(native_labels)
        data = translate(alpha if texture in nonopaque else opaque, strip, aliases[texture], label, uid)
        return add(label, data, source, texture, location)

    world = read_world(donor[stem + '.ppb'])
    for strip in merge_sector_strips(world):
        single(strip, 'world')
    for obj in doc.findall('./stageobjects/object'):
        source = obj.findtext('name')
        if not re.fullmatch(stem + '_[A-Z]', source):
            raise ValueError('unexpected donor stage object name')
        raw = donor[source + '.ppd']
        placement, meshes = read_clump(raw)
        frames = placement['frames']
        frame_labels = frame_names(raw)
        poses = {}
        for atom in placement['atomics']:
            frame = atom['frame']
            label = frame_labels[frame]
            if not label.startswith(source + '.') or label in poses:
                raise ValueError('unexpected donor object state')
            poses[label] = [replace(strip, vertices=tuple(place(vertex, frames, frame)
                            for vertex in strip.vertices)) for strip in meshes[atom['geometry']]]
        location = frames[0]['translation'] if obj.findtext('wall') == 'on' else None
        groups = tuple(item.text for item in obj.findall('geometry'))
        if not groups:
            _, strips = poses.popitem()
            if poses:
                raise ValueError('unnamed donor object has alternate states')
            for strip in strips:
                visible = (source[-1], strip.material.texture) in visible_boundaries
                single(strip, source, None if visible else location)
        else:
            if groups != ('base', 'break1') or len(poses) != len(groups):
                raise ValueError('unqualified donor breakable state list')
            slots = [surface(strip, ambient) for group in groups
                     for strip in poses[f'{source}.{group}_xform']]
            texture, = {strip.material.texture for strip in slots}
            if len(slots) != len(groups) or texture in nonopaque:
                raise ValueError('unexpected two-state material layout')
            label = scene + '_' + next(native_labels)
            data = translate_many(breakable, slots, {template_shape: aliases[texture]}, label, uid)
            variant_names[source] = add(label, data, source, texture, location, groups)
    count.text = str(len(alphaposition) - 1)
    crowd_positions, crowd_setup = native_crowd(donor, stem, archive)
    files[scene + '_O.xml'] = xml_fragment((stage, doc.find('weaponposition'), alphaposition, *crowd_positions))
    weapons, shared_weapons = verified_stage_weapons(host, donor, doc)
    config = deepcopy(doc.find('stageenvironment'))
    for field in config.findall('environmentattack/geometry'):
        index, target, state = (value.strip() for value in field.text.split(','))
        if (index, state) != ('-1', 'break1') or target not in variant_names:
            raise ValueError('donor event targets unqualified geometry')
        field.text = f'{index}, {variant_names[target]}, {state}'
    for field in config.findall('environmentattack/venueweapon'):
        index, weapon, verb, value = (item.strip() for item in field.text.split(','))
        if (index, verb, value) != ('-1', 'delete', 'null') or weapon.split('_')[-1][1:] not in shared_weapons:
            raise ValueError('donor event targets unqualified weapon')
    files[scene + '.xml'] = xml_fragment((config, weapons, doc.find('stagelight'), *crowd_setup))
    files[scene + '.pfx'] = combat_postfx(unpack_refpack(archive['V2BG_05A.pfx']))
    return ({name: refpack_store(payload) for name, payload in files.items()},
            dict(key=venue.key, scene=scene, render=details, world=strip_report(world),
                 breakables=variant_names, stock_weapons=shared_weapons, donor_ambient=ambient,
                 spectators=len(crowd_positions[0]) - 1 if crowd_positions else 0, wall_actions=walls, special_rules='unimplemented-barge' if doc.find('bargematch') is not None else None))
