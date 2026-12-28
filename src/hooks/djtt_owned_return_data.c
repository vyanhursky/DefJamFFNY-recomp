#include "djtt_owned_return.h"
#include <stdio.h>
#include <string.h>
static int hex(const char*p,size_t n){return strlen(p)==n&&strspn(p,"0123456789abcdef")==n;}
int djtt_owned_publication_parse(const char*raw,size_t size,DjttOwnedPublication*out)
{
 if(!raw||!out||!size||size>=1024||memchr(raw,0,size))return 0;
 char text[1024],canonical[1024],extra[2];memcpy(text,raw,size);text[size]=0;DjttOwnedPublication p={0};
 if(size<6||memcmp(raw,"DJWP",4)||(raw[4]!='1'&&raw[4]!='2')||raw[5]!='\n')return 0;
 unsigned version=(unsigned)(raw[4]-'0');
 int count=sscanf(text+6,"%16s %u %64s %u %u %64s %64s %64s %64s %64s %64s %64s %1s",p.bank,&p.menu,p.nonce,&p.profile,&p.match,p.request,p.next,p.capsule,p.proof,p.native,p.commit,p.settlement,extra);
 if(count!=12||!hex(p.bank,16)||!p.menu||p.profile>3||(version==1?p.match!=1:p.match<2||p.match>100)||!hex(p.nonce,64)||!hex(p.request,64)||!hex(p.next,64)||!hex(p.capsule,64)||!hex(p.proof,64)||!hex(p.native,64)||!hex(p.commit,64)||!hex(p.settlement,64))return 0;
 int n=snprintf(canonical,sizeof canonical,"DJWP%u\n%s\n%u\n%s\n%u %u\n%s\n%s\n%s\n%s\n%s\n%s\n%s\n",version,p.bank,p.menu,p.nonce,p.profile,p.match,p.request,p.next,p.capsule,p.proof,p.native,p.commit,p.settlement);
 if(n<1||(size_t)n!=size||memcmp(raw,canonical,size))return 0;*out=p;return 1;
}
