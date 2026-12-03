#ifndef DEFJAM_PC_RESTART_MATCH_H
#define DEFJAM_PC_RESTART_MATCH_H

#include <stdint.h>

/* Run on the guest thread from the fight tick and native pause callbacks. */
void pc_restart_match_tick(uint32_t screen, uint32_t pause_offset);
void pc_restart_match_pause_button(uint32_t pause, uint32_t button);
uint32_t pc_restart_match_pause_text(uint32_t caller);
int pc_restart_match_pause_heading(uint32_t caller);

#endif
