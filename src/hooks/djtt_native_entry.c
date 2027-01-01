/* Default-off native Story picker observer. A separate controller must bind a
 * request to a campaign slot and release it; menu selection cannot start a fight
 * or authorize any save/credit. The native APT owns rendering and navigation. */
#include "host.h"
#include "djtt_native_entry.h"
#include "djtt_native_runtime.h"
#include "djtt_owned_return.h"
#include "djtt_owned_crib_save.h"
#include "djtt_native_hub.h"
#include "djtt_native_bank_probe.h"
#include "djtt_native_shop_probe.h"
#include "djtt_native_new_game.h"
#include "djtt_native_session.h"
#include "djtt_native_session_owner.h"
#include "guest_call.h"
extern void sub_00068BA0(void);
#include "djtt_native_entry_protocol.h"
#include <stdio.h>
#include <stdlib.h>

static DjttEntryState state;
static int profile_first,profile_create;
static HOST_TLS int reply_ok,read_only_reply;
static int enabled(void){const char *v=getenv("RECOMP_DJTT_NATIVE_CAMPAIGN_PICKER");return v&&!strcmp(v,"1");}
static int owned_training_menu(DjttNativeSessionContext *owner,uint32_t *users)
{
 const char *gym=getenv("RECOMP_DJTT_DEVELOPMENT_GYM"),*probe=getenv("RECOMP_DJTT_NATIVE_SHOP_PROBE");
 char token[65];
 return gym&&!strcmp(gym,"1")&&probe&&!strcmp(probe,"1")&&djtt_native_session_combat()&&
        djtt_native_shop_probe_in_gym()&&djtt_native_hub_owned_crib(owner,users,token,0);
}
int djtt_native_entry_command(const char *text)
{
 if(!text)return 0;
 read_only_reply=0;
 if(djtt_native_session_blocks(text)){
  reply_ok=0;read_only_reply=1;return 1;
 }
 if(!strcmp(text,"Campaign.ProfileOpen()")){
  read_only_reply=1;
  reply_ok=enabled()&&state.phase==DJCE_TAKEOVER&&djtt_native_session_owned()&&
           djtt_native_runtime_healthy()&&djtt_native_bank_select_continue();
  if(reply_ok){profile_first=1;profile_create=0;fprintf(stderr,"[DJTT-CAMPAIGN-PICKER] PROFILE-FIRST serial=%u\n",state.serial);}
  else if(state.phase==DJCE_TAKEOVER)state.phase=DJCE_PICKER;
  return 1;
 }
 if(!strcmp(text,"Campaign.SaveQuit()")){read_only_reply=1;reply_ok=djtt_owned_crib_save_begin();return 1;}
 if(djtt_owned_crib_save_command(text)){read_only_reply=1;reply_ok=1;return 1;}
 if(!strcmp(text,"Campaign.InitialReady()")){read_only_reply=1;reply_ok=djtt_native_hub_owned_actions_ready();return 1;}
 if(!strcmp(text,"Campaign.ResultContinue()")){read_only_reply=1;reply_ok=djtt_owned_result_continue();return 1;}
 if(!strncmp(text,"Campaign.ProfileChoice(",23)){
  read_only_reply=1;reply_ok=0;
  if(profile_first){
   if(!djtt_native_runtime_healthy()||!djtt_native_bank_profile_active())return 1;
   if(!strcmp(text,"Campaign.ProfileChoice(create)")){
    reply_ok=djtt_native_session_prepare_new(state.serial);
    profile_create=reply_ok;
   }else if(strlen(text)==25&&text[23]>='0'&&text[23]<='3'&&text[24]==')'){
    reply_ok=djtt_native_session_choose_continue(state.serial,(unsigned)(text[23]-'0'));
    if(reply_ok){profile_create=0;state.phase=DJCE_PENDING;}
   }
   fprintf(stderr,"[DJTT-PROFILE-CHOICE] profile-first create=%d accepted=%d\n",profile_create,reply_ok);
   return 1;
  }
  if(!strcmp(text,"Campaign.ProfileChoice(create)"))reply_ok=djtt_native_session_profile_choice(1,0);
  else if(strlen(text)==25&&text[23]>='0'&&text[23]<='3'&&text[24]==')')reply_ok=djtt_native_session_profile_choice(0,(unsigned)(text[23]-'0'));
  return 1;
 }
 if(profile_first&&profile_create&&(!strcmp(text,"Game.StartStoryMode(1,0)")||!strcmp(text,"Game.StartStoryMode( 1,0 )"))){
  profile_create=0;
  reply_ok=djtt_native_runtime_healthy()&&djtt_native_new_game_begin_profile(state.serial);
  if(reply_ok){state.phase=DJCE_PENDING;djtt_native_session_new_requested(state.serial);}
  return 1;
 }
 if(!strcmp(text,"Campaign.NamedMap()")){read_only_reply=1;reply_ok=djtt_native_hub_named_map();return 1;}
 if(!strcmp(text,"Campaign.GymNeedsSave()")){read_only_reply=1;reply_ok=djtt_native_hub_gym_needs_save();return 1;}
 DjttNativeSessionContext gym_owner;uint32_t gym_users;
 if(!strcmp(text,"Campaign.GymTrainingOnly()")){
  read_only_reply=1;reply_ok=owned_training_menu(&gym_owner,&gym_users);
  if(reply_ok)fprintf(stderr,"[DJTT-NATIVE-GYM] TRAINING-MENU; original submenu selection held before debit\n");
  return 1;
 }
 static const char batch[]="Campaign.GymTrainingBatch(";
 if(!strncmp(text,batch,sizeof batch-1)){
  read_only_reply=1;
  reply_ok=!owned_training_menu(&gym_owner,&gym_users)||
           djtt_native_shop_probe_training_batch(text+sizeof batch-1,gym_owner.profile,gym_users);
  return 1;
 }
 if(djtt_native_shop_probe_purchase_call(text)&&owned_training_menu(&gym_owner,&gym_users)&&
    !djtt_native_shop_probe_training_available(gym_owner.profile,gym_users)){
  djtt_native_shop_probe_purchase_denied();
  fprintf(stderr,"[DJTT-NATIVE-GYM] TRAINING-ONLY; unsupported purchase stopped before original callback\n");
  read_only_reply=1;reply_ok=0;return 1;
 }
 if(!strcmp(text,"Campaign.PhoneV3()")){
  read_only_reply=1;reply_ok=djtt_native_hub_source_phone();
  static unsigned observed;const char *qa=getenv("RECOMP_TEST_OBSERVATIONS");unsigned bit=1u<<(reply_ok?1:0);
  if(qa&&!strcmp(qa,"1")&&!(observed&bit)){observed|=bit;fprintf(stderr,"[DJTT-SHARED-PHONE] source=%d; read-only portrait scheme\n",reply_ok);}
  return 1;
 }
 if(djtt_native_new_game_command(text)){reply_ok=djtt_native_new_game_reply();return 1;}
 if(!enabled())return 0;
 if(strncmp(text,"Campaign.",9))return 0;
 reply_ok=0;
 if(!strcmp(text,"Campaign.Probe(bank-b)")){
  if(state.phase==DJCE_TAKEOVER&&djtt_native_bank_probe_select(1)){state.phase=DJCE_STOCK;reply_ok=1;}
  fprintf(stderr,"[DJTT-SAVE-BANK-PROBE] ADMISSION serial=%u accepted=%d phase=%u\n",state.serial,reply_ok,(unsigned)state.phase);
  return 1;
 }
 DjttEntryAction action=djtt_entry_parse(text);
 DjttEntryPhase previous=state.phase;
 if((action==DJCE_NEW||action==DJCE_CONTINUE)&&djtt_native_session_owned()&&!djtt_native_runtime_healthy())return 1;
 int accepted=0;
 if(action==DJCE_NEW&&state.phase==DJCE_TAKEOVER){
  /* Owned episodes create their paths BEFORE the old director checks them.
   * A configured production New may never fall through as observer-only. */
  if(djtt_native_session_owned()){
   if(!djtt_native_session_prepare_new(state.serial)||!djtt_native_new_game_enabled()||!djtt_native_new_game_begin(state.serial))return 1;
  }else if(djtt_native_new_game_enabled()&&!djtt_native_new_game_begin(state.serial))return 1;
 }
 if(action==DJCE_CONTINUE&&state.phase==DJCE_TAKEOVER&&djtt_native_session_owned()&&!djtt_native_session_begin_continue(state.serial))return 1;
 if(!(action==DJCE_FFNY&&state.phase==DJCE_PICKER&&djtt_native_bank_probe_enabled()&&
      !(djtt_native_bank_profile_active()?djtt_native_bank_cancel_continue():djtt_native_bank_probe_select(0))))
  accepted=djtt_entry_apply(&state,action);
 if(accepted&&action==DJCE_NEW)djtt_native_session_new_requested(state.serial);
 reply_ok=accepted;
 fprintf(stderr,"[DJTT-CAMPAIGN-PICKER] serial=%u action=%u previous=%u phase=%u accepted=%d command=%s\n",state.serial,(unsigned)action,(unsigned)previous,(unsigned)state.phase,accepted,text);
 if(accepted&&(action==DJCE_NEW||action==DJCE_CONTINUE))
  fprintf(stderr,"[DJTT-CAMPAIGN-PICKER] REQUEST serial=%u intent=%s; menu-only, source admission required\n",state.serial,action==DJCE_NEW?"new":"continue");
 return 1;
}
void djtt_native_entry_note_call(const char *text)
{
 if(!enabled()||!text)return;
 if(djtt_owned_crib_save_hold_exit(text))return;
 if(djtt_native_session_blocks(text)){
  djtt_native_session_restore_cancelled();
  if(djtt_native_session_blocks(text))return;
 }
 djtt_native_bank_probe_note(text);
 djtt_native_shop_probe_note(text);
 djtt_native_new_game_note(text);
 djtt_native_session_note(text);
 /* A real movie re-entry closes the frontend scope; it does not complete or
  * cancel a source transaction. A future worker must settle before re-entry. */
 if(!strcmp(text,"Control.GetScreenInfo(intMain/mainMenu.swf)")){
  if(profile_first&&state.phase==DJCE_TAKEOVER){
   djtt_native_session_cancel_picker();
   djtt_native_session_restore_cancelled();
  }
  fprintf(stderr,"[DJTT-CAMPAIGN-PICKER] MAIN-MENU serial=%u previous=%u\n",state.serial,(unsigned)state.phase);
  state.phase=DJCE_IDLE;
  profile_first=profile_create=0;
 }
}

/* The loader's ActionScript FuncCall returns _root.g_FuncRetValue AFTER
 * GetURL2 parses the native reply as name=value pairs. Bare "0" changes no
 * variable and leaves an earlier true result cached. Use the original active
 * UI allocator/free contract, exactly as the original callback does. */
void djtt_native_entry_return(void)
{
 const int boolean_reply=read_only_reply,approved=reply_ok;
 const char *ack=getenv("RECOMP_DJTT_NATIVE_PICKER_ACK");
 const int packet_reply=boolean_reply||(ack&&!strcmp(ack,"1"));
 GuestRegs saved;guest_regs_save(&saved);uint32_t value=0;
 if(packet_reply){
  const char *text=approved?"g_FuncRetValue=1":"g_FuncRetValue=0";
  uint32_t args[1]={(uint32_t)strlen(text)+1};
  recomp_func_t allocate=recomp_lookup(MEM32(0x3b1dd0));
  if(allocate)value=guest_call(allocate,0,1,args);
  if(((value>=0x10000u&&value<=0x08000000u-32)||(value>=0x80010000u&&value<=0x88000000u-32))){
   for(unsigned i=0;i<=strlen(text);++i)MEM8(value+i)=(uint8_t)text[i];
  }else{
   fprintf(stderr,"[DJTT-CAMPAIGN-PICKER] reply allocation failed; no admission packet\n");value=0;
  }
 }else{
  /* Legacy observation-only recipes did not consume an admission result. */
  g_esp-=32;uint32_t command=g_esp,args[1]={command};const char query[]="Game.GetLanguage()";
  for(unsigned k=0;k<sizeof query;++k)MEM8(command+k)=(uint8_t)query[k];
  value=guest_call(sub_00068BA0,0,1,args);
 }
 if(djtt_native_session_owned()&&!boolean_reply){
  static unsigned observed;if(observed++<32)fprintf(stderr,"[DJTT-SESSION-REPLY] approved=%d packet=%d value=%08x; native g_FuncRetValue response\n",approved,packet_reply,value);
 }
 guest_regs_restore(&saved);g_eax=value;g_esp+=4;
}
