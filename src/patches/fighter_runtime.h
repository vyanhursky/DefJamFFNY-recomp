#ifndef DEFJAM_FIGHTER_RUNTIME_H
#define DEFJAM_FIGHTER_RUNTIME_H
#include <stddef.h>
#include <stdint.h>
/* Local R&D hooks. Roster probes require disposable data and no player settings;
 * no shipping fighter capability or normal-profile activation. */
int defjam_fighter_runtime_start(void);
int defjam_fighter_research_active(void);
size_t defjam_fighter_display_name(const char *symbol, char *out, size_t capacity);
uint32_t defjam_fighter_localized(uint32_t key, uint32_t native_value, uint32_t localizer);
void defjam_fighter_order(uint32_t database, uint32_t entries, uint32_t count, const char *source);
void defjam_fighter_materialized(uint32_t self, uint32_t handle);
void defjam_fighter_model_input(uint32_t object);
uint32_t defjam_fighter_native_handle(uint32_t handle);
int defjam_fighter_native_record(uint32_t database, uint32_t output, uint32_t stable);
/* The Story patch stores roster keys; handles and selector IDs are valid only
 * for the native database in this launch. */
#define FIGHTER_STORY_ROSTER_MAX 16384u
typedef struct FighterStoryEntry {
    uint64_t key;   /* Retail selection ID or namespaced hash of the mod's pack/fighter key. */
    uint32_t handle, selection;
} FighterStoryEntry;
unsigned defjam_fighter_story_roster(uint32_t database, FighterStoryEntry *out, unsigned capacity);
void defjam_fighter_story_select(unsigned slot);
void defjam_fighter_match_setup(uint32_t self, uint32_t fighters);
typedef struct FighterCombatMoves {
    uint32_t actors[4];
    uint32_t saved_matrix[4][4];
    unsigned borrowed_slots;
} FighterCombatMoves;
void defjam_fighter_combat_start(void);
void defjam_fighter_combat_moves(FighterCombatMoves *moves, int restore);
int defjam_fighter_runtime_active(void);
void defjam_fighter_match_finished(void);
void defjam_fighter_match_unloaded(void);
void defjam_fighter_database_reset(void);
void defjam_fighter_handle_produced(uint32_t database, uint32_t table, uint32_t output);
void defjam_fighter_settings_bound(uint32_t self);
void defjam_fighter_settings_validate(uint32_t self, uint32_t payload);
void defjam_fighter_settings_saving(void);
void defjam_fighter_settings_saved(void);
void defjam_fighter_unlock_inserting(uint32_t self);
void defjam_fighter_selection_gate(uint32_t selection);
/* Reads the original string vector before the native dispatcher narrows it.
 * UINT32_MAX means preserve the original submission/sentinel. */
uint32_t defjam_fighter_controller_submission(uint32_t arguments);
/* Choose Teams: the native id (+1) for a custom fighter's ControllerSelect, or UINT32_MAX. */
uint32_t defjam_fighter_team_selection(uint32_t arguments);
/* Intercepts only the fixed runtime-owned selector command when active. */
int defjam_fighter_ui_command(uint32_t command);
void defjam_fighter_menu_event(const char *text);
uint32_t defjam_fighter_filter_banks(uint32_t entries, uint32_t count);
uint32_t defjam_fighter_result_identity(uint32_t participant, uint32_t native);
uint32_t defjam_fighter_loading_identity(uint32_t native);
#endif
