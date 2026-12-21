import hashlib
import struct
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'setup'))
from fighter_studio_import import apply_delta, gameplay_components, write_zip
from fighter_registry import components


def hash_bytes(data):
    return hashlib.sha256(data).digest()


def test_delta_validates_and_reconstructs_copy_literal_copy():
    source, result = b'abcxyz', b'abc-xyz'
    original_hash, result_hash = hash_bytes(source), hash_bytes(result)
    header = b'FFDL\x01\0\0\0' + original_hash + result_hash + struct.pack('<I', len(result))
    patch = (header + b'\x01' + struct.pack('<II', 0, 3) + b'\x02' + struct.pack('<I', 1) + b'-'
             + b'\x01' + struct.pack('<II', 3, 3))
    declaration = dict(original_sha256=original_hash.hex(), result_sha256=result_hash.hex(), result_size=len(result))
    assert apply_delta(source, patch, declaration) == result
    with pytest.raises(ValueError, match='Retail donor member hash'):
        apply_delta(b'abcdef', patch, declaration)
    with pytest.raises(ValueError, match='out of bounds'):
        apply_delta(source, patch[:-8] + struct.pack('<II', 4, 3), declaration)
    with pytest.raises(ValueError, match='failed its hash'):
        apply_delta(source, patch.replace(b'-', b'+'), declaration)


def test_raw_toughness_and_menu_display_are_separate():
    raw = dict(upper=8, lower=7, speed=9, toughness=15, health=9, grapple=0, charisma=10)
    op = {'gameplay': {'version': 1, 'stats': raw, 'blazins': [39, 4, 39, 39]}}
    mapped, fallback = gameplay_components(op, False)
    components(mapped)
    assert mapped['battle_stats']['values']['toughness'] == 15
    assert mapped['battle_stats']['bars'] == dict(upper=40, lower=35, speed=45, toughness=50, health=45, charisma=50)
    assert fallback == ['retail Blazin choices']
    assert gameplay_components(op, True) == ({}, ['outfit battle stats', 'retail Blazin choices'])


def test_native_zip_has_one_root_and_never_overwrites(tmp_path):
    folder = tmp_path / 'studio-test'
    folder.mkdir()
    (folder / 'fighters.json').write_text('{}', encoding='utf-8')
    output = tmp_path / 'export.zip'
    write_zip(folder, output)
    with zipfile.ZipFile(output) as archive:
        assert archive.namelist() == ['studio-test/fighters.json']
    before = output.read_bytes()
    with pytest.raises(FileExistsError):
        write_zip(folder, output)
    assert output.read_bytes() == before
