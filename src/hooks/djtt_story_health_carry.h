#ifndef DJTT_STORY_HEALTH_CARRY_H
#define DJTT_STORY_HEALTH_CARRY_H
#include <stdint.h>
/* Opt-in SE1170 initialization experiment, not a per-frame health override. */
void djtt_story_health_carry(uint32_t match, uint64_t step);
#endif
