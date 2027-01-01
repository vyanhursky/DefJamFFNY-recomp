/* Source Continue admission data. No guest calls, mounting, save or credit. */
#include "djtt_native_session_data.h"
#include "djtt_media_hash.h"
#include <stdio.h>
#include <string.h>
#include <limits.h>

static int line(const char *s,size_t n,size_t *at,char *out,size_t cap)
{
 size_t start=*at;while(*at<n&&s[*at]!='\n')++*at;
 size_t len=*at-start;
 if(*at==n||!len||len>=cap)return 0;
 for(size_t i=0;i<len;++i)if((unsigned char)s[start+i]<32||(unsigned char)s[start+i]>126)return 0;
 memcpy(out,s+start,len);out[len]=0;++*at;return 1;
}
static int lowerhex(const char *s,size_t n)
{
 if(strlen(s)!=n)return 0;
 for(size_t i=0;i<n;++i)if(!((s[i]>='0'&&s[i]<='9')||(s[i]>='a'&&s[i]<='f')))return 0;
 return 1;
}
static int number(const char *s,unsigned max,unsigned *out)
{
 if(!*s||(s[0]=='0'&&s[1]))return 0;unsigned v=0;
 for(;*s;++s){if(*s<'0'||*s>'9')return 0;unsigned d=(unsigned)(*s-'0');if(d>max||v>(max-d)/10)return 0;v=v*10+d;}
 *out=v;return 1;
}
int djtt_session_folder(const char *name,char out[13])
{
 size_t n=strlen(name);if(!n||n>8||strchr(" .",name[n-1]))return 0;
 uint64_t id=0;
 for(size_t i=0;i<n;++i){unsigned c=(unsigned char)name[i];if(c<32||c>126||strchr("\\/:*?\"<>|",(int)c))return 0;id=(id*65536+c)%UINT64_C(0xffffffffffc5);}
 snprintf(out,13,"%012llX",(unsigned long long)id);return 1;
}
int djtt_session_nonce(const char *process,unsigned serial,char out[65])
{
 if(!process||!out||!serial||!lowerhex(process,64))return 0;
 char raw[128];int n=snprintf(raw,sizeof raw,"djtt-native-session-menu-1\n%s\n%u\n",process,serial);
 if(n<=0||(size_t)n>=sizeof raw)return 0;djtt_media_sha256(raw,(size_t)n,out);return 1;
}
int djtt_session_manifest_parse(const char *s,size_t n,DjttSessionManifest *out)
{
 if(!s||!out||n<6||n>=DJTT_SESSION_MANIFEST_LIMIT||memcmp(s,"DJCM1\n",6))return 0;
 DjttSessionManifest v;memset(&v,0,sizeof v);size_t at=6;char text[32],expected[13];
 if(!line(s,n,&at,v.bank,sizeof v.bank)||!lowerhex(v.bank,16)||
    !line(s,n,&at,text,sizeof text)||!number(text,UINT_MAX,&v.serial)||!v.serial||
    !line(s,n,&at,v.nonce,sizeof v.nonce)||!lowerhex(v.nonce,64)||
    !line(s,n,&at,text,sizeof text)||!number(text,DJTT_SESSION_PROFILES,&v.count)||!v.count)return 0;
 for(unsigned i=0;i<v.count;++i){
  DjttSessionCharacter *c=&v.characters[i];
  if(!line(s,n,&at,text,sizeof text)||!number(text,DJTT_SESSION_PROFILES-1,&c->index)||(i&&c->index<=v.characters[i-1].index)||
     !line(s,n,&at,c->name,sizeof c->name)||!djtt_session_folder(c->name,expected)||
     !line(s,n,&at,c->folder,sizeof c->folder)||strcmp(c->folder,expected)||
     !line(s,n,&at,c->profile_hash,sizeof c->profile_hash)||!lowerhex(c->profile_hash,64)||
     !line(s,n,&at,c->commit,sizeof c->commit)||!lowerhex(c->commit,64)||
     !line(s,n,&at,c->token,sizeof c->token)||!lowerhex(c->token,64)||
     !line(s,n,&at,c->capsule_hash,sizeof c->capsule_hash)||!lowerhex(c->capsule_hash,64))return 0;
 }
 if(at!=n)return 0;*out=v;return 1;
}
int djtt_session_manifest_matches(const DjttSessionManifest *v,const char *bank,unsigned serial,const char *nonce)
{
 return v&&bank&&nonce&&serial&&v->serial==serial&&!strcmp(v->bank,bank)&&!strcmp(v->nonce,nonce);
}
const DjttSessionCharacter *djtt_session_character(const DjttSessionManifest *v,unsigned index)
{
 if(!v||index>=DJTT_SESSION_PROFILES||v->count>DJTT_SESSION_PROFILES)return NULL;
 for(unsigned i=0;i<v->count;++i)if(v->characters[i].index==index)return &v->characters[i];
 return NULL;
}
int djtt_session_profile_matches(const DjttSessionCharacter *v,const unsigned char *raw,size_t n)
{
 if(!v||!raw||n!=0x5990||memcmp(raw,"20CM",4))return 0;
 size_t len=strlen(v->name);if(!len||len>8||memcmp(raw+0x8c,v->name,len)||raw[0x8c+len])return 0;
 char hash[65];djtt_media_sha256(raw,n,hash);return !strcmp(hash,v->profile_hash);
}

int djtt_session_save_ack_parse(const char *s,size_t n,DjttSessionSaveAck *out)
{
 if(!s||!out||n<6||n>=512||memcmp(s,"DJSV1\n",6))return 0;
 DjttSessionSaveAck v;memset(&v,0,sizeof v);size_t at=6;char text[32];
 if(!line(s,n,&at,v.bank,sizeof v.bank)||!lowerhex(v.bank,16)||
    !line(s,n,&at,text,sizeof text)||!number(text,UINT_MAX,&v.serial)||!v.serial||
    !line(s,n,&at,v.nonce,sizeof v.nonce)||!lowerhex(v.nonce,64)||
    !line(s,n,&at,v.request_hash,sizeof v.request_hash)||!lowerhex(v.request_hash,64)||
    !line(s,n,&at,v.commit,sizeof v.commit)||!lowerhex(v.commit,64)||
    !line(s,n,&at,v.profile_hash,sizeof v.profile_hash)||!lowerhex(v.profile_hash,64)||
    !line(s,n,&at,v.token,sizeof v.token)||!lowerhex(v.token,64)||at!=n)return 0;
 *out=v;return 1;
}
