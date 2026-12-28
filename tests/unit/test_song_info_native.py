"""Song metadata and expanded playback against synthetic guest memory.

At start-up the game copies every Song row's entity, title, artist and album into a table of 36
fixed 0xA0-byte entries at 0x33EC98; its own audio state follows at 0x340318. With more than 36
rows (the 32 retail songs, Holler and the player's songs) the copies ran over that state. Checked
here: 127 songs added with names as long as the fields allow leave everything past the table as it
was, the first 36 stay where the game keeps them, the lookup by entity finds every one, and the
random pick takes the game's rand() over all of them.
"""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]

DRIVER = r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "recomp/gen/recomp_types.h"
#include "hooks/song_library.h"
#include "patches/song_store.h"

unsigned char memory[0x1000000];
uint32_t g_eax, g_ecx, g_edx, g_ebx, g_esp, g_ebp, g_esi, g_edi;
int g_fp_top;
static uint32_t heap = 0x00900000u, allocs, rand_value = 1234567u, rand_calls;
static int menu_count = 32, stage_count;
static char menu_ids[SONG_BEATBOX_MAX][16], stage_ids[SONG_STAGE_ROOM][16];
static const char *data_root = ".";

/* The guest routines song_store.c calls (cdecl: the callee pops its return address). */
void sub_00029680(void) { uint32_t n = MEM32(g_esp + 4); g_eax = heap; heap += (n + 15) & ~15u; allocs++; g_esp += 4; }
void sub_00029740(void) { g_esp += 4; }
void sub_0002A770(void) { g_eax = rand_value; rand_calls++; g_esp += 4; }
void sub_0001E310(void) { g_esp += 8; }
void sub_00036AB0(void) { g_esp += 4; }
void sub_0003CF70(void) {
    MEM8(0x33E794) = (uint8_t)MEM32(g_esp + 4);
    if (MEM32(g_esp + 8) != UINT32_MAX) MEM32(0x33EC94) = MEM32(g_esp + 8);
    g_esp += 4;
}

/* What song_store.c reads from pc_songs.c. */
int pc_songs_retail_rows(void) { return 32; }
int pc_songs_rows(void) { return menu_count; }
const char *pc_songs_data_root(void) { return data_root; }
const char *pc_songs_entity_for_rank(uint32_t r) { return menu_ids[r]; }
const char *pc_songs_id_for_rank(uint32_t r) { return menu_ids[r]; }
const char *pc_songs_label_for_rank(uint32_t r) { return menu_ids[r]; }
int pc_songs_stage_count(void) { return stage_count; }
const char *pc_songs_stage_field(int i, int f) { return f ? "Stage" : stage_ids[i]; }
int pc_songs_is_menu_custom(const char *entity) { return entity[0] == 'u'; }

static uint32_t text_at = 0x00200000u;
static uint32_t put(const char *s)
{
    uint32_t at = text_at;
    memcpy(memory + at, s, strlen(s) + 1);
    text_at += (uint32_t)strlen(s) + 16;
    return at;
}

/* fn(args...) the way the game calls it: arguments pushed, a return address, the caller pops. */
static void call(void (*fn)(void), int argc, const uint32_t *args)
{
    uint32_t esp0 = g_esp;
    for (int i = argc - 1; i >= 0; i--) { g_esp -= 4; MEM32(g_esp) = args[i]; }
    g_esp -= 4;
    MEM32(g_esp) = 0x0003CEEFu;
    fn();
    assert(g_esp == esp0 - 4u * (uint32_t)argc);    /* `ret`: only the return address went */
    g_esp = esp0;
}

static uint32_t find(const char *entity)
{
    uint32_t args[1] = { put(entity) };
    g_eax = 0xDEADBEEFu;
    call(song_info_find, 1, args);
    return g_eax;
}

static void no_stock(void) { assert(!"expanded library entered a stock fixed-buffer function"); }

static void check_playing(const char *entity)
{
    uint32_t slot = MEM32(0x33EC94);
    assert(slot < MEM32(0x33E9DC) && slot < 36);
    assert(strcmp((char *)memory + 0x33E798 + slot * 16, entity) == 0);
}

static void advance(void)
{
    song_playlist_tick();
    /* The stock tick advances its guest index here, then reads that slot. */
    MEM32(0x33EC94) = (MEM32(0x33EC94) + 1) % MEM32(0x33E9DC);
}

static void stage_playlist(void)
{
    stage_count = SONG_STAGE_ROOM;
    for (int i = 0; i < stage_count; i++) snprintf(stage_ids[i], sizeof stage_ids[i], "s%08x", (unsigned)i);

    for (unsigned fight = 0; fight < 2; fight++) {
        uint32_t scratch = 0x500000, final = 0x501000, count = 0x502000;
        g_esp = 0x100000;
        MEM32(g_esp) = 0x1F48B;
        MEM32(g_esp + 4) = scratch;
        MEM32(g_esp + 8) = count;
        MEM32(scratch + 33 * 4) = 0xDEADBEEF;
        song_store_build_playlist(no_stock, 0);
        assert(g_esp == 0x10000C && MEM32(count) == 32);
        assert(!MEM32(scratch + 32 * 4) && MEM32(scratch + 33 * 4) == 0xDEADBEEF);

        MEM32(final) = put("opponent1");
        MEM32(final + 4) = put("opponent2");
        memcpy(memory + final + 8, memory + scratch, 33 * 4);
        g_esp = 0x100000;
        MEM32(g_esp) = 0x1F4EF;
        MEM32(g_esp + 4) = final;
        MEM32(g_esp + 8) = 0;
        MEM32(g_esp + 12) = 1;
        MEM32(0x33E9D8) = 0xDEADBEEF;
        song_store_set_playlist(no_stock);
        assert(g_esp == 0x100004 && song_playlist_count() == SONG_STAGE_ROOM + 2);
        MEM8(0x33E794) = 1;
        check_playing("opponent1");
        advance();
        check_playing("opponent2");
        for (unsigned i = 0; i < SONG_STAGE_ROOM; i++) {
            advance();
            check_playing(stage_ids[(fight + i) % SONG_STAGE_ROOM]);
        }
        MEM32(0x33EC94) = song_playlist_shortcut_index(0, 0);
        advance();
        check_playing(stage_ids[(fight + SONG_STAGE_ROOM - 1) % SONG_STAGE_ROOM]);
        MEM32(0x33EC94) = song_playlist_shortcut_index(1, 1);
        check_playing("opponent1");
        advance();
        check_playing("opponent2");
        assert(MEM32(0x33E9D8) == 0xDEADBEEF);
    }
}

static void jukebox(void (*fn)(void (*)(void)), uint32_t j, uint32_t row)
{
    g_ecx = j;
    g_esp = 0x100000;
    MEM32(g_esp + 4) = row;
    MEM32(g_esp + 8) = 0;
    fn(no_stock);
}

static void edit(uint32_t j, uint32_t row, SongJukeboxEdit action)
{
    g_ecx = j;
    g_esp = 0x100000;
    MEM32(g_esp + 4) = row;
    song_jukebox_edit(no_stock, action);
    assert(g_esp == 0x100008);
}

static void stock_frontend_stop(void)
{
    MEM32(g_ecx + 0xC0C) = MEM32(0x33EC94);
    MEM8(0x33E794) = 0;
    g_esp += 12;
}

static void front_end_playlist(uint32_t store)
{
    uint32_t list = 0x500000, count = 0x502000, audio = 0x600000;
    g_esp = 0x100000;
    g_ecx = store;
    MEM32(g_esp) = 0x3DA89;
    MEM32(g_esp + 4) = list;
    MEM32(g_esp + 8) = count;
    song_store_build_playlist(no_stock, 0);
    assert(MEM32(count) == 32 && !MEM32(list + 32 * 4));

    g_esp = 0x100000;
    g_esi = 0x580000;
    MEM32(g_esp) = 0x3DAC9;
    MEM32(g_esp + 4) = list;
    MEM32(g_esp + 8) = 0;
    MEM32(g_esp + 12) = 1;
    song_store_set_playlist(no_stock);
    assert(song_playlist_count() == 126 && MEM32(g_esi + 0x1AC8) == 125);
    MEM8(0x33E794) = 1;
    for (unsigned i = 0; i < 94; i++) advance();
    check_playing(menu_ids[94]);

    g_ecx = audio;
    g_esp = 0x100000;
    song_playlist_frontend_stop(stock_frontend_stop);
    assert(g_esp == 0x10000C && MEM32(audio + 0xC0C) == 94);
    MEM32(g_esp) = 0x492F8;
    MEM32(g_esp + 4) = 1;
    MEM32(g_esp + 8) = MEM32(audio + 0xC0C) + 1;
    song_playlist_frontend_start();
    sub_0003CF70();
    check_playing(menu_ids[95]);
    advance();
    check_playing(menu_ids[96]);
}

static void beatbox(const char *root)
{
    const uint32_t manager = 0x504000, store = manager + 0x30, j = 0x505600, rows = 0x3A07B0;
    menu_count = SONG_BEATBOX_MAX;
    data_root = root;
    memcpy(memory + manager + 0x2B8, "expanded", sizeof "expanded");
    g_esp = 0x100000;
    MEM32(g_esp + 8) = manager + 0x1420;
    MEM32(g_esp + 12) = manager + 0x1444;
    MEM32(g_esp + 16) = manager + 0x14D4;
    song_store_before_build(store);
    uint32_t keys = MEM32(g_esp + 12), states = MEM32(g_esp + 8);
    MEM32(store + 4) = keys;
    MEM32(store + 8) = SONG_BEATBOX_MAX;
    MEM32(store + 12) = states;
    for (unsigned i = 0; i < SONG_BEATBOX_MAX; i++) {
        snprintf(menu_ids[i], sizeof menu_ids[i], "%c%08x", i < 32 ? 'r' : 'u', i);
        MEM32(keys + i * 4) = i;
        MEM8(states + i) = 3;
    }
    song_store_after_build();
    song_store_after_load(manager);
    assert(MEM32(manager + 0x1444 + 31 * 4) == 31);
    assert(MEM32(manager + 0x1444 + 32 * 4) == UINT32_MAX);

    MEM32(j + 0x34) = store;
    MEM32(j + 0x40) = manager + 0x14DC;
    MEM32(j + 0x44) = manager + 0x14DD;
    MEM32(rows + 128 * 4) = 0xDEADBEEF;
    MEM32(j + 0xE4) = 0xDEADBEEF;
    jukebox(song_jukebox_build, j, 0);
    assert(g_esp == 0x100008 && MEM32(j + 4) == SONG_BEATBOX_MAX);
    assert(MEM32(rows + 127 * 4) == UINT32_MAX && MEM32(rows + 128 * 4) == 0xDEADBEEF);
    assert((MEM8(states + 39) & 3) == 2 && MEM32(j + 0x38) == 126);
    edit(j, 39, SONG_JUKEBOX_ENABLE);
    jukebox(song_jukebox_play, j, 126);
    assert(g_esp == 0x10000C && song_playlist_count() == SONG_BEATBOX_MAX);
    check_playing(menu_ids[126]);
    for (unsigned i = 0; i < SONG_BEATBOX_MAX; i++) {
        advance();
        check_playing(menu_ids[i]);
    }
    edit(j, 126, SONG_JUKEBOX_DISABLE);
    assert(song_playlist_count() == 126 && (MEM8(states + 126) & 3) == 2);
    check_playing(menu_ids[0]);
    edit(j, 126, SONG_JUKEBOX_ENABLE);
    assert(song_playlist_count() == 127 && (MEM8(states + 126) & 3) == 3);
    check_playing(menu_ids[0]);
    edit(j, 126, SONG_JUKEBOX_UP);
    assert(MEM32(rows + 125 * 4) == 126);
    edit(j, 125, SONG_JUKEBOX_DOWN);
    assert(MEM32(rows + 126 * 4) == 126);
    edit(j, 126, SONG_JUKEBOX_UP);
    edit(j, 124, SONG_JUKEBOX_DISABLE);
    song_store_after_load(manager);
    jukebox(song_jukebox_build, j, 0);
    assert(MEM32(rows + 125 * 4) == 126 && MEM32(rows + 126 * 4) == 125);
    assert((MEM8(states + 124) & 3) == 2 && song_playlist_count() == 126);
    assert(MEM32(j + 0xE4) == 0xDEADBEEF && MEM32(rows + 128 * 4) == 0xDEADBEEF);
    front_end_playlist(store);
}

int main(int argc, char **argv)
{
    if (argc == 2 && !strcmp(argv[1], "stage")) { stage_playlist(); return 0; }
    if (argc == 3 && !strcmp(argv[1], "beatbox")) { beatbox(argv[2]); return 0; }
    char entity[32], title[64], artist[64], album[64];
    int total = argc > 1 ? atoi(argv[1]) : 60;
    g_esp = 0x00100000u;
    memset(memory + 0x340318, 0xAB, 0x342000 - 0x340318);     /* the engine's own state after the table */
    MEM32(0x33EA20) = 0;
    for (int i = 0; i < total; i++) {
        uint32_t args[4];
        snprintf(entity, sizeof entity, i < 33 ? "song%02d" : "u%08x", i < 33 ? i : 0x1234500u + (unsigned)i);
        /* as long as the game's fields hold (47 characters), and one past them */
        snprintf(title, sizeof title, "Title %02d %s", i, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUV");
        snprintf(artist, sizeof artist, "Artist %02d %s", i, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOP");
        snprintf(album, sizeof album, "Album %02d %s", i, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRST");
        title[i % 2 ? 47 : 48] = 0; artist[47] = 0; album[47] = 0;
        args[0] = put(entity); args[1] = put(title); args[2] = put(artist); args[3] = put(album);
        call(song_info_add, 4, args);
    }
    printf("count %u allocs %u\n", MEM32(0x33EA20), allocs);
    int damaged = 0;
    for (uint32_t a = 0x340318; a < 0x342000; a++) damaged += MEM8(a) != 0xAB;
    printf("after-table bytes changed %d\n", damaged);
    int found = 0, fixed = 0, fields = 0;
    for (int i = 0; i < total; i++) {
        snprintf(entity, sizeof entity, i < 33 ? "song%02d" : "u%08x", i < 33 ? i : 0x1234500u + (unsigned)i);
        uint32_t e = find(entity);
        found += e != 0;
        if (i < 36) fixed += e == 0x33EC98u + (uint32_t)i * 0xA0u;
        if (e) {
            snprintf(title, sizeof title, "Title %02d %s", i, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUV");
            title[47] = 0;
            fields += !strcmp((char *)memory + e, entity) && !strcmp((char *)memory + e + 0x10, title)
                      && strlen((char *)memory + e + 0x40) == 47 && strlen((char *)memory + e + 0x70) == 47;
        }
    }
    printf("found %d fixed %d fields %d missing %u\n", found, fixed, fields, find("nosuchsong"));

    /* The random pick (before sub_0003BE50): given no entry and more than 36, it is made here. */
    uint32_t arg[1] = { 0 };
    MEM8(0x340540) = 0;                             /* the engine is not busy */
    g_esp = 0x00100000u;
    g_esp -= 4; MEM32(g_esp) = 0; g_esp -= 4; MEM32(g_esp) = 0x0003C2F5u;
    song_info_before_random();
    uint32_t picked = MEM32(g_esp + 4);
    uint32_t expect = total > 36 ? 1234567u % (uint32_t)total : 0;
    printf("random %s rand_calls %u\n",
           total <= 36 ? (picked == 0 ? "left to the game" : "WRONG")
                       : (picked == find(expect < 33 ? (snprintf(entity, sizeof entity, "song%02u", expect), entity)
                                                    : (snprintf(entity, sizeof entity, "u%08x", 0x1234500u + expect), entity))
                          ? "same pick" : "WRONG"),
           rand_calls);
    MEM32(g_esp + 4) = 0x33EC98u;                   /* given an entry: left alone */
    song_info_before_random();
    printf("given %s\n", MEM32(g_esp + 4) == 0x33EC98u ? "kept" : "WRONG");
    MEM32(g_esp + 4) = 0; MEM8(0x340540) = 1;       /* the function returns before it picks */
    song_info_before_random();
    printf("busy %s rand_calls %u\n", MEM32(g_esp + 4) == 0 ? "untouched" : "WRONG", rand_calls);
    (void)arg;
    return 0;
}
'''


@pytest.fixture(scope='module')
def tool(tmp_path_factory):
    compiler = shutil.which('cl') if os.name == 'nt' else shutil.which('cc')
    if not compiler:
        pytest.skip('native song names fixture needs a C compiler')
    folder = tmp_path_factory.mktemp('song-info-native')
    inc = folder / 'recomp/gen'
    inc.mkdir(parents=True)
    (inc / 'recomp_types.h').write_text(
        '#include <stdint.h>\n#include <stdlib.h>\nextern unsigned char memory[];\n'
        'extern uint32_t g_eax, g_ecx, g_edx, g_ebx, g_esp, g_ebp, g_esi, g_edi;\nextern int g_fp_top;\n'
        '#define MEM32(a) (*(uint32_t *)(memory + (uint32_t)(a)))\n'
        '#define MEM8(a) (*(uint8_t *)(memory + (uint32_t)(a)))\n')
    (folder / 'host.h').write_text('#define HOST_SEP "/"\n')
    driver = folder / 'driver.c'
    driver.write_text(DRIVER)
    exe = folder / ('songinfo.exe' if os.name == 'nt' else 'songinfo')
    includes = [folder, ROOT / 'src', ROOT / 'src/hooks']
    sources = [driver, ROOT / 'src/patches/song_store.c']
    if os.name == 'nt':
        cmd = [compiler, '/nologo', '/O2', '/TC', *['/I' + str(p) for p in includes], *map(str, sources),
               '/Fe:' + str(exe)]
    else:
        cmd = [compiler, '-O2', *['-I' + str(p) for p in includes], *map(str, sources), '-o', str(exe)]
    result = subprocess.run(cmd, cwd=folder, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    return exe


def run(tool, total):
    result = subprocess.run([str(tool), str(total)], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout.splitlines()


def test_expanded_catalog_leaves_the_engine_state_alone(tool):
    out = run(tool, 127)
    assert out[0] == 'count 127 allocs 1'
    assert out[1] == 'after-table bytes changed 0'
    assert out[2] == 'found 127 fixed 36 fields 127 missing 0'
    assert out[3] == 'random same pick rand_calls 1'
    assert out[4] == 'given kept'
    assert out[5] == 'busy untouched rand_calls 1'


def test_the_games_own_songs_use_only_its_table(tool):
    out = run(tool, 33)                 # retail and Holler: no block, no pick of our own
    assert out[0] == 'count 33 allocs 0'
    assert out[1] == 'after-table bytes changed 0'
    assert out[2] == 'found 33 fixed 33 fields 33 missing 0'
    assert out[3] == 'random left to the game rand_calls 0'


def test_full_stage_queue_keeps_story_prefix_and_wraps(tool):
    run(tool, "stage")


def test_all_beatbox_rows_can_play_and_round_trip(tool, tmp_path):
    directory = tmp_path / "song-state"
    directory.mkdir()
    rows = [
        f"{'r' if i < 32 else 'u'}{i:08x} {(i << 2) | (2 if i == 39 else 3):02X} Legacy song {i}\n"
        for i in range(60)
    ]
    (directory / "expanded.txt").write_text("launcher 1\n" + "".join(rows), encoding="utf-8")
    result = subprocess.run([str(tool), "beatbox", str(tmp_path)], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
