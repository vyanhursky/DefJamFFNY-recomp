#ifndef DJTT_SAVE_WITNESS_H
#define DJTT_SAVE_WITNESS_H

#include "djtt_atomic_output.h"
#include <stdio.h>
#include <stdlib.h>

static inline int djtt_save_witness(const char *journal, const char *operation,
                                   const char *kind, const void *bytes, size_t size)
{
    const char *root=getenv("DEFJAM_DATA");
    char file[4096];
    int length=root?snprintf(file,sizeof file,"%s/campaigns/djtt/%s/witnesses/%s-%s",
                             root,journal,operation,kind):-1;
    return length>0&&(size_t)length<sizeof file&&djtt_atomic_output(file,bytes,size);
}

#endif
