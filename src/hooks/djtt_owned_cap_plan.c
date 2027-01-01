#include "djtt_owned_cap_plan.h"
#include <stdio.h>
#include <string.h>
#include <math.h>
static int hash(const char*p){return strlen(p)==64&&strspn(p,"0123456789abcdef")==64;}
static int measured_arena(unsigned source,unsigned venue,unsigned mode)
{
 static const unsigned supported[][3]={{1,1,2},{16,2,22},{7,4,9},{15,6,21},{2,7,3},{4,8,5},{19,9,26},
                                      {12,10,16},{3,11,4},{17,12,24},{10,13,14},{0,14,0},{18,16,27},
                                      {14,17,19},{5,18,6},{8,21,11},{13,26,17},
                                      {6,34,5},{20,35,5},{21,36,5},{22,37,5},{23,38,5}};
 for(unsigned i=0;i<sizeof supported/sizeof *supported;++i)
  if(source==supported[i][0]&&venue==supported[i][1]&&mode==supported[i][2])return 1;
 return 0;
}

int djtt_owned_cap_plan_parse(const char *raw,size_t size,DjttOwnedCapPlan*out)
{
 if(!raw||!out||!size||size>=768||memchr(raw,0,size))return 0;
 char text[768],canonical[768],extra[2];memcpy(text,raw,size);text[size]=0;
 DjttOwnedCapPlan p={0};DjttCampaignPlan*b=&p.base;b->player=99;
 if(size<6||memcmp(raw,"DJCG",4)||(raw[4]!='6'&&raw[4]!='7')||raw[5]!='\n')return 0;
 b->version=(unsigned)(raw[4]-'0');
 int n=sscanf(text+6,"%u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %x %x %x %x %x %x %64s %64s %64s %64s %1s",
 &b->match,&b->event,&b->opponent,&b->venue,&b->opponent_core,
 &p.profile,&b->player_core,&p.mode,&p.ordinal,&p.source,&p.pin,
 &p.stats[0],&p.stats[1],&p.stats[2],&p.stats[3],&p.stats[4],&p.stats[5],&p.stats[6],
 &b->health_ratio,&b->limbs[0],&b->limbs[1],&b->limbs[2],&b->limbs[3],&b->limbs[4],b->receipt,b->checkpoint,p.context,p.nonce,extra);
 if(n!=28||p.profile>3||b->player_core>190||p.ordinal<1||p.ordinal>4096||
    !hash(b->receipt)||!hash(b->checkpoint)||!hash(p.context)||!hash(p.nonce))return 0;
 int first=b->match==1;
 if(first!=(strspn(b->receipt,"0")==64))return 0;
 if(b->version==6){
  if(!first||b->event!=2||b->opponent!=27||b->opponent_core!=60||b->venue!=18||p.mode!=6||p.source!=5||p.pin!=18)return 0;
 }else{
  /* SE570 uses the original Terminal Offload or Barge picker while the
   * first and only fight is authored at Dead End against Trick. */
  int offload_choice=b->event==570&&(p.source==20||p.source==21);
  int venue_matches=offload_choice?
   b->venue==38&&b->opponent==3&&b->opponent_core==73&&p.mode==5&&measured_arena(p.source,p.pin,p.mode):
   p.pin==b->venue&&measured_arena(p.source,b->venue,p.mode);
  if(b->event==560&&(p.source==12||p.source==18||p.source==19))
   venue_matches=b->venue==11&&b->opponent==2&&b->opponent_core==54&&p.mode==4&&
                ((p.source==12&&p.pin==10)||(p.source==18&&p.pin==16)||(p.source==19&&p.pin==9));
  if(!b->match||b->match>100||!b->event||b->event>=1270||b->opponent>=157||b->opponent==99||
     b->opponent_core>=191||!venue_matches)return 0;
 }
 unsigned sum=0;for(unsigned i=0;i<7;++i){if(p.stats[i]>255)return 0;sum+=p.stats[i];}if(!sum)return 0;
 float ratio;memcpy(&ratio,&b->health_ratio,4);if(!isfinite(ratio)||ratio<=0||ratio>1)return 0;
 for(unsigned i=0;i<5;++i){float v;memcpy(&v,&b->limbs[i],4);if(!isfinite(v)||v<25||v>50)return 0;}
 n=snprintf(canonical,sizeof canonical,"DJCG%u\n%u\n%u %u %u %u\n%u %u %u %u %u %u\n%u %u %u %u %u %u %u\n%08x\n%08x %08x %08x %08x %08x\n%s\n%s\n%s\n%s\n",b->version,b->match,b->event,b->opponent,b->venue,b->opponent_core,p.profile,b->player_core,p.mode,p.ordinal,p.source,p.pin,p.stats[0],p.stats[1],p.stats[2],p.stats[3],p.stats[4],p.stats[5],p.stats[6],b->health_ratio,b->limbs[0],b->limbs[1],b->limbs[2],b->limbs[3],b->limbs[4],b->receipt,b->checkpoint,p.context,p.nonce);
 if(n<1||(size_t)n!=size||memcmp(canonical,raw,size))return 0;
 *out=p;return 1;
}
