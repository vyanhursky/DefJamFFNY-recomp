#ifndef DEFJAM_DJTT_POSE_CACHE_H
#define DEFJAM_DJTT_POSE_CACHE_H
#include <stdint.h>
/* Source-only adapter; no guest addresses or embedded game assets. */
#define DJTT_POSE_JOINTS 94
#define DJTT_POSE_COMPONENTS 12
#define DJTT_POSE_MAPPED 27
extern const unsigned djtt_pose_slots[DJTT_POSE_MAPPED];
/* cache: frames*94*12 floats. Atomic failure; preserves unmapped/padding bytes.
 * Caller owns extent/lifetime and must validate the cache profile before use. */
int djtt_pose_cache_sample(const float *cache, unsigned frames, float time,
                          float pose[DJTT_POSE_JOINTS][DJTT_POSE_COMPONENTS]);
/* Exact-length, finite float32 cache with a caller-pinned FNV identity.
 * FNV detects accidental mismatches; it is not an authentication scheme. */
float *djtt_pose_cache_load(const char *path, unsigned frames, uint64_t expected_fnv);
void djtt_pose_cache_free(float *cache);
#endif
