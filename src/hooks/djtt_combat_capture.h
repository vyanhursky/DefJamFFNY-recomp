#ifndef DEFJAM_DJTT_COMBAT_CAPTURE_H
#define DEFJAM_DJTT_COMBAT_CAPTURE_H
#include <stdint.h>
/* Private opt-in observations; output contains game bytes and must not ship. */
#define DJTT_COMBAT_BYTES (0x12E8+0x60+4*0x130)
#define DJTT_COMBAT_PAIR_BYTES (DJTT_COMBAT_BYTES+0x12E8)
typedef struct DjttCombatObservation {
    uint32_t header[16];
    unsigned char before[DJTT_COMBAT_PAIR_BYTES];
    uint32_t parent;
} DjttCombatObservation;
void djtt_combat_capture_reset(void);
void djtt_combat_capture_match(unsigned match);
void djtt_combat_capture_tick(void);
void djtt_combat_capture_finish(void);
int djtt_combat_capture_begin(DjttCombatObservation *o,uint32_t kind,
    uint32_t actor,uint32_t opponent,uint32_t descriptor,uint32_t caller,uint32_t argument);
void djtt_combat_capture_end(DjttCombatObservation *o,uint32_t result);
#endif
