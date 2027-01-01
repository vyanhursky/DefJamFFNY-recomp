#include "djtt_native_source_compound.h"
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

int djtt_native_source_compound_parse(const char *s,size_t n,DjttNativeSourceCompound *out)
{
 char text[32],canonical[896];size_t at=6;
 if(!s||!out||n<6||n>=sizeof canonical||memcmp(s,"DJNA6\n",6))return 0;
 memset(out,0,sizeof *out);DjttNativeAutomatic *v=&out->binding;
 if(!line(s,n,&at,v->token,sizeof v->token)||!hex(v->token))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,3,&v->profile))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,99,&v->parent)||!v->parent)return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,100,&v->serial)||v->serial!=v->parent+1)return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,1269,&out->event))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,1,&out->stage))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,2,&out->next_stage)||out->next_stage!=out->stage+1)return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,3,&out->stage_count)||out->stage_count<2||out->next_stage>=out->stage_count||v->parent<out->stage+1||v->parent>101-out->stage_count+out->stage)return 0;
 if(!line(s,n,&at,out->lineup,65)||!hex(out->lineup))return 0;
 char *fields[]={v->parent_plan,v->result,v->summary,v->proof,v->receipt,v->checkpoint,v->plan};
 for(unsigned i=0;i<7;++i)if(!line(s,n,&at,fields[i],65)||!hex(fields[i]))return 0;
 if(at!=n)return 0;
 int count=snprintf(canonical,sizeof canonical,"DJNA6\n%s\n%u\n%u\n%u\n%u\n%u\n%u\n%u\n%s\n%s\n%s\n%s\n%s\n%s\n%s\n%s\n",
  v->token,v->profile,v->parent,v->serial,out->event,out->stage,out->next_stage,out->stage_count,out->lineup,v->parent_plan,v->result,v->summary,v->proof,v->receipt,v->checkpoint,v->plan);
 return count>0&&(size_t)count==n&&!memcmp(s,canonical,n);
}
static int current_round(const DjttNativeSourceCompound *next,unsigned entry,unsigned active,unsigned returned,
                         unsigned event,unsigned stage,unsigned protocol,const char *lineup)
{
 if(!next||entry||active!=next->binding.parent||active<1||returned!=active-1||
    event!=next->event||stage!=next->stage||!lineup)return 0;
 if(stage==0)return protocol==0&&!lineup[0];
 return stage==1&&protocol==6&&hex(lineup)&&!strcmp(lineup,next->lineup);
}

int djtt_native_source_compound_owned(const DjttNativeSourceCompound *next,unsigned entry,unsigned hub_version,
                                     unsigned active,unsigned returned,unsigned event,unsigned stage,unsigned protocol,const char *lineup)
{
 return hub_version==3&&current_round(next,entry,active,returned,event,stage,protocol,lineup);
}

int djtt_native_source_compound_installed(const DjttNativeSourceCompound *next,unsigned entry,unsigned hub_version,
                                         unsigned active,unsigned returned,unsigned event,unsigned stage,unsigned protocol,
                                         unsigned count,const char *lineup)
{
 return hub_version==4&&current_round(next,entry,active,returned,event,stage,protocol,lineup)&&
        (stage==0?count==0:count==next->stage_count);
}
