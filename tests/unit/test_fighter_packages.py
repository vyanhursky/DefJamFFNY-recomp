"""Whole-pack installs/activation fail atomically and preserve historical IDs."""
import json
import os
from pathlib import Path
import zipfile

import pytest
from test_fighter_native import catalog, pack
import fighter_packages as fighters
from mods import Manager


def archive(tmp_path, manifest, extras=None):
    path = tmp_path / (manifest['id'] + '-' + manifest['version'] + '.zip')
    with zipfile.ZipFile(path, 'w') as bundle:
        bundle.writestr(manifest['id'] + '/fighters.json', json.dumps(manifest))
        for name, content in (extras or {}).items():
            bundle.writestr(manifest['id'] + '/' + name, content)
    return path


def test_typed_audio_inventory_checks_hash_and_accounts_for_file(tmp_path):
    from test_fighter_voice_r2 import source as r2_source
    import hashlib
    data = r2_source()
    spec = {'format': 'ea-adpcm-r2', 'path': 'speech.bin', 'sha256': hashlib.sha256(data).hexdigest()}
    definition = pack()
    definition['resources'] = [{'id': 'voice', 'kind': 'voice',
        'compatibility': {'events': 'retail/binding-test-alpha'},
        'source': {'format': 'fighter-voice-2', 'template_voice': 22,
                   'samples': {}, 'intro': spec, 'extro': spec}}]
    (tmp_path / 'fighters.json').write_text(json.dumps(definition), encoding='utf-8')
    (tmp_path / 'speech.bin').write_bytes(data)
    assert fighters.inventory(tmp_path)['id'] == 'alpha'
    (tmp_path / 'speech.bin').write_bytes(data[:-1])
    with pytest.raises(ValueError, match='hash mismatch'):
        fighters.inventory(tmp_path)


@pytest.fixture
def manager(tmp_path, monkeypatch):
    source, _, _ = catalog(menu=True)
    monkeypatch.setattr(fighters, 'retail_catalog', lambda *args, **kwargs: source)
    def portraits(screens, report, **kwargs):
        import hashlib
        data = json.dumps(report, sort_keys=True).encode()
        path = kwargs['cache_root'] / hashlib.sha256(data).hexdigest() / 'screens/screens.viv'
        path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(data)
        return path
    monkeypatch.setattr(fighters, 'prepare_portraits', portraits)
    return Manager(tmp_path / 'data', capabilities=['textures-v1', 'fighters-v1'], game=tmp_path / 'game')


def test_local_install_reports_bytes_for_the_launcher_progress_bar(manager, tmp_path, monkeypatch):
    """The launcher draws a real bar from done/total while files are unpacked, then goes indeterminate."""
    calls = []
    real = manager.progress
    monkeypatch.setattr(manager, 'progress', lambda text, done=0, total=0: (calls.append((text, done, total)), real(text, done, total))[1])
    manager.install_local(archive(tmp_path, pack()))
    unpacking = [(done, total) for text, done, total in calls if text == 'Unpacking the Fighter ZIP']
    assert unpacking and unpacking[-1][0] == unpacking[-1][1] > 0
    assert [done for done, _ in unpacking] == sorted(done for done, _ in unpacking)
    assert calls[-1][0].startswith('Fighter package installed')


def test_whole_pack_install_enable_update_rollback_disable_remove(manager, tmp_path):
    definition = pack(count=2)
    manager.install_local(archive(tmp_path, definition))
    assert not manager.state().get('fighters')
    manager.activate_fighter('alpha', True)
    state = manager.state()
    assert state['fighters'] == ['alpha']
    assert 'fighter_ledger' not in state  # numbers are not stored; they follow the enabled set
    ledger = fighters.build(manager, state)[1]['binding_ledger']
    assert {'alpha/fighter-0', 'alpha/fighter-1'} <= ledger['fighters'].keys()
    definition['version'] = '1.1.0'
    definition['fighters'][0]['name'] = 'Updated'
    manager.install_local(archive(tmp_path, definition))
    assert fighters.build(manager, manager.state())[1]['binding_ledger'] == ledger
    manager.rollback('alpha')
    assert manager.state()['installed']['alpha']['version'] == '1.0.0'
    with pytest.raises(ValueError, match='Disable'):
        manager.remove('alpha')
    manager.activate_fighter('alpha', False)
    manager.remove('alpha')
    assert 'fighter_ledger' not in manager.state()
    assert manager.state()['fighters'] == []
    assert not (manager.data / 'save').exists()  # Activation never adopts/mutates profiles.


def test_only_enabled_pack_changes_invalidate_the_launch_manifest(manager, tmp_path):
    alpha, beta = pack(), pack('beta')
    manager.install_local(archive(tmp_path, alpha))
    manager.activate_fighter('alpha', True)
    manifest = manager.root / 'fighter-manifest.ini'
    before = manifest.read_bytes(), manifest.stat().st_mtime_ns

    manager.install_local(archive(tmp_path, beta))
    manager.remove('beta')
    assert not manager.fighters_changed
    assert (manifest.read_bytes(), manifest.stat().st_mtime_ns) == before

    alpha['version'] = '1.1.0'
    manager.install_local(archive(tmp_path, alpha))
    assert manager.fighters_changed
    manager.refresh_fighters()
    assert manifest.read_bytes() != before[0]


def test_failed_update_keeps_enabled_roster_and_download(manager, tmp_path):
    definition = pack()
    manager.install_local(archive(tmp_path, definition)); manager.activate_fighter('alpha', True)
    before = manager.state()
    definition['version'] = '1.1.0'; definition['fighters'][0]['inherits'] = 'missing/fighter'
    with pytest.raises(ValueError):
        manager.install_local(archive(tmp_path, definition))
    assert manager.state() == before
    assert manager.unchanged(manager.mods / 'alpha', before['installed']['alpha'])
    assert not (manager.root / 'journal.json').exists()


def test_dependencies_cannot_be_disabled_while_required(manager, tmp_path):
    alpha, beta = pack(), pack('beta')
    beta['requires'] = {'alpha': '1.0.0'}
    manager.install_local(archive(tmp_path, alpha)); manager.install_local(archive(tmp_path, beta))
    with pytest.raises(ValueError):
        manager.activate_fighter('beta', True)
    manager.activate_fighter('alpha', True); manager.activate_fighter('beta', True)
    before = manager.state()
    with pytest.raises(ValueError):
        manager.activate_fighter('alpha', False)
    assert manager.state() == before
    alpha['version'] = '1.1.0'
    with pytest.raises(ValueError):
        manager.install_local(archive(tmp_path, alpha))
    assert manager.state() == before


@pytest.mark.parametrize('extra', ['run.exe', 'payload.bin', 'extra.json', '../escape.json'])
def test_package_does_not_admit_undeclared_or_executable_files(manager, tmp_path, extra):
    with pytest.raises(ValueError):
        manager.install_local(archive(tmp_path, pack(), {extra: b'not resource data'}))
    assert manager.state()['installed'] == {}


def test_missing_enabled_pack_refuses_composition_but_can_be_disabled(manager, tmp_path):
    manager.install_local(archive(tmp_path, pack())); manager.activate_fighter('alpha', True)
    (manager.mods / 'alpha/fighters.json').unlink()
    with pytest.raises(ValueError, match='restore or disable'):
        fighters.build(manager, manager.state())
    manager.activate_fighter('alpha', False)
    assert manager.state()['fighters'] == []


def test_thunderstore_fighter_zip_imports_without_storefront_files(manager, tmp_path):
    from test_mod_thunderstore import icon
    definition = pack(count=1)
    path = archive(tmp_path, definition)
    with zipfile.ZipFile(path, 'a') as bundle:
        bundle.writestr('manifest.json', json.dumps(dict(name='Alpha', version_number='1.0.0', website_url='',
                                                         description='Synthetic', dependencies=[])))
        bundle.writestr('README.md', '# Alpha\n')
        bundle.writestr('icon.png', icon())
    manager.install_local(path)
    assert sorted(p.name for p in (manager.mods / 'alpha').iterdir()) == ['fighters.json']
    with zipfile.ZipFile(path, 'a') as bundle:
        bundle.writestr('stray.txt', 'not storefront metadata')
    with pytest.raises(ValueError, match='one pack-id root'):
        manager.install_local(path)



def test_fighter_numbers_follow_the_enabled_set_not_install_history(manager, tmp_path):
    """D409: the same enabled packs give the same handles, selection keys, symbols and
    roster order, whatever order they were installed and enabled in, and whatever was enabled before."""
    donors = {'alpha': 'retail/test-alpha', 'beta': 'retail/test-beta', 'gamma': 'retail/test-alpha'}
    histories = {'ab': ['+alpha', '+beta'], 'ba': ['+beta', '+alpha'],
                 'a-c-b-then-c-off': ['+alpha', '+gamma', '+beta', '-gamma']}
    ledgers = {}
    for name, steps in histories.items():
        current = Manager(tmp_path / ('data-' + name), capabilities=['textures-v1', 'fighters-v1'], game=tmp_path / 'game')
        for step in steps:
            owner = step[1:]
            if owner not in current.state()['installed']:
                current.install_local(archive(tmp_path, pack(owner=owner, donor=donors[owner], count=2)))
            current.activate_fighter(owner, step[0] == '+')
        state = current.state()
        assert sorted(state['fighters']) == ['alpha', 'beta'] and 'fighter_ledger' not in state
        ledgers[name] = fighters.build(current, state)[1]['binding_ledger']
    assert ledgers['ab'] == ledgers['ba'] == ledgers['a-c-b-then-c-off']
    custom = {key: entry for key, entry in ledgers['ab']['fighters'].items() if not key.startswith('retail/')}
    # Numbered in sorted key order from the first free number above the retail baseline.
    assert [key for key, _ in sorted(custom.items(), key=lambda item: item[1]['selection'])] == sorted(custom)
    assert min(entry['selection'] for entry in custom.values()) == 100


def test_an_old_state_file_with_a_stored_ledger_still_loads_and_is_not_written_back(manager, tmp_path):
    manager.install_local(archive(tmp_path, pack(count=1)))
    manager.activate_fighter('alpha', True)
    state = json.loads((manager.root / 'state.json').read_text())
    fresh = fighters.build(manager, manager.state())[1]['binding_ledger']
    stale = json.loads(json.dumps(fresh))
    stale['fighters']['alpha/fighter-0']['selection'] = 777  # an install history this PC remembers
    state['fighter_ledger'] = stale
    (manager.root / 'state.json').write_text(json.dumps(state))
    assert 'fighter_ledger' not in manager.state()
    assert fighters.build(manager, manager.state())[1]['binding_ledger'] == fresh
    manager.activate_fighter('alpha', False)
    assert 'fighter_ledger' not in json.loads((manager.root / 'state.json').read_text())


def run_cli(monkeypatch, capsys, *arguments):
    """mods.py's own main(), as a command-line caller (another launcher) runs it."""
    import mods
    monkeypatch.setattr('sys.argv', ['mods.py', *arguments])
    code = mods.main()
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith('{')]
    return code, events


def test_command_line_install_and_enable_contract(manager, tmp_path, monkeypatch, capsys):
    """C1: install-local then fighter-enable through main(); events, exit codes and the manifest."""
    data = str(manager.data)
    common = ['--data-dir', data, '--runtime', '1.2.0', '--game-dir', str(tmp_path / 'game'), '--capability', 'fighters-v1']
    code, events = run_cli(monkeypatch, capsys, 'install-local', '--archive', str(archive(tmp_path, pack(count=1))), *common)
    assert code == 0 and events[-1]['event'] == 'complete' and {e['event'] for e in events} <= {'progress', 'complete'}
    code, events = run_cli(monkeypatch, capsys, 'fighter-enable', '--id', 'alpha', *common)
    assert code == 0 and events[-1]['event'] == 'complete'
    manifest = (manager.root / 'fighter-manifest.ini').read_text(encoding='utf-8')
    assert 'runtime=1.2.0' in manifest and 'packs=alpha' in manifest and 'digest_schema=fighter-set-1' in manifest
    code, events = run_cli(monkeypatch, capsys, 'fighter-digest', '--data-dir', data)
    assert code == 0 and events == [{'event': 'digest', 'schema': 'fighter-set-1', 'digest': events[0]['digest'],
                                     'packs': [{'id': 'alpha', 'version': '1.0.0', 'sha256': events[0]['packs'][0]['sha256']}]}]


def test_command_line_accepts_aliased_data_and_download_ancestors(manager, tmp_path, monkeypatch, capsys):
    def redirect(path, target):
        if os.name == 'nt':
            import _winapi
            _winapi.CreateJunction(str(target), str(path))
        else:
            path.symlink_to(target, target_is_directory=True)

    tmp_path = tmp_path.resolve()
    downloads = tmp_path / 'downloads'
    downloads.mkdir()
    package = archive(downloads, pack(count=1))
    alias = tmp_path / 'linked-downloads'
    redirect(alias, downloads)
    home = tmp_path / 'linked-home'
    redirect(home, tmp_path)
    data = home / 'data'
    language = manager.mods / 'test-language'
    language.mkdir()
    (language / 'language.ini').write_text('[language]\nschema=1\nname=Test\nlanguage=es\n'
                                          '[files]\nassets/misc.viv|titles.loc = titles.djd\n')
    (language / 'titles.djd').write_bytes(b'DJDELTA1')
    named_language = data / 'mods' / language.name
    common = ['--data-dir', str(data), '--runtime', '1.2.0', '--game-dir', str(home / 'game'),
              '--capability', 'fighters-v1', '--language-pack', str(named_language)]
    code, events = run_cli(monkeypatch, capsys, 'install-local', '--archive', str(alias / package.name), *common)
    assert code == 0, events
    code, events = run_cli(monkeypatch, capsys, 'fighter-enable', '--id', 'alpha', *common)
    assert code == 0, events
    manifest = manager.root / 'fighter-manifest.ini'
    original = manifest.read_bytes()
    assert f'language={named_language}\n' in original.decode()
    assert f'|{language / "titles.djd"}\n' in original.decode()

    descendant = manager.mods / 'redirected-language'
    redirect(descendant, language)
    for rejected in (data / 'mods' / descendant.name, data / 'mods' / '..' / 'mods' / language.name):
        code, events = run_cli(monkeypatch, capsys, 'fighter-prepare', *common[:-1], str(rejected))
        assert code == 1 and events[-1]['event'] == 'error'
        assert 'Refusing redirected path' in events[-1]['message']
        assert manifest.read_bytes() == original


def test_command_line_refuses_a_bad_zip_with_one_error_and_no_change(manager, tmp_path, monkeypatch, capsys):
    data = str(manager.data)
    common = ['--data-dir', data, '--runtime', '1.2.0', '--game-dir', str(tmp_path / 'game'), '--capability', 'fighters-v1']
    run_cli(monkeypatch, capsys, 'install-local', '--archive', str(archive(tmp_path, pack(count=1))), *common)
    before = (manager.root / 'state.json').read_bytes()
    broken = tmp_path / 'broken.zip'
    with zipfile.ZipFile(broken, 'w') as bundle:
        bundle.writestr('beta/README.md', 'no fighters.json here')
    code, events = run_cli(monkeypatch, capsys, 'install-local', '--archive', str(broken), *common)
    assert code == 1
    assert [e['event'] for e in events].count('error') == 1 and events[-1]['event'] == 'error'
    assert (manager.root / 'state.json').read_bytes() == before
    assert not (manager.mods / 'beta').exists()
