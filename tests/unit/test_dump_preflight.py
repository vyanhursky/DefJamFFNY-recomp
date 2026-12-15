"""Header-only acceptance cases for setup's dump selection check."""
import hashlib
import json
from pathlib import Path
import shutil
import struct

import pytest

from test_setup_engine import ROOT, engine, installer, load, payload


probe = load('dump_preflight', ROOT / 'scripts/dump_preflight.py')
XDVDFS = ROOT / 'tools/xboxrecomp/tools/xiso/xdvdfs.py'
SECTOR = 2048
requires_xiso = pytest.mark.skipif(not XDVDFS.is_file(), reason='requires recursive checkout')


def xbe(title_id=0x45410049, title='Header fixture', region=1):
    body = bytearray(0x200 + 0xa4)
    body[:4] = b'XBEH'
    struct.pack_into('<I', body, 0x104, 0x10000)
    struct.pack_into('<I', body, 0x118, 0x10200)
    struct.pack_into('<I', body, 0x208, title_id)
    name = title.encode('utf-16-le')
    body[0x20c:0x20c + len(name)] = name
    struct.pack_into('<I', body, 0x2a0, region)
    return body


@pytest.fixture
def manifest():
    return {'title_id': '0x45410049', 'required_paths': ['default.xbe'], 'expected_total_bytes_approx': 36 * SECTOR,
            'xbe': {'filename': 'default.xbe', 'size': len(xbe()), 'sha256': hashlib.sha256(xbe()).hexdigest()}}


def xbox_image(body, sectors=36, base=0):
    data = bytearray(base + sectors * SECTOR)
    descriptor = base + 32 * SECTOR
    data[descriptor:descriptor + 20] = b'MICROSOFT*XBOX*MEDIA'
    struct.pack_into('<II', data, descriptor + 20, 33, SECTOR)
    directory = base + 33 * SECTOR
    name = b'default.xbe'
    struct.pack_into('<HHIIBB', data, directory, 0, 0, 34, len(body), 0, len(name))
    data[directory + 14:directory + 14 + len(name)] = name
    offset = base + 34 * SECTOR
    data[offset:offset + len(body)] = body
    return data


def iso9660(name, folder=False, boot=b''):
    data = bytearray(21 * SECTOR)
    descriptor = 16 * SECTOR
    data[descriptor:descriptor + 7] = b'\x01CD001\x01'
    struct.pack_into('<H', data, descriptor + 128, SECTOR)
    struct.pack_into('<I', data, descriptor + 158, 19)
    struct.pack_into('<I', data, descriptor + 166, SECTOR)
    entry = 19 * SECTOR
    data[entry] = 33 + len(name) + (1 if len(name) % 2 == 0 else 0)
    struct.pack_into('<I', data, entry + 2, 20)
    struct.pack_into('<I', data, entry + 10, len(boot))
    data[entry + 25] = 2 if folder else 0
    data[entry + 32] = len(name)
    data[entry + 33:entry + 33 + len(name)] = name
    data[20 * SECTOR:20 * SECTOR + len(boot)] = boot
    return data


@pytest.mark.parametrize(('header', 'message'), [
    (b'PK\x03\x04', 'ZIP archive'),
    (b'PK\x05\x06', 'ZIP archive'),
    (b'7z\xbc\xaf\x27\x1c', '7z archive'),
    (b'Rar!\x1a\x07\x00', 'RAR archive'),
    (b'Rar!\x1a\x07\x01\x00', 'RAR archive'),
    (b'CCIM', 'compressed disc image (CCI)'),
    (b'CISO', 'compressed disc image (CSO)'),
    pytest.param(b'\0' * 28 + b'\xc2\x33\x9f\x3d', 'GameCube disc image', marks=requires_xiso),
    pytest.param(iso9660(b'PSP_GAME', folder=True), 'PSP disc image', marks=requires_xiso),
    pytest.param(iso9660(b'SYSTEM.CNF;1', boot=b'BOOT2 = cdrom0:\\SLUS_123.45;1\r\n'),
                 'PlayStation 2 disc image', marks=requires_xiso),
    pytest.param(iso9660(b'SYSTEM.CNF;1', boot=b'BOOT = cdrom:\\SLUS_123.45;1\r\n'),
                 'could not recognize', marks=requires_xiso),
    pytest.param(b'unknown', 'could not recognize', marks=requires_xiso),
])
def test_file_format_is_identified_by_contents(tmp_path, manifest, header, message):
    path = tmp_path / 'arbitrary-name.iso'
    path.write_bytes(header)
    with pytest.raises(probe.DumpProblem) as error:
        probe.check_dump(path, manifest, XDVDFS)
    assert message in str(error.value)


@pytest.mark.parametrize(('body', 'message'), [
    (xbe(title_id=1, title='Different Game'), '“Different Game”, a different Xbox game'),
    (xbe(region=4), 'European (PAL)'),
    (xbe(region=2), 'Japanese'),
    (xbe(title='Other Revision'), 'different or damaged game executable'),
])
@pytest.mark.parametrize('as_image', [False, pytest.param(True, marks=requires_xiso)])
def test_xbox_game_region_and_revision(tmp_path, manifest, body, message, as_image):
    if as_image:
        path = tmp_path / 'game.iso'
        path.write_bytes(xbox_image(body))
    else:
        path = tmp_path
        (path / 'default.xbe').write_bytes(body)
    with pytest.raises(probe.DumpProblem) as error:
        probe.check_dump(path, manifest, XDVDFS)
    assert message in str(error.value)


@requires_xiso
def test_xbox_images_supported_layouts_and_incomplete_image(tmp_path, manifest):
    path = tmp_path / 'game.iso'
    for base in (0, 0x30600):
        path.write_bytes(xbox_image(xbe(), base=base))
        probe.check_dump(path, manifest, XDVDFS)
        path.write_bytes(xbox_image(xbe(), sectors=35, base=base))
        with pytest.raises(probe.DumpProblem, match='image looks incomplete'):
            probe.check_dump(path, manifest, XDVDFS)
    path.write_bytes(xbox_image(xbe())[:33 * SECTOR])
    with pytest.raises(probe.DumpProblem, match='image looks incomplete') as error:
        probe.check_dump(path, manifest, XDVDFS)
    assert 'root directory extends' in error.value.detail


def test_folder_recommendation_and_incomplete_extraction(tmp_path, manifest):
    with pytest.raises(probe.DumpProblem, match='no default.xbe'):
        probe.check_dump(tmp_path, manifest, XDVDFS)
    inner = tmp_path / 'Game Dump'
    inner.mkdir()
    (inner / 'default.xbe').write_bytes(xbe())
    with pytest.raises(probe.DumpProblem, match='Choose the “Game Dump” folder'):
        probe.check_dump(tmp_path, manifest, XDVDFS)
    probe.check_dump(inner, manifest, XDVDFS)
    manifest['required_paths'].append('missing')
    with pytest.raises(probe.DumpProblem, match='missing files'):
        probe.check_dump(inner, manifest, XDVDFS)


def test_select_and_silent_share_message_and_exit_code(tmp_path, manifest, capsys, monkeypatch):
    folder = payload(tmp_path)
    source = folder / 'source'
    script = source / 'scripts/dump_preflight.py'
    shutil.copyfile(ROOT / 'scripts/dump_preflight.py', script)
    dump_manifest = source / 'config/dump-manifest.json'
    dump_manifest.write_text(json.dumps(manifest))
    fingerprint = folder / 'manifest.json'
    inventory = json.loads(fingerprint.read_text())
    for path in (script, dump_manifest):
        inventory['files'][path.relative_to(folder).as_posix()] = engine.digest(path)
    engine.write_json(fingerprint, inventory)
    archive = tmp_path / 'wrong.iso'
    archive.write_bytes(b'PK\x03\x04')
    status, log = tmp_path / 'probe.txt', tmp_path / 'diagnostics.txt'
    args = ['--payload', str(folder), '--dump', str(archive)]
    assert engine.main([*args, '--check-dump', '--status-file', str(status), '--log', str(log)]) == 2
    selected = status.read_text(encoding='utf-8')
    assert 'ZIP archive' in selected
    capsys.readouterr()
    monkeypatch.setattr(engine.Engine, 'execute', lambda self: pytest.fail('Setup ran for an invalid dump'))
    assert engine.main([*args, '--silent', '--install-dir', str(tmp_path / 'app'),
                        '--data-dir', str(tmp_path / 'data')]) == 2
    assert capsys.readouterr().err.strip() == 'Setup stopped: ' + selected
    assert 'Details: ZIP file signature' in log.read_text()
    assert not (tmp_path / 'data').exists()


@pytest.mark.parametrize('legacy', [True, False])
def test_different_extraction_explains_how_to_reuse_or_keep_saves(tmp_path, legacy):
    setup = installer(tmp_path)
    setup.extract()
    if legacy:
        state = setup.data / 'extraction-state.json'
        recorded = json.loads(state.read_text())
        del recorded['source_name']
        engine.write_json(state, recorded)
    new_dump = tmp_path / 'other-dump'
    shutil.copytree(setup.dump, new_dump)
    (new_dump / 'other.txt').write_text('different bytes')
    setup.dump = new_dump
    with pytest.raises(engine.SetupError) as error:
        setup.extract()
    message = str(error.value)
    assert 'the original disc image or extracted folder' in message if legacy else '“dump”' in message
    assert 'again to reuse this data folder and keep your saves' in message
    assert 'new data folder' in message and 'Your saves stay in the old data folder' in message
    assert error.value.code == 2
    assert (setup.data / 'extracted/other.txt').read_bytes() == b'files'
