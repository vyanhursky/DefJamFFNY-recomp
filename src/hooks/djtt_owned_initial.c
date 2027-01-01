/* Persist the actual completed creator, without changing any guest profile byte. */
#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#ifdef __APPLE__
#define _DARWIN_C_SOURCE
#endif
#endif
#include "djtt_atomic_output.h"
#include "host.h"
#include "recomp/gen/recomp_types.h"
#include "djtt_owned_initial.h"
#include "djtt_crib_save_io.h"
#include "djtt_save_witness.h"
#include "djtt_native_hub.h"
#include "djtt_native_session.h"
#include "djtt_native_session_owner.h"
#include "djtt_media_hash.h"
#include "fe_inject.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned current_menu;
static int prepared,dispatched,complete,failed,waiting_native,bound_io,arming_io,native_complete;
static char request_hash[65],cache_hash[65],intent[65],current_nonce[65];
static int on(const char*k){const char*v=getenv(k);return v&&!strcmp(v,"1");}
static int refuse(const char*why)
{
 if(arming_io){djtt_crib_save_io_end();arming_io=0;}
 failed=1;fprintf(stderr,"[DJTT-INITIAL-SAVE] REFUSED menu=%u reason=%s\n",current_menu,why);return -1;
}
static int filename(char path[4096],unsigned menu,const char*kind)
{const char*root=getenv("RECOMP_DJTT_SESSION_ROOT");int n=root?snprintf(path,4096,"%s/initial-%u-%s",root,menu,kind):-1;return n>0&&n<4096;}
static int read_file(unsigned menu,const char*kind,char raw[512],size_t*size)
{char path[4096];if(!filename(path,menu,kind))return -1;FILE*f=fopen(path,"rb");if(!f)return 0;*size=fread(raw,1,512,f);int bad=ferror(f)||!feof(f);fclose(f);return bad?-1:1;}
static int output(unsigned menu,const char*kind,const void*bytes,size_t size)
{char path[4096];if(!filename(path,menu,kind))return 0;return djtt_atomic_output(path,bytes,size);}
static int span(uint32_t p,unsigned n){return(p>=0x10000u&&p<=0x08000000u-n)||(p>=0x80010000u&&p<=0x88000000u-n);}
static int queue_busy(void){return MEM8(0x39fcf8)||MEM8(0x39fcf9)||MEM8(0x39fcfa);}

static int emit_witness(int completed)
{
 const char *kind=completed?"native-complete":"dispatched";
 const char *fields=completed?"\"native_profile_write_closed\":true,\"native_file_flushed\":true,\"native_queue_idle\":true":
                             "\"signed_file_verified\":false";
 char file[64],row[512];
 snprintf(file,sizeof file,"%s.json",kind);
 int length=snprintf(row,sizeof row,
    "{\"schema\":\"djtt-owned-initial-%s-1\",\"request\":\"%s\",\"cache\":\"%s\",\"intent\":\"%s\","
    "\"original_save_dispatched\":true,%s}\n",kind,request_hash,cache_hash,intent,fields);
 return length>0&&(size_t)length<sizeof row&&
        (!bound_io||djtt_save_witness("initial-saves",intent,file,row,(size_t)length))&&
        output(current_menu,file,row,(size_t)length);
}

void djtt_owned_initial_observe(void)
{
 if(!arming_io||!dispatched||failed||queue_busy())return;
 if(!djtt_crib_save_io_completed()){refuse("initial-original-profile-write-unverified");return;}
 djtt_crib_save_io_end();arming_io=0;
 if(!emit_witness(1)){refuse("initial-native-completion-evidence");return;}
 native_complete=1;
}

int djtt_owned_initial_step(unsigned menu,const char*nonce)
{
 if(!on("RECOMP_DJTT_OWNED_INITIAL_SAVE"))return 1;
 if(!djtt_native_session_owned()||!menu||!nonce)return refuse("initial-save-domain");
 if(current_menu!=menu){if(arming_io||(current_menu&&menu<current_menu))return refuse("changed-initial-save-menu");current_menu=menu;prepared=dispatched=complete=failed=waiting_native=native_complete=0;bound_io=on("RECOMP_DJTT_PHONE_EVENTS");memcpy(current_nonce,nonce,65);}
 if(failed)return -1;if(strcmp(current_nonce,nonce))return refuse("changed-menu-nonce");
 DjttNativeSessionContext scope;uint32_t users;char token[65];
 if(!djtt_native_hub_owned_initial(menu,nonce,&scope,&users,token))return refuse("current-unfought-new-character");
 if(complete)return 1;
 char raw[512];size_t size=0;int status=read_file(menu,"request.txt",raw,&size);if(!status)return 0;
 DjttOwnedInitial p;char request[65];
 if(status<0||!djtt_owned_initial_parse(raw,size,&p))return refuse("initial-request-shape");djtt_media_sha256(raw,size,request);
 if(p.menu!=menu||p.profile!=scope.profile||strcmp(p.bank,scope.bank)||strcmp(p.nonce,scope.nonce)||strcmp(p.token,token))return refuse("initial-request-owner");
 if(prepared&&strcmp(request,request_hash))return refuse("changed-prepared-request");
 uint64_t address=(uint64_t)users+0x177c+(uint64_t)p.profile*0x5950;uint32_t profile=(uint32_t)address;
 if(address>0xffffffffu||!span(profile,0x5910)||MEM8(profile+8)!=1)return refuse("initial-profile-cache");
 if(!dispatched){
  unsigned char*cache=malloc(0x5910);if(!cache)return refuse("cache-allocation");for(unsigned i=0;i<0x5910;++i)cache[i]=MEM8(profile+i);char hash[65];djtt_media_sha256(cache,0x5910,hash);
  if(!prepared){
   char row[768];int n=snprintf(row,sizeof row,"{\"schema\":\"djtt-owned-initial-native-cache-1\",\"bank\":\"%s\",\"menu\":%u,\"nonce\":\"%s\",\"profile\":%u,\"token\":\"%s\",\"request\":\"%s\",\"cache\":\"%s\",\"guest_writes\":false,\"original_save_dispatched\":false}\n",p.bank,p.menu,p.nonce,p.profile,p.token,request,hash);
   int ok=n>0&&(size_t)n<sizeof row&&output(menu,"cache.bin",cache,0x5910)&&output(menu,"prepared.json",row,(size_t)n);free(cache);if(!ok)return refuse("exclusive-initial-evidence");
   memcpy(request_hash,request,65);memcpy(cache_hash,hash,65);prepared=1;fprintf(stderr,"[DJTT-INITIAL-SAVE] PREPARED menu=%u profile=%u request=%s cache=%s; no guest writes or Save\n",menu,p.profile,request,hash);return 0;
  }
  free(cache);if(strcmp(hash,cache_hash))return refuse("initial-cache-changed-before-save");
  status=read_file(menu,"authorize.txt",raw,&size);if(!status)return 0;DjttOwnedInitialAuthorization auth;
  if(status<0||!djtt_owned_initial_authorization_parse(raw,size,&auth)||strcmp(auth.request,request_hash)||strcmp(auth.cache,cache_hash))return refuse("initial-durable-authorization");
  memcpy(intent,auth.intent,65);
  if(bound_io&&queue_busy())return 0;
  if(!fe_inject_command("MemCard.QuerySave(story/crib.swf)")||(bound_io&&queue_busy()))return refuse("initial-original-query-save");
  if(bound_io){
   if(!djtt_crib_save_io_begin(scope.name))return refuse("initial-profile-observation");
   arming_io=1;
  }
  if(!fe_inject_command("MemCard.Save(story/crib.swf)")||(bound_io&&!queue_busy()))return refuse("initial-original-save-dispatch");
  if(!djtt_native_session_context(p.profile,users,&scope))return refuse("initial-save-retired-episode");
  if(!emit_witness(0))return refuse("initial-dispatch-evidence");
  dispatched=1;fprintf(stderr,"[DJTT-INITIAL-SAVE] DISPATCH menu=%u profile=%u request=%s intent=%s; original Save queued, no guest writes\n",menu,p.profile,request_hash,intent);return 0;
 }
 if(bound_io&&!native_complete)return 0;
 status=read_file(menu,"committed.txt",raw,&size);if(!status)return 0;DjttOwnedInitialCommit receipt;
 if(status<0||!djtt_owned_initial_commit_parse(raw,size,&receipt)||strcmp(receipt.binding.request,request_hash)||strcmp(receipt.binding.cache,cache_hash)||strcmp(receipt.binding.intent,intent))return refuse("initial-source-native-publication");
 /* Original D1620 clears the active flag only AFTER its final save UI
  * callbacks. A signed profile can exist while saveimage/preferences jobs
  * still own the creator frontend's string allocator. Never tear it down. */
 if(queue_busy()){
  if(!waiting_native)fprintf(stderr,"[DJTT-INITIAL-SAVE] WAIT menu=%u active=%u head=%u count=%u; actual native save completion still pending\n",menu,MEM8(0x39fcf8),MEM8(0x39fcf9),MEM8(0x39fcfa));
  waiting_native=1;return 0;
 }
 complete=1;fprintf(stderr,"[DJTT-INITIAL-SAVE] COMMITTED menu=%u profile=%u commit=%s native=%s; verified source/native initial pair\n",menu,p.profile,receipt.commit,receipt.native);return 1;
}

int djtt_owned_initial_ready(unsigned menu,const char*nonce)
{
 return !on("RECOMP_DJTT_OWNED_INITIAL_SAVE")||(complete&&!failed&&menu==current_menu&&nonce&&!strcmp(nonce,current_nonce));
}
