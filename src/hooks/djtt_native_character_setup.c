/* Initial native CAP style/stat conversion only. Read the original loaded
 * FightingStyle/Type/AttributeBonus data through original query methods.
 * Never execute the original tutorial initializer or its counter/resource work. */
#include "guest_call.h"
#include "djtt_native_character_setup.h"
#include "djtt_media_hash.h"
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
extern void sub_000CAA30(void),sub_00012ED0(void),sub_000BE650(void),sub_000BEAD0(void),sub_000BE560(void),sub_000BEE90(void),sub_000BE550(void);
extern void sub_001A4700(void),sub_00014C20(void);
static uint32_t selected_profile;
static unsigned selected_index,selected_menu,selected_core;
static int span(uint32_t p,unsigned n){return(p>=0x10000u&&p<=0x08000000u-n)||(p>=0x80010000u&&p<=0x88000000u-n);}
static unsigned bonus(uint32_t setup,unsigned style,unsigned *mask)
{
 GuestRegs saved;guest_regs_save(&saved);
 if(g_esp<512||!span(g_esp-512,512))return 0;
 g_esp-=512;uint32_t q=g_esp,c=q+0x80,v=q+0xa0,out=q+0xb0;
 for(unsigned i=0;i<512;i+=4)MEM32(q+i)=0;
 uint32_t xml=MEM32(setup+8),a[8]={0x29e114};unsigned ok=0;
 if(!span(xml,0x10))goto done;
 unsigned hash=guest_call(sub_000CAA30,0,1,a);a[0]=q;a[1]=hash;guest_call(sub_00012ED0,xml,2,a);
 a[0]=0x29e124;guest_call(sub_000BE650,c,1,a);
 for(unsigned i=0;i<6;++i)a[i]=MEM32(c+4*i);a[6]=style;a[7]=0;guest_call(sub_000BEAD0,q,8,a);
 MEM32(v)=0;MEM32(v+4)=xml;MEM32(v+8)=0xffffffffu;a[0]=v;
 if(!(guest_call(sub_000BE560,q,1,a)&255))goto destroy;
 a[0]=0x29e12c;guest_call(sub_000BE650,c,1,a);a[0]=out;
 for(unsigned i=0;i<6;++i)a[i+1]=MEM32(c+4*i);guest_call(sub_000BEE90,v,7,a);
 uint32_t value=MEM32(out+8);if(span(value,4)){*mask=MEM32(value);ok=*mask>0&&*mask<1024;}
 destroy:guest_call(sub_000BE550,q,0,0);
 done:guest_regs_restore(&saved);return ok;
}
int djtt_native_character_style(unsigned menu)
{
 static const unsigned styles[]={1,0,4,3,2};
 if(menu>=5)return 0;uint32_t setup=MEM32(0x2fb1a8);if(!span(setup,0x1ad4))return 0;
 uint32_t users=MEM32(setup+4);if(!span(users,0x5ac80))return 0;
 unsigned index=MEM32(users+0x5ac7c);if(index>=4)return 0;
 uint32_t profile=users+0x177c+index*0x5950;
 if(!span(profile,0x5950)||MEM8(profile+8)!=1)return 0;
 for(unsigned i=0;i<3;++i)if(MEM8(profile+0x140+i)!=255)return 0;
 for(unsigned i=0;i<5;++i)if(MEM32(profile+0xfc+4*i))return 0;
 unsigned mask=0;if(!bonus(setup,styles[menu],&mask)){fprintf(stderr,"[DJTT-NEW-SETUP] REFUSED reason=native-style-bonus\n");return 0;}
 uint32_t args[]={styles[menu],0xffffffffu,0xffffffffu};unsigned core=guest_call(sub_001A4700,0,3,args)+1;
 if(!core||core>=255)return 0;
 MEM8(profile+0x140)=(unsigned char)styles[menu];MEM8(profile+0x143)=(unsigned char)core;MEM8(profile+0x4d93)=(unsigned char)core;MEM8(profile+0x4d8a)=1;
 for(unsigned i=0;i<5;++i)if(mask&(3u<<(2*i)))MEM32(profile+0xfc+4*i)=5;
 guest_call(sub_00014C20,profile,0,0);selected_profile=profile;selected_index=index;selected_menu=menu;selected_core=core;
 fprintf(stderr,"[DJTT-NEW-SETUP] STYLE menu=%u stored=%u core=%u mask=%x attributes=%u,%u,%u,%u,%u; no tutorial/counter/result\n",menu,styles[menu],core,mask,MEM32(profile+0xfc),MEM32(profile+0x100),MEM32(profile+0x104),MEM32(profile+0x108),MEM32(profile+0x10c));return 1;
}

int djtt_native_character_receipt(unsigned serial,const char *token,int menu,int home)
{
 const char *path=getenv("RECOMP_DJTT_NEW_GAME_CHARACTER");if(!path||!*path)return 1;
 uint32_t p=selected_profile;if(!span(p,0x5950)||!MEM8(p+8)||selected_index>=4){fprintf(stderr,"[DJTT-NEW-SETUP] CHARACTER-INVALID profile=%08x loaded=%u index=%u\n",p,span(p,9)?MEM8(p+8):0,selected_index);return 0;}
 char name[9];unsigned n=0;for(;n<8&&MEM8(p+0xc+n);++n){name[n]=(char)MEM8(p+0xc+n);if(name[n]<32||name[n]>126)return 0;}
 if(!n||MEM8(p+0xc+n))return 0;name[n]=0;
 FILE *f=fopen(path,"wbx");if(!f)return 0;
 int good=fprintf(f,"DJNC1\n%s\n%u\n%u\n%s\n%d\n%d\n%u\n%u\n",token,serial,selected_index,name,menu,home,MEM8(p+0x140),MEM8(p+0x143))>0;
 if(fclose(f))good=0;return good;
}

uint32_t djtt_native_character_selected(uint32_t users)
{
 return selected_index<4&&selected_profile==users+0x177c+selected_index*0x5950?selected_profile:0;
}


/* Revalidate the actual selected fresh character before source admission.
 * The original preview command can stage a different core; that cannot bind
 * an old receipt to a newly selected style or a different loaded profile. */
int djtt_native_character_matches(uint32_t users,unsigned menu,unsigned index)
{
 static const unsigned styles[]={1,0,4,3,2};
 if(menu>=5||index>=4||menu!=selected_menu||index!=selected_index||!span(users,0x5ac80)||MEM32(users+0x5ac7c)!=index)return 0;
 uint32_t p=djtt_native_character_selected(users);
 return span(p,0x5950)&&MEM8(p+8)==1&&MEM8(p+0x140)==styles[menu]&&MEM8(p+0x141)==255&&MEM8(p+0x142)==255&&
  MEM8(p+0x143)==selected_core&&MEM8(p+0x4d93)==selected_core&&MEM8(p+0x4d8a)==1;
}
int djtt_native_character_receipt_episode(unsigned serial,const char *token,int menu,int home,const char *nonce,char hash[65])
{
 const char *path=getenv("RECOMP_DJTT_NEW_GAME_CHARACTER");
 if(!path||!*path||!hash||!nonce||strlen(nonce)!=64||!serial||!token||strlen(token)!=16||menu<0||home<0||home>4)return 0;
 for(unsigned i=0;i<64;++i)if(!((nonce[i]>='0'&&nonce[i]<='9')||(nonce[i]>='a'&&nonce[i]<='f')))return 0;
 for(unsigned i=0;i<16;++i)if(!((token[i]>='0'&&token[i]<='9')||(token[i]>='a'&&token[i]<='f')))return 0;
 uint32_t setup=MEM32(0x2fb1a8);if(!span(setup,8)||!djtt_native_character_matches(MEM32(setup+4),(unsigned)menu,selected_index))return 0;
 uint32_t p=selected_profile;char name[9];unsigned len=0;
 for(;len<8&&MEM8(p+0xc+len);++len){name[len]=(char)MEM8(p+0xc+len);if(name[len]<32||name[len]>126)return 0;}
 if(!len||MEM8(p+0xc+len))return 0;name[len]=0;
 char raw[256];int n=snprintf(raw,sizeof raw,"DJNC2\n%s\n%u\n%u\n%s\n%d\n%d\n%u\n%u\n%s\n",token,serial,selected_index,name,menu,home,MEM8(p+0x140),MEM8(p+0x143),nonce);
 if(n<1||(size_t)n>=sizeof raw)return 0;
 FILE *f=fopen(path,"wbx");if(!f)return 0;int good=fwrite(raw,1,(size_t)n,f)==(size_t)n&&!ferror(f);
 if(fclose(f))good=0;if(good)djtt_media_sha256(raw,(size_t)n,hash);return good;
}
