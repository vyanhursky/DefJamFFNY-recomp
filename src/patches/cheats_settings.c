/* Shared cheat settings for the game and the game-free app (PR #97). */
#include <string.h>
#include "cheats.h"

static const char *const k_targets[] = { "off", "player 1", "every player", "everyone", NULL };
static const char *const k_sizes[] = { "normal", "giant", "tiny", NULL };

size_t cheats_settings(RecompSetting *out, size_t max)
{
    size_t n = 0;
    if (max < 10) return 0;
    memset(out, 0, sizeof(*out) * 10);
#define ADD(...) do { RecompSetting s_ = { __VA_ARGS__ }; out[n++] = s_; } while (0)
    ADD("cheats", "infinite_health", RECOMP_SETTING_ENUM, 0, 0, 0, k_targets, "RECOMP_CHEAT_INFINITE_HEALTH", 0,
        "Cheat: fighters who lose no health. Player 1 is the first fighter on a pad or the keyboard; every player "
        "is every fighter not played by the computer. Hits still land and react. Lasts while it is on; it is "
        "never saved into a profile.");
    ADD("cheats", "max_blazin", RECOMP_SETTING_ENUM, 0, 0, 0, k_targets, "RECOMP_CHEAT_MAX_BLAZIN", 0,
        "Cheat: the momentum meter stays full and Blazin' is always ready; start it as usual. Applies to the same "
        "choice of fighters as infinite health. Never saved into a profile.");
    ADD("cheats", "no_regen", RECOMP_SETTING_BOOL, 0, 0, 0, NULL, "RECOMP_CHEAT_NO_REGEN", 0,
        "Cheat: no fighter gets health back by itself during a fight. Never saved into a profile.");
    ADD("cheats", "fighter_size", RECOMP_SETTING_ENUM, 0, 0, 0, k_sizes, "RECOMP_CHEAT_FIGHTER_SIZE", 0,
        "Cheat: giant or tiny fighters. Only the picture changes: reach and collision stay as they are.");
    ADD("cheats", "instant_ko", RECOMP_SETTING_BOOL, 0, 0, 0, NULL, "RECOMP_CHEAT_INSTANT_KO", 0,
        "Hold R3 + R1 + R2 for one second on the Player 1 controller to knock out opposing CPUs in supported "
        "duels, Four Way Free For All and 2v2 Team Match. Story wins and rewards can be saved as usual.");
    ADD("cheats", "battle_cpu_p1", RECOMP_SETTING_BOOL, 0, 0, 0, NULL, "RECOMP_CHEAT_BATTLE_CPU_P1", 0,
        "Let the CPU fight as Player 1 in Battle mode. Toggle it in the overlay during a match. "
        "Player 1 still controls the menus.");
    ADD("cheats", "story_hero", RECOMP_SETTING_INT, -1, -1, CHEAT_FIGHTER_MAX, NULL, "RECOMP_CHEAT_STORY_HERO", 0,
        "Cheat: in Story fights, play as another fighter, with that fighter's look and moves, instead of your "
        "created fighter. The fighter's ID from fighter.xml; -1 is off. Only fights change: cutscenes, the crib "
        "and the shops still show your own fighter. Nothing is saved into the profile.");
    ADD("cheats", "story_randomizer", RECOMP_SETTING_BOOL, 0, 0, 0, NULL, "RECOMP_STORY_RANDOMIZER", 0,
        "Randomize CPU fighters in venue matches when starting Story with a new User ID. Each campaign keeps its seed and roster.");
    ADD("cheats", "story_randomizer_all", RECOMP_SETTING_BOOL, 0, 0, 0, NULL, "RECOMP_STORY_RANDOMIZER_ALL", 0,
        "Also randomize playable Story and girlfriend fights associated with cutscenes. Requires Story Randomizer.");
    ADD("cheats", "story_randomizer_native_scaling", RECOMP_SETTING_BOOL, 1, 0, 0, NULL,
        "RECOMP_STORY_RANDOMIZER_NATIVE_SCALING", 0,
        "Use the original Story opponent's combat stats for the randomized CPU. Story mode balances early fights "
        "with lower opponent stats. Randomized fights can be much harder with this setting disabled.");
#undef ADD
    return n;
}
