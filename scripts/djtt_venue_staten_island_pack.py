#!/usr/bin/env python3
"""Build the opt-in native Battle pack for the five requested DJTT venues."""
import argparse
import json
from pathlib import Path
import re
import shutil
import struct
import tempfile
from xml.etree import ElementTree as ET

from PIL import Image

from djtt_animation import private_output
from djtt_frontend_assets import dictionary
from djtt_venue_inventory import ISO_SHA, package, verified
from djtt_venue_menu_audit import map_metadata, original_pins
from djtt_venue_red_hook_map import (
    MOVIE, NEW_FE, PRIMARY_FE, add_venue_pins, apt, edit_solo_portrait, pair_movie,
    picture, preview_atlas,
)
from djtt_venue_red_hook_pack import (
    HOST_HASHES, RUNTIME_FILES, append_entity, archive_with_new_members, descriptor,
    patch_cameras, write_overlay,
)
from djtt_venue_staten_island import VENUES, build_geometry
from hd_assets import archive_entries, unpack_refpack
from langpack import big_replace, refpack_store
from test_evidence import digest


RECEIPT = 'DJVP4 staten-island battle normal-1v1 34-38\n'
INSTALLED_RECEIPT = 'DJVP5 takeover installed normal-1v1 34-38\n'
SOURCE_IDS = (20, 21, 22, 23)
TERMINAL_FE, _, BUNKER_FE, _ = (venue.frontend for venue in VENUES)


def extend_pair_dispatch(out):
    start, end = 0xE4EE, 0xE52C
    code = bytearray()

    def push(*ops):
        code.extend(ops)

    def branch(op, target):
        push(op)
        code.extend(bytes((-(start + len(code))) % 4))
        code.extend(struct.pack('<i', target - (start + len(code) + 4)))

    push(0xAE, 235, 0xB5, NEW_FE, 0x49, 0xAE, 235, 0xB5, BUNKER_FE, 0x49, 0x11)
    branch(0x9D, 0xE514)
    push(0xA2, 239, 0xAE, 235, 0x47, 0x1C)  # get variable feid + nFEID
    branch(0x9D, 0xE52C)
    branch(0x99, 0xE5C8)
    if start + len(code) != 0xE514:
        raise ValueError('alternate pin branch placement differs')
    push(0xA2, 53, 0xAE, 235, 0x47, 0x1C, 0xA2, 36, 0x74, 0x4F)
    branch(0x99, 0xE58C)
    if start + len(code) != 0xE524:
        raise ValueError('alternate pin hide branch placement differs')
    out[start:end] = code + b'\x17' * (end - start - len(code))


def refresh_shared_pin_description(out, entry):
    # The last merge frame restores the single portrait after Back. Its
    # subtitle needs the primary venue's description again.
    _, characters = apt.parse_character(out, entry)['_characters_ptr_list']
    sprite, = struct.unpack_from('<I', out, characters + 160 * 4)
    count, table = struct.unpack_from('<II', out, sprite + 8)
    if count != 70:
        raise ValueError('native portrait merge timeline differs')
    frame = table + 8 * (count - 1)
    items_count, items_at = struct.unpack_from('<II', out, frame)
    items = struct.unpack_from(f'<{items_count}I', out, items_at)
    if items_count != 4 or apt.parse_frame_item(out, items[0]) != ('Action', {'instructions_at': 0xF8BC}):
        raise ValueError('native portrait merge action differs')

    def append(raw):
        out.extend(bytes(-len(out) % 4))
        offset = len(out)
        out.extend(raw)
        return offset

    names = {value: append(value.encode('ascii') + b'\0') for value in
             ('_parent._parent.aVenues', '_parent._parent.nIndex', '_parent.description', 'Twin', 'Desc', 'text')}
    code = bytearray()

    def aligned_operand(opcode, value):
        code.append(opcode)
        code.extend(bytes(-len(code) % 4))
        code.extend(struct.pack('<I', value))

    def selected_venue():
        aligned_operand(0xA4, names['_parent._parent.aVenues'])
        aligned_operand(0xA4, names['_parent._parent.nIndex'])
        code.append(0x4E)  # GetMember

    branches = []
    for alternate in (NEW_FE, BUNKER_FE):
        selected_venue()
        aligned_operand(0xA5, names['Twin'])
        code.extend((0xB5, alternate, 0x49))
        aligned_operand(0x9D, 0)
        branches.append(len(code) - 4)
    aligned_operand(0x99, 0)  # Other pairs keep the original action.
    skip = len(code) - 4
    for position in branches:
        struct.pack_into('<i', code, position, len(code) - position - 4)
    aligned_operand(0xA4, names['_parent.description'])
    aligned_operand(0xA1, names['text'])
    selected_venue()
    aligned_operand(0xA5, names['Desc'])
    code.extend((0x4F, 0))  # SetMember, End
    struct.pack_into('<i', code, skip, len(code) - skip - 5)

    action = append(struct.pack('<II', 1, append(code)))
    items_at = append(struct.pack(f'<{items_count + 1}I', *items, action))
    struct.pack_into('<II', out, frame, items_count + 1, items_at)


def extend_battle_movie(stock_movie, stock_constants, locations, icon_clips):
    red_apt, red_constants, _ = pair_movie(stock_movie, stock_constants)
    out, constants = bytearray(red_apt), bytearray(red_constants)
    entry, rows = apt.parse_const(constants)
    stock_pins = original_pins(apt, stock_movie, entry)
    # Transfer east/west offsets from the shared Stapleton and Red Hook
    # anchors. The FFNY coast turns west sooner than the PSP drawing, and
    # a direct southward extrapolation pans past the native map artwork.
    def project(location):
        stap_x, stap_y = stock_pins[32]
        source_x, source_y = locations[9]['x'], locations[9]['y']
        x_scale = (stock_pins[PRIMARY_FE][0] - stap_x) / (locations[6]['x'] - source_x)
        return (round(stap_x + (location['x'] - source_x) * x_scale, 2),
                round(stap_y + (location['y'] - source_y) * 0.28, 2))

    pins = {venue.frontend: (None, project(locations[source]))
            for venue, source in zip(VENUES, SOURCE_IDS, strict=True)}
    if pins[TERMINAL_FE] != pins[BUNKER_FE] or len({position for _, position in pins.values()}) != 3:
        raise ValueError('unexpected PSP Staten Island pin groups')
    # The stock Battle controller loop traces each player before checking it.
    # Replace only that trace with the second alternate-to-primary declaration.
    if (out[0xF304:0xF307] != bytes((0xA3, 112, 1)) or out[0xF318] != 0x26
            or rows[368].type != 1 or rows[368].value != 'aPlayer['):
        raise ValueError('native Battle controller trace differs')
    struct.pack_into('<I', constants, 32 + 368 * 8 + 4, len(constants))
    constants.extend(f'feid{BUNKER_FE}\0'.encode('ascii'))
    out[0xF304:0xF319] = struct.pack('<BHBBB', 0xA3, 368, 0xB5, TERMINAL_FE, 0x3C) + b'\x99\x00' + \
        struct.pack('<i', 0xF319 - 0xF310) + b'\x17' * 9
    extend_pair_dispatch(out)
    edit_solo_portrait(out, expanded=True)
    add_venue_pins(out, entry, pins, icon_clips)
    refresh_shared_pin_description(out, entry)
    observed = original_pins(apt, out, entry)
    expected = stock_pins | {NEW_FE: stock_pins[PRIMARY_FE]}
    expected.update({fe: tuple(struct.unpack('<ff', struct.pack('<ff', *position)))
                     for fe, (_, position) in pins.items()})
    if observed != expected:
        raise ValueError('extended selector changed a stock pin or moved a custom pin')
    return bytes(out), bytes(constants), {fe: observed[fe] for fe in pins}


def venue_photo(frame, texture_template):
    image = Image.frombytes('RGBA', (frame['width'], frame['height']), frame['pixels'])
    if image.size != (128, 128):
        raise ValueError('unexpected PSP venue photo dimensions')
    # Keep both the donor photo and its title within the real Xbox card's
    # photo area. A raster filling the entire atlas clips the donor titles.
    card = Image.new('RGBA', (256, 256))
    card.alpha_composite(image.resize((191, 191), Image.Resampling.LANCZOS), (19, 13))
    return preview_atlas(card, texture_template)


def patch_screens(stock, red_hook, stock_scene, psp, manifest):
    rows = dict(archive_entries(stock))
    audit = json.loads(manifest.read_text(encoding='utf-8'))
    if audit['iso_sha256'] != ISO_SHA:
        raise ValueError('unverified PSP source')
    files = {entry['path']: entry for entry in audit['files']}
    root = psp / 'PSP_GAME/USRDIR/assets/maestro'
    common = package(verified(root / 'FE_COMMON.gz', psp, files))
    locations = map_metadata(verified(root / 'venue_id.xml', psp, files), common['venue_pos.xml'])
    _, textures = dictionary(common['venue_icon.txd'], allow_opaque_pal4=True)
    photos = package(verified(root / 'venue_photo.gz', psp, files))
    movie = unpack_refpack(rows[MOVIE])
    parts = dict(archive_entries(movie))
    icon_clips = {venue.frontend: (f'vp{venue.frontend}I', f'vp{venue.frontend}F') for venue in VENUES}
    instructions, constants, pins = extend_battle_movie(
        parts['chsVenue.apt'], parts['chsVenue.const'], locations, icon_clips)
    atlas_template = unpack_refpack(dict(archive_entries(stock_scene))['V2BG_00A.xsh'])
    altered = big_replace(movie, {'chsVenue.apt': instructions, 'chsVenue.const': constants})
    additions = {name: value for name, value in archive_entries(red_hook) if name not in rows}
    for venue in VENUES:
        stem = venue.scene[-3:-1] + 'A'
        for alias, state in zip(icon_clips[venue.frontend], ('OFF', 'ON'), strict=True):
            icon = textures[f'{stem}_{state}']
            if (icon['width'], icon['height']) != (32, 32):
                raise ValueError('unexpected PSP venue map icon dimensions')
            image = Image.frombytes('RGBA', (32, 32), icon['pixels'])
            texture = preview_atlas(image.resize((256, 256), Image.Resampling.LANCZOS), atlas_template)
            additions[f'screens/portrait/{alias}.big'] = picture(alias, 'vp11L', texture, rows)
        key = 'P_V_' + venue.scene[-3:-1] + 'A'
        _, source = dictionary(photos[key + '.txd'])
        texture = venue_photo(source[key], atlas_template)
        suffixes = [('S', 'vp25')]
        if venue.frontend == TERMINAL_FE:
            suffixes.append(('L', 'vp11L'))
        elif venue.frontend == BUNKER_FE:
            suffixes.append(('R', 'vp27R'))
        for suffix, template in suffixes:
            alias = f'vp{venue.frontend + 1}{suffix}'
            additions[f'screens/portrait/{alias}.big'] = picture(alias, template, texture, rows)
    changed = big_replace(stock, {MOVIE: refpack_store(altered)})
    output = archive_with_new_members(changed, additions)
    if dict(archive_entries(output)) != rows | {MOVIE: refpack_store(altered)} | additions:
        raise ValueError('native Staten Island map changed unrelated screen resources')
    return output, pins


def add_intros(stock):
    rows = dict(archive_entries(stock))
    additions = {}
    for venue in VENUES:
        # These scoped native aliases keep transition and KO presentation
        # usable while the four donor-specific intro tracks are investigated.
        intro = ET.fromstring(unpack_refpack(rows['assets/FlyIn_05A.xml']))
        intro.find('venue').text = venue.scene
        ko = ET.fromstring(unpack_refpack(rows['assets/BlazinKO_05A.xml']))
        ko.find('shot/venue').text = venue.scene
        additions[f'assets/FlyIn_{venue.scene[-3:]}.xml'] = refpack_store(ET.tostring(intro))
        additions[f'assets/BlazinKO_{venue.scene[-3:]}.xml'] = refpack_store(ET.tostring(ko))
    return archive_with_new_members(stock, additions)


def verified_audio_template(declarations, psp, manifest):
    audit = json.loads(manifest.read_text(encoding='utf-8'))
    if audit['iso_sha256'] != ISO_SHA:
        raise ValueError('unverified PSP source')
    files = {entry['path']: entry for entry in audit['files']}
    data = verified(psp / 'PSP_GAME/USRDIR/assets/venue.xml', psp, files)
    donor = {row.findtext('filename'): row for row in
             map(ET.fromstring, re.findall(rb'<venue>.*?</venue>', data, re.S))}
    stock, = [row for row in ET.fromstring(declarations).findall('venue') if row.findtext('filename') == 'V2BG_02A']
    fields = ('speechID', 'speechSuffix', 'sounds', 'crowd', 'crowd2', 'ambient', 'ambient2')
    binding = {field: stock.findtext(field) for field in fields}
    for venue in VENUES:
        source = donor[venue.scene[:-1] + 'A']
        if any(source.findtext(field) != value for field, value in binding.items()):
            raise ValueError(f'{venue.key} donor audio binding differs from the native Foundation')
    return stock.findtext('filename'), binding


def write_venue_overlay(host, psp, manifest, game, *, installed_screens=None):
    """Build the shared physical resources and the selected original frontend recipe."""
    red_hook = write_overlay(host, psp, manifest, game)
    scene_path = game / 'assets/v2bg.viv'
    extra, details = {}, []
    for venue in VENUES:
        files, detail = build_geometry(host, psp, manifest, venue)
        extra.update(files)
        details.append(detail)
    scene = archive_with_new_members(scene_path.read_bytes(), extra)
    scene_path.write_bytes(scene)
    entity, declarations = (game / 'assets/entity.xml').read_bytes(), (game / 'venue.xml').read_bytes()
    template, audio = verified_audio_template(declarations, psp, manifest)
    camera = (game / 'assets/v2ta.viv').read_bytes()
    for venue in VENUES:
        entity = append_entity(entity, scene, venue.scene)
        declarations = descriptor(declarations, template, scene=venue.scene, native_id=venue.descriptor_id,
                                  frontend=venue.frontend, title=venue.title)
        camera = patch_cameras(camera, '07A', venue.scene[-3:])
    (game / 'venue.xml').write_bytes(declarations)
    (game / 'assets/entity.xml').write_bytes(entity)
    (game / 'assets/v2ta.viv').write_bytes(camera)
    nis = game / 'assets/nis.viv'
    nis.write_bytes(add_intros(nis.read_bytes()))
    screen = game / 'screens/screens.viv'
    if installed_screens is None:
        screens, pins = patch_screens((host / 'screens/screens.viv').read_bytes(), screen.read_bytes(),
                                      (host / 'assets/v2bg.viv').read_bytes(), psp, manifest)
    else:
        screens, pins = installed_screens, {}
    screen.write_bytes(screens)
    return details, red_hook, pins, audio
