#ifndef DEFJAM_BATTLE_CPU_H
#define DEFJAM_BATTLE_CPU_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum { BATTLE_FIGHTERS = 4, BATTLE_PROFILES = 16, BATTLE_PROFILE_NAME = 13 };

typedef struct BattleCpuProfiles {
    char names[BATTLE_PROFILES][BATTLE_PROFILE_NAME];
    int choice[BATTLE_FIGHTERS]; /* -1 for the regular roster. */
} BattleCpuProfiles;

int battle_cpu_profiles(BattleCpuProfiles *out);
void battle_cpu_choose_profile(unsigned slot, int profile);
void battle_cpu_on_funccall(const char *text);
void battle_cpu_tick(void);
void battle_cpu_controller_return(void);
void battle_cpu_created_attributes(void);
void battle_cpu_team_selection(uint32_t arguments);
void battle_cpu_result_thumb(void);
int battle_cpu_match_profile(uint32_t gd, unsigned slot);
int battle_cpu_model_context(uint32_t gd, unsigned slot, uint32_t *context);

/* Scope CPU profile bindings to native match materialization. */
typedef struct BattleCpuBindings {
    uint8_t profiles[BATTLE_FIGHTERS];
    uint8_t keys[BATTLE_FIGHTERS];
} BattleCpuBindings;
int battle_cpu_bind_profiles(uint32_t gd, BattleCpuBindings *bindings);
void battle_cpu_restore_profiles(uint32_t gd, const BattleCpuBindings *bindings);

#ifdef __cplusplus
}
#endif

#endif
