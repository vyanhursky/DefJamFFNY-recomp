/* Private diagnostic input only. No donor payloads are embedded or written. */
#include "djtt_pose_cache.h"
#include <stdio.h>
#include <stdlib.h>
#include <math.h>

float *djtt_pose_cache_load(const char *path, unsigned frames, uint64_t expected_fnv)
{
    if (!path || !*path || frames<2 || frames>4096) return NULL;
    const uint32_t endian=1;
    if (*(const unsigned char *)&endian!=1 || sizeof(float)!=4) return NULL;
    size_t count=(size_t)frames*94*12, bytes=count*sizeof(float);
    FILE *file=fopen(path,"rb");
    if (!file) return NULL;
    float *cache=(float *)malloc(bytes);
    int ok=cache && fread(cache,1,bytes,file)==bytes && fgetc(file)==EOF && !ferror(file);
    fclose(file);
    if (ok) {
        uint64_t hash=UINT64_C(0xcbf29ce484222325);
        const unsigned char *raw=(const unsigned char *)cache;
        for (size_t i=0;i<bytes;++i) hash=(hash^raw[i])*UINT64_C(0x100000001b3);
        ok=hash==expected_fnv;
        for (size_t i=0;ok && i<count;++i) if (!isfinite(cache[i])) ok=0;
        for (unsigned frame=0;ok && frame<frames;++frame)
            for (unsigned j=0;j<DJTT_POSE_MAPPED;++j) {
                const float *q=cache+((size_t)frame*94+djtt_pose_slots[j])*12+4;
                double norm=0;
                for (unsigned k=0;k<4;++k) norm+=(double)q[k]*q[k];
                if (norm<1e-16) ok=0;
            }
    }
    if (!ok) { free(cache);return NULL; }
    return cache;
}
void djtt_pose_cache_free(float *cache) { free(cache); }
