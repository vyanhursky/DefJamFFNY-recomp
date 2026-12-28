#include "host.h"
#include "battle_cpu.h"
#include "cheats.h"
#include "recomp/gen/recomp_types.h"
#include <stdlib.h>
#include <string.h>

#define GAMEDATA          0x002FB1A8u  /* Manager table, entry 0x18. */
#define PROFILE_BASE      0x177Cu
#define PROFILE_STRIDE    0x5950u
#define PROFILE_LOADED    0x08u
#define PROFILE_NAME      0x0Cu
#define PROFILE_HAS_CAF   0x4D8Au
#define CURRENT_PROFILE   0x5AC7Cu
#define BATTLE_MODE       0x344u
#define MODEL_CONTEXTS    0x1A9Cu
#define MODEL_CONTEXT_SIZE 0x1Cu
#define BATTLE_PROFILES_AT 0x1ABDu
#define PARTICIPANTS      0x1AA9u
#define PARTICIPANT_SIZE  5u
#define PROFILE_KEY       2u
#define CPU_CONTROLLER    0xFFu
#define RESULT_THUMBS     0xC1Cu

extern void sub_000557C0(void);
extern void sub_0004A3D0(void);
extern void sub_0004C060(void);

static volatile LONG s_lock;
static BattleCpuProfiles s_profiles = { {{0}}, {-1, -1, -1, -1} };
static int s_editable;
static int s_choosing;
static int s_cpu_slot[BATTLE_FIGHTERS];
static int s_selected[BATTLE_FIGHTERS] = {-1, -1, -1, -1};
static int s_context_key[BATTLE_FIGHTERS] = {-1, -1, -1, -1};
static int s_team_profiles[BATTLE_FIGHTERS], s_team_count;
static int s_on_team_screen;

static void lock_profiles(void)
{
    while (InterlockedCompareExchange(&s_lock, 1, 0)) Sleep(0);
}

int battle_cpu_profiles(BattleCpuProfiles *out)
{
    lock_profiles();
    *out = s_profiles;
    int editable = s_editable;
    InterlockedExchange(&s_lock, 0);
    return editable;
}

void battle_cpu_choose_profile(unsigned slot, int profile)
{
    if (slot >= BATTLE_FIGHTERS || profile < -1 || profile >= BATTLE_PROFILES)
        return;
    lock_profiles();
    if (s_editable && (profile < 0 || s_profiles.names[profile][0]))
        s_profiles.choice[slot] = profile;
    InterlockedExchange(&s_lock, 0);
}

static uint32_t profile_record(uint32_t gd, unsigned profile)
{
    return MEM32(gd + 4) + PROFILE_BASE + profile * PROFILE_STRIDE;
}

static int profile_has_caf(uint32_t gd, int profile)
{
    return profile >= 0 && profile < BATTLE_PROFILES && MEM32(gd + 4) &&
           MEM8(profile_record(gd, (unsigned)profile) + PROFILE_HAS_CAF);
}

static void refresh_profiles(int editable, int reset_choices)
{
    uint32_t gd = MEM32(GAMEDATA);
    lock_profiles();
    s_editable = editable && gd && MEM32(gd + BATTLE_MODE) == 1;
    if (s_editable) {
        for (int i = 0; i < BATTLE_PROFILES; ++i) {
            char name[BATTLE_PROFILE_NAME] = {0};
            if (profile_has_caf(gd, i) && MEM8(profile_record(gd, (unsigned)i) + PROFILE_LOADED))
                memcpy(name, (const void *)XBOX_PTR(profile_record(gd, (unsigned)i) + PROFILE_NAME),
                       sizeof name - 1);
            if (strcmp(name, s_profiles.names[i]) != 0) {
                for (int slot = 0; slot < BATTLE_FIGHTERS; ++slot)
                    if (s_profiles.choice[slot] == i)
                        s_profiles.choice[slot] = -1;
                memcpy(s_profiles.names[i], name, sizeof name);
            }
        }
    }
    if (reset_choices)
        for (int slot = 0; slot < BATTLE_FIGHTERS; ++slot)
            s_profiles.choice[slot] = -1;
    InterlockedExchange(&s_lock, 0);
}

void battle_cpu_tick(void)
{
    /* Battle ID requests the saves after opening. Refresh once the native
     * loader has had time to populate the profile manager. */
    if (!s_editable)
        return;
    static uint64_t next_refresh;
    uint64_t now = GetTickCount64();
    if (now >= next_refresh) {
        refresh_profiles(1, 0);
        next_refresh = now + 250;
    }
}

void battle_cpu_on_funccall(const char *text)
{
    if (!cheats_in_battle()) {
        if (!strncmp(text, "Control.GetScreenInfo(intMain/", 30)) {
            refresh_profiles(0, 1);
            s_choosing = 0;
        }
        return;
    }
    if (strncmp(text, "Control.GetScreenInfo(", 22))
        return;

    const char *screen = text + 22;
    s_choosing = strncmp(screen, "battle/chooseF", 14) == 0;
    s_on_team_screen = strncmp(screen, "battle/chsTeam", 14) == 0;
    s_team_count = 0;
    if (s_choosing) {
        for (int i = 0; i < BATTLE_FIGHTERS; ++i)
            s_cpu_slot[i] = s_selected[i] = s_team_profiles[i] = s_context_key[i] = -1;
    }
    refresh_profiles(!strncmp(screen, "battle/cmtype.", 14) ||
                     !strncmp(screen, "options/battleID.", 17), 0);
}

/* ControllerReturn enumerates human controllers first, then CPU controllers as
 * -(physical port + 1). The fighter grid queries attributes using that value. */
void battle_cpu_controller_return(void)
{
    uint32_t arguments = MEM32(g_esp + 4);
    int slot = s_choosing ? atoi((const char *)XBOX_PTR(MEM32(arguments))) : -1;
    sub_000557C0();
    if (!cheats_in_battle() || slot < 0 || slot >= BATTLE_FIGHTERS || !g_eax)
        return;
    int controller = atoi((const char *)XBOX_PTR(g_eax));
    if (controller < 0 && controller >= -BATTLE_FIGHTERS)
        s_cpu_slot[-controller - 1] = slot;
}

void battle_cpu_created_attributes(void)
{
    if (cheats_in_battle() && s_choosing) {
        uint32_t arguments = MEM32(g_esp + 4);
        int controller = atoi((const char *)XBOX_PTR(MEM32(arguments)));
        int slot = controller < 0 && controller >= -BATTLE_FIGHTERS ? s_cpu_slot[-controller - 1] : -1;
        if (slot >= 0) {
            uint32_t gd = MEM32(GAMEDATA);
            BattleCpuProfiles profiles;
            battle_cpu_profiles(&profiles);
            int profile = profiles.choice[slot];
            if (gd && profile_has_caf(gd, profile)) {
                /* Reuse the retail formatter. It takes a controller and writes
                 * current-profile scratch while reading its create-a-fighter data. */
                uint32_t binding = gd + BATTLE_PROFILES_AT;
                uint32_t current = MEM32(gd + 4) + CURRENT_PROFILE;
                uint32_t active_profile = MEM32(current);
                uint8_t saved = MEM8(binding);
                uint32_t esp = g_esp;
                g_esp -= 24;
                MEM32(g_esp) = MEM32(esp);
                MEM32(g_esp + 4) = g_esp + 16;
                MEM32(g_esp + 8) = MEM32(esp + 8);
                MEM32(g_esp + 16) = g_esp + 20;
                MEM8(g_esp + 20) = '0';
                MEM8(g_esp + 21) = 0;
                MEM8(binding) = (uint8_t)profile;
                sub_0004A3D0();
                MEM8(binding) = saved;
                MEM32(current) = active_profile;
                g_esp = esp + 12;
                if (g_eax)
                    s_selected[slot] = profile;
                return;
            }
        }
    }
    sub_0004A3D0();
}

/* Choose Teams moves participants to new match slots. Track the source
 * index supplied by the movie, including when two CPU slots both use ID 99. */
void battle_cpu_team_selection(uint32_t arguments)
{
    if (!cheats_in_battle() || !s_on_team_screen)
        return;
    int source = atoi((const char *)XBOX_PTR(MEM32(arguments)));
    if (source == -2) {
        s_team_count = 0;
        return;
    }
    if (source == -1) {
        if (s_team_count > 0)
            --s_team_count;
        return;
    }
    int target = atoi((const char *)XBOX_PTR(MEM32(arguments + 12)));
    if (source < 0 || source >= BATTLE_FIGHTERS || target < 0 || target >= BATTLE_FIGHTERS)
        return;
    s_team_profiles[target] = s_selected[source];
    if (++s_team_count == BATTLE_FIGHTERS) {
        memcpy(s_selected, s_team_profiles, sizeof s_selected);
        s_team_count = 0;
    }
}

int battle_cpu_match_profile(uint32_t gd, unsigned slot)
{
    if (!cheats_in_battle() || slot >= BATTLE_FIGHTERS || MEM32(gd + BATTLE_MODE) != 1)
        return -1;
    uint32_t fighter = gd + PARTICIPANTS + slot * PARTICIPANT_SIZE;
    int profile = s_selected[slot];
    return MEM8(fighter) == CPU_CONTROLLER && MEM8(fighter + 1) == CHEAT_CREATED_HERO &&
           profile_has_caf(gd, profile) ? profile : -1;
}

void battle_cpu_result_thumb(void)
{
    if (cheats_in_battle()) {
        uint32_t args = MEM32(g_esp + 4);
        unsigned slot = (unsigned)atoi((const char *)XBOX_PTR(MEM32(args)));
        uint32_t gd = MEM32(GAMEDATA);
        /* The results movie requests a thumbnail for ID 99. The native
         * thumbnail manager only allocates views for signed-in players. */
        if (gd && battle_cpu_match_profile(gd, slot) >= 0 &&
            !MEM32(g_ecx + RESULT_THUMBS + slot * 4)) {
            g_eax = 0;
            g_esp += 12; /* Native thiscall ret 8. */
            return;
        }
    }
    sub_0004C060();
}

int battle_cpu_model_context(uint32_t gd, unsigned slot, uint32_t *context)
{
    if (battle_cpu_match_profile(gd, slot) < 0 || s_context_key[slot] < 0)
        return 0;
    uint32_t contexts = MEM32(gd + MODEL_CONTEXTS);
    if (!contexts)
        return 0;
    *context = contexts + (unsigned)s_context_key[slot] * MODEL_CONTEXT_SIZE;
    return 1;
}

int battle_cpu_bind_profiles(uint32_t gd, BattleCpuBindings *bindings)
{
    if (!cheats_in_battle() || MEM32(gd + BATTLE_MODE) != 1)
        return 0;
    uint32_t at = gd + BATTLE_PROFILES_AT;
    unsigned used = 0;
    for (unsigned i = 0; i < BATTLE_FIGHTERS; ++i) {
        uint32_t fighter = gd + PARTICIPANTS + i * PARTICIPANT_SIZE;
        uint8_t key = MEM8(fighter + PROFILE_KEY);
        bindings->profiles[i] = MEM8(at + i);
        bindings->keys[i] = key;
        if (MEM8(fighter) != CPU_CONTROLLER && key < BATTLE_FIGHTERS)
            used |= 1u << key;
        s_context_key[i] = -1;
    }

    /* CPU selections have profile key -1. Borrow an unused native controller
     * key while setup loads the profile's stats and moves. The model loader
     * uses the same key for its independent entry in the CAF context pool. */
    int changed = 0;
    for (unsigned i = 0; i < BATTLE_FIGHTERS; ++i) {
        int profile = battle_cpu_match_profile(gd, i);
        if (profile < 0)
            continue;
        for (unsigned key = 0; key < BATTLE_FIGHTERS; ++key) {
            if (used & (1u << key))
                continue;
            used |= 1u << key;
            MEM8(gd + PARTICIPANTS + i * PARTICIPANT_SIZE + PROFILE_KEY) = (uint8_t)key;
            MEM8(at + key) = (uint8_t)profile;
            s_context_key[i] = (int)key;
            changed = 1;
            break;
        }
    }
    return changed;
}

void battle_cpu_restore_profiles(uint32_t gd, const BattleCpuBindings *bindings)
{
    for (unsigned i = 0; i < BATTLE_FIGHTERS; ++i) {
        MEM8(gd + PARTICIPANTS + i * PARTICIPANT_SIZE + PROFILE_KEY) = bindings->keys[i];
        MEM8(gd + BATTLE_PROFILES_AT + i) = bindings->profiles[i];
    }
}
