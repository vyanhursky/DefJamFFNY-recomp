#ifndef DEFJAM_TEST_INPUT_AXES_H
#define DEFJAM_TEST_INPUT_AXES_H
#include <stdint.h>
/* Test input only: called after observations gating, immediately before the
 * original fighter input read. Writes only the selected pad's left axes. */
void defjam_test_input_axes(uint32_t actor,long long step,int in_match);
/* Optional release edges for the existing scripted button word. Legacy button
 * scripts keep their historical behavior unless explicitly enabled. */
void defjam_test_input_releases(unsigned slot,uint32_t buttons,long long step);
void defjam_test_input_releases_reset(void);
#endif
