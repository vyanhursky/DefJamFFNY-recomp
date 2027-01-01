#ifndef DEFJAM_DJTT_DAMAGE_CAPTURE_H
#define DEFJAM_DJTT_DAMAGE_CAPTURE_H
#include <stdint.h>
void djtt_damage_capture(unsigned phase, uint32_t stack, long long step);
void djtt_damage_capture_current(unsigned phase);
#endif
