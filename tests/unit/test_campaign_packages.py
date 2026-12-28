"""Synthetic campaign packages through the real local and signed install paths."""
import hashlib
import json
import struct
import zipfile

import pytest

from test_mod_manager import manager, mods, package, signed  # noqa: F401
from test_mod_thunderstore import storefront


def campaign(name='harbor', release='1.0.0'):
    pack = dict(schema=1, id=name, name='Harbor Cup', version=release, adapter='story-v1',
                data=dict(start='pier', fights={
                    'pier': dict(title='At the pier', opponent='rival', venue='dock', win='final', loss='retry'),
                    'final': dict(title='Final', opponent='champion', venue='gym', win='end', loss='pier')}))
    if name == 'djtt':
        pack.update(name='The Takeover', adapter='takeover-v1', data={'edition': 'usa'})
    return pack


def archive(tmp, pack, root=None, extra=None):
    root = root or pack['id']
    path, row = package(tmp, root, pack['version'])
    entry = row['versions'][0]
    entry['capabilities'] = ['campaigns-v1', 'campaign-' + pack['adapter']]
    files = {'campaign.json': json.dumps(pack).encode(), **(extra or {})}
    with zipfile.ZipFile(path, 'w') as z:
        for name, data in files.items():
            z.writestr(root + '/' + name, data)
    entry['archive'].update(size=path.stat().st_size, sha256=mods.sha(path),
                            unpacked_size=sum(map(len, files.values())), file_count=len(files))
    return path, row


@pytest.fixture
def host(manager):
    m, key = manager
    m.capabilities.update(('campaigns-v1', 'campaign-story-v1', 'campaign-takeover-v1'))
    return m, key


def synthetic_disc(tmp_path, monkeypatch):
    """One tiny ISO directory chain and a dummy record, no title bytes."""
    source = mods.takeover_source
    block = source.SECTOR
    image = bytearray(21 * block)
    image[16 * block:16 * block + 7] = b'\x01CD001\x01'
    struct.pack_into('<H', image, 16 * block + 128, block)

    def record(at, name, sector, size, flags):
        image[at] = 33 + len(name)
        struct.pack_into('<I', image, at + 2, sector)
        struct.pack_into('<I', image, at + 10, size)
        image[at + 25] = flags
        image[at + 32] = len(name)
        image[at + 33:at + 33 + len(name)] = name

    record(16 * block + 156, b'\x00', 17, block, 2)
    record(17 * block, b'PSP_GAME', 18, block, 2)
    record(18 * block, b'SYSDIR', 19, block, 2)
    record(19 * block, b'BOOT.BIN;1', 20, 4, 0)
    image[20 * block:20 * block + 4] = b'test'
    iso = tmp_path / 'Sample Disc.iso'
    iso.write_bytes(image)
    monkeypatch.setattr(source, 'ISO_SIZE', len(image))
    monkeypatch.setattr(source, 'ISO_SHA', mods.sha(iso))
    raw = source.manifest_bytes(dict(iso_sha256=mods.sha(iso), files=[
        dict(path=source.BOOT, size=4, sha256=hashlib.sha256(b'test').hexdigest())]))
    monkeypatch.setattr(source, 'INVENTORY_SHA', hashlib.sha256(raw).hexdigest())
    return iso


def test_two_independent_campaigns_and_local_reinstall(host, tmp_path, monkeypatch):
    m, key = host
    path, row = storefront(*archive(tmp_path, campaign('djtt')))
    signed(m, key, [row])
    m.install('djtt', archive_path=path)
    local, _ = archive(tmp_path, campaign())
    m.install_local(local)
    assert not m.state().get('campaigns')
    with pytest.raises(ValueError, match='Missing Takeover'):
        m.activate_campaign('djtt', True)
    m.import_takeover(synthetic_disc(tmp_path, monkeypatch))
    prepared = []
    monkeypatch.setattr(m, 'prepare_takeover', prepared.append)
    for name in ('djtt', 'harbor'):
        m.activate_campaign(name, True)
    assert prepared == [m.data / 'cache/takeover-source' / mods.takeover_source.INVENTORY_SHA]
    m.view()
    view = (m.root / 'view.ini').read_text()
    assert view.count('category=campaigns') == 3 and view.count('enabled=1') == 2
    assert m.state()['campaigns'] == ['djtt', 'harbor']
    save = m.data / 'campaigns' / 'harbor' / 'save'
    save.parent.mkdir(parents=True)
    save.write_bytes(b'test')
    update, _ = archive(tmp_path, campaign(release='1.1.0'))
    m.install_local(update)
    assert m.state()['installed']['harbor']['version'] == '1.1.0'
    m.rollback('harbor')
    assert m.state()['installed']['harbor']['version'] == '1.0.0'
    assert m.state()['campaigns'] == ['djtt', 'harbor']
    m.activate_campaign('harbor', False)
    m.remove('harbor')
    m.install_local(local)
    assert m.state()['campaigns'] == ['djtt']
    assert save.read_bytes() == b'test'


def test_source_import_and_activation_fail_closed(host, tmp_path, monkeypatch):
    m, _ = host
    m.install_local(archive(tmp_path, campaign('djtt'))[0])
    iso = synthetic_disc(tmp_path, monkeypatch)
    source = mods.takeover_source
    root = m.data / 'cache/takeover-source' / source.INVENTORY_SHA
    original = iso.read_bytes()
    iso.write_bytes(original[:-1] + b'x')
    with pytest.raises(ValueError, match='differs'):
        m.import_takeover(iso)
    assert not root.exists()
    iso.write_bytes(original)
    m.import_takeover(iso)
    m.import_takeover(iso)
    (root / source.BOOT).write_bytes(b'edit')
    with pytest.raises(ValueError, match='changed'):
        m.activate_campaign('djtt', True)
    assert not m.state().get('campaigns')


def test_interrupted_removal_reinstall(host, tmp_path, monkeypatch):
    m, _ = host
    path, _ = archive(tmp_path, campaign())
    m.install_local(path)
    m.activate_campaign('harbor', True)
    with monkeypatch.context() as patch:
        def power_cut(*args):
            raise OSError('interrupted')
        patch.setattr(m, 'retire_backup', power_cut)
        with pytest.raises(OSError, match='interrupted'):
            m.remove('harbor')
    m.recover()
    m.install_local(path)
    assert not m.state()['campaigns']


@pytest.mark.parametrize('extra', ['worker.py', 'fighters.json', 'language.ini', 'clothing.json',
                                   'art.png', 'assets/BOOT.BIN', 'manifest.ini'])
def test_campaign_rejects_extra_files(host, tmp_path, extra):
    m, _ = host
    path, _ = archive(tmp_path, campaign(), extra={extra: b'test'})
    with pytest.raises(ValueError):
        m.install_local(path)
    assert not m.state()['installed']


@pytest.mark.parametrize('change', [
    lambda p: p.update(schema=True),
    lambda p: p.update(id='djtt'),
    lambda p: p.update(id='another'),
    lambda p: p.update(worker='worker.py'),
    lambda p: p['data']['fights']['pier'].update(win='missing'),
    lambda p: p['data']['fights']['final'].update(win='pier'),
    lambda p: p['data']['fights']['pier'].update(win='end'),
    lambda p: p['data']['fights']['pier'].update(venue='../outside'),
])
def test_bad_update_preserves_original(host, tmp_path, change):
    m, _ = host
    path, _ = archive(tmp_path, campaign())
    m.install_local(path)
    m.activate_campaign('harbor', True)
    old = m.state()
    bad = campaign(release='1.1.0')
    change(bad)
    update, _ = archive(tmp_path, bad, root='harbor')
    with pytest.raises(ValueError):
        m.install_local(update)
    assert m.state() == old
    assert m.unchanged(m.mods / 'harbor', old['installed']['harbor'])


def test_game_capability_and_store_version(manager, tmp_path):
    m, key = manager
    path, row = storefront(*archive(tmp_path, campaign()), version='2.0.0')
    signed(m, key, [row])
    with pytest.raises(ValueError, match='compatible'):
        m.install('harbor', archive_path=path)
    with pytest.raises(ValueError, match='Thunderstore'):
        m.install_local(path)
    path, _ = archive(tmp_path, campaign())
    with pytest.raises(ValueError, match='adapter'):
        m.install_local(path)


def test_edited_pack_cannot_be_enabled(host, tmp_path):
    m, _ = host
    path, _ = archive(tmp_path, campaign())
    m.install_local(path)
    (m.mods / 'harbor' / 'campaign.json').write_text('{}')
    with pytest.raises(ValueError, match='changed'):
        m.activate_campaign('harbor', True)
    assert not m.state().get('campaigns')

def test_takeover_preparation_failure_and_reuse(host, tmp_path, monkeypatch):
    m, _ = host
    m.install_local(archive(tmp_path, campaign('djtt'))[0])
    m.import_takeover(synthetic_disc(tmp_path, monkeypatch))
    monkeypatch.delenv('DEFJAM_INSTALL_DIR', raising=False)
    monkeypatch.setenv('RECOMP_DJTT_TRUSTED_PYTHON', mods.sys.executable)
    monkeypatch.setenv('RECOMP_DJTT_FFMPEG', mods.sys.executable)
    selector = m.data / 'campaigns/djtt/runtime.ini'
    calls = []

    def prepare(args, **kwargs):
        calls.append(args)
        if len(calls) == 1:
            return mods.subprocess.CompletedProcess(args, 1, stderr=b'Unusable source')
        selector.parent.mkdir(parents=True, exist_ok=True)
        selector.write_bytes(b'example')
        return mods.subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(mods.subprocess, 'run', prepare)
    with pytest.raises(mods.ModError, match='Unusable source'):
        m.activate_campaign('djtt', True)
    assert not m.state().get('campaigns')
    m.activate_campaign('djtt', True)
    m.activate_campaign('djtt', False)
    assert 'enabled=0' in (m.root / 'view.ini').read_text()
    m.activate_campaign('djtt', True)
    assert len(calls) == 2
    selector.write_bytes(b'changed')
    m.activate_campaign('djtt', True)
    assert len(calls) == 3
