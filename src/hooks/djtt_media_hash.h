#ifndef DJTT_MEDIA_HASH_H
#define DJTT_MEDIA_HASH_H
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif
void djtt_media_sha256(const void *data,size_t size,char out[65]);
#ifdef __cplusplus
}
#endif
#endif
