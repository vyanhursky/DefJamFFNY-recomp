/* Credit an original-source checked result once, then use original native Save.
 * QA-only until paired publication/recovery and native Crib return are qualified.
 * No actor, result, inventory, style, native Story progression or pad writes. */
#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#ifdef __APPLE__
#define _DARWIN_C_SOURCE
#endif
#endif
#include "djtt_atomic_output.h"
#include "djtt_crib_save_io.h"
#include "djtt_native_session_owner.h"
#include "djtt_save_witness.h"
#include "host.h"
#include "recomp/gen/recomp_types.h"
#include "djtt_owned_wallet.h"
#include "djtt_native_hub.h"
#include "djtt_native_session.h"
#include "djtt_media_hash.h"
#include "fe_inject.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static int prepared,applied,failed,observing_save;
static unsigned current_match;
static char settlement[65];
static char prepared_request[65],prepared_before[65],prepared_after[65];
static char applied_request[65];
static DjttOwnedWallet applied_value;
static int on(const char*k){const char*v=getenv(k);return v&&!strcmp(v,"1");}
static int refuse(const char*why){failed=1;fprintf(stderr,"[DJTT-OWNED-WALLET] REFUSED reason=%s\n",why);return -1;}
static int file_hash(const char*root,const char*leaf,size_t exact,size_t maximum,const char*expected)
{
 char path[4096];int n=snprintf(path,sizeof path,"%s/%s",root,leaf);if(n<1||(size_t)n>=sizeof path)return 0;
 FILE*f=fopen(path,"rb");if(!f)return 0;unsigned char*bytes=malloc(maximum+1);if(!bytes){fclose(f);return 0;}
 size_t size=fread(bytes,1,maximum+1,f);int ok=!ferror(f)&&size<=maximum&&(!exact||size==exact);fclose(f);
 char hash[65];if(ok)djtt_media_sha256(bytes,size,hash);free(bytes);return ok&&!strcmp(hash,expected);
}
static int output(const char*root,const char*leaf,const void*bytes,size_t size)
{
 char path[4096];int n=snprintf(path,sizeof path,"%s/%s",root,leaf);if(n<1||(size_t)n>=sizeof path)return 0;
 return djtt_atomic_output(path,bytes,size);
}
static int span(uint32_t p,unsigned n){return(p>=0x10000u&&p<=0x08000000u-n)||(p>=0x80010000u&&p<=0x88000000u-n);}
static int queue_busy(void){return MEM8(0x39fcf8)||MEM8(0x39fcf9)||MEM8(0x39fcfa);}
void djtt_owned_wallet_observe(void)
{
 if(!observing_save||queue_busy())return;
 int complete=djtt_crib_save_io_completed();
 djtt_crib_save_io_end();observing_save=0;
 if(!complete){refuse("result-profile-write-or-close");return;}
 char row[640];
 int size=snprintf(row,sizeof row,
   "{\"schema\":\"djtt-owned-result-native-complete-1\",\"intent\":\"%s\",\"request\":\"%s\","
   "\"cache_before\":\"%s\",\"cache_after\":\"%s\",\"native_profile_write_closed\":true,"
   "\"native_file_flushed\":true,\"native_queue_idle\":true}\n",
   settlement,applied_request,prepared_before,prepared_after);
 if(size<1||(size_t)size>=sizeof row||
    !djtt_save_witness("settlements",settlement,"native-complete.json",row,(size_t)size)){
  refuse("result-checked-close-witness");return;
 }
 fprintf(stderr,"[DJTT-OWNED-WALLET] NATIVE-COMPLETE match=%u settlement=%s; original native save checked and idle\n",
         applied_value.match,settlement);
}
int djtt_owned_wallet_next_round(unsigned parent)
{
 if(!djtt_native_session_compound()||!parent||current_match!=parent||failed||prepared||applied||observing_save)
  return 0;
 ++current_match;
 return 1;
}
static void store(unsigned char*p,unsigned value){for(unsigned i=0;i<4;++i)p[i]=(unsigned char)(value>>(8*i));}
int djtt_owned_wallet_step(void)
{
 const int checked=djtt_native_session_combat();
 if((!checked&&!on("RECOMP_TEST_OBSERVATIONS"))||!on("RECOMP_DJTT_OWNED_WALLET")||!on("RECOMP_DJTT_OWNED_CAP_PREFIGHT"))return 0;
 if(failed)return -1;
 DjttNativeOwnedMatch match;DjttNativeSessionContext scope;
 const char*path=getenv("RECOMP_DJTT_OWNED_WALLET_REQUEST");
 const char*root=getenv("RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR"),*evidence_root=root;
 const char*auth=getenv("RECOMP_DJTT_OWNED_WALLET_AUTH");
 char request_path[4096],auth_path[4096],epoch_root[4096];
 if(checked){
  if(!djtt_native_hub_owned_match(&match))return 0;
  if(current_match!=match.match){
   if(observing_save||(current_match&&(!applied||match.match!=current_match+1)))return refuse("overlapping-settlement-epoch");
   current_match=match.match;prepared=applied=0;
  }
  if(!djtt_owned_epoch_file(request_path,sizeof request_path,root,match.match,"request.txt")||
     !djtt_owned_epoch_file(auth_path,sizeof auth_path,root,match.match,"authorize.txt")||
     !djtt_owned_epoch_file(epoch_root,sizeof epoch_root,root,match.match,"."))return refuse("result-epoch-path");
  path=request_path;auth=auth_path;evidence_root=epoch_root;
 }
 if(!path||!*path||!root||!*root)return 0;
 FILE*f=fopen(path,"rb");if(!f)return 0;char raw[1024],request[65];size_t size=fread(raw,1,sizeof raw,f);int bad=ferror(f)||!feof(f);fclose(f);DjttOwnedWallet p;
 if(bad||!djtt_owned_wallet_parse(raw,size,&p))return refuse("request-shape");djtt_media_sha256(raw,size,request);
 if(applied)return !strcmp(request,applied_request)?1:refuse("different-request-after-credit");
 if(prepared&&strcmp(request,prepared_request))return refuse("changed-prepared-request");
 if(!checked&&!djtt_native_hub_owned_match(&match))return 0;
 if(!djtt_native_session_context(p.profile,match.users,&scope)||scope.serial!=p.menu||strcmp(scope.bank,p.bank)||strcmp(scope.nonce,p.nonce)||
 match.match!=p.match||match.profile!=p.profile||strcmp(match.token,p.token)||strcmp(match.plan,p.plan))return refuse("current-owner-or-match");
 static const char *kinds[]={"initial","result","summary"};
 static const unsigned sizes[]={10960,20416,2640};
 const char *hashes[]={p.initial,p.result,p.summary};
 for(unsigned i=0;i<3;++i){
  char leaf[48];snprintf(leaf,sizeof leaf,"match-%04u-%s.bin",p.match,kinds[i]);
  if(!file_hash(root,leaf,sizes[i],sizes[i],hashes[i]))return refuse("original-capture-hash");
 }
 if(!file_hash(evidence_root,"owned-wallet-source-receipt.json",0,131072,p.receipt))return refuse("source-receipt");
 uint64_t address=(uint64_t)match.users+0x177c+(uint64_t)p.profile*0x5950;uint32_t profile=(uint32_t)address;
 if(address>0xffffffffu||!span(profile,0x5910)||MEM8(profile+8)!=1||MEM32(profile+0x20)!=p.cash_before||MEM32(profile+0x28)!=p.dp_before)return refuse("native-before-wallet");
 unsigned char*before=malloc(2*0x5910);if(!before)return refuse("snapshot-allocation");unsigned char*after=before+0x5910;
 for(unsigned i=0;i<0x5910;++i)before[i]=MEM8(profile+i);memcpy(after,before,0x5910);store(after+0x20,p.cash_after);store(after+0x28,p.dp_after);
 char left[65],right[65];djtt_media_sha256(before,0x5910,left);djtt_media_sha256(after,0x5910,right);
 int ok=1;
 if(!prepared){
  ok=output(evidence_root,"owned-wallet-before.bin",before,0x5910)&&output(evidence_root,"owned-wallet-proposed-after.bin",after,0x5910);
  char row[512];int count=snprintf(row,sizeof row,"{\"schema\":\"djtt-owned-native-wallet-prepared-1\",\"request\":\"%s\",\"native_before\":\"%s\",\"native_proposed_after\":\"%s\",\"guest_writes\":false,\"original_save_dispatched\":false}\n",request,left,right);
  ok=ok&&count>0&&(size_t)count<sizeof row&&output(evidence_root,"owned-wallet-prepared.json",row,(size_t)count);
  free(before);if(!ok)return refuse("exclusive-wallet-evidence");
  memcpy(prepared_request,request,65);memcpy(prepared_before,left,65);memcpy(prepared_after,right,65);prepared=1;
  fprintf(stderr,"[DJTT-OWNED-WALLET] PREPARED match=%u request=%s; no guest writes or Save, durable source authorization required\n",p.match,request);return 0;
 }
 free(before);if(strcmp(left,prepared_before)||strcmp(right,prepared_after))return refuse("native-cache-changed-after-prepare");
 f=auth&&*auth?fopen(auth,"rb"):NULL;if(!f)return 0;
 char authorized[320],expected[256];size_t count=fread(authorized,1,sizeof authorized,f);bad=ferror(f)||!feof(f);fclose(f);
 int extent=snprintf(expected,sizeof expected,"DJWA%u\n%s\n%s\n%s\n",checked?2u:1u,request,left,right);
 if(bad||extent<1||count!=(size_t)extent+(checked?65u:0u)||memcmp(authorized,expected,(size_t)extent))
  return refuse("durable-source-authorization");
 if(checked){
  const char *operation=authorized+extent;
  if(operation[64]!='\n')return refuse("durable-settlement-id");
  for(unsigned i=0;i<64;++i)
   if(!strchr("0123456789abcdef",operation[i])||!operation[i])return refuse("durable-settlement-id");
  memcpy(settlement,operation,64);settlement[64]=0;
  if(queue_busy())return 0;
 }
 MEM32(profile+0x20)=p.cash_after;MEM32(profile+0x28)=p.dp_after;
 /* The original dispatcher queues the native profile, image and preferences. */
 if(!fe_inject_command("MemCard.QuerySave(story/crib.swf)")||(checked&&queue_busy())){
  MEM32(profile+0x20)=p.cash_before;MEM32(profile+0x28)=p.dp_before;
  return refuse("original-query-save");
 }
 if(checked&&!djtt_crib_save_io_begin(scope.name)){
  MEM32(profile+0x20)=p.cash_before;MEM32(profile+0x28)=p.dp_before;
  return refuse("result-profile-observation");
 }
 if(!fe_inject_command("MemCard.Save(story/crib.swf)")||(checked&&!queue_busy())){
  if(checked)djtt_crib_save_io_end();
  MEM32(profile+0x20)=p.cash_before;MEM32(profile+0x28)=p.dp_before;
  return refuse("original-save-dispatch");
 }
 applied_value=p;memcpy(applied_request,request,65);observing_save=checked;
 if(!djtt_native_session_context(p.profile,match.users,&scope))return refuse("save-retired-current-episode");
 char ack[2048];int n=snprintf(ack,sizeof ack,"{\"schema\":\"djtt-owned-native-wallet-applied-1\",\"menu\":%u,\"profile\":%u,\"match\":%u,\"bank\":\"%s\",\"nonce\":\"%s\",\"request\":\"%s\",\"plan\":\"%s\",\"initial\":\"%s\",\"result\":\"%s\",\"summary\":\"%s\",\"source_receipt\":\"%s\",\"next_hub\":\"%s\",\"native_before\":\"%s\",\"native_proposed_after\":\"%s\",\"cash_before\":%u,\"cash_after\":%u,\"dp_before\":%u,\"dp_after\":%u,\"original_save_dispatched\":true,\"signed_save_verified\":false,\"source_save_published\":false}\n",p.menu,p.profile,p.match,p.bank,p.nonce,request,p.plan,p.initial,p.result,p.summary,p.receipt,p.next,left,right,p.cash_before,p.cash_after,p.dp_before,p.dp_after);
 if(n<1||(size_t)n>=sizeof ack||!output(evidence_root,"owned-wallet-applied.json",ack,(size_t)n))return refuse("applied-receipt-create");
 applied=1;fprintf(stderr,"[DJTT-OWNED-WALLET] APPLIED match=%u menu=%u profile=%u request=%s cash=%u:%u dp=%u:%u; original Save queued, signed file/source publication still unverified\n",p.match,p.menu,p.profile,request,p.cash_before,p.cash_after,p.dp_before,p.dp_after);return 1;
}

int djtt_owned_wallet_applied(DjttOwnedWallet*out,char request[65])
{
 if(!out||!request||!applied||failed||(!djtt_native_session_combat()&&!on("RECOMP_TEST_OBSERVATIONS"))||!on("RECOMP_DJTT_OWNED_WALLET"))return 0;
 *out=applied_value;memcpy(request,applied_request,65);return 1;
}
