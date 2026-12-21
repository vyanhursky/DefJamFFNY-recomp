"""Freeze the startup redirect chain before changing its ownership (issue #247)."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess

import pytest

from test_langpack import lp
from test_fighter_match_teardown_native import definition
from test_songs import Db, build_database

ROOT = Path(__file__).resolve().parents[2]

DRIVER = r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "host.h"
#include "pc_language.h"
#include "pc_songs.h"
#include "recomp_settings.h"

#ifdef _WIN32
typedef wchar_t fighter_host_char;
#else
typedef char fighter_host_char;
#endif
BOOL (*g_xbox_game_file_redirect)(const char *, fighter_host_char *, DWORD);

static BOOL (*s_previous_redirect)(const char *, fighter_host_char *, DWORD);
static char s_fighter_sod[2048], s_fighter_screens[2048], s_fighter_assets[3][2048];
static const char *s_asset_targets[] = {"assets/v2ip.viv", "assets/entity.xml", "assets/nis.viv"};
static void fighter_stop(const char *message) {
    fprintf(stderr, "%s\n", message);
    exit(71);
}
static const char *defjam_fighter_motion_path(void) { return NULL; }
static const char *defjam_fighter_voice_path(void) { return NULL; }
static const char *defjam_fighter_ai_path(void) { return NULL; }
static const char *defjam_fighter_cinematic_path(void) { return NULL; }
static const char *defjam_fighter_finishers_path(void) { return NULL; }
static const char *defjam_fighter_events_tags_path(void) { return NULL; }
static const char *defjam_fighter_events_cameras_path(void) { return NULL; }
static const char *defjam_fighter_animation_path(void) { return NULL; }
void song_cursor_register(const char *id, const char *dir, int interactive) {
    (void)id; (void)dir; (void)interactive;
}
void song_cursor_clear(void) {}

@FIGHTER_REDIRECT@

static void observe(const char *stage, const char *relative) {
    fighter_host_char native[2048];
    char utf8[8192];
    if (!g_xbox_game_file_redirect || !g_xbox_game_file_redirect(relative, native, 2048)) {
        printf("%s %s => unchanged\n", stage, relative);
        return;
    }
#ifdef _WIN32
    assert(WideCharToMultiByte(CP_UTF8, 0, native, -1, utf8, sizeof utf8, NULL, NULL));
#else
    snprintf(utf8, sizeof utf8, "%s", native);
#endif
    printf("%s %s => %s\n", stage, relative, utf8);
}

int main(int argc, char **argv) {
    assert(argc == 7);
    const char *data = argv[1], *game = argv[2], *mode = argv[3];
    const char *sod = "ASSETS\\DJV2.SoD", *screens = "Screens\\Screens.VIV";
    RecompSetting settings[16];
    size_t language_count = pc_language_settings(settings, 8);
    size_t song_count = pc_songs_settings(settings + language_count, 8);
    recomp_settings_register(settings, language_count + song_count);

    pc_language_start(data, game);
    observe("language", "GConfig.XML");
    if (!strcmp(mode, "songs-first"))
        pc_songs_start(data, game);
    if (strcmp(mode, "language-songs")) {
        assert(snprintf(s_fighter_sod, sizeof s_fighter_sod, "%s/fighter.sod", data)
               < (int)sizeof s_fighter_sod);
        assert(snprintf(s_fighter_assets[1], sizeof s_fighter_assets[1], "%s/fighter.xml", data)
               < (int)sizeof s_fighter_assets[1]);
        if (!strcmp(mode, "shared-screens") || !strcmp(mode, "composed")) {
            assert(strlen(argv[4]) < sizeof s_fighter_screens);
            strcpy(s_fighter_screens, argv[4]);
            if (!strcmp(mode, "composed")) {
                assert(pc_language_adopt_composed_file(screens, argv[5], argv[4], argv[6]) == 1);
                s_fighter_screens[0] = 0;
            }
        }
        /* Admission is tested elsewhere. Install the already admitted test
         * paths at the same registration point as start_fighter_resources(). */
        s_previous_redirect = g_xbox_game_file_redirect;
        g_xbox_game_file_redirect = fighter_file_redirect;
    }
    observe("before-songs", sod);
    observe("before-songs", screens);
    if (strcmp(mode, "songs-first"))
        pc_songs_start(data, game);

    observe("final", sod);
    observe("final", screens);
    observe("final", "GConfig.XML");
    observe("final", "Assets\\ENTITY.XML");
    observe("final", "assets/djv2.sod.extra");
    return 0;
}
'''


@pytest.fixture(scope='module')
def redirect_tool(tmp_path_factory):
    toolkit = ROOT / 'tools/xboxrecomp/src/settings'
    compiler = shutil.which('cl' if os.name == 'nt' else 'cc')
    if not compiler or not (toolkit / 'recomp_settings.c').is_file():
        pytest.skip('redirect fixture needs a native C compiler and the toolkit submodule')
    folder = tmp_path_factory.mktemp('redirect-native')
    (folder / 'host.h').write_text(
        '#include <windows.h>\n#define HOST_SEP "\\\\"\n' if os.name == 'nt' else
        'typedef int BOOL;\ntypedef unsigned int DWORD;\n#define TRUE 1\n#define FALSE 0\n#define HOST_SEP "/"\n')
    source = (ROOT / 'src/patches/fighter_runtime.c').read_text(encoding='utf-8')
    redirect = source[source.index('static int file_name('):source.index('#define FIGHTER_SIDECAR_MAX')]
    driver = folder / 'driver.c'
    driver.write_text(DRIVER.replace('@FIGHTER_REDIRECT@', redirect))
    exe = folder / ('redirects.exe' if os.name == 'nt' else 'redirects')
    hooks = ROOT / 'src/hooks'
    sources = [driver, *[hooks / (name + '.c') for name in (
        'pc_language', 'pc_language_settings', 'pc_speech_subs', 'pc_songs', 'pc_songs_settings',
        'song_library', 'song_convert', 'song_decoders')], toolkit / 'recomp_settings.c']
    includes = [folder, hooks, toolkit]
    cmd = ([compiler, '/nologo', '/O2', '/TC', *['/I' + str(p) for p in includes], *map(str, sources),
            '/Fe:' + str(exe)] if os.name == 'nt' else
           [compiler, '-O2', *['-I' + str(p) for p in includes], *map(str, sources),
            '-o', str(exe), '-pthread', '-lm'])
    result = subprocess.run(cmd, cwd=folder, text=True, capture_output=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
    return exe


def database(label, tables):
    return build_database([dict(name=label, Album='Album', Artist='Artist', Entity='song',
                                Unknown=0, Title=label)], extra_tables=tables)


def run_case(tool, tmp, mode, language_database=False):
    game, data = tmp / 'game', tmp / 'data'
    ordinary = {'gconfig.xml': b'<config>Retail</config>',
                'screens/screens.viv': b'retail screens',
                'assets/djv2.sod': database('Retail song', ('Venue',))}
    translations = {'gconfig.xml': b'<config>Language</config>', 'screens/screens.viv': b'language screens'}
    if language_database:
        translations['assets/djv2.sod'] = database('Translated song', ('Venue',))
    for target, payload in ordinary.items():
        path = game / target
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    pack = data / 'mods' / 'test-language'
    (pack / 'patches').mkdir(parents=True)
    ini = ['[language]', 'schema=1', 'name=Test Language', 'language=xx', '[files]']
    for index, (target, translated) in enumerate(translations.items()):
        delta = 'patches/%d.djd' % index
        (pack / delta).write_bytes(lp.delta_make(ordinary[target], translated))
        ini.append(target + ' = ' + delta)
    (pack / 'language.ini').write_text('\n'.join(ini) + '\n')
    (data / 'fighter.sod').write_bytes(database('Fighter base song', ('Character', 'Venue')))
    (data / 'fighter.xml').write_text('<entity/>')
    composed = data / 'composed.viv'
    composed.write_bytes(b'language screens with fighter presentation')
    env = {k: v for k, v in os.environ.items() if not k.startswith('RECOMP_')}
    env.update(RECOMP_SETTINGS='none', RECOMP_LANGUAGE_PACK='test-language', RECOMP_SONGS_RESTORED='0',
               RECOMP_SONGS_CUSTOM='0', RECOMP_TEST_SONG_ADD='extra|Extra song|Artist|Album')
    return subprocess.run([tool, data, game, mode, composed, hashlib.sha256(translations['screens/screens.viv']).hexdigest(),
                           hashlib.sha256(composed.read_bytes()).hexdigest()], env=env, cwd=tmp, encoding='utf-8',
                          capture_output=True, timeout=30)


@pytest.mark.parametrize(('mode', 'language_database', 'base_title'), [
    ('composed', False, 'Fighter base song'),
    ('language-songs', True, 'Translated song'),
])
def test_song_database_uses_admitted_base_and_other_files_fall_through(redirect_tool, tmp_path, mode,
                                                                      language_database, base_title):
    result = run_case(redirect_tool, tmp_path, mode, language_database)
    assert result.returncode == 0, result.stdout + result.stderr
    observed = dict(line.split(' => ', 1) for line in result.stdout.splitlines())
    data = tmp_path / 'data'
    sod = observed[r'final ASSETS\DJV2.SoD']
    assert Path(sod) == data / 'cache/songs/djv2.sod'
    assert Path(observed['final GConfig.XML']).read_bytes() == b'<config>Language</config>'
    assert observed['final assets/djv2.sod.extra'] == 'unchanged'
    db = Db(Path(sod).read_bytes())
    assert {db.strings[db.row(record)[5]] for record in db.name_index('Song')[1]} == {base_title, 'Extra song'}
    if mode == 'composed':
        assert Path(observed[r'before-songs ASSETS\DJV2.SoD']) == data / 'fighter.sod'
        assert Path(observed[r'final Screens\Screens.VIV']) == data / 'composed.viv'
        assert Path(observed[r'final Assets\ENTITY.XML']) == data / 'fighter.xml'
        original = Db((data / 'fighter.sod').read_bytes())
        _, records = original.name_index('Character')
        assert db.name_index('Character') == original.name_index('Character')
        assert [db.row(r) for r in records] == [original.row(r) for r in records]
    else:
        assert Path(observed[r'final Screens\Screens.VIV']).read_bytes() == b'language screens'
        assert observed[r'final Assets\ENTITY.XML'] == 'unchanged'


@pytest.mark.parametrize(('mode', 'language_database', 'requested'), [
    ('shared-screens', False, 'before-songs ASSETS'),
    ('fighter-language-sod', True, 'language GConfig.XML'),
    ('songs-first', False, 'language GConfig.XML'),
])
def test_uncomposed_shared_files_stop_at_the_fighter_guard(redirect_tool, tmp_path, mode,
                                                            language_database, requested):
    result = run_case(redirect_tool, tmp_path, mode, language_database)
    assert result.returncode == 71, result.stdout + result.stderr
    assert requested in result.stdout
    assert 'Fighter research and another mod both replace the same game file.' in result.stderr
    assert 'final ' not in result.stdout


def test_game_registers_language_then_fighters_then_songs():
    source = (ROOT / 'src/hooks/pc_settings.c').read_text(encoding='utf-8')
    startup = definition(source, 'pc_settings_init')
    calls = re.findall(r'\b(pc_language_start|pc_fighters_prepare|defjam_fighter_runtime_start|pc_songs_start)'
                       r'\s*\((?!(?:void|const)\b)', startup)
    assert calls == ['pc_language_start', 'pc_fighters_prepare', 'defjam_fighter_runtime_start', 'pc_songs_start']
