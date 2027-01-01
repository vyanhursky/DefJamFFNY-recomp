/* Versioned external event plans. Menu release is cross-thread notification
 * only. Configuration/observations run on the guest thread, never rendering. */
#include "host.h"
#include "recomp/gen/recomp_types.h"
#include "djtt_campaign_protocol.h"
#include "djtt_native_hub.h"
#include "djtt_media_hash.h"
#include "djtt_owned_cap_plan.h"
#include "djtt_native_cap_context.h"
#include "djtt_native_session_owner.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define ACTOR 0x3B92E0u
#define STRIDE 0x12E8u
static volatile LONG ready;
static DjttCampaignPlan pending,active;
static DjttOwnedCapPlan active_owned,admitted_owned;
static unsigned compound_origin_source,compound_origin_pin,admitted_owned_stage;
static int admitted_owned_valid;
static int failed,configured,observed;
extern void xbox_NoteAnchorEvent(const char *text);

static int refuse(const char *reason)
{
    failed=1;fprintf(stderr,"[DJTT-PLAN-REFUSE] %s\n",reason);return -1;
}
static int hex_digest(const char *p)
{
    if(strlen(p)!=64)return 0;
    for(unsigned i=0;i<64;++i)if(!((p[i]>='0'&&p[i]<='9')||(p[i]>='a'&&p[i]<='f')))return 0;
    return 1;
}
static int full_campaign_enabled(void)
{
    const char *v=getenv("RECOMP_DJTT_FULL_CAMPAIGN");
    return v&&!strcmp(v,"1")&&djtt_campaign_v2_enabled()&&djtt_campaign_limb_enabled();
}
static int full_campaign_arena(unsigned venue)
{
    return venue==1||venue==6||venue==8||venue==17;
}
static int crew_identity(const DjttCampaignPlan *p)
{
    static const struct { unsigned roster,front,core,endurance;const char *model; } rows[]={
        {27,0,62,5,"V2IP_003A"},{46,76,63,9,"V2IP_001A"},{57,71,64,5,"V2IP_002A"},
        {21,17,16,8,"V2IP_106A"},{13,20,34,5,"V2IP_121A"},{18,11,37,5,"V2IP_127A"},
        {52,12,19,9,"V2IP_125A"},{54,6,70,7,"V2IP_018A"},{55,32,28,7,"V2IP_130A"},
        {58,9,61,6,"V2IP_011A"},{63,7,22,9,"V2IP_112A"}};
    if(!djtt_campaign_actor_enabled()||p->event!=640||p->opponent!=61||p->opponent_core!=67||p->venue!=6||
       p->health_slot<1||p->health_slot>15)return 0;
    float capacity;memcpy(&capacity,&p->donor_capacity,4);
    if(!isfinite(capacity)||capacity<176||capacity>512)return 0;
    for(unsigned i=0;i<sizeof rows/sizeof rows[0];++i)
        if(p->donor_roster==rows[i].roster)return p->player==rows[i].front&&p->player_core==rows[i].core&&
            p->endurance==rows[i].endurance&&!strcmp(p->player_model,rows[i].model);
    return 0;
}

static int physical_enabled(void)
{
 const char *v=getenv("RECOMP_DJTT_CAMPAIGN_PHYSICAL");
 return full_campaign_enabled()&&v&&!strcmp(v,"1");
}
int djtt_campaign_physical_claim(const DjttCampaignPlan *p,DjttCampaignPhysical *a)
{
 if(!physical_enabled()||!p||!a||p->version!=5||p->match!=1||p->event!=801||p->venue!=34||p->physical_mode!=5)return 0;
 char path[2048],raw[1024];int n=snprintf(path,sizeof path,"%s/admission-%04u.txt",getenv("RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR"),p->match);
 if(n<1||(size_t)n>=sizeof path)return 0;FILE *f=fopen(path,"rb");if(!f)return 0;
 size_t size=fread(raw,1,sizeof raw,f);int bad=ferror(f)||!feof(f);fclose(f);
 if(bad||!djtt_campaign_physical_parse(raw,size,a))return 0;
 DjttCampaignPhysicalPlan v={0};v.serial=p->match;v.event=p->event;v.opponent=p->opponent;v.venue=p->venue;v.core=p->opponent_core;v.ratio=p->health_ratio;v.mode=p->physical_mode;
 memcpy(v.limbs,p->limbs,sizeof v.limbs);memcpy(v.receipt,p->receipt,65);memcpy(v.checkpoint,p->checkpoint,65);memcpy(v.admission,p->physical_admission,65);
 return djtt_campaign_physical_plan_matches(&v,a);
}

/* Init-only gate while the production result/save bridge is qualified. */
static int owned_enabled(void)
{
 const char*v=getenv("RECOMP_DJTT_OWNED_CAP_INIT");return full_campaign_enabled()&&djtt_native_session_owned()&&v&&!strcmp(v,"1");
}
static int owned_read(unsigned serial,DjttOwnedCapPlan *p)
{
 if(!owned_enabled()||(!djtt_native_session_combat()&&serial!=1))return 0;
 char path[2048],raw[768];int n=snprintf(path,sizeof path,"%s/plan-%04u.txt",getenv("RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR"),serial);
 if(n<1||(size_t)n>=sizeof path)return 0;FILE*f=fopen(path,"rb");if(!f)return 0;
 size_t size=fread(raw,1,sizeof raw,f);int bad=ferror(f)||!feof(f);fclose(f);
 return !bad&&djtt_owned_cap_plan_parse(raw,size,p)&&p->base.match==serial&&
        (p->base.version==6||djtt_native_session_combat());
}
static int owned_santos_stage(const DjttCampaignPlan *plan,unsigned stage)
{
 return plan->venue==8&&plan->opponent_core==72&&
        ((plan->event==16&&stage==0)||(plan->event==7&&stage==2));
}
int djtt_campaign_owned_admit(const DjttCampaignPlan *base,unsigned source,unsigned pin,unsigned profile,const char *token,uint32_t users)
{
 if(!base||base->match!=active.match+1||(active.match&&!djtt_native_session_combat()))return 0;
 admitted_owned_valid=0;
 DjttOwnedCapPlan p;if(!djtt_campaign_owned_plan(base)||!owned_read(base->match,&p)||memcmp(&p.base,base,sizeof *base)||
 p.source!=source||p.pin!=pin||p.profile!=profile||
 (base->version==7&&base->opponent==41&&!owned_santos_stage(base,0))||
 !djtt_native_cap_context_matches(profile,source,pin,p.ordinal,token,p.context,p.nonce,users))return 0;
 compound_origin_source=source;compound_origin_pin=pin;
 admitted_owned=p;admitted_owned_stage=0;admitted_owned_valid=1;return 1;
}
int djtt_campaign_owned_admit_round(const DjttCampaignPlan *base,unsigned stage,unsigned profile,const char *token,uint32_t users)
{
 if(!base||!djtt_native_session_compound()||active.version!=7||base->version!=7||
    base->match!=active.match+1||base->event!=active.event||stage<1||stage>2||
    !admitted_owned_valid||memcmp(&active,&admitted_owned.base,sizeof active)||stage!=admitted_owned_stage+1||
    (base->opponent==41&&!owned_santos_stage(base,stage)))return 0;
 DjttOwnedCapPlan p;
 if(!owned_read(base->match,&p)||memcmp(&p.base,base,sizeof *base)||p.profile!=profile||
    p.profile!=active_owned.profile||p.ordinal!=active_owned.ordinal||
    p.base.player_core!=active_owned.base.player_core||memcmp(p.stats,active_owned.stats,sizeof p.stats)||
    strcmp(p.nonce,active_owned.nonce)||strcmp(p.context,active_owned.context)||
    !djtt_native_cap_context_retained(profile,compound_origin_source,compound_origin_pin,p.ordinal,token,p.context,p.nonce,users))return 0;
 // The original Map capture still owns this unchanged character. Its admitted
 // source/pin are the first round's, even when the following round moves venue.
 admitted_owned=p;admitted_owned_stage=stage;admitted_owned_valid=1;return 1;
}
static int read_plan(unsigned serial,DjttCampaignPlan *p,char hash[65])
{
    char path[2048],data[768],canonical[512],extra[2];
    memset(p,0,sizeof *p);p->player=99;p->player_core=97;
    int n=snprintf(path,sizeof path,"%s/plan-%04u.txt",getenv("RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR"),serial);
    if(n<0||(size_t)n>=sizeof path)return 0;
    FILE *f=fopen(path,"rb");if(!f)return 0;
    size_t size=fread(data,1,sizeof data-1,f);int bad=ferror(f)||!feof(f);fclose(f);data[size]=0;
    if(bad)return 0;
    if(size>=6&&(!memcmp(data,"DJCG6\n",6)||!memcmp(data,"DJCG7\n",6))){
        DjttOwnedCapPlan owned;if(!owned_enabled()||!djtt_owned_cap_plan_parse(data,size,&owned)||owned.base.match!=serial||(owned.base.version==7&&!djtt_native_session_combat()))return 0;
        *p=owned.base;if(hash)djtt_media_sha256(data,size,hash);return 1;
    }
    if(size>=511)return 0;
    if(size>=6&&!memcmp(data,"DJCG5\n",6)){
        DjttCampaignPhysicalPlan v;DjttCampaignPhysical claim;
        if(!physical_enabled()||!djtt_campaign_physical_plan_parse(data,size,&v))return 0;
        p->version=5;p->match=v.serial;p->event=v.event;p->opponent=v.opponent;p->venue=v.venue;p->opponent_core=v.core;p->health_ratio=v.ratio;
        memcpy(p->limbs,v.limbs,sizeof p->limbs);memcpy(p->receipt,v.receipt,65);memcpy(p->checkpoint,v.checkpoint,65);
        p->physical_mode=v.mode;memcpy(p->physical_admission,v.admission,65);
        if(!djtt_campaign_physical_claim(p,&claim))return 0;
        if(hash)djtt_media_sha256(data,size,hash);return 1;
    }
    p->version=djtt_campaign_limb_enabled()?3:2;
    if(size>=6&&!memcmp(data,"DJCG4\n",6)&&djtt_campaign_actor_enabled())p->version=4;
    int count;
    if(p->version==4)count=sscanf(data,"DJCG4 %u %u %u %u %u %u %u %u %u %x %u %31s %x %x %x %x %x %x %64s %64s %1s",
        &p->match,&p->event,&p->opponent,&p->venue,&p->opponent_core,
        &p->player,&p->player_core,&p->donor_roster,&p->health_slot,&p->donor_capacity,&p->endurance,p->player_model,
        &p->health_ratio,&p->limbs[0],&p->limbs[1],&p->limbs[2],&p->limbs[3],&p->limbs[4],p->receipt,p->checkpoint,extra);
    else if(p->version==3)count=sscanf(data,"DJCG3 %u %u %u %u %u %x %x %x %x %x %x %64s %64s %1s",
        &p->match,&p->event,&p->opponent,&p->venue,&p->opponent_core,&p->health_ratio,
        &p->limbs[0],&p->limbs[1],&p->limbs[2],&p->limbs[3],&p->limbs[4],p->receipt,p->checkpoint,extra);
    else {
        count=sscanf(data,"DJCG2 %u %u %u %u %u %x %64s %64s %1s",
            &p->match,&p->event,&p->opponent,&p->venue,&p->opponent_core,&p->health_ratio,p->receipt,p->checkpoint,extra);
        for(unsigned i=0;i<5;++i)p->limbs[i]=0x42480000u;
    }
    if(count!=(p->version==4?20:p->version==3?13:8)||p->match!=serial||serial<1||serial>100||p->event>=1270||p->opponent>=157||p->opponent==99
        ||p->venue>31||p->opponent_core>=191||!hex_digest(p->receipt)||!hex_digest(p->checkpoint))return 0;
    if(p->version==4&&!crew_identity(p))return 0;
    if(full_campaign_enabled()&&(p->version!=3&&p->version!=4||!full_campaign_arena(p->venue)))return 0;
    float ratio;memcpy(&ratio,&p->health_ratio,4);
    if(!isfinite(ratio)||ratio<=0||ratio>1)return 0;
    for(unsigned i=0;i<5;++i){float v;memcpy(&v,&p->limbs[i],4);if(!isfinite(v)||v<25||v>50)return 0;}
    if(serial==1&&strspn(p->receipt,"0")!=64)return 0;
    if(serial>1&&strspn(p->receipt,"0")==64)return 0;
    if(p->version==4)n=snprintf(canonical,sizeof canonical,"DJCG4\n%u\n%u %u %u %u\n%u %u %u %u %08x %u %s\n%08x\n%08x %08x %08x %08x %08x\n%s\n%s\n",
        p->match,p->event,p->opponent,p->venue,p->opponent_core,
        p->player,p->player_core,p->donor_roster,p->health_slot,p->donor_capacity,p->endurance,p->player_model,
        p->health_ratio,p->limbs[0],p->limbs[1],p->limbs[2],p->limbs[3],p->limbs[4],p->receipt,p->checkpoint);
    else if(p->version==3)n=snprintf(canonical,sizeof canonical,"DJCG3\n%u\n%u %u %u %u\n%08x\n%08x %08x %08x %08x %08x\n%s\n%s\n",
        p->match,p->event,p->opponent,p->venue,p->opponent_core,p->health_ratio,
        p->limbs[0],p->limbs[1],p->limbs[2],p->limbs[3],p->limbs[4],p->receipt,p->checkpoint);
    else n=snprintf(canonical,sizeof canonical,"DJCG2\n%u\n%u %u %u %u\n%08x\n%s\n%s\n",
            p->match,p->event,p->opponent,p->venue,p->opponent_core,p->health_ratio,p->receipt,p->checkpoint);
    if(n<=0||(size_t)n!=size||memcmp(data,canonical,size))return 0;
    if(hash)djtt_media_sha256(data,size,hash);
    return 1;
}
int djtt_campaign_v2_peek(unsigned serial,DjttCampaignPlan *plan,char hash[65])
{
    return djtt_campaign_v2_enabled()&&!failed&&serial>=1&&serial<=100&&read_plan(serial,plan,hash);
}
int djtt_campaign_v2_ready(unsigned serial,DjttCampaignPlan *plan,char hash[65])
{
    if(!djtt_campaign_v2_enabled()||failed||serial<1||serial>100||active.match!=serial-1)return 0;
    if(serial==1)return read_plan(serial,plan,hash);
    if(InterlockedCompareExchange(&ready,0,0)!=(LONG)(2*(serial-1)+1)||pending.match!=serial)return 0;
    DjttCampaignPlan checked;
    if(!read_plan(serial,&checked,hash)||memcmp(&checked,&pending,sizeof checked))return 0;
    *plan=checked;return 1;
}
int djtt_campaign_mapped_active(void)
{
    return djtt_campaign_limb_enabled() && !failed && configured && observed && (active.version==3||active.version==4||active.version==5||djtt_campaign_owned_plan(&active));
}
int djtt_campaign_v2_start(DjttCampaignPlan *plan,unsigned current)
{
    if(failed||current>=100)return refuse("event plan limit or previous refusal");
    if(current==0) {
        if(!read_plan(1,&pending,NULL))return refuse("missing or invalid initial event plan");
    } else if(InterlockedCompareExchange(&ready,0,0)!=(LONG)(2*current+1))return refuse("next event has not been verified");
    if(pending.match!=current+1)return refuse("event serial differs");
    if(djtt_campaign_owned_plan(&pending)&&(!admitted_owned_valid||!owned_read(pending.match,&active_owned)||memcmp(&active_owned,&admitted_owned,sizeof active_owned)||memcmp(&active_owned.base,&pending,sizeof pending)))return refuse("owned CAP initial plan changed before start");
    *plan=active=pending;configured=observed=0;InterlockedExchange(&ready,(LONG)(2*(current+1)));
    return 1;
}
void djtt_campaign_v2_poll(unsigned current,int complete)
{
    if(!djtt_campaign_v2_enabled()||failed||!current||current>=100||!complete
        ||InterlockedCompareExchange(&ready,0,0)!=(LONG)(2*current))return;
    DjttCampaignPlan next={0};if(!read_plan(current+1,&next,NULL))return;
    pending=next;
    /* Generation-tagged ready state rejects a render poll carrying the old
     * match's completion flags while the guest is starting the next match. */
    if(InterlockedCompareExchange(&ready,(LONG)(2*current+1),(LONG)(2*current))!=(LONG)(2*current))return;
    char anchor[64];snprintf(anchor,sizeof anchor,"djtt.campaign.ready(%u)",current);
    fprintf(stderr,"[DJTT-PLAN] verified next event=%u serial=%u checkpoint=%s\n",next.event,next.match,next.checkpoint);
    xbox_NoteAnchorEvent(anchor);
}
static int span(uint32_t p,unsigned size)
{
    return (p>=0x10000u&&p<0x08000000u&&size<=0x08000000u-p)
        ||(p>=0x80000000u&&p<0x88000000u&&size<=0x88000000u-p);
}
static int model_matches(uint32_t pointer,const char *expected)
{
    size_t size=strlen(expected)+1;
    if(!span(pointer,(uint32_t)size))return 0;
    for(size_t i=0;i<size;++i)if(MEM8(pointer+(uint32_t)i)!=(unsigned char)expected[i])return 0;
    return 1;
}
/* Some stock identities have no Battle-menu record. Original Trick setup
 * supplies a normal stock CPU slot, then the complete source-pinned Santos
 * identity replaces it before actor/resource initialization. The strings use
 * a dedicated guest-heap block; no live XML/string table is overwritten.
 * No stock combat data is changed and legacy starts never take this path. */
extern uint32_t xbox_HeapAlloc(uint32_t size,uint32_t alignment);
static struct { unsigned front,core;const char *text;uint32_t strings; } hidden_stock[]={
    {41,72,"V2IP_204A\0V2SD_2EA\0Santos (KIC)\0",0},
    {52,11,"V2IP_308A\0V2SD_2EA\0O.E (STF)\0",0},
    {78,41,"V2IP_102A\0V2SD_1\0\0\0Eric Sermon (WRE)\0",0},
    {40,69,"V2IP_305A\0V2SD_2EA\0Teck (KIC)\0",0}
};
static int hidden_index(const DjttCampaignPlan *plan)
{
    if(!full_campaign_enabled()||!plan)return -1;
    int installed=plan->version==7;
    if(installed? !djtt_native_session_combat() : (plan->version!=3&&plan->version!=5))return -1;
    for(unsigned i=0;i<sizeof hidden_stock/sizeof hidden_stock[0];++i){
        if(installed&&i==0){
            if(!admitted_owned_valid||memcmp(plan,&admitted_owned.base,sizeof *plan)||
               !owned_santos_stage(plan,admitted_owned_stage))continue;
        }
        if(plan->opponent==hidden_stock[i].front&&plan->opponent_core==hidden_stock[i].core)return (int)i;
    }
    return -1;
}
unsigned djtt_campaign_menu_opponent(const DjttCampaignPlan *plan)
{
    return hidden_index(plan)>=0?3u:plan?plan->opponent:0u;
}
int djtt_campaign_prepare_hidden_stock(uint32_t gd)
{
    int index=hidden_index(&active);
    if(failed||index<0)return 0;
    if(span(gd,0x1AD4))fprintf(stderr,"[DJTT-HIDDEN-STOCK-LOOKUP] front=%u,%u cores=%u,%u cpu=%u model=%08X\n",
        MEM8(gd+0x1AAA),MEM8(gd+0x1AAF),MEM32(gd+0x168),MEM32(gd+0x16C),MEM32(gd+0x17C),MEM32(gd+0x20C));
    unsigned player_core=active.version==7?active.player_core+1:98;
    if(!span(gd,0x1AD4)||MEM8(gd+0x1AAA)!=99||MEM8(gd+0x1AAF)!=3||MEM32(gd+0x168)!=player_core||
       (active.version==7&&(MEM8(gd+0x1E8)!=1||MEM8(gd+0x1ABD)!=active_owned.profile))||
       MEM32(gd+0x16C)!=74||MEM32(gd+0x17C)!=1||MEM8(gd+0x1E9)!=0||!model_matches(MEM32(gd+0x20C),"V2IP_013A"))
        return refuse("hidden stock lookup fixture differs");
    /* Exact stock XML declarations. Entries share Trick's sex/body size.
     * Each identity retains its own guest block across later fight loads. */
    const char *text=hidden_stock[index].text;
    size_t bytes=19+strlen(text+19)+1;
    if(bytes>48)return refuse("hidden stock metadata exceeds bound");
    uint32_t strings=hidden_stock[index].strings;
    if(!strings) {
        strings=xbox_HeapAlloc(48,16);
        if(!strings||!span(strings,48))return refuse("hidden stock guest metadata allocation failed");
        for(unsigned i=0;i<48;++i)MEM8(strings+i)=i<bytes?(unsigned char)text[i]:0;
        hidden_stock[index].strings=strings;
    }
    for(unsigned i=0;i<48;++i)if(MEM8(strings+i)!=(i<bytes?(unsigned char)text[i]:0))
        return refuse("hidden stock guest metadata changed");
    MEM8(gd+0x1AAF)=(uint8_t)hidden_stock[index].front;
    MEM32(gd+0x16C)=hidden_stock[index].core+1;MEM32(gd+0x18C)=hidden_stock[index].core+1;
    MEM32(gd+0x20C)=strings;MEM32(gd+0x22C)=strings+10;MEM32(gd+0x21C)=strings+19;
    fprintf(stderr,"[DJTT-HIDDEN-STOCK] frontend=%u core_id=%u model=%s guest_metadata=%08X bytes=48; before actor/resource initialization\n",
        hidden_stock[index].front,hidden_stock[index].core+1,text,strings);
    return 1;
}

static int expanded_story_enabled(void)
{
    const char *v=getenv("RECOMP_DJTT_EXPANDED_STORY");return v&&!strcmp(v,"1");
}
unsigned djtt_campaign_native_match_type(void)
{
    if(djtt_campaign_owned_plan(&active)&&!failed&&owned_enabled())return active_owned.mode;
    if(physical_enabled()&&!failed&&active.version==5)return active.physical_mode;
    if(full_campaign_enabled()&&!failed&&(active.version==3||active.version==4)) {
        switch(active.venue) {
            case 1:return 2u;case 6:return 21u;case 8:return 5u;case 17:return 19u;
            default:return 0u;
        }
    }
    if(djtt_campaign_actor_enabled()&&!failed&&active.event==640&&active.venue==6&&
       (active.version==3||active.version==4))return 21u;
    if(expanded_story_enabled()&&!failed&&active.version==3&&active.venue==6
        &&(active.event==635||active.event==172))return 21u;
    /* Measured Gun Hill menu setup, source-pinned Dan G registration only. */
    if(djtt_campaign_ordinary_enabled()&&!failed&&active.version==3&&active.event==1044
        &&active.venue==17&&active.opponent==19&&active.opponent_core==56)return 19u;
    /* Foundation's original menu selects mode2. Keep this admission scoped
     * to the typed Trick event; other venue1 plans retain the legacy gate. */
    if(djtt_campaign_loss_scene_enabled()&&!failed&&active.version==3&&active.event==26
        &&active.venue==1&&active.opponent==3&&active.opponent_core==73)return 2u;
    /* The original menu selects cage mode21 for Terrordome. Admit that
     * actual setup only for the registered mapped mandatory encounters. */
    return djtt_campaign_limb_enabled() && !failed && active.version==3 && active.venue==6 &&
        (active.event==70 || active.event==75 || active.event==148) ? 21u : 5u;
}
void djtt_campaign_v2_configure(const DjttCampaignPlan *plan,uint32_t game,uint32_t gd)
{
    if(!djtt_campaign_v2_enabled()||failed)return;
    if(plan&&djtt_campaign_owned_plan(plan)){
        if(configured||!owned_enabled()||memcmp(plan,&active_owned.base,sizeof *plan)||!span(gd,0x1ad4)||
           MEM8(gd+0x1e8)!=1||MEM8(gd+0x1abd)!=active_owned.profile||MEM8(gd+0x2ac)!=1){refuse("owned CAP original profile/stat routing differs");return;}
        for(unsigned i=0;i<7;++i)if(MEM32(gd+0x2b0+4*i)!=active_owned.stats[i]){refuse("owned CAP original stat conversion differs");return;}
    }
    if(plan&&plan->version==7&&plan->venue>=34&&plan->venue<=38&&
       !djtt_native_hub_physical_apply(plan->match,gd,NULL)){refuse("installed venue setup differs from its verified pack");return;}
    if(plan&&plan->version==5){
        if(configured||plan->match!=active.match||memcmp(plan,&active,sizeof active)||!span(game,0xca8)||!span(gd,0x1ad4)||
           MEM32(game+0xca4)!=34||MEM8(gd+0x1aaa)!=99||MEM8(gd+0x1aaf)!=plan->opponent||
           MEM32(gd+0x168)!=98||MEM32(gd+0x16c)!=plan->opponent_core+1||MEM32(gd+0x178)!=0||MEM32(gd+0x17c)!=1||
           !djtt_native_hub_physical_apply(plan->match,gd,plan->physical_admission)){
            refuse("physical setup lacks its one authenticated source/pack admission");return;
        }
    }
    fprintf(stderr,"[DJTT-PLAN-POINTERS] game=%08X gd=%08X\n",game,gd);
    if(span(game,0xCA8)&&span(gd,0x1AD4))
        fprintf(stderr,"[DJTT-PLAN-SETUP-READ] game=%08X gd=%08X venue=%u mode=%u front=%u,%u cores=%u,%u controls=%u,%u enable=%u ratio=%08X\n",
            game,gd,MEM32(game+0xCA4),MEM32(gd+0x160),MEM8(gd+0x1AAA),MEM8(gd+0x1AAF),
            MEM32(gd+0x168),MEM32(gd+0x16C),MEM32(gd+0x178),MEM32(gd+0x17C),MEM8(gd+0x320),MEM32(gd+0x324));
    if(span(gd,0x1AD4)) {
        uint32_t pointer=MEM32(gd+0x20C);
        char model[32]={0};
        if(span(pointer,sizeof model))
            for(unsigned i=0;i<sizeof model-1;++i) {
                model[i]=(char)MEM8(pointer+i);
                if(!model[i])break;
                if((unsigned char)model[i]<32||(unsigned char)model[i]>126){model[0]=0;break;}
            }
        fprintf(stderr,"[DJTT-PLAN-MODEL] opponent=%u core_id=%u outfit_id=%u model=%s\n",
            MEM8(gd+0x1AAF),MEM32(gd+0x16C),MEM32(gd+0x18C),model);
    }
    if(!plan||plan->match!=active.match||!span(game,0xCA8)||!span(gd,0x1AD4)
        ||MEM32(game+0xCA4)!=plan->venue||MEM32(gd+0x160)!=djtt_campaign_native_match_type()
        ||MEM8(gd+0x1AAA)!=plan->player||MEM8(gd+0x1AAF)!=plan->opponent
        ||MEM32(gd+0x168)!=plan->player_core+1||MEM32(gd+0x16C)!=plan->opponent_core+1
        ||MEM32(gd+0x178)!=0||MEM32(gd+0x17C)!=1||MEM8(gd+0x320)>1
        ||(plan->version==4&&(!crew_identity(plan)||MEM8(gd+0x1E8)!=0||MEM8(gd+0x2AC)!=0||
            !model_matches(MEM32(gd+0x208),plan->player_model)))
        ||(!full_campaign_enabled()&&((plan->event==640&&(!djtt_campaign_actor_enabled()||plan->venue!=6||plan->opponent!=61||plan->opponent_core!=67||
            !model_matches(MEM32(gd+0x20C),"V2IP_202A")))
        ||((plan->event==635||plan->event==172)&&(!expanded_story_enabled()||plan->version!=3||plan->venue!=6
            ||(plan->event==172&&(plan->opponent!=55||plan->opponent_core!=9))
            ||(plan->event==635&&!((plan->opponent==32&&plan->opponent_core==28)
                ||(plan->opponent==20&&plan->opponent_core==34)||(plan->opponent==17&&plan->opponent_core==16)))))
        ||(plan->event==1044&&(!djtt_campaign_ordinary_enabled()||plan->version!=3
            ||plan->venue!=17||plan->opponent!=19||plan->opponent_core!=56
            ||!model_matches(MEM32(gd+0x20C),"V2IP_004A")))
        ||(plan->event==11&&(!djtt_campaign_mixed_enabled()||plan->version!=3||plan->venue!=8))
        ||(plan->event==16&&(!djtt_campaign_either_scene_enabled()||plan->version!=3||plan->venue!=8))
        ||(plan->event==26&&(!djtt_campaign_loss_scene_enabled()||plan->version!=3
            ||plan->venue!=1||plan->opponent!=3||plan->opponent_core!=73))
        ||(plan->event==75&&(plan->version!=3||plan->opponent!=80||(plan->venue!=8&&plan->venue!=6)))
        ||((plan->event==75||(plan->event==11&&plan->opponent==80))&&
            (plan->opponent_core!=7||!model_matches(MEM32(gd+0x20C),"V2IP_114B")))))
        ||(full_campaign_enabled()&&((!full_campaign_arena(plan->venue)&&!(plan->version==5&&plan->venue==34&&plan->physical_mode==5)&&!djtt_campaign_owned_plan(plan))||
            (plan->opponent==80&&(plan->opponent_core!=7||!model_matches(MEM32(gd+0x20C),"V2IP_114B")))||
            (plan->opponent==41&&(plan->opponent_core!=72||!model_matches(MEM32(gd+0x20C),"V2IP_204A")))||
            (plan->opponent==40&&(plan->opponent_core!=69||!model_matches(MEM32(gd+0x20C),"V2IP_305A")))||
            (plan->opponent==83&&(plan->opponent_core!=50||!model_matches(MEM32(gd+0x20C),"V2IP_014B")))||
            (plan->opponent==52&&(plan->opponent_core!=11||!model_matches(MEM32(gd+0x20C),"V2IP_308A")))||
            (plan->opponent==78&&(plan->opponent_core!=41||!model_matches(MEM32(gd+0x20C),"V2IP_102A")))))) {
        refuse("native setup differs from typed CAP/one-on-one plan");return;
    }
    const char *native_hub=getenv("RECOMP_DJTT_NATIVE_HUB"),*native_entry=getenv("RECOMP_DJTT_NATIVE_ENTRY");
    if(((native_hub&&*native_hub)||(native_entry&&*native_entry)||djtt_native_session_owned())&&
       (MEM8(gd+0x1AA9)>3||!djtt_native_hub_note_input(plan->match,gd))){
        refuse("native human player has no resolved physical controller port");return;
    }
    /* 1E280 returns gd+C0; 871F0 reads record+260 and ratios+264..270,
     * before original 1A4F30 initializes health, caches and summary helpers. */
    unsigned before=MEM8(gd+0x320);
    MEM8(gd+0x320)=1;MEM32(gd+0x324)=plan->health_ratio;
    for(unsigned i=1;i<4;++i)MEM32(gd+0x324+4*i)=0x3F800000u;
    configured=1;
    fprintf(stderr,"[DJTT-PLAN-SETUP] serial=%u event=%u gd=%08X enable=%u->1 ratio=%08X checkpoint=%s\n",
        plan->match,plan->event,gd,before,plan->health_ratio,plan->checkpoint);
}
static int crew_initial_health(const DjttCampaignPlan *p,unsigned expected[5])
{
    if(!crew_identity(p)||MEM32(ACTOR+0x28)!=0||MEM32(ACTOR+STRIDE+0x28)!=1||
       MEM32(0x3B9088u)!=0||MEM32(ACTOR+0xB44)!=p->endurance||
       MEM32(0x2F04D0u)!=0x3F4CCCCDu||MEM32(0x2A98D4u)!=0x41800000u||MEM32(0x2C0EB8u)!=0x43300000u)
        return refuse("crew original stat/health source differs");
    for(unsigned i=0;i<7;++i)if(MEM32(0x3B9128u+4*i)!=0)return refuse("crew actor contains custom stat overrides");
    float ratio,scale;memcpy(&ratio,&p->health_ratio,4);unsigned scale_word=0x3F4CCCCDu;memcpy(&scale,&scale_word,4);
    double original=(double)p->endurance*((double)scale*16.0)+176.0;
    float maximum=(float)original,current=(float)(original*(double)ratio),cached=(float)((double)current/(double)maximum);
    float values[5]={current,maximum,current,cached,current};
    for(unsigned i=0;i<5;++i)memcpy(&expected[i],&values[i],4);
    return 1;
}

void djtt_campaign_v2_observe(uint32_t match,uint64_t step)
{
    if(!djtt_campaign_v2_enabled()||failed||observed||match!=active.match)return;
    if(step>600){refuse("initialization observation expired");return;}
    if(!configured||MEM32(0x3B8F30u)!=1||MEM32(ACTOR+0x30)==0)return;
    if(active.version==5&&!djtt_native_hub_physical_loaded(match,active.physical_admission))return;
    if(active.version==7&&active.venue>=34&&active.venue<=38&&!djtt_native_hub_physical_loaded(match,NULL))return;
    float ratio,current;unsigned word,expected[5];
    if(djtt_campaign_owned_plan(&active)) {
        if(!owned_enabled()||MEM32(ACTOR+0x28)!=0||MEM32(ACTOR+STRIDE+0x28)!=1||MEM32(0x3b9088u)!=0||
           MEM32(0x2f04d0u)!=0x3f4ccccdu||MEM32(0x2a98d4u)!=0x41800000u||MEM32(0x2c0eb8u)!=0x43300000u){refuse("owned CAP original health constants/slots differ");return;}
        for(unsigned i=0;i<7;++i)if(MEM32(ACTOR+0xb34+4*i)!=active_owned.stats[i]||MEM32(0x3b9128u+4*i)!=active_owned.stats[i]){refuse("owned CAP initialized native stats differ");return;}
        float scale,ratio;unsigned scale_word=0x3f4ccccdu;memcpy(&scale,&scale_word,4);memcpy(&ratio,&active.health_ratio,4);
        double original=(double)active_owned.stats[4]*((double)scale*16.0)+176.0;
        float maximum=(float)original,current=(float)(original*(double)ratio),cached=(float)((double)current/(double)maximum);
        float values[5]={current,maximum,current,cached,current};for(unsigned i=0;i<5;++i)memcpy(&expected[i],&values[i],4);word=expected[0];
    } else if(active.version==4) {
        if(crew_initial_health(&active,expected)<0)return;
        word=expected[0];
    } else {
        memcpy(&ratio,&active.health_ratio,4);current=176.0f*ratio;memcpy(&word,&current,4);
        unsigned legacy[5]={word,0x43300000u,word,active.health_ratio,word};memcpy(expected,legacy,sizeof expected);
    }
    /* At the first active step the original engine has also updated its
     * minimum-health history to the configured current health. This differs
     * from the earlier initializer prefix's temporary maximum-valued minimum. */
    fprintf(stderr,"[DJTT-PLAN-HEALTH-READ] serial=%u step=%llu health=%08X,%08X,%08X,%08X,%08X expected_current=%08X\n",
        match,(unsigned long long)step,MEM32(ACTOR+0x350),MEM32(ACTOR+0x354),MEM32(ACTOR+0x358),MEM32(ACTOR+0x35C),MEM32(ACTOR+0x360),word);
    if(MEM32(0x3B92C8u)!=1||MEM32(0x3B92CCu)!=active.health_ratio
        ||MEM32(0x3B9084u)!=djtt_campaign_native_match_type()||MEM32(ACTOR+0x2C)!=active.player_core||MEM32(ACTOR+STRIDE+0x2C)!=active.opponent_core
        ||(MEM8(ACTOR+0x937)&1)||!(MEM8(ACTOR+STRIDE+0x937)&1)) {refuse("native initialized identity/ratio differs");return;}
    for(unsigned i=0;i<5;++i)if(MEM32(ACTOR+0x350+4*i)!=expected[i]){refuse("native initialized health differs");return;}
    for(unsigned i=0;i<5;++i)if(MEM32(ACTOR+0x820+4*i)!=0x42480000u){refuse("native initialized limbs differ");return;}
    if(active.version==3||active.version==4||active.version==5||djtt_campaign_owned_plan(&active)) {
        /* Original1A4F30 initializes all limbs50. Import only after identity,
         * original health caches and all five untouched limbs are verified.
         * Values25..50 cannot activate the <17.5 injury-priority threshold;
         * no damage/stat service or result flag is invoked. */
        for(unsigned i=0;i<5;++i)MEM32(ACTOR+0x820+4*i)=active.limbs[i];
        fprintf(stderr,"[DJTT-PLAN-LIMBS] serial=%u step=%llu words=%08X,%08X,%08X,%08X,%08X; verified index identity\n",
            match,(unsigned long long)step,active.limbs[0],active.limbs[1],active.limbs[2],active.limbs[3],active.limbs[4]);
    }
    observed=1;
    char path[2048];int n=snprintf(path,sizeof path,"%s/match-%04u-initial.bin",getenv("RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR"),match);
    if(n<0||(size_t)n>=sizeof path){refuse("initial observation path exceeds bound");return;}
    FILE *f=fopen(path,"wbx");if(!f){refuse("initial observation create failed");return;}
    uint32_t header[16]={0x31494A44u,1,match,active.event,(uint32_t)step,active.opponent_core,active.health_ratio,ACTOR,STRIDE,2,0x3BE160u,4*0x130u,0,active.version==4?4u:active.version==3?3u:0u,active.version==4?0x3F4CCCCDu:0u,active.version==4?active.donor_capacity:0u};
    if(active.version==4)header[12]=active.player_core;
    if(djtt_campaign_owned_plan(&active)){header[12]=active.player_core;header[13]=active.version;header[14]=active_owned.stats[4];header[15]=active_owned.profile;}
    if(active.version==5){header[13]=5;header[14]=MEM32(0x003b9084u);header[15]=active.venue;}
    unsigned char bytes[2*STRIDE+4*0x130];
    for(unsigned i=0;i<2*STRIDE;++i)bytes[i]=MEM8(ACTOR+i);
    for(unsigned i=0;i<4*0x130;++i)bytes[2*STRIDE+i]=MEM8(0x3BE160u+i);
    int bad=fwrite(header,1,sizeof header,f)!=sizeof header||fwrite(bytes,1,sizeof bytes,f)!=sizeof bytes;
    bad|=fclose(f)!=0;if(bad){refuse("initial observation write failed");return;}
    fprintf(stderr,"[DJTT-PLAN-INITIAL] serial=%u event=%u step=%llu current=%08X recoverable=%08X ratio=%08X; original native initialization\n",
        match,active.event,(unsigned long long)step,word,word,active.health_ratio);
}
