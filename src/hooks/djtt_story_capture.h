#ifndef DEFJAM_DJTT_STORY_CAPTURE_H
#define DEFJAM_DJTT_STORY_CAPTURE_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

typedef struct DjttCampaignPlan {
    unsigned match, opponent, venue;
    unsigned event, opponent_core, health_ratio;
    unsigned version, limbs[5];
    char receipt[65], checkpoint[65];
    unsigned player,player_core,donor_roster,health_slot,donor_capacity,endurance;
    char player_model[32];
    unsigned physical_mode;
    char physical_admission[65];
} DjttCampaignPlan;
/* Opt-in bounded in-process pilot. A verified external checkpoint releases the
 * next menu-input anchor; this service never writes combat/campaign state. */
int djtt_story_campaign_start(DjttCampaignPlan *plan);
void djtt_story_campaign_poll(void);
unsigned djtt_story_campaign_match_number(void);
/* Only the admitted native Map launch can arm the original StartGame call. */
int djtt_story_campaign_arm_owned_launch(unsigned match,const char *plan_hash);
int djtt_story_campaign_finish_owned_launch(void);
unsigned djtt_story_campaign_owned_capture_match(void);
void djtt_story_campaign_retire_owned_capture(unsigned match);
/* Read-only completion gate for a native frontend return, not a result injector. */
int djtt_story_campaign_complete(unsigned match);

/* Read-only private evidence at the original result-recorder entry. Off unless
 * the installed match transport or an explicit QA capture is enabled. */
void djtt_story_capture_result(uint32_t winners, uint32_t losers, uint32_t code,
                               long long step);
void djtt_story_capture_summary(const char *call);
#ifdef __cplusplus
}
#endif
#endif
