"""Native process/argv/OS lock checks without renderer or game data."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import pytest

ROOT=Path(__file__).resolve().parents[2]


def test_helper_status_with_isolated_python(tmp_path):
    # -I reproduces embedded Windows Python omitting the script directory.
    data=tmp_path/'isolated data'
    result=subprocess.run([sys.executable,'-I',str(ROOT/'setup/mods.py'),'status',
                           '--data-dir',str(data),'--runtime','0.10.8'],
                          cwd=tmp_path,capture_output=True,text=True,timeout=20)
    assert result.returncode==0,result.stdout+result.stderr
    assert (data/'mod-manager/view.ini').is_file()


@pytest.mark.skipif(os.name != "nt", reason="The native game build covers the SDL backend")
def test_win32_startup_window_builds_without_sdl(tmp_path):
    cc = shutil.which("cl")
    if not cc:
        pytest.skip("MSVC required")
    source = tmp_path / "probe.cpp"
    source.write_text('#include "pc_startup_progress.h"\n'
                      'int main() { return pc_startup_progress_tick(nullptr); }\n', encoding="utf-8")
    exe = tmp_path / "probe.exe"
    hooks = ROOT / "src/hooks"
    result = subprocess.run([cc, "/nologo", "/std:c++17", "/EHsc", "/W4", "/WX", "/I" + str(hooks),
                             str(source), str(hooks / "pc_startup_progress.cpp"), "/Fe:" + str(exe),
                             "/link", "user32.lib", "gdi32.lib"],
                            cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    subprocess.run([str(exe)], cwd=tmp_path, check=True, timeout=10)


DRIVER=r'''
#include "pc_mods.h"
#include "pc_startup_progress.h"
#include "pc_ui_actions.h"
#include "fighter_config.h"
#include <iostream>
#include <thread>
#include <chrono>
#include <cstdlib>
extern "C" int pc_settings_save_checked(void) { std::abort(); }
std::string data;
namespace pcui { std::string folder_path(Folder which) { return data; } }
static std::string last_stage;
static bool close_requested;
static int startup_progress(const char *message) {
 if (!message) {
   if (!last_stage.empty()) std::cout << "progress closed\n";
   return close_requested && !last_stage.empty();
 }
 if (last_stage != message) std::cout << "progress " << message << '\n';
 last_stage = message;
 return 0;
}
int main(int argc,char **argv) {
 data=argv[1];
 if(std::string(argv[2])=="fighter-progress") {
   close_requested = argc > 3;
   int result = pc_fighters_prepare("", startup_progress);
   std::cout << "result=" << result << " pending=" << pc_fighters_saves_pending() << '\n';
   return 0;
 }
 if(std::string(argv[2])=="fighter-set") {
   if(!pc_fighters_prepare("", nullptr)) {std::cerr<<pc_fighters_error()<<std::endl;return 5;}
   std::cout<<"digest="<<pc_fighters_set_digest()<<std::endl;return 0;
 }
 if(std::string(argv[2])=="fighter" || std::string(argv[2])=="fighter-ui" || std::string(argv[2])=="fighter-lang") {
   if(!pc_fighters_prepare(std::string(argv[2])=="fighter-lang"?"frenchpack":"", nullptr)) {std::cerr<<pc_fighters_error()<<std::endl;return 5;}
   std::cout<<defjam_fighter_managed()<<std::endl;
   if(std::string(argv[2])=="fighter-ui") {
     std::cout<<(getenv("RECOMP_TEXTURE_ROOT")?getenv("RECOMP_TEXTURE_ROOT"):"")<<std::endl;
     std::cout<<(getenv("RECOMP_TEXTURE_PACKS")?getenv("RECOMP_TEXTURE_PACKS"):"")<<std::endl;
   }
   for(int i=3;i<argc;i++) {const char *value=defjam_fighter_env(argv[i]);std::cout<<argv[i]<<"="<<(value?value:"")<<std::endl;}
   return 0;
 }
 if(std::string(argv[2])=="hold") {
   if(!pc_mods_game_lock())return 2;
   std::cout<<"locked"<<std::endl;
   std::string input;std::getline(std::cin,input);return 0;
 }
 if(std::string(argv[2]).rfind("check",0)==0) {
   std::string mode=argv[2];
   if(!pcui::mod_start("check-updates"))return 3;
   std::cout<<"busy="<<pcui::mod_busy()<<" status="<<pcui::mod_status().size()<<std::endl;
   if(mode=="check") {
     bool done=false;
     for(int i=0;i<1000 && !done;i++) {done=pcui::mod_poll();std::this_thread::sleep_for(std::chrono::milliseconds(10));}
     std::cout<<"done="<<done<<" updates="<<pcui::mod_updates_available()<<" status="<<pcui::mod_status().size()<<std::endl;
     return done?0:4;
   }
   std::this_thread::sleep_for(std::chrono::milliseconds(700)); // the helper is running by now
   if(mode=="check-then-lock") {std::cout<<"lock="<<pc_mods_game_lock()<<std::endl;return 0;}
   if(!pcui::mod_start("status"))return 3;
   for(int i=0;i<1000 && pcui::mod_busy();i++) {pcui::mod_poll();std::this_thread::sleep_for(std::chrono::milliseconds(10));}
   std::cout<<"status-done busy="<<pcui::mod_busy()<<std::endl;
   return pcui::mod_busy()?4:0;
 }
 if(!pcui::mod_start(argv[2],argc>3?argv[3]:""))return 3;
 for(int i=0;i<1000 && pcui::mod_busy();i++) {pcui::mod_poll();std::this_thread::sleep_for(std::chrono::milliseconds(10));}
 std::cout<<pcui::mod_status()<<"\n"<<pcui::mod_view().catalogue<<std::endl;
 return pcui::mod_busy()?4:0;
}
'''

@pytest.fixture(scope='module')
def bridge(tmp_path_factory):
    folder=tmp_path_factory.mktemp('mod bridge with spaces')
    source=folder/'main.cpp';source.write_text(DRIVER)
    # This process/lock fixture has no initialized toolkit or settings registry.
    # Status/recovery must not read or write settings; fail loudly if that changes.
    (folder/'recomp_settings.h').write_text(r'''#pragma once
#include <stddef.h>
#include <stdlib.h>
#define RECOMP_SETTING_TEXT_MAX 1024
enum { RECOMP_SETTING_FROM_ENV = 2 };
struct RecompSetting { int source; };
static inline const char *recomp_settings_get_text(const char *, const char *, char *, size_t, const char *) { abort(); }
static inline RecompSetting *recomp_settings_find(const char *, const char *) { abort(); }
static inline int recomp_settings_set_text(const char *, const char *, const char *) { abort(); }
static inline int recomp_settings_set(const char *, const char *, int) { abort(); }
''')
    if os.name != 'nt':
        # The standalone driver has no display or SDL library. Keep it
        # independent of installed SDL development headers.
        sdl = folder / 'SDL3'
        sdl.mkdir()
        (sdl / 'SDL_messagebox.h').write_text(r'''#pragma once
#include <cstdlib>
enum { SDL_MESSAGEBOX_WARNING = 0x20 };
static inline bool SDL_ShowSimpleMessageBox(unsigned, const char *, const char *, void *) {
    std::abort();
}
''', encoding='utf-8')
    compiler=shutil.which('cl') or shutil.which('clang++') or shutil.which('g++')
    if not compiler:pytest.skip('C++ compiler required')
    exe=folder/('bridge.exe' if os.name=='nt' else 'bridge')
    if Path(compiler).stem.lower()=='cl':
        command=[compiler,'/nologo','/std:c++17','/EHsc','/I'+str(folder),'/I'+str(ROOT/'src/hooks'),'/I'+str(ROOT/'src/patches'),
                 '/I'+str(ROOT/'src'),'/DDEFJAM_MOD_SOURCE_DIR="'+str(ROOT)+'"',str(source),str(ROOT/'src/hooks/pc_mods.cpp'),
                 str(ROOT/'src/patches/fighter_config.c'),'/Fe:'+str(exe)]
    else:
        command=[compiler,'-std=c++17','-pthread','-I'+str(folder),'-I'+str(ROOT/'src/hooks'),'-I'+str(ROOT/'src/patches'),
                 '-I'+str(ROOT/'src'),'-DDEFJAM_MOD_SOURCE_DIR="'+str(ROOT)+'"',str(source),str(ROOT/'src/hooks/pc_mods.cpp'),
                 str(ROOT/'src/patches/fighter_config.c'),'-o',str(exe)]  # C++ here; the header has extern "C"
    result=subprocess.run(command,cwd=folder,capture_output=True,text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    return exe


def test_async_status_and_space_paths(bridge,tmp_path):
    data=tmp_path/'data with spaces'
    env={**os.environ,'DEFJAM_MOD_PYTHON':sys.executable}
    # Developer override is deliberately unavailable for broken installed Python.
    env.pop('DEFJAM_INSTALL_DIR',None)
    result=subprocess.run([str(bridge),str(data),'status'],env=env,capture_output=True,text=True,timeout=20)
    assert result.returncode==0,result.stdout+result.stderr
    assert 'inventory refreshed' in result.stdout
    assert (data/'mod-manager/view.ini').exists()


def test_campaign_activation_via_native_helper(bridge, tmp_path):
    from test_campaign_packages import archive, campaign
    data = tmp_path / 'campaign data'
    env = {**os.environ, 'DEFJAM_MOD_PYTHON': sys.executable}
    env.pop('DEFJAM_INSTALL_DIR', None)
    source, _ = archive(tmp_path, campaign())
    for command, arg, enabled in [('install-local', str(source), False),
                                  ('campaign-enable', 'harbor', True), ('campaign-disable', 'harbor', False)]:
        result = subprocess.run([str(bridge), str(data), command, arg], cwd=ROOT, env=env,
                                capture_output=True, text=True, timeout=20)
        assert result.returncode == 0, result.stdout + result.stderr
        state = json.loads((data / 'mod-manager/state.json').read_bytes())
        assert state['installed']['harbor']['category'] == 'campaigns'
        assert ('harbor' in state.get('campaigns', [])) == enabled


def test_helper_preserves_verified_payload_after_importing_modules(bridge, tmp_path):
    # Real GUI helpers run from the inspected app payload. Importing a module
    # must not add bytecode that makes the next Repair reject its inventory.
    sys.path.insert(0, str(ROOT / 'setup'))
    try:
        import engine
    finally:
        sys.path.pop(0)
    payload = tmp_path / 'sealed payload'
    source = payload / 'source'
    setup = source / 'setup'
    setup.mkdir(parents=True)
    (setup / 'readonly_dependency.py').write_text('VALUE = 7\n', encoding='utf-8')
    (setup / 'mods.py').write_text('''
import json, sys
from pathlib import Path
import readonly_dependency
root = Path(sys.argv[sys.argv.index('--data-dir') + 1]) / 'mod-manager'
(root / 'helper-proof.json').write_text(json.dumps({
    'no_bytecode': sys.dont_write_bytecode,
    'value': readonly_dependency.VALUE,
    'command': sys.argv[1],
}))
''', encoding='utf-8')
    files = {p.relative_to(payload).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in setup.iterdir()}
    manifest = dict(schema=1, platform=engine.HOST_PLATFORM, version='1.1.1',
                    source_commit='0' * 40, toolkit_commit='1' * 40, files=files)
    (payload / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    engine.verify_payload(payload)
    env = {k: v for k, v in os.environ.items()
           if k not in {'DEFJAM_INSTALL_DIR', 'PYTHONDONTWRITEBYTECODE', 'PYTHONPYCACHEPREFIX'}}
    env['DEFJAM_MOD_PYTHON'] = sys.executable
    data = tmp_path / 'external data'
    result = subprocess.run([str(bridge), str(data), 'status'], cwd=source, env=env,
                            capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr
    proof = json.loads((data / 'mod-manager/helper-proof.json').read_text(encoding='utf-8'))
    assert proof == dict(no_bytecode=True, value=7, command='status')
    engine.verify_payload(payload)
    assert not list(payload.rglob('__pycache__'))


@pytest.mark.parametrize('activation_ok', [True, False])
def test_catalogue_fighter_install_uses_activation_transaction_not_texture_settings(bridge, tmp_path, activation_ok):
    source = tmp_path / 'helper source'
    (source / 'setup').mkdir(parents=True)
    (source / 'setup/mods.py').write_text(f'''
import sys
from pathlib import Path
root = Path(sys.argv[sys.argv.index('--data-dir') + 1]) / 'mod-manager'
root.mkdir(parents=True, exist_ok=True)
with (root / 'commands.txt').open('a') as record:
    record.write(sys.argv[1] + '\\n')
assert sys.argv[sys.argv.index('--id') + 1] == 'synthetic-fighters'
if sys.argv[1] == 'install':
    (root / 'view.ini').write_text('[installed.synthetic-fighters]\\nfolder=synthetic-fighters\\ncategory=fighters\\nname=Synthetic\\n')
elif sys.argv[1] == 'fighter-enable':
    (root / 'progress.ini').write_text('[progress]\\nmessage=activation {"verified" if activation_ok else "refused"}\\n')
    sys.exit({0 if activation_ok else 1})
else:
    raise AssertionError(sys.argv)
''', encoding='utf-8')
    env = {**os.environ, 'DEFJAM_MOD_PYTHON': sys.executable}
    env.pop('DEFJAM_INSTALL_DIR', None)
    result = subprocess.run([str(bridge), str(tmp_path / 'data'), 'install-enable', 'synthetic-fighters'],
                            cwd=source, env=env, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / 'data/mod-manager/commands.txt').read_text().splitlines() == ['install', 'fighter-enable']
    if not activation_ok:
        assert 'activation refused' in result.stdout
    # All toolkit settings functions abort in this driver: either outcome must
    # avoid the texture/language settings and preserve the helper's decision.


def test_native_game_and_fighter_prepare_share_runtime_lock(bridge, tmp_path):
    sys.path.insert(0, str(ROOT / 'setup'))
    from mods import file_lock
    data = tmp_path / 'shared launch'
    parent = subprocess.Popen([str(bridge), str(data), 'hold'], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert parent.stdout.readline().strip() == 'locked'
        with file_lock(data / 'mod-manager/runtime.lock', shared=True):
            with pytest.raises(ValueError, match='busy'):
                with file_lock(data / 'mod-manager/runtime.lock'):
                    pytest.fail('Installer acquired running game lock')
    finally:
        parent.communicate('\n', timeout=10)


def test_polling_does_not_block_atomic_progress_updates(bridge,tmp_path):
    # The real download replaces progress.ini once per MiB while the launcher
    # reads it. Brief Windows sharing/scanner locks must not abort the download.
    source=tmp_path/'helper source';(source/'setup').mkdir(parents=True)
    (source/'setup/mods.py').write_text(f'''
import os, sys, tempfile
from pathlib import Path
sys.path.insert(0,{str(ROOT/'setup')!r})
import mods
root=Path(sys.argv[sys.argv.index('--data-dir')+1])/'mod-manager'
sys.stderr=open(root/'helper-error.log','w')
for i in range(500):
    mods.atomic_bytes(root/'progress.ini',('[progress]\\nmessage=Downloading package\\ndone='+str(i)+'\\ntotal=5000\\n').encode())
''')
    env={**os.environ,'DEFJAM_MOD_PYTHON':sys.executable}
    env.pop('DEFJAM_INSTALL_DIR',None)
    result=subprocess.run([str(bridge),str(tmp_path/'data'),'status'],cwd=source,
                          env=env,capture_output=True,text=True,timeout=20)
    assert result.returncode==0,result.stdout+result.stderr
    error=(tmp_path/'data/mod-manager/helper-error.log').read_text()
    assert 'inventory refreshed' in result.stdout,result.stdout+result.stderr+error


@pytest.mark.skipif(os.name!='nt',reason='Windows readers deny replacing an open file')
def test_progress_replacement_waits_for_a_windows_reader(tmp_path):
    import threading
    sys.path.insert(0,str(ROOT/'setup'))
    try:
        import mods
    finally:
        sys.path.pop(0)
    target=tmp_path/'progress.ini'
    target.write_bytes(b'previous snapshot')
    reader=target.open('rb')
    release=threading.Timer(0.1,reader.close)
    release.start()
    try:
        mods.atomic_bytes(target,b'new snapshot')
    finally:
        release.join()
        reader.close()
    assert target.read_bytes()==b'new snapshot'


def test_runtime_lock_interoperates_with_python_helper(bridge,tmp_path):
    sys.path.insert(0,str(ROOT/'setup'))
    try:
        import mods
    finally:sys.path.pop(0)
    data=tmp_path/'data'
    process=subprocess.Popen([str(bridge),str(data),'hold'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    try:
        assert process.stdout.readline().strip()=='locked'
        manager=mods.Manager(data,keys=[])
        with pytest.raises(ValueError,match='game is running'):
            with mods.file_lock(manager.root/'runtime.lock'):pass
    finally:
        process.communicate('done\n',timeout=10)
    assert (manager.root/'runtime.lock').stat().st_size == 0
    with mods.file_lock(manager.root/'runtime.lock'):pass
    assert (manager.root/'runtime.lock').stat().st_size == 0


def test_incomplete_transaction_blocks_game_even_without_launcher(bridge,tmp_path):
    root=tmp_path/'mod-manager';root.mkdir();(root/'journal.json').write_text('{}')
    result=subprocess.run([str(bridge),str(tmp_path),'hold'],capture_output=True,text=True,timeout=10)
    assert result.returncode==2


def fighter_data(tmp_path, *, enabled=True, head=False):
    """A data folder whose view lists one fighter pack, as mods.py writes it."""
    root = tmp_path / 'mod-manager'
    root.mkdir()
    (root / 'view.ini').write_text('[installed.synthetic-fighters]\nfolder=synthetic-fighters\ncategory=fighters\n'
                                   f'name=Synthetic\nenabled={int(enabled)}\n')
    if head:
        (root / 'fighter-profiles').mkdir()
        (root / 'fighter-profiles/head.json').write_text('{}')
    return root


DIGEST = 'ab' * 32


def manifest(root, environment, inputs, language='', digest=DIGEST):
    lines = ['[manifest]', 'schema=3', 'runtime=0.0.0', 'language=' + language, 'packs=synthetic-fighters',
             'digest_schema=fighter-set-1', 'digest=' + digest, 'fighter_keys=100,100', '[environment]']
    lines += [key + '=' + value for key, value in environment.items()]
    lines.append('[inputs]')
    for index, path in enumerate(inputs):
        info = Path(path).stat()
        lines.append(f'{index}={info.st_size}|{info.st_mtime_ns}|{path}')
    (root / 'fighter-manifest.ini').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def prepare_helper(tmp_path, body):
    """A stand-in mods.py: records each command, then runs body for fighter-prepare."""
    source = tmp_path / 'helper source'
    (source / 'setup').mkdir(parents=True)
    (source / 'setup/mods.py').write_text(f"""
import sys
from pathlib import Path
sys.path.insert(0, {str(ROOT / 'tests/unit')!r})
root = Path(sys.argv[sys.argv.index('--data-dir') + 1]) / 'mod-manager'
with (root / 'commands.txt').open('a') as record:
    record.write(sys.argv[1] + '\\n')
assert sys.argv[1] == 'fighter-prepare', sys.argv
{body}
""", encoding='utf-8')
    env = {k: v for k, v in os.environ.items() if not k.startswith('RECOMP_FIGHTER_')}
    env.pop('DEFJAM_INSTALL_DIR', None)
    env['DEFJAM_MOD_PYTHON'] = sys.executable
    return source, env


def commands(root):
    path = root / 'commands.txt'
    return path.read_text().splitlines() if path.exists() else []


def test_no_enabled_fighter_pack_leaves_the_game_inert(bridge, tmp_path):
    root = fighter_data(tmp_path, enabled=False)
    source, env = prepare_helper(tmp_path, 'raise SystemExit(9)')
    result = subprocess.run([str(bridge), str(tmp_path), 'fighter', 'RECOMP_FIGHTER_NAMES'], cwd=source, env=env,
                            capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ['0', 'RECOMP_FIGHTER_NAMES=']
    assert commands(root) == []


def test_fresh_manifest_plays_without_python_and_ignores_inherited_switches(bridge, tmp_path):
    root = fighter_data(tmp_path)
    cache = tmp_path / 'names.bin'
    cache.write_bytes(b'names')
    manifest(root, {'RECOMP_FIGHTER_NAMES': str(cache)}, [cache])
    source, env = prepare_helper(tmp_path, 'raise SystemExit(9)')
    env['RECOMP_FIGHTER_TEST_SAVE_STOP'] = 'sidecar'  # a stale shell or Steam launch option
    result = subprocess.run([str(bridge), str(tmp_path), 'fighter', 'RECOMP_FIGHTER_NAMES', 'RECOMP_FIGHTER_TEST_SAVE_STOP'],
                            cwd=source, env=env, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ['1', 'RECOMP_FIGHTER_NAMES=' + str(cache), 'RECOMP_FIGHTER_TEST_SAVE_STOP=']
    assert commands(root) == []
    assert 'saves stay in save/' in result.stderr


@pytest.mark.parametrize('change', ['size', 'missing', 'runtime', 'none', 'schema-1', 'schema-2', 'no-digest', 'keys'])
def test_stale_manifest_is_rebuilt_once_before_play(bridge, tmp_path, change):
    root = fighter_data(tmp_path)
    cache = tmp_path / 'names.bin'
    cache.write_bytes(b'names')
    manifest(root, {'RECOMP_FIGHTER_NAMES': 'old'}, [cache])
    if change == 'size':
        cache.write_bytes(b'longer names')
    elif change == 'missing':
        cache.unlink()
    elif change == 'runtime':
        text = (root / 'fighter-manifest.ini').read_text().replace('runtime=0.0.0', 'runtime=1.2.0-beta.2')
        (root / 'fighter-manifest.ini').write_text(text)
    elif change == 'none':
        (root / 'fighter-manifest.ini').unlink()
    elif change == 'schema-1':
        # Written by a build before v1.2.0-beta.3 with the same version string: history numbers, no digest.
        text = (root / 'fighter-manifest.ini').read_text().replace('schema=3', 'schema=1')
        (root / 'fighter-manifest.ini').write_text(text)
    elif change == 'schema-2':
        # Written by v1.2.0-beta.3: no fighter_keys line.
        text = (root / 'fighter-manifest.ini').read_text().replace('schema=3', 'schema=2')
        (root / 'fighter-manifest.ini').write_text(text.replace('fighter_keys=100,100\n', ''))
    elif change == 'keys':
        # Compiled by a fork's compiler with another key range than this game was built with.
        text = (root / 'fighter-manifest.ini').read_text().replace('fighter_keys=100,100', 'fighter_keys=124,1000')
        (root / 'fighter-manifest.ini').write_text(text)
    elif change == 'no-digest':
        text = (root / 'fighter-manifest.ini').read_text().replace('digest=' + DIGEST + '\n', '')
        (root / 'fighter-manifest.ini').write_text(text)
    fresh = tmp_path / 'fresh.bin'
    fresh.write_bytes(b'fresh')
    source, env = prepare_helper(tmp_path, f"""
from test_mod_bridge import manifest
manifest(root, {{'RECOMP_FIGHTER_NAMES': 'new'}}, [Path({str(fresh)!r})])
""")
    result = subprocess.run([str(bridge), str(tmp_path), 'fighter', 'RECOMP_FIGHTER_NAMES'], cwd=source, env=env,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ['1', 'RECOMP_FIGHTER_NAMES=new']
    assert commands(root) == ['fighter-prepare']


def test_beta_store_moves_back_into_save_even_with_no_pack_enabled(bridge, tmp_path):
    root = fighter_data(tmp_path, enabled=False, head=True)
    source, env = prepare_helper(tmp_path, """
(root.parent / 'fighter-state').mkdir()
(root.parent / 'fighter-state/migrated.json').write_text('{}')
""")
    result = subprocess.run([str(bridge), str(tmp_path), 'fighter'], cwd=source, env=env,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ['0']
    assert commands(root) == ['fighter-prepare']
    # The move is done: the next launch does not start Python again.
    again = subprocess.run([str(bridge), str(tmp_path), 'fighter'], cwd=source, env=env,
                           capture_output=True, text=True, timeout=30)
    assert again.returncode == 0 and commands(root) == ['fighter-prepare']


@pytest.mark.parametrize("mode", ["disabled", "fast", "slow", "quit", "failed"])
def test_startup_progress_follows_the_running_helper(bridge, tmp_path, mode):
    root = fighter_data(tmp_path, enabled=False, head=mode != "disabled")
    (root / 'progress.ini').write_text('[progress]\nmessage=Earlier run\n')
    pause = 0 if mode == "fast" else 0.7
    source, env = prepare_helper(tmp_path, f"""
import time
time.sleep({pause})
(root / 'progress.ini').write_text('[progress]\\nmessage=Moving saves\\ndone=1\\ntotal=2\\n'
                                  '[startup]\\nmigration_begin=41990\\nmigration_end=42017\\n')
time.sleep({0 if mode == "fast" else 0.2})
if {mode == 'failed'}:
    raise SystemExit(1)
(root.parent / 'fighter-state').mkdir()
(root.parent / 'fighter-state/migrated.json').write_text('{{}}')
""")
    env["RECOMP_STARTUP_TRACE"] = "1"
    args = [str(bridge), str(tmp_path), "fighter-progress"]
    if mode == "quit":
        args.append("choose-close")
    result = subprocess.run(args, cwd=source, env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    expected = ["progress Checking fighter packs and saves...", "progress Moving saves", "progress closed"]
    if mode in ("disabled", "fast"):
        expected = []
    code, pending = {"quit": (-1, 0), "failed": (0, 1)}.get(mode, (1, 0))
    assert result.stdout.splitlines() == [*expected, f"result={code} pending={pending}"]
    assert commands(root) == ([] if mode == "disabled" else ["fighter-prepare"])
    assert "Earlier run" not in result.stderr
    assert ("fighter_helper_end" in result.stderr) == (mode != "disabled")
    if mode != "disabled":
        assert result.stderr.count("monotonic_ms=41990 fighter_migration_begin") == 1
        assert result.stderr.count("monotonic_ms=42017 fighter_migration_end") == 1


def test_failed_preparation_refuses_play_with_the_helper_message(bridge, tmp_path):
    root = fighter_data(tmp_path)
    source, env = prepare_helper(tmp_path, """
(root / 'progress.ini').write_text('[progress]\\nmessage=Fighter pack changed or is missing\\n')
raise SystemExit(1)
""")
    result = subprocess.run([str(bridge), str(tmp_path), 'fighter'], cwd=source, env=env,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 5
    assert 'Fighter pack changed or is missing' in result.stderr


def test_packs_compiled_for_another_key_range_are_refused_after_one_rebuild(bridge, tmp_path):
    """A fork's compiler and game that disagree on the fighter key range never load packs together."""
    root = fighter_data(tmp_path)
    cache = tmp_path / 'names.bin'
    cache.write_bytes(b'names')
    manifest(root, {'RECOMP_FIGHTER_NAMES': 'old'}, [cache])
    other = (root / 'fighter-manifest.ini').read_text().replace('fighter_keys=100,100', 'fighter_keys=124,1000')
    (root / 'fighter-manifest.ini').write_text(other)
    source, env = prepare_helper(tmp_path, f"""
from test_mod_bridge import manifest
manifest(root, {{'RECOMP_FIGHTER_NAMES': 'new'}}, [Path({str(cache)!r})])
text = (root / 'fighter-manifest.ini').read_text().replace('fighter_keys=100,100', 'fighter_keys=124,1000')
(root / 'fighter-manifest.ini').write_text(text)
""")
    result = subprocess.run([str(bridge), str(tmp_path), 'fighter', 'RECOMP_FIGHTER_NAMES'], cwd=source, env=env,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 5
    assert 'compiled for another fighter key range' in result.stderr
    assert commands(root) == ['fighter-prepare']


@pytest.mark.parametrize('damage', [None, 'traversal', 'missing', 'redirect', 'root', 'budget'])
def test_managed_ui_layer_is_verified_transient_and_last(bridge, tmp_path, damage):
    name='fighter-ui-'+'c'*24
    projected='../'+name if damage=='traversal' else name
    root=fighter_data(tmp_path)
    cache=tmp_path/'names.bin';cache.write_bytes(b'names')
    manifest(root,{'RECOMP_FIGHTER_UI_TEXTURE_PACK':projected},[cache])
    source,env=prepare_helper(tmp_path,'raise SystemExit(9)')
    env.pop('RECOMP_TEXTURE_ROOT',None);env.pop('RECOMP_TEXTURE_PACKS',None)
    folder=tmp_path/name
    if damage!='missing':
        folder.mkdir();(folder/'manifest.ini').write_text('[pack]\nschema=1\n')
    if damage=='redirect':
        outside=tmp_path/'elsewhere';outside.mkdir()
        (folder/'manifest.ini').unlink();folder.rmdir()
        try:folder.symlink_to(outside,target_is_directory=True)
        except OSError:pytest.skip('Creating directory symlinks requires permission')
    if damage=='root':
        other=tmp_path/'other';other.mkdir();env['RECOMP_TEXTURE_ROOT']=str(other)
    env['RECOMP_TEXTURE_PACKS']='x'*1000 if damage=='budget' else 'existing-hd'
    result=subprocess.run([str(bridge),str(tmp_path),'fighter-ui'],cwd=source,env=env,
                          capture_output=True,text=True,timeout=15)
    if damage is None:
        assert result.returncode==0,result.stderr
        lines=result.stdout.splitlines()
        assert Path(lines[1]).resolve()==tmp_path.resolve()
        assert lines[2]=='existing-hd;'+name
        assert 'HD UI texture layer active' in result.stderr
    else:
        assert result.returncode==5,result.stderr
        assert 'HD UI texture layer active' not in result.stderr
    # All settings functions abort in this driver: this must remain a per-launch layer.


def test_language_manifest_matches_however_the_path_separators_are_spelled(bridge, tmp_path):
    """Python writes the language path through pathlib; the launcher builds its own string."""
    root = fighter_data(tmp_path)
    cache = tmp_path / 'names.bin'
    cache.write_bytes(b'names')
    language = (str(tmp_path) + '/frenchpack').replace('\\', '/')
    manifest(root, {'RECOMP_FIGHTER_NAMES': str(cache)}, [cache], language=language)
    source, env = prepare_helper(tmp_path, 'raise SystemExit(9)')
    result = subprocess.run([str(bridge), str(tmp_path), 'fighter-lang', 'RECOMP_FIGHTER_NAMES'], cwd=source, env=env,
                            capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ['1', 'RECOMP_FIGHTER_NAMES=' + str(cache)]
    assert commands(root) == []


def test_the_game_reports_the_digest_of_the_packs_it_loaded_and_nothing_otherwise(bridge, tmp_path):
    """B2: pc_fighters_set_digest() for packs loaded, no pack enabled, and packs off for this process."""
    digest = 'cd' * 32
    root = fighter_data(tmp_path)
    cache = tmp_path / 'names.bin'
    cache.write_bytes(b'names')
    manifest(root, {'RECOMP_FIGHTER_NAMES': str(cache)}, [cache], digest=digest)
    source, env = prepare_helper(tmp_path, 'raise SystemExit(9)')
    loaded = subprocess.run([str(bridge), str(tmp_path), 'fighter-set'], cwd=source, env=env, capture_output=True, text=True, timeout=20)
    assert loaded.returncode == 0, loaded.stderr
    assert loaded.stdout.splitlines() == ['digest=' + digest]
    assert '[FIGHTERS] set digest=' + digest + ' packs=1' in loaded.stderr
    off = subprocess.run([str(bridge), str(tmp_path), 'fighter-set'], cwd=source,
                         env={**env, 'DEFJAM_FIGHTERS_OFF': 'the fighter packs failed their start-up checks'},
                         capture_output=True, text=True, timeout=20)
    assert off.returncode == 0 and off.stdout.splitlines() == ['digest=']
    (root / 'view.ini').write_text((root / 'view.ini').read_text().replace('enabled=1', 'enabled=0'))
    none = subprocess.run([str(bridge), str(tmp_path), 'fighter-set'], cwd=source, env=env, capture_output=True, text=True, timeout=20)
    assert none.returncode == 0 and none.stdout.splitlines() == ['digest=']


def test_fighter_packs_cannot_change_while_the_game_runs(bridge, tmp_path):
    """C2: the game holds runtime.lock shared for its life; enable/disable fail at once, changing nothing."""
    data = tmp_path / 'data'
    root = data / 'mod-manager'
    root.mkdir(parents=True)
    state = {'schema': 1, 'installed': {}, 'fighters': ['alpha']}
    (root / 'state.json').write_text(json.dumps(state))
    (root / 'fighter-manifest.ini').write_text('[manifest]\nschema=3\n')
    before = {path.name: path.read_bytes() for path in root.iterdir() if path.is_file()}
    game = subprocess.Popen([str(bridge), str(data), 'hold'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert game.stdout.readline().strip() == 'locked'
        for command in ('fighter-disable', 'fighter-enable'):
            started = time.monotonic()
            result = subprocess.run([sys.executable, str(ROOT / 'setup/mods.py'), command, '--id', 'alpha',
                                     '--data-dir', str(data), '--capability', 'fighters-v1'],
                                    capture_output=True, text=True, timeout=30)
            assert time.monotonic() - started < 10
            assert result.returncode == 1, result.stdout + result.stderr
            events = [json.loads(line) for line in result.stdout.splitlines() if line.startswith('{')]
            assert events[-1]['event'] == 'error' and 'running' in events[-1]['message']
    finally:
        game.communicate('done\n', timeout=10)
    after = {path.name: path.read_bytes() for path in root.iterdir() if path.is_file() and path.name in before}
    assert after == before


CHECK_HELPER = r'''
import sys, time
from pathlib import Path
root = Path(sys.argv[sys.argv.index('--data-dir') + 1]) / 'mod-manager'
root.mkdir(parents=True, exist_ok=True)
with (root / 'commands.txt').open('a') as record:
    record.write(sys.argv[1] + '\n')
(root / 'view.ini').write_text(
    '[manager]\nmessage=Verified\ncatalogue=ok\n'
    '[catalogue.alpha]\nid=alpha\nname=Alpha\ninstalled=1.0.0\nlatest=1.1.0\ncompatible=1\nupdate=1\n'
    '[catalogue.beta]\nid=beta\nname=Beta\ninstalled=1.0.0\nlatest=1.0.0\ncompatible=1\nupdate=0\n'
    '[catalogue.gamma]\nid=gamma\nname=Gamma\ninstalled=1.0.0\nlatest=2.0.0\ncompatible=0\nupdate=1\n')
if sys.argv[1] == 'check-updates':
    (root / 'progress.ini').write_text('[progress]\nmessage=Catalogue verified and refreshed\ndone=0\ntotal=0\n')
    if SLOW:
        time.sleep(3)
        (root / 'finished.txt').write_text('finished')
'''


def check_run(bridge, tmp_path, mode, slow):
    source = tmp_path / 'helper source'
    (source / 'setup').mkdir(parents=True)
    (source / 'setup/mods.py').write_text(CHECK_HELPER.replace('SLOW', repr(slow)), encoding='utf-8')
    env = {**os.environ, 'DEFJAM_MOD_PYTHON': sys.executable}
    env.pop('DEFJAM_INSTALL_DIR', None)
    data = tmp_path / 'data'
    result = subprocess.run([str(bridge), str(data), mode], cwd=source, env=env, capture_output=True, text=True, timeout=30)
    return result, data / 'mod-manager'


def test_startup_update_check_is_invisible_and_counts_only_installable_updates(bridge, tmp_path):
    result, state = check_run(bridge, tmp_path, 'check', False)
    assert result.returncode == 0, result.stdout + result.stderr
    # Not busy (Play and the Mods buttons stay usable), and the helper's own message never reaches the status line.
    assert result.stdout.splitlines() == ['busy=0 status=0', 'done=1 updates=1 status=0']
    assert (state / 'commands.txt').read_text().split() == ['check-updates']


@pytest.mark.parametrize('mode', ['check-then-status', 'check-then-lock'])
def test_startup_update_check_is_ended_by_the_next_mod_command_and_by_the_game(bridge, tmp_path, mode):
    result, state = check_run(bridge, tmp_path, mode, True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert ('status-done busy=0' if mode == 'check-then-status' else 'lock=1') in result.stdout
    # The check would have finished after three seconds: it must have been ended, not left running.
    time.sleep(4)
    assert not (state / 'finished.txt').exists()
    expected = ['check-updates', 'status'] if mode == 'check-then-status' else ['check-updates']
    assert (state / 'commands.txt').read_text().split() == expected
