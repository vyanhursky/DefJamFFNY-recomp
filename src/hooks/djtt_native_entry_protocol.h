#ifndef DJTT_NATIVE_ENTRY_PROTOCOL_H
#define DJTT_NATIVE_ENTRY_PROTOCOL_H
#include <string.h>
#include <limits.h>

typedef enum { DJCE_NONE, DJCE_OPEN, DJCE_FFNY, DJCE_DJTT, DJCE_BACK, DJCE_NEW, DJCE_CONTINUE } DjttEntryAction;
typedef enum { DJCE_IDLE, DJCE_PICKER, DJCE_TAKEOVER, DJCE_PENDING, DJCE_STOCK } DjttEntryPhase;
typedef struct { unsigned serial; DjttEntryPhase phase; } DjttEntryState;

static inline DjttEntryAction djtt_entry_parse(const char *text)
{
 static const char *calls[]={"", "Campaign.Entry(open)", "Campaign.Entry(ffny)", "Campaign.Entry(djtt)", "Campaign.Entry(back)", "Campaign.Entry(new)", "Campaign.Entry(continue)"};
 if(!text)return DJCE_NONE;
 for(unsigned i=1;i<sizeof calls/sizeof calls[0];++i)if(!strcmp(text,calls[i]))return (DjttEntryAction)i;
 return DJCE_NONE;
}
static inline int djtt_entry_apply(DjttEntryState *state,DjttEntryAction action)
{
 if(!state)return 0;
 switch(action){
 case DJCE_OPEN:if(state->phase!=DJCE_IDLE||state->serial==UINT_MAX)return 0;++state->serial;state->phase=DJCE_PICKER;return 1;
 case DJCE_FFNY:if(state->phase!=DJCE_PICKER)return 0;state->phase=DJCE_STOCK;return 1;
 case DJCE_DJTT:if(state->phase!=DJCE_PICKER)return 0;state->phase=DJCE_TAKEOVER;return 1;
 case DJCE_BACK:if(state->phase==DJCE_PICKER)state->phase=DJCE_IDLE;else if(state->phase==DJCE_TAKEOVER)state->phase=DJCE_PICKER;else return 0;return 1;
 case DJCE_NEW:case DJCE_CONTINUE:if(state->phase!=DJCE_TAKEOVER)return 0;state->phase=DJCE_PENDING;return 1;
 default:return 0;
 }
}
#endif
