#ifndef DJTT_NATIVE_CAP_CHAIN_H
#define DJTT_NATIVE_CAP_CHAIN_H
#include "djtt_native_hub.h"
typedef struct DjttNativeCapChain {
 DjttNativeAutomatic binding;
 unsigned parent_event,parent_stage,parent_count,event,stage,count,winner;
 char parent_lineup[65],lineup[65];
} DjttNativeCapChain;
int djtt_native_cap_chain_parse(const char *,size_t,DjttNativeCapChain *);
int djtt_native_cap_chain_owned(const DjttNativeCapChain *,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned,const char *);
int djtt_native_tournament_retry_parse(const char *,size_t,DjttNativeCapChain *);
int djtt_native_tournament_retry_owned(const DjttNativeCapChain *,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned,const char *);
int djtt_native_crew_transition_parse(const char *,size_t,DjttNativeCapChain *);
int djtt_native_crew_transition_owned(const DjttNativeCapChain *,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned,const char *);
/* Separate final-loss/recruitment retry; stored protocol10. */
int djtt_native_crew_loss_retry_parse(const char *s,size_t n,DjttNativeCapChain *out);
int djtt_native_crew_loss_retry_owned(const DjttNativeCapChain *next,unsigned entry,unsigned hub_version,unsigned active,unsigned returned,unsigned event,unsigned stage,unsigned count,unsigned protocol,const char *lineup);
int djtt_native_crew_retry_continue_owned(const DjttNativeCapChain *next,unsigned entry,unsigned hub_version,unsigned active,unsigned returned,unsigned event,unsigned stage,unsigned count,unsigned protocol,const char *lineup);
#endif
