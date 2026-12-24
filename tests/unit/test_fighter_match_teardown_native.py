"""Pause Quit must thaw selection only after native/adapter destruction returns."""
import os
from pathlib import Path
import re
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]


def definition(text, name):
    match = re.search(r'(?:static )?(?:void|uint32_t|int) ' + re.escape(name) + r'\([^)]*\)\s*\{', text)
    assert match, name
    end, depth = match.end(), 1
    while depth:
        depth += (text[end] == '{') - (text[end] == '}')
        end += 1
    return text[match.start():end]


DRIVER = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "fighter_window.h"
#include "patches/fighter_runtime.h"
static FighterWindow s_window;
static FighterWindowRow s_combat[4];
static uint32_t guest[0x400000 / sizeof(uint32_t)];
#define MEM32(address) guest[(address) / sizeof(uint32_t)]
static int s_immutable_reuse, stage, validates, expected_frozen, fail_pool;
static uint8_t live;
static unsigned caf_clears;
uint32_t g_ecx = 0x349760;
static void still_owned(void) {
    assert(s_window.frozen == expected_frozen);
    if (expected_frozen) assert(!fighter_window_clear(&s_window, UINT32_MAX));
}
void defjam_fighter_motion_release(uint32_t owner) {
    assert(owner == g_ecx && stage == 0); still_owned(); stage = 1;
}
void defjam_fighter_cinematic_cache_release(uint32_t owner) {
    assert(owner == g_ecx && stage == 1); still_owned(); stage = 2;
}
void sub_00089310_gen(void) { assert(stage == 2); still_owned(); stage = 3; }
void defjam_fighter_finishers_release(uint32_t owner) {
    assert(owner == g_ecx && stage == 3); still_owned(); stage = 4;
}
void defjam_fighter_film_release(void) { assert(stage == 4); still_owned(); stage = 5; }
void defjam_fighter_cpu_released(void) {
    assert(stage == 5); still_owned(); stage = 6;
    if (fail_pool) exit(23);
}
void defjam_fighter_caf_clear(void) { assert(stage == 6); still_owned(); ++caf_clears; }
static void validate_immutable_banks(void) { assert(stage == 6); still_owned(); ++validates; }
static void cancel_database_probe(void) { assert(stage == 6); still_owned(); }
static void fighter_stop(const char *message) { (void)message; abort(); }
static unsigned xbox_HeapLiveBytes(void) { return 10; }
static unsigned xbox_ContiguousLiveBytes(void) { return 20; }
@DEFINITIONS@
static int test_combat_moves(const char *mode) {
    const uint32_t actor = 0x3B92E0u;
    const uint32_t matrix = 0x3B9288u;
    FighterCombatMoves moves = {0};
    s_combat[0].core_id = 7;
    s_combat[0].archetype = 12;
    s_combat[0].blazins = 0x04030201u;
    for (unsigned i = 0; i < 4; ++i) {
        MEM32(actor + i * 0x12E8u + 0x28) = UINT32_MAX;
        MEM32(matrix + i * 4) = i + 10;
    }
    MEM32(0x3B90B8u) = !strcmp(mode, "combat-donor") ? 50 : 6;
    defjam_fighter_combat_start();
    if (!strcmp(mode, "combat-donor")) {
        assert(MEM32(0x3B90B8u) == 50 && !s_combat[0].blazins);
        return 0;
    }
    assert(MEM32(0x3B90B8u) == 11);
    MEM32(actor + 0x28) = 0;
    MEM32(actor + 0x2C) = !strcmp(mode, "combat-identity") ? 50 : 11;
    if (!strcmp(mode, "combat-duplicate")) {
        MEM32(actor + 0x12E8u + 0x28) = 0;
        MEM32(actor + 0x12E8u + 0x2C) = 11;
    }
    defjam_fighter_combat_moves(&moves, 0);
    if (!strcmp(mode, "combat-restore")) {
        assert(moves.borrowed_slots == 1 && MEM32(matrix) == 1);
        MEM32(actor + 0x28) = UINT32_MAX;
    } else {
        assert(!moves.borrowed_slots && MEM32(matrix) == 10);
    }
    defjam_fighter_combat_moves(&moves, 1);
    for (unsigned i = 0; i < 4; ++i) assert(MEM32(matrix + i * 4) == i + 10);
    return 0;
}
int main(int argc, char **argv) {
    assert(argc == 2);
    if (!strncmp(argv[1], "combat-", 7)) return test_combat_moves(argv[1]);
    s_window.bytes = strcmp(argv[1], "no-window") ? &live : NULL;
    s_immutable_reuse = strcmp(argv[1], "immutable-off") != 0;
    expected_frozen = strcmp(argv[1], "not-frozen") != 0;
    fail_pool = !strcmp(argv[1], "pool-live");
    for (unsigned cycle = 0; cycle < 2; ++cycle) {
        s_window.frozen = expected_frozen;
        s_window.selected[0] = cycle + 1;
        s_window.selected[1] = cycle + 3;
        s_combat[0].blazins = 1;
        stage = validates = 0;
        sub_00089310();
        assert(stage == 6 && caf_clears == cycle + 1);
        assert(!s_combat[0].blazins);
        assert(s_window.selected[0] == cycle + 1 && s_window.selected[1] == cycle + 3);
        if (s_window.bytes && s_immutable_reuse && expected_frozen) {
            assert(validates == 1 && !s_window.frozen);
            assert(fighter_window_clear(&s_window, UINT32_MAX));
            assert(!s_window.selected[0] && !s_window.selected[1]);
        } else assert(!validates && s_window.frozen == expected_frozen);
    }
    return 0;
}
'''


@pytest.fixture(scope='module')
def teardown_probe(tmp_path_factory):
    cc = shutil.which('cl') if os.name == 'nt' else shutil.which('cc')
    if not cc:
        pytest.skip('Native C compiler unavailable')
    manual = (ROOT / 'src/recomp_manual.c').read_text(encoding='utf-8')
    runtime = (ROOT / 'src/patches/fighter_runtime.c').read_text(encoding='utf-8')
    definitions = '\n'.join([definition(runtime, 'finish_selection'),
                              definition(runtime, 'defjam_fighter_match_unloaded'),
                              definition(runtime, 'defjam_fighter_combat_start'),
                              definition(runtime, 'defjam_fighter_combat_moves'),
                              definition(manual, 'sub_00089310')])
    folder = tmp_path_factory.mktemp('fighter-match-teardown')
    source = folder / 'probe.c'
    source.write_text(DRIVER.replace('@DEFINITIONS@', definitions), encoding='utf-8')
    exe = folder / ('probe.exe' if os.name == 'nt' else 'probe')
    inputs = [str(source), str(ROOT / 'src/hooks/fighter_window.c')]
    command = ([cc, '/nologo', '/W4', '/WX', '/D_CRT_SECURE_NO_WARNINGS',
                '/I' + str(ROOT / 'src/hooks'), '/I' + str(ROOT / 'src'), *inputs, '/Fe' + str(exe)] if os.name == 'nt'
               else [cc, '-std=c11', '-Wall', '-Wextra', '-Werror', '-I', str(ROOT / 'src/hooks'),
                     '-I', str(ROOT / 'src'), *inputs, '-o', str(exe)])
    result = subprocess.run(command, cwd=folder, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    return exe


@pytest.mark.parametrize('mode', ['active', 'immutable-off', 'no-window', 'not-frozen', 'pool-live'])
def test_pause_quit_keeps_ownership_until_verified_destruction(teardown_probe, mode):
    result = subprocess.run([str(teardown_probe), mode], capture_output=True, text=True, timeout=10)
    assert result.returncode == (23 if mode == 'pool-live' else 0), result.stdout + result.stderr


@pytest.mark.parametrize('mode', ['donor', 'identity', 'duplicate', 'restore'])
def test_combat_move_override_checks_actor_and_restores_borrowed_state(teardown_probe, mode):
    result = subprocess.run([str(teardown_probe), 'combat-' + mode], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
