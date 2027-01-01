/* Current native CAP evidence for the next owned launch generation.
 * Original rendering/input and all earlier transport meanings stay intact. */
#include "host.h"
#include "recomp/gen/recomp_types.h"
#include "djtt_native_cap_context.h"
#include "djtt_native_session.h"
#include "djtt_media_hash.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned ordinal;
static struct { unsigned valid,profile,source,pin,ordinal,menu;char token[65],request[65],nonce[65],profile_hash[65],bank[17];uint32_t users;unsigned char cache_reset; } current;
static int context_matches(unsigned profile,unsigned source,unsigned pin,unsigned n,const char *token,const char *request,const char *nonce,uint32_t users,int retained)
{
 DjttNativeSessionContext scope;
 if(!current.valid||profile!=current.profile||source!=current.source||pin!=current.pin||n!=current.ordinal||users!=current.users||
 !token||!request||!nonce||strcmp(token,current.token)||strcmp(request,current.request)||strcmp(nonce,current.nonce)||
 !djtt_native_session_context(profile,users,&scope)||scope.serial!=current.menu||strcmp(scope.bank,current.bank)||strcmp(scope.nonce,current.nonce))return 0;
 unsigned char bytes[0x5950];uint32_t p=users+0x177c+profile*0x5950;for(unsigned i=0;i<sizeof bytes;++i)bytes[i]=MEM8(p+i);
 /* Original 156B8 sets the transient cache-reset byte in each profile slot
  * during Battle setup. The prior result may retain that exact 0-to-1 change
  * across the shell bridge. Initial Map admission still hashes every byte. */
 if(retained&&current.cache_reset==0&&bytes[9]==1)bytes[9]=0;
 char hash[65];djtt_media_sha256(bytes,sizeof bytes,hash);return !strcmp(hash,current.profile_hash);
}
int djtt_native_cap_context_matches(unsigned profile,unsigned source,unsigned pin,unsigned n,const char *token,const char *request,const char *nonce,uint32_t users)
{return context_matches(profile,source,pin,n,token,request,nonce,users,0);}
int djtt_native_cap_context_retained(unsigned profile,unsigned source,unsigned pin,unsigned n,const char *token,const char *request,const char *nonce,uint32_t users)
{return context_matches(profile,source,pin,n,token,request,nonce,users,1);}
static int span(uint32_t p,unsigned n)
{return(p>=0x10000u&&p<=0x08000000u-n)||(p>=0x80010000u&&p<=0x88000000u-n);}
static int output(const char *root,unsigned n,const char *kind,const void *bytes,size_t size)
{
 char path[4096];int len=snprintf(path,sizeof path,"%s/contexts/cap-%04u-%s",root,n,kind);
 if(len<1||(size_t)len>=sizeof path)return 0;
 FILE*f=fopen(path,"wbx");if(!f)return 0;
 int ok=fwrite(bytes,1,size,f)==size;if(fclose(f))ok=0;return ok;
}
int djtt_native_cap_context_capture(unsigned profile,unsigned source,unsigned pin,const char *token,uint32_t users,int required)
{
 current.valid=0;
 DjttNativeSessionContext context;const char *root=getenv("RECOMP_DJTT_SESSION_ROOT");
 if(!root||!*root||!token||strlen(token)!=64||strspn(token,"0123456789abcdef")!=64||source>=24||pin>38||
    !djtt_native_session_context(profile,users,&context))return 0;
 uint32_t setup=MEM32(0x2fb1a8);uint64_t p=(uint64_t)users+0x177c+(uint64_t)profile*0x5950;
 if(!span(setup,0x1ad4)||MEM32(setup+4)!=users||p>0xffffffffu||!span((uint32_t)p,0x5950)||ordinal>=4096)return 0;
 unsigned char *bytes=malloc(0x5950+0x1ad4);if(!bytes)return 0;
 for(unsigned i=0;i<0x5950;++i)bytes[i]=MEM8((uint32_t)p+i);
 for(unsigned i=0;i<0x1ad4;++i)bytes[0x5950+i]=MEM8(setup+i);
 char profile_hash[65],setup_hash[65],request[65],text[512];
 djtt_media_sha256(bytes,0x5950,profile_hash);djtt_media_sha256(bytes+0x5950,0x1ad4,setup_hash);
 unsigned n=++ordinal;
 int len=snprintf(text,sizeof text,"DJCX1\n%s\n%u\n%s\n%u %u %u %u\n%s\n%s\n%s\n%s\n",context.bank,context.serial,context.nonce,profile,source,pin,n,context.name,token,profile_hash,setup_hash);
 int ok=len>0&&(size_t)len<sizeof text&&output(root,n,"profile.bin",bytes,0x5950)&&
  output(root,n,"setup.bin",bytes+0x5950,0x1ad4)&&output(root,n,"context.txt",text,(size_t)len);
 if(ok)current.cache_reset=bytes[9];
 free(bytes);if(!ok)return 0;
 djtt_media_sha256(text,(size_t)len,request);
 current.profile=profile;current.source=source;current.pin=pin;current.ordinal=n;current.menu=context.serial;current.users=users;
 memcpy(current.bank,context.bank,17);memcpy(current.nonce,context.nonce,65);memcpy(current.token,token,65);memcpy(current.request,request,65);memcpy(current.profile_hash,profile_hash,65);current.valid=1;
 fprintf(stderr,"[DJTT-NATIVE-CAP] CONTEXT menu=%u ordinal=%u profile=%u source=%u pin=%u nonce=%s token=%s request=%s; read-only native %s\n",context.serial,n,profile,source,pin,context.nonce,token,request,
         required?"required Crib entry":"Map confirmation");
 return 1;
}
