#include "djtt_native_cap_chain.h"
#include <stdio.h>
#include <string.h>
static int line(const char *s,size_t n,size_t *at,char *out,size_t cap)
{
 size_t begin=*at,end=begin;
 while(end<n&&s[end]!='\n')++end;
 if(end==n||end==begin||end-begin>=cap)return 0;
 memcpy(out,s+begin,end-begin);out[end-begin]=0;*at=end+1;return 1;
}
static int hex(const char *s)
{
 if(strlen(s)!=64)return 0;
 for(unsigned i=0;i<64;++i)if(!((s[i]>='0'&&s[i]<='9')||(s[i]>='a'&&s[i]<='f')))return 0;
 return 1;
}
static int number(const char *s,unsigned maximum,unsigned *out)
{
 unsigned value=0;
 if(!*s)return 0;
 for(;*s;++s){
  if(*s<'0'||*s>'9')return 0;
  unsigned digit=(unsigned)(*s-'0');
  if(value>maximum/10||(value==maximum/10&&digit>maximum%10))return 0;
  value=value*10+digit;
 }
 *out=value;return 1;
}

static int parse(const char *s,size_t n,DjttNativeCapChain *out,int retry)
{
 char text[32],canonical[896];size_t at=6;
 const char *magic=retry==2?"DJNB1\n":retry?"DJNA8\n":"DJNA7\n";
 if(!s||!out||n<6||n>=sizeof canonical||memcmp(s,magic,6))return 0;
 memset(out,0,sizeof *out);DjttNativeAutomatic *v=&out->binding;
 if(!line(s,n,&at,v->token,65)||!hex(v->token))return 0;
 unsigned *fields[]={&v->profile,&v->parent,&v->serial,&out->parent_event,&out->parent_stage,&out->parent_count};
 const unsigned limits[]={3,99,100,1269,2,3};
 for(unsigned i=0;i<6;++i)if(!line(s,n,&at,text,sizeof text)||!number(text,limits[i],fields[i]))return 0;
 if(!v->parent||v->serial!=v->parent+1||!out->parent_count||out->parent_stage>=out->parent_count)return 0;
 if(!line(s,n,&at,out->parent_lineup,65)||!hex(out->parent_lineup))return 0;
 unsigned *next[]={&out->event,&out->stage,&out->count};const unsigned max[]={1269,2,3};
 for(unsigned i=0;i<3;++i)if(!line(s,n,&at,text,sizeof text)||!number(text,max[i],next[i]))return 0;
 if(!out->count||out->stage>=out->count||!line(s,n,&at,out->lineup,65)||!hex(out->lineup))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,1,&out->winner))return 0;
 if(retry){
  if(out->parent_event!=635||out->event!=635||out->parent_count!=3||(retry==2?out->parent_stage!=2:out->parent_stage>1)||
     out->count!=3||out->stage||out->winner!=1||strcmp(out->lineup,out->parent_lineup))return 0;
 }else if(out->event==out->parent_event&&(out->count!=out->parent_count||out->stage<=out->parent_stage||strcmp(out->lineup,out->parent_lineup)))return 0;
 char *hashes[]={v->parent_plan,v->result,v->summary,v->proof,v->receipt,v->checkpoint,v->plan};
 for(unsigned i=0;i<7;++i)if(!line(s,n,&at,hashes[i],65)||!hex(hashes[i]))return 0;
 if(at!=n)return 0;
 int count=snprintf(canonical,sizeof canonical,"%s\n%s\n%u\n%u\n%u\n%u\n%u\n%u\n%s\n%u\n%u\n%u\n%s\n%u\n%s\n%s\n%s\n%s\n%s\n%s\n%s\n",
  retry==2?"DJNB1":retry?"DJNA8":"DJNA7",v->token,v->profile,v->parent,v->serial,out->parent_event,out->parent_stage,out->parent_count,out->parent_lineup,
  out->event,out->stage,out->count,out->lineup,out->winner,v->parent_plan,v->result,v->summary,v->proof,v->receipt,v->checkpoint,v->plan);
 return count>0&&(size_t)count==n&&!memcmp(s,canonical,n);
}
int djtt_native_cap_chain_parse(const char *s,size_t n,DjttNativeCapChain *out)
{return parse(s,n,out,0);}
int djtt_native_tournament_retry_parse(const char *s,size_t n,DjttNativeCapChain *out)
{return parse(s,n,out,1);}
int djtt_native_cap_chain_owned(const DjttNativeCapChain *next,unsigned entry,unsigned hub_version,unsigned active,unsigned returned,unsigned event,unsigned stage,unsigned count,unsigned protocol,const char *lineup)
{
 if(!next||entry||hub_version!=3||active!=next->binding.parent||!active||returned!=active-1||event!=next->parent_event||!lineup)return 0;
 if(protocol==0)return !stage&&!count&&!lineup[0];
 return protocol==7&&stage==next->parent_stage&&count==next->parent_count&&hex(lineup)&&!strcmp(lineup,next->parent_lineup);
}

/* Explicit retry ownership; old DJNA7 ownership keeps protocol7 only. */
int djtt_native_tournament_retry_owned(const DjttNativeCapChain *next,unsigned entry,unsigned hub_version,unsigned active,unsigned returned,unsigned event,unsigned stage,unsigned count,unsigned protocol,const char *lineup)
{
 if(!next||next->parent_event!=635||next->parent_count!=3||(protocol!=7&&protocol!=8))return 0;
 return djtt_native_cap_chain_owned(next,entry,hub_version,active,returned,event,stage,count,7,lineup);
}

/* Interactive original635 completion is a distinct protocol, never a forward7
 * or early-loss8 permission. Canonical body grammar remains shared. */
int djtt_native_crew_transition_parse(const char *s,size_t n,DjttNativeCapChain *out)
{
 char canonical[896];
 if(!s||!out||n<6||n>=sizeof canonical||memcmp(s,"DJNA9\n",6))return 0;
 memcpy(canonical,s,n);memcpy(canonical,"DJNA7\n",6);
 if(!djtt_native_cap_chain_parse(canonical,n,out))return 0;
 return out->parent_event==635&&out->parent_stage==2&&out->parent_count==3&&
  out->event==640&&out->stage==0&&out->count==2&&out->winner==0;
}
int djtt_native_crew_transition_owned(const DjttNativeCapChain *next,unsigned entry,unsigned hub_version,unsigned active,unsigned returned,unsigned event,unsigned stage,unsigned count,unsigned protocol,const char *lineup)
{
 if(!next||next->parent_event!=635||next->parent_stage!=2||next->parent_count!=3||
    next->event!=640||next->stage||next->count!=2||next->winner)return 0;
 return djtt_native_tournament_retry_owned(next,entry,hub_version,active,returned,event,stage,count,protocol,lineup);
}

/* Final loss has an interactive original recruitment frontier, so neither
 * early-loss8 nor winning-recruitment9 can authorize it. */
int djtt_native_crew_loss_retry_parse(const char *s,size_t n,DjttNativeCapChain *out)
{return parse(s,n,out,2);}
int djtt_native_crew_loss_retry_owned(const DjttNativeCapChain *next,unsigned entry,unsigned hub_version,unsigned active,unsigned returned,unsigned event,unsigned stage,unsigned count,unsigned protocol,const char *lineup)
{
 if(!next||next->parent_event!=635||next->parent_stage!=2||next->parent_count!=3||
    next->event!=635||next->stage||next->count!=3||next->winner!=1||
    strcmp(next->lineup,next->parent_lineup)||(protocol!=7&&protocol!=8))return 0;
 return djtt_native_cap_chain_owned(next,entry,hub_version,active,returned,event,stage,count,7,lineup);
}

/* The first round after completed losing recruitment has its own owner.
 * Only the original immediate forward win or early-loss reset is admitted. */
int djtt_native_crew_retry_continue_owned(const DjttNativeCapChain *next,unsigned entry,unsigned hub_version,unsigned active,unsigned returned,unsigned event,unsigned stage,unsigned count,unsigned protocol,const char *lineup)
{
 if(!next||protocol!=10||next->parent_event!=635||next->parent_stage||next->parent_count!=3||
    next->event!=635||next->count!=3||next->winner>1||
    next->stage!=(next->winner?0u:1u)||strcmp(next->lineup,next->parent_lineup))return 0;
 return djtt_native_cap_chain_owned(next,entry,hub_version,active,returned,event,stage,count,7,lineup);
}
