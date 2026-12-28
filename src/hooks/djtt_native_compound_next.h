#ifndef DJTT_NATIVE_COMPOUND_NEXT_H
#define DJTT_NATIVE_COMPOUND_NEXT_H
#include "djtt_native_hub.h"
typedef struct DjttNativeCompoundNext {
 DjttNativeAutomatic binding;
 unsigned event,stage,next_stage,stage_count;
 char lineup[65];
} DjttNativeCompoundNext;
int djtt_native_compound_next_parse(const char *,size_t,DjttNativeCompoundNext *);
int djtt_native_compound_next_owned(const DjttNativeCompoundNext *,unsigned,unsigned,unsigned,unsigned,unsigned,const char *);
#endif
