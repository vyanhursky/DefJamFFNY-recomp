"""Thunderstore packages: storefront files beside the pack folder, opted in per catalogue version."""
import io
import json
import zipfile

import pytest
from PIL import Image

from test_mod_manager import manager, mods, package, signed  # noqa: F401 (fixture)


def icon(size=256):
    content = io.BytesIO()
    Image.new('RGBA', (size, size), 'black').save(content, format='PNG')
    return content.getvalue()


def storefront(path, row, version='1.0.0', **override):
    """Rewrite a synthetic pack ZIP as a Thunderstore upload and opt its catalogue version in."""
    manifest = dict(name='Paper_Test', version_number=version, website_url='', description='Synthetic',
                    dependencies=[])
    extra = {'manifest.json': json.dumps(manifest).encode(), 'README.md': b'# Paper\n', 'icon.png': icon()}
    extra.update(override)
    with zipfile.ZipFile(path) as bundle:
        files = {r.filename: bundle.read(r) for r in bundle.infolist()}
    with zipfile.ZipFile(path, 'w') as bundle:
        for name, data in {**extra, **files}.items():
            if data is not None:
                bundle.writestr(name, data)
    entry = row['versions'][0]
    entry['archive'].update(size=path.stat().st_size, sha256=mods.sha(path))
    entry['capabilities'].append(mods.STOREFRONT)
    return path, row


def test_catalogue_install_skips_storefront_files(manager, tmp_path):
    manager, key = manager
    source, row = storefront(*package(tmp_path), **{'CHANGELOG.md': b'## 1.0.0\n'})
    signed(manager, key, [row])
    manager.install('paper', archive_path=source)
    installed = sorted(p.relative_to(manager.mods).as_posix() for p in manager.mods.rglob('*') if p.is_file())
    assert installed == ['paper/manifest.ini', 'paper/textures/test.png']


def test_older_helper_never_offers_a_storefront_version(manager, tmp_path):
    manager, key = manager
    source, row = storefront(*package(tmp_path))
    signed(manager, key, [row])
    manager.capabilities.discard(mods.STOREFRONT)  # what a helper without this support advertises
    with pytest.raises(ValueError, match='compatible'):
        manager.install('paper', archive_path=source)


def test_storefront_files_need_the_capability(manager, tmp_path):
    manager, key = manager
    source, row = storefront(*package(tmp_path))
    row['versions'][0]['capabilities'].remove(mods.STOREFRONT)
    signed(manager, key, [row])
    with pytest.raises(ValueError, match='archive root'):
        manager.install('paper', archive_path=source)


@pytest.mark.parametrize('override, message', [
    ({'manifest.json': None}, 'missing manifest.json'),
    ({'icon.png': None}, 'missing icon.png'),
    ({'icon.png': icon(128)}, '256x256'),
    ({'manifest.json': b'{"name": "x"}'}, 'manifest.json needs'),
    ({'manifest.json': b'not json'}, 'Invalid Thunderstore metadata'),
    ({'README.md': b'\xff\xfe bad'}, 'Invalid Thunderstore metadata'),
    ({'manifest.json': json.dumps(dict(name='Has Space', version_number='1.0.0', website_url='',
                                       description='', dependencies=[])).encode()}, 'package name'),
    ({'LICENSE': b'MIT'}, 'archive root'),
    ({'notes.txt': b'loose'}, 'archive root'),
])
def test_bad_storefront_packages_are_rejected(tmp_path, override, message):
    source, row = storefront(*package(tmp_path), **override)
    with pytest.raises(ValueError, match=message):
        mods.unpack_archive(source, row['versions'][0]['archive'], tmp_path / 'out', storefront=True, version='1.0.0')
    assert not (tmp_path / 'out').exists()


def test_storefront_version_must_match_catalogue(tmp_path):
    source, row = storefront(*package(tmp_path), version='1.0.1')
    with pytest.raises(ValueError, match='differs from the catalogue'):
        mods.unpack_archive(source, row['versions'][0]['archive'], tmp_path / 'out', storefront=True, version='1.0.0')
    # A testing build may reuse the stable upload: only the release number is compared.
    mods.unpack_archive(source, row['versions'][0]['archive'], tmp_path / 'ok', storefront=True, version='1.0.1-rc.1')


def test_storefront_file_inside_pack_folder_is_still_pack_content(tmp_path):
    source, row = storefront(*package(tmp_path), **{'paper/README.md': b'pack notes'})
    descriptor = row['versions'][0]['archive']
    descriptor.update(file_count=descriptor['file_count'] + 1, unpacked_size=descriptor['unpacked_size'] + 10)
    receipt = mods.unpack_archive(source, descriptor, tmp_path / 'out', storefront=True, version='1.0.0')
    assert 'README.md' in receipt['files']


@pytest.mark.parametrize('url, page', [
    ('https://thunderstore.io/package/download/DefJamRecompiled/Paper_Test/1.0.0/',
     'https://thunderstore.io/c/def-jam-fight-for-ny-recompiled/p/DefJamRecompiled/Paper_Test/'),
    ('https://example.com/package/download/DefJamRecompiled/Paper_Test/1.0.0/', ''),
    ('https://thunderstore.io/package/download/Def-Jam/Paper_Test/1.0.0/', ''),
    ('https://thunderstore.io/package/download/DefJamRecompiled/Paper_Test/1.0.0/?x=1', ''),
])
def test_view_links_a_mod_to_its_thunderstore_page(manager, tmp_path, url, page):
    manager, key = manager
    _, row = package(tmp_path)
    row['versions'][0]['archive']['urls'] = [url, 'https://mirror.example/paper.zip']
    signed(manager, key, [row])
    manager.view()
    assert f'page={page}\n' in (manager.root / 'view.ini').read_text()


def test_page_comes_from_any_version_when_none_is_offered(manager, tmp_path):
    manager, key = manager
    _, row = package(tmp_path)
    row['versions'][0]['archive']['urls'].append(
        'https://thunderstore.io/package/download/DefJamRecompiled/Paper_Test/1.0.0/')
    row['versions'][0]['min_recomp'] = '99.0.0'
    signed(manager, key, [row])
    manager.view()
    text = (manager.root / 'view.ini').read_text()
    assert 'compatible=0' in text and 'page=https://thunderstore.io/c/def-jam-fight-for-ny-recompiled/p/DefJamRecompiled/Paper_Test/\n' in text


def test_refresh_syncs_listing_and_reuses_it_offline(manager, tmp_path, monkeypatch):
    manager, key = manager
    _, row = package(tmp_path)
    download = 'https://thunderstore.io/package/download/DefJamRecompiled/Paper_Test/1.0.0/'
    row['versions'][0]['archive']['urls'] = [download]
    signed(manager, key, [row])
    page = mods.store_page(row)
    image = mods.STORE_ICONS + 'DefJamRecompiled-Paper_Test-2.0.0.png'
    versions = [
        dict(version_number='1.0.0', description='Old description'),
        dict(version_number='2.0.0', description='Published description', icon=image),
    ]
    calls = []

    def fetch(url, size, timeout):
        calls.append(url)
        if url == mods.STORE_FEED:
            return json.dumps([dict(package_url=page, versions=versions)]).encode()
        assert url == image
        return icon()

    monkeypatch.setattr(mods, 'fetch_small', fetch)
    index = manager.trusted()
    manager.refresh_storefront(index)
    versions[-1]['description'] = 'Edited description'
    manager.refresh_storefront(index)
    assert calls == [mods.STORE_FEED, image, mods.STORE_FEED]

    def offline(*args):
        raise OSError('offline')

    monkeypatch.setattr(mods, 'fetch_small', offline)
    manager.refresh_storefront(index)
    manager.view()
    text = (manager.root / 'view.ini').read_text()
    assert 'description=Edited description\n' in text
    assert 'thumbnail=2.0.0\n' in text
    assert 'latest=1.0.0\n' in text
    assert (manager.root / 'thunderstore-thumbnails/paper.rgba').stat().st_size == mods.THUMBNAIL_BYTES
    assert manager.choose('paper')[1]['archive']['urls'] == [download]


@pytest.mark.parametrize('trusted_icon', [False, True])
def test_storefront_missing_listing_and_bad_icon_fall_back(manager, tmp_path, monkeypatch, trusted_icon):
    manager, key = manager
    _, row = package(tmp_path)
    _, unmatched = package(tmp_path, name='other')
    row['versions'][0]['archive']['urls'] = [
        'https://thunderstore.io/package/download/DefJamRecompiled/Paper_Test/1.0.0/',
    ]
    signed(manager, key, [row, unmatched])
    cdn_icon = mods.STORE_ICONS + 'DefJamRecompiled-Paper_Test-1.0.0.png'
    icon_url = cdn_icon if trusted_icon else 'https://example.invalid/icon.png'
    feed = [dict(package_url=mods.store_page(row), versions=[
        dict(version_number='1.0.0', description='Published description', icon=icon_url),
    ])]

    def fetch(url, size, timeout):
        if url == mods.STORE_FEED:
            return json.dumps(feed).encode()
        assert trusted_icon and url == cdn_icon
        return icon(128)

    monkeypatch.setattr(mods, 'fetch_small', fetch)
    manager.refresh_storefront(manager.trusted())
    manager.view()
    text = (manager.root / 'view.ini').read_text()
    assert 'description=Published description\nthumbnail=\n' in text
    assert 'description=Synthetic fixture\nthumbnail=\n' in text
    assert not list((manager.root / 'thunderstore-thumbnails').iterdir())
