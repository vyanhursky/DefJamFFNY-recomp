"""Add the Red Hook pair using FFNY’s original Map option movie."""
import importlib.util
import json
from pathlib import Path
import struct

from djtt_frontend_assets import dictionary
from djtt_native_map_transition import MOVIE, ORIGINAL_APT
from djtt_native_map_transition_v2 import ORIGINAL_CONST, patch_movie as direct_map_movie
from djtt_venue_inventory import ISO_SHA, package, verified
from djtt_venue_menu_audit import original_pins
from djtt_venue_red_hook_geometry import textures_with_attachments
from hd_assets import archive_entries, shpx_images, unpack_refpack
from langpack import big_entries, big_replace, refpack_store
from PIL import Image
from djtt_story_campaign import digest

spec = importlib.util.spec_from_file_location('apt_dump', Path(__file__).with_name('apt-dump.py'))
apt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(apt)
PRIMARY_FE = 24
NEW_FE = 34
ORIGINAL_SCREENS_SHA = '389066e1e20a35de850fdd8fbf38edbae3050dabd6b9a49e9b48bf27bbac0b57'
from djtt_venue_contract import CAMPAIGN_DEFAULT
CAMPAIGN_PAIR = 'campaign-native-options-1'


def rebind_trace_constants(original):
    if digest(original) != ORIGINAL_CONST:
        raise ValueError('unreviewed original selector constants')
    _, constants = apt.parse_const(original)
    out = bytearray(original)
    slots = {366: ('[baz_chsvenue] current match type: ', f'feid{NEW_FE}'),
             246: (' ------------', 'S.swf')}
    indices = {}
    for slot, (trace, replacement) in slots.items():
        index, = [i for i, row in enumerate(constants) if row.value == trace]
        record = 32 + index * 8
        kind, previous = struct.unpack_from('<II', out, record)
        if kind != 1 or apt.read_cstr(out, previous) != trace:
            raise ValueError('selector trace constant binding differs')
        struct.pack_into('<I', out, record + 4, len(out))
        out.extend(replacement.encode('ascii') + b'\0')
        indices[slot] = index
    return out, indices


def edit_dispatch(out):
    # Retain the original stock Story behavior for its five known alternates.
    # The imported alternate goes to the same twin-list builder in both modes.
    start, end = 0xE4EE, 0xE52C
    rewritten = bytearray()

    def push(*opcodes):
        rewritten.extend(opcodes)

    def jump(opcode, target):
        push(opcode)
        rewritten.extend(bytes((-(start + len(rewritten))) % 4))
        pos = start + len(rewritten)
        rewritten.extend(struct.pack('<i', target - pos - 4))

    push(0xAE, 235, 0xB5, NEW_FE, 0x49, 0x12)  # nFEID == NEW_FE, not
    jump(0x9D, 0xE50C)
    push(0xA2, 53, 0xAE, 235, 0x47, 0x1C, 0xA2, 36, 0x74, 0x4F)  # hide alternate pin
    jump(0x99, 0xE58C)
    if start + len(rewritten) != 0xE50C:
        raise ValueError('selector branch alignment changed')
    push(0xA2, 239, 0xAE, 235, 0x47, 0x1C)  # get variable feid + nFEID
    jump(0x9D, 0xE52C)
    jump(0x99, 0xE5C8)
    if start + len(rewritten) != 0xE520 or end != 0xE52C:
        raise ValueError('selector dispatch branch moved')
    # The old comparison tail is unreachable. Keep valid original bytecode
    # there because the native movie loader scans instructions before execution.
    out[start:start + len(rewritten)] = rewritten


def edit_solo_portrait(out, *, expanded=False):
    # updateDisplay uses a single card when only one venue at the pin is
    # available. FE34's default vp35 card belongs to the stock Crib.
    start, end = 0xD617, 0xD648
    recipe = bytearray()

    def push(*opcodes):
        recipe.extend(opcodes)

    def skip_replacement():
        push(0x12, 0x9D)  # Not, BranchIfTrue
        recipe.extend(bytes((-(start + len(recipe))) % 4))
        recipe.extend(struct.pack('<i', 3))  # Pop, PushConstantByte

    # Keep the native French vp33_f card. The solo Red Hook preview has its
    # own centered layout because the split-card art extends past that frame.
    push(0xAE, 46, 0xAE, 49, 0x50)  # kPolaroidPrefix, nCurFEID + 1
    push(0x4C, 0xB5, 33, 0x49, 0xAE, 60, 0xB5, 3, 0x49, 0x0C)
    skip_replacement()
    push(0x17, 0xA2, 61)  # the preferred French ID
    push(0x47, 0xA2, 62)
    if expanded:
        push(0xB5, NEW_FE - 1, 0xAE, 49, 0x48)  # custom FE IDs start at 34
    else:
        push(0xAE, 49, 0xB5, NEW_FE, 0x49)
    skip_replacement()
    push(0x17, 0xA2, 246)  # S.swf
    push(0x4B, 0x47, 0xAE, 63, 0x9A)  # join, load into polaroid
    if start + len(recipe) != end:
        raise ValueError('single-card recipe crossed the original function boundary')
    out[start:end] = recipe


def add_solo_pin(out, entry):
    add_venue_pins(out, entry, {NEW_FE: (PRIMARY_FE, None)})


def add_venue_pins(out, entry, pins, art=None):
    movie = apt.parse_character(out, entry)
    character_count, character_table = movie['_characters_ptr_list']
    character_pointers = struct.unpack_from(f'<{character_count}I', out, character_table)
    map_slot, = [item['character'] for frame in movie['frames'] for kind, item in frame
                 if kind == 'PlaceObject' and item['name'] == 'map']
    map_sprite = character_pointers[map_slot]
    frames, map_frame = struct.unpack_from('<II', out, map_sprite + 8)
    if frames != 1:
        raise ValueError('unexpected native Map timeline')

    def placements(frame):
        count, table = struct.unpack_from('<II', out, frame)
        return struct.unpack_from(f'<{count}I', out, table)

    def append(raw):
        out.extend(bytes(-len(out) % 4))
        offset = len(out)
        out.extend(raw)
        return offset

    def append_words(*values):
        return append(struct.pack(f'<{len(values)}I', *values))

    map_items = placements(map_frame)
    primary, = [pointer for pointer in map_items
                if apt.parse_frame_item(out, pointer)[1].get('name') == f'pin{PRIMARY_FE}']
    _, pin = apt.parse_frame_item(out, primary)
    stock_sprite = character_pointers[pin['character']]
    frames, stock_frame = struct.unpack_from('<II', out, stock_sprite + 8)
    if frames != 1 or pin['flags'] != 38:
        raise ValueError('unexpected native pin placement')
    # Preserve the three native attachment points. Omit the default grey
    # marker so a map that never offers FE34 cannot show an extra pin.
    anchors = tuple(append(out[pointer:pointer + 64]) for pointer in placements(stock_frame)
                    if apt.parse_frame_item(out, pointer)[1].get('name') in ('blackPaper', 'paper', 'pin'))
    if len(anchors) != 3:
        raise ValueError('unexpected native pin attachment points')
    anchor_table = append_words(*anchors)
    anchor_frame = append_words(len(anchors), anchor_table)
    clone = bytearray(out[stock_sprite:stock_sprite + 20])
    struct.pack_into('<I', clone, 12, anchor_frame)
    pin_sprite = append(clone)
    new_table = append_words(*character_pointers, pin_sprite)
    struct.pack_into('<II', out, entry + 20, character_count + 1, new_table)

    depth = max(apt.parse_frame_item(out, item)[1].get('depth', 0) for item in map_items) + 1
    alternates = []
    for frontend, (_, position) in pins.items():
        new_name = append(f'pin{frontend}\0'.encode('ascii'))
        new_pin = bytearray(out[primary:primary + 64])
        struct.pack_into('<II', new_pin, 8, depth + len(alternates), character_count)
        struct.pack_into('<I', new_pin, 52, new_name)
        if position is not None:
            struct.pack_into('<ff', new_pin, 32, *position)
        alternates.append(append(new_pin))
    map_table = append_words(*map_items, *alternates)
    struct.pack_into('<II', out, map_frame, len(map_items) + len(alternates), map_table)

    # The original venuePaper timeline uses FE+1 for idle and FE+51 for selected.
    paper = character_pointers[127]
    count, table = struct.unpack_from('<II', out, paper + 8)
    new_count = max(count, max(pins) + 51)
    paper_frames = bytearray(out[table:table + 8 * count])
    paper_frames.extend(bytes(8 * (new_count - count)))
    for frontend, (original_frontend, _) in pins.items():
        for offset in (0, 50):
            target = frontend + offset
            if target < count and placements(table + 8 * target):
                raise ValueError('custom paper frame overlaps the stock timeline')
            template = 33 if original_frontend is None else original_frontend
            original, = placements(table + 8 * (template + offset))
            if apt.parse_frame_item(out, original)[0] != 'PlaceObject':
                raise ValueError('unexpected native venue paper frame')
            placement = bytearray(out[original:original + 64])
            if original_frontend is None:
                if art is None:
                    raise ValueError('missing custom venue pin artwork')
                clip = f'portrait/{art[frontend][bool(offset)]}.swf'
                url = append(clip.encode('ascii') + b'\0')
                anchor_name = append(b'stamp\0')
                anchor, = [pointer for pointer in anchors
                           if apt.parse_frame_item(out, pointer)[1].get('name') == 'paper']
                holder = bytearray(out[anchor:anchor + 64])
                struct.pack_into('<I', holder, 8, 4)
                struct.pack_into('<6f', holder, 16, 0.27, 0., 0., 0.27, 1., 0.)
                struct.pack_into('<I', holder, 52, anchor_name)
                # Give the scaled movie its own display depth. APT
                # relocates action records in place, once per keyframe.
                load = struct.pack('<B3xIB3xIBBB', 0xA1, url, 0xA1, anchor_name, 0x1C, 0x9A, 0)
                items = (append_words(4, 2), append_words(4, 4), append(holder), append_words(1, append(load)))
            else:
                items = (append(placement),)
            copied_table = append_words(*items)
            paper_frames[8 * target:8 * target + 8] = struct.pack('<II', len(items), copied_table)
    if art is not None:
        # APT applies intervening placements when seeking to a focus frame.
        # Restore the stock paper at its original depth and matrix before
        # the authored focus sequence, whose frames only change character.
        reset = max(pins) + 1
        if reset >= 50 or placements(table + 8 * reset):
            raise ValueError('unexpected native paper transition frame')
        initial, = placements(table)
        if apt.parse_frame_item(out, initial)[1].get('matrix') != (1., 0., 0., 1., 0., 0.):
            raise ValueError('unexpected initial native paper transform')
        reset_items = append_words(append_words(4, 4), append(out[initial:initial + 64]))
        paper_frames[8 * reset:8 * reset + 8] = struct.pack('<II', 2, reset_items)
    paper_table = append(paper_frames)
    struct.pack_into('<II', out, paper + 8, new_count, paper_table)


def pair_movie(blob, constants):
    if digest(blob) != ORIGINAL_APT:
        raise ValueError('unreviewed original venue selector')
    out = bytearray(blob)
    entry, _ = apt.parse_const(constants)
    stock_pins = original_pins(apt, out, entry)
    position = stock_pins[PRIMARY_FE]
    constants, indices = rebind_trace_constants(constants)
    count, table_at = struct.unpack_from('<II', out, 0xD3E8)
    if count != 375 or any(struct.unpack_from('<I', out, table_at + 4 * slot)[0] != index
                           for slot, index in indices.items()):
        raise ValueError('selector trace uses an unexpected constant')
    out[0xF2D6:0xF2DD] = struct.pack('<BHBHB', 0xA3, 366, 0xB6, PRIMARY_FE, 0x3C)
    # Enter the declaration from the ordinary Story branch too. The original
    # Battle path reaches it after the native match type query.
    struct.pack_into('<i', out, 0xF2A8, 0xF2D6 - 0xF2AC)
    edit_dispatch(out)
    edit_solo_portrait(out)
    add_solo_pin(out, entry)
    if original_pins(apt, out, entry) != stock_pins | {NEW_FE: position}:
        raise ValueError('Red Hook fallback changed the native pin positions')
    return bytes(out), bytes(constants), position


def campaign_pair_movie(original, constants):
    """Compose the two separately verified movie edits from original inputs."""
    pair, pair_constants, pin = pair_movie(original, constants)
    direct, direct_constants = direct_map_movie(original, constants)
    joined = bytearray(original)
    for at, (baseline, choice, selection) in enumerate(zip(original, pair[:len(original)], direct, strict=True)):
        if choice != baseline and selection != baseline:
            raise ValueError('the native Map recipes overlap')
        joined[at] = selection if selection != baseline else choice
    joined.extend(pair[len(original):])

    # The two recipes rebind separate original const records and append their
    # own strings. Keep the proven Campaign string offsets.
    campaign_constants = bytearray(direct_constants)
    _, indices = rebind_trace_constants(constants)
    for index in indices.values():
        field = 32 + index * 8 + 4
        choice_offset, = struct.unpack_from('<I', pair_constants, field)
        if (not len(constants) <= choice_offset < len(pair_constants) or
                direct_constants[field:field + 4] != constants[field:field + 4]):
            raise ValueError('native Map constant recipes overlap')
        struct.pack_into('<I', campaign_constants, field, len(direct_constants) + choice_offset - len(constants))
    campaign_constants.extend(pair_constants[len(constants):])

    # The original Story card action has already read the selected BEID.
    # Route that confirmed ticket through the reviewed Campaign selection
    # callback. Map movement and the two focus handlers keep their own paths.
    if joined[0xDC67:0xDC69] != bytes((0xB0, 129)):
        raise ValueError('native Story card confirmation differs')
    joined[0xDC68] = 144  # storyModeSelect
    return bytes(joined), bytes(campaign_constants), pin


def renamed_clip(inner, template_name, alias):
    entries = big_entries(inner)
    directory = bytearray()
    for name, offset, size, _ in entries:
        if not name.startswith(template_name + '.'):
            raise ValueError('unexpected original venue clip member')
        new_name = alias + name[len(template_name):]
        directory.extend(struct.pack('>II', offset, size) + new_name.encode('ascii') + b'\0')
    first = min(offset for _, offset, _, _ in entries)
    last_name, _, _, last = entries[-1]
    original_end = last + len(last_name) + 9
    if (struct.unpack_from('>I', inner, 12)[0] != original_end or any(inner[original_end:first]) or
            16 + len(directory) > first):
        raise ValueError('renamed venue clip would move the native payload')
    renamed = bytearray(inner)
    struct.pack_into('>I', renamed, 12, 16 + len(directory))
    renamed[16:first] = directory + bytes(first - 16 - len(directory))
    return renamed


def picture(alias, template_name, texture, screens):
    source = f'screens/portrait/{template_name}.big'
    renamed = renamed_clip(unpack_refpack(screens[source]), template_name, alias)
    return refpack_store(big_replace(renamed, {alias + '.xsh': texture}))


def loading_caption(screens):
    # The original loading movie requests vn_ML_<physical FE + 1>. Reuse the
    # existing location's neutral Red Hook Tire Co. title with its native art.
    template, alias = f'vn_ML_{PRIMARY_FE + 1}', f'vn_ML_{NEW_FE + 1}'
    directory = 'screens/match/1_venue/'
    inner = unpack_refpack(screens[directory + template + '.big'])
    return {directory + alias + '.big': refpack_store(renamed_clip(inner, template, alias))}


def centered_photo(donor, stock):
    if donor.size != (128, 128) or stock.size != (256, 256):
        raise ValueError('unexpected Red Hook photo sizes')
    # Only use the unobstructed PSP picture. Keep the Xbox silhouette and
    # location label, including the tilted lower edge of the photo above it.
    photo = donor.crop((16, 15, 113, 87)).convert('RGB').resize((192, 146), Image.Resampling.LANCZOS)
    result = stock.copy()
    target = result.load()
    source = photo.load()
    for x in range(14, 212):
        bottom = round(156 + (x - 19) * 8 / 180)
        for y in range(9, bottom + 1):
            rgb = source[min(max(x - 18, 0), photo.width - 1), min(max(y - 15, 0), photo.height - 1)]
            target[x, y] = (*rgb, target[x, y][3])
    return result


def preview_atlas(image, template):
    atlas, _ = textures_with_attachments({
        'red_hook': dict(width=image.width, height=image.height, pixels=image.tobytes())
    }, template)
    offset, = struct.unpack_from('<I', atlas, 20)
    pixels_size = struct.unpack_from('<I', atlas, offset)[0] >> 8
    atlas = bytearray(atlas)
    atlas[12:16] = b'G355'
    atlas[16:20] = b'1   '
    atlas[offset + pixels_size + 84:offset + pixels_size + 88] = b'1   '
    if list(shpx_images(atlas))[0][1].tobytes() != image.tobytes():
        raise ValueError('private Red Hook preview raster differs')
    return bytes(atlas)


def patch_screens(screens_archive, stock_venue_archive, psp, manifest_path, append_members,
                  *, campaign_pair=False):
    screens = dict(archive_entries(screens_archive))
    base = unpack_refpack(screens[MOVIE])
    parts = dict(archive_entries(base))
    recipe = campaign_pair_movie if campaign_pair else pair_movie
    patched, constants, xy = recipe(parts['chsVenue.apt'], parts['chsVenue.const'])
    # Preserve the archive's physical member alignment. The native loader
    # also reads model and texture attachments directly from this BIG file.
    changed_movie = big_replace(base, {'chsVenue.apt': patched, 'chsVenue.const': constants})
    changed = big_replace(screens_archive, {MOVIE: refpack_store(changed_movie)})
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if manifest['iso_sha256'] != ISO_SHA:
        raise ValueError('unverified PSP source')
    photos = package(verified(psp / 'PSP_GAME/USRDIR/assets/maestro/venue_photo.gz', psp,
                              {row['path']: row for row in manifest['files']}))
    _, source = dictionary(photos['P_V_07A.txd'])
    frame = source['P_V_07A']
    image = Image.frombytes('RGBA', (frame['width'], frame['height']), frame['pixels'])
    venue = dict(archive_entries(stock_venue_archive))
    template = unpack_refpack(venue['V2BG_00A.xsh'])
    solo = dict(archive_entries(unpack_refpack(screens['screens/portrait/vp25.big'])))
    (_, stock_photo), = shpx_images(solo['vp25.xsh'])
    split_atlas = preview_atlas(image.resize((256, 256), Image.Resampling.LANCZOS), template)
    solo_atlas = preview_atlas(centered_photo(image, stock_photo), template)
    left = picture('vp25L', 'vp11L', solo['vp25.xsh'], screens)
    right = picture(f'vp{NEW_FE + 1}R', 'vp27R', split_atlas, screens)
    standalone = picture(f'vp{NEW_FE + 1}S', 'vp25', solo_atlas, screens)
    added = {'screens/portrait/vp25L.big': left, f'screens/portrait/vp{NEW_FE + 1}R.big': right,
             f'screens/portrait/vp{NEW_FE + 1}S.big': standalone}
    added.update(loading_caption(screens))
    new_archive = append_members(changed, added)
    expected = screens | {MOVIE: dict(archive_entries(changed))[MOVIE]} | added
    if dict(archive_entries(new_archive)) != expected:
        raise ValueError('map recipe changed an unrelated movie')
    return new_archive, dict(fe=NEW_FE, pin=PRIMARY_FE, position=xy,
                             archive_sha256=digest(new_archive), added=list(added),
                             apt_sha256=digest(patched), const_sha256=digest(constants))


def compose_campaign_screens(original, stock_venue_archive, psp, manifest_path,
                             append_members, policy):
    """Derive the complete phone and Map archive from the audited host input."""
    from djtt_native_map_transition import CURRENT_POLICY, patch_archive as patch_direct_map
    from djtt_native_phone_assets import patch_archive as patch_phone

    if digest(original) != ORIGINAL_SCREENS_SHA or policy not in (CAMPAIGN_DEFAULT, CAMPAIGN_PAIR):
        raise ValueError('unsupported Campaign venue frontend input')
    phone, phone_proof = patch_phone(original)
    if policy == CAMPAIGN_DEFAULT:
        result, map_proof = patch_direct_map(phone, policy=CURRENT_POLICY)
        # This proof is the exact old recipe and remains usable by the old
        # source callback and the existing direct-Map audit.
        phone_proof['native_map_transition'] = map_proof
    else:
        result, map_proof = patch_screens(phone, stock_venue_archive, psp, manifest_path,
                                          append_members, campaign_pair=True)
    phone_proof['patched_archive_sha256'] = digest(result)
    return result, dict(policy=policy, original_screens_sha256=ORIGINAL_SCREENS_SHA,
                        phone_asset=phone_proof, map_recipe=map_proof,
                        archive_sha256=digest(result))
