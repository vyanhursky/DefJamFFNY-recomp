#include "djtt_native_story_next.h"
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
int djtt_native_story_next_parse(const char *s,size_t n,DjttNativeStoryNext *out)
{
 char text[32],canonical[896];size_t at=6;
 if(!s||!out||n<6||n>=sizeof canonical||memcmp(s,"DJNA3\n",6))return 0;
 memset(out,0,sizeof *out);DjttNativeAutomatic *v=&out->binding;
 if(!line(s,n,&at,v->token,sizeof v->token)||!hex(v->token))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,3,&v->profile))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,99,&v->parent)||!v->parent)return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,100,&v->serial)||v->serial!=v->parent+1)return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,1269,&out->parent_event)||out->parent_event!=70)return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,1269,&out->event)||out->event!=75)return 0;
 char *fields[]={v->parent_plan,v->result,v->summary,v->proof,v->receipt,v->checkpoint,v->plan};
 for(unsigned i=0;i<7;++i)if(!line(s,n,&at,fields[i],65)||!hex(fields[i]))return 0;
 if(at!=n)return 0;
 int count=snprintf(canonical,sizeof canonical,"DJNA3\n%s\n%u\n%u\n%u\n%u\n%u\n%s\n%s\n%s\n%s\n%s\n%s\n%s\n",
  v->token,v->profile,v->parent,v->serial,out->parent_event,out->event,v->parent_plan,v->result,v->summary,v->proof,v->receipt,v->checkpoint,v->plan);
 return count>0&&(size_t)count==n&&!memcmp(s,canonical,n);
}

int djtt_native_story_next_first_return_compatible(const DjttNativeHub *before,
 const DjttNativeHub *after,unsigned entry_serial,unsigned active,unsigned returned)
{
 if(!before||!after||entry_serial!=1||active!=2||returned!=1||
    before->version!=0||before->count||before->venue_count||before->archive_hash[0]||
    before->profile>3||after->profile!=before->profile||after->version!=3||
    !hex(before->token)||!hex(after->token)||!strcmp(before->token,after->token)||
    !hex(after->archive_hash))return 0;
 return 1;
}

static unsigned word(const unsigned char *p)
{
 return (unsigned)p[0]|((unsigned)p[1]<<8)|((unsigned)p[2]<<16)|((unsigned)p[3]<<24);
}
int djtt_native_story_next_parent_win(const unsigned char *data,size_t size)
{
 static const unsigned header[]={0x31524a44u,1,64,0x3b8f00,0x3e0,0x3b92e0,0x12e8,4};
 if(!data||size!=20416)return 0;
 for(unsigned i=0;i<8;++i)if(word(data+4*i)!=header[i])return 0;
 unsigned code=word(data+32);
 return (code&1)&&code<=65535&&word(data+36)==1&&word(data+40)==2&&
  (word(data+44)||word(data+48))&&word(data+60)<60;
}
