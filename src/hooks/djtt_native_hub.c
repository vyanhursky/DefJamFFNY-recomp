/* Native DJFFNY Message Center backed by a read-only DJTT data capsule.
 * Default-off. Campaign state, script files and results are unchanged;
 * selected loaded flags survive handoffs and cold entry uses the original
 * native outfit-derived profile cache refresh.
 * Native navigation/cameras/art remain the original frontend. */
#include "host.h"
#include "recomp/gen/recomp_types.h"
#include "guest_call.h"
#include "djtt_native_hub.h"
#include "djtt_phone_events.h"
#include "djtt_native_runtime.h"
#include "djtt_native_new_game.h"
#include "djtt_native_shop_probe.h"
#include "djtt_native_cap_context.h"
#include "djtt_owned_wallet.h"
#include "djtt_owned_return.h"
#include "djtt_owned_crib_save.h"
#include "djtt_owned_initial.h"
#include "djtt_native_session.h"
#include "djtt_native_session_owner.h"
#include "kernel/kernel.h"
#include "djtt_native_character_setup.h"
#include "djtt_native_story_next.h"
#include "djtt_native_compound_next.h"
#include "djtt_native_source_next.h"
#include "djtt_native_source_compound.h"
#include "djtt_native_cap_chain.h"
#include "recorder.h"
#include "fe_inject.h"
#include "djtt_campaign_protocol.h"
#include "djtt_venue_runtime.h"
#include "djtt_media_hash.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
extern void sub_00029680(void);
extern void sub_000602C0(void);
extern void sub_0001FC10(void);
extern void sub_0001E690(void);
extern void sub_0004C130(void);
extern void sub_0004C060(void);
extern void sub_00014C20(void);
extern int xbox_HostInputUiActive(void);
extern void xbox_NoteAnchorEvent(const char *text);
static int mode=-1,loaded,confirmed,refused;
static int source_crib_entered;
static unsigned required_event,required_pin,required_active_serial;
static char admitted_required_token[65];
static volatile LONG transition_state;
static unsigned save_requested_serial,exit_probe_serial,crib_return_serial;
unsigned djtt_native_transition_state(void) { return (unsigned)InterlockedCompareExchange(&transition_state,0,0); }
static unsigned cursor,venue_cursor,read_changes;
static int selected_source=-1,marked,map_active;
static int autosave_venue=-1;
static char settled_hub_token[65];
static uint32_t buffer;
static unsigned active_serial,returned_serial,transport_version,native_bound_serial;
static char active_plan_hash[65],consumed_launch[65],consumed_return[65];
static unsigned input_serial,input_port,input_frontend;
static unsigned profile_result_isolation_serial;
static uint32_t input_setup,departing_story_flow;
static unsigned preserved_cleanup,preserved_profile_cache;
static unsigned direct_finish_serial;
static uint32_t selected_users;
static char automatic_exiting[65];
static char compound_lineup[65];
static unsigned compound_stage,compound_count,compound_protocol;
static int automatic_shell_ready;
static uint32_t automatic_departing_flow;
static unsigned automatic_cache_kept;
static char physical_capsule_hash[65];
static unsigned physical_serial;
static DjttCampaignPhysical physical_claim;
static void physical_retire(unsigned serial);
static DjttNativeHub hub;
static DjttNativeEntry pending_entry;
static int entry_mode,entry_shell_ready;
static unsigned new_character_serial;
static char new_character_nonce[65];
static unsigned story_next_serial;
static int appearance_span(uint32_t p,unsigned n);
int djtt_native_hub_source_phone(void)
{ return mode==1&&loaded&&!refused&&confirmed&&(hub.version==3||(hub.version==4&&djtt_native_session_owned())); }
int djtt_native_hub_named_map(void)
{
 int active=djtt_native_session_owned()&&mode==1&&loaded&&!refused&&confirmed&&hub.version==4;
 static unsigned seen;unsigned bit=1u<<(active?1:0);
 if(djtt_native_session_owned()&&!(seen&bit)){seen|=bit;fprintf(stderr,"[DJTT-NAMED-MAP] active=%d profile=%u; read-only presentation query\n",active,hub.profile);}
 return active;
}
static int enabled(void)
{
 if(mode<0){const char *p=getenv("RECOMP_DJTT_NATIVE_HUB"),*q=getenv("RECOMP_DJTT_NATIVE_ENTRY");mode=(p&&*p)||(q&&*q)?1:0;}
 return mode;
}
static void refuse(const char *why)
{
 InterlockedExchange(&transition_state,0);
 if(!refused)fprintf(stderr,"[DJTT-NATIVE-HUB-REFUSE] %s\n",why);refused=1;
}
static int bounded_proof_hash(const char *path,const char *expected)
{
 if(!path||!*path)return 0;
 FILE *f=fopen(path,"rb");if(!f)return 0;
 char *data=malloc(65537);if(!data){fclose(f);return 0;}
 size_t n=fread(data,1,65537,f);int bad=ferror(f);fclose(f);char hash[65];
 if(!bad&&n&&n<=65536)djtt_media_sha256(data,n,hash);free(data);
 return !bad&&n&&n<=65536&&!strcmp(hash,expected);
}
static int phone_archive(const DjttNativeHub *value)
{
 if(value->version<3)return 1;
 /* The research harness mounts a private DJTT-only shadow at ./game.
  * Refuse V3 against the stock three-field phone movie, rather than silently
  * displaying a mismatched portrait. No host file is changed by this adapter. */
 xbox_host_char location[MAX_PATH];
 if(!xbox_translate_path("\\Device\\Cdrom0\\screens\\screens.viv",location,MAX_PATH))return 0;
#ifdef _WIN32
 FILE *f=_wfopen(location,L"rb");
#else
 FILE *f=fopen(location,"rb");
#endif
 if(!f)return 0;
 if(fseek(f,0,SEEK_END)){fclose(f);return 0;}long size=ftell(f);
 if(size<=0||size>256*1024*1024||fseek(f,0,SEEK_SET)){fclose(f);return 0;}
 char *bytes=malloc((size_t)size);if(!bytes){fclose(f);return 0;}
 int ok=fread(bytes,1,(size_t)size,f)==(size_t)size&&!ferror(f);fclose(f);char hash[65];
 if(ok){djtt_media_sha256(bytes,(size_t)size,hash);ok=!strcmp(hash,value->archive_hash);}free(bytes);return ok;
}
/* Admit the verified current New character before its first native Crib.
 * No filename is preloaded behind the picker. Existing active/failed Hub state
 * refuses this separate route instead of being reset into another episode. */
static void phone_event(const char *kind,unsigned a,unsigned b,const char *hash)
{
 DjttNativeSessionContext owner;
 if(djtt_native_session_phone_owner(&owner)&&
    !djtt_phone_event(&owner,hub.token,kind,a,b,hash))
  refuse("native phone event publication");
}
int djtt_native_hub_attach_new_character(const DjttNativeNewHub *r,const char *capsule,size_t size,uint32_t users)
{
 if(!r||!capsule||size>DJTT_NATIVE_HUB_LIMIT||mode>0||loaded||confirmed||refused||entry_mode||active_serial||returned_serial||
    native_bound_serial||input_serial||new_character_serial||djtt_native_transition_state()||
    !djtt_native_new_game_context_matches(r,users))return 0;
 char hash[65];djtt_media_sha256(capsule,size,hash);if(strcmp(hash,r->capsule_hash))return 0;
 DjttNativeHub *next=malloc(sizeof *next);if(!next)return 0;
 int ok=djtt_native_hub_parse(capsule,size,next)&&(next->version==3||(next->version==4&&djtt_native_session_owned()))&&next->profile==r->profile&&
  !strcmp(next->token,r->token)&&phone_archive(next);
 if(ok&&djtt_native_session_owned())ok=djtt_native_session_adopt_new(r,users);
 if(ok){
  hub=*next;mode=1;loaded=confirmed=1;selected_users=users;new_character_serial=r->serial;
  memcpy(new_character_nonce,r->nonce,65);memcpy(physical_capsule_hash,hash,65);
  fprintf(stderr,"[DJTT-NATIVE-HUB] loaded token=%s profile=%u messages=%u read-only=1\n",hub.token,hub.profile,hub.count);
  fprintf(stderr,"[DJTT-NATIVE-HUB] PHONE version=%u archive=%s sender-fields=4\n",hub.version,hub.archive_hash);
  fprintf(stderr,"[DJTT-NATIVE-HUB] bound native profile=%u\n",hub.profile);
  phone_event("bind",hub.version,hub.count,hub.archive_hash);
  fprintf(stderr,"[DJTT-NEW-HUB] ATTACHED serial=%u nonce=%s token=%s profile=%u; current native New character, no fight\n",r->serial,r->nonce,hub.token,hub.profile);
 }
 free(next);return ok;
}
/* Only the observed Save/Quit of the specifically settled owned result may
 * retire these host markers. Legacy result/protocol serial caches stay intact. */
static unsigned retired_owned_match;
static int owned_settled_retirement(unsigned serial,const char*nonce)
{
 return hub.version==4&&active_serial&&returned_serial==active_serial&&input_serial==active_serial&&native_bound_serial==active_serial&&!entry_mode&&
 !djtt_native_transition_state()&&djtt_owned_return_retirement(settled_hub_token,hub.profile,serial,nonce);
}
static void retire_owned_markers(void)
{
 if(djtt_native_session_combat())retired_owned_match=active_serial;
 settled_hub_token[0]=0;
 active_serial=returned_serial=input_serial=native_bound_serial=0;
 /* Keep consumed transport hashes: old mutable files must remain no-ops. */
}
int djtt_native_hub_retire_new_character(unsigned serial,const char *nonce)
{
 if(!serial||serial!=new_character_serial||!nonce||strcmp(nonce,new_character_nonce)||
    !djtt_native_new_game_retire_expected(serial,nonce)||mode!=1||!loaded||!confirmed||refused||
    ((!owned_settled_retirement(serial,nonce))&&(active_serial||returned_serial||input_serial||native_bound_serial))||entry_mode||djtt_native_transition_state())return 0;
 if(owned_settled_retirement(serial,nonce))retire_owned_markers();
 djtt_native_shop_probe_gym_retired();
 fprintf(stderr,"[DJTT-NEW-HUB] RETIRED serial=%u nonce=%s token=%s reads=%u; observed original Save/Quit and main-menu movie\n",serial,nonce,hub.token,read_changes);
 /* Unsettled results and physical ports still refuse retirement. The new
  * owned result path may retire only after its paired save and Crib return. */
 memset(&hub,0,sizeof hub);mode=loaded=confirmed=0;selected_users=0;cursor=venue_cursor=read_changes=0;
 marked=map_active=source_crib_entered=0;selected_source=-1;required_event=required_pin=required_active_serial=0;admitted_required_token[0]=0;physical_capsule_hash[0]=0;return 1;
}
int djtt_native_hub_release_new_episode(unsigned serial,const char *nonce)
{
 if(!djtt_native_session_owned()||!djtt_native_new_game_can_release(serial,nonce)||new_character_serial!=serial||!nonce||strcmp(nonce,new_character_nonce)||
    mode||loaded||confirmed||refused||active_serial||returned_serial||input_serial||native_bound_serial||entry_mode||djtt_native_transition_state())return 0;
 new_character_serial=0;new_character_nonce[0]=0;return 1;
}
/* The actual native profile choice admits a current Continue scope. */
int djtt_native_hub_admit_continue(const DjttSessionCharacter *row,const char *capsule,size_t size,uint32_t users)
{
 if(!row||!capsule||size>DJTT_NATIVE_HUB_LIMIT||mode>0||loaded||confirmed||refused||entry_mode||active_serial||returned_serial||
    native_bound_serial||input_serial||new_character_serial||djtt_native_transition_state()||
    !djtt_native_session_profile_expected(row,users))return 0;
 char hash[65];djtt_media_sha256(capsule,size,hash);if(strcmp(hash,row->capsule_hash))return 0;
 DjttNativeHub *next=malloc(sizeof *next);if(!next)return 0;
 int ok=djtt_native_hub_parse(capsule,size,next)&&(next->version==3||(next->version==4&&djtt_native_session_owned()))&&next->profile==row->index&&!strcmp(next->token,row->token)&&phone_archive(next);
 if(ok){hub=*next;mode=1;loaded=confirmed=1;selected_users=users;memcpy(physical_capsule_hash,hash,65);
  fprintf(stderr,"[DJTT-NATIVE-HUB] loaded token=%s profile=%u messages=%u read-only=1\n",hub.token,hub.profile,hub.count);
  fprintf(stderr,"[DJTT-NATIVE-HUB] PHONE version=%u archive=%s sender-fields=4\n",hub.version,hub.archive_hash);
  fprintf(stderr,"[DJTT-NATIVE-HUB] bound native profile=%u\n",hub.profile);
  phone_event("bind",hub.version,hub.count,hub.archive_hash);
 }
 free(next);return ok;
}
int djtt_native_hub_retire_continue(unsigned serial,const char *nonce)
{
 if(!djtt_native_session_retire_expected(serial,nonce)||mode!=1||!loaded||!confirmed||refused||new_character_serial||
    ((!owned_settled_retirement(serial,nonce))&&(active_serial||returned_serial||input_serial||native_bound_serial))||entry_mode||djtt_native_transition_state())return 0;
 if(owned_settled_retirement(serial,nonce))retire_owned_markers();
 djtt_native_shop_probe_gym_retired();
 fprintf(stderr,"[DJTT-NATIVE-HUB] CONTINUE-RETIRED serial=%u nonce=%s token=%s reads=%u; original Save/Quit observed\n",serial,nonce,hub.token,read_changes);
 memset(&hub,0,sizeof hub);mode=loaded=confirmed=0;selected_users=0;cursor=venue_cursor=read_changes=0;
 marked=map_active=source_crib_entered=0;selected_source=-1;required_event=required_pin=required_active_serial=0;admitted_required_token[0]=0;physical_capsule_hash[0]=0;return 1;
}
static int load(void)
{
 if(loaded)return !refused;loaded=1;
 const char *entry=getenv("RECOMP_DJTT_NATIVE_ENTRY");
 if(entry&&*entry){
  const char *ordinary=getenv("RECOMP_DJTT_NATIVE_HUB");
  if(ordinary&&*ordinary){refuse("pending entry cannot also load an ordinary hub");return 0;}
  FILE *f=fopen(entry,"rb");if(!f){refuse("pending entry manifest missing");return 0;}
  char data[512],hash[65];size_t n=fread(data,1,sizeof data,f);int bad=ferror(f)||!feof(f);fclose(f);DjttCampaignPlan plan;
  int resumed75=n>=6&&!memcmp(data,"DJNE2\n",6);
  const char *v2=getenv("RECOMP_DJTT_NATIVE_ENTRY_V2");
  int parsed=resumed75?(v2&&!strcmp(v2,"1")&&djtt_native_entry75_parse(data,n,&pending_entry)):
      (djtt_native_entry_parse(data,n,&pending_entry)&&pending_entry.event==70);
  if(bad||!parsed||
     !bounded_proof_hash(getenv("RECOMP_DJTT_NATIVE_ENTRY_PROOF"),pending_entry.proof)||
     !djtt_campaign_v2_peek(1,&plan,hash)||plan.event!=pending_entry.event||
     strcmp(plan.checkpoint,pending_entry.checkpoint)||strcmp(hash,pending_entry.plan)){
   refuse("pending entry source proof/initial typed plan differs");return 0;
  }
  /* Profile-only loading shell. No source hub, offers or messages are loaded. */
  memset(&hub,0,sizeof hub);hub.profile=pending_entry.profile;memcpy(hub.token,pending_entry.token,65);entry_mode=resumed75?2:1;
  fprintf(stderr,"[DJTT-NATIVE-ENTRY] loaded token=%s profile=%u event=%u checkpoint=%s plan=%s proof=%s; profile shell only source-hub=0\n",hub.token,hub.profile,pending_entry.event,pending_entry.checkpoint,pending_entry.plan,pending_entry.proof);
  return 1;
 }
 const char *p=getenv("RECOMP_DJTT_NATIVE_HUB");FILE *f=p?fopen(p,"rb"):NULL;
 if(!f){refuse("cannot open source capsule");return 0;}
 char *raw=(char*)malloc(DJTT_NATIVE_HUB_LIMIT+1);if(!raw){fclose(f);refuse("host allocation");return 0;}
 size_t n=fread(raw,1,DJTT_NATIVE_HUB_LIMIT+1,f);int bad=ferror(f);fclose(f);
 int ok=!bad&&djtt_native_hub_parse(raw,n,&hub);if(ok)djtt_media_sha256(raw,n,physical_capsule_hash);free(raw);
 if(!ok||hub.version==4||!phone_archive(&hub)){refuse("invalid source capsule/native phone archive");return 0;}
 fprintf(stderr,"[DJTT-NATIVE-HUB] loaded token=%s profile=%u messages=%u read-only=1\n",hub.token,hub.profile,hub.count);
 if(hub.version==3)fprintf(stderr,"[DJTT-NATIVE-HUB] PHONE version=%u archive=%s sender-fields=4\n",hub.version,hub.archive_hash);return 1;
}
void djtt_native_hub_note_call(const char *text)
{
 /* Sole caller is funccall_hook, which prints exactly its first4000 calls.
  * Continue only the overflow when requested, including its startup calls
  * in this count, so long native sessions retain one authoritative line. */
 static unsigned long calls;static int continued;
 ++calls;
 if(!enabled()||!load())return;
 const char *full=getenv("RECOMP_DJTT_NATIVE_FULL_FE_LOG");
 if(calls>4000&&full&&!strcmp(full,"1")){
  if(!continued){fprintf(stderr,"[DJTT-NATIVE-FELOG] continued after original4000-call cap; observation only\n");continued=1;}
  fprintf(stderr,"[FUNCCALL] %s\n",text);
 }
 char compact[192];size_t n=0;
 for(;*text&&n+1<sizeof compact;++text)if(!isspace((unsigned char)*text))compact[n++]=(char)tolower((unsigned char)*text);
 compact[n]=0;
 /* Observe only the original final Save/Quit. This does not request an exit,
  * complete I/O, or count a requested save as an observed menu return. */
 const char *exit_probe=getenv("RECOMP_DJTT_NATIVE_EXIT_IO_PROBE");
 if(exit_probe&&!strcmp(exit_probe,"1")&&active_serial&&returned_serial==active_serial){
  if(!strcmp(compact,"memcard.save(story/crib.swf)"))save_requested_serial=active_serial;
  if(!strcmp(compact,"game.startmainmenu(3)")&&save_requested_serial==active_serial){
   exit_probe_serial=active_serial;
   fprintf(stderr,"[DJTT-NATIVE-EXIT] REQUESTED serial=%u; original Save/Quit observation only\n",active_serial);
  }
 }
 if(exit_probe_serial&&!strcmp(compact,"control.getscreeninfo(intmain/mainmenu.swf)")){
  fprintf(stderr,"[DJTT-NATIVE-EXIT] MENU serial=%u; original frontend observed\n",exit_probe_serial);
  exit_probe_serial=0;
 }
 if(automatic_exiting[0]&&!strcmp(compact,"control.getscreeninfo(intmain/mainmenu.swf)")){
  if(!automatic_shell_ready)fprintf(stderr,"[DJTT-NATIVE-HUB] AUTOMATIC-SHELL parent=%u request=%s; original main-menu frontend observed\n",active_serial,automatic_exiting);
  automatic_shell_ready=1;
 }
 if(strstr(compact,"control.getscreeninfo(")==compact){
  map_active=!strcmp(compact,"control.getscreeninfo(battle/chsvenue.swf)");
  if(!map_active)autosave_venue=-1;
  source_crib_entered=0;
 }
 if(!strcmp(compact,"crib.entermap()")||!strcmp(compact,"crib.startmessagecenter()")||
    strstr(compact,"crib.go2place(")==compact)source_crib_entered=0;
 if(strstr(compact,"memcard.setcurrentuserindex(")==compact){
  char expected[80];snprintf(expected,sizeof expected,"memcard.setcurrentuserindex(%u,0)",hub.profile);
  if(strcmp(compact,expected)){refuse("different native profile selected");return;}
  confirmed=1;fprintf(stderr,"[DJTT-NATIVE-HUB] bound native profile=%u\n",hub.profile);
 }
 if(!strcmp(compact,"crib.enter()")&&confirmed&&!refused){
  source_crib_entered=1;
  /* Result settlement is finished before this original Hub entry. A later
   * native Story session must not inherit the preceding DJTT result scope. */
  profile_result_isolation_serial=0;
  if(active_serial&&returned_serial==active_serial){
   physical_retire(active_serial);
   if(djtt_native_session_combat())djtt_venue_campaign_retire(active_serial);
  }
  if(active_serial&&returned_serial==active_serial&&crib_return_serial!=active_serial){
   char anchor[80];snprintf(anchor,sizeof anchor,"djtt.native.crib-return(%u)",active_serial);
   xbox_NoteAnchorEvent(anchor);crib_return_serial=active_serial;
  }
  if(entry_mode&&!active_serial&&!entry_shell_ready){
   entry_shell_ready=1;
   fprintf(stderr,"[DJTT-NATIVE-ENTRY] SHELL profile=%u; original Crib.Enter loading surface source-hub=0\n",hub.profile);
   xbox_NoteAnchorEvent("djtt.native.pending-shell");
  }
 }
}
static int ready(void){return enabled()&&load()&&confirmed&&!refused;}
void djtt_native_hub_apt_load(uint32_t name)
{
 const char *watch=getenv("RECOMP_DJTT_NATIVE_MAP_OBSERVE");
 const char *phone=getenv("RECOMP_DJTT_NATIVE_PHONE_MOVIE");
 int map_watch=watch&&!strcmp(watch,"1")&&map_active&&ready();
 int takeover_phone=phone&&!strcmp(phone,"djttMail")&&djtt_native_session_owned()&&djtt_native_hub_source_phone();
 if(!map_watch&&!takeover_phone)return;
 char text[160];unsigned base=0,i=0;
 for(;i+1<sizeof text;++i){
  uint64_t p=(uint64_t)name+i;
  if(!((p>=0x10000u&&p<0x08000000u)||(p>=0x80010000u&&p<0x88000000u)))return;
  unsigned c=MEM8((uint32_t)p);if(!c)break;if(c<32||c>126)return;
  text[i]=(char)tolower(c);if(c=='/'||c=='\\')base=i+1;
 }
 if(i+1==sizeof text)return;text[i]=0;
 const char *leaf=text+base;
 if(takeover_phone&&!strcmp(leaf,"msgcentr")){
  static uint32_t movie_name;
  if(!movie_name){uint32_t args[3]={sizeof text,0x0029d4b4u,0};movie_name=guest_call(sub_00029680,0,3,args);}
  if(movie_name&&MEM32(g_esp+8)==name){
   for(unsigned n=0;n<base;++n)MEM8(movie_name+n)=MEM8(name+n);
   memcpy((void*)XBOX_PTR(movie_name+base),phone,strlen(phone)+1);
   MEM32(g_esp+8)=movie_name;
   fprintf(stderr,"[DJTT-NATIVE-HUB] PHONE-MOVIE %s; local campaign sender art\n",phone);
   return;
  }
 }
 if(!map_watch)return;
 /* The original updateDisplay computes portrait/vp(FEID+1).swf. Observe
  * that original load, not a guessed effect of pressing a direction. */
 unsigned pin;if(!djtt_native_map_photo_pin(leaf,hub.version,&pin))return;
 int source=-1;
 for(unsigned k=0;k<hub.venue_count;++k)if(hub.venues[k].fe_id==pin)source=(int)hub.venues[k].source_id;
 fprintf(stderr,"[DJTT-NATIVE-HUB] MAP-PHOTO source=%d pin=%u file=%s token=%s\n",source,pin,leaf,hub.token);
 if(source>=0){char anchor[80];snprintf(anchor,sizeof anchor,"djtt.native.map-photo(%d)",source);xbox_NoteAnchorEvent(anchor);}
}
static void finish(uint32_t result){g_eax=result;g_esp+=12;}
static uint32_t reply(const char *text)
{
 if(!buffer){uint32_t args[3]={4096,0x0029d4b4u,0};buffer=guest_call(sub_00029680,0,3,args);}
 size_t n=strlen(text);if(!buffer||n>=4096){refuse("guest reply allocation/extent");return 0;}
 memcpy((void*)XBOX_PTR(buffer),text,n+1);return buffer;
}
static DjttNativeMessage *selected(void)
{
 if(!ready()||MEM32(g_esp+8)!=1)return NULL;
 uint32_t array=MEM32(g_esp+4);if(!array)return NULL;uint32_t p=MEM32(array);char text[12];unsigned i=0;
 if(!p)return NULL;
 for(;i+1<sizeof text;++i){text[i]=(char)MEM8(p+i);if(!text[i])break;if(text[i]<'0'||text[i]>'9')return NULL;}
 if(i==0||i+1==sizeof text)return NULL;text[i]=0;unsigned long parsed=strtoul(text,NULL,10);if(parsed>170)return NULL;unsigned id=(unsigned)parsed;
 for(i=0;i<hub.count;++i)if(hub.messages[i].id==id)return &hub.messages[i];return NULL;
}
static void next_message(void)
{
 if(!ready()||cursor>=hub.count){finish(0);return;}
 DjttNativeMessage *m=&hub.messages[cursor++];char text[192];
 snprintf(text,sizeof text,"TYPE=Pager&VIEWED=%s&FORCE=%s&ID=%u",m->flag==3?"true":"false",m->flag==2?"true":"false",m->id);
 if(!djtt_native_hub_required_pending())phone_event("next",m->id,m->flag,NULL);
 fprintf(stderr,"[DJTT-NATIVE-HUB] NEXT id=%u flag=%u\n",m->id,m->flag);finish(reply(text));
}
static void reset_messages(void){cursor=0;if(!djtt_native_hub_required_pending())phone_event("reset",0,0,NULL);fprintf(stderr,"[DJTT-NATIVE-HUB] RESET\n");finish(0);}
static void message_text(void)
{
 DjttNativeMessage *m=selected();char text[1600];if(!m){finish(0);return;}
 int n=snprintf(text,sizeof text,"FROM=%s&SUBJECT=%s&TEXT=%s%s%s",m->from,m->subject,m->body,hub.version>=3?"&THUMB=@":"",hub.version>=3?m->portrait:"");
 if(n<0||(size_t)n>=sizeof text){refuse("message response overflow");finish(0);return;}
 fprintf(stderr,"[DJTT-NATIVE-HUB] TEXT id=%u\n",m->id);finish(reply(text));
}
static void mark_read(void)
{
 /* The armed battle binds the phone event prefix at current CAP capture. */
 if(djtt_native_hub_required_pending()){finish(0);return;}
 DjttNativeMessage *m=selected();if(m){phone_event("read",m->id,m->flag,NULL);fprintf(stderr,"[DJTT-NATIVE-HUB] READ id=%u previous=%u volatile-only=1\n",m->id,m->flag);if(m->flag!=3)++read_changes;m->flag=3;
  const char *record=getenv("RECOMP_DJTT_NATIVE_HUB_RECORD_READ");
  if(!marked&&record&&!strcmp(record,"1")){marked=1;recorder_mark("djtt-native-message");}
 }finish(0);
}
static int travel_id(unsigned *id)
{
 if(MEM32(g_esp+8)!=1)return 0;
 uint32_t array=MEM32(g_esp+4);if(!array)return 0;uint32_t p=MEM32(array);char text[12];unsigned i=0;
 if(!p)return 0;
 for(;i+1<sizeof text;++i){text[i]=(char)MEM8(p+i);if(!text[i])break;if(text[i]<'0'||text[i]>'9')return 0;}
 if(i==0||i+1==sizeof text)return 0;text[i]=0;unsigned long parsed=strtoul(text,NULL,10);if(parsed>28)return 0;*id=(unsigned)parsed;return 1;
}
static int selected_id(unsigned *id){return ready()&&travel_id(id);}
static DjttNativeVenue *selected_venue(void)
{
 unsigned id;if(!selected_id(&id))return NULL;
 for(unsigned i=0;i<hub.venue_count;++i)if(hub.venues[i].source_id==id)return &hub.venues[i];return NULL;
}
static void reset_venues(void)
{
 venue_cursor=0;
 if(!required_event)selected_source=-1;
 map_active=1;
 fprintf(stderr,"[DJTT-NATIVE-HUB] MAP-RESET\n");
 finish(0);
}
static void next_venue(void)
{
 if(!ready()||venue_cursor>=hub.venue_count){finish(0);return;}
 DjttNativeVenue *v=&hub.venues[venue_cursor++];char text[512];
 snprintf(text,sizeof text,"NAME=Unlocked&FE_ID=%u&ID=%u&DESCR=%s",v->fe_id,v->source_id,v->description);
 fprintf(stderr,"[DJTT-NATIVE-HUB] MAP-NEXT source=%u pin=%u\n",v->source_id,v->fe_id);finish(reply(text));
}
static void venue_info(void)
{
 DjttNativeVenue *v=selected_venue();
 if(!v){fprintf(stderr,"[DJTT-NATIVE-HUB] MAP-INFO unbound\n");finish(0);return;}
 fprintf(stderr,"[DJTT-NATIVE-HUB] MAP-INFO source=%u pin=%u\n",v->source_id,v->fe_id);
 const char *direct=getenv("RECOMP_DJTT_NATIVE_DIRECT_MAP");
 if(direct&&!strcmp(direct,"1")){
  /* Frozen generation1 uses GetVenueInfo for its bounded old projections.
   * Native pin13 also queries it during enumeration: refuse that legacy
   * ambiguity. Generation2 selects only through ResetMatchList below. */
  if(v->fe_id==13){refuse("legacy direct Map cannot admit a native pin13 information query");finish(0);return;}
  if(!map_active||selected_source!=-1||active_serial>returned_serial){refuse("direct native Map choice overlaps an active selection");finish(0);return;}
  selected_source=(int)v->source_id;
  fprintf(stderr,"[DJTT-NATIVE-MAP] DIRECT source=%u pin=%u token=%s; observed Crib.GetVenueInfo\n",v->source_id,v->fe_id,hub.token);
  fprintf(stderr,"[DJTT-NATIVE-HUB] SELECT source=%u pin=%u token=%s\n",v->source_id,v->fe_id,hub.token);
 }
 finish(reply("HoldingTournament=0&Type=unknown&Continue=0"));
}
int djtt_native_hub_gym_needs_save(void)
{
 /* Keep the previous Map movie compatible. Its actual confirmed selection
  * is held below while the paid changes save in the current episode. */
 return 0;
}
static void confirm_venue(const DjttNativeVenue *v)
{
 const char *direct=getenv("RECOMP_DJTT_NATIVE_DIRECT_MAP");
 if(direct&&!strcmp(direct,"2")){
  /* Only the private storyModeSelect recipe calls this original method
   * directly from the confirmed Map. GetVenueInfo remains a read-only query. */
  if(!map_active||selected_source!=-1||active_serial>returned_serial){refuse("direct native Map choice overlaps an active selection");return;}
  fprintf(stderr,"[DJTT-NATIVE-MAP] DIRECT source=%u pin=%u token=%s; observed Crib.ResetMatchList\n",v->source_id,v->fe_id,hub.token);
 }
 if(hub.version==4&&djtt_native_session_owned()){
  if(new_character_serial&&!djtt_owned_initial_ready(new_character_serial,new_character_nonce)){
   fprintf(stderr,"[DJTT-INITIAL-SAVE] MAP-WAIT menu=%u; initial character save still pending\n",new_character_serial);return;
  }
  if(!map_active||selected_source!=-1||active_serial>returned_serial){refuse("owned native Map confirmation overlaps another choice or battle");return;}
  if(!djtt_native_cap_context_capture(hub.profile,v->source_id,v->fe_id,hub.token,selected_users,0)){refuse("owned native Map character context could not be captured");return;}
 }
 selected_source=(int)v->source_id;
 fprintf(stderr,"[DJTT-NATIVE-HUB] SELECT source=%u pin=%u token=%s\n",v->source_id,v->fe_id,hub.token);
}
static void select_matches(void)
{
 if(!djtt_owned_crib_save_ready()){finish(0);return;}
 DjttNativeVenue *v=selected_venue();
 if(!v){refuse("native Map selected an undeclared destination");finish(0);return;}
 if(djtt_native_shop_probe_gym_needs_save(hub.profile,selected_users)){
  if(djtt_owned_crib_autosave_begin())autosave_venue=(int)v->source_id;
 }else confirm_venue(v);
 finish(0);
}
int djtt_native_hub_adopt_autosave(const char *path,const char *token,const char *checkpoint)
{
 if(!ready()||strcmp(hub.token,token)||!strcmp(token,checkpoint))return 0;
 FILE *f=fopen(path,"rb");if(!f)return 0;
 char *raw=malloc(DJTT_NATIVE_HUB_LIMIT+1);
 DjttNativeHub *next=malloc(sizeof *next);
 int ok=0;
 if(raw&&next){
  size_t n=fread(raw,1,DJTT_NATIVE_HUB_LIMIT+1,f);
  ok=n<=DJTT_NATIVE_HUB_LIMIT&&!ferror(f)&&djtt_native_hub_parse(raw,n,next)&&
     next->version==hub.version&&next->profile==hub.profile&&!strcmp(next->token,checkpoint)&&
     !strcmp(next->archive_hash,hub.archive_hash)&&next->count==hub.count&&next->venue_count==hub.venue_count&&
     !memcmp(next->venues,hub.venues,hub.venue_count*sizeof hub.venues[0])&&
     !memcmp(next->messages,hub.messages,hub.count*sizeof hub.messages[0]);
  if(ok){
   hub=*next;djtt_media_sha256(raw,n,physical_capsule_hash);
   cursor=venue_cursor=read_changes=0;
   djtt_native_shop_probe_gym_retired();
   phone_event("bind",hub.version,hub.count,hub.archive_hash);
   fprintf(stderr,"[DJTT-NATIVE-HUB] AUTOSAVED token=%s\n",hub.token);
  }
 }
 free(raw);free(next);fclose(f);return ok;
}
static void no_stock_matches(void){finish(0);}
static void no_stock_fight(void)
{
 /* A native opponent picker must not enter the borrowed original Story.
  * Only the source-bound typed launch below owns a DJTT fight. */
 fprintf(stderr,"[DJTT-NATIVE-HUB] STOCK-FIGHT blocked; typed campaign launch required\n");finish(0);
}
int djtt_native_hub_selected(unsigned *venue,char token[65])
{
 if(!ready()||selected_source<0)return 0;
 *venue=(unsigned)selected_source;memcpy(token,hub.token,65);return 1;
}
static int settled_shop_travel(void)
{
 const char *gym=getenv("RECOMP_DJTT_DEVELOPMENT_GYM");
 if(!gym||strcmp(gym,"1")||!djtt_native_session_combat()||!map_active||selected_source!=-1||
    !active_serial||crib_return_serial!=active_serial||required_event)return 0;
 DjttNativeSessionContext scope;
 return djtt_native_session_context(hub.profile,selected_users,&scope)&&owned_settled_retirement(scope.serial,scope.nonce);
}
static void travel_blocked(void)
{
 unsigned id;
 DjttNativeSessionContext home;
 if(travel_id(&id)&&id==0&&(ready()||
    (hub.version==4&&djtt_native_session_context(hub.profile,selected_users,&home)))){
  /* Native Map Back uses place0 to restore the actual3D room. This is not
   * a campaign offer or a fight: preserve the original home lifecycle. */
  map_active=0;
  autosave_venue=-1;
  if(!required_event)selected_source=-1;
  djtt_native_shop_probe_note("Crib.Go2Place(0)");
  fprintf(stderr,"[DJTT-NATIVE-HUB] HOME original Crib.Go2Place(0); source campaign unchanged\n");
  sub_000602C0();return;
 }
 /* Use original shop travel only while no source battle owns the map. */
 if(djtt_native_hub_named_map()&&ready()&&djtt_owned_crib_save_ready()&&selected_id(&id)&&djtt_native_shop_probe_travel_allowed(id)&&
    ((!active_serial&&!returned_serial)||settled_shop_travel())){
  DjttNativeSessionContext scope;
  int owned=djtt_native_session_owned();
  if(owned&&!djtt_native_session_context(hub.profile,selected_users,&scope)){
   refuse("shop travel is outside its active original profile");finish(0);return;
  }
  map_active=0;selected_source=-1;
  if(owned)
   fprintf(stderr,"[DJTT-NATIVE-HUB] SHOP-PROBE place=%u profile=%u token=%s; original travel, no production purchase admission; bank=%s menu=%u nonce=%s\n",
           id,hub.profile,hub.token,scope.bank,scope.serial,scope.nonce);
  else
   fprintf(stderr,"[DJTT-NATIVE-HUB] SHOP-PROBE place=%u profile=%u token=%s; original travel, no production purchase admission\n",id,hub.profile,hub.token);
  sub_000602C0();return;
 }
 DjttNativeVenue *v=selected_venue();
 if(v)fprintf(stderr,"[DJTT-NATIVE-HUB] TRAVEL source=%u pin=%u token=%s blocked read-only-probe=1\n",v->source_id,v->fe_id,hub.token);
 else fprintf(stderr,"[DJTT-NATIVE-HUB] TRAVEL unbound blocked read-only-probe=1\n");
 finish(0);
}
static void native_portraits_start(void);
static void native_portrait_select(void);
void (*djtt_native_hub_callback(uint32_t a))(void)
{
 if(a==0x0004cab0u||a==0x0004caf0u){
  void (*shop)(void)=djtt_native_shop_probe_callback(a);if(shop)return shop;
 }
 if(!enabled())return NULL;
 if(active_serial>returned_serial){
  if(a==0x0004c130u)return native_portraits_start;
  if(a==0x0004c060u)return native_portrait_select;
 }
 switch(a){case 0x000604c0:return no_stock_fight;case 0x00060b20:return select_matches;case 0x000615e0:return no_stock_matches;case 0x00060880:return reset_venues;case 0x00060990:return next_venue;case 0x000610c0:return venue_info;case 0x000606e0:return next_message;case 0x00060440:return reset_messages;case 0x00060ed0:return message_text;case 0x00060480:return mark_read;case 0x000602c0:return travel_blocked;default:return NULL;}
}

/* Keep the initial capsule immutable on disk. A separate next capsule is
 * admitted per explicit epoch, bound to physical captures and the launch plan. */
static int capture_hash(unsigned serial,const char *kind,size_t limit,const char *expected)
{
 const char *dir=getenv("RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR");char path[2048],actual[65];
 if(!dir)return 0;int count=snprintf(path,sizeof path,"%s/match-%04u-%s.bin",dir,serial,kind);
 if(count<0||(size_t)count>=sizeof path)return 0;
 FILE *f=fopen(path,"rb");if(!f)return 0;char *raw=malloc(limit+1);if(!raw){fclose(f);return 0;}
 size_t n=fread(raw,1,limit+1,f);int bad=ferror(f);fclose(f);
 if(!bad&&n<=limit)djtt_media_sha256(raw,n,actual);free(raw);
 return !bad&&n<=limit&&!strcmp(actual,expected);
}
/* Additional read-only physical win check for the separate pending70->75 gate.
 * Full source replay and all capture hashes are still required by its caller. */
static int story_next_parent_win(unsigned serial)
{
 const char *dir=getenv("RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR");char path[2048];
 if(!dir)return 0;int count=snprintf(path,sizeof path,"%s/match-%04u-result.bin",dir,serial);
 if(count<0||(size_t)count>=sizeof path)return 0;
 FILE *f=fopen(path,"rb");if(!f)return 0;
 unsigned char raw[20417];size_t n=fread(raw,1,sizeof raw,f);int bad=ferror(f);fclose(f);
 return !bad&&djtt_native_story_next_parent_win(raw,n);
}
static int source_next_parent_outcome(unsigned serial,unsigned winner)
{
 const char *dir=getenv("RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR");char path[2048];
 if(!dir)return 0;int count=snprintf(path,sizeof path,"%s/match-%04u-result.bin",dir,serial);
 if(count<0||(size_t)count>=sizeof path)return 0;
 FILE *f=fopen(path,"rb");if(!f)return 0;
 unsigned char raw[20417];size_t n=fread(raw,1,sizeof raw,f);int bad=ferror(f);fclose(f);
 return !bad&&djtt_native_source_next_outcome(raw,n,winner);
}
static int source_next_arena(const DjttCampaignPlan *plan)
{
 return plan->version==3&&(plan->venue==1||plan->venue==6||plan->venue==8||plan->venue==17);
}
/* A mandatory source event is not a new Map choice or a returned hub.
 * Opt-in V1 admits only the source-qualified Jervis70 transition. */
static int automatic_proof_hash(const char *expected,unsigned parent,int owned)
{
 if(owned){
  char path[4096];
  return djtt_owned_epoch_file(path,sizeof path,getenv("RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR"),parent,"round-proof.json")&&
         bounded_proof_hash(path,expected);
 }
 return bounded_proof_hash(getenv("RECOMP_DJTT_NATIVE_AUTOMATIC_PROOF"),expected);
}
static int automatic_tick(void)
{
 static char consumed[65];
 const char *path=getenv("RECOMP_DJTT_NATIVE_AUTOMATIC");
 if(!path||!*path||!active_serial||active_serial==returned_serial||!djtt_story_campaign_complete(active_serial)||
    (djtt_native_session_combat()&&!djtt_native_session_compound()))return 0;
 FILE *f=fopen(path,"rb");if(!f)return 0;
 char raw[768],request_hash[65],hash[65];size_t n=fread(raw,1,sizeof raw,f);int bad=ferror(f)||!feof(f);fclose(f);
 djtt_media_sha256(raw,n,request_hash);if(!strcmp(consumed,request_hash))return 0;
 DjttNativeAutomatic request;DjttCampaignPlan plan;unsigned event=70;int parsed,story_next=0,compound_next=0,source_next=0,source_compound=0,cap_chain=0,owned_round=0;DjttNativeCompoundNext round={0};DjttNativeCapChain cap={0};
 if(djtt_native_session_combat()){
  DjttCampaignPlan previous;char previous_hash[65];
  parsed=djtt_native_session_compound()&&hub.version==4&&
    djtt_native_source_compound_parse(raw,n,&round)&&
    djtt_campaign_v2_peek(active_serial,&previous,previous_hash)&&previous.version==7&&
    djtt_native_source_compound_installed(&round,(unsigned)entry_mode,hub.version,active_serial,returned_serial,
     previous.event,compound_stage,compound_protocol,compound_count,compound_lineup)&&
    !strcmp(previous_hash,active_plan_hash)&&source_next_parent_outcome(active_serial,0);
  if(parsed){request=round.binding;event=round.event;owned_round=1;}
 }else if(n>=6&&!memcmp(raw,"DJNB1\n",6)){
  const char *allow=getenv("RECOMP_DJTT_NATIVE_CREW_LOSS_RETRY");
  parsed=allow&&!strcmp(allow,"1")&&djtt_native_crew_loss_retry_parse(raw,n,&cap);
  if(parsed){
   DjttCampaignPlan previous;char previous_hash[65];
   parsed=djtt_campaign_v2_peek(active_serial,&previous,previous_hash)&&source_next_arena(&previous)&&
    djtt_native_crew_loss_retry_owned(&cap,(unsigned)entry_mode,hub.version,active_serial,returned_serial,
     previous.event,compound_stage,compound_count,compound_protocol,compound_lineup)&&
    !strcmp(previous_hash,active_plan_hash)&&source_next_parent_outcome(active_serial,1);
   if(parsed){request=cap.binding;event=cap.event;cap_chain=4;}
  }
 }else if(n>=6&&!memcmp(raw,"DJNA9\n",6)){
  const char *allow=getenv("RECOMP_DJTT_NATIVE_CREW_TRANSITION");
  parsed=allow&&!strcmp(allow,"1")&&djtt_campaign_actor_enabled()&&djtt_native_crew_transition_parse(raw,n,&cap);
  if(parsed){
   DjttCampaignPlan previous;char previous_hash[65];
   parsed=djtt_campaign_v2_peek(active_serial,&previous,previous_hash)&&source_next_arena(&previous)&&
    djtt_native_crew_transition_owned(&cap,(unsigned)entry_mode,hub.version,active_serial,returned_serial,
     previous.event,compound_stage,compound_count,compound_protocol,compound_lineup)&&
    !strcmp(previous_hash,active_plan_hash)&&source_next_parent_outcome(active_serial,0);
   if(parsed){request=cap.binding;event=cap.event;cap_chain=3;}
  }
 }else if(n>=6&&!memcmp(raw,"DJNA8\n",6)){
  const char *allow=getenv("RECOMP_DJTT_NATIVE_TOURNAMENT_RETRY");
  parsed=allow&&!strcmp(allow,"1")&&djtt_native_tournament_retry_parse(raw,n,&cap);
  if(parsed){
   DjttCampaignPlan previous;char previous_hash[65];
   parsed=djtt_campaign_v2_peek(active_serial,&previous,previous_hash)&&source_next_arena(&previous)&&
    ((compound_protocol==10&&getenv("RECOMP_DJTT_NATIVE_CREW_LOSS_RETRY")&&
      !strcmp(getenv("RECOMP_DJTT_NATIVE_CREW_LOSS_RETRY"),"1"))?
     djtt_native_crew_retry_continue_owned(&cap,(unsigned)entry_mode,hub.version,active_serial,returned_serial,
      previous.event,compound_stage,compound_count,compound_protocol,compound_lineup):
     djtt_native_tournament_retry_owned(&cap,(unsigned)entry_mode,hub.version,active_serial,returned_serial,
     previous.event,compound_stage,compound_count,compound_protocol,compound_lineup))&&
    !strcmp(previous_hash,active_plan_hash)&&source_next_parent_outcome(active_serial,1);
   if(parsed){request=cap.binding;event=cap.event;cap_chain=2;}
  }
 }else if(n>=6&&!memcmp(raw,"DJNA7\n",6)){
  const char *allow=getenv("RECOMP_DJTT_NATIVE_CAP_CHAIN");
  parsed=allow&&!strcmp(allow,"1")&&djtt_native_cap_chain_parse(raw,n,&cap);
  if(parsed){
   DjttCampaignPlan previous;char previous_hash[65];
   parsed=djtt_campaign_v2_peek(active_serial,&previous,previous_hash)&&source_next_arena(&previous)&&
    ((compound_protocol==10&&getenv("RECOMP_DJTT_NATIVE_CREW_LOSS_RETRY")&&
      !strcmp(getenv("RECOMP_DJTT_NATIVE_CREW_LOSS_RETRY"),"1"))?
     djtt_native_crew_retry_continue_owned(&cap,(unsigned)entry_mode,hub.version,active_serial,returned_serial,
      previous.event,compound_stage,compound_count,compound_protocol,compound_lineup):
     (compound_protocol==8&&getenv("RECOMP_DJTT_NATIVE_TOURNAMENT_RETRY")&&
      !strcmp(getenv("RECOMP_DJTT_NATIVE_TOURNAMENT_RETRY"),"1"))?
     djtt_native_tournament_retry_owned(&cap,(unsigned)entry_mode,hub.version,active_serial,returned_serial,
      previous.event,compound_stage,compound_count,compound_protocol,compound_lineup):
     djtt_native_cap_chain_owned(&cap,(unsigned)entry_mode,hub.version,active_serial,returned_serial,
      previous.event,compound_stage,compound_count,compound_protocol,compound_lineup))&&
    !strcmp(previous_hash,active_plan_hash)&&source_next_parent_outcome(active_serial,cap.winner);
   if(parsed){request=cap.binding;event=cap.event;cap_chain=1;}
  }
 }else if(n>=6&&!memcmp(raw,"DJNA6\n",6)){
  const char *allow=getenv("RECOMP_DJTT_NATIVE_SOURCE_COMPOUND");
  parsed=allow&&!strcmp(allow,"1")&&djtt_native_source_compound_parse(raw,n,&round);
  if(parsed){
   DjttCampaignPlan previous;char previous_hash[65];
   parsed=djtt_campaign_v2_peek(active_serial,&previous,previous_hash)&&source_next_arena(&previous)&&
    djtt_native_source_compound_owned(&round,(unsigned)entry_mode,hub.version,active_serial,returned_serial,
     previous.event,compound_stage,compound_protocol,compound_lineup)&&
    !strcmp(previous_hash,active_plan_hash)&&story_next_parent_win(active_serial);
   if(parsed){request=round.binding;event=round.event;source_compound=1;}
  }
 }else if(n>=6&&!memcmp(raw,"DJNA5\n",6)){
  const char *allow=getenv("RECOMP_DJTT_NATIVE_SOURCE_NEXT");DjttNativeSourceNext next;
  parsed=allow&&!strcmp(allow,"1")&&djtt_native_source_next_parse(raw,n,&next);
  if(parsed){
   DjttCampaignPlan previous;char previous_hash[65];
   parsed=compound_protocol==0&&djtt_campaign_v2_peek(active_serial,&previous,previous_hash)&&source_next_arena(&previous)&&
    djtt_native_source_next_owned(&next,(unsigned)entry_mode,hub.version,active_serial,returned_serial,previous.event)&&
    !strcmp(previous_hash,active_plan_hash)&&source_next_parent_outcome(active_serial,next.winner);
   if(parsed){request=next.binding;event=next.event;source_next=1;}
  }
 }else if(n>=6&&!memcmp(raw,"DJNA4\n",6)){
  const char *allow=getenv("RECOMP_DJTT_NATIVE_COMPOUND_NEXT");
  parsed=allow&&!strcmp(allow,"1")&&djtt_native_compound_next_parse(raw,n,&round);
  if(parsed){
   DjttCampaignPlan previous;char previous_hash[65];
   parsed=(compound_protocol==0||compound_protocol==4)&&djtt_native_compound_next_owned(&round,(unsigned)entry_mode,hub.version,active_serial,returned_serial,compound_stage,compound_lineup)&&
    djtt_campaign_v2_peek(active_serial,&previous,previous_hash)&&previous.version==3&&previous.event==6&&previous.venue==8&&
    !strcmp(previous_hash,active_plan_hash)&&story_next_parent_win(active_serial);
   if(parsed){request=round.binding;event=6;compound_next=1;}
  }
 }else if(n>=6&&!memcmp(raw,"DJNA3\n",6)){
  const char *allow=getenv("RECOMP_DJTT_NATIVE_STORY_NEXT");DjttNativeStoryNext next;
  parsed=allow&&!strcmp(allow,"1")&&djtt_native_story_next_parse(raw,n,&next);
  if(parsed){
   DjttCampaignPlan previous;char previous_hash[65];
   parsed=entry_mode==1&&hub.version==0&&active_serial==1&&returned_serial==0&&!story_next_serial&&
    djtt_campaign_v2_peek(active_serial,&previous,previous_hash)&&previous.event==next.parent_event&&
    !strcmp(previous_hash,active_plan_hash)&&!strcmp(previous.checkpoint,pending_entry.checkpoint)&&
    story_next_parent_win(active_serial);
   if(parsed){request=next.binding;event=next.event;story_next=1;}
  }
 }else if(n>=6&&!memcmp(raw,"DJNA2\n",6)){
  const char *allow=getenv("RECOMP_DJTT_NATIVE_AUTOMATIC_V2");DjttNativeAutomaticNext next;
  parsed=allow&&!strcmp(allow,"1")&&djtt_native_automatic_next_parse(raw,n,&next);
  if(parsed){request=next.binding;event=next.event;}
 }else parsed=djtt_native_automatic_parse(raw,n,&request);
 if(bad||!parsed||transport_version!=2||
    request.parent!=active_serial||request.serial!=active_serial+1||request.profile!=hub.profile||
    strcmp(request.token,hub.token)||strcmp(request.parent_plan,active_plan_hash)||input_serial!=active_serial||
    !capture_hash(active_serial,"result",65536,request.result)||!capture_hash(active_serial,"summary",4096,request.summary)||
    !automatic_proof_hash(request.proof,active_serial,owned_round)||!djtt_campaign_v2_peek(request.serial,&plan,hash)||plan.event!=event||
    strcmp(request.checkpoint,plan.checkpoint)||strcmp(request.plan,hash)||strcmp(request.receipt,plan.receipt)){
  refuse("automatic source/physical result/typed plan binding differs");return 1;
 }
 if(owned_round&&plan.version!=7){refuse("installed round requires its native CAP plan");return 1;}
 if((source_next||source_compound||(cap_chain&&cap_chain!=3))&&!source_next_arena(&plan)){
  refuse("source-next ordinary native arena/version differs");return 1;
 }
 if(cap_chain==4&&(plan.version!=3||plan.event!=635||plan.venue!=6)){
  refuse("final losing recruitment retry requires its original CAP635 stock-arena plan");return 1;
 }
 if(cap_chain==3&&((plan.version!=3&&plan.version!=4)||plan.event!=640||plan.venue!=6)){
  refuse("crew transition selected actor/native arena/version differs");return 1;
 }
 if(compound_next&&(plan.version!=3||plan.event!=6||plan.venue!=8)){
  refuse("compound next native arena/version differs");return 1;
 }
 if(!djtt_campaign_v2_ready(request.serial,&plan,hash))return 1;
 if(strcmp(request.checkpoint,plan.checkpoint)||strcmp(request.plan,hash)||strcmp(request.receipt,plan.receipt)){
  refuse("automatic verified plan changed before release");return 1;
 }
 if(automatic_exiting[0]){
  if(strcmp(automatic_exiting,request_hash)){refuse("automatic request changed during original exit");return 1;}
  if(!automatic_shell_ready)return 1;
 }else{
  /* A new flow alone cannot destroy the old arena. Use the native frontend's
   * original asynchronous transition, then await its actual main-menu movie
   * and this tick's idle run-module-manager checks. No source hub is created. */
  const char *cover=getenv("RECOMP_DJTT_NATIVE_TRANSITION_COVER");
  if(cover&&!strcmp(cover,"1")){
   InterlockedExchange(&transition_state,(LONG)request.serial);
   fprintf(stderr,"[DJTT-NATIVE-TRANSITION] BEGIN parent=%u serial=%u; presentation only\n",active_serial,request.serial);
  }
  if(!fe_inject_command("Battle.EndUserIDThumbCtrl()")){refuse("automatic original results cleanup refused");return 1;}
  uint32_t frontend=MEM32(0x002fb17cu);
  if(!appearance_span(frontend,0xfc)){refuse("automatic result controller registry extent");return 1;}
  for(unsigned i=0;i<17;++i)if(MEM32(frontend+0xb8+4*i)){refuse("automatic original result cleanup left a controller");return 1;}
  fprintf(stderr,"[DJTT-NATIVE-HUB] AUTOMATIC-CLEANUP serial=%u controllers=0; original Battle.EndUserIDThumbCtrl\n",active_serial);
  uint32_t setup=MEM32(0x002fb1a8u);
  if(!appearance_span(setup,0x1ad4)){refuse("automatic selected setup extent");return 1;}
  selected_users=MEM32(setup+4);
  if(refused)return 1;
  memcpy(automatic_exiting,request_hash,65);automatic_shell_ready=0;
  automatic_departing_flow=MEM32(setup+0x38c);automatic_cache_kept=0;
  fprintf(stderr,"[DJTT-NATIVE-HUB] AUTOMATIC-EXIT parent=%u request=%s; original main-menu lifecycle bridge\n",active_serial,request_hash);
  if(!fe_inject_command("Game.StartMainMenu(3)"))refuse("automatic original exit command refused");
  return 1;
 }
 uint32_t setup=MEM32(0x002fb1a8u);
 if(!appearance_span(setup,0x1ad4)||MEM32(setup+4)!=selected_users){refuse("automatic selected profile container changed during exit");return 1;}
 departing_story_flow=MEM32(setup+0x38c);preserved_cleanup=preserved_profile_cache=0;
 if(refused)return 1;
 if(owned_round){
  if(!djtt_campaign_owned_admit_round(&plan,round.next_stage,hub.profile,hub.token,selected_users)){
   refuse("installed round CAP no longer matches its admitted character");return 1;
  }
  if(!djtt_owned_result_next_round(active_serial,hub.profile,selected_users)){
   refuse("installed round lacks its original Results Continue");return 1;
  }
  if(!djtt_owned_wallet_next_round(active_serial)){
   refuse("installed round wallet is not unsettled");return 1;
  }
  djtt_venue_campaign_retire(active_serial);
  if(!djtt_venue_campaign_arm_installed(plan.venue,request.serial,hash)){
   refuse("installed next round venue receipt differs");return 1;
  }
  djtt_story_campaign_retire_owned_capture(active_serial);
  if(required_active_serial==active_serial)required_active_serial=request.serial;
  compound_count=round.stage_count;
 }
 automatic_exiting[0]=0;automatic_shell_ready=0;
 /* Retire the old battle generation without claiming any Crib visit. */
 returned_serial=active_serial;active_serial=request.serial;map_active=0;selected_source=-1;
 if(story_next)story_next_serial=active_serial;
 if(compound_next||source_compound||owned_round){compound_stage=round.next_stage;compound_protocol=(source_compound||owned_round)?6u:4u;memcpy(compound_lineup,round.lineup,65);}
 if(cap_chain){
  if(compound_protocol==10&&(cap_chain==1||cap_chain==2))
   fprintf(stderr,"[DJTT-NATIVE-CREW-RESUME] parent=%u serial=%u protocol=%u winner=%u; original round0 continuation after losing recruitment\n",request.parent,request.serial,cap_chain==2?8u:7u,cap.winner);
  compound_stage=cap.stage;compound_count=cap.count;compound_protocol=cap_chain==4?10u:cap_chain==3?9u:cap_chain==2?8u:7u;memcpy(compound_lineup,cap.lineup,65);
  fprintf(stderr,"[%s] parent=%u parent-event=%u parent-stage=%u parent-count=%u parent-lineup=%s event=%u stage=%u count=%u lineup=%s winner=%u\n",
   cap_chain==4?"DJTT-NATIVE-CREW-RETRY":cap_chain==3?"DJTT-NATIVE-CREW":cap_chain==2?"DJTT-NATIVE-RETRY":"DJTT-NATIVE-CAP",request.parent,cap.parent_event,cap.parent_stage,cap.parent_count,cap.parent_lineup,cap.event,cap.stage,cap.count,cap.lineup,cap.winner);
 }

 memcpy(active_plan_hash,hash,65);memcpy(consumed,request_hash,65);
 fprintf(stderr,"[DJTT-NATIVE-HUB] AUTOMATIC parent=%u serial=%u event=%u token=%s profile=%u request=%s proof=%s checkpoint=%s plan=%s\n",request.parent,active_serial,plan.event,hub.token,hub.profile,request_hash,request.proof,plan.checkpoint,hash);
 char command[80];snprintf(command,sizeof command,"MemCard.SetBMCurrentUserIndex(0,%u)",hub.profile);
 if(!fe_inject_command("Game.StartBattleMode()")||!fe_inject_command("Game.ResetMatchData()")||
    !fe_inject_command("Game.SetMatchRules(0)")||!fe_inject_command(command)){
  refuse("automatic original Battle setup command refused");return 1;
 }
 if(owned_round&&!djtt_story_campaign_arm_owned_launch(plan.match,hash)){
  refuse("automatic native StartGame authorization refused");return 1;
 }
 int started=fe_inject_command("Game.StartGame()");
 if(owned_round&&!djtt_story_campaign_finish_owned_launch())started=0;
 if(!started)refuse("automatic original Battle start command refused");
 return 1;
}

static void pending_entry_tick(void)
{
 if(!entry_mode||active_serial||!entry_shell_ready)return;
 /* The original Crib enters before its actor exists. A host release after
  * the observed native loading interval is necessary, as is the actual
  * loaded profile and original Crib actor. Never skip the actor destructor. */
 const char *release=getenv("RECOMP_DJTT_NATIVE_ENTRY_READY");
 FILE *gate=release&&*release?fopen(release,"rb"):NULL;if(!gate)return;
 char token[66];size_t count=fread(token,1,sizeof token,gate);int invalid=ferror(gate)||!feof(gate);fclose(gate);
 if(invalid||count!=65||token[64]!='\n'||memcmp(token,pending_entry.token,64)){
  refuse("pending entry loading release differs");return;
 }
 uint32_t initial_setup=MEM32(0x002fb1a8u);
 if(!appearance_span(initial_setup,0x1ad4))return;
 uint32_t initial_users=MEM32(initial_setup+4),manager=MEM32(0x002fb1a4u);
 uint32_t scene=MEM32(manager+0x18);
 uint64_t profile=(uint64_t)initial_users+0x177cu+(uint64_t)hub.profile*0x5950u;
 if(profile>0xffffffffu||!appearance_span((uint32_t)profile,0x5950)||MEM8((uint32_t)profile+8)!=1||
    !appearance_span(scene,0x48)||MEM32(scene)!=0x0029d5c4u)return;
 /* Original77040 calls the manager-owned Crib scene (78E80), whose +34
  * renderer goes to5C0A0;5AC60 then owns renderer+DD0. */
 uint32_t renderer=MEM32(scene+0x34);
 if(!appearance_span(renderer,0xdd4)||!appearance_span(MEM32(renderer+0xdd0),4))return;
 DjttCampaignPlan plan;char hash[65];
 if(!djtt_campaign_v2_ready(1,&plan,hash))return;
 if(plan.event!=(entry_mode==2?75u:70u)||strcmp(plan.checkpoint,pending_entry.checkpoint)||strcmp(hash,pending_entry.plan)||
    !bounded_proof_hash(getenv("RECOMP_DJTT_NATIVE_ENTRY_PROOF"),pending_entry.proof)){
  refuse("pending entry binding changed before initial release");return;
 }
 uint32_t setup=MEM32(0x002fb1a8u);
 if(!appearance_span(setup,0x1ad4)){refuse("pending entry profile shell extent");return;}
 departing_story_flow=MEM32(setup+0x38c);selected_users=MEM32(setup+4);preserved_cleanup=preserved_profile_cache=0;
 /* The Map route already refreshed the original outfit-derived Charisma.
  * A cold Crib entry has not. Run that original profile method before the
  * identity snapshot; never normalize away body changes in the actor audit. */
 if(refused)return;
 unsigned charisma=MEM32((uint32_t)profile+0x110);
 guest_call(sub_00014C20,(uint32_t)profile,0,NULL);
 fprintf(stderr,"[DJTT-NATIVE-ENTRY] PROFILE profile=%u original=00014c20 charisma=%u->%u; native derived cache refresh\n",hub.profile,charisma,MEM32((uint32_t)profile+0x110));
 if(refused)return;
 active_serial=1;transport_version=2;memcpy(active_plan_hash,hash,65);map_active=0;selected_source=-1;
 fprintf(stderr,"[DJTT-NATIVE-ENTRY] LAUNCH serial=1 event=%u token=%s profile=%u checkpoint=%s plan=%s proof=%s; no Map or source hub\n",plan.event,hub.token,hub.profile,plan.checkpoint,hash,pending_entry.proof);
 char command[80];snprintf(command,sizeof command,"MemCard.SetBMCurrentUserIndex(0,%u)",hub.profile);
 if(!fe_inject_command("Game.StartBattleMode()")||!fe_inject_command("Game.ResetMatchData()")||
    !fe_inject_command("Game.SetMatchRules(0)")||!fe_inject_command(command)||!fe_inject_command("Game.StartGame()"))
  refuse("pending entry original Battle start refused");
}

static void return_tick(void)
{
 const char *path=getenv("RECOMP_DJTT_NATIVE_RETURN"),*next_path=getenv("RECOMP_DJTT_NATIVE_HUB_NEXT");
 if(returned_serial==active_serial||!path||!*path||!next_path||!*next_path||!djtt_story_campaign_complete(active_serial))return;
 if(djtt_owned_return_waiting_save())return;
 FILE *f=fopen(path,"rb");if(!f)return;
 char raw[512];size_t n=fread(raw,1,sizeof raw,f);int bad=ferror(f)||!feof(f);fclose(f);DjttNativeReturn request;char request_hash[65];
 djtt_media_sha256(raw,n,request_hash);
 /* An already consumed request can remain in the mutable transport while
  * the source controller confirms the next physical summary. */
 if(!strcmp(request_hash,consumed_return))return;
 if(bad||!djtt_native_return_parse(raw,n,&request)||request.version!=transport_version||request.serial!=active_serial||strcmp(request.token,hub.token)||strcmp(request.plan_hash,active_plan_hash)||
    !capture_hash(active_serial,"result",65536,request.result_hash)||!capture_hash(active_serial,"summary",4096,request.summary_hash)){
  refuse("native return physical capture/plan binding differs");return;
 }
 f=fopen(next_path,"rb");if(!f){refuse("native return capsule missing");return;}
 char *bytes=malloc(DJTT_NATIVE_HUB_LIMIT+1);DjttNativeHub *next=malloc(sizeof *next);
 if(!bytes||!next){free(bytes);free(next);fclose(f);refuse("native return allocation");return;}
 n=fread(bytes,1,DJTT_NATIVE_HUB_LIMIT+1,f);bad=ferror(f);fclose(f);char hash[65];
 int valid=!bad&&n<=DJTT_NATIVE_HUB_LIMIT,owned_return=0;
 int first_pending=entry_mode&&hub.version==0;
 if(valid){djtt_media_sha256(bytes,n,hash);valid=!strcmp(hash,request.capsule_hash)&&djtt_native_hub_parse(bytes,n,next)&&
   ((owned_return=djtt_owned_return_validate(&hub,next,&request,selected_users))||
    djtt_native_return_capsule_compatible(&hub,next,(unsigned)entry_mode,active_serial,returned_serial)||
    (pending_entry.event==75&&djtt_native_entry75_first_return_compatible(&hub,next,(unsigned)entry_mode,active_serial,returned_serial))||
    (story_next_serial==active_serial&&entry_mode==1&&
     djtt_native_story_next_first_return_compatible(&hub,next,(unsigned)entry_mode,active_serial,returned_serial)))&&
   (!first_pending||phone_archive(next));}
 free(bytes);
 if(!valid){free(next);refuse("native return next source capsule differs");return;}
 if(!owned_return||direct_finish_serial!=active_serial)direct_finish_serial=0;
 else fprintf(stderr,"[DJTT-NATIVE-HUB] DIRECT-FINISH serial=%u phase=%u\n",active_serial,MEM32(0x003b8f30u));
 returned_serial=active_serial;memcpy(consumed_return,request_hash,65);
 compound_stage=compound_count=compound_protocol=0;compound_lineup[0]=0; /* A verified source hub retires the completed/retried round chain. */
 if(transport_version==2)fprintf(stderr,"[DJTT-NATIVE-HUB] RETURN-EPOCH serial=%u request=%s\n",active_serial,request_hash);
 fprintf(stderr,"[DJTT-NATIVE-HUB] RETURN serial=%u from=%s to=%s capsule=%s result=%s summary=%s\n",active_serial,hub.token,next->token,hash,request.result_hash,request.summary_hash);
 if(first_pending){
  if(story_next_serial==active_serial)fprintf(stderr,"[DJTT-NATIVE-ENTRY] COMPLETE-CHAIN serial=%u parent=1 from=%s to=%s; first actual source hub\n",active_serial,hub.token,next->token);
  else fprintf(stderr,"[DJTT-NATIVE-ENTRY] COMPLETE serial=1 from=%s to=%s; first actual source hub\n",hub.token,next->token);
 }
 hub=*next;memcpy(physical_capsule_hash,hash,65);free(next);entry_mode=0;cursor=venue_cursor=read_changes=0;selected_source=-1;buffer=0;
 if(owned_return){
  memcpy(settled_hub_token,hub.token,65);
  if(djtt_native_session_combat())djtt_story_campaign_retire_owned_capture(active_serial);
  /* This actual capsule adoption starts a new phone/read interval. The
   * source worker must not replay the pre-fight Hub's queue into this one. */
  fprintf(stderr,"[DJTT-NATIVE-HUB] loaded token=%s profile=%u messages=%u read-only=1\n",hub.token,hub.profile,hub.count);
  fprintf(stderr,"[DJTT-NATIVE-HUB] PHONE version=%u archive=%s sender-fields=4\n",hub.version,hub.archive_hash);
  fprintf(stderr,"[DJTT-NATIVE-HUB] bound native profile=%u\n",hub.profile);
  phone_event("bind",hub.version,hub.count,hub.archive_hash);
 }

 const char *record=getenv("RECOMP_DJTT_NATIVE_RECORD_RETURN");
 if(record&&!strcmp(record,"1")){char mark[64];snprintf(mark,sizeof mark,"djtt-native-return-%u",active_serial);recorder_mark(mark);}
 const char *cleanup=getenv("RECOMP_DJTT_NATIVE_RESULT_CLEANUP");
 if(cleanup&&!strcmp(cleanup,"1")){
  /* A direct Battle-to-Story return bypasses the normal frontend route.
   * Release the original user-ID/thumbnail controllers through its own
   * registered teardown before starting another Crib load. */
  if(!fe_inject_command("Battle.EndUserIDThumbCtrl()")){refuse("native result controller cleanup command refused");return;}
  uint32_t frontend=MEM32(0x002fb17cu);
  if(!appearance_span(frontend,0xfc)){refuse("native result controller registry extent");return;}
  for(unsigned i=0;i<17;++i)if(MEM32(frontend+0xb8+4*i)){refuse("original native result controller cleanup left a controller");return;}
  fprintf(stderr,"[DJTT-NATIVE-HUB] RESULT-CLEANUP serial=%u controllers=0; original Battle.EndUserIDThumbCtrl\n",active_serial);
 }
 char command[80];snprintf(command,sizeof command,"MemCard.SetCurrentUserIndex(%u,0)",hub.profile);
 /* The original user-ID route binds frontend slot-1 and hero slot0 before
  * StartStoryMode. A completed Battle encounter no longer owns that frontend
  * binding; reproduce the same original commands rather than poking input. */
 if(!fe_inject_command(command)||!fe_inject_command("Controller.ControllerSetup(-1,0,99,0)")||
    !fe_inject_command("Controller.ControllerSetup(0,0,99,0)")||!fe_inject_command("Game.StartStoryMode(0,0)"))
  refuse("native Crib return command refused");
}

/* Source offers, names, bodies, portraits and native assets must be identical
 * to the current view. Its flags have already changed through native READ.
 * Only the external source checkpoint token is allowed to catch up. */
static void refresh_tick(void)
{
 static char consumed[65];const char *path=getenv("RECOMP_DJTT_NATIVE_REFRESH");
 if(!path||!*path)return;
 FILE *f=fopen(path,"rb");if(!f)return;
 char raw[256],request_hash[65];size_t n=fread(raw,1,sizeof raw,f);int bad=ferror(f)||!feof(f);fclose(f);
 djtt_media_sha256(raw,n,request_hash);if(!strcmp(request_hash,consumed))return;
 DjttNativeRefresh request;const char *next_path=getenv("RECOMP_DJTT_NATIVE_REFRESH_CAPSULE");
 if(bad||hub.version!=3||!read_changes||!next_path||!*next_path||!djtt_native_refresh_parse(raw,n,&request)||strcmp(request.token,hub.token)||request.reads>read_changes){refuse("native read refresh has no matching observed reads/view");return;}
 /* An observed read can overtake the external controller's view. That old
  * count can never become current again while this token is active. Report
  * its disposition before the producer replaces either transport file. */
 if(request.reads<read_changes){
  static char stale[65];
  if(strcmp(stale,request_hash)){memcpy(stale,request_hash,65);fprintf(stderr,"[DJTT-NATIVE-HUB] REFRESH-STALE request=%s published=%u observed=%u; waiting for observed reads\n",request_hash,request.reads,read_changes);}
  return;
 }
 f=fopen(next_path,"rb");if(!f){refuse("native read refresh capsule missing");return;}
 char *bytes=malloc(DJTT_NATIVE_HUB_LIMIT+1);DjttNativeHub *next=malloc(sizeof *next);
 if(!bytes||!next){free(bytes);free(next);fclose(f);refuse("native read refresh allocation");return;}
 n=fread(bytes,1,DJTT_NATIVE_HUB_LIMIT+1,f);bad=ferror(f);fclose(f);char hash[65];
 int valid=!bad&&n<=DJTT_NATIVE_HUB_LIMIT,owned_return=0;
 if(valid){djtt_media_sha256(bytes,n,hash);valid=!strcmp(hash,request.capsule_hash)&&djtt_native_hub_parse(bytes,n,next)&&!strcmp(next->token,request.next_token);}
 free(bytes);
 if(valid)valid=djtt_native_refresh_matches(&hub,next,&request,read_changes);
 if(!valid){free(next);refuse("native read refresh changed unobserved flags, text, assets or offers");return;}
 fprintf(stderr,"[DJTT-NATIVE-HUB] REFRESH from=%s to=%s capsule=%s reads=%u request=%s; observed native reads only\n",hub.token,next->token,hash,request.reads,request_hash);
 /* The comparison proved that the complete view already equals the
  * observed native state. Preserve live phone iterators and a genuine cached
  * Map choice; only its external checkpoint token is catching up. */
 if(selected_source>=0)fprintf(stderr,"[DJTT-NATIVE-HUB] REFRESH-SELECTION source=%d from=%s to=%s; cached offer unchanged\n",selected_source,hub.token,next->token);
 memcpy(hub.token,next->token,sizeof hub.token);memcpy(physical_capsule_hash,hash,65);free(next);memcpy(consumed,request_hash,65);read_changes=0;
}

static int appearance_span(uint32_t p,unsigned n)
{
 return n&&((p>=0x10000u&&p<=0x08000000u-n)||(p>=0x80010000u&&p<=0x88000000u-n));
}
void djtt_native_hub_appearance_enter(uint32_t code,uint32_t self,uint32_t stack)
{
 djtt_native_new_game_flow(code,self,stack);
}

static void native_portraits_start(void)
{
 uint32_t self=g_ecx;sub_0004C130();
 if(!ready()||!appearance_span(self,0xc2c))return;
 uint32_t setup=MEM32(0x002fb1a8u),profile=0;
 if(appearance_span(setup,0x1ad4)){
  uint64_t p=(uint64_t)MEM32(setup+4)+0x177cu+(uint64_t)hub.profile*0x5950u;
  if(p<=0xffffffffu&&appearance_span((uint32_t)p,0x5950))profile=(uint32_t)p;
 }
 fprintf(stderr,"[DJTT-NATIVE-PORTRAIT] controllers=%08x,%08x,%08x,%08x profile=%u loaded=%u photo=%u; original portrait factory\n",MEM32(self+0xc1c),MEM32(self+0xc20),MEM32(self+0xc24),MEM32(self+0xc28),hub.profile,profile?MEM8(profile+8):0,profile?MEM8(profile+0x4d8a):0);
}
static void native_portrait_select(void)
{
 unsigned slot;uint32_t self=g_ecx;
 if(ready()&&selected_id(&slot)&&slot<4&&appearance_span(self,0xc2c)&&!MEM32(self+0xc1c+4*slot)){
  refuse("original native portrait factory did not create selected profile controller");finish(0);return;
 }
 sub_0004C060();
}

static int physical_admit(const DjttCampaignPlan *plan)
{
 if(!plan||plan->version!=5)return 1;
 DjttCampaignPhysical a;
 if(!ready()||physical_serial||!djtt_campaign_physical_claim(plan,&a))return 0;
 unsigned pin=0;for(unsigned i=0;i<hub.venue_count;++i)if(hub.venues[i].source_id==6)pin=hub.venues[i].fe_id;
 DjttCampaignPhysicalSource v={1,hub.version,hub.profile,active_serial,returned_serial,(unsigned)selected_source,pin,(unsigned)entry_mode,transport_version,{0},{0}};
 memcpy(v.token,hub.token,65);memcpy(v.capsule,physical_capsule_hash,65);
 DjttCampaignPhysicalPlan p={0};p.serial=plan->match;p.event=plan->event;p.opponent=plan->opponent;p.venue=plan->venue;p.core=plan->opponent_core;p.ratio=plan->health_ratio;p.mode=plan->physical_mode;
 memcpy(p.limbs,plan->limbs,sizeof p.limbs);memcpy(p.receipt,plan->receipt,65);memcpy(p.checkpoint,plan->checkpoint,65);memcpy(p.admission,plan->physical_admission,65);
 if(!djtt_campaign_physical_initial_source_owned(&p,&a,&v))return 0;
 DjttVenueRequest request={DJTT_VENUE_API_VERSION,a.frontend,a.mode,a.key,a.manifest};
 if(!djtt_venue_campaign_arm(&request,a.serial,a.sha256))return 0;
 physical_serial=a.serial;physical_claim=a;
 fprintf(stderr,"[DJTT-NATIVE-PHYSICAL] ADMITTED serial=%u event=%u source=%u pin=%u profile=%u token=%s capsule=%s admission=%s selection=%s pack=%s\n",a.serial,plan->event,a.source,a.pin,a.profile,a.token,a.capsule,a.sha256,a.selection,a.manifest);
 return 1;
}
int djtt_native_hub_physical_apply(unsigned serial,uint32_t setup,const char *admission)
{
 if(!ready()||!serial||serial!=active_serial||!appearance_span(setup,0x1ad4)||setup!=MEM32(0x002fb1a8u))return 0;
 /* Installed CAP imports bind the current serial when the typed plan arms the
  * registry. The older one-venue protocol also carries its admission digest. */
 if(!admission)return djtt_native_session_combat()&&djtt_venue_campaign_apply(serial,setup);
 return physical_serial==serial&&!strcmp(admission,physical_claim.sha256)&&djtt_venue_campaign_apply(serial,setup);
}
int djtt_native_hub_physical_loaded(unsigned serial,const char *admission)
{
 if(!serial||serial!=active_serial)return 0;
 if(!admission)return djtt_native_session_combat()&&djtt_venue_campaign_loaded(serial);
 return physical_serial==serial&&!strcmp(admission,physical_claim.sha256)&&djtt_venue_campaign_loaded(serial);
}
static void physical_retire(unsigned serial)
{
 if(physical_serial!=serial||!serial)return;
 djtt_venue_campaign_retire(serial);
 fprintf(stderr,"[DJTT-NATIVE-PHYSICAL] RETIRED serial=%u admission=%s; actual returned Crib.Enter\n",serial,physical_claim.sha256);
 physical_serial=0;memset(&physical_claim,0,sizeof physical_claim);
}

int djtt_native_hub_isolate_profile_result(uint32_t setup,uint32_t caller,unsigned slot)
{
 const char *opt=getenv("RECOMP_DJTT_NATIVE_PROFILE_RESULT_ISOLATION");
 if(!opt||strcmp(opt,"1")||!enabled()||!ready()||!appearance_span(setup,0x1ad4))return 0;
 DjttNativeProfileResult value={caller,active_serial,profile_result_isolation_serial,
  input_serial,native_bound_serial,input_setup,setup,slot};
 if(!djtt_native_profile_result_isolated(&value)||setup!=MEM32(0x002fb1a8u))return 0;
 fprintf(stderr,"[DJTT-NATIVE-PROFILE-RESULT] serial=%u caller=%08x slot=%u; native profile association omitted, source settlement unchanged\n",active_serial,caller,slot);
 return 1;
}

uint32_t djtt_native_hub_keep_profile_cache(uint32_t users,uint32_t caller)
{
 if(!enabled()||!ready()||users!=selected_users)return 0;
 uint32_t setup=MEM32(0x002fb1a8u);uint64_t address=(uint64_t)users+0x177cu+(uint64_t)hub.profile*0x5950u;
 if(!appearance_span(setup,0x1ad4)||address>0xffffffffu||!appearance_span((uint32_t)address,0x5950))return 0;
 DjttNativeCleanup v={0x000156a0u,caller,active_serial,returned_serial,input_serial,
  departing_story_flow,MEM32(setup+0x38c),g_edi,MEM32(setup+0x344),MEM32(0x003b8f30u),
  0,0,0,0,hub.profile,0,preserved_profile_cache,direct_finish_serial};
 if(automatic_exiting[0]){
  DjttNativeCleanup exit=v;exit.departing=automatic_departing_flow;exit.preserved=automatic_cache_kept;
  unsigned loaded=MEM8((uint32_t)address+8);
  fprintf(stderr,"[DJTT-NATIVE-HUB] AUTOMATIC-CACHE-OBSERVE parent=%u profile=%u caller=%08x loaded=%u phase=%u mode=%u current=%08x departed=%08x\n",active_serial,hub.profile,caller,loaded,exit.phase,exit.mode,exit.current,exit.departing);
  if(appearance_span(exit.current,4)&&MEM32(exit.current)==0x0028996cu&&
     djtt_native_automatic_cache_retained(&exit,loaded,1)){
   automatic_cache_kept=1;
   fprintf(stderr,"[DJTT-NATIVE-HUB] AUTOMATIC-KEEP-CACHE parent=%u profile=%u caller=%08x; retain already loaded selected profile during original menu bridge\n",active_serial,hub.profile,caller);
   return (uint32_t)address;
  }
 }
 if(!djtt_native_profile_cache_retained(&v,MEM8((uint32_t)address+8)))return 0;
 preserved_profile_cache|=caller==0x0001ec84u?1u:2u;
 fprintf(stderr,"[DJTT-NATIVE-HUB] KEEP-PROFILE-CACHE serial=%u profile=%u caller=%08x mask=%u; retain loaded selected profile only\n",active_serial,hub.profile,caller,preserved_profile_cache);
 return (uint32_t)address;
}

int djtt_native_hub_keep_battle_setup(uint32_t entry)
{
 if(!enabled()||!ready()||!appearance_span(input_setup,0x1ad4)||!appearance_span(g_esp,4))return 0;
 uint32_t setup=MEM32(0x002fb1a8u);if(setup!=input_setup||g_ecx!=setup)return 0;
 DjttNativeCleanup v={entry,MEM32(g_esp),active_serial,returned_serial,input_serial,
  departing_story_flow,MEM32(setup+0x38c),g_edi,MEM32(setup+0x344),MEM32(0x003b8f30u),
  MEM8(setup+0x1aaa),MEM32(setup+0x178),MEM8(setup+0x1aab),MEM8(setup+0x1abd),hub.profile,MEM8(setup+0x1e8),preserved_cleanup,direct_finish_serial};
 if(v.direct_finish&&v.direct_finish==v.returned&&entry==0x0001e840u)
  fprintf(stderr,"[DJTT-NATIVE-HUB] DIRECT-HANDOFF serial=%u parent=%u phase=%u\n",active_serial,v.returned,v.phase);
 if(!djtt_native_cleanup_preserves_staged_battle(&v))return 0;
 preserved_cleanup|=entry==0x0001e840u?1u:2u;
 fprintf(stderr,"[DJTT-NATIVE-HUB] KEEP-BATTLE-SETUP serial=%u reset=%08x departed=%08x current=%08x profile=%u mask=%u; old Crib cleanup cannot reset typed Battle state\n",active_serial,entry,departing_story_flow,v.current,hub.profile,preserved_cleanup);
 return 1;
}

static int native_controller_ids(uint32_t setup)
{
 const char *enabled=getenv("RECOMP_DJTT_NATIVE_CONTROLLER_RETURN");
 if(!enabled||strcmp(enabled,"1"))return 1;
 unsigned char expected[20];memcpy(expected,(const void*)XBOX_PTR(setup+0x1aa9),sizeof expected);
 if(expected[3]!=0||(expected[8]!=0xff&&expected[8]!=0x9d)||MEM32(setup+0x178)!=0||MEM32(setup+0x17c)!=1){refuse("original controller-return needs verified human0 and CPU1 ports");return 0;}
 if(refused)return 0;
 /* CPU physical slots may retain the original -99 reset sentinel. Keep it;
  * the registered routine treats negative physical ports as CPU entries.
  * Original chooseF2 calls this for each player before actor construction.
  * ControllerSetup leaves CID at its reset sentinel. Let the original module
  * derive IDs from the verified physical ports; do not write guest IDs here. */
 if(!fe_inject_command("Controller.ControllerReturn(0)")||!fe_inject_command("Controller.ControllerReturn(1)")){
  refuse("original controller-return command refused");return 0;
 }
 expected[4]=0;expected[9]=0xfe;
 if(memcmp(expected,(const void*)XBOX_PTR(setup+0x1aa9),sizeof expected)||MEM32(setup+0x178)!=0||MEM32(setup+0x17c)!=1){
  refuse("original controller-return changed another setup record or human/AI roles");return 0;
 }
 fprintf(stderr,"[DJTT-NATIVE-CONTROLLER-ID] serial=%u profile=%u ids=0,-2; original ControllerReturn\n",active_serial,hub.profile);
 return !refused;
}

int djtt_native_hub_note_input(unsigned serial,uint32_t setup)
{
 if(!ready()||serial!=active_serial||serial<=returned_serial||MEM8(setup+0x1aa9)>3)return 0;
 if(input_serial==serial)return input_setup==setup&&input_port==MEM8(setup+0x1aa9);
 input_serial=serial;input_setup=setup;input_port=MEM8(setup+0x1aa9);input_frontend=MEM8(setup+0x1aaa);
 const char *isolate=getenv("RECOMP_DJTT_NATIVE_PROFILE_RESULT_ISOLATION");
 profile_result_isolation_serial=isolate&&!strcmp(isolate,"1")?serial:0;
 if(!native_controller_ids(setup))return 0;
 fprintf(stderr,"[DJTT-NATIVE-INPUT] SNAPSHOT serial=%u port=%u setup=%08x; typed native setup\n",serial,input_port,setup);return 1;
}

/* Read-only research snapshot of the original loader's I/O requests. It
 * neither completes an operation nor signals an event. While actor/input
 * binding or return is pending, retain small private snapshots at 1/30/60s. Original
 * 1E4EC0 reserves TWO B8-byte contexts (170 total), not32 contexts. */
static void native_loading_observe(uint32_t manager)
{
 const char *directory=getenv("RECOMP_DJTT_NATIVE_IO_PROBE"),*observe=getenv("RECOMP_TEST_OBSERVATIONS");
 if(!directory||!*directory||!observe||strcmp(observe,"1"))return;
 static unsigned pending,captured;static uint64_t since;
 unsigned exiting=exit_probe_serial==active_serial&&active_serial;
 unsigned returning=!exiting&&active_serial&&returned_serial==active_serial&&crib_return_serial!=active_serial;
 if(!exiting&&!returning&&(active_serial<=returned_serial||native_bound_serial==active_serial)){pending=0;return;}
 uint64_t now=GetTickCount64();
 unsigned identity=active_serial|(exiting?0x80000000u:returning?0x40000000u:0);
 if(pending!=identity){pending=identity;since=now;captured=0;return;}
 uint64_t age=now-since;
 unsigned sample=!(captured&1)&&age>=1000?1:!(captured&2)&&age>=30000?2:!(captured&4)&&age>=60000?3:0;
 if(!sample)return;captured|=1u<<(sample-1);
 uint32_t table=MEM32(0x003c8f30u),setup=MEM32(0x002fb1a8u);
 if(!appearance_span(table,2*0xb8)){fprintf(stderr,"[DJTT-NATIVE-IO] serial=%u invalid original request-table extent; observation only\n",active_serial);return;}
 char path[2048];int n=snprintf(path,sizeof path,"%s/native-%s-%04u-io-%u.bin",directory,exiting?"exit":returning?"return":"loading",active_serial,sample);
 if(n<=0||(size_t)n>=sizeof path)return;
 FILE *f=fopen(path,"wbx");if(!f)return;
 unsigned format=exiting?3u:returning?4u:2u;
 uint32_t header[16]={0x304f4944u+(format<<24),format,64,active_serial,input_serial,native_bound_serial,returned_serial,
  hub.profile,table,manager,MEM32(manager+0x24),MEM32(manager+0x1c),setup,MEM32(0x003b8f30u),(uint32_t)now,(uint32_t)(now>>32)};
 unsigned char entries[2*0xb8],globals[0xa0],objects[2*0x80]={0};uint32_t pointers[2]={0};
 memcpy(entries,(const void*)XBOX_PTR(table),sizeof entries);
 memcpy(globals,(const void*)XBOX_PTR(0x003c8f30u),sizeof globals);
 for(unsigned i=0;i<2;++i){
  uint32_t object=MEM32(table+i*0xb8+0x10);
  if(MEM32(table+i*0xb8)&&appearance_span(object,0x80)){
   pointers[i]=object;memcpy(objects+i*0x80,(const void*)XBOX_PTR(object),0x80);
  }
 }
 int failed=fwrite(header,1,sizeof header,f)!=sizeof header||fwrite(entries,1,sizeof entries,f)!=sizeof entries||fwrite(globals,1,sizeof globals,f)!=sizeof globals||
  fwrite(pointers,1,sizeof pointers,f)!=sizeof pointers||fwrite(objects,1,sizeof objects,f)!=sizeof objects;
 failed|=ferror(f)!=0;failed|=fclose(f)!=0;
 fprintf(stderr,"[DJTT-NATIVE-IO] serial=%u sample=%u age_ms=%llu table=%08x phase=%u queued=%08x bytes=%zu io_error=%d; read-only original loader snapshot\n",
  active_serial,sample,(unsigned long long)age,table,header[10],header[11],sizeof header+sizeof entries+sizeof globals+sizeof pointers+sizeof objects,failed);
 if(!failed&&sample>=2&&!exiting&&!returning){
  char anchor[80];snprintf(anchor,sizeof anchor,"djtt.native.loading-stall(%u)",active_serial);xbox_NoteAnchorEvent(anchor);
  snprintf(anchor,sizeof anchor,"djtt-native-loading-stall-%u-%u",active_serial,sample);recorder_mark(anchor);
 }
}

/* The installed worker requests a CAP snapshot only after reproducing a
 * required original source selection. The guest still owns Crib and input. */
static void required_match_context(void)
{
 if(!djtt_native_session_combat()||!source_crib_entered||hub.version!=4||hub.venue_count||
    selected_source!=-1||!strcmp(admitted_required_token,hub.token)||!djtt_owned_crib_save_ready())return;
 const char *root=getenv("RECOMP_DJTT_SESSION_ROOT");
 if(!root||!*root){refuse("required match session root");return;}
 DjttNativeSessionContext scope;uint32_t users;char current[65];
 if(!djtt_native_hub_owned_crib(&scope,&users,current,0))return;
 /* Forced messages must be marked read and their original surface dismissed. */
 for(unsigned i=0;i<hub.count;++i)if(hub.messages[i].flag==2)return;
 char file[4096],raw[256];
 int length=snprintf(file,sizeof file,"%s/required-match.txt",root);
 if(length<1||(size_t)length>=sizeof file){refuse("required match context path");return;}
 FILE *f=fopen(file,"rb");if(!f)return;
 size_t size=fread(raw,1,sizeof raw,f);int bad=ferror(f);fclose(f);
 DjttNativeRequiredMatch request;
 if(bad||!djtt_native_required_match_parse(raw,size,&request)){refuse("required match context request");return;}
 if(request.menu!=scope.serial||request.profile!=scope.profile||strcmp(request.bank,scope.bank)||
    strcmp(request.nonce,scope.nonce)||strcmp(request.token,current))return;
 if(!djtt_native_cap_context_capture(hub.profile,request.source,request.pin,hub.token,users,1)){
  refuse("required match current native character context");return;
 }
 selected_source=(int)request.source;selected_users=users;required_event=request.event;required_pin=request.pin;
 memcpy(admitted_required_token,request.token,65);
 fprintf(stderr,"[DJTT-NATIVE-HUB] REQUIRED source=%u pin=%u event=%u token=%s; current original Crib, no Map selection\n",
         request.source,request.pin,request.event,request.token);
}

/* Original run-module-manager tick: guest main thread, before its own update.
 * A selected source offer alone cannot launch. The source controller must first
 * confirm its prelude and publish a typed, byte-bound plan/request. */
void djtt_native_hub_tick(void)
{
 djtt_owned_initial_observe();
 djtt_owned_crib_save_observe();
 djtt_owned_wallet_observe();
 if(djtt_native_session_owned()&&!djtt_native_runtime_healthy()){
  /* Never release a held Save or switch mounts after worker failure. */
  if(ready())refuse("owned-source-worker-unavailable");
  return;
 }
 djtt_owned_crib_save_tick();
 djtt_native_new_game_tick();
 djtt_native_session_tick();
 if(!ready())return;
 uint32_t mgr=g_ecx;
 /* Allocated managers can use the contiguous upper alias. Validate its
  * address space and registry identity before reading state. */
 if(!((mgr>=0x10000u&&mgr<=0x08000000u-0x28u)||(mgr>=0x80010000u&&mgr<=0x88000000u-0x28u))||mgr!=MEM32(0x002fb1a4u))return;
 native_loading_observe(mgr);
 if(MEM32(mgr+0x24)!=0||MEM32(mgr+0x1c)!=0)return;
 if(autosave_venue>=0&&djtt_owned_crib_save_ready()){
  int venue=autosave_venue;autosave_venue=-1;
  for(unsigned i=0;i<hub.venue_count;++i)
   if((unsigned)venue==hub.venues[i].source_id){confirm_venue(&hub.venues[i]);break;}
 }
 if(new_character_serial&&!active_serial&&!returned_serial&&djtt_native_new_game_initial_crib(new_character_serial,new_character_nonce)){
  int initial=djtt_owned_initial_step(new_character_serial,new_character_nonce);
  if(initial<0){refuse("initial-native-source-save");return;}
  if(!initial)return;
 }
 if(entry_mode&&!active_serial){pending_entry_tick();return;}
 if(active_serial>returned_serial){
  if(native_bound_serial!=active_serial&&djtt_campaign_mapped_active()&&MEM32(0x003b8f30u)==1){
   uint32_t setup=MEM32(0x002fb1a8u),cm=MEM32(0x002fb1acu);
   int valid_setup=(setup>=0x10000u&&setup<=0x08000000u-0x1ad4u)||(setup>=0x80010000u&&setup<=0x88000000u-0x1ad4u);
   int valid_cm=(cm>=0x10000u&&cm<=0x08000000u-0xa18u)||(cm>=0x80010000u&&cm<=0x88000000u-0xa18u);
   if(!valid_setup||!valid_cm||input_serial!=active_serial||input_setup!=setup||MEM32(0x003b9088u)!=0||MEM32(0x003b9098u)!=0){refuse("typed native human controller binding changed");return;}
   /* CAP97 alone is not appearance identity. Fail before accepting input
    * if the selected native profile/character route was lost again. */
   if(input_frontend==99&&(MEM8(setup+0x1aaa)!=99||MEM8(setup+0x1e8)!=1||MEM8(setup+0x1abd)!=hub.profile||MEM8(setup+0x1aab)!=0)){
    refuse("selected native CAP appearance/profile routing lost before input binding");return;
   }
   unsigned rebuilt=0;
   if(!MEM32(cm+0x64)){
    /* The native handoff consumed the frontend records. Temporarily lend
     * its original factory the verified physical port via the original
     * setter, then restore every setup-record byte on this guest thread.
     * Fighter input, combat state and campaign/profile data are not written. */
    unsigned char before[20];memcpy(before,(const void*)XBOX_PTR(setup+0x1aa9),sizeof before);
    uint32_t set[3]={input_port,before[2],0};
    guest_call(sub_0001E690,setup,3,set);
    guest_call(sub_0001FC10,setup,0,NULL);
    set[0]=before[0];guest_call(sub_0001E690,setup,3,set);
    if(memcmp(before,(const void*)XBOX_PTR(setup+0x1aa9),sizeof before)){refuse("original input factory changed frontend setup records");return;}
    rebuilt=1;
   }
   if(!MEM32(cm+0x64)){refuse("original native factory did not bind P1");return;}
   if(physical_serial==active_serial&&!djtt_venue_campaign_loaded(active_serial)){refuse("physical resources/rules not loaded before input binding");return;}
   native_bound_serial=active_serial;
   direct_finish_serial=0;
   fprintf(stderr,"[DJTT-NATIVE-HUB] INPUT-BOUND serial=%u port=%u device=%08x original=0001fc10 rebuilt=%u metadata-restored=1\n",active_serial,input_port,MEM32(cm+0x64),rebuilt);
   if(InterlockedCompareExchange(&transition_state,(LONG)(100+active_serial),(LONG)active_serial)==(LONG)active_serial)
    fprintf(stderr,"[DJTT-NATIVE-TRANSITION] READY serial=%u; original actor/input bound\n",active_serial);
   char anchor[80];snprintf(anchor,sizeof anchor,"djtt.native.input-bound(%u)",active_serial);xbox_NoteAnchorEvent(anchor);
  }
  const char *diagnose=getenv("RECOMP_DJTT_NATIVE_INPUT_DIAGNOSTICS");
  static unsigned samples;
  if(diagnose&&!strcmp(diagnose,"1")&&MEM32(0x003b8f30u)==1&&++samples%120==1){
   uint32_t cm=MEM32(0x002fb1acu),setup=MEM32(0x002fb1a8u);
   int valid_cm=(cm>=0x10000u&&cm<0x08000000u-0x84u)||(cm>=0x80010000u&&cm<0x88000000u-0x84u);
   int valid_setup=(setup>=0x10000u&&setup<0x08000000u-0x348u)||(setup>=0x80010000u&&setup<0x88000000u-0x348u);
   fprintf(stderr,"[DJTT-NATIVE-INPUT] serial=%u ui=%d cpu=%u pad=%u held=%08x manager=%08x device0=%08x device1=%08x setup=%08x mode=%u\n",active_serial,xbox_HostInputUiActive(),MEM32(0x003b9088u),MEM32(0x003b9098u),MEM32(0x003b8f48u),cm,valid_cm?MEM32(cm+0x64):0,valid_cm?MEM32(cm+0x68):0,setup,valid_setup?MEM32(setup+0x344):~0u);
  }
  if(djtt_owned_wallet_step()<0){refuse("owned wallet/save gate refused");return;}
  if(automatic_tick())return;
  return_tick();return;
 }
 refresh_tick();if(refused)return;
 required_match_context();if(refused)return;
 const char *path=getenv("RECOMP_DJTT_NATIVE_LAUNCH"),*refresh=getenv("RECOMP_DJTT_NATIVE_REFRESH");
 if(!path||!*path||selected_source<0)return;
 if(required_event&&(!source_crib_entered||map_active))return;
 if(hub.version==3&&refresh&&*refresh&&read_changes)return;
 FILE *f=fopen(path,"rb");if(!f)return;
 char raw[256];size_t n=fread(raw,1,sizeof raw,f);int bad=ferror(f)||!feof(f);fclose(f);
 DjttNativeLaunch request;DjttCampaignPlan plan;char hash[65],request_hash[65];
 djtt_media_sha256(raw,n,request_hash);if(!strcmp(request_hash,consumed_launch))return;
 if(bad||!djtt_native_launch_parse(raw,n,&request)||request.serial!=(active_serial?active_serial:retired_owned_match)+1||(transport_version&&request.version!=transport_version)||strcmp(request.token,hub.token)||request.venue!=(unsigned)selected_source||
    !djtt_campaign_v2_peek(request.serial,&plan,hash)||strcmp(request.plan_hash,hash)||strcmp(request.checkpoint,plan.checkpoint)){
  refuse("direct launch source/selection/typed plan binding differs");return;
 }
 /* A later plan is verified by the existing render-to-guest generation
  * handoff. Its file being present alone is not readiness. */
 if(!djtt_campaign_v2_ready(request.serial,&plan,hash))return;
 if(strcmp(request.plan_hash,hash)||strcmp(request.checkpoint,plan.checkpoint)){refuse("verified native plan changed before release");return;}
 if(hub.version==4&&djtt_native_session_owned()){
  unsigned pin=99;
  if(required_event){
   if(required_event!=plan.event||strcmp(hub.token,admitted_required_token)){refuse("required match differs from its owned plan");return;}
   pin=required_pin;
  }else for(unsigned i=0;i<hub.venue_count;++i)if(hub.venues[i].source_id==(unsigned)selected_source)pin=hub.venues[i].fe_id;
  if(djtt_native_session_combat()&&!djtt_owned_return_predecessor(plan.match,plan.receipt)){
   refuse("owned match predecessor differs from last settled return");return;
  }
  if(!djtt_campaign_owned_admit(&plan,(unsigned)selected_source,pin,hub.profile,hub.token,selected_users)){refuse("owned launch lacks its current native character/Map confirmation");return;}
 }
 if((plan.version==7&&!djtt_venue_campaign_arm_installed(plan.venue,request.serial,hash))||!physical_admit(&plan)){
  refuse("physical venue source/capsule/profile/epoch or verified pack differs");return;
 }
 uint32_t previous_setup=MEM32(0x002fb1a8u);
 departing_story_flow=appearance_span(previous_setup,0x1ad4)?MEM32(previous_setup+0x38c):0;
 preserved_cleanup=0;preserved_profile_cache=0;
 selected_users=appearance_span(previous_setup,0x1ad4)?MEM32(previous_setup+4):0;
 if(required_event)required_active_serial=request.serial;
 if(!active_serial&&djtt_native_session_combat())returned_serial=retired_owned_match;
 required_event=required_pin=0;map_active=0;active_serial=request.serial;transport_version=request.version;memcpy(active_plan_hash,hash,65);memcpy(consumed_launch,request_hash,65);
 if(transport_version==2)fprintf(stderr,"[DJTT-NATIVE-HUB] EPOCH version=2 serial=%u request=%s\n",active_serial,request_hash);
 fprintf(stderr,"[DJTT-NATIVE-HUB] LAUNCH source=%u serial=%u event=%u checkpoint=%s plan=%s; no Battle-menu pad route\n",request.venue,request.serial,plan.event,plan.checkpoint,hash);
 char command[80];snprintf(command,sizeof command,"MemCard.SetBMCurrentUserIndex(0,%u)",hub.profile);
 /* Original StartGame configures the Battle path only when StartBattleMode
  * has installed its normal match-flow object. No original Story result or
  * unrelated Story-event setup is borrowed for a DJTT encounter. */
 if(!fe_inject_command("Game.StartBattleMode()")||!fe_inject_command("Game.ResetMatchData()")||
    !fe_inject_command("Game.SetMatchRules(0)")||!fe_inject_command(command)){
  refuse("direct native battle setup command refused");return;
 }
 int installed=djtt_native_session_combat();
 if(installed&&!djtt_story_campaign_arm_owned_launch(plan.match,hash)){
  refuse("direct native StartGame authorization refused");return;
 }
 int started=fe_inject_command("Game.StartGame()");
 if(installed&&!djtt_story_campaign_finish_owned_launch())started=0;
 if(!started)refuse("direct native start command refused");
}

int djtt_native_hub_input_is_bound(unsigned serial)
{ return !refused&&serial&&active_serial==serial&&active_serial>returned_serial&&input_serial==serial&&native_bound_serial==serial; }

int djtt_native_hub_owned_combat_plan(unsigned serial,const char *hash)
{
 return hash&&djtt_native_session_combat()&&djtt_native_hub_input_is_bound(serial)&&
        !strcmp(hash,active_plan_hash);
}

int djtt_native_hub_owned_match(DjttNativeOwnedMatch*out)
{
 if(!out||!djtt_native_session_owned()||hub.version!=4||!ready()||(!djtt_native_session_combat()&&active_serial!=1)||
 !djtt_native_hub_input_is_bound(active_serial)||!djtt_story_campaign_complete(active_serial))return 0;
 DjttCampaignPlan plan;char hash[65];DjttNativeSessionContext scope;
 if(!djtt_campaign_v2_peek(active_serial,&plan,hash)||!djtt_campaign_owned_plan(&plan)||strcmp(hash,active_plan_hash)||
 !djtt_native_session_context(hub.profile,selected_users,&scope))return 0;
 /* A direct environmental finish can consume the result before the
  * phase machine advances. Only after BOTH captures and the current plan
  * are verified, accept the original Dragon House history in that case. */
 if(MEM32(0x003b8f30u)!=3){
  uint32_t result=MEM32(0x003be13cu);
  if(!djtt_native_session_combat()||plan.venue!=8||MEM32(0x003b9084u)!=5||
     MEM32(0x003be624u)!=1||(result!=0x08010012u&&result!=0x08010021u))return 0;
  /* The Results frontend can change phase before Crib teardown. Remember
   * the verified match, then require its signed return and exact successor. */
  direct_finish_serial=active_serial;
 }
 DjttNativeOwnedMatch value={0};value.match=active_serial;value.profile=hub.profile;value.users=selected_users;
 memcpy(value.token,hub.token,65);memcpy(value.plan,active_plan_hash,65);*out=value;return 1;
}

/* Read-only initial save scope: actual attached creator, before any match. */
int djtt_native_hub_owned_initial(unsigned menu,const char*nonce,DjttNativeSessionContext*out,uint32_t*users,char token[65])
{
 if(!out||!users||!token||!nonce||!djtt_native_session_owned()||hub.version!=4||!ready()||!menu||menu!=new_character_serial||strcmp(nonce,new_character_nonce)||
 active_serial||returned_serial||input_serial||native_bound_serial||entry_mode||djtt_native_transition_state()||!appearance_span(selected_users,0x5ac80)||MEM32(selected_users+0x5ac7c)!=hub.profile)return 0;
 DjttNativeSessionContext value;if(!djtt_native_session_context(hub.profile,selected_users,&value)||value.serial!=menu||strcmp(value.nonce,nonce))return 0;
 *out=value;*users=selected_users;memcpy(token,hub.token,65);return 1;
}

int djtt_native_hub_required_pending(void)
{
 return required_event!=0||required_active_serial>returned_serial;
}

/* Native Crib keys remain original outside owned save and battle handoffs. */
int djtt_native_hub_owned_actions_ready(void)
{
 if(!djtt_native_session_owned()||hub.version!=4)return 1;
 if(djtt_native_hub_required_pending())return 0;
 if(!new_character_serial)return djtt_owned_crib_save_ready();
 return djtt_owned_initial_ready(new_character_serial,new_character_nonce)&&djtt_owned_crib_save_ready();
}

/* Existing actor/result epochs are not reset by this read-only Save scope. */
int djtt_native_hub_owned_crib(DjttNativeSessionContext*out,uint32_t*users,char token[65],int saving)
{
 if(!out||!users||!token||saving<0||saving>2||!djtt_native_session_owned()||hub.version!=4||!ready()||(map_active&&saving!=2)||selected_source!=-1||entry_mode||djtt_native_transition_state()||
 !appearance_span(selected_users,0x5ac80)||MEM32(selected_users+0x5ac7c)!=hub.profile)return 0;
 DjttNativeSessionContext value;
 if(!(saving==1?djtt_native_session_save_context(hub.profile,selected_users,&value):djtt_native_session_context(hub.profile,selected_users,&value)))return 0;
 if(active_serial||returned_serial||input_serial||native_bound_serial){if(!owned_settled_retirement(value.serial,value.nonce))return 0;}
 if(new_character_serial&&!djtt_owned_initial_ready(new_character_serial,new_character_nonce))return 0;
 *out=value;*users=selected_users;memcpy(token,hub.token,65);return 1;
}
