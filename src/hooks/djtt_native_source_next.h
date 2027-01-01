#ifndef DJTT_NATIVE_SOURCE_NEXT_H
#define DJTT_NATIVE_SOURCE_NEXT_H
#include "djtt_native_hub.h"
/* DJNA5 never changes the meaning of DJNA1..4. Source proof, actual capture,
 * typed plan and loaded native lifecycle remain mandatory outside this reader. */
typedef struct DjttNativeSourceNext {
 DjttNativeAutomatic binding;
 unsigned parent_event,event,winner;
} DjttNativeSourceNext;
int djtt_native_source_next_parse(const char *,size_t,DjttNativeSourceNext *);
int djtt_native_source_next_owned(const DjttNativeSourceNext *,unsigned,unsigned,unsigned,unsigned,unsigned);
int djtt_native_source_next_outcome(const unsigned char *,size_t,unsigned);
#endif
