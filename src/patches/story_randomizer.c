/* Story progression owns the original Match and participant records. Only the
 * playable match's participant array is changed here. */
#include "host.h"
#include <xbox/xboxrecomp.h>
#include "story_randomizer.h"
#include "fighter_runtime.h"
#include "fighter_caf.h"
#include "hooks/guest_call.h"
#include "hooks/pc_ui.h"
#include "hooks/save_compat.h"
#include "recomp_settings.h"
#include <errno.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#if defined(_WIN32)
#include <io.h>
#include <bcrypt.h>
#else
#include <unistd.h>
#endif

extern void sub_000BE760_gen(void);

#define GAME_DATA (0x002FB148u + 0x18u * 4)
#define SAVE_PATH "\\Device\\Harddisk0\\Partition1\\UDATA\\45410049"
#define PROFILE_FILE "StoryRandomizer.dat"
#define SAVE_FORMAT "FFNY-RANDOMIZER-1"
#define PROFILE_NAME_SIZE 16

enum { VENUE_FIGHTS = 1, ALL_FIGHTS = 2 };

static struct {
    char folder[13];
    uint64_t seed;
    uint64_t roster[FIGHTER_STORY_ROSTER_MAX];
    unsigned count, mode;
    int active, pending;
} s_story;
static FighterStoryEntry s_live[FIGHTER_STORY_ROSTER_MAX];
static unsigned s_live_count;
static uint32_t s_database, s_slots_before_create, s_created_slots;
static uint32_t s_loading_ids[4], s_loading_mask;
static uint32_t s_result_cpu_mask;
static int s_results_visible;

static int path_to(xbox_host_char path[MAX_PATH], const char *leaf)
{
    char guest_path[128];
    snprintf(guest_path, sizeof(guest_path), "%s\\%s\\%s", SAVE_PATH, s_story.folder, leaf);
    return xbox_translate_path(guest_path, path, MAX_PATH);
}

static FILE *open_file(const xbox_host_char *path, int writing)
{
#if defined(_WIN32)
    return _wfopen(path, writing ? L"wb" : L"rb");
#else
    return fopen(path, writing ? "wb" : "rb");
#endif
}

static int new_seed(uint64_t *seed)
{
#if defined(_WIN32)
    return BCryptGenRandom(NULL, (unsigned char *)seed, sizeof(*seed),
                           BCRYPT_USE_SYSTEM_PREFERRED_RNG) == 0;
#else
    FILE *random = fopen("/dev/urandom", "rb");
    if (!random)
        return 0;
    int ok = fread(seed, sizeof(*seed), 1, random) == 1;
    fclose(random);
    return ok;
#endif
}

static int compare_keys(const void *a, const void *b)
{
    uint64_t left = *(const uint64_t *)a, right = *(const uint64_t *)b;
    return (left > right) - (left < right);
}

static int hex_line(FILE *file, uint64_t *value)
{
    char line[19], *end;
    if (!fgets(line, sizeof(line), file) || strlen(line) != 17 || line[16] != '\n' ||
        strspn(line, "0123456789abcdef") != 16)
        return 0;
    *value = strtoull(line, &end, 16);
    return end == line + 16;
}

/* 0 means absent. Unreadable, corrupt and newer versions must not be replaced. */
static int read_profile(void)
{
    xbox_host_char path[MAX_PATH];
    char header[64], expected[64];
    unsigned mode, count;
    uint64_t seed;
    if (!path_to(path, PROFILE_FILE))
        return -1;
    FILE *file = open_file(path, 0);
    if (!file)
        return errno == ENOENT ? 0 : -1;
    int ok = fgets(header, sizeof(header), file) &&
             sscanf(header, SAVE_FORMAT " %1u %5u", &mode, &count) == 2 &&
             (mode == VENUE_FIGHTS || mode == ALL_FIGHTS) &&
             count > 4 && count <= FIGHTER_STORY_ROSTER_MAX;
    if (ok) {
        snprintf(expected, sizeof(expected), SAVE_FORMAT " %u %u\n", mode, count);
        ok = !strcmp(header, expected) && hex_line(file, &seed);
    }
    for (unsigned i = 0; ok && i < count; ++i) {
        ok = hex_line(file, &s_story.roster[i]) &&
             (!i || s_story.roster[i - 1] < s_story.roster[i]);
    }
    ok = ok && fgetc(file) == EOF && !ferror(file);
    fclose(file);
    if (!ok)
        return -1;
    s_story.seed = seed;
    s_story.mode = mode;
    s_story.count = count;
    return 1;
}

static void persist_profile(void)
{
    xbox_host_char path[MAX_PATH], temporary[MAX_PATH];
    if (!s_story.pending || !path_to(path, PROFILE_FILE) ||
        !path_to(temporary, PROFILE_FILE ".tmp"))
        return;
    FILE *file = open_file(temporary, 1);
    if (!file)
        return; /* The native save may not have created the profile directory yet. */
    int ok = fprintf(file, SAVE_FORMAT " %u %u\n%016" PRIx64 "\n",
                     s_story.mode, s_story.count, s_story.seed) > 0;
    for (unsigned i = 0; ok && i < s_story.count; ++i)
        ok = fprintf(file, "%016" PRIx64 "\n", s_story.roster[i]) == 17;
    ok = ok && fflush(file) == 0;
#if defined(_WIN32)
    ok = ok && _commit(_fileno(file)) == 0;
#else
    ok = ok && fsync(fileno(file)) == 0;
#endif
    ok = fclose(file) == 0 && ok;
#if defined(_WIN32)
    ok = ok && MoveFileExW(temporary, path, MOVEFILE_WRITE_THROUGH);
    DeleteFileW(temporary);
#else
    ok = ok && link(temporary, path) == 0;
    unlink(temporary);
#endif
    if (ok) {
        s_story.pending = 0;
        fprintf(stderr, "[STORY-RANDOMIZER] saved profile seed=%016" PRIx64 " mode=%u roster=%u\n",
                s_story.seed, s_story.mode, s_story.count);
    }
}

static unsigned current_roster(uint32_t database)
{
    if (s_database != database || !s_live_count) {
        s_live_count = defjam_fighter_story_roster(database, s_live, FIGHTER_STORY_ROSTER_MAX);
        s_database = database;
    }
    return s_live_count;
}

static uint32_t profile_slots(uint32_t game_data)
{
    uint32_t owner = game_data ? MEM32(game_data + 4) : 0;
    uint32_t occupied = 0;
    if (owner)
        for (unsigned i = 0; i < 16; ++i)
            if (MEM8(owner + 0x1784u + i * 0x5950u))
                occupied |= 1u << i;
    return occupied;
}

static uint32_t profile_folder(uint32_t game_data, char folder[13], uint32_t *index_out)
{
    uint32_t owner = game_data ? MEM32(game_data + 4) : 0;
    uint32_t index = owner ? MEM32(owner + 0x5AC7C) : UINT32_MAX;
    if (index >= 16)
        return 0;
    uint32_t slot = owner + 0x177Cu + index * 0x5950u;
    if (!MEM8(slot + 8))
        return 0;
    uint16_t name[PROFILE_NAME_SIZE];
    for (unsigned i = 0; i < PROFILE_NAME_SIZE; ++i) {
        name[i] = MEM8(slot + 0xCu + i);
        if (!name[i]) {
            if (!i)
                return 0;
            defjam_save_directory_name(name, folder);
            if (index_out)
                *index_out = index;
            return slot;
        }
    }
    return 0;
}

static void enter_story(void)
{
    uint32_t game_data = MEM32(GAME_DATA);
    char folder[13];
    uint32_t index, slot = profile_folder(game_data, folder, &index);
    s_story.active = 0;
    s_loading_mask = 0;
    s_result_cpu_mask = 0;
    if (!slot)
        return;
    if (s_story.pending && !strcmp(s_story.folder, folder)) {
        s_story.active = 1;
        persist_profile();
        return;
    }
    s_story.count = s_story.pending = 0;
    memcpy(s_story.folder, folder, sizeof(folder));
    int result = read_profile();
    if (result > 0) {
        s_story.active = 1;
        fprintf(stderr, "[STORY-RANDOMIZER] loaded profile seed=%016" PRIx64 " mode=%u roster=%u\n",
                s_story.seed, s_story.mode, s_story.count);
        return;
    }
    if (result < 0) {
        fprintf(stderr, "[STORY-RANDOMIZER] could not read profile metadata\n");
        return;
    }
    if (!(s_created_slots & (1u << index)) ||
        MEM8(slot + 0x4D8A) || MEM32(slot + 0x40) != UINT32_MAX || MEM32(slot + 0x44) != UINT32_MAX)
        return;
    unsigned count = current_roster(MEM32(game_data + 8));
    if (count <= 4 || !new_seed(&s_story.seed)) {
        fprintf(stderr, "[STORY-RANDOMIZER] could not initialize profile roster or seed\n");
        return;
    }
    for (unsigned i = 0; i < count; ++i)
        s_story.roster[i] = s_live[i].key;
    qsort(s_story.roster, count, sizeof(s_story.roster[0]), compare_keys);
    for (unsigned i = 1; i < count; ++i)
        if (s_story.roster[i - 1] == s_story.roster[i])
            return;
    s_story.count = count;
    s_story.mode = recomp_settings_get("cheats", "story_randomizer_all", 0) ? ALL_FIGHTS : VENUE_FIGHTS;
    s_story.active = s_story.pending = 1;
    s_created_slots &= ~(1u << index);
    persist_profile();
}

#define STARTS(text, prefix) (!strncmp((text), (prefix), sizeof(prefix) - 1))

static int creating_profile(const char *text)
{
    return (STARTS(text, "MemCard.CreateNewUser(") || STARTS(text, "MemCard.SetNewUserID(")) &&
           recomp_settings_get("cheats", "story_randomizer", 0);
}

static void hide_result_opponents(void)
{
    if (s_results_visible) {
        s_results_visible = 0;
        pc_ui_story_opponents(NULL, 0);
    }
}

static void show_result_opponents(void)
{
    uint32_t game_data = MEM32(GAME_DATA);
    if (s_results_visible || !s_story.active || !s_result_cpu_mask ||
        !game_data || MEM32(game_data + 0x344))
        return;

    /* The same native fighter-name fields used by GetMatchSummary. In Story that
     * command asks for the hero, so the opponent line reads the CPU slots here. */
    /* Fighter pack labels allow up to 256 Unicode characters. */
    char names[4 * (256 * 4 + 3) + 1] = "";
    size_t used = 0;
    unsigned count = 0;
    for (unsigned slot = 0; slot < 4; ++slot) {
        if (!(s_result_cpu_mask & (1u << slot)))
            continue;
        uint32_t address = MEM32(game_data + 0x218 + slot * 4);
        if (!address)
            continue;
        const char *native = (const char *)XBOX_PTR(address);
        char symbol[64];
        size_t length = 0;
        while (length < sizeof(symbol) - 1 && (unsigned char)native[length] >= ' ' && native[length] != 127) {
            symbol[length] = native[length];
            ++length;
        }
        if (!length)
            continue;
        symbol[length] = '\0';
        if (count++) {
            memcpy(names + used, " / ", 3);
            used += 3;
        }
        size_t display_length = defjam_fighter_display_name(symbol, names + used, 256 * 4 + 1);
        if (!display_length)
            memcpy(names + used, symbol, length);
        used += display_length ? display_length : length;
        names[used] = '\0';
    }
    if (count) {
        s_results_visible = 1;
        pc_ui_story_opponents(names, count);
        fprintf(stderr, "[STORY-RANDOMIZER] result opponents: %s\n", names);
    }
}

void defjam_story_randomizer_before_call(const char *text)
{
    if (STARTS(text, "Game.GetMatchSummary(") || STARTS(text, "Game.GetHeroFighterNumber("))
        show_result_opponents();
    else if (STARTS(text, "Control.GetScreenInfo(") || STARTS(text, "Game.Quit(") ||
             STARTS(text, "Game.Rematch(") || STARTS(text, "Game.StoryModeKick(") ||
             STARTS(text, "Game.GetCreatePlayerName(") || STARTS(text, "Game.StartGame(") ||
             STARTS(text, "Game.StartStoryMode(") ||
             STARTS(text, "Game.StartMainMenu("))
        hide_result_opponents();

    if (creating_profile(text))
        s_slots_before_create = profile_slots(MEM32(GAME_DATA));
    else if (STARTS(text, "Game.StartStoryMode("))
        enter_story();
    else if (STARTS(text, "Game.StartMainMenu(") || STARTS(text, "Control.GetScreenInfo(intMain/")) {
        s_story.active = 0;
        s_loading_mask = 0;
    }
}

void defjam_story_randomizer_after_call(const char *text)
{
    if (creating_profile(text)) {
        /* The underlying slot allocator also runs when loading an old save.
         * Count only a slot populated by a native new-user command. */
        s_created_slots |= profile_slots(MEM32(GAME_DATA)) & ~s_slots_before_create;
    } else if (STARTS(text, "MemCard.DeleteID(")) {
        s_created_slots &= profile_slots(MEM32(GAME_DATA));
        char folder[13];
        if (s_story.pending && (!profile_folder(MEM32(GAME_DATA), folder, NULL) ||
                               strcmp(folder, s_story.folder)))
            s_story.active = s_story.pending = 0;
    }
    persist_profile();
}

/* SplitMix64 finalizer. Score each member of the saved roster independently.
 * The highest score wins, so the mapping is independent of venue visit order.
 * Retain a missing mod's reservation so removing it can't reshuffle other slots. */
static uint64_t mix(uint64_t x)
{
    x = (x ^ (x >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
    x = (x ^ (x >> 27)) * UINT64_C(0x94d049bb133111eb);
    return x ^ (x >> 31);
}

static uint64_t choose(uint32_t match, unsigned slot, const uint64_t blocked[8])
{
    uint64_t best = 0, winner = UINT64_MAX;
    uint64_t bout = mix(s_story.seed ^ ((uint64_t)match << 32) ^ slot);
    for (unsigned i = 0; i < s_story.count; ++i) {
        uint64_t key = s_story.roster[i];
        unsigned j = 0;
        while (j < 8 && blocked[j] != key)
            ++j;
        if (j != 8)
            continue;
        uint64_t score = mix(bout ^ key);
        if (winner == UINT64_MAX || score > best) {
            best = score;
            winner = key;
        }
    }
    return winner;
}

static uint32_t match_record(uint32_t database, uint32_t handle)
{
    uint32_t stack = g_esp;
    g_esp -= 12;
    uint32_t args[] = {g_esp, handle, 0};
    guest_call(sub_000BE760_gen, database, 3, args);
    uint32_t row = MEM32(args[0]), type = MEM32(args[0] + 8);
    g_esp = stack;
    return type == 0xC298D492u ? row : 0;
}

static uint32_t match_key(uint32_t database, uint32_t row)
{
    if (!row || MEM32(row) >= MEM32(database + 0x44))
        return 0;
    return MEM32(MEM32(database + 0x48) + MEM32(row) * 8);
}

/* Both callers use the same ordered slot list, including untouched participants
 * and missing-mod reservations. The output indexes are still the native slots. */
static void assignments(uint32_t database, uint32_t match, uint32_t cpu_mask,
                        const uint32_t authored[4], const FighterStoryEntry *out[4])
{
    unsigned count = current_roster(database);
    uint64_t blocked[8];
    for (unsigned slot = 0; slot < 4; ++slot) {
        blocked[slot] = blocked[4 + slot] = UINT64_MAX;
        for (unsigned i = 0; i < count; ++i)
            if (s_live[i].handle == authored[slot])
                blocked[slot] = s_live[i].key;
    }
    for (unsigned slot = 0; slot < 4; ++slot) {
        if (!(cpu_mask & (1u << slot)) || authored[slot] == UINT32_MAX)
            continue;
        uint64_t key = blocked[4 + slot] = choose(match, slot, blocked);
        for (unsigned i = 0; i < count; ++i)
            if (s_live[i].key == key) {
                out[slot] = &s_live[i];
                break;
            }
    }
}

static int eligible(uint32_t mode, uint32_t flags)
{
    return mode != 12 && (s_story.mode == ALL_FIGHTS || (flags & 0x80));
}

uint32_t defjam_story_randomizer_preview(uint32_t crib, uint32_t database, uint32_t character)
{
    if (!s_story.active || !crib || !database || MEM32(crib + 0xC10) != database)
        return character;
    uint32_t game_data = MEM32(crib + 0xC0C);
    uint32_t cursor = MEM32(crib + 0xD18);
    if (!game_data || MEM32(game_data + 0x344) || cursor >= MEM32(crib + 0xD14) || cursor >= 64)
        return character;
    uint32_t handle = MEM32(crib + 0xC14 + cursor * 4) & 0xFFCFFFFFu;
    uint32_t row = match_record(database, handle);
    uint32_t match = match_key(database, row);
    if (!match || !eligible(MEM32(row + 0x24), MEM32(row + 0x20)))
        return character;
    /* Template tournaments add randomly drawn participants at match setup.
     * Their map entry is a generic tournament card. */
    if (MEM32(row + 0x10) != UINT32_MAX)
        return character;

    /* The audited Match schema stores the participant list as a SODB-relative
     * array of child offsets. Each child's Character handle is at +8. */
    uint32_t base = MEM32(database);
    uint32_t list = base + MEM32(row + 0x28), count = MEM32(list);
    if (!count || count > 4)
        return character;
    uint32_t authored[4] = {UINT32_MAX, UINT32_MAX, UINT32_MAX, UINT32_MAX};
    unsigned player = 0, selected = 4;
    for (unsigned slot = 0; slot < count; ++slot) {
        authored[slot] = MEM32(base + MEM32(list + 4 + slot * 4) + 8);
        if (authored[slot] == MEM32(crib + 0xD1C))
            player = slot;
        if (authored[slot] == character && selected == 4)
            selected = slot;
    }
    if (selected == 4 || selected == player)
        return character;
    const FighterStoryEntry *chosen[4] = {0};
    assignments(database, match, 0xFu & ~(1u << player), authored, chosen);
    const FighterStoryEntry *entry = chosen[selected];
    if (!entry)
        return character;
    fprintf(stderr, "[STORY-RANDOMIZER] preview match=%08" PRIx32 " slot=%u selection=%" PRIu32 "\n",
            match, selected, entry->selection);
    return entry->handle;
}

uint32_t defjam_story_randomizer_loading_identity(uint32_t key)
{
    if (!s_loading_mask || !key || MEM8(key + 1))
        return UINT32_MAX;
    unsigned slot = (unsigned)MEM8(key) - '0';
    if (slot >= 4 || !(s_loading_mask & (1u << slot)))
        return UINT32_MAX;
    uint32_t game_data = MEM32(GAME_DATA);
    if (!s_story.active || !game_data || MEM32(game_data + 0x344))
        return UINT32_MAX;
    return s_loading_ids[slot];
}

uint32_t defjam_story_randomizer_apply(uint32_t game_data, uint32_t module,
                                      uint32_t fighters, uint32_t cpu_mask, uint32_t original[4])
{
    s_loading_mask = 0;
    s_result_cpu_mask = 0;
    hide_result_opponents();
    if (!s_story.active || !module || MEM32(game_data + 0x344) != 0 ||
        MEM32(module + 0xC) != 1 || !eligible(MEM32(module + 0x24), MEM32(game_data + 0xB4)))
        return 0; /* The scripted tutorial has a dedicated mode. */
    uint32_t module_db = MEM32(module + 8), database = MEM32(game_data + 8);
    uint32_t match = match_key(module_db, match_record(module_db, MEM32(module + 0x10)));
    if (!match)
        return 0;
    for (unsigned slot = 0; slot < 4; ++slot)
        original[slot] = MEM32(fighters + 4 * slot);

    const FighterStoryEntry *chosen[4] = {0};
    assignments(database, match, cpu_mask, original, chosen);
    for (unsigned slot = 0; slot < 4; ++slot) {
        const FighterStoryEntry *entry = chosen[slot];
        if (!entry)
            continue;
        defjam_fighter_story_select(slot);
        MEM32(fighters + 4 * slot) = entry->handle;
        s_loading_ids[slot] = defjam_fighter_caf_presentation(slot, entry->selection);
        s_loading_mask |= 1u << slot;
        fprintf(stderr, "[STORY-RANDOMIZER] match=%08" PRIx32 " slot=%u %08" PRIx32
                        " -> %08" PRIx32 " selection=%" PRIu32 "\n",
                match, slot, original[slot], entry->handle, entry->selection);
    }
    for (unsigned slot = 0; slot < 4; ++slot)
        if (original[slot] != UINT32_MAX)
            s_result_cpu_mask |= cpu_mask & (1u << slot);
    return s_loading_mask;
}
