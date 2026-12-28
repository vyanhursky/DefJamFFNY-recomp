#ifndef DJTT_CAMPAIGN_PROTOCOL_H
#define DJTT_CAMPAIGN_PROTOCOL_H
#include "djtt_story_capture.h"
#include "djtt_campaign_physical.h"
#include "djtt_native_session_owner.h"
#include <stdlib.h>
#include <string.h>
static inline int djtt_campaign_v2_enabled(void)
{
    const char *v=getenv("RECOMP_DJTT_CAMPAIGN_V2");
    const char *o=getenv("RECOMP_TEST_OBSERVATIONS");
    const char *d=getenv("RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR");
    return v && !strcmp(v,"1") && (djtt_native_session_combat() || (o && !strcmp(o,"1"))) && d && *d;
}
static inline int djtt_campaign_limb_enabled(void)
{
    const char *v=getenv("RECOMP_DJTT_CAMPAIGN_LIMBS");
    return djtt_campaign_v2_enabled() && v && !strcmp(v,"1");
}
static inline int djtt_campaign_mixed_enabled(void)
{
    const char *v=getenv("RECOMP_DJTT_MIXED_STORY");
    return djtt_campaign_limb_enabled() && v && !strcmp(v,"1");
}

static inline int djtt_campaign_either_scene_enabled(void)
{
    const char *v=getenv("RECOMP_DJTT_EITHER_SCENE");
    return djtt_campaign_mixed_enabled()&&v&&strcmp(v,"1")==0;
}

static inline int djtt_campaign_loss_scene_enabled(void)
{
    const char *v=getenv("RECOMP_DJTT_LOSS_SCENE");
    return djtt_campaign_either_scene_enabled()&&v&&strcmp(v,"1")==0;
}
static inline int djtt_campaign_ordinary_enabled(void)
{
    const char *v=getenv("RECOMP_DJTT_ORDINARY_EVENTS");
    return djtt_campaign_limb_enabled()&&v&&strcmp(v,"1")==0;
}
static inline int djtt_campaign_actor_enabled(void)
{
    const char *v=getenv("RECOMP_DJTT_CREW_ACTORS");
    return djtt_campaign_limb_enabled()&&v&&!strcmp(v,"1");
}
static inline int djtt_campaign_owned_plan(const DjttCampaignPlan *plan)
{
 return plan&&(plan->version==6||plan->version==7);
}
int djtt_campaign_owned_admit(const DjttCampaignPlan *,unsigned source,unsigned pin,unsigned profile,const char *token,uint32_t users);
int djtt_campaign_owned_admit_round(const DjttCampaignPlan *,unsigned stage,unsigned profile,const char *token,uint32_t users);
unsigned djtt_campaign_menu_opponent(const DjttCampaignPlan *plan);
int djtt_campaign_prepare_hidden_stock(uint32_t gd);
int djtt_campaign_mapped_active(void);
unsigned djtt_campaign_native_match_type(void);
int djtt_campaign_physical_claim(const DjttCampaignPlan *,DjttCampaignPhysical *);
int djtt_campaign_v2_peek(unsigned serial,DjttCampaignPlan *plan,char hash[65]);
/* Non-consuming readiness, including a recheck against the verified plan. */
int djtt_campaign_v2_ready(unsigned serial,DjttCampaignPlan *plan,char hash[65]);
int djtt_campaign_v2_start(DjttCampaignPlan *plan,unsigned current);
void djtt_campaign_v2_poll(unsigned current,int complete);
void djtt_campaign_v2_configure(const DjttCampaignPlan *plan,uint32_t game,uint32_t gd);
void djtt_campaign_v2_observe(uint32_t match,uint64_t step);
#endif
