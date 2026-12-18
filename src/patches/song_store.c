/*
 * Songs in the profile's jukebox and in the music playlist (docs/research/custom-songs.md).
 *
 * The song store. One per profile manager B, at B + 0x30 (vtable 0x286204, "ItemMgr"):
 *   +4 keys: sorted record handles, (table rank << 24) | the row's name-index rank
 *   +8 count, +0xC states: one byte per key (bits 0-1: 0 never arranged, 1 or 3 on, 2 off;
 *   bits 2-7: jukebox order), +0x18 pointer to an order counter (the next order to give).
 * sub_00013340 builds it from the Song table, with the buffers its caller (sub_000144B0) hands
 * it: fixed ones inside B (states B + 0x1420, keys B + 0x1444, 36 of each; counter B + 0x14D4).
 * A profile's save holds those fixed buffers verbatim (B + 0x4C .. B + 0x14DC), and a load
 * (sub_00014540) copies the saved bytes back over them.
 *
 * With songs added to the database, the store gets buffers of its own here (PC_SONGS_MAX_ROWS:
 * the jukebox screen holds no more, see pc_songs.h), and the fixed buffers become the save's
 * copy only:
 *
 *   - after a load, the store is filled from them (the retail songs) and from the PC-side file
 *     of that profile (the added songs; <data>/song-state/<profile>.txt);
 *   - before the front end saves (any MemCard.* command) and whenever the game rebuilds its
 *     playlist, they are written back in the retail shape: the retail songs only, their orders
 *     renumbered 0.., the other slots empty. A save made here stays a save the original game
 *     reads as its own; the added songs' places live in the PC-side file.
 *
 * The guest keeps its state bytes for lookups. The full order lives here and is saved in the
 * sidecar with the same low two bits and a wider position. Playlists keep the guest's first
 * 36 slots and refill the next slot from the full queue as the music engine advances.
 */
#include "host.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#if defined(_WIN32)
#include <direct.h>
#include <windows.h>
#else
#include <unistd.h>
#endif

#include "recomp/gen/recomp_types.h"
#include "hooks/guest_call.h"
#include "hooks/pc_songs.h"
#include "song_store.h"

#define CAP            ((uint32_t)PC_SONGS_MAX_ROWS)
#define FIXED_CAP      36u
#define BUILDER_CAP    32u              /* plus up to two opponent songs in the fight callers */
#define PLAYLIST_CAP   (SONG_STAGE_ROOM + 2u)
#define PLAYLIST_NAMES 0x33E798u
#define PLAYLIST_COUNT 0x33E9DCu
#define PLAYLIST_INDEX 0x33EC94u
#define JUKEBOX_ROWS   0x3A07B0u
#define ALLOC_TAG      0x0028997Cu      /* a tag string the playlist builder itself uses */
#define PROFILE_NAME   0x2B8u           /* the profile's name in B (ASCII), part of its save */

extern void sub_00029680(void);         /* the game's allocator: cdecl (size, tag, flags) */
extern void sub_00029740(void);         /* the game's free: cdecl (pointer) */
extern void sub_0002A770(void);         /* the game's rand() */
extern void sub_0001E310(void);         /* mark the profile dirty (this, 1) */
extern void sub_00036AB0(void);         /* stop the currently loaded music */
extern void sub_0003CF70(void);         /* activate the playlist (on, index, load) */

static int s_active;
static uint32_t s_store, s_keys, s_states, s_counter;            /* the store's own buffers */
static uint32_t s_fixed_keys, s_fixed_states, s_fixed_counter;   /* the save's copy, in B */
static uint32_t s_manager;                                       /* B: the profile manager */
static int s_loaded;                                             /* a profile was loaded */
static char s_profile[40];
static char s_written[PC_SONGS_MAX_ROWS * 192 + 512];             /* the state file as last written */
static uint32_t s_order[PC_SONGS_MAX_ROWS];                       /* position by store slot */
static char s_playlist[PLAYLIST_CAP][16];
static uint32_t s_playlist_count, s_playlist_slots[FIXED_CAP];
static const char *s_tail[PLAYLIST_CAP];
static uint32_t s_tail_count, s_tail_caller, s_stage_start;

static int on_count(uint32_t store);
static int prepare_stage_info(void);

static int song_on(unsigned state) { return (state & 1u) != 0; }

static void write_name(uint32_t dest, size_t size, const char *name)
{
    size_t i = 0;
    while (i + 1 < size && name && name[i]) { MEM8(dest + i) = (uint8_t)name[i]; i++; }
    MEM8(dest + i) = 0;
}

static int menu_custom(uint32_t name)
{
    char id[16];
    if (!name || MEM8(name) != 'u') return 0;
    int i = 0;
    for (; i < 15 && MEM8(name + i); i++) id[i] = (char)MEM8(name + i);
    id[i] = 0;
    return pc_songs_is_menu_custom(id);
}

static int trace(void)
{
    static int on = -1;
    if (on < 0) on = getenv("RECOMP_SONGS_TRACE") != NULL;
    return on;
}

static int retail_rank(uint32_t key) { return (key & 0xFFFFFFu) < (uint32_t)pc_songs_retail_rows(); }

/* ---- the store's own buffers -------------------------------------------------------------------- */

void song_store_before_build(uint32_t store)
{
    /* sub_00013340(this = store; table, states, keys, counter): swap in buffers that hold every
     * song. Nothing to do when no song was added: the game keeps its own. */
    if (pc_songs_rows() <= pc_songs_retail_rows() || pc_songs_rows() > CAP) return;
    if (!s_keys) {
        uint32_t args[3] = { CAP * 4 + CAP + 8, ALLOC_TAG, 0 };
        uint32_t block = guest_call(sub_00029680, 0, 3, args);
        if (!block) {
            fprintf(stderr, "[SONGS] no memory for the song store; added songs stay out of the jukebox\n");
            return;
        }
        s_keys = block;
        s_states = block + CAP * 4;
        s_counter = (s_states + CAP + 3) & ~3u;
    }
    for (uint32_t i = 0; i < CAP; i++) { MEM32(s_keys + i * 4) = 0xFFFFFFFFu; MEM8(s_states + i) = 0; }
    s_fixed_states = MEM32(g_esp + 8);
    s_fixed_keys = MEM32(g_esp + 0xC);
    s_fixed_counter = MEM32(g_esp + 0x10);
    MEM32(s_counter) = s_fixed_counter ? MEM32(s_fixed_counter) : 0;
    MEM32(g_esp + 8) = s_states;
    MEM32(g_esp + 0xC) = s_keys;
    MEM32(g_esp + 0x10) = s_counter;
    s_store = store;
    s_manager = store - 0x30u;
    s_active = 1;
}

/* ---- the PC-side file --------------------------------------------------------------------------- */

static void profile_name(uint32_t manager, char *out, size_t size)
{
    size_t n = 0;
    for (uint32_t i = 0; i < 16 && n + 3 < size; i++) {
        uint8_t c = MEM8(manager + PROFILE_NAME + i);
        if (!c) break;
        if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-' || c == '_')
            out[n++] = (char)c;
        else
            n += (size_t)snprintf(out + n, size - n, "%02X", c);
    }
    out[n] = 0;
    if (!n) snprintf(out, size, "profile");
}

static void state_path(char *out, size_t size)
{
    snprintf(out, size, "%s" HOST_SEP "song-state" HOST_SEP "%s.txt", pc_songs_data_root(), s_profile);
}

typedef struct { char entity[24]; int state; } Saved;

/* Entity -> packed state (two low bits, then order). Returns the count. */
static int s_launcher_edit;     /* the file carries the launcher's choices: follow them over the save */

static int read_state_file(Saved *out, int max, uint32_t *retail, int *have_retail)
{
    char path[1024], line[192];
    int n = 0;
    *have_retail = 0;
    state_path(path, sizeof path);
    FILE *f = fopen(path, "r");
    if (!f) return 0;
    while (fgets(line, sizeof line, f)) {
        char name[64];
        unsigned v;
        if (line[0] == '#') continue;
        if (sscanf(line, "retail %x", &v) == 1) { *retail = v; *have_retail = 1; continue; }
        if (!strncmp(line, "launcher", 8)) { s_launcher_edit = 1; continue; }
        if (n < max && sscanf(line, "%63s %x", name, &v) == 2) {
            size_t length = strlen(name);
            if (length >= sizeof out[n].entity) continue;
            memcpy(out[n].entity, name, length + 1);
            if (v >= CAP * 4) continue;
            out[n++].state = (int)v;
        }
    }
    fclose(f);
    return n;
}

static uint32_t fixed_checksum(void)
{
    uint32_t h = 2166136261u;
    for (uint32_t i = 0; i < FIXED_CAP; i++) {
        uint32_t k = MEM32(s_fixed_keys + i * 4);
        h = (h ^ (k & 0xFF)) * 16777619u; h = (h ^ (k >> 8 & 0xFF)) * 16777619u;
        h = (h ^ (k >> 16 & 0xFF)) * 16777619u; h = (h ^ (k >> 24)) * 16777619u;
        h = (h ^ MEM8(s_fixed_states + i)) * 16777619u;
    }
    return h;
}

static void make_dirs(const char *path)
{
    char tmp[1024];
    snprintf(tmp, sizeof tmp, "%s", path);
    for (char *p = tmp + 1; *p; p++) {
        if (*p != '/' && *p != '\\') continue;
        char c = *p;
        *p = 0;
#if defined(_WIN32)
        _mkdir(tmp);
#else
        mkdir(tmp, 0755);
#endif
        *p = c;
    }
}

static void write_state_file(void)
{
    static char text[sizeof s_written];
    char path[1024], part[1056];
    size_t n = 0;
    uint32_t count = MEM32(s_store + 8);
    n += (size_t)snprintf(text + n, sizeof text - n,
                          "# The Beatbox of profile %s: every song, its state (bits 0-1: 0 never arranged, 1 or 3 on,\n"
                          "# 2 off; remaining bits: its place) and name. Written by the game; the launcher's Songs page may\n"
                          "# change states and places and add a \"launcher\" line, which the next load follows over the\n"
                          "# save. docs/research/custom-songs.md.\n"
                          "retail %08X\n", s_profile, fixed_checksum());
    for (uint32_t i = 0; i < count && n < sizeof text - 200; i++) {
        uint32_t rank = MEM32(s_keys + i * 4) & 0xFFFFFFu;
        const char *e = pc_songs_id_for_rank(rank), *label = pc_songs_label_for_rank(rank);
        unsigned state = (s_order[i] << 2) | (MEM8(s_states + i) & 3u);
        if (e && *e) n += (size_t)snprintf(text + n, sizeof text - n, "%s %02X %s\n", e, state, label ? label : "");
    }
    if (!strcmp(text, s_written)) return;
    state_path(path, sizeof path);
#if defined(_WIN32)
    unsigned long pid = GetCurrentProcessId();
#else
    unsigned long pid = (unsigned long)getpid();
#endif
    snprintf(part, sizeof part, "%s.%lu.part", path, pid);
    make_dirs(path);
    FILE *f = fopen(part, "w");
    int ok = 0;
    if (f) {
        ok = fputs(text, f) != EOF;
        if (fclose(f) != 0) ok = 0;
        if (ok) {
#if defined(_WIN32)
            ok = MoveFileExA(part, path, MOVEFILE_REPLACE_EXISTING) != 0;
#else
            ok = rename(part, path) == 0;
#endif
        }
        if (!ok) remove(part);
    }
    if (!ok) {
        fprintf(stderr, "[SONGS] cannot write %s\n", path);
        return;
    }
    snprintf(s_written, sizeof s_written, "%s", text);
}

/* ---- the save's copy ---------------------------------------------------------------------------- */

/* The fixed buffers in the retail shape: retail songs only, orders 0.. in the store's order. */
static void sync_fixed(void)
{
    uint32_t count = MEM32(s_store + 8), retail = 0, arranged = 0;
    uint32_t order_of[CAP];
    if (!s_active || !s_manager || count > CAP) return;
    for (uint32_t i = 0; i < count; i++) if (retail_rank(MEM32(s_keys + i * 4))) retail++;
    if (retail > FIXED_CAP) return;
    /* Renumber the arranged retail songs by their order in the store. */
    for (uint32_t i = 0; i < count; i++) order_of[i] = 0xFFFFFFFFu;
    for (uint32_t pos = 0; pos < count; pos++)
        for (uint32_t i = 0; i < count; i++) {
            uint8_t s = MEM8(s_states + i);
            if (retail_rank(MEM32(s_keys + i * 4)) && (s & 3) && s_order[i] == pos)
                order_of[i] = arranged++;
        }
    uint32_t slot = 0;
    for (uint32_t i = 0; i < count; i++) {
        uint32_t k = MEM32(s_keys + i * 4);
        if (!retail_rank(k)) continue;
        uint8_t s = MEM8(s_states + i);
        MEM32(s_fixed_keys + slot * 4) = k;
        MEM8(s_fixed_states + slot) = order_of[i] != UINT32_MAX ? (uint8_t)((order_of[i] << 2) | (s & 3)) : 0;
        slot++;
    }
    for (; slot < FIXED_CAP; slot++) { MEM32(s_fixed_keys + slot * 4) = 0xFFFFFFFFu; MEM8(s_fixed_states + slot) = 0; }
    if (s_fixed_counter) MEM32(s_fixed_counter) = arranged;
    /* The PC-side file belongs to a profile that was loaded (a new one gets it from its first load). */
    if (s_loaded) {
        profile_name(s_manager, s_profile, sizeof s_profile);
        write_state_file();
    }
}

void song_store_after_build(void)
{
    if (!s_active) return;
    for (uint32_t i = 0, n = MEM32(s_store + 8); i < n && i < CAP; i++) s_order[i] = i;
    /* The game no longer writes the save's copy itself: give it the retail keys at once. */
    sync_fixed();
}

void song_store_on_funccall(const char *text)
{
    if (s_active && !strncmp(text, "MemCard.", 8)) sync_fixed();
}

/* ---- a profile load ----------------------------------------------------------------------------- */

void song_store_before_load(uint32_t manager) { (void)manager; }

typedef struct { uint32_t index; uint32_t rank; } Order;

static int order_cmp(const void *a, const void *b)
{
    const Order *x = (const Order *)a, *y = (const Order *)b;
    if (x->rank != y->rank) return x->rank < y->rank ? -1 : 1;
    return x->index < y->index ? -1 : x->index > y->index;
}

/* Keep the guest lookup byte valid for the original state getters. The wider order is
 * authoritative once the position reaches the guest's unplaced sentinel (63). */
static void set_state(uint32_t slot, uint32_t position, unsigned state)
{
    s_order[slot] = position;
    MEM8(s_states + slot) = (uint8_t)(((position < 63 ? position : 63) << 2) | (state & 3u));
}

void song_store_after_load(uint32_t manager)
{
    Saved saved[CAP];
    uint32_t count, file_retail = 0;
    int nsaved, have_retail;
    if (!s_active) return;
    count = MEM32(s_store + 8);
    if (count > CAP) return;
    s_manager = manager;
    s_loaded = 1;
    profile_name(manager, s_profile, sizeof s_profile);
    s_written[0] = 0;
    s_launcher_edit = 0;
    nsaved = read_state_file(saved, CAP, &file_retail, &have_retail);
    /* The file describes this save when the save's song block is the one it was written with;
     * otherwise (a new profile, or one the original game changed) the save decides for the
     * retail songs and the file only for the added ones. */
    int file_whole = (have_retail && file_retail == fixed_checksum()) || (s_launcher_edit && nsaved);
    if (s_launcher_edit) fprintf(stderr, "[SONGS] profile %s: the launcher's Beatbox choices\n", s_profile);

    /* When the sidecar matches the save, follow its order. Otherwise the retail songs take
     * their orders from the save and the custom songs follow in their sidecar order. */
    Order want[CAP];
    uint8_t state[CAP];
    uint32_t nwant = 0;
    for (uint32_t i = 0; i < count; i++) {
        uint32_t key = MEM32(s_keys + i * 4);
        const char *entity = pc_songs_id_for_rank(key & 0xFFFFFFu);
        int from_file = -1;
        for (int j = 0; j < nsaved && entity; j++) if (!strcmp(saved[j].entity, entity)) from_file = j;
        uint8_t fixed_state = 0;
        int in_fixed = 0;
        for (uint32_t j = 0; j < FIXED_CAP; j++)
            if (MEM32(s_fixed_keys + j * 4) == key) { fixed_state = MEM8(s_fixed_states + j); in_fixed = 1; }
        uint32_t rank;
        if (retail_rank(key) && !file_whole) {
            state[i] = in_fixed ? fixed_state : 0;
            rank = (state[i] & 3) ? (uint32_t)(state[i] >> 2) : 0x800u + i;     /* never arranged: after the arranged, before new songs */
        } else if (from_file >= 0) {
            unsigned packed = (unsigned)saved[from_file].state;
            state[i] = (uint8_t)(packed & 3u);
            rank = (state[i] & 3) ? (file_whole ? 0 : 0x100u) + (packed >> 2)
                                  : 0x800u + i;
        } else {
            state[i] = 3;                                   /* new: on, after every song the profile knows */
            rank = 0x1000u + i;
        }
        /* A song the game never arranged it would arrange itself right after the load (on, after
         * the others, from its order counter). */
        if (!(state[i] & 3)) state[i] = 1;
        want[nwant].index = i;
        want[nwant++].rank = rank;
    }
    qsort(want, nwant, sizeof *want, order_cmp);
    for (uint32_t o = 0; o < nwant; o++) set_state(want[o].index, o, state[want[o].index]);
    MEM32(s_counter) = nwant;

    song_store_test_only();
    if (trace()) {
        fprintf(stderr, "[SONGS] profile %s loaded (%s): ", s_profile,
                file_whole ? "state file matches its save" : nsaved ? "save + state file" : "save only");
        for (uint32_t i = 0; i < count; i++) fprintf(stderr, " %X=%02X", MEM32(s_keys + i * 4), MEM8(s_states + i));
        fprintf(stderr, "\n");
    }
    sync_fixed();
    fprintf(stderr, "[SONGS] profile %s: %u song(s) in its jukebox, %u on\n", s_profile, count, (unsigned)on_count(s_store));
}

/*
 * Test aid: RECOMP_TEST_SONGS_ONLY=<rank> turns every other song off after a profile loads, so
 * the next playlist holds that song alone and the main menu's song banner announces it at
 * start-up. The rank is the record handle's low bits (0-31 retail; the added songs follow).
 */
void song_store_test_only(void)
{
    const char *only = getenv("RECOMP_TEST_SONGS_ONLY");
    if (!only || !*only || !s_active) return;
    uint32_t want = (uint32_t)strtoul(only, NULL, 0), count = MEM32(s_store + 8);
    if (only[0] < '0' || only[0] > '9')               /* a folder name instead of a rank */
        for (uint32_t r = 0; r < (uint32_t)pc_songs_rows(); r++)
            if (pc_songs_entity_for_rank(r) && !strcmp(pc_songs_entity_for_rank(r), only)) want = r;
    for (uint32_t i = 0; i < count; i++) {
        uint8_t s = MEM8(s_states + i);
        if ((MEM32(s_keys + i * 4) & 0xFFFFFFu) == want) MEM8(s_states + i) = (uint8_t)((s & 0xFC) | 3);
        else MEM8(s_states + i) = (uint8_t)((s & 0xFC) | 2);
    }
    fprintf(stderr, "[SONGS] test: only song %u on\n", want);
}

/* ---- the playlist ------------------------------------------------------------------------------- */

static void shuffle_names(const char **names, uint32_t n)
{
    for (uint32_t i = n; i > 1; i--) {
        uint32_t j = (uint32_t)rand() % i;
        const char *saved = names[i - 1];
        names[i - 1] = names[j];
        names[j] = saved;
    }
}

static uint32_t ordered_slots(uint32_t slots[PC_SONGS_MAX_ROWS])
{
    uint32_t n = MEM32(s_store + 8);
    for (uint32_t i = 0; i < n; i++) slots[s_order[i]] = i;
    return n;
}

/* The stock builders write to small caller-owned stack arrays. Hand back only the safe
 * prefix and carry the tail to that call's SetMusicPlaylist. The final fight list can also
 * contain up to two opponent songs the caller itself prepends. */
void song_store_build_playlist(void (*builder)(void), int shuffled)
{
    uint32_t esp0 = g_esp, ret = MEM32(esp0), out = MEM32(esp0 + 4), count_at = MEM32(esp0 + 8);
    uint32_t caller = 0;
    int fight = 1;
    switch (ret) {
    case 0x0001F48Bu: caller = 0x0001F4EFu; break;
    case 0x0001F8AEu:
    case 0x0001F8B5u: caller = 0x0001FB99u; break;
    case 0x0003DA89u:
    case 0x0003DAAFu: caller = 0x0003DAC9u; fight = 0; break;
    case 0x0003DFE1u:
    case 0x0003E00Au: caller = 0x0003E027u; fight = 0; break;
    default: fight = 0; break;
    }
    s_tail_count = 0;
    const char *names[SONG_STAGE_ROOM];
    uint32_t n = 0;
    if (fight && prepare_stage_info()) {
        n = (uint32_t)pc_songs_stage_count();
        for (uint32_t i = 0; i < n; i++)
            names[i] = pc_songs_stage_field((int)((s_stage_start + i) % n), 0);
        s_stage_start = (s_stage_start + 1) % n;
    } else if (s_active && g_ecx == s_store) {
        uint32_t slots[PC_SONGS_MAX_ROWS], count = ordered_slots(slots);
        for (uint32_t i = 0; i < count; i++) {
            uint32_t slot = slots[i];
            if (!song_on(MEM8(s_states + slot))) continue;
            const char *entity = pc_songs_entity_for_rank(MEM32(s_keys + slot * 4) & 0xFFFFFFu);
            if (entity && (!fight || !pc_songs_is_menu_custom(entity))) names[n++] = entity;
        }
        if (shuffled) shuffle_names(names, n);
    } else {
        builder();
        return;
    }

    uint32_t take = n < BUILDER_CAP ? n : BUILDER_CAP;
    uint32_t i = 0, args[] = {16, ALLOC_TAG, 0};
    for (; i < take; i++) {
        uint32_t name = guest_call(sub_00029680, 0, 3, args);
        if (!name) break;
        write_name(name, 16, names[i]);
        MEM32(out + i * 4) = name;
    }
    MEM32(out + i * 4) = 0;
    MEM32(count_at) = i;
    if (i == take && caller && n > take) {
        s_tail_caller = caller;
        s_tail_count = n - take;
        for (uint32_t k = 0; k < s_tail_count; k++) s_tail[k] = names[take + k];
    }
    g_esp = esp0 + 12;                       /* ret 8 */
}

static void playlist_slot(uint32_t slot, uint32_t position)
{
    write_name(PLAYLIST_NAMES + slot * 16, 16, s_playlist[position]);
    s_playlist_slots[slot] = position;
}

/* Install a queue already copied into s_playlist. These are the same fields SetMusicPlaylist
 * initializes, with a guest capacity of 36. Each guest slot remembers its logical position. */
static void playlist_install(uint32_t count, uint32_t start, int reset)
{
    uint32_t take = count < FIXED_CAP ? count : FIXED_CAP;
    s_playlist_count = count;
    MEM8(0x33E794) = 0;
    MEM32(PLAYLIST_COUNT) = take;
    MEM32(PLAYLIST_INDEX) = start < take ? start : 0;
    for (uint32_t i = 0; i < take; i++) playlist_slot(i, start >= take ? (start + i) % count : i);
    if (count) {
        if (reset) MEM32(0x340398) = 0;
        MEM8(0x33EC90) = 0;
    }
}

void song_store_set_playlist(void (*set)(void))
{
    uint32_t ret = MEM32(g_esp), list = MEM32(g_esp + 4), n = 0;
    while (n < PLAYLIST_CAP && MEM32(list + n * 4)) n++;
    uint32_t tail = ret == s_tail_caller ? s_tail_count : 0;
    s_tail_count = 0;
    if (n + tail <= FIXED_CAP && !tail) {
        s_playlist_count = 0;
        set();
        return;
    }
    for (uint32_t i = 0; i < n; i++) {
        uint32_t name = MEM32(list + i * 4);
        uint32_t c = 0;
        for (; c < 15 && MEM8(name + c); c++) s_playlist[i][c] = (char)MEM8(name + c);
        s_playlist[i][c] = 0;
    }
    for (uint32_t i = 0; i < tail && n < PLAYLIST_CAP; i++, n++)
        snprintf(s_playlist[n], sizeof s_playlist[n], "%s", s_tail[i]);
    uint32_t start = MEM32(g_esp + 8);
    playlist_install(n, start < n ? start : 0, MEM8(g_esp + 12) != 0);
    /* Audio.PlayMusic compares its saved logical index to the front end's last one.
     * The callers provisionally stored the last index of their 32-name prefix. */
    if (ret == 0x0003DAC9u || ret == 0x0003E027u) MEM32(g_esi + 0x1AC8) = n - 1;
    g_esp += 4;                             /* ret */
}

static int playlist_extended(void)
{
    return s_playlist_count > FIXED_CAP && MEM32(PLAYLIST_COUNT) == FIXED_CAP;
}

uint32_t song_playlist_count(void)
{
    return playlist_extended() ? s_playlist_count : MEM32(PLAYLIST_COUNT);
}

/* Audio.StopMusic stores the engine's index on the screen's audio object. Remember
 * the logical position so Audio.PlayMusic can resume with the next track even at a wrap. */
void song_playlist_frontend_stop(void (*stop)(void))
{
    uint32_t slot = MEM32(PLAYLIST_INDEX);
    if (!playlist_extended() || slot >= FIXED_CAP) { stop(); return; }
    uint32_t audio = g_ecx, position = s_playlist_slots[slot];
    stop();
    MEM32(audio + 0xC0C) = position;
}

void song_playlist_frontend_start(void)
{
    uint32_t ret = MEM32(g_esp);
    if (!playlist_extended() || (ret != 0x000492F8u && ret != 0x000492B9u)) return;
    uint32_t position = MEM32(g_esp + 8);
    if (position >= s_playlist_count) position = 0;
    uint32_t slot = position % FIXED_CAP;
    playlist_slot(slot, position);
    MEM32(g_esp + 8) = slot;
}

/* sub_0003D060 advances the guest index or wraps it to zero before loading the next song.
 * Keep that index and every guest access in bounds, including when the logical queue wraps. */
void song_playlist_tick(void)
{
    uint32_t slot = MEM32(PLAYLIST_INDEX);
    if (playlist_extended() && slot < FIXED_CAP && MEM8(0x33E794)) {
        uint32_t next = (s_playlist_slots[slot] + 1) % s_playlist_count;
        uint32_t next_slot = (slot + 1) % FIXED_CAP;
        if (s_playlist_slots[next_slot] != next) playlist_slot(next_slot, next);
    }
}

uint32_t song_playlist_shortcut_index(int skip, int hold)
{
    uint32_t count = MEM32(PLAYLIST_COUNT);
    uint32_t slot = MEM32(PLAYLIST_INDEX) % count;
    if (skip && hold) {
        song_playlist_tick();
        return (slot + 1) % count;
    }
    if (!skip && !hold) {
        uint32_t prev = (slot + count - 1) % count;
        if (playlist_extended()) {
            uint32_t position = (s_playlist_slots[slot] + s_playlist_count - 1) % s_playlist_count;
            playlist_slot(prev, position);
        }
        return prev;
    }
    return slot;
}

void song_store_playlist_built(void)
{
    if (!trace()) return;
    uint32_t count = song_playlist_count();
    fprintf(stderr, "[SONGS] playlist built: %u song(s):", count);
    for (uint32_t i = 0; i < count && i < PLAYLIST_CAP; i++) {
        if (playlist_extended()) {
            fprintf(stderr, " %s", s_playlist[i]);
        } else {
            char name[16];
            for (int c = 0; c < 15; c++) name[c] = (char)MEM8(PLAYLIST_NAMES + i * 16 + c);
            name[15] = 0;
            fprintf(stderr, " %s", name);
        }
    }
    fputc('\n', stderr);
    if (s_active) {
        uint32_t n = MEM32(s_store + 8);
        fprintf(stderr, "[SONGS] store:");
        for (uint32_t i = 0; i < n && i < CAP; i++)
            fprintf(stderr, " %X=%02X", MEM32(s_keys + i * 4), (s_order[i] << 2) | (MEM8(s_states + i) & 3u));
        fputc('\n', stderr);
    }
}

/* ---- the jukebox screen ------------------------------------------------------------------------- */

static int on_count(uint32_t store)
{
    uint32_t n = MEM32(store + 8), states = MEM32(store + 0xC);
    int on = 0;
    for (uint32_t i = 0; i < n; i++) on += song_on(MEM8(states + i));
    return on;
}

static int row_slot(uint32_t row)
{
    uint32_t key = MEM32(JUKEBOX_ROWS + row * 4);
    for (uint32_t i = 0, n = MEM32(s_store + 8); i < n; i++)
        if (MEM32(s_keys + i * 4) == key) return (int)i;
    return -1;
}

static const char *slot_entity(uint32_t slot)
{
    return pc_songs_entity_for_rank(MEM32(s_keys + slot * 4) & 0xFFFFFFu);
}

static int jukebox_extended(uint32_t j)
{
    return s_active && MEM32(j + 0x34) == s_store;
}

static void jukebox_rows(uint32_t j)
{
    uint32_t slots[PC_SONGS_MAX_ROWS], n = ordered_slots(slots);
    for (uint32_t i = 0; i < n; i++) MEM32(JUKEBOX_ROWS + i * 4) = MEM32(s_keys + slots[i] * 4);
    for (uint32_t i = n; i <= CAP; i++) MEM32(JUKEBOX_ROWS + i * 4) = UINT32_MAX;
    MEM32(j + 4) = n;
    MEM32(j + 0x3C) = n;                     /* arranged count used by stock Shuffle and Exit */
    MEM32(j + 0x38) = (uint32_t)on_count(s_store);
}

static void jukebox_dirty(uint32_t j)
{
    uint32_t changed = 1;
    guest_call(sub_0001E310, MEM32(j + 0x48), 1, &changed);
    sync_fixed();
}

/* A selected row starts playing immediately. A rebuild for an edit or on entry retains
 * the current song if it is still enabled. The original 37-slot map at J+0x4C is never
 * used by the expanded jukebox; match the playing entity against the host queue instead. */
static void jukebox_playlist(uint32_t j, uint32_t selected, int keep)
{
    uint32_t slots[PC_SONGS_MAX_ROWS], nrows = ordered_slots(slots);
    const char *names[PC_SONGS_MAX_ROWS];
    char playing[16] = "";
    uint32_t index = MEM32(PLAYLIST_INDEX), n = 0, start = UINT32_MAX;
    int shuffled = MEM8(MEM32(j + 0x40)) == 1;
    if (keep && index < MEM32(PLAYLIST_COUNT) && index < FIXED_CAP)
        for (int i = 0; i < 15; i++) playing[i] = (char)MEM8(PLAYLIST_NAMES + index * 16 + i);

    uint32_t next = UINT32_MAX;
    for (uint32_t i = 0; i < nrows; i++) {
        uint32_t slot = slots[i];
        const char *entity = slot_entity(slot);
        if (!entity || !song_on(MEM8(s_states + slot))) continue;
        if (start == UINT32_MAX && (keep ? !strcmp(playing, entity) : selected == i)) start = n;
        if (next == UINT32_MAX && i >= selected) next = n;
        names[n++] = entity;
    }
    int resume = keep && start != UINT32_MAX && MEM8(0x33E794);
    if (start == UINT32_MAX) start = next < n ? next : 0;

    if (n && shuffled) {
        const char *first = names[start];
        names[start] = names[0];
        names[0] = first;
        shuffle_names(names + 1, n - 1);
        start = 0;
    }
    for (uint32_t i = 0; i < n; i++) snprintf(s_playlist[i], sizeof s_playlist[i], "%s", names[i]);
    if (!resume) guest_call(sub_00036AB0, 0, 0, NULL);
    playlist_install(n, start, !resume);
    uint32_t args[] = {n != 0, MEM32(PLAYLIST_INDEX), 0};
    if (resume && !MEM8(0x340D52)) args[1] = UINT32_MAX;
    guest_call(sub_0003CF70, 0, 3, args);
    MEM8(MEM32(j + 0x44)) = n != 0;
    song_store_playlist_built();
}

/* Expanded versions of ChooseShopList(6), PlaySong, and the four playlist edits. Only
 * the original jukebox (with no added rows) runs the original fixed-list functions. */
void song_jukebox_build(void (*original)(void))
{
    uint32_t j = g_ecx;
    if (!jukebox_extended(j)) { original(); return; }
    MEM32(j + 0x18) = 0;
    MEM8(j + 0xE0) = 0;
    jukebox_rows(j);
    if (MEM8(MEM32(j + 0x44))) jukebox_playlist(j, 0, 1);
    g_eax = 0;
    g_esp += 8;                             /* ret 4 */
}

void song_jukebox_play(void (*original)(void))
{
    uint32_t j = g_ecx, row = MEM32(g_esp + 4);
    if (!jukebox_extended(j)) { original(); return; }
    uint32_t n = MEM32(j + 4);
    int keep = MEM8(g_esp + 8) != 0;
    if (row < n) {
        int slot = row_slot(row);
        if (slot >= 0 && !keep && !song_on(MEM8(s_states + slot))) {
            set_state((uint32_t)slot, row, 3);
            jukebox_rows(j);
            jukebox_dirty(j);
        }
    }
    jukebox_playlist(j, row < n ? row : 0, keep);
    g_eax = MEM8(MEM32(j + 0x40)) ? 0x294A70u : 0x294A40u;
    g_esp += 12;                            /* ret 8 */
}

void song_jukebox_edit(void (*original)(void), SongJukeboxEdit edit)
{
    static const uint32_t replies[] = {0x294A28u, 0x294A34u, 0x294A1Cu, 0x294A04u};
    uint32_t j = g_ecx, row = MEM32(g_esp + 4);
    if (!jukebox_extended(j)) { original(); return; }
    uint32_t n = MEM32(j + 4);
    if (row < n) {
        int slot = row_slot(row);
        if (slot >= 0 && (edit == SONG_JUKEBOX_ENABLE || edit == SONG_JUKEBOX_DISABLE)) {
            set_state((uint32_t)slot, row, edit == SONG_JUKEBOX_ENABLE ? 3 : 2);
        } else if (slot >= 0 && ((edit == SONG_JUKEBOX_UP && row > 0) ||
                                 (edit == SONG_JUKEBOX_DOWN && row + 1 < n))) {
            uint32_t other_row = edit == SONG_JUKEBOX_UP ? row - 1 : row + 1;
            int other = row_slot(other_row);
            if (other >= 0) {
                set_state((uint32_t)slot, other_row, MEM8(s_states + slot));
                set_state((uint32_t)other, row, MEM8(s_states + other));
            }
        }
        jukebox_rows(j);
        if (MEM8(MEM32(j + 0x44))) jukebox_playlist(j, row, 1);
        jukebox_dirty(j);
    }
    g_eax = replies[edit];
    g_esp += 8;                             /* ret 4 */
}

/* ---- the music engine's song names -------------------------------------------------------------- */
/*
 * At start-up the music engine (sub_0003C6E0) walks the Song table and hands each row's entity,
 * title, artist and album to sub_00033590, which copies them into a table of 0xA0-byte entries
 * at 0x33EC98 (entity +0, 16 bytes; title +0x10, artist +0x40, album +0x70, 48 bytes each) and
 * counts them at 0x33EA20. The table has room for 36: the engine's own state starts at
 * 0x340318 (0x340348/0x34034C, the playlist state 0x340374/0x340398, ...). Every row past 36
 * was written over that state, with damage that depends on the names' lengths: a crash at
 * start-up, no music, a freeze when a fight ends (issue #230). sub_00033630 finds an entry by
 * entity; sub_0003BE50 picks one at random when it is given none.
 *
 * Here the first 36 entries stay where the game keeps them and the rest go in a block of their
 * own, so the game's own songs are where they always were.
 */
#define INFO_BASE    0x33EC98u
#define INFO_COUNT   0x33EA20u
#define INFO_SIZE    0xA0u
#define INFO_FIXED   36u
#define INFO_CAP     CAP

static uint32_t s_info_more;            /* entries INFO_FIXED.. */
static uint32_t s_stage_info;

static int prepare_stage_info(void)
{
    int count = pc_songs_stage_count();
    if (!count) return 0;
    if (s_stage_info) return 1;
    uint32_t args[] = { (uint32_t)count * INFO_SIZE, ALLOC_TAG, 0 };
    s_stage_info = guest_call(sub_00029680, 0, 3, args);
    if (!s_stage_info) return 0;
    for (int i = 0; i < count; i++) {
        uint32_t at = s_stage_info + (uint32_t)i * INFO_SIZE;
        static const uint32_t offsets[] = { 0, 0x10, 0x40, 0x70 };
        for (int k = 0; k < 4; k++)
            write_name(at + offsets[k], k ? 48 : 16, pc_songs_stage_field(i, k));
    }
    return 1;
}

static uint32_t info_entry(uint32_t i)
{
    if (i < INFO_FIXED) return INFO_BASE + i * INFO_SIZE;
    if (i >= INFO_CAP || !s_info_more) return 0;
    return s_info_more + (i - INFO_FIXED) * INFO_SIZE;
}

static void info_copy(uint32_t to, uint32_t from, uint32_t size)
{
    uint32_t i = 0;
    if (from) for (; i + 1 < size && MEM8(from + i); i++) MEM8(to + i) = MEM8(from + i);
    MEM8(to + i) = 0;
}

void song_info_add(void)
{
    uint32_t n = MEM32(INFO_COUNT);
    uint32_t entity = MEM32(g_esp + 4), title = MEM32(g_esp + 8), artist = MEM32(g_esp + 12), album = MEM32(g_esp + 16);
    if (n >= INFO_FIXED && !s_info_more && n < INFO_CAP) {
        uint32_t args[3] = { (INFO_CAP - INFO_FIXED) * INFO_SIZE, ALLOC_TAG, 0 };
        s_info_more = guest_call(sub_00029680, 0, 3, args);
        if (s_info_more)
            for (uint32_t i = 0; i < (INFO_CAP - INFO_FIXED) * INFO_SIZE; i++) MEM8(s_info_more + i) = 0;
    }
    uint32_t e = info_entry(n);
    if (!e) {
        static int told;
        if (!told++) fprintf(stderr, "[SONGS] the music engine's song names are full at %u; later songs have no banner\n", n);
    } else {
        info_copy(e, entity, 0x10);
        info_copy(e + 0x10, title, 0x30);
        info_copy(e + 0x40, artist, 0x30);
        info_copy(e + 0x70, album, 0x30);
        MEM32(INFO_COUNT) = n + 1;
    }
    g_esp += 4;                                      /* ret */
}

void song_info_find(void)
{
    uint32_t want = MEM32(g_esp + 4), n = MEM32(INFO_COUNT);
    g_eax = 0;
    for (uint32_t i = 0; i < n && want; i++) {
        uint32_t e = info_entry(i), k = 0;
        if (!e) break;
        while (k < 0x10 && MEM8(e + k) == MEM8(want + k) && MEM8(e + k)) k++;
        if (k < 0x10 && MEM8(e + k) == MEM8(want + k)) { g_eax = e; break; }
    }
    if (!g_eax && want && s_stage_info && MEM8(want) == 's') {
        for (int i = 0; i < pc_songs_stage_count(); i++) {
            uint32_t e = s_stage_info + (uint32_t)i * INFO_SIZE, k = 0;
            while (k < 0x10 && MEM8(e + k) == MEM8(want + k) && MEM8(e + k)) k++;
            if (k < 0x10 && MEM8(e + k) == MEM8(want + k)) { g_eax = e; break; }
        }
    }
    g_esp += 4;                                      /* ret */
}

void song_info_before_random(void)
{
    /* The game's pick is rand() % count over its own table; with more than 36 the same pick is
     * made here (the same rand() call) and handed to it as the entry to use. 0x340540 set: the
     * function returns before it picks. */
    uint32_t n = MEM32(INFO_COUNT), mode = MEM32(g_esp + 12);
    if (!n || MEM32(g_esp + 4) || MEM8(0x340540)) return;
    int battle = mode == 1 || mode == 2;
    if (battle) {
        uint32_t eligible[INFO_CAP], count = 0;
        for (uint32_t i = 0; i < n && i < INFO_CAP; i++) {
            uint32_t e = info_entry(i);
            if (e && !menu_custom(e)) eligible[count++] = e;
        }
        if (count && count != n) {
            uint32_t r = guest_call(sub_0002A770, 0, 0, NULL);
            MEM32(g_esp + 4) = eligible[r % count];
            return;
        }
    }
    if (n <= INFO_FIXED) return;
    uint32_t r = guest_call(sub_0002A770, 0, 0, NULL);
    uint32_t e = info_entry(r % n);
    MEM32(g_esp + 4) = e ? e : INFO_BASE;
}
