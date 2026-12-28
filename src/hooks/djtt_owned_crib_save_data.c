#include "djtt_owned_crib_save.h"
#include <stdio.h>
#include <string.h>
static int hex(const char*p,size_t n){return strlen(p)==n&&strspn(p,"0123456789abcdef")==n;}
static int input(const char*raw,size_t n,char out[512]){if(!raw||!n||n>=512||memchr(raw,0,n))return 0;memcpy(out,raw,n);out[n]=0;return 1;}
int djtt_owned_crib_save_parse(const char*raw,size_t size,DjttOwnedCribSave*out)
{
 char text[512],canonical[512],extra[2];DjttOwnedCribSave p={0};if(!out||!input(raw,size,text))return 0;
 int count=sscanf(text,"DJFR1 %16s %u %64s %u %u %64s %1s",p.bank,&p.menu,p.nonce,&p.profile,&p.ordinal,p.token,extra);
 if(count!=6||!hex(p.bank,16)||!p.menu||!hex(p.nonce,64)||p.profile>3||!p.ordinal||p.ordinal>4096||!hex(p.token,64))return 0;
 int n=snprintf(canonical,sizeof canonical,"DJFR1\n%s\n%u\n%s\n%u %u\n%s\n",p.bank,p.menu,p.nonce,p.profile,p.ordinal,p.token);
 if(n<1||(size_t)n!=size||memcmp(raw,canonical,size))return 0;*out=p;return 1;
}
int djtt_owned_crib_authorization_parse(const char*raw,size_t size,DjttOwnedCribAuthorization*out)
{
 char text[512],canonical[512],extra[2];DjttOwnedCribAuthorization p={0};if(!out||!input(raw,size,text))return 0;
 int count=sscanf(text,"DJFA1 %64s %64s %64s %64s %1s",p.request,p.cache,p.intent,p.checkpoint,extra);
 if(count!=4||!hex(p.request,64)||!hex(p.cache,64)||!hex(p.intent,64)||!hex(p.checkpoint,64))return 0;
 int n=snprintf(canonical,sizeof canonical,"DJFA1\n%s\n%s\n%s\n%s\n",p.request,p.cache,p.intent,p.checkpoint);
 if(n<1||(size_t)n!=size||memcmp(raw,canonical,size))return 0;*out=p;return 1;
}
int djtt_owned_crib_commit_parse(const char*raw,size_t size,DjttOwnedCribCommit*out)
{
 char text[512],canonical[512],extra[2];DjttOwnedCribCommit p={0};if(!out||!input(raw,size,text))return 0;
 int count=sscanf(text,"DJFC1 %64s %64s %64s %64s %64s %64s %1s",p.binding.request,p.binding.cache,p.binding.intent,p.binding.checkpoint,p.native,p.commit,extra);
 if(count!=6||!hex(p.binding.request,64)||!hex(p.binding.cache,64)||!hex(p.binding.intent,64)||!hex(p.binding.checkpoint,64)||!hex(p.native,64)||!hex(p.commit,64))return 0;
 int n=snprintf(canonical,sizeof canonical,"DJFC1\n%s\n%s\n%s\n%s\n%s\n%s\n",p.binding.request,p.binding.cache,p.binding.intent,p.binding.checkpoint,p.native,p.commit);
 if(n<1||(size_t)n!=size||memcmp(raw,canonical,size))return 0;*out=p;return 1;
}
