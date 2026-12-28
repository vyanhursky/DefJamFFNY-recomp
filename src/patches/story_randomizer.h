#ifndef DEFJAM_STORY_RANDOMIZER_H
#define DEFJAM_STORY_RANDOMIZER_H

#include <stdint.h>

void defjam_story_randomizer_before_call(const char *text);
void defjam_story_randomizer_after_call(const char *text);
uint32_t defjam_story_randomizer_preview(uint32_t crib, uint32_t database, uint32_t character);
uint32_t defjam_story_randomizer_loading_identity(uint32_t key);
void defjam_story_randomizer_ai_stats(uint32_t owner, uint32_t end_of_rows, uint32_t difficulty);
/* Replace only the match builder's stack-local participant words. The caller
 * restores them after native materialization and fighter mod setup finish. */
uint32_t defjam_story_randomizer_apply(uint32_t game_data, uint32_t module,
                                      uint32_t fighters, uint32_t cpu_mask, uint32_t variants,
                                      uint32_t original[4]);

#endif
