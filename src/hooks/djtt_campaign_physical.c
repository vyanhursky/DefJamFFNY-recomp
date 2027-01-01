#include "djtt_campaign_physical.h"
#include "djtt_media_hash.h"
#include <stdio.h>
#include <string.h>
#include <math.h>
static int hex(const char *s){if(strlen(s)!=64)return 0;for(unsigned i=0;i<64;++i)if(!((s[i]>='0'&&s[i]<='9')||(s[i]>='a'&&s[i]<='f')))return 0;return 1;}
static int option(const DjttCampaignPhysical *p)
{
 if(p->source!=6||p->authored!=6||p->pin!=24||p->selection_kind>1)return 0;
 if(!strcmp(p->key,"djtt.red_hook"))return p->frontend==34&&p->mode==5&&p->rule_policy==0;
 return !strcmp(p->key,"djffny.inferno")&&p->frontend==24&&p->mode==7&&p->rule_policy==1&&p->selection_kind==1;
}
int djtt_campaign_physical_parse(const char *data,size_t size,DjttCampaignPhysical *p)
{
 char raw[1024],canonical[1024];int end=0;
 if(!data||!p||!size||size>=sizeof raw||memchr(data,0,size))return 0;
 memcpy(raw,data,size);raw[size]=0;memset(p,0,sizeof *p);p->source=p->authored=6;p->pin=24;
 if(sscanf(raw,"DJPA1\n%64s\n%64s\n%u %u\n6 6 24\n%u %u\n%31s\n%u %u\n%64s\n%64s\n%64s\n%64s\n%n",
  p->token,p->capsule,&p->profile,&p->serial,&p->frontend,&p->mode,p->key,&p->selection_kind,&p->rule_policy,p->manifest,p->selection,p->checkpoint,p->base_plan,&end)!=13||end!=(int)size)return 0;
 if(p->profile>3||p->serial<1||p->serial>100||!option(p)||!hex(p->token)||!hex(p->capsule)||!hex(p->manifest)||!hex(p->selection)||!hex(p->checkpoint)||!hex(p->base_plan))return 0;
 int n=snprintf(canonical,sizeof canonical,"DJPA1\n%s\n%s\n%u %u\n6 6 24\n%u %u\n%s\n%u %u\n%s\n%s\n%s\n%s\n",
  p->token,p->capsule,p->profile,p->serial,p->frontend,p->mode,p->key,p->selection_kind,p->rule_policy,p->manifest,p->selection,p->checkpoint,p->base_plan);
 if(n!=(int)size||memcmp(data,canonical,size))return 0;
 djtt_media_sha256(data,size,p->sha256);return 1;
}
int djtt_campaign_physical_plan_parse(const char *data,size_t size,DjttCampaignPhysicalPlan *p)
{
 char raw[512],canonical[512];int end=0;
 if(!data||!p||!size||size>=sizeof raw||memchr(data,0,size))return 0;
 memcpy(raw,data,size);raw[size]=0;memset(p,0,sizeof *p);
 if(sscanf(raw,"DJCG5\n%u\n%u %u %u %u\n%x\n%x %x %x %x %x\n%64s\n%64s\n%u\n%64s\n%n",
  &p->serial,&p->event,&p->opponent,&p->venue,&p->core,&p->ratio,&p->limbs[0],&p->limbs[1],&p->limbs[2],&p->limbs[3],&p->limbs[4],p->receipt,p->checkpoint,&p->mode,p->admission,&end)!=15||end!=(int)size)return 0;
 if(p->serial<1||p->serial>100||p->event>=1270||p->opponent>=157||p->opponent==99||p->core>=191||
    !((p->venue==34&&p->mode==5)||(p->venue==24&&p->mode==7))||!hex(p->receipt)||!hex(p->checkpoint)||!hex(p->admission))return 0;
 float value;memcpy(&value,&p->ratio,4);if(!isfinite(value)||value<=0||value>1)return 0;
 for(unsigned i=0;i<5;++i){memcpy(&value,&p->limbs[i],4);if(!isfinite(value)||value<25||value>50)return 0;}
 if((strspn(p->receipt,"0")==64)!=(p->serial==1))return 0;
 int n=snprintf(canonical,sizeof canonical,"DJCG5\n%u\n%u %u %u %u\n%08x\n%08x %08x %08x %08x %08x\n%s\n%s\n%u\n%s\n",
  p->serial,p->event,p->opponent,p->venue,p->core,p->ratio,p->limbs[0],p->limbs[1],p->limbs[2],p->limbs[3],p->limbs[4],p->receipt,p->checkpoint,p->mode,p->admission);
 return n==(int)size&&!memcmp(data,canonical,size);
}
int djtt_campaign_physical_plan_matches(const DjttCampaignPhysicalPlan *p,const DjttCampaignPhysical *a)
{
 if(!p||!a||p->serial!=a->serial||p->venue!=a->frontend||p->mode!=a->mode||strcmp(p->checkpoint,a->checkpoint)||strcmp(p->admission,a->sha256))return 0;
 char base[512],hash[65];int n=snprintf(base,sizeof base,"DJCG3\n%u\n%u %u 6 %u\n%08x\n%08x %08x %08x %08x %08x\n%s\n%s\n",
  p->serial,p->event,p->opponent,p->core,p->ratio,p->limbs[0],p->limbs[1],p->limbs[2],p->limbs[3],p->limbs[4],p->receipt,p->checkpoint);
 if(n<1||(size_t)n>=sizeof base)return 0;djtt_media_sha256(base,(size_t)n,hash);return !strcmp(hash,a->base_plan);
}


/* First physical Campaign gate: the measured ordinary source801 offer at
 * logical Red Hook6/pin24, normal imported mode5, first epoch only. Paired
 * cards, Inferno, later epochs and compound/crew launches remain unadmitted.
 * A true result still needs authenticated launch, verified pack and loads. */
int djtt_campaign_physical_initial_source_owned(const DjttCampaignPhysicalPlan *p,
 const DjttCampaignPhysical *a,const DjttCampaignPhysicalSource *v)
{
 return p&&a&&v&&v->enabled==1&&v->hub_version==3&&v->profile<=3&&
  !v->active&&!v->returned&&!v->entry&&!v->transport&&v->source==6&&v->pin==24&&
  a->profile==v->profile&&a->serial==1&&a->source==6&&a->authored==6&&a->pin==24&&
  a->frontend==34&&a->mode==5&&!a->selection_kind&&!a->rule_policy&&
  !strcmp(a->key,"djtt.red_hook")&&!strcmp(a->token,v->token)&&!strcmp(a->capsule,v->capsule)&&
  p->event==801&&djtt_campaign_physical_plan_matches(p,a);
}
