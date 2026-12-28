#ifndef DJTT_NATIVE_SHOP_PROBE_H
#define DJTT_NATIVE_SHOP_PROBE_H
#include <stdint.h>
/* Passive shop capture and installed paid Gym admission. */
int djtt_native_shop_probe_gym_needs_save(unsigned profile,uint32_t users);
void djtt_native_shop_probe_gym_retired(void);
int djtt_native_shop_probe_in_gym(void);
int djtt_native_shop_probe_travel_allowed(unsigned destination);
int djtt_native_shop_probe_purchase_call(const char *text);
void djtt_native_shop_probe_purchase_denied(void);
int djtt_native_shop_probe_training_available(unsigned profile,uint32_t users);
int djtt_native_shop_probe_training_batch(const char *amounts,unsigned profile,uint32_t users);
int djtt_native_shop_probe_test_departure(void);
void djtt_native_shop_probe_note(const char *text);
void (*djtt_native_shop_probe_callback(uint32_t address))(void);
#endif
