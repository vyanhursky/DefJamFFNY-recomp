#!/usr/bin/env python3
"""Inspect native CAF photos or create a private photo-only copied profile.

Uses original native Wardrobe snapshots, never source artwork or a substitute
face. This tool does not alter a campaign checkpoint, clothing, stats or saves
in place. Native photo quality still requires an observed game render.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

LAYOUT = 'djffny-native-caf-photo-1'
FILE_DELTA = 0x80
PROFILE_BYTES = 0x5990
PHOTOS = {'small': (32, 0x18a, 0x58a, 0x98a),
          'large': (128, 0x98a, 0x498a, 0x4d8a)}
PHOTO_LOW = FILE_DELTA + PHOTOS['small'][1]
PHOTO_HIGH = FILE_DELTA + PHOTOS['large'][3]
_spec = importlib.util.spec_from_file_location('djtt_photo_save_import', Path(__file__).with_name('save-import.py'))
_save = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_save)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def validate(raw):
    if len(raw) != PROFILE_BYTES or _save.header_fault(raw) is not None:
        raise ValueError('native CAF profile shape differs')
    if not all(_save.signatures_ok(raw, _save.PORT_KEY)):
        raise ValueError('native CAF port signatures differ')
    name = raw[FILE_DELTA + 0xc:FILE_DELTA + 0xc + 32].split(b'\0', 1)[0]
    if not name or any(c < 32 or c > 126 for c in name):
        raise ValueError('native CAF profile name differs')
    return name.decode('ascii')


def photo_rgba(raw, kind):
    validate(raw)
    size, start, palette, end = PHOTOS[kind]
    indices = raw[FILE_DELTA + start:FILE_DELTA + palette]
    colors = raw[FILE_DELTA + palette:FILE_DELTA + end]
    # Both native 8-bit rasters use Xbox Morton ordering. Palette words are
    # ARGB8888, stored little-endian BGRA; retain their original alpha.
    spread = [sum(((n >> bit) & 1) << (2 * bit) for bit in range(size.bit_length() - 1))
              for n in range(size)]
    out = bytearray()
    for y in range(size):
        for x in range(size):
            index = indices[spread[x] | (spread[y] << 1)]
            b, g, r, a = colors[4 * index:4 * index + 4]
            out.extend((r, g, b, a))
    return size, bytes(out)


def dialogue_portrait(raw, side):
    """Use the installed character's original signed, native CAF photograph."""
    from PIL import Image
    name=validate(raw)
    size,rgba=photo_rgba(raw,'large')
    portrait=Image.frombytes('RGBA',(size,size),rgba)
    if side:
        portrait=portrait.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    canvas=Image.new('RGBA',(128,135))
    canvas.alpha_composite(portrait,(0,7))
    pixels=canvas.tobytes()
    return dict(width=128,height=135,pixels=pixels,portrait=True,evidence=dict(
        schema='djtt-native-caf-dialogue-photo-1',name=name,side=side,
        native_profile_sha256=sha(raw),rgba_sha256=sha(pixels)))


def inspect(raw):
    name = validate(raw)
    rows = {}
    for kind, (size, start, palette, end) in PHOTOS.items():
        region = raw[FILE_DELTA + start:FILE_DELTA + end]
        _, rgba = photo_rgba(raw, kind)
        rows[kind] = dict(size=size, memory_offsets=[start, end],
            file_offsets=[FILE_DELTA + start, FILE_DELTA + end],
            encoded_sha256=sha(region), rgba_sha256=sha(rgba),
            nonzero_bytes=sum(bool(b) for b in region),
            nontransparent_pixels=sum(bool(a) for a in rgba[3::4]))
    return dict(schema=LAYOUT, name=name, file_sha256=sha(raw),
        file_to_memory_delta=FILE_DELTA, photos=rows)


def copy_photos(original, snapshot):
    if validate(original) != validate(snapshot):
        raise ValueError('native CAF photo names differ')
    out = bytearray(original)
    out[PHOTO_LOW:PHOTO_HIGH] = snapshot[PHOTO_LOW:PHOTO_HIGH]
    out = _save.resign(out, _save.PORT_KEY)
    if (len(out) != len(original) or out[_save.HEADER:PHOTO_LOW] != original[_save.HEADER:PHOTO_LOW]
            or out[PHOTO_HIGH:] != original[PHOTO_HIGH:]):
        raise ValueError('photo copy changed nonphoto payload')
    validate(out)
    proof = dict(schema=LAYOUT, original_sha256=sha(original),
        snapshot_sha256=sha(snapshot), derived_sha256=sha(out),
        file_to_memory_delta=FILE_DELTA, changed_photo_file_range=[PHOTO_LOW, PHOTO_HIGH],
        nonphoto_payload_identical=True, signatures_valid=True,
        scope='Private photo-only copy plus recomputed header signatures. Same profile name is required; snapshot/body provenance and rendered quality remain separate qualifications.')
    return out, proof


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('profile', type=Path)
    p.add_argument('--snapshot', type=Path)
    p.add_argument('--out', type=Path)
    p.add_argument('--png-dir', type=Path)
    args = p.parse_args()
    if bool(args.snapshot) != bool(args.out):
        p.error('--snapshot and --out must be supplied together')
    raw = args.profile.read_bytes()
    report = inspect(raw)
    from djtt_animation import private_output
    from djtt_story_campaign import write_once, json_bytes
    if args.snapshot:
        out = private_output(args.out)
        if out.exists() or out.with_name(out.name + '.json').exists():
            raise ValueError('photo copy output already exists')
        raw, proof = copy_photos(raw, args.snapshot.read_bytes())
        out.parent.mkdir(parents=True, exist_ok=True)
        write_once(out, raw)
        write_once(out.with_name(out.name + '.json'), json_bytes(proof))
        report = dict(inspect(raw), derivation=proof)
    if args.png_dir:
        folder = private_output(args.png_dir)
        if folder.exists():
            raise ValueError('photo PNG directory already exists')
        from PIL import Image
        folder.mkdir(parents=True)
        for kind in PHOTOS:
            size, rgba = photo_rgba(raw, kind)
            Image.frombytes('RGBA', (size, size), rgba).save(folder / (kind + '.png'))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
