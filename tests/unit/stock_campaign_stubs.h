#pragma once
#include "djtt_campaign_protocol.h"
#include "fe_inject.h"
/* The stock fixture has no campaign. It must never issue a match plan. */
int djtt_story_campaign_start(DjttCampaignPlan *plan) { (void)plan; return 0; }
unsigned djtt_campaign_menu_opponent(const DjttCampaignPlan *plan) { abort(); }
int djtt_campaign_prepare_hidden_stock(uint32_t gd) { abort(); }
void djtt_campaign_v2_configure(const DjttCampaignPlan *plan,uint32_t game,uint32_t gd) { abort(); }
int fe_inject_command(const char *command) { abort(); }
void djtt_cap_partner_fixture(uint32_t gd) { (void)gd; }
void djtt_story_opening_rules(uint32_t game,uint32_t gd) { (void)game; (void)gd; }
