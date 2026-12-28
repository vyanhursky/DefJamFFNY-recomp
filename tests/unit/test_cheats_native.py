"""The cheats (src/patches/cheats.c) against synthetic guest memory, with the real settings registry.

Each fight cheat is checked at the guest fields and calls the live runs confirmed (PR #97,
docs/research/cheat-menu.md): who it applies to, the health routine's delta, the Blazin' gate and the
momentum-gain call, the model scale nodes; then the Story slot, the one-shot requests, the style
encoding and the Story hero's match setup at Game.StartGame. The launcher's fighter list is checked too.
"""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from test_fighter_match_teardown_native import definition

ROOT = Path(__file__).resolve().parents[2]

DRIVER = r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "recomp/gen/recomp_types.h"
#include "recomp_settings.h"
#include "patches/cheats.h"
#include "patches/battle_cpu.h"
#include "input_host.h"

unsigned char memory[0x500000];
uint32_t g_eax, g_ecx = 0x55, g_edx, g_ebx, g_esp = 0x1000, g_ebp, g_esi, g_edi;
int g_fp_top, g_fp_cmp;
uint16_t g_fp_cc;
double g_fp_stack[8];
static int ready_calls, ready_slot = -1, gain_calls, gain_fills = 1, styles_calls;
static uint32_t gain_record, gain_amount, styles_this;
static int ko_calls, overlay;
static unsigned ko_slots;
static unsigned focus_epoch;
static uint64_t ticks = 100;
static InputRaw pad;

uint64_t mock_ticks(void) { return ticks; }
unsigned pc_input_focus_epoch(void) { return focus_epoch; }
int pc_ui_overlay_open(void) { return overlay; }
int xbox_HostInputUiActive(void) { return overlay; }
int xbox_HostInputRawPad(int port, InputRaw *raw) { assert(port == 0); *raw = pad; return 1; }
void defjam_test_instant_ko(int slot) { ko_slots |= 1u << slot; }

#define R(slot) (0x3B92E0u + (uint32_t)(slot) * 0x12E8u)
static float getf(uint32_t va) { float f; uint32_t b = MEM32(va); memcpy(&f, &b, 4); return f; }
static void setf(uint32_t va, float f) { uint32_t b; memcpy(&b, &f, 4); MEM32(va) = b; }

/* The guest routines cheats.c calls: cdecl or thiscall, the callee pops its return address. */
void sub_000B0130(void) { ready_calls++; ready_slot = (int)MEM32(g_esp + 4); assert(MEM32(g_esp + 8) == 1); g_esp += 4; }
void sub_001A5190(void)
{
    gain_calls++;
    gain_record = MEM32(g_esp + 4);
    gain_amount = MEM32(g_esp + 8);
    if (gain_fills) { MEM32(gain_record + 0x364) = 0x42C60000u; MEM8(gain_record + 0x93E) |= 1; }
    g_esp += 4;
}
void sub_00014C20(void) { styles_calls++; styles_this = g_ecx; g_esp += 4; }
void sub_001A50B0(void)
{
    uint32_t target = MEM32(g_esp + 4);
    assert(!g_ecx && (target == R(1) || target == R(2) || target == R(3)));
    assert(!MEM32(g_esp + 12) && !MEM32(g_esp + 16));
    cheats_health_change();
    assert(getf(g_esp + 8) == -101.0f);
    setf(target + 0x350, 0.0f);
    g_eax = 42; g_fp_top = 3; g_fp_stack[2] = 12;
}
void sub_001B3CA0(void)
{
    uint32_t target = MEM32(g_esp + 4);
    assert(!g_ecx && (target == R(1) || target == R(2) || target == R(3)));
    assert(MEM32(g_esp + 8) == 24 && getf(target + 0x350) == 0.0f);
    MEM32(target + 0x30) = 24;
    g_edx = 15; g_fp_cmp = 1; g_fp_cc = 8; g_fp_stack[2] = 14;
    ko_calls++;
}

/* sub_001A50B0(record, delta, flags, extra) as its entry hook sees it. */
static float health_call(int slot, float delta, uint32_t ret)
{
    g_esp = 0x2000;
    MEM32(g_esp) = ret;
    MEM32(g_esp + 4) = R(slot);
    setf(g_esp + 8, delta);
    cheats_health_change();
    return getf(0x2000 + 8);
}

static void fighter(int slot, int cpu)
{
    MEM32(R(slot) + 0x28) = (uint32_t)slot;
    MEM8(R(slot) + 0x937) = (uint8_t)cpu;
    setf(R(slot) + 0x354, 200.0f);
    setf(R(slot) + 0x358, 150.0f);
    setf(R(slot) + 0x350, 100.0f);
    setf(R(slot) + 0x364, 20.0f);
    MEM8(R(slot) + 0x93E) = 0;
}

static void test_battle_cpu_p1(void)
{
    uint32_t control = R(0) + 0x937;
    fighter(0, 4);  /* human, with the team bit set */
    fighter(1, 1);
    MEM32(0x3B8F30) = 1;
    cheats_on_funccall("Game.StartBattleMode()");
    cheats_match_start();
    cheats_fight_step();
    assert(MEM8(control) == 4);
    recomp_settings_set("cheats", "battle_cpu_p1", 1);
    cheats_apply_settings();
    cheats_fight_step();
    assert(MEM8(control) == 5 && MEM8(R(1) + 0x937) == 1);
    recomp_settings_set("cheats", "battle_cpu_p1", 0);
    cheats_apply_settings();
    cheats_fight_step();
    assert(MEM8(control) == 4);
    fighter(0, 1);
    fighter(1, 0);
    fighter(2, 0);
    recomp_settings_set("cheats", "battle_cpu_p1", 1);
    cheats_apply_settings();
    cheats_fight_step();
    cheats_fight_step();
    assert(MEM8(control) == 1 && MEM8(R(1) + 0x937) == 1 && MEM8(R(2) + 0x937) == 0);
    cheats_on_funccall("Game.StartStoryMode(0,0)");
    fighter(0, 0);
    recomp_settings_set("cheats", "battle_cpu_p1", 1);
    cheats_apply_settings();
    cheats_match_start();
    cheats_fight_step();
    assert(MEM8(control) == 0);
}

enum { BATTLE_DATA = 0x20000, CAREERS = 0x40000, MENU_ARGS = 0x3000, MENU_ARG = 0x3100 };
static int attribute_reads;
static int thumb_calls;

void sub_0004C060(void)
{
    thumb_calls++;
    g_esp += 12;
}

void sub_000557C0(void)
{
    strcpy((char *)XBOX_PTR(0x3200), "-2");
    g_eax = 0x3200;
    g_esp += 12;
}

void sub_0004A3D0(void)
{
    assert(MEM8(BATTLE_DATA + 0x1ABD) == 7);
    uint32_t args = MEM32(g_esp + 4);
    assert(!strcmp((const char *)XBOX_PTR(MEM32(args)), "0"));
    MEM32(CAREERS + 0x5AC7C) = 7;
    attribute_reads++;
    g_eax = 0x3300;
    g_esp += 12;
}

static void test_battle_cpu_profile(void)
{
    uint32_t profile = CAREERS + 7 * 0x5950 + 0x177C;
    BattleCpuBindings bindings;
    BattleCpuProfiles choices;
    MEM32(0x2FB1A8) = BATTLE_DATA;
    MEM32(BATTLE_DATA + 4) = CAREERS;
    MEM32(BATTLE_DATA + 0x344) = 1;
    strcpy((char *)XBOX_PTR(profile + 0xC), "Test fighter");
    MEM8(profile + 0x4D8A) = 1;
    MEM32(CAREERS + 0x5AC7C) = 3;
    MEM8(BATTLE_DATA + 0x1ABD) = 3;
    MEM8(BATTLE_DATA + 0x1ABE) = 255;

    cheats_on_funccall("Game.StartBattleMode()");
    battle_cpu_on_funccall("Control.GetScreenInfo(options/battleID.swf)");
    assert(battle_cpu_profiles(&choices) && !choices.names[7][0]);
    MEM8(profile + 8) = 1;
    battle_cpu_tick();
    assert(battle_cpu_profiles(&choices) && !strcmp(choices.names[7], "Test fighter"));
    battle_cpu_choose_profile(1, 7);
    battle_cpu_on_funccall("Control.GetScreenInfo(battle/chooseF2.swf)");
    assert(!battle_cpu_profiles(&choices));
    assert(choices.choice[1] == 7);

    MEM32(MENU_ARGS) = MENU_ARG;
    strcpy((char *)XBOX_PTR(MENU_ARG), "1");
    g_esp = 0x1000;
    MEM32(g_esp + 4) = MENU_ARGS;
    battle_cpu_controller_return();
    strcpy((char *)XBOX_PTR(MENU_ARG), "-2");
    g_esp = 0x1000;
    MEM32(g_esp + 4) = MENU_ARGS;
    battle_cpu_created_attributes();
    assert(attribute_reads == 1 && g_esp == 0x100C && g_eax == 0x3300);
    assert(MEM8(BATTLE_DATA + 0x1ABD) == 3 && MEM32(CAREERS + 0x5AC7C) == 3);
    assert(!strcmp((const char *)XBOX_PTR(MENU_ARG), "-2"));

    uint32_t p2 = BATTLE_DATA + 0x1AA9 + 5;
    MEM8(p2) = 255;
    MEM8(p2 + 1) = CHEAT_CREATED_HERO;
    MEM8(p2 + 2) = 255;  /* Native CPU selection has no controller/profile key. */
    MEM32(BATTLE_DATA + 0x1A9C) = 0x34000;
    assert(battle_cpu_match_profile(BATTLE_DATA, 1) == 7);
    assert(battle_cpu_bind_profiles(BATTLE_DATA, &bindings));
    assert(MEM8(p2 + 2) == 1 && MEM8(BATTLE_DATA + 0x1ABE) == 7 && MEM8(BATTLE_DATA + 0x1ABD) == 3);
    battle_cpu_restore_profiles(BATTLE_DATA, &bindings);
    assert(MEM8(p2 + 2) == 255 && MEM8(BATTLE_DATA + 0x1ABE) == 255);
    uint32_t context;
    assert(battle_cpu_model_context(BATTLE_DATA, 1, &context) && context == 0x3401C);

    strcpy((char *)XBOX_PTR(MENU_ARG), "1");
    g_esp = 0x1000;
    MEM32(g_esp + 4) = MENU_ARGS;
    battle_cpu_result_thumb();
    assert(thumb_calls == 0 && g_eax == 0 && g_esp == 0x100C);

    MEM8(p2) = 1;
    g_esp = 0x1000;
    battle_cpu_result_thumb();
    assert(thumb_calls == 1 && g_esp == 0x100C);
    assert(!battle_cpu_bind_profiles(BATTLE_DATA, &bindings));
    MEM8(p2) = 255;
    MEM8(p2 + 1) = 55;
    assert(!battle_cpu_bind_profiles(BATTLE_DATA, &bindings));
    MEM8(p2 + 1) = CHEAT_CREATED_HERO;
    battle_cpu_on_funccall("Control.GetScreenInfo(battle/chsTeam4.swf)");
    MEM32(MENU_ARGS + 12) = MENU_ARG + 8;
    for (int source = 0; source < 4; ++source) {
        /* Choose Teams places the selected CPU in match slot 0. */
        snprintf((char *)XBOX_PTR(MENU_ARG), 4, "%d", source);
        snprintf((char *)XBOX_PTR(MENU_ARG + 8), 4, "%d", source ^ 1);
        battle_cpu_team_selection(MENU_ARGS);
    }
    uint32_t p1 = p2 - 5;
    MEM8(p1) = 255;
    MEM8(p1 + 1) = CHEAT_CREATED_HERO;
    assert(battle_cpu_match_profile(BATTLE_DATA, 0) == 7);
    assert(battle_cpu_match_profile(BATTLE_DATA, 1) < 0);
    cheats_on_funccall("Game.StartStoryMode(0,0)");
    assert(battle_cpu_match_profile(BATTLE_DATA, 0) < 0);
    g_esp = 0x1000;
}

enum { KO_SCREEN = 0x18000, KO_PAUSE = 0x18100 };

static void ko_tick(int held, unsigned ms)
{
    pad.src[INPUT_SRC_RIGHT_STICK_CLICK] = pad.src[INPUT_SRC_RIGHT_SHOULDER] = 32767;
    pad.src[INPUT_SRC_RIGHT_TRIGGER] = held ? 32767 : 0;
    ticks += ms;
    cheats_instant_ko_tick(KO_SCREEN, 0x2C);
}

static void ko_hold(void)
{
    ko_tick(0, 0);
    ko_tick(1, 1);
    ko_tick(1, 1000);
}

static void start_ko_fixture(unsigned mode)
{
    fighter(0, 0);
    fighter(1, 1);
    MEM32(R(0) + 0x30) = MEM32(R(1) + 0x30) = 1;
    MEM32(R(2) + 0x28) = 0xFFFFFFFFu;
    MEM32(0x2FB1A4) = 0x19000;
    MEM32(0x19000 + 0x18) = KO_SCREEN;
    MEM32(KO_SCREEN + 0x2C) = KO_PAUSE;
    MEM32(0x376F80) = 5;
    MEM32(0x3B8F30) = 1;
    MEM32(0x3B9084) = mode;
    cheats_match_start();
}

static void test_ko(void)
{
    start_ko_fixture(5);
    ko_hold();
    cheats_fight_step();
    assert(!ko_calls);                 /* off by default */
    recomp_settings_set("cheats", "instant_ko", 1);
    recomp_settings_set("cheats", "infinite_health", CHEAT_PLAYER1);
    cheats_apply_settings();
    ko_tick(1, 1500);
    cheats_fight_step();
    assert(!ko_calls);                 /* enabling while held needs a release */

    ko_hold();
    cheats_match_start();
    ko_tick(1, 1500);
    cheats_fight_step();
    ko_hold();
    overlay = 1;
    cheats_fight_step();
    overlay = 0;
    ko_hold();
    focus_epoch += 2;
    cheats_fight_step();
    ko_tick(1, 0);

    const unsigned blocked[] = {KO_PAUSE + 0x24, 0x3B9084, 0x3BE624, R(1) + 0x30, R(2) + 0x28};
    const unsigned values[] = {1, 7, 1, 31, 2};
    for (unsigned i = 0; i < sizeof blocked / sizeof blocked[0]; i++) {
        uint32_t before = MEM32(blocked[i]);
        ko_hold();
        MEM32(blocked[i]) = values[i];
        cheats_fight_step();
        MEM32(blocked[i]) = before;
        assert(!ko_calls);
    }

    pad.src[INPUT_SRC_LEFT_SHOULDER] = 32767;
    ko_hold();
    pad.src[INPUT_SRC_LEFT_SHOULDER] = 0;
    ko_tick(1, 1500);
    cheats_fight_step();
    assert(!ko_calls);                 /* four buttons go to Quick Rematch */

    recomp_settings_set("cheats", "infinite_health", CHEAT_EVERYONE);
    cheats_apply_settings();
    ko_hold();
    cheats_fight_step();
    assert(!ko_calls);
    recomp_settings_set("cheats", "infinite_health", CHEAT_PLAYER1);
    cheats_apply_settings();
    setf(R(1) + 0x350, 100.0f);
    ko_tick(0, 0);
    ko_tick(1, 1);
    ko_tick(1, 999);
    cheats_fight_step();
    assert(!ko_calls);
    ko_tick(1, 1);
    assert(!ko_calls);                 /* only the simulation applies it */
    MEM32(R(0) + 0x30) = 2;           /* the stock chord also starts a block */
    g_eax = 2; g_edx = 3; g_fp_top = 6; g_fp_cmp = -1; g_fp_cc = 0x4100; g_fp_stack[2] = 19;
    cheats_fight_step();
    assert(ko_calls == 1 && MEM32(R(1) + 0x30) == 24 && !MEM32(0x3BE624));
    assert(g_eax == 2 && g_ecx == 0x55 && g_edx == 3 && g_esp == 0x1000);
    assert(g_fp_top == 6 && g_fp_cmp == -1 && g_fp_cc == 0x4100 && g_fp_stack[2] == 19);
    fighter(1, 1);
    MEM32(R(1) + 0x30) = 1;
    ko_hold();
    cheats_fight_step();
    assert(ko_calls == 1);
    MEM32(0x3B9084) = 21;
    cheats_match_start();
    MEM32(R(1) + 0x30) = 31;          /* paired move */
    ko_hold();
    cheats_fight_step();
    assert(ko_calls == 1);
    ko_tick(0, 1);
    MEM32(R(1) + 0x30) = 1;
    cheats_fight_step();
    assert(ko_calls == 1);            /* a released chord expires */
    MEM32(R(1) + 0x30) = 31;
    ko_hold();
    cheats_fight_step();
    assert(ko_calls == 1);
    MEM32(R(1) + 0x30) = 1;
    ko_tick(1, 1);
    cheats_fight_step();              /* same continuous hold may finish at idle */
    assert(ko_calls == 2);
}

static void test_multiplayer_ko(void)
{
    start_ko_fixture(2);
    fighter(2, 1);
    fighter(3, 1);
    MEM32(R(2) + 0x30) = 31;
    MEM32(R(3) + 0x30) = 1;
    MEM8(0x3B907E) = 8;               /* Four Way Free For All */
    recomp_settings_set("cheats", "instant_ko", 1);
    cheats_apply_settings();
    ko_hold();
    cheats_fight_step();
    assert(ko_slots == 2 && ko_calls == 1);
    MEM32(0x3BE624) = 1;              /* the native simulation recorded the first elimination */
    ko_tick(0, 16);                   /* a completed hold keeps its targets after release */
    cheats_fight_step();
    assert(ko_slots == 10 && ko_calls == 2);
    MEM32(R(2) + 0x30) = 1;
    ko_tick(0, 16);
    cheats_fight_step();
    assert(ko_slots == 14 && ko_calls == 3 && getf(R(0) + 0x350) == 100.0f);

    cheats_match_start();
    ko_slots = ko_calls = 0;
    for (int slot = 1; slot < 4; ++slot) {
        fighter(slot, 1);
        MEM32(R(slot) + 0x30) = 1;
    }
    MEM8(R(0) + 0x937) = 4;
    MEM8(R(2) + 0x937) |= 4;          /* slot 2 is the CPU teammate */
    MEM32(R(3) + 0x30) = 31;
    MEM8(0x3B907E) = 2;               /* Team Match */
    ko_hold();
    cheats_fight_step();
    assert(ko_slots == 2 && ko_calls == 1);
    MEM32(KO_PAUSE + 0x24) = 1;       /* cancels the queued second opponent */
    ko_tick(0, 16);
    MEM32(KO_PAUSE + 0x24) = 0;
    MEM32(R(3) + 0x30) = 1;
    ko_tick(0, 16);
    cheats_fight_step();
    assert(ko_calls == 1 && getf(R(3) + 0x350) == 100.0f);
    MEM8(R(3) + 0x937) = 0;           /* opposing human */
    ko_hold();
    cheats_fight_step();
    assert(ko_calls == 1);
    assert(getf(R(2) + 0x350) == 100.0f && getf(R(3) + 0x350) == 100.0f);
}

@STORY_CAF@

int main(int argc, char **argv)
{
    RecompSetting table[10];
    size_t n = cheats_settings(table, 10);
    int slot, i;
    assert(n == 10);
    recomp_settings_register(table, n);
    assert(recomp_settings_get("cheats", "story_randomizer", -1) == 0);
    assert(recomp_settings_get("cheats", "story_randomizer_all", -1) == 0);
    assert(recomp_settings_get("cheats", "story_randomizer_native_scaling", -1) == 1);
    recomp_settings_load(argv[1]);
    cheats_apply_settings();
    for (slot = 0; slot < 4; slot++)
        MEM32(R(slot) + 0x28) = 0xFFFFFFFFu;
    fighter(0, 1);               /* a computer fighter in slot 0: player 1 is the first human */
    fighter(1, 0);
    fighter(2, 0);

    if (!strcmp(argv[2], "battle-cpu-p1")) {
        test_battle_cpu_p1();
    } else if (!strcmp(argv[2], "battle-cpu-profile")) {
        test_battle_cpu_profile();
    } else if (!strcmp(argv[2], "instant-ko")) {
        test_ko();
    } else if (!strcmp(argv[2], "multiplayer-ko")) {
        test_multiplayer_ko();
    } else if (!strcmp(argv[2], "health")) {
        printf("cpu %g p1 %g p2 %g\n", health_call(0, -10, 0x1A605B), health_call(1, -10, 0x1A605B),
               health_call(2, -10, 0x1A605B));
        printf("gain %g\n", health_call(1, 5, 0x1A5807));
        MEM32(0x3B8F30) = 1;
        cheats_fight_step();
        printf("step %g %g %g\n", getf(R(0) + 0x350), getf(R(1) + 0x350), getf(R(1) + 0x358));
        setf(R(1) + 0x350, 0.0f);            /* a fighter already knocked out stays down */
        cheats_fight_step();
        printf("ko %g\n", getf(R(1) + 0x350));
    } else if (!strcmp(argv[2], "regen")) {
        printf("regen %g other %g loss %g\n", health_call(1, 5, 0x1A5807), health_call(1, 5, 0x1A605B),
               health_call(1, -5, 0x1A5807));
    } else if (!strcmp(argv[2], "blazin")) {
        MEM32(0x3B8F30) = 0;
        for (i = 0; i < 400; i++)
            cheats_fight_step();
        printf("walk-in gains %d\n", gain_calls);
        MEM32(0x3B8F30) = 1;
        for (i = 0; i < 299; i++)
            cheats_fight_step();
        printf("early gains %d\n", gain_calls);
        cheats_fight_step();
        printf("gains %d record %d amount %08X state %u %u %u\n", gain_calls, gain_record == R(1),
               gain_amount, MEM8(R(0) + 0x93E), MEM8(R(1) + 0x93E), MEM8(R(2) + 0x93E));
        cheats_fight_step();
        printf("held gains %d\n", gain_calls);
        MEM8(R(1) + 0x93E) = 0;               /* the Blazin' ran out: ready again on the next step */
        gain_fills = 0;                       /* and a gain that falls short is completed by hand */
        cheats_fight_step();
        printf("fallback gains %d ready %d slot %d meter %g state %u timer %g\n", gain_calls, ready_calls,
               ready_slot, getf(R(1) + 0x364), MEM8(R(1) + 0x93E), getf(R(1) + 0x368));
        assert(g_ecx == 0x55 && g_esp == 0x1000);
    } else if (!strcmp(argv[2], "size")) {
        uint32_t plain = 0x200000, parts = 0x210000, node = 0x220000;
        MEM32(0x375120 + 4) = plain;
        MEM32(0x375120 + 8) = parts;
        MEM32(parts + 0xABB4) = 1;
        MEM32(parts + 0x9D0) = node;
        cheats_fight_step();
        printf("plain %g %g %g parts %g node %g\n", getf(plain + 0x310), getf(plain + 0x314), getf(plain + 0x318),
               getf(parts + 0x310), getf(node + 0x2E0));
        recomp_settings_set("cheats", "fighter_size", 0);
        cheats_apply_settings();
        cheats_fight_step();
        printf("normal %g %g\n", getf(plain + 0x310), getf(node + 0x2E0));
    } else if (!strcmp(argv[2], "story-caf") || !strcmp(argv[2], "story-caf-audio")) {
        test_story_caf_swap(!strcmp(argv[2], "story-caf-audio"));
    } else if (!strcmp(argv[2], "story")) {
        CheatStory s;
        uint32_t gd = 0x80001000u, p = 0x80010000u, slot_va = p + 0x177C + 0x5950;
        MEM32(0x2FB148 + 0x18 * 4) = gd;
        MEM32(gd + 4) = p;
        MEM32(p + 0x5AC7C) = 1;
        MEM32(slot_va + 0x20) = 5800;
        MEM32(slot_va + 0x28) = 465;
        MEM8(slot_va + 0x140) = 1; MEM8(slot_va + 0x141) = 0xFF; MEM8(slot_va + 0x142) = 0xFF;
        for (i = 0; i < 6 * 6 * 6; i++)
            MEM8(0x2EBF6F + i - 43) = (uint8_t)(i + 50);   /* any table: the id must come from it */
        printf("outside %d\n", cheats_story_info(&s));
        assert(!cheats_in_story());
        cheats_story_request(CHEAT_STORY_CASH, 0, 0, 0);
        cheats_game_tick();
        printf("status %s\n", cheats_story_status());
        cheats_on_funccall("Game.StartStoryMode( 0,0 )");
        assert(cheats_in_story());
        cheats_on_funccall("Control.GetScreenInfo(battle/chsVenue.swf)");   /* the Story map */
        assert(cheats_in_story());
        int inside = cheats_story_info(&s);
        printf("inside %d cash %u devpts %u styles %d %d %d\n", inside, s.cash, s.devpts,
               s.style[0], s.style[1], s.style[2]);
        cheats_story_request(CHEAT_STORY_CASH, 0, 0, 0);
        cheats_game_tick();
        cheats_story_request(CHEAT_STORY_DEVPTS, 0, 0, 0);
        cheats_on_funccall("Crib.GetNextSE()");
        printf("cash %u devpts %u status %s\n", MEM32(slot_va + 0x20), MEM32(slot_va + 0x28), cheats_story_status());
        cheats_story_request(CHEAT_STORY_STYLES, 2, 2, CHEAT_STYLE_NONE);
        cheats_game_tick();
        printf("same style: %s calls %d\n", cheats_story_status(), styles_calls);
        cheats_story_request(CHEAT_STORY_STYLES, 2, CHEAT_STYLE_NONE, 4);
        cheats_game_tick();
        printf("gap: calls %d\n", styles_calls);
        cheats_story_request(CHEAT_STORY_STYLES, 2, 0, CHEAT_STYLE_NONE);
        cheats_game_tick();
        printf("styles %u %u %u id %u expect %u calls %d this %d\n", MEM8(slot_va + 0x140), MEM8(slot_va + 0x141),
               MEM8(slot_va + 0x142), MEM8(slot_va + 0x143),
               MEM8(0x2EBF6F + cheats_style_table_index(2, 0, -1)) + 1u, styles_calls, styles_this == slot_va);
        printf("index %u\n", cheats_style_table_index(1, -1, -1));

        /* The Story hero: the match setup's slot marked as the created hero (gd+0x1E8+slot = slot + 1) is
         * rewritten for the chosen fighter from game/fighter.xml, its names found in the loaded copy. */
        {
            uint32_t pool = 0x80060000u;
            const char *names = "V2IP_009A\0V2IP_012A\0V2SD_2\0";
            memcpy(memory + GUEST(pool + 1), names, 28);
            MEM8(gd + 0x1E8) = 1;
            MEM8(gd + 0x1E9) = 2;  /* A randomizer opponent with a custom appearance. */
            MEM32(gd + 0x17C) = 1;
            MEM32(gd + 0x16C) = 185;
            MEM32(gd + 0x168) = 98;
            MEM32(gd + 0x188) = 98;
            MEM32(gd + 0x208) = 0x80070000u;              /* the hero's own (template) name */
            MEM32(gd + 0x20C) = pool + 1;                 /* the opponent's model name */
            MEM32(gd + 0x228) = 0x80070010u;
            MEM32(gd + 0x218) = 0x12345678u;              /* the hero's display name: kept */
            cheats_start_game(gd);
            assert(MEM8(gd + 0x1E9) == 2 && MEM32(gd + 0x16C) == 185);
            printf("hero created %u core %d models %d %d shadow %d outfit %d name %d\n", MEM8(gd + 0x1E8),
                   (int)MEM32(gd + 0x168), MEM32(gd + 0x208) == pool + 11, MEM32(gd + 0x20C) == pool + 1,
                   MEM32(gd + 0x228) == pool + 21, (int)MEM32(gd + 0x188), MEM32(gd + 0x218) == 0x12345678u);
            MEM8(gd + 0x1E8) = 1;
            MEM32(gd + 0x168) = 98;
            cheats_on_funccall("Control.GetScreenInfo(intMain/mainMenu.swf)");
            assert(!cheats_in_story());
            cheats_on_funccall("Game.StartStoryMode( 0,0 )");
            assert(cheats_in_story());
            cheats_on_funccall("Game.StartMainMenu( 0 )");
            assert(!cheats_in_story());
            printf("left %d\n", cheats_story_info(&s));
            cheats_start_game(gd);
            printf("battle created %u core %d\n", MEM8(gd + 0x1E8), (int)MEM32(gd + 0x168));
        }
    }
    assert(g_esp == 0x1000 || g_esp == 0x2000);
    return 0;
}
'''

ROSTER = r'''
#include "pc_ui_model.h"
#include <iostream>
int main()
{
    std::string xml = "<fighterlist>"
        "<fighter><name>HOUSE</name><dispname>House (STF)</dispname><ID>0</ID><coreID>63</coreID></fighter>"
        "<fighter><name>BO</name><ID>1</ID></fighter>"
        "<fighter><name>CP K__</name><dispname>CP K__</dispname><ID>97</ID></fighter>"
        "<fighter><name>BROKEN</name><ID>x1</ID></fighter>"
        "<fighter><name>ICE-T</name><dispname>Ice-T (SUB)</dispname><ID>8</ID></fighter>"
        "</fighterlist>";
    for (const auto &f : pcui::roster(xml))
        std::cout << f.id << "=" << f.name << "\n";
    std::cout << "empty " << pcui::roster("").size() << "\n";
}
'''

STORY_CAF = r'''
#include "hooks/guest_call.h"
#include "stock_campaign_stubs.h"
#include "patches/fighter_caf_layout.h"
#define XBOX_PTR(va) (memory + GUEST(va))
#define MANAGERS 0x002FB148u
#define GAMEDATA_SLOT 0x18u
static const uint32_t gd = 0x80001000u, manager = 0x80010000u;
static const uint32_t participants = 0x20000u, pool = 0x800C0000u;
static uint8_t s_story_rows[4][CAF_ROW_STRIDE];
static uint32_t s_story_profiles[4], s_contexts[4], s_service;
static const uint8_t *s_recipes[4];
static unsigned profile_calls, native_starts;
static int swap_enabled;
static const uint32_t audio_input = 0x24000u;
static unsigned audio_calls;
static int defjam_fighter_runtime_active(void) { return 1; }
static int guest_span(uint32_t va, uint32_t size) {
    return GUEST(va) < sizeof memory && size <= sizeof memory - GUEST(va);
}
void sub_0001E8F0(void) { assert(!"Story uses the active career, not the Battle sign-in"); }
void sub_0001E410_gen(void) {
    assert(g_ecx == gd && MEM32(g_esp + 4) == 0);
    ++profile_calls;
    g_eax = 0x80004000u;
    g_esp += 8;
}
@CAF_ADAPTER@

/* The actual wrapper hands these fields to the original StartGame. Capture
 * them at that boundary so a later change to the order cannot pass. */
static void native_start_game(void) {
    assert(profile_calls == 1);
    assert(s_story_profiles[0] == (swap_enabled ? 0 : manager + 0x177c));
    assert(s_contexts[0] == (swap_enabled ? 0 : 0x80004000u));
    assert(s_recipes[0] == (swap_enabled ? NULL : s_story_rows[0]));
    assert(MEM8(gd + 0x1e8) == (swap_enabled ? 0 : 1));
    assert(MEM32(gd + 0x168) == (swap_enabled ? 56u : 51u));
    assert(MEM32(gd + 0x188) == (swap_enabled ? 56u : 51u));
    assert(MEM32(gd + 0x218) == 0x12345678u);
    if (swap_enabled) {
        assert(MEM32(gd + 0x208) == pool + 11 && MEM32(gd + 0x228) == pool + 21);
        assert(!strcmp((const char *)XBOX_PTR(MEM32(gd + 0x208)), "V2IP_012A"));
        assert(!strcmp((const char *)XBOX_PTR(MEM32(gd + 0x228)), "V2SD_2"));
    } else {
        assert(MEM32(gd + 0x208) == pool + 101 && MEM32(gd + 0x228) == pool + 111);
    }
    assert(MEM32(gd + 0x16c) == 15 && MEM32(gd + 0x20c) == pool + 1);
    ++native_starts;
}
static recomp_func_t recomp_lookup(uint32_t va) {
    assert(va == 0x00046E40u);
    return native_start_game;
}
static int s_start_log;
@START_GAME@

static void stop(const char *reason) {
    fprintf(stderr, "%s\n", reason);
    exit(71);
}
static int defjam_fighter_motion_audio(uint32_t input) { (void)input; return 0; }
static void defjam_fighter_voice_select(uint32_t input) { assert(input == audio_input); }
static void defjam_fighter_voice_restore(void) {}
void sub_0003E170_gen(void) {
    uint32_t input = MEM32(g_esp + 4);
    assert(MEM32(input + 0x20) == (swap_enabled ? 56u : 109u));
    assert(MEM32(input + 0x38) == 15);
    ++audio_calls;
    g_esp += 4;
}
@AUDIO@

static void test_story_caf_swap(int audio) {
    const uint32_t game = 0x80003000u, profile = manager + 0x177c;
    swap_enabled = recomp_settings_get("cheats", "story_hero", -1) == 1;
    MEM32(MANAGERS + GAMEDATA_SLOT * 4) = gd;
    MEM32(gd) = game;
    MEM32(gd + 4) = manager;
    MEM8(game + 0x18) = 1;
    MEM32(participants) = 0x07000042;
    MEM32(participants + 4) = 0x07000008;
    MEM32(participants + 8) = MEM32(participants + 12) = UINT32_MAX;
    MEM8(profile + 0x140) = 1;
    MEM8(profile + 0x141) = MEM8(profile + 0x142) = 255;
    MEM8(profile + 0x143) = 51;
    MEM8(profile + 0x4d93) = 109;
    unsigned char before[0x5950];
    memcpy(before, XBOX_PTR(profile), sizeof before);
    MEM32(gd + 0x168) = MEM32(gd + 0x188) = 51;
    MEM32(gd + 0x16c) = MEM32(gd + 0x18c) = 15;
    MEM8(gd + 0x1e8) = 1;
    MEM32(gd + 0x208) = pool + 101;
    MEM32(gd + 0x20c) = pool + 1;
    MEM32(gd + 0x218) = 0x12345678u;
    MEM32(gd + 0x228) = pool + 111;
    const char names[] = "V2IP_009A\0V2IP_012A\0V2SD_2";
    memcpy(XBOX_PTR(pool + 1), names, sizeof names);

    cheats_on_funccall("Game.StartStoryMode(0,0)");
    /* LoadNextRunModule prepares the CAF before the later StartGame call. */
    defjam_fighter_caf_story(gd, participants);
    assert(profile_calls == 1 && s_contexts[0] == 0x80004000u && !s_contexts[1]);
    g_ecx = game;
    start_game_wrapper();
    assert(native_starts == 1 && !memcmp(before, XBOX_PTR(profile), sizeof before));
    if (audio) {
        uint32_t before_audio = g_esp;
        /* Native StartGame builds audio input from the setup it just consumed. */
        MEM32(audio_input + 0x20) = MEM32(gd + 0x168);
        MEM32(audio_input + 0x38) = MEM32(gd + 0x16c);
        MEM32(audio_input + 0x50) = MEM32(audio_input + 0x68) = UINT32_MAX;
        g_esp = 0x100000;
        MEM32(g_esp + 4) = audio_input;
        sub_0003E170();
        assert(audio_calls == 1 && g_esp == 0x100004);
        assert(MEM32(audio_input + 0x20) == (swap_enabled ? 56u : 51u));
        assert(!memcmp(before, XBOX_PTR(profile), sizeof before));
        g_esp = before_audio;
    }
}
'''


@pytest.fixture(scope='module')
def cheats_tool(tmp_path_factory):
    if not (ROOT / 'tools/xboxrecomp/src/settings/recomp_settings.c').is_file():
        pytest.skip('native cheats fixture needs the initialized toolkit submodule')
    compiler = shutil.which('cl') if os.name == 'nt' else shutil.which('cc')
    if not compiler:
        pytest.skip('native cheats fixture needs a C compiler')
    folder = tmp_path_factory.mktemp('cheats-native')
    inc = folder / 'recomp/gen'
    inc.mkdir(parents=True)
    # Guest memory is one array; the contiguous heap at 0x80000000 is folded in above 4 MiB.
    (inc / 'recomp_types.h').write_text(
        '#include <stdint.h>\nextern unsigned char memory[];\n'
        'extern uint32_t g_eax, g_ecx, g_edx, g_ebx, g_esp, g_ebp, g_esi, g_edi;\n'
        'extern int g_fp_top, g_fp_cmp;\nextern uint16_t g_fp_cc;\nextern double g_fp_stack[8];\n'
        'typedef void (*recomp_func_t)(void);\n'
        '#define GUEST(a) ((uint32_t)(a) >= 0x80000000u ? (uint32_t)(a) - 0x80000000u + 0x400000u : (uint32_t)(a))\n'
        '#define XBOX_PTR(a) (memory + GUEST(a))\n'
        '#define MEM32(a) (*(uint32_t *)(memory + GUEST(a)))\n'
        '#define MEM8(a) (*(uint8_t *)(memory + GUEST(a)))\n')
    (folder / 'host.h').write_text(
        '#include <stdint.h>\n'
        '#ifdef _WIN32\n#include <windows.h>\n#else\ntypedef int32_t LONG;\n'
        '#define InterlockedExchange(p, v) (*(p) = (v))\n'
        '#define InterlockedCompareExchange(p, v, c) (*(p) == (c) ? (*(p) = (v), (c)) : *(p))\n'
        '#define Sleep(ms) ((void)(ms))\n#endif\n'
        'uint64_t mock_ticks(void);\n#define GetTickCount64 mock_ticks\n')
    (folder / 'input_host.h').write_text(
        '#include <stdint.h>\n'
        'enum { INPUT_SRC_RIGHT_STICK_CLICK, INPUT_SRC_LEFT_SHOULDER, INPUT_SRC_RIGHT_SHOULDER, '
        'INPUT_SRC_RIGHT_TRIGGER, INPUT_SRC_COUNT };\n'
        'typedef struct { int16_t src[INPUT_SRC_COUNT]; } InputRaw;\n'
        'int xbox_HostInputUiActive(void);\nint xbox_HostInputRawPad(int port, InputRaw *raw);\n')
    driver = folder / 'driver.c'
    caf = (ROOT / 'src/patches/fighter_caf.c').read_text(encoding='utf-8')
    unlock = (ROOT / 'src/patches/dev_unlock.c').read_text(encoding='utf-8')
    manual = (ROOT / 'src/recomp_manual.c').read_text(encoding='utf-8')
    story = STORY_CAF.replace('@CAF_ADAPTER@', '\n'.join(definition(caf, fn) for fn in
                              ('story_fallback', 'defjam_fighter_caf_story', 'defjam_fighter_caf_story_hero_swapped')))
    story = story.replace('@START_GAME@', definition(unlock, 'start_game_wrapper'))
    story = story.replace('@AUDIO@', '\n'.join((definition(caf, 'word'), definition(caf, 'defjam_fighter_caf_audio'),
                                               definition(manual, 'sub_0003E170'))))
    driver.write_text(DRIVER.replace('@STORY_CAF@', story))
    exe = folder / ('cheats.exe' if os.name == 'nt' else 'cheats')
    includes = [folder, ROOT / 'tests/unit', ROOT / 'src/hooks', ROOT / 'src', ROOT / 'src/patches', ROOT / 'tools/xboxrecomp/src/settings']
    sources = [driver, ROOT / 'src/patches/cheats.c', ROOT / 'src/patches/cheats_settings.c',
               ROOT / 'src/patches/battle_cpu.c', ROOT / 'tools/xboxrecomp/src/settings/recomp_settings.c']
    if os.name == 'nt':
        cmd = [compiler, '/nologo', '/O2', '/TC', *['/I' + str(p) for p in includes],
               *map(str, sources), '/Fe:' + str(exe)]
    else:
        cmd = [compiler, '-O2', *['-I' + str(p) for p in includes], *map(str, sources), '-o', str(exe), '-pthread', '-lm']
    result = subprocess.run(cmd, cwd=folder, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    return exe


FIGHTER_XML = """<fighterlist>
<fighter><name>BO</name><model>V2IP_012A</model><shadow>V2SD_2</shadow><ID>1</ID><coreID>56</coreID></fighter>
<fighter><name>ICE-T</name><model>V2IP_009A</model><shadow>V2SD_2</shadow><ID>8</ID><coreID>15</coreID></fighter>
<fighter><name>CP KB_</name><model></model><ID>99</ID><coreID>100</coreID></fighter>
</fighterlist>
"""


def run_driver(tool, tmp_path, case, ini='', **env_values):
    path = tmp_path / 'settings.ini'
    path.write_text(ini)
    (tmp_path / 'game').mkdir(exist_ok=True)
    (tmp_path / 'game/fighter.xml').write_text(FIGHTER_XML)   # the game's own file, read from game/
    env = {k: v for k, v in os.environ.items() if not k.startswith('RECOMP_CHEAT')}
    env.update(env_values)
    return subprocess.run([str(tool), str(path), case], env=env, capture_output=True, text=True, timeout=10,
                          cwd=tmp_path)


def run(tool, tmp_path, case, ini='', **env_values):
    result = run_driver(tool, tmp_path, case, ini, **env_values)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout.splitlines()


@pytest.mark.parametrize("case", ["battle-cpu-p1", "battle-cpu-profile"])
def test_battle_cpu(cheats_tool, tmp_path, case):
    run(cheats_tool, tmp_path, case)


def test_instant_ko_hold_eligibility_and_guest_context(cheats_tool, tmp_path):
    run(cheats_tool, tmp_path, 'instant-ko')


def test_instant_ko_targets_only_opposing_cpus(cheats_tool, tmp_path):
    run(cheats_tool, tmp_path, 'multiplayer-ko')


@pytest.mark.parametrize('who,cpu,p1,p2', [
    ('off', -10, -10, -10),
    ('player 1', -10, 0, -10),
    ('every player', -10, 0, 0),
    ('everyone', 0, 0, 0),
])
def test_infinite_health_targets_and_refills(cheats_tool, tmp_path, who, cpu, p1, p2):
    out = run(cheats_tool, tmp_path, 'health', '[cheats]\ninfinite_health = %s\n' % who)
    assert out[0] == 'cpu %g p1 %g p2 %g' % (cpu, p1, p2)
    assert out[1] == 'gain 5'                     # health given back is never touched by this cheat
    refilled = {'off': (), 'player 1': (1,), 'every player': (1, 2), 'everyone': (0, 1, 2)}[who]
    assert out[2] == 'step %g %g %g' % (200 if 0 in refilled else 100, 200 if 1 in refilled else 100,
                                        200 if 1 in refilled else 150)
    assert out[3] == 'ko 0'


def test_no_regen_only_stops_regeneration(cheats_tool, tmp_path):
    assert run(cheats_tool, tmp_path, 'regen', RECOMP_CHEAT_NO_REGEN='1') == ['regen 0 other 5 loss -5']
    assert run(cheats_tool, tmp_path, 'regen') == ['regen 5 other 5 loss -5']


def test_max_blazin_waits_for_the_fight_and_uses_the_game_gain(cheats_tool, tmp_path):
    out = run(cheats_tool, tmp_path, 'blazin', RECOMP_CHEAT_MAX_BLAZIN='player 1')
    assert out == [
        'walk-in gains 0',                        # never during the walk-in (phase 0)
        'early gains 0',                          # nor in the first five seconds of fighting
        'gains 1 record 1 amount 447A0000 state 0 1 0',
        'held gains 1',                           # ready already: nothing more
        'fallback gains 2 ready 1 slot 1 meter 99 state 1 timer 1800',
    ]


def test_fighter_size_scales_both_kinds_of_model(cheats_tool, tmp_path):
    out = run(cheats_tool, tmp_path, 'size', '[cheats]\nfighter_size = giant\n')
    assert out == ['plain 1.4 1.4 1.4 parts 0 node 1.4', 'normal 1 1']
    out = run(cheats_tool, tmp_path, 'size', RECOMP_CHEAT_FIGHTER_SIZE='tiny')
    assert out[0] == 'plain 0.6 0.6 0.6 parts 0 node 0.6'


def test_story_one_shots_styles_and_hero(cheats_tool, tmp_path):
    out = run(cheats_tool, tmp_path, 'story', RECOMP_CHEAT_STORY_HERO='1')
    assert out[0] == 'outside 0'
    assert out[1] == 'status Not applied: no Story profile is loaded.'
    assert out[2] == 'inside 1 cash 5800 devpts 465 styles 1 255 255'
    assert out[3] == 'cash 999999 devpts 99999 status Development points set to 99999.'
    assert out[4].startswith('same style: Not applied') and out[4].endswith('calls 0')
    assert out[5] == 'gap: calls 0'
    styles = out[6].split()
    assert styles[1:4] == ['2', '0', '255'] and styles[5] == styles[7] and styles[-3:] == ['1', 'this', '1']
    assert out[7] == 'index 29'                   # main 1, no hybrids: what the live profile showed (id 98 = 97 + 1)
    assert out[8] == 'hero created 0 core 56 models 1 1 shadow 1 outfit 56 name 1'
    assert out[9] == 'left 0'
    assert out[10] == 'battle created 1 core 98'   # outside Story nothing is touched


@pytest.mark.parametrize('hero', ['-1', '1', '5'])
def test_story_hero_swap_hands_off_retail_setup_after_the_caf_adapter(cheats_tool, tmp_path, hero):
    run(cheats_tool, tmp_path, 'story-caf', RECOMP_CHEAT_STORY_HERO=hero)


def test_retail_moveset_story_caf_uses_career_voice_without_a_swap(cheats_tool, tmp_path):
    run(cheats_tool, tmp_path, 'story-caf-audio', RECOMP_CHEAT_STORY_HERO='-1')


def test_story_hero_swap_uses_retail_audio_after_replacing_the_caf(cheats_tool, tmp_path):
    run(cheats_tool, tmp_path, 'story-caf-audio', RECOMP_CHEAT_STORY_HERO='1')


@pytest.mark.parametrize('hero', ['99', '5'])
def test_story_hero_needs_a_real_fighter(cheats_tool, tmp_path, hero):
    # 99 is the style template Story uses for the created hero; 5 is not in this fighter.xml.
    out = run(cheats_tool, tmp_path, 'story', RECOMP_CHEAT_STORY_HERO=hero)
    assert out[8] == 'hero created 1 core 98 models 0 1 shadow 0 outfit 98 name 1'


def test_settings_file_round_trip(cheats_tool, tmp_path):
    run(cheats_tool, tmp_path, 'regen', '[cheats]\nno_regen = yes\nmax_blazin = everyone\n')
    # An unreadable value falls back to off rather than to some other cheat.
    out = run(cheats_tool, tmp_path, 'health', '[cheats]\ninfinite_health = 7\n')
    assert out[0] == 'cpu -10 p1 -10 p2 -10'


def test_fighter_roster_from_fighter_xml(tmp_path):
    compiler = shutil.which('cl') or shutil.which('clang++') or shutil.which('g++')
    if not compiler:
        pytest.skip('C++ compiler required')
    source = tmp_path / 'roster.cpp'
    source.write_text(ROSTER)
    exe = tmp_path / ('roster.exe' if Path(compiler).stem.lower() == 'cl' else 'roster')
    if Path(compiler).stem.lower() == 'cl':
        cmd = [compiler, '/nologo', '/std:c++17', '/EHsc', '/I' + str(ROOT / 'src/hooks'), str(source), '/Fe:' + str(exe)]
    else:
        cmd = [compiler, '-std=c++17', '-I' + str(ROOT / 'src/hooks'), str(source), '-o', str(exe)]
    result = subprocess.run(cmd, cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    out = subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout.splitlines()
    assert out == ['1=BO', '0=House (STF)', '8=Ice-T (SUB)', 'empty 0']
