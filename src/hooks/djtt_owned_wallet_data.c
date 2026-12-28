#include "djtt_owned_wallet.h"
#include <stdio.h>
#include <string.h>
static int hex(const char*p,size_t n){return strlen(p)==n&&strspn(p,"0123456789abcdef")==n;}
int djtt_owned_wallet_parse(const char*raw,size_t size,DjttOwnedWallet*out)
{
 if(!raw||!out||!size||size>=1024||memchr(raw,0,size))return 0;
 char text[1024],canonical[1024],extra[2];memcpy(text,raw,size);text[size]=0;DjttOwnedWallet p={0};
 if(size<6||memcmp(raw,"DJWC",4)||(raw[4]!='1'&&raw[4]!='2')||raw[5]!='\n')return 0;
 unsigned version=(unsigned)(raw[4]-'0');
 int count=sscanf(text+6,"%16s %u %64s %u %u %64s %64s %64s %64s %64s %64s %64s %u %u %u %u %1s",
 p.bank,&p.menu,p.nonce,&p.profile,&p.match,p.token,p.plan,p.initial,p.result,p.summary,p.receipt,p.next,&p.cash_before,&p.dp_before,&p.cash_after,&p.dp_after,extra);
 if(count!=16||!hex(p.bank,16)||!p.menu||p.profile>3||(version==1?p.match!=1:p.match<2||p.match>100)||
 !hex(p.nonce,64)||!hex(p.token,64)||!hex(p.plan,64)||!hex(p.initial,64)||!hex(p.result,64)||!hex(p.summary,64)||!hex(p.receipt,64)||!hex(p.next,64)||
 p.cash_before>0x7fffffffu||p.dp_before>0x7fffffffu||p.cash_after>0x7fffffffu||p.dp_after>0x7fffffffu||p.cash_after<p.cash_before||p.dp_after<p.dp_before||!strcmp(p.token,p.next))return 0;
 int n=snprintf(canonical,sizeof canonical,"DJWC%u\n%s\n%u\n%s\n%u %u\n%s\n%s\n%s\n%s\n%s\n%s\n%s\n%u %u %u %u\n",version,p.bank,p.menu,p.nonce,p.profile,p.match,p.token,p.plan,p.initial,p.result,p.summary,p.receipt,p.next,p.cash_before,p.dp_before,p.cash_after,p.dp_after);
 if(n<1||(size_t)n!=size||memcmp(raw,canonical,size))return 0;
 *out=p;return 1;
}
