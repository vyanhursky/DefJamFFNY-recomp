#ifndef DEFJAM_FIGHTER_PORTRAITS_H
#define DEFJAM_FIGHTER_PORTRAITS_H
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

void defjam_portraits_init(const char *data_root, const char *user_data);
void defjam_portrait_begin(uint32_t context, uint32_t descriptor);
void defjam_portrait_store(uint32_t edge, uint32_t indices, uint32_t palette);

#ifdef __cplusplus
}
#endif
#endif
