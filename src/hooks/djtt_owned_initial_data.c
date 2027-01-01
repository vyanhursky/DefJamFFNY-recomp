#include "djtt_owned_initial.h"
#include <stdio.h>
#include <string.h>
static int hex(const char*p,size_t n){return strlen(p)==n&&strspn(p,"0123456789abcdef")==n;}
static int input(const char*raw,size_t n,char out[512]){if(!raw||!n||n>=512||memchr(raw,0,n))return 0;memcpy(out,raw,n);out[n]=0;return 1;}
int djtt_owned_initial_parse(const char*raw,size_t size,DjttOwnedInitial*out)
{
 char text[512],canonical[512],extra[2];DjttOwnedInitial p={0};if(!out||!input(raw,size,text))return 0;
 int count=sscanf(text,"DJIR1 %16s %u %64s %u %64s %1s",p.bank,&p.menu,p.nonce,&p.profile,p.token,extra);
 if(count!=5||!hex(p.bank,16)||!p.menu||!hex(p.nonce,64)||p.profile>3||!hex(p.token,64))return 0;
 int n=snprintf(canonical,sizeof canonical,"DJIR1\n%s\n%u\n%s\n%u\n%s\n",p.bank,p.menu,p.nonce,p.profile,p.token);
 if(n<1||(size_t)n!=size||memcmp(raw,canonical,size))return 0;*out=p;return 1;
}
int djtt_owned_initial_authorization_parse(const char*raw,size_t size,DjttOwnedInitialAuthorization*out)
{
 char text[512],canonical[512],extra[2];DjttOwnedInitialAuthorization p={0};if(!out||!input(raw,size,text))return 0;
 int count=sscanf(text,"DJIA1 %64s %64s %64s %1s",p.request,p.cache,p.intent,extra);
 if(count!=3||!hex(p.request,64)||!hex(p.cache,64)||!hex(p.intent,64))return 0;
 int n=snprintf(canonical,sizeof canonical,"DJIA1\n%s\n%s\n%s\n",p.request,p.cache,p.intent);
 if(n<1||(size_t)n!=size||memcmp(raw,canonical,size))return 0;*out=p;return 1;
}
int djtt_owned_initial_commit_parse(const char*raw,size_t size,DjttOwnedInitialCommit*out)
{
 char text[512],canonical[512],extra[2];DjttOwnedInitialCommit p={0};if(!out||!input(raw,size,text))return 0;
 int count=sscanf(text,"DJIC1 %64s %64s %64s %64s %64s %1s",p.binding.request,p.binding.cache,p.binding.intent,p.native,p.commit,extra);
 if(count!=5||!hex(p.binding.request,64)||!hex(p.binding.cache,64)||!hex(p.binding.intent,64)||!hex(p.native,64)||!hex(p.commit,64))return 0;
 int n=snprintf(canonical,sizeof canonical,"DJIC1\n%s\n%s\n%s\n%s\n%s\n",p.binding.request,p.binding.cache,p.binding.intent,p.native,p.commit);
 if(n<1||(size_t)n!=size||memcmp(raw,canonical,size))return 0;*out=p;return 1;
}
