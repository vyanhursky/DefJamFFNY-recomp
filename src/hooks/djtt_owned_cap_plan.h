#ifndef DJTT_OWNED_CAP_PLAN_H
#define DJTT_OWNED_CAP_PLAN_H
#include "djtt_story_capture.h"
#include <stddef.h>
/* A new init-only QA domain. No legacy plan meaning or struct layout changes. */
typedef struct DjttOwnedCapPlan {
 DjttCampaignPlan base;
 unsigned profile,mode,ordinal,source,pin,stats[7];
 char context[65],nonce[65];
} DjttOwnedCapPlan;
int djtt_owned_cap_plan_parse(const char *,size_t,DjttOwnedCapPlan *);
#endif
