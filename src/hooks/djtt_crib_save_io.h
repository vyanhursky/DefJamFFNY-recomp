#ifndef DJTT_CRIB_SAVE_IO_H
#define DJTT_CRIB_SAVE_IO_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

int djtt_crib_save_io_supported(void);

/* Observe the original synchronous write and close of one armed Crib profile. */
int djtt_crib_save_io_begin(const char *character);
int djtt_crib_save_io_completed(void);
void djtt_crib_save_io_end(void);
void (*djtt_crib_save_io_bridge(uint32_t guest_va))(void);

#ifdef __cplusplus
}
#endif
#endif
