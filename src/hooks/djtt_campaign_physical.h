#ifndef DJTT_CAMPAIGN_PHYSICAL_H
#define DJTT_CAMPAIGN_PHYSICAL_H
#include <stddef.h>
#include <stdint.h>
/* Format only. The Campaign hub and venue provider must still authenticate
 * actual choice, capsule, epoch, resource manifest and loaded scene. */
typedef struct {
 unsigned profile,serial,source,authored,pin,frontend,mode,selection_kind,rule_policy;
 char token[65],capsule[65],key[32],manifest[65],selection[65],checkpoint[65],base_plan[65],sha256[65];
} DjttCampaignPhysical;
typedef struct {
 unsigned serial,event,opponent,venue,core,ratio,limbs[5],mode;
 char receipt[65],checkpoint[65],admission[65];
} DjttCampaignPhysicalPlan;
int djtt_campaign_physical_parse(const char *,size_t,DjttCampaignPhysical *);
int djtt_campaign_physical_plan_parse(const char *,size_t,DjttCampaignPhysicalPlan *);
int djtt_campaign_physical_plan_matches(const DjttCampaignPhysicalPlan *,const DjttCampaignPhysical *);
/* Pure first-gate ownership check, not a pack resolver or runtime arm.
 * Caller supplies the actual loaded capsule and observed source Map choice. */
typedef struct {
 unsigned enabled,hub_version,profile,active,returned,source,pin,entry,transport;
 char token[65],capsule[65];
} DjttCampaignPhysicalSource;
int djtt_campaign_physical_initial_source_owned(const DjttCampaignPhysicalPlan *,
 const DjttCampaignPhysical *,const DjttCampaignPhysicalSource *);
#endif
