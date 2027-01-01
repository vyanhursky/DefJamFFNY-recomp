#ifndef DJTT_NATIVE_CAP_CONTEXT_H
#define DJTT_NATIVE_CAP_CONTEXT_H
#include <stdint.h>
/* Capture owned V4 profile data at Map confirmation or required Crib entry. */
int djtt_native_cap_context_matches(unsigned profile,unsigned source,unsigned pin,unsigned ordinal,const char *token,const char *request,const char *nonce,uint32_t users);
int djtt_native_cap_context_retained(unsigned profile,unsigned source,unsigned pin,unsigned ordinal,const char *token,const char *request,const char *nonce,uint32_t users);
int djtt_native_cap_context_capture(unsigned profile,unsigned source,unsigned pin,const char *token,uint32_t users,int required);
#endif
