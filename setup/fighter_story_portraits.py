"""Compose Story opponent artwork from verified fighter presentation resources."""

import hashlib
import io
from pathlib import PurePosixPath

from PIL import Image, ImageDraw, ImageFont, ImageOps

from fighter_archive import Archive, store
from fighter_assets import unpack
from fighter_caf_portrait import compile_png, layout, tiles
from fighter_portrait import UITextures, variant_path
from fighter_ui_art import _retail_tile
from fighter_ui_model import UIModel
from fighter_resource_files import require

# These original movies have verified, fixed texture layouts for every player count.
TEMPLATE_FIGHTER = 47
THUMB_PREFIX = 'screens/portrait/t_CO/t_CO_'


def movie(archive, path):
    return Archive(unpack(archive.read(path))), PurePosixPath(path).stem


def model(inner, stem):
    raw = unpack(inner.read(stem + '.o'))
    return UIModel(raw, hashlib.sha256(raw).hexdigest())


def emit(inner, stem, destination, texture):
    new = PurePosixPath(destination).stem
    expected = {stem + suffix for suffix in ('.apt', '.const', '.o', '.xsh')}
    require({entry.name for entry in inner.entries} == expected, 'Unsupported Story portrait envelope')
    require(not any(stem.encode('ascii') in inner.read(name) for name in expected),
            'Story portrait template has embedded filenames')
    return store(inner.compose(replacements={stem + '.xsh': texture},
                               renames={name: new + name[len(stem):] for name in expected}))


def portrait(archive, selection, role):
    path, stem = variant_path(role, selection)
    inner, _ = movie(archive, path)
    texture = UITextures(unpack(inner.read(stem + '.xsh')))
    rows = tiles(model(inner, stem), texture)
    width, height, crops = layout(rows)
    canvas = Image.new('RGBA', (width, height))
    for index, row in rows.items():
        x1, y1, x2, y2 = crops[index]
        canvas.paste(_retail_tile(texture, row['image']).crop((0, 0, x2-x1, y2-y1)), (x1, y1))
    return canvas


def thumbnail(inner, stem, icon):
    texture = UITextures(unpack(inner.read(stem + '.xsh')))
    rows = tiles(model(inner, stem), texture)
    require(set(rows) == {1, 3}, 'Unsupported Story thumbnail states')
    output = bytearray(texture.data)
    for index, row in rows.items():
        target = row['image']
        require(target['kind'] == 0x62 and not target['swizzled'], 'Unsupported Story thumbnail texture')
        picture = ImageOps.fit(icon, row['logical'], Image.Resampling.LANCZOS)
        if index == 3:
            tinted = ImageOps.colorize(ImageOps.grayscale(picture), '#372715', '#e0c39b').convert('RGBA')
            tinted.putalpha(picture.getchannel('A'))
            picture = tinted
        canvas = Image.new('RGBA', (target['width'], target['height']))
        canvas.paste(picture)
        stream = io.BytesIO()
        canvas.save(stream, format='DDS', pixel_format='DXT5')
        pixels = stream.getvalue()[128:]
        require(len(pixels) == target['pixels_bytes'], 'Story thumbnail encoder layout differs')
        start = target['pixels_offset']
        output[start:start + len(pixels)] = pixels
    return bytes(output)


def name_image(label, size):
    canvas = Image.new('RGBA', size)
    label = ' '.join(label.split()).upper()
    font = ImageFont.load_default(size=max(12, size[1] - 9))
    left, top, right, bottom = font.getbbox(label, stroke_width=1)
    text = Image.new('RGBA', (max(1, right-left), max(1, bottom-top)))
    ImageDraw.Draw(text).text((-left, -top), label, font=font, fill='#f4dfad',
                              stroke_width=1, stroke_fill='#24140e')
    text.thumbnail((size[0] - 4, size[1] - 4), Image.Resampling.LANCZOS)
    canvas.paste(text, ((size[0] - text.width)//2, (size[1] - text.height)//2))
    return canvas


def compose_story_portraits(archive, names, donor_artwork):
    additions, replacements = {}, {}
    if not names:
        return additions, replacements
    template, stem = movie(archive, f'{THUMB_PREFIX}{TEMPLATE_FIGHTER}.big')
    for selection, label in names.items():
        fallback = donor_artwork.get(selection, ())
        path = f'{THUMB_PREFIX}{selection}.big'
        require(path.lower() not in archive.by_name, 'Story thumbnail destination already owned')
        icon_role = 'selector_2p' if 'result_2p' in fallback else 'result_2p'
        icon = portrait(archive, selection, icon_role)
        additions[path] = emit(template, stem, path, thumbnail(template, stem, icon))
        roles = ['selector_logo_2p']
        roles.extend(f'{role}_{count}p' for count in (2, 3, 4) for role in ('loading', 'loading_logo'))
        for role in roles:
            path, _ = variant_path(role, selection)
            present = path.lower() in archive.by_name
            if present and role not in fallback:
                continue
            # Fill missing art and PNG roles that otherwise display a donor's name or face.
            template_path, _ = variant_path(role, TEMPLATE_FIGHTER)
            inner, original_stem = movie(archive, template_path)
            xsh = unpack(inner.read(original_stem + '.xsh'))
            original_model = model(inner, original_stem)
            if '_logo_' in role:
                width, height, _ = layout(tiles(original_model, UITextures(xsh)))
                image = name_image(label, (width, height))
            else:
                image = portrait(archive, selection, role.replace('loading', 'selector'))
            compiled, _ = compile_png(xsh, original_model, image)
            output = replacements if present else additions
            output[path] = emit(inner, original_stem, path, compiled)
    return additions, replacements
