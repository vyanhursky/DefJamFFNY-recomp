#include "djtt_damage_capture.h"
/* Synthetic stock matches have no campaign events or carry-over health. */
#include "djtt_campaign_protocol.h"
#include "djtt_pose_trace.h"
#include "djtt_combat_capture.h"
#include "djtt_story_health_carry.h"

void djtt_damage_capture_current(unsigned phase) { (void)phase; }
void djtt_pair_capture_step(void) {}
void djtt_combat_capture_reset(void) {}
void djtt_combat_capture_tick(void) {}
unsigned djtt_story_campaign_owned_capture_match(void) { return 0; }
void djtt_story_capture_result(uint32_t winners, uint32_t losers, uint32_t code, long long step) {}
void djtt_story_health_carry(uint32_t match, uint64_t step) {}
void djtt_campaign_v2_observe(uint32_t match, uint64_t step) {}
