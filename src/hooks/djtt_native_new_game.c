/* Default-off isolated New Game gate. The native FFNY creator owns all
 * appearance editing and persistence. This does not publish a DJTT campaign.
 * Opening receipts belong only to this private UI experiment, never earnings. */
#include "djtt_native_new_game.h"
#include "djtt_native_bank_probe.h"
#include "guest_call.h"
#include "fe_inject.h"
#include "djtt_native_character_setup.h"
#include "djtt_native_hub.h"
#include "djtt_native_session_owner.h"
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
extern void sub_000C3FF0(void);
extern void sub_000C3AE0(void);
extern void sub_000C1AF0(void);
static int initial_crib_entered;
static int held_profile_start;
static unsigned serial,phase,skipped,finishing;
static int in_sketch;
static uint32_t creator_flow,creator_graph;
static char episode[65],character_hash[65];
static int receipt_issued,source_attached,source_save_requested,source_exit_requested,source_menu_observed;
static int setup_reply,style_choice=-1,home_choice=-1;
static int complete_setup(void){const char *v=getenv("RECOMP_DJTT_NATIVE_NEW_GAME_SETUP");return v&&!strcmp(v,"1");}
static int deferred_hub(void){const char *p=getenv("RECOMP_DJTT_NATIVE_NEW_GAME_HUB");return p&&*p;}
static int hex64(const char *p){if(!p||strlen(p)!=64)return 0;for(unsigned i=0;i<64;++i)if(!((p[i]>='0'&&p[i]<='9')||(p[i]>='a'&&p[i]<='f')))return 0;return 1;}
static int same_event(const char *text,const char *event){for(;*text;++text){if(isspace((unsigned char)*text))continue;if(*text!=*event++)return 0;}return !*event;}
int djtt_native_new_game_reply(void){return setup_reply;}
static int span(uint32_t p,unsigned n){return(p>=0x10000u&&p<=0x08000000u-n)||(p>=0x80010000u&&p<=0x88000000u-n);}
int djtt_native_new_game_enabled(void)
{
 const char *v=getenv("RECOMP_DJTT_NATIVE_NEW_GAME_GATE"),*p=getenv("RECOMP_DJTT_NEW_GAME_COMPLETION");
 return v&&!strcmp(v,"1")&&p&&*p&&djtt_native_bank_probe_enabled();
}
static int begin_new(unsigned value,int profile_first)
{
 if(!djtt_native_new_game_enabled()||phase||!value)return 0;
 if(deferred_hub()){
  const char *nonce=getenv("RECOMP_DJTT_NATIVE_NEW_GAME_NONCE"),*capsule=getenv("RECOMP_DJTT_NATIVE_NEW_GAME_CAPSULE");
  if(!complete_setup()||!hex64(nonce)||!capsule||!*capsule)return 0;
  memcpy(episode,nonce,65);
 }
 if(profile_first?!djtt_native_bank_profile_active():!djtt_native_bank_probe_select_fresh())return 0;
 serial=value;phase=1;held_profile_start=profile_first;
 fprintf(stderr,"[DJTT-NEW-GAME] REQUEST serial=%u phase=opening token=%s; isolated native save bank, source campaign not loaded\n",serial,getenv("RECOMP_DJTT_NATIVE_BANK_PROBE"));
 fe_inject_command("Audio.FadeMusic()");return 1;
}
int djtt_native_new_game_begin(unsigned value){return begin_new(value,0);}
int djtt_native_new_game_begin_profile(unsigned value){return begin_new(value,1);}
static void opening_poll(void)
{
 if(phase!=1)return;
 FILE *f=fopen(getenv("RECOMP_DJTT_NEW_GAME_COMPLETION"),"rb");if(!f)return;
 char raw[128],expected[128];size_t n=fread(raw,1,sizeof raw,f);int bad=ferror(f)||!feof(f);fclose(f);
 const char *kinds[]={"natural","skip"};
 for(unsigned i=0;!bad&&i<2;++i){int len=snprintf(expected,sizeof expected,"DJNI1\n%s\n%u\n%s\n",getenv("RECOMP_DJTT_NATIVE_BANK_PROBE"),serial,kinds[i]);
  if(len>0&&(size_t)len==n&&!memcmp(raw,expected,n)){
   phase=2;fprintf(stderr,"[DJTT-NEW-GAME] OPENING-COMPLETE serial=%u kind=%s; creator admission only\n",serial,kinds[i]);return;
  }
 }
}
/* -1 leaves the original profile menu alone outside a New episode. */
int djtt_native_new_game_profile_choice(int create)
{
 if(!djtt_native_new_game_enabled()||!phase)return -1;
 return phase==2&&create;
}
void djtt_native_new_game_note(const char *text)
{
 if(!djtt_native_new_game_enabled()||!phase||!text)return;
 if(!held_profile_start)opening_poll();
 if(!strcmp(text,"Control.GetScreenInfo(story/Sketch.swf)")||!strcmp(text,"Control.GetScreenInfo(story/sketch.swf)")){in_sketch=1;if(phase==2)phase=3;}
 if(complete_setup()&&phase==5&&!strncmp(text,"Game.ChooseFightingStyle(",25)&&strlen(text)==27&&text[25]>='0'&&text[25]<='4'&&text[26]==')')style_choice=text[25]-'0';
 if(complete_setup()&&phase==7&&!strcmp(text,"Control.GetScreenInfo(story/crib.swf)")){
  if(!receipt_issued&&!djtt_native_character_receipt(serial,getenv("RECOMP_DJTT_NATIVE_BANK_PROBE"),style_choice,home_choice)){fprintf(stderr,"[DJTT-NEW-SETUP] REFUSED reason=character-receipt\n");return;}
  fprintf(stderr,"[DJTT-NEW-SETUP] READY serial=%u style=%d home=%d; original native Crib, source hub attached=%d\n",serial,style_choice,home_choice,source_attached);phase=9;
 }
 if(source_attached&&phase==9&&!strcmp(text,"Crib.Enter()"))initial_crib_entered=1;
 if(source_attached&&phase==9){
  if(same_event(text,"MemCard.Save(story/crib.swf)"))source_save_requested=1;
  if(source_save_requested&&same_event(text,"Game.StartMainMenu(3)"))source_exit_requested=1;
  if(source_exit_requested&&same_event(text,"Control.GetScreenInfo(intMain/mainMenu.swf)")){
   source_menu_observed=1;
   if(djtt_native_hub_retire_new_character(serial,episode))phase=16;
   else{fprintf(stderr,"[DJTT-NEW-SETUP] REFUSED reason=source-retirement\n");phase=11;}
  }
 }
 if(!strcmp(text,"Game.StoryModeKick(0)")&&in_sketch&&phase==3){
  finishing=1;fprintf(stderr,"[DJTT-NEW-GAME] CREATOR-CONFIRMED serial=%u; native finish, redirect next record to native Crib\n",serial);
 }
}
int djtt_native_new_game_command(const char *text)
{
 setup_reply=0;
 if(source_attached&&phase!=16&&text&&(!strcmp(text,"Campaign.Entry(ffny)")||!strcmp(text,"Campaign.Entry(new)")||!strcmp(text,"Campaign.Entry(continue)")))return 1;
 if(text&&!strcmp(text,"Campaign.NewSetup()")){
  if(djtt_native_new_game_enabled()&&complete_setup()&&phase==5&&style_choice>=0){phase=8;setup_reply=1;fprintf(stderr,"[DJTT-NEW-SETUP] HOMETOWN serial=%u style=%d\n",serial,style_choice);}return 1;
 }
 if(!djtt_native_new_game_enabled()||!phase||!text)return 0;
 if(complete_setup()&&!strncmp(text,"Campaign.NewHometown(",21)){
  if(phase!=8||strlen(text)!=23||text[21]<'0'||text[21]>'4'||text[22]!=')'||!djtt_native_character_style((unsigned)style_choice))return 1;
  home_choice=text[21]-'0';phase=10;setup_reply=1;return 1;
 }
 if(complete_setup()&&(phase==8||phase==14)&&!strcmp(text,"Game.EnterTutorialMode()"))return 1;
 if(phase==1&&!strncmp(text,"Game.StartStoryMode(",20)){
  fprintf(stderr,"[DJTT-NEW-GAME] REFUSED serial=%u reason=opening-not-finished\n",serial);return 1;
 }
 return 0;
}
void djtt_native_new_game_flow(uint32_t code,uint32_t self,uint32_t stack)
{
 const char *v=getenv("RECOMP_DJTT_NATIVE_CREATOR_PROBE"),*qa=getenv("RECOMP_TEST_OBSERVATIONS");
 int probe=v&&!strcmp(v,"1")&&qa&&!strcmp(qa,"1");
 if((!probe&&!phase)||code!=0xc1240||!span(self,0x54)||!span(stack,4))return;
 static unsigned calls;
 if(++calls<=20)fprintf(stderr,"[DJTT-NEW-CREATOR] FLOW call=%u caller=%08x self=%08x vtable=%08x type=%u node=%08x stage=%u\n",calls,MEM32(stack),self,MEM32(self),MEM32(self+0xc),MEM32(self+0x10),MEM32(self+0x4c));
 if(MEM32(self)!=0x2abdd8)return;
 uint32_t graph=MEM32(self+4);if(!span(graph,0xd78))return;
 if(finishing&&self==creator_flow){
  if(complete_setup()){
   if(MEM32(self+0xc)!=2||MEM32(self+0x10)!=0x1b000027)return;
   uint32_t args[]={self+0xc};guest_call(sub_000C3FF0,graph,1,args);finishing=0;phase=5;creator_graph=graph;
   fprintf(stderr,"[DJTT-NEW-SETUP] STYLE-PICKER type=%u node=%08x; original sc01 bypass\n",MEM32(self+0xc),MEM32(self+0x10));return;
  }
  uint32_t args[]={self+0xc,MEM32(self+0x10)};guest_call(sub_000C3AE0,graph,2,args);finishing=0;phase=4;
  fprintf(stderr,"[DJTT-NEW-GAME] CREATOR-RETURN serial=%u type=%u node=%08x; original native Crib return, no fight result\n",serial,MEM32(self+0xc),MEM32(self+0x10));return;
 }
 if(skipped||(!probe&&phase!=2)||MEM32(stack)!=0x000c2005||MEM32(self+0xc)!=2||MEM32(self+0x10)!=0x1b00001b)return;
 uint32_t before=MEM32(self+0x10),args[]={self+0xc};
 guest_call(sub_000C3FF0,graph,1,args);skipped=1;creator_flow=self;
 fprintf(stderr,"[DJTT-NEW-CREATOR] INTRO-BYPASS before=%08x after=%08x type=%u; original native record advance, no source result\n",before,MEM32(self+0x10),MEM32(self+0xc));
}

static int creator_context(uint32_t *users)
{
 uint32_t manager=MEM32(0x2fb1a4),setup=MEM32(0x2fb1a8);
 if(!span(manager,0x28)||g_ecx!=manager||MEM32(manager+0x24)||MEM32(manager+0x1c))return 0;
 if(!span(setup,0x390)||!span(creator_flow,0x54)||MEM32(setup+0x38c)!=creator_flow||
    MEM32(creator_flow)!=0x2abdd8||MEM32(creator_flow+4)!=creator_graph||
    MEM32(creator_flow+0xc)!=1||MEM32(creator_flow+0x10)!=0x1500001c||MEM32(creator_flow+0x4c)!=5)return -1;
 *users=MEM32(setup+4);return 1;
}
int djtt_native_new_game_context_matches(const DjttNativeNewHub *request,uint32_t users)
{
 uint32_t actual=0;
 return request&&deferred_hub()&&phase==14&&receipt_issued&&creator_context(&actual)==1&&actual==users&&
  djtt_native_character_matches(users,(unsigned)style_choice,request->profile)&&
  djtt_native_new_hub_matches(request,getenv("RECOMP_DJTT_NATIVE_BANK_PROBE"),serial,request->profile,episode,character_hash);
}
int djtt_native_new_game_retire_expected(unsigned value,const char *nonce)
{
 return source_attached&&phase==9&&source_save_requested&&source_exit_requested&&source_menu_observed&&value==serial&&nonce&&!strcmp(nonce,episode);
}
static void return_crib(void)
{
 /* Original ContinueLoad stage0 returns THIS context to native mode15. */
 phase=7;MEM32(creator_flow+0x4c)=0;guest_call(sub_000C1AF0,creator_flow,0,0);
 fprintf(stderr,"[DJTT-NEW-SETUP] RETURN-SAME-FLOW type=%u node=%08x stage=%u; original ContinueLoad Crib branch\n",MEM32(creator_flow+0xc),MEM32(creator_flow+0x10),MEM32(creator_flow+0x4c));
}
void djtt_native_new_game_tick(void)
{
 if(held_profile_start&&phase==1){
  uint32_t manager=MEM32(0x2fb1a4);
  if(!span(manager,0x28)||manager!=g_ecx||MEM32(manager+0x24)||MEM32(manager+0x1c))return;
  opening_poll();
  if(phase==2){
   held_profile_start=0;
   if(!fe_inject_command("Game.StartStoryMode(1,0)"))phase=11;
  }
  return;
 }
 if((phase!=10&&phase!=14)||!complete_setup())return;
 uint32_t users=0;int context=creator_context(&users);if(!context)return;
 if(context<0){fprintf(stderr,"[DJTT-NEW-SETUP] REFUSED reason=creator-return-context\n");phase=11;return;}
 if(phase==10){
  if(!deferred_hub()){return_crib();return;}
  if(!djtt_native_character_receipt_episode(serial,getenv("RECOMP_DJTT_NATIVE_BANK_PROBE"),style_choice,home_choice,episode,character_hash)){
   fprintf(stderr,"[DJTT-NEW-SETUP] REFUSED reason=episode-character-receipt\n");phase=11;return;
  }
  receipt_issued=1;phase=14;
  fprintf(stderr,"[DJTT-NEW-SETUP] TUTORIAL-READY serial=%u style=%d home=%d nonce=%s character=%s; same native style context, no Crib yet\n",serial,style_choice,home_choice,episode,character_hash);return;
 }
 FILE *file=fopen(getenv("RECOMP_DJTT_NATIVE_NEW_GAME_HUB"),"rb");if(!file)return;
 char raw[512];size_t n=fread(raw,1,sizeof raw,file);int bad=ferror(file)||!feof(file);fclose(file);DjttNativeNewHub request;
 if(bad||!djtt_native_new_hub_parse(raw,n,&request)||!djtt_native_new_game_context_matches(&request,users))goto refuse;
 file=fopen(getenv("RECOMP_DJTT_NATIVE_NEW_GAME_CAPSULE"),"rb");if(!file)goto refuse;
 char *capsule=malloc(DJTT_NATIVE_HUB_LIMIT+1);if(!capsule){fclose(file);goto refuse;}
 n=fread(capsule,1,DJTT_NATIVE_HUB_LIMIT+1,file);bad=ferror(file)||!feof(file);fclose(file);
 int attached=!bad&&djtt_native_hub_attach_new_character(&request,capsule,n,users);free(capsule);
 if(!attached)goto refuse;source_attached=1;return_crib();return;
 refuse:fprintf(stderr,"[DJTT-NEW-SETUP] REFUSED reason=new-source-hub-admission\n");phase=11;
}

/* Only an owned, committed episode may free the old New director for re-entry.
 * The old one-episode QA route retains its previous interpretation. */
int djtt_native_new_game_retired(unsigned value,const char *nonce)
{
 return phase==16&&source_attached&&source_menu_observed&&value==serial&&nonce&&!strcmp(nonce,episode);
}
int djtt_native_new_game_can_release(unsigned value,const char *nonce)
{
 if(!djtt_native_session_owned()||!djtt_native_new_game_retired(value,nonce))return 0;
 uint32_t manager=MEM32(0x2fb1a4),setup=MEM32(0x2fb1a8);
 if(!span(manager,0x28)||g_ecx!=manager||MEM32(manager+0x24)||MEM32(manager+0x1c)||!span(setup,8))return 0;
 uint32_t users=MEM32(setup+4);if(!span(users,0x177c+16*0x5950))return 0;
 for(unsigned i=0;i<16;++i)if(MEM8(users+0x177c+i*0x5950+8))return 0;
 return 1;
}
int djtt_native_new_game_release(unsigned value,const char *nonce)
{
 if(!djtt_native_new_game_can_release(value,nonce))return 0;
 initial_crib_entered=held_profile_start=0;serial=phase=skipped=finishing=0;in_sketch=0;creator_flow=creator_graph=0;
 episode[0]=character_hash[0]=0;receipt_issued=source_attached=source_save_requested=source_exit_requested=source_menu_observed=0;
 setup_reply=0;style_choice=home_choice=-1;return 1;
}

int djtt_native_new_game_initial_crib(unsigned value,const char*nonce)
{
 return source_attached&&phase==9&&initial_crib_entered&&!source_save_requested&&value==serial&&nonce&&!strcmp(nonce,episode);
}
