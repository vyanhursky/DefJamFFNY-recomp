#include "djtt_native_source_next.h"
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
int djtt_native_source_next_parse(const char *s,size_t n,DjttNativeSourceNext *out)
{
 char text[32],canonical[896];size_t at=6;
 if(!s||!out||n<6||n>=sizeof canonical||memcmp(s,"DJNA5\n",6))return 0;
 memset(out,0,sizeof *out);DjttNativeAutomatic *v=&out->binding;
 if(!line(s,n,&at,v->token,sizeof v->token)||!hex(v->token))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,3,&v->profile))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,99,&v->parent)||!v->parent)return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,100,&v->serial)||v->serial!=v->parent+1)return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,1269,&out->parent_event))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,1269,&out->event)||out->event==out->parent_event)return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,1,&out->winner))return 0;
 char *fields[]={v->parent_plan,v->result,v->summary,v->proof,v->receipt,v->checkpoint,v->plan};
 for(unsigned i=0;i<7;++i)if(!line(s,n,&at,fields[i],65)||!hex(fields[i]))return 0;
 if(at!=n)return 0;
 int count=snprintf(canonical,sizeof canonical,"DJNA5\n%s\n%u\n%u\n%u\n%u\n%u\n%u\n%s\n%s\n%s\n%s\n%s\n%s\n%s\n",
  v->token,v->profile,v->parent,v->serial,out->parent_event,out->event,out->winner,v->parent_plan,v->result,v->summary,v->proof,v->receipt,v->checkpoint,v->plan);
 return count>0&&(size_t)count==n&&!memcmp(s,canonical,n);
}
int djtt_native_source_next_owned(const DjttNativeSourceNext *next,unsigned entry,unsigned hub,unsigned active,unsigned returned,unsigned event)
{
 return next&&!entry&&hub==3&&active>=1&&active==next->binding.parent&&returned==active-1&&event==next->parent_event;
}
static unsigned word(const unsigned char *p)
{
 return (unsigned)p[0]|((unsigned)p[1]<<8)|((unsigned)p[2]<<16)|((unsigned)p[3]<<24);
}
int djtt_native_source_next_outcome(const unsigned char *data,size_t size,unsigned winner)
{
 static const unsigned header[]={0x31524a44u,1,64,0x3b8f00,0x3e0,0x3b92e0,0x12e8,4};
 if(!data||size!=20416||winner>1)return 0;
 for(unsigned i=0;i<8;++i)if(word(data+4*i)!=header[i])return 0;
 unsigned code=word(data+32),win=winner?2:1,lose=winner?1:2;
 return (code&1)&&code<=65535&&word(data+36)==win&&word(data+40)==lose&&
  (word(data+44)||word(data+48))&&word(data+60)<60;
}
