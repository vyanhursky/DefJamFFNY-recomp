/* Original user Save/Quit, paired before its original menu exit. No pad,
 * wallet, inventory, actor or native completion-flag writes. */
#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#ifdef __APPLE__
#define _DARWIN_C_SOURCE
#endif
#endif
#include "djtt_atomic_output.h"
#include "host.h"
#include "recomp/gen/recomp_types.h"
#include "djtt_owned_crib_save.h"
#include "djtt_crib_save_io.h"
#include "djtt_save_witness.h"
#include "djtt_phone_events.h"
#include "djtt_native_hub.h"
#include "djtt_native_session.h"
#include "djtt_native_session_owner.h"
#include "djtt_native_entry.h"
#include "djtt_media_hash.h"
#include "fe_inject.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
static unsigned ordinal;
static uint64_t deadline;
static int pending,dispatched,native_complete,complete,failed,exit_wanted,exiting,exit_dispatched,save_wanted;
static DjttOwnedCribSave request;
static DjttOwnedCribAuthorization authorized;
static DjttNativeSessionContext owner;
static unsigned char cache[0x5910];
static char request_hash[65],cache_hash[65];
static unsigned capture_sequence,save_sequence;
static char capture_digest[65],save_digest[65];
static int bound_events,arming_io;
static int autosave;

static int queue_busy(void)
{
 return MEM8(0x39fcf8)||MEM8(0x39fcf9)||MEM8(0x39fcfa);
}
static int on(const char*k){const char*v=getenv(k);return v&&!strcmp(v,"1");}
static int enabled(void){return on("RECOMP_DJTT_OWNED_CRIB_SAVE")&&djtt_native_session_owned();}
static void end_observation(void){if(arming_io){djtt_crib_save_io_end();arming_io=0;}}
static int refuse(const char*why){if(!failed)fprintf(stderr,"[DJTT-CRIB-SAVE] REFUSED reason=%s\n",why);failed=1;end_observation();return 0;}
static int path(char out[4096],const char*kind)
{const char*root=getenv("RECOMP_DJTT_SESSION_ROOT");int n=root?snprintf(out,4096,"%s/crib-save-%u-%u-%s",root,request.menu,request.ordinal,kind):-1;return n>0&&n<4096;}
static int output(const char*kind,const void*bytes,size_t size)
{char file[4096];if(!path(file,kind))return 0;return djtt_atomic_output(file,bytes,size);}
/* V2 witnesses are persisted next to hashed intents, not in an ephemeral
 * runtime folder. The worker validates the witness bindings before commit. */
static int witness(const char*kind,const void*bytes,size_t size)
{
 return !on("RECOMP_DJTT_PHONE_EVENTS")||djtt_save_witness("crib-saves",authorized.intent,kind,bytes,size);
}
static int read_file(const char*kind,char raw[512],size_t*size)
{char file[4096];if(!path(file,kind))return -1;FILE*f=fopen(file,"rb");if(!f)return 0;*size=fread(raw,1,512,f);int bad=ferror(f)||!feof(f);fclose(f);return bad?-1:1;}
static int span(uint32_t p,unsigned n){return(p>=0x10000u&&p<=0x08000000u-n)||(p>=0x80010000u&&p<=0x88000000u-n);}
static int same_scope(const DjttNativeSessionContext*v,const char*token)
{return v->serial==owner.serial&&v->profile==owner.profile&&!strcmp(v->bank,owner.bank)&&!strcmp(v->nonce,owner.nonce)&&!strcmp(v->name,owner.name)&&!strcmp(token,request.token);}
static int persistent_matches(uint32_t p)
{
 for(unsigned i=12;i<sizeof cache;++i){if(i>=0x18a&&i<0x4d8a)continue;if(MEM8(p+i)!=cache[i])return 0;}return 1;
}
static int command_is(const char*text,const char*expected)
{
 if(!text)return 0;char compact[192];unsigned n=0;
 for(;*text;++text){if(isspace((unsigned char)*text))continue;if(n+1>=sizeof compact)return 0;compact[n++]=(char)tolower((unsigned char)*text);}compact[n]=0;return !strcmp(compact,expected);
}
static int begin_save(int in_place)
{
 if(!enabled()||!djtt_native_session_save_active())return !in_place;
 if(failed||djtt_native_hub_required_pending())return 0;
 DjttNativeSessionContext scope;uint32_t users;char token[65];
 if(!djtt_native_hub_owned_crib(&scope,&users,token,in_place?2:0))return refuse("Save-current-owned-frontend");
 if(pending&&!complete)return autosave==in_place&&same_scope(&scope,token);
 if(ordinal>=4096)return refuse("Save-Yes-ordinal-bound");
 uint64_t address=(uint64_t)users+0x177c+(uint64_t)scope.profile*0x5950;uint32_t p=(uint32_t)address;
 if(address>0xffffffffu||!span(p,sizeof cache)||MEM8(p+8)!=1)return refuse("Save-Yes-profile-cache");
 memset(&request,0,sizeof request);request.menu=scope.serial;request.profile=scope.profile;request.ordinal=++ordinal;memcpy(request.bank,scope.bank,17);memcpy(request.nonce,scope.nonce,65);memcpy(request.token,token,65);owner=scope;
 for(unsigned i=0;i<sizeof cache;++i)cache[i]=MEM8(p+i);djtt_media_sha256(cache,sizeof cache,cache_hash);
 bound_events=on("RECOMP_DJTT_PHONE_EVENTS");
 const char *process=getenv("RECOMP_DJTT_SESSION_NONCE");
 if(bound_events&&(!process||strlen(process)!=64||!djtt_phone_boundary(&capture_sequence,capture_digest)))
  return refuse("Save-Yes-phone-event-boundary");
 char raw[512],event_fields[220]="";
 int n=snprintf(raw,sizeof raw,"%s\n%s\n%u\n%s\n%u %u\n%s\n",bound_events?"DJFR2":"DJFR1",
                request.bank,request.menu,request.nonce,request.profile,request.ordinal,request.token);
 if(n<1||(size_t)n>=sizeof raw)return refuse("Save-Yes-request-extent");
 if(bound_events){
  int extra=snprintf(raw+n,sizeof raw-(size_t)n,"%s\n%u %s\n",process,capture_sequence,capture_digest);
  if(extra<1||(size_t)extra>=sizeof raw-(size_t)n)return refuse("Save-Yes-event-request-extent");
  n+=extra;
  snprintf(event_fields,sizeof event_fields,",\"event_process\":\"%s\",\"event_sequence\":%u,\"event_digest\":\"%s\"",
           process,capture_sequence,capture_digest);
 }
 djtt_media_sha256(raw,(size_t)n,request_hash);
 if(!output("request.txt",raw,(size_t)n)||!output("cache.bin",cache,sizeof cache))return refuse("Save-Yes-exclusive-capture");
 char row[1000];n=snprintf(row,sizeof row,"{\"schema\":\"djtt-owned-crib-save-native-cache-1\",\"bank\":\"%s\",\"menu\":%u,\"nonce\":\"%s\",\"profile\":%u,\"ordinal\":%u,\"token\":\"%s\",\"request\":\"%s\",\"cache\":\"%s\",\"guest_writes\":false,\"original_save_dispatched\":false%s}\n",request.bank,request.menu,request.nonce,request.profile,request.ordinal,request.token,request_hash,cache_hash,event_fields);
 if(n<1||(size_t)n>=sizeof row||!output("prepared.json",row,(size_t)n))return refuse("Save-Yes-exclusive-receipt");
 deadline=djtt_pending_clock_ms()+60000u;
 autosave=in_place;
 pending=1;dispatched=native_complete=complete=exit_wanted=exit_dispatched=save_wanted=0;memset(&authorized,0,sizeof authorized);
 fprintf(stderr,"[DJTT-CRIB-SAVE] CAPTURED menu=%u ordinal=%u profile=%u token=%s request=%s cache=%s; %s, no guest writes or Save\n",request.menu,request.ordinal,request.profile,request.token,request_hash,cache_hash,in_place?"Map purchase autosave":"original Save-Yes");return 1;
}
int djtt_owned_crib_save_begin(void){return begin_save(0);}
int djtt_owned_crib_autosave_begin(void){return begin_save(1);}
int djtt_owned_crib_save_hold_exit(const char*text)
{
 if(!enabled()||!pending||autosave||exiting||!djtt_native_session_save_pending(owner.serial,owner.profile,owner.bank,owner.nonce)||!command_is(text,"game.startmainmenu(3)"))return 0;
 if(exit_dispatched)return 1;
 if(!exit_wanted)fprintf(stderr,"[DJTT-CRIB-SAVE] EXIT-PENDING menu=%u ordinal=%u; original exit waits for paired save\n",request.menu,request.ordinal);
 exit_wanted=1;return 1;
}
int djtt_owned_crib_save_command(const char*text)
{
 if(djtt_owned_crib_save_hold_exit(text))return 1;
 if(!enabled()||!pending||autosave||!djtt_native_session_save_pending(owner.serial,owner.profile,owner.bank,owner.nonce)||!command_is(text,"memcard.save(story/crib.swf)"))return 0;
 if(!save_wanted)fprintf(stderr,"[DJTT-CRIB-SAVE] SAVE-PENDING menu=%u ordinal=%u; original Save callback held for durable authorization\n",request.menu,request.ordinal);
 save_wanted=1;return 1;
}
static int observation_ready(void)
{
 return enabled()&&pending&&!failed&&
        djtt_native_session_save_pending(owner.serial,owner.profile,owner.bank,owner.nonce);
}

static int save_witness(const char *filename, int completed)
{
 char event_fields[125]="";
 const char *write_field=completed&&bound_events?",\"native_profile_write_closed\":true,\"native_file_flushed\":true":"";
 const char *queue_fields=completed?",\"native_queue_observed\":true,\"native_queue_idle\":true":"";
 const char *kind=completed?"native-complete":"dispatched";
 if(bound_events)
  snprintf(event_fields,sizeof event_fields,",\"event_sequence\":%u,\"event_digest\":\"%s\"",
           save_sequence,save_digest);
 char row[700];
 int n=snprintf(row,sizeof row,
      "{\"schema\":\"djtt-owned-crib-save-%s-%d\",\"request\":\"%s\",\"cache\":\"%s\","
      "\"intent\":\"%s\",\"original_save_dispatched\":true%s%s%s}\n",
      kind,bound_events?(completed?3:2):1,request_hash,cache_hash,authorized.intent,event_fields,queue_fields,write_field);
 return n>0&&(size_t)n<sizeof row&&witness(filename,row,(size_t)n)&&output(filename,row,(size_t)n);
}

void djtt_owned_crib_save_observe(void)
{
 if(!observation_ready()||!dispatched||native_complete||queue_busy())return;
 if(bound_events&&!djtt_crib_save_io_completed()){refuse("original-Save-profile-write-unverified");return;}
 end_observation();
 if(!save_witness("native-complete.json",1)){refuse("original-Save-completion-receipt");return;}
 native_complete=1;
 fprintf(stderr,"[DJTT-CRIB-SAVE] NATIVE-IDLE menu=%u ordinal=%u; original save queue completed without guest writes\n",request.menu,request.ordinal);
}

void djtt_owned_crib_save_tick(void)
{
 if(!observation_ready())return;
 if(!complete&&djtt_pending_clock_ms()>=deadline){refuse("worker-Save-response-timeout; original exit remains held");return;}
 char raw[512];size_t size=0;int status;
 if(!dispatched){
  if(!save_wanted&&!autosave)return;
  status=read_file("authorize.txt",raw,&size);if(!status)return;DjttOwnedCribAuthorization auth;
  if(status<0||!djtt_owned_crib_authorization_parse(raw,size,&auth)||strcmp(auth.request,request_hash)||strcmp(auth.cache,cache_hash)){refuse("durable-authorization");return;}
  DjttNativeSessionContext scope;uint32_t users;char token[65];
  if(!djtt_native_hub_owned_crib(&scope,&users,token,autosave?2:1)||!same_scope(&scope,token)){refuse("Save-current-saving-scope");return;}
  uint64_t address=(uint64_t)users+0x177c+(uint64_t)request.profile*0x5950;uint32_t p=(uint32_t)address;
  if(address>0xffffffffu||!span(p,sizeof cache)||!persistent_matches(p)){refuse("persistent-cache-changed-before-Save");return;}
  if(bound_events){
   unsigned sequence;char chain[65];
   if(!djtt_phone_boundary(&sequence,chain)||sequence!=capture_sequence||strcmp(chain,capture_digest)){
    refuse("phone-event-stream-changed-before-Save");return;
   }
  }
  /* Wait out unrelated work and distinguish QuerySave from Save admission. */
  if(queue_busy())return;
  if(!fe_inject_command(autosave?"MemCard.QuerySave(battle/chsVenue.swf)":"MemCard.QuerySave(story/crib.swf)")||queue_busy()){
   refuse("original-QuerySave-dispatch");return;
  }
  authorized=auth;
  if(bound_events){
   if(!djtt_crib_save_io_begin(owner.name)){refuse("original-Save-profile-observation");return;}
   arming_io=1;
  }
  /* Work appearing here makes dispatch durable. Only the exact profile I/O
   * witness can certify successful completion of the current protocol. */
  if(!fe_inject_command(autosave?"MemCard.Save(battle/chsVenue.swf)":"MemCard.Save(story/crib.swf)")||!queue_busy()){
   refuse("original-Save-admission");return;
  }
  if(!djtt_phone_event(&owner,request.token,"save",request.ordinal,0,authorized.intent)||
     (bound_events&&(!djtt_phone_boundary(&save_sequence,save_digest)||save_sequence!=capture_sequence+1))){
   refuse("original-Save-event");return;
  }
  if(!save_witness("dispatched.json",0)){refuse("original-Save-dispatch-receipt");return;}
  dispatched=1;
  fprintf(stderr,"[DJTT-CRIB-SAVE] DISPATCHED menu=%u ordinal=%u intent=%s; original QuerySave/Save queued once\n",request.menu,request.ordinal,authorized.intent);
  return;
 }
 djtt_owned_crib_save_observe();
 if(!native_complete||failed)return;
 if(!complete){
  status=read_file("committed.txt",raw,&size);if(!status)return;DjttOwnedCribCommit receipt;
  if(status<0||!djtt_owned_crib_commit_parse(raw,size,&receipt)||memcmp(&receipt.binding,&authorized,sizeof authorized)){refuse("source-native-publication");return;}
  if(queue_busy())return;
  if(autosave){
   char capsule[4096];
   if(!path(capsule,"capsule.txt")||!djtt_native_hub_adopt_autosave(capsule,request.token,receipt.binding.checkpoint)){
    refuse("purchase-autosave-capsule");return;
   }
  }
  complete=1;fprintf(stderr,"[DJTT-CRIB-SAVE] COMMITTED menu=%u ordinal=%u commit=%s native=%s checkpoint=%s; verified source/native user save\n",request.menu,request.ordinal,receipt.commit,receipt.native,receipt.binding.checkpoint);
 }
 if(exit_wanted&&!exit_dispatched){
  if(!djtt_phone_event(&owner,request.token,"exit",request.ordinal,0,authorized.intent)){refuse("original-exit-event");return;}
  exiting=1;exit_dispatched=1;djtt_native_entry_note_call("Game.StartMainMenu(3)");
  int ok=fe_inject_command("Game.StartMainMenu(3)");exiting=0;exit_wanted=0;
  if(!ok)refuse("original-deferred-exit");
 }
}
int djtt_owned_crib_save_ready(void){return !enabled()||!pending||!djtt_native_session_save_pending(owner.serial,owner.profile,owner.bank,owner.nonce)||(complete&&!failed);}
