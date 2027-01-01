#ifndef DJTT_OWNED_RETURN_H
#define DJTT_OWNED_RETURN_H
#include <stddef.h>
#include <stdint.h>
#include "djtt_native_hub.h"
typedef struct DjttOwnedPublication {
 char bank[17],nonce[65],request[65],next[65],capsule[65],proof[65],native[65],commit[65],settlement[65];
 unsigned menu,profile,match;
} DjttOwnedPublication;
int djtt_owned_publication_parse(const char*,size_t,DjttOwnedPublication*);
/* Actual native results action only. False delegates to untouched stock UI. */
int djtt_owned_result_continue(void);
int djtt_owned_result_next_round(unsigned parent,unsigned profile,uint32_t users);
/* Hold before validation: pending I/O is a wait, never a rejected receipt. */
int djtt_owned_return_waiting_save(void);
int djtt_owned_return_predecessor(unsigned serial,const char *settlement);
int djtt_owned_return_validate(const DjttNativeHub*,const DjttNativeHub*,const DjttNativeReturn*,uint32_t);
int djtt_owned_return_retirement(const char *token,unsigned profile,unsigned menu,const char *nonce);
#endif
