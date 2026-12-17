/* Attach the owned Battle actions before the native APT interpreter sees the
 * movie. The loaded BIG, fighter database, and original Action bodies stay
 * owned by the game. APT pointers are 32-bit offsets from the loaded movie. */
#include <stdint.h>
#include <string.h>
#include "kernel/xbox_memory_layout.h"
#include "recomp/gen/recomp_types.h"
#include "fighter_menu_random_data.h"

#define APT_RECORD_TABLE 0x003B37ACu
#define APT_RECORD_COUNT 0x003B38E4u
#define APT_RECORD_SIZE 0xB0u
#define APT_RECORD_NAME 12u
#define MAX_MOVIE_BYTES (16u * 1024u * 1024u)
#define MAX_FRAME_ITEMS 256u
#define MAX_ADDON_BYTES 4096u

/* The native loader only reuses a record once its previous movie is unloaded.
 * Reuse one small allocation per record as well, including on a restart. */
static uint32_t s_addons[256];

typedef struct {
    const uint8_t *code;
    uint32_t bytes;
    const uint16_t *offsets;
    size_t offset_count;
} RandomMenuActions;

#define ACTIONS(name) { name##_actions, sizeof(name##_actions), \
    name##_offsets, sizeof(name##_offsets) / sizeof(name##_offsets[0]) }

static const RandomMenuActions s_selector = ACTIONS(selector);
static const RandomMenuActions s_team = ACTIONS(team);
static const RandomMenuActions s_team_outfits = ACTIONS(team_outfits);

_Static_assert(sizeof(selector_actions) <= MAX_ADDON_BYTES, "selector addon is too large");
_Static_assert(sizeof(team_actions) <= MAX_ADDON_BYTES, "team addon is too large");
_Static_assert(sizeof(team_outfits_actions) <= MAX_ADDON_BYTES, "team addon is too large");

static int selector_name(uint32_t name)
{
    /* Native BIG members have the same names, with an upper- or lowercase F. */
    const uint8_t *value = (const uint8_t *)XBOX_PTR(name);
    return !memcmp(value, "choose", 6) && (value[6] == 'F' || value[6] == 'f') &&
        value[7] >= '2' && value[7] <= '4' && !value[8];
}

static int teams_name(uint32_t name)
{
    const uint8_t *value = (const uint8_t *)XBOX_PTR(name);
    return !memcmp(value, "chs", 3) && (value[3] == 'T' || value[3] == 't') &&
        !memcmp(value + 4, "eam4", 5);
}

void defjam_fighter_random_menu(uint32_t apt, uint32_t constants, uint32_t record)
{
    uint32_t table = MEM32(APT_RECORD_TABLE), count_ptr = MEM32(APT_RECORD_COUNT);
    if (!table || !count_ptr || record < table || (record - table) % APT_RECORD_SIZE) return;
    uint32_t slot = (record - table) / APT_RECORD_SIZE;
    if (slot >= sizeof s_addons / sizeof s_addons[0] || slot >= MEM32(count_ptr)) return;
    uint32_t name = record + APT_RECORD_NAME;
    int team = teams_name(name);
    if (!team && !selector_name(name)) return;

    if (!apt || !constants || memcmp((const void *)XBOX_PTR(apt), "Apt Data", 8) ||
        memcmp((const void *)XBOX_PTR(constants), "Apt constant file", 17)) return;
    uint32_t movie_offset = MEM32(constants + 20);
    if (movie_offset > MAX_MOVIE_BYTES - 40) return;
    uint32_t movie = apt + movie_offset;
    if (MEM32(movie) != 9 || MEM32(movie + 4) != 0x09876543 || !MEM32(movie + 8)) return;
    uint32_t frames_offset = MEM32(movie + 12);
    if (frames_offset > MAX_MOVIE_BYTES - 8) return;
    uint32_t frame = apt + frames_offset;
    uint32_t count = MEM32(frame), items_offset = MEM32(frame + 4);
    if (s_addons[slot] && apt + items_offset == s_addons[slot] + MAX_ADDON_BYTES + 8) return;
    if (!count || count >= MAX_FRAME_ITEMS || items_offset > MAX_MOVIE_BYTES - count * 4) return;
    uint32_t items = apt + items_offset, insert = count, defer_init = 0;
    const RandomMenuActions *actions = &s_selector;
    if (team) {
        /* Original first-frame Initialize call. The fighter outfit composer
         * already replaces this two-byte call with two Pops and initializes
         * from its appended action. Run before that action in either case. */
        static const uint8_t stock[] = {0x59, 0x70, 0xb2, 0xcd, 0x07, 0xa2};
        static const uint8_t deferred[] = {0x59, 0x70, 0x17, 0x17, 0x07, 0xa2};
        const uint32_t site = 0x1EE1u, initializer_action = 0xCE4u;
        const void *original = (const void *)XBOX_PTR(apt + site);
        if (!memcmp(original, stock, sizeof stock)) {
            actions = &s_team;
            defer_init = apt + site + 2;
        } else if (!memcmp(original, deferred, sizeof deferred)) {
            actions = &s_team_outfits;
        } else return;

        for (insert = 0; insert < count; ++insert) {
            uint32_t offset = MEM32(items + insert * 4);
            if (offset > MAX_MOVIE_BYTES - 8) return;
            /* An earlier Action only sets the viewport. The methods we
             * wrap are defined in the Action with the Initialize call. */
            if (MEM32(apt + offset) == 1 && MEM32(apt + offset + 4) == initializer_action) break;
        }
        if (insert == count) return;
        ++insert;
    }

    if (!s_addons[slot])
        s_addons[slot] = xbox_HeapAlloc(MAX_ADDON_BYTES + 8 + MAX_FRAME_ITEMS * 4, 4);
    uint32_t addon = s_addons[slot];
    if (!addon) return;
    memcpy((void *)XBOX_PTR(addon), actions->code, actions->bytes);
    for (size_t i = 0; i < actions->offset_count; ++i)
        MEM32(addon + actions->offsets[i]) += addon - apt;

    uint32_t action = addon + MAX_ADDON_BYTES, list = action + 8;
    MEM32(action) = 1; /* Action frame item. */
    MEM32(action + 4) = addon - apt;
    for (uint32_t i = 0; i < count; ++i)
        MEM32(list + (i + (i >= insert)) * 4) = MEM32(items + i * 4);
    MEM32(list + insert * 4) = action - apt;
    if (defer_init) MEM16(defer_init) = 0x1717u;
    MEM32(frame) = count + 1;
    MEM32(frame + 4) = list - apt;
}
