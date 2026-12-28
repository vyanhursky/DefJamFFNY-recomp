#ifndef DJTT_DAMAGE_SERVICE_H
#define DJTT_DAMAGE_SERVICE_H
#include <stdint.h>
/* Versioned research ABI. No host or donor pointers cross this boundary. */
#define DJTT_DAMAGE_SERVICE_ABI 0x00010001u
typedef struct {
    float health[8], limbs[5];
    int32_t ratings[17];
    uint32_t boost;
} djtt_damage_input;
typedef struct {
    float damage, health, capacity, limbs[5];
    uint32_t flags_c8, flags_ca, blocks;
} djtt_damage_output;
void djtt_damage_native_probe(uint32_t source, uint32_t target);
#endif
