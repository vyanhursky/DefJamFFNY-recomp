#ifndef DJTT_NATIVE_STORY_NEXT_H
#define DJTT_NATIVE_STORY_NEXT_H
#include "djtt_native_hub.h"
/* Separate format only; runtime admission must still verify the actual parent
 * win, original source scenes/selection, plan and native lifecycle ownership. */
typedef struct DjttNativeStoryNext {
 DjttNativeAutomatic binding;
 unsigned parent_event,event;
} DjttNativeStoryNext;
int djtt_native_story_next_parse(const char *data,size_t size,DjttNativeStoryNext *out);
int djtt_native_story_next_parent_win(const unsigned char *data,size_t size);
/* Separate first-hub boundary for the single70->75 pending-entry chain.
 * Caller must independently prove that exact source/physical chain; this
 * helper does not replace the legacy pending-first-result return contract. */
int djtt_native_story_next_first_return_compatible(const DjttNativeHub *before,
 const DjttNativeHub *after,unsigned entry_serial,unsigned active,unsigned returned);
#endif
