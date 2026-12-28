#ifndef DJTT_NATIVE_SOURCE_COMPOUND_H
#define DJTT_NATIVE_SOURCE_COMPOUND_H
#include "djtt_native_compound_next.h"
/* Explicit DJNA6; old DJNA4 remains SE6/three-round only. */
typedef DjttNativeCompoundNext DjttNativeSourceCompound;
int djtt_native_source_compound_parse(const char *,size_t,DjttNativeSourceCompound *);
int djtt_native_source_compound_owned(const DjttNativeSourceCompound *,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned,const char *);
int djtt_native_source_compound_installed(const DjttNativeSourceCompound *,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned,const char *);
#endif
