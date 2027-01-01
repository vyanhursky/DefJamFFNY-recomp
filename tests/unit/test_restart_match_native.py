"""Exercise the rematch hook at its guest tick and pause callback boundaries."""
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from test_fighter_ui_native import TYPES


ROOT = Path(__file__).resolve().parents[2]
TOOLKIT = ROOT / 'tools/xboxrecomp/src'

DRIVER = r'''
#include <assert.h>
#include <string.h>
#include "host.h"
#include "input_host.h"
#include "hooks/pc_restart_match.h"
#include "recomp/gen/recomp_types.h"

enum {
    MANAGER = 0x1000, SCREEN = 0x2000, PAUSE = 0x3000, TEXT = 0x4000,
    POST_EFFECT_PRESET = 0x3A0188 + 0x80,
    POST_EFFECT_BLEND_TICKS = 0x3A0188 + 0x84,
    POST_EFFECT_PREVIOUS_PRESET = 0x3A0188 + 0x90,
};
unsigned char memory[0x500000];
uint32_t g_eax, g_ecx, g_edx, g_esp, g_ebx, g_esi, g_edi, g_ebp;
int g_fp_top;
static ULONGLONG time_ms;
static unsigned connected = 3, chords, restarts, initialized, audio_events, post_effect_resets;
static int overlay, campaign, busy, closes;
unsigned djtt_story_campaign_owned_capture_match(void) { return campaign ? 5 : 0; }
int djtt_native_hub_input_is_bound(unsigned n) { return n == 5; }
int save_activity_busy(void) { return busy; }
void host_request_close(void) { ++closes; }

ULONGLONG GetTickCount64(void) { return time_ms; }
int pc_ui_overlay_open(void) { return overlay; }
int xbox_HostInputUiActive(void) { return overlay; }
int xbox_HostInputActive(void) { return 1; }
DWORD xbox_InputGetState(DWORD port, XBOX_INPUT_STATE *state)
{
    (void)port; (void)state;
    assert(0); /* Host pad shortcuts observe physical input, even when remapped. */
    return 1;
}
int xbox_HostInputRawPad(int slot, InputRaw *raw)
{
    memset(raw, 0, sizeof(*raw));
    if (chords & (1u << slot)) {
        raw->src[INPUT_SRC_LEFT_SHOULDER] = 32767;
        raw->src[INPUT_SRC_RIGHT_SHOULDER] = 32767;
        raw->src[INPUT_SRC_RIGHT_STICK_CLICK] = 32767;
    }
    return (connected & (1u << slot)) != 0;
}
void sub_00029680(void) { assert(campaign || MEM32(g_esp + 4) == 18); g_eax = TEXT; }
void sub_000CCF20(void) { assert(g_ecx == PAUSE); ++initialized; }
void sub_000BD720(void) { assert(MEM32(g_esp + 4) == 0xF0000000u + audio_events++); }
void sub_000D8DD0(void)
{
    assert(MEM32(g_esp + 4) == 0xF000000Cu && MEM32(g_esp + 8) == 0);
    MEM32(POST_EFFECT_PRESET) = 0;
    MEM32(POST_EFFECT_BLEND_TICKS) = 0;
    ++post_effect_resets;
}
void sub_00077020(void)
{
    assert(g_ecx == MANAGER && (MEM32(0x37514C) & 0x400u));
    assert(MEM32(PAUSE + 0x24) == 0 && audio_events == 2);
    assert(!MEM32(POST_EFFECT_PRESET) && !MEM32(POST_EFFECT_BLEND_TICKS));
    ++restarts;
}
static void tick(unsigned time, unsigned held)
{
    time_ms = time;
    chords = held;
    pc_restart_match_tick(SCREEN, 0x2C);
    assert(g_esp == 0x4F0000);
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    unsigned preset = strcmp(argv[1], "active") == 0;
    unsigned blend = strcmp(argv[1], "fading") == 0 ? 120 : 0;
    g_esp = 0x4F0000;
    MEM32(0x2FB1A4) = MANAGER;
    MEM32(0x2FB1BC) = 1;
    MEM32(MANAGER + 0x18) = SCREEN;
    MEM32(SCREEN + 0x2C) = PAUSE;
    MEM8(PAUSE + 0x23) = 1;
    MEM32(0x376F80) = 5;
    MEM32(0x3B8F30) = 1;
    MEM32(POST_EFFECT_PRESET) = preset;
    MEM32(POST_EFFECT_BLEND_TICKS) = blend;
    MEM32(POST_EFFECT_PREVIOUS_PRESET) = blend ? 1 : 0;

    tick(10, 1);
    tick(900, 2); /* P2 cannot inherit P1's elapsed hold. */
    tick(1010, 2);
    tick(1899, 2);
    assert(MEM32(PAUSE + 0x24) == 0);
    tick(1900, 2);
    assert(MEM32(PAUSE + 0x24) == 4 && MEM32(PAUSE + 0x2C) == 1);
    assert(pc_restart_match_pause_text(0xCF3D3) == TEXT);
    assert(MEM16(TEXT) == 'R' && MEM16(TEXT + 2) == 'E' && MEM16(TEXT + 14) == '?');
    assert(pc_restart_match_pause_heading(0xCF3FC) && pc_restart_match_pause_heading(0xCF40C));
    assert(!pc_restart_match_pause_heading(0xCF238)); /* Yes/No font. */
    assert(!MEM8(PAUSE + 0x20) && !restarts && initialized == 1);

    pc_restart_match_pause_button(PAUSE, 0x10); /* No. Native handler returns to pause. */
    MEM32(PAUSE + 0x24) = 1;
    tick(4000, 2);
    tick(7000, 2);
    assert(MEM32(PAUSE + 0x24) == 1 && !restarts && !MEM32(0x37514C));
    assert(MEM32(POST_EFFECT_PRESET) == preset && MEM32(POST_EFFECT_BLEND_TICKS) == blend);
    assert(!post_effect_resets);
    assert(pc_restart_match_pause_text(0xCF3D3) == 0);
    assert(!pc_restart_match_pause_heading(0xCF3FC));

    tick(7100, 0);
    overlay = 1;
    tick(7200, 1);
    overlay = 0;
    tick(9300, 1);
    assert(MEM32(PAUSE + 0x24) == 1);
    tick(9400, 0);
    MEM32(PAUSE + 0x28) = 3;
    tick(9500, 1);
    tick(10500, 1);
    assert(MEM32(PAUSE + 0x24) == 4 && MEM32(PAUSE + 0x2C) == 0);

    MEM8(PAUSE + 0x20) = 1;
    pc_restart_match_pause_button(PAUSE, 0x10);
    assert(!MEM8(PAUSE + 0x20) && !restarts);
    MEM32(PAUSE + 0x24) = 1;
    tick(11600, 1);
    assert(restarts == 1 && MEM32(PAUSE + 0x24) == 0);
    assert(post_effect_resets == (unsigned)(preset || blend));

    MEM32(PAUSE + 0x24) = 1; /* Open the pause menu in the restarted fight. */
    tick(11700, 0);
    tick(11800, 2);
    connected = 1; /* A disconnect breaks the hold. */
    tick(13500, 2);
    connected = 3;
    tick(13900, 2);
    assert(MEM32(PAUSE + 0x24) == 1);
    tick(14900, 2);
    assert(MEM32(PAUSE + 0x24) == 4);
    connected = 1;
    tick(16000, 2);
    assert(MEM32(PAUSE + 0x24) == 1 && MEM32(PAUSE + 0x2C) == 0 && restarts == 1);

    MEM32(0x3B8F30) = 2; /* The genuine match result owns the next screen. */
    tick(16100, 1);
    tick(18100, 1);
    assert(MEM32(PAUSE + 0x24) == 1 && restarts == 1);
    campaign = 1;
    MEM32(0x3B8F30) = 1;
    MEM32(PAUSE + 0x24) = 4;
    tick(18200, 0);
    MEM8(PAUSE + 0x20) = 1;
    pc_restart_match_pause_button(PAUSE, 0x10);
    assert(!closes && !MEM8(PAUSE + 0x20));
    assert(pc_restart_match_pause_text(0xCF3D3) == TEXT && MEM16(TEXT) == 'E');
    assert(MEM16(pc_restart_match_pause_text(0xCF4A0)) == 'C');
    pc_restart_match_pause_button(PAUSE, 0x10);
    assert(!closes);
    busy = 1;
    MEM8(PAUSE + 0x20) = 1;
    pc_restart_match_pause_button(PAUSE, 0x10);
    assert(!closes && !MEM8(PAUSE + 0x20));
    busy = 0;
    MEM8(PAUSE + 0x20) = 1;
    pc_restart_match_pause_button(PAUSE, 0x10);
    assert(closes == 1 && !MEM8(PAUSE + 0x20));
    campaign = 0;
    tick(18300, 0);
    assert(!pc_restart_match_pause_text(0xCF3D3));
    MEM8(PAUSE + 0x20) = 1;
    pc_restart_match_pause_button(PAUSE, 0x10);
    assert(closes == 1 && MEM8(PAUSE + 0x20));
    return 0;
}
'''


def test_native_quick_rematch(tmp_path):
    compiler = shutil.which('cc')
    if sys.platform == 'win32' or not compiler or not (TOOLKIT / 'input/input_host.h').exists():
        pytest.skip('needs a POSIX C compiler and the pinned input headers')
    guest = tmp_path / 'recomp/gen'
    guest.mkdir(parents=True)
    (guest / 'recomp_types.h').write_text(TYPES + '\n#define MEM16(a) (*(uint16_t *)(memory+(a)))\n')
    (tmp_path / 'host.h').write_text('#include "platform/win32_compat.h"\n')
    driver = tmp_path / 'rematch.c'
    driver.write_text(DRIVER)
    executable = tmp_path / 'rematch'
    subprocess.run([
        compiler, '-std=c11', '-Wall', '-Wextra', '-Werror',
        '-I', str(tmp_path), '-I', str(ROOT / 'src'),
        '-I', str(TOOLKIT), '-I', str(TOOLKIT / 'input'), '-I', str(TOOLKIT / 'settings'),
        str(driver), str(ROOT / 'src/hooks/pc_restart_match.c'), '-o', str(executable),
    ], check=True)
    for tint in ('active', 'fading', 'off'):
        subprocess.run([executable, tint], check=True)
