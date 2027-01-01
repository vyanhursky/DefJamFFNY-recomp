"""Synthetic coverage of the signed CAF photo and native result archive recipes."""

from pathlib import Path
import struct
import sys

from PIL import Image
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))

import djtt_native_results_assets as results
from djtt_native_cap_photo import FILE_DELTA, PHOTOS, dialogue_portrait, _save
from djtt_native_phone_assets import big
from djtt_story_campaign import digest
from hd_assets import archive_entries, unpack_refpack
from langpack import refpack_store
from test_djtt_native_save_journal import profile


def test_dialogue_uses_signed_headshot_and_preserves_side_orientation():
    raw = bytearray(profile())
    _, start, palette, _ = PHOTOS['small']
    # The 32x32 Morton stream stores its four 16x16 quadrants contiguously.
    raw[FILE_DELTA + start:FILE_DELTA + palette] = bytes([1] * 256 + [2] * 256 + [0] * 512)
    raw[FILE_DELTA + palette + 4:FILE_DELTA + palette + 12] = bytes((0, 0, 255, 255, 0, 255, 0, 255))
    _, start, palette, _ = PHOTOS['large']
    raw[FILE_DELTA + start:FILE_DELTA + palette] = bytes([1]) * (palette - start)
    raw[FILE_DELTA + palette + 4:FILE_DELTA + palette + 8] = bytes((255, 0, 0, 255))
    signed = _save.resign(raw, _save.PORT_KEY)

    left, right = (dialogue_portrait(signed, side) for side in (0, 1))
    assert left['evidence']['photo'] == 'small'
    assert left['evidence']['native_profile_sha256'] == digest(signed)
    assert (left['width'], left['height']) == (128, 135)
    image = Image.frombytes('RGBA', (128, 135), left['pixels'])
    assert image.getpixel((16, 32)) == (255, 0, 0, 255)
    assert image.getpixel((112, 32)) == (0, 255, 0, 255)
    assert image.getpixel((16, 100)) == (0, 0, 0, 0)
    assert image.transpose(Image.Transpose.FLIP_LEFT_RIGHT).tobytes() == right['pixels']

    tampered = bytearray(signed)
    tampered[FILE_DELTA + PHOTOS['small'][1]] ^= 1
    with pytest.raises(ValueError, match='signatures'):
        dialogue_portrait(bytes(tampered), 0)


def test_dialogue_omits_an_empty_headshot():
    assert dialogue_portrait(profile(), 0) is None


@pytest.mark.parametrize('cache_kind', ('missing', 'exact', 'collision', 'truncated', 'empty'))
def test_dialogue_uses_only_a_valid_matching_expanded_headshot(tmp_path, cache_kind):
    raw = bytearray(profile())
    _, start, palette, end = PHOTOS['small']
    raw[FILE_DELTA + start:FILE_DELTA + palette] = bytes([1]) * 1024
    raw[FILE_DELTA + palette + 4:FILE_DELTA + palette + 8] = bytes((0, 0, 255, 255))
    signed = _save.resign(raw, _save.PORT_KEY)
    key = signed[FILE_DELTA + start:FILE_DELTA + end]
    bgra = bytes((255, 0, 0, 255)) * (96 * 96)
    if cache_kind == 'collision':
        key = bytes(len(key))
    elif cache_kind == 'truncated':
        bgra = bgra[:-4]
    elif cache_kind == 'empty':
        bgra = bytes(len(bgra))
    if cache_kind != 'missing':
        (tmp_path / '32-109.bgra').write_bytes(key + bgra)

    portrait = dialogue_portrait(signed, 0, cache=tmp_path)
    image = Image.frombytes('RGBA', (128, 135), portrait['pixels'])
    if cache_kind == 'exact':
        assert portrait['evidence']['source_size'] == 96
        assert image.getpixel((64, 64)) == (0, 0, 255, 255)
    else:
        assert portrait['evidence']['source_size'] == 32
        assert image.getpixel((64, 64)) == (255, 0, 0, 255)


def test_results_aliases_only_the_caf_branch_and_aligns_its_controller(monkeypatch):
    source = {}
    apt_pins, model_pins = [], []
    const = b'original CAF thumbnail constants'
    for index in range(1, 5):
        key = f'herothumb{index}'
        movie = bytearray(368)
        struct.pack_into('<6f', movie, results.HERO_PLACEMENT + 16, 1, 0, 0, 1, 0.5, 0.5)
        controller_name = f'{key}ctrl'.encode()
        movie[-len(controller_name):] = controller_name
        model = bytearray(2150)
        struct.pack_into('<6f', model, results.HERO_BOX, *results.HERO_BOUNDS)
        struct.pack_into('<8f', model, results.HERO_MODEL + 108, -0.5, -0.5, 0, 1, 36, 36, 0, 1)
        apt_pins.append(digest(movie))
        model_pins.append(digest(model))
        source[f'screens/thumbs/{key}.big'] = refpack_store(big((
            (f'{key}.apt', bytes(movie)), (f'{key}.const', const), (f'{key}.o', bytes(model)))))
    monkeypatch.setattr(results, 'THUMB_APT', apt_pins)
    monkeypatch.setattr(results, 'THUMB_MODEL', model_pins)
    monkeypatch.setattr(results, 'THUMB_CONST', digest(const))
    monkeypatch.setattr(results, 'patch_movie', lambda apt, _, dual: (apt + b' wrapped', {'dual': dual}))
    cpu = b'portrait/t_MS/t_MS_\0_2p.swf\0'
    for participants in (1, 2, 3, 4):
        key = f'matchSm{participants}'
        source[f'screens/battle/{key}.big'] = refpack_store(big((
            (f'{key}.apt', b'native result movie'), (f'{key}.const', results.HERO_PREFIX + cpu),
            (f'{key}.o', b'original result model'))))
    output, proof = results.patch_archive(big(source.items()))
    members = dict(archive_entries(output))
    assert proof['caf_portraits']['edge'] == 44
    assert {path for path, old in source.items() if members[path] != old} == {
        'screens/battle/matchSm1.big', 'screens/battle/matchSm2.big'}
    for participants in (1, 2):
        key = f'matchSm{participants}'
        entries = dict(archive_entries(unpack_refpack(members[f'screens/battle/{key}.big'])))
        assert entries[f'{key}.apt'] == b'native result movie wrapped'
        assert entries[f'{key}.const'] == results.RESULT_PREFIX + cpu
        assert entries[f'{key}.o'] == b'original result model'
    for index in range(1, 5):
        key = f'djttthumb{index}'
        entries = dict(archive_entries(unpack_refpack(members[f'screens/thumbs/{key}.big'])))
        assert entries[f'{key}.apt'].endswith(f'herothumb{index}ctrl'.encode())
        assert entries[f'{key}.const'] == const
        assert struct.unpack_from('<6f', entries[f'{key}.apt'], results.HERO_PLACEMENT + 16) == (1, 0, 0, 1, 0, 0)
        model = entries[f'{key}.o']
        assert struct.unpack_from('<8f', model, results.HERO_MODEL + 108) == (0, 0, 0, 1, 44, 44, 0, 1)
        assert struct.unpack_from('<6f', model, results.HERO_BOX) == (0, 0, 0, 44, 44, 0)
