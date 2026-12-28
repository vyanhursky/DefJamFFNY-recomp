/* Game-owned Continue/save scope. Native UI owns every menu/profile choice. */
#include "djtt_native_session.h"
#include "djtt_phone_events.h"
#include "djtt_native_session_owner.h"
#include "djtt_native_bank_probe.h"
#include "djtt_native_hub.h"
#include "djtt_native_new_game.h"
#ifdef _WIN32
#include <windows.h>
#endif
#include "djtt_media_hash.h"
#include "guest_call.h"
#include <ctype.h>
#include <stdio.h>

static unsigned kind; /*1 Continue,2 current New character */
static int requested_profile=-1; /* legacy picker has no preapproved slot */
static unsigned phase; /* 0 idle, 1 awaiting profile, 2 active, 3 save, 4 exit, 5 save ACK,
                         6 cancelling, 11 refused, 12 bank restore failed */
static DjttSessionManifest manifest;
static const DjttSessionCharacter *selected;
static uint32_t selected_users;
static char request_hash[65];
static int modern_catalogue(void)
{const char*on=getenv("RECOMP_DJTT_PHONE_EVENTS");return on&&!strcmp(on,"1");}
static int span(uint32_t p,unsigned n){return(p>=0x10000u&&p<=0x08000000u-n)||(p>=0x80010000u&&p<=0x88000000u-n);}
static void refuse(const char *reason){phase=11;fprintf(stderr,"[DJTT-NATIVE-SESSION] REFUSED reason=%s\n",reason);}
static int path(char *out,size_t cap,const char *format,unsigned serial,unsigned profile)
{
 const char *root=getenv("RECOMP_DJTT_SESSION_ROOT");if(!root||!*root)return 0;
 int n=snprintf(out,cap,format,root,serial,profile);return n>0&&(size_t)n<cap;
}
static int read_file(const char *file,char *out,size_t cap,size_t *size)
{
 FILE *f=fopen(file,"rb");if(!f)return 0;*size=fread(out,1,cap,f);int ok=!ferror(f)&&feof(f);fclose(f);return ok;
}
static int profile_file(const DjttSessionCharacter *c,unsigned char out[0x5990])
{
 const char *data=getenv("DEFJAM_DATA");if(!data||!*data)return 0;char file[4096];
 int n=snprintf(file,sizeof file,"%s/save/UserData/CampaignScopes/%s/45410049/%s/%s",data,manifest.bank,c->folder,c->name);
 if(n<1||(size_t)n>=sizeof file)return 0;
 /* One extra byte distinguishes a valid extent from a truncated read. */
 unsigned char raw[0x5991];size_t size=0;
 if(!read_file(file,(char*)raw,sizeof raw,&size)||!djtt_session_profile_matches(c,raw,size))return 0;
 memcpy(out,raw,0x5990);return 1;
}
static int cache_matches(const DjttSessionCharacter *c,const unsigned char *raw,uint32_t *users)
{
 uint32_t setup=MEM32(0x2fb1a8);if(!span(setup,8))return 0;
 uint32_t u=MEM32(setup+4);if(!span(u,0x5ac80))return 0;uint32_t p=u+0x177c+c->index*0x5950;
 if(!span(p,0x5950)||MEM8(p+8)!=1)return 0;
 size_t len=strlen(c->name);for(size_t i=0;i<=len;++i)if(MEM8(p+0xc+(uint32_t)i)!=(unsigned char)c->name[i])return 0;
 for(unsigned i=0;i<4;++i)if(MEM8(p+0x140+i)!=raw[0x80+0x140+i])return 0;
 for(unsigned i=0;i<24;++i)if(MEM8(p+0xfc+i)!=raw[0x80+0xfc+i])return 0;
 if(MEM8(p+0x4d93)!=raw[0x80+0x4d93])return 0;
 *users=u;return 1;
}
static int begin_continue(unsigned serial,int profile)
{
 if(!djtt_native_session_owned()||phase||!serial)return 0;
 char file[4096],raw[DJTT_SESSION_MANIFEST_LIMIT],nonce[65];size_t size=0;DjttSessionManifest next;
 int modern=modern_catalogue();
 const unsigned catalogue_serial=modern?1:serial;
 const char *format=modern?"%s/profiles.txt":"%s/menu-%u.txt";
 if(!path(file,sizeof file,format,serial,0)||!read_file(file,raw,sizeof raw,&size)||
    !djtt_session_manifest_parse(raw,size,&next)||!djtt_session_nonce(getenv("RECOMP_DJTT_SESSION_NONCE"),catalogue_serial,nonce)||
    !djtt_session_manifest_matches(&next,getenv("RECOMP_DJTT_SESSION_BANK"),catalogue_serial,nonce)){
  fprintf(stderr,"[DJTT-NATIVE-SESSION] CONTINUE-NOT-READY serial=%u; no current saved character manifest\n",serial);return 0;
 }
 /* Check available physical snapshots before changing mounts. A profile
  * damaged after catalogue creation must not deny the other verified rows. */
 manifest=next;
 if(modern){
  manifest.serial=serial;
  if(!djtt_session_nonce(getenv("RECOMP_DJTT_SESSION_NONCE"),serial,manifest.nonce))return 0;
  manifest.count=0;
 }
 for(unsigned i=0;i<next.count;++i){
  unsigned char bytes[0x5990];
  if(profile_file(&next.characters[i],bytes)){
   if(modern)manifest.characters[manifest.count++]=next.characters[i];
  }else if(!modern){
   memset(&manifest,0,sizeof manifest);fprintf(stderr,"[DJTT-NATIVE-SESSION] CONTINUE-NOT-READY serial=%u; native saved character changed\n",serial);return 0;
  }
 }
 if(!manifest.count){
  memset(&manifest,0,sizeof manifest);fprintf(stderr,"[DJTT-NATIVE-SESSION] CONTINUE-NOT-READY serial=%u; no verified native character\n",serial);return 0;
 }
 if(profile>=0){
  if(!djtt_native_bank_profile_active()||!djtt_session_character(&manifest,(unsigned)profile)){
   memset(&manifest,0,sizeof manifest);return 0;
  }
 }else if(!djtt_native_bank_select_continue()){memset(&manifest,0,sizeof manifest);return 0;}
 djtt_media_sha256(raw,size,request_hash);selected=NULL;selected_users=0;requested_profile=profile;kind=1;phase=1;
 fprintf(stderr,"[DJTT-NATIVE-SESSION] CONTINUE serial=%u nonce=%s bank=%s characters=%u request=%s; native user choice required\n",serial,manifest.nonce,manifest.bank,manifest.count,request_hash);return 1;
}
int djtt_native_session_begin_continue(unsigned serial){return begin_continue(serial,-1);}
int djtt_native_session_choose_continue(unsigned serial,unsigned profile)
{return profile<4&&begin_continue(serial,(int)profile);}
void djtt_native_session_cancel_picker(void)
{
 if(!phase&&djtt_native_bank_restore_required())phase=6;
}
int djtt_native_session_prepare_new(unsigned serial)
{
 if(!djtt_native_session_owned())return 1;
 if(phase||!serial)return 0;
 if(modern_catalogue()){
  char file[4096];
  if(!path(file,sizeof file,"%s/profile-repair.json",serial,0))return 0;
  FILE *probe=fopen(file,"rb");
  if(probe){fclose(probe);fprintf(stderr,"[DJTT-NATIVE-SESSION] NEW-NOT-READY; repair quarantined native profile first\n");return 0;}
 }
 /* New episodes get distinct paths/nonces; the service prepares their data. */
 char nonce[65],value[4096];if(!djtt_session_nonce(getenv("RECOMP_DJTT_SESSION_NONCE"),serial,nonce))return 0;
 const char *names[]={"RECOMP_DJTT_NEW_GAME_COMPLETION","RECOMP_DJTT_NEW_GAME_CHARACTER","RECOMP_DJTT_NATIVE_NEW_GAME_HUB","RECOMP_DJTT_NATIVE_NEW_GAME_CAPSULE"};
 const char *formats[]={"%s/episode-%u/intro-complete.txt","%s/episode-%u/native-character.txt","%s/episode-%u/new-hub-attach.txt","%s/episode-%u/new-hub-capsule.txt"};
 for(unsigned i=0;i<4;++i){if(!path(value,sizeof value,formats[i],serial,0))return 0;
#ifdef _WIN32
  if(_putenv_s(names[i],value))return 0;
#else
  if(setenv(names[i],value,1))return 0;
#endif
 }
#ifdef _WIN32
 return !_putenv_s("RECOMP_DJTT_NATIVE_NEW_GAME_NONCE",nonce);
#else
 return !setenv("RECOMP_DJTT_NATIVE_NEW_GAME_NONCE",nonce,1);
#endif
}
void djtt_native_session_new_requested(unsigned serial)
{
 if(!djtt_native_session_owned())return;
 char nonce[65],file[4096],temporary[4096];
 if(!djtt_session_nonce(getenv("RECOMP_DJTT_SESSION_NONCE"),serial,nonce))return;
 fprintf(stderr,"[DJTT-NATIVE-SESSION] NEW serial=%u nonce=%s; source opening then original native creator\n",serial,nonce);fflush(stderr);
 if(!path(file,sizeof file,"%s/card.txt",serial,0)||!path(temporary,sizeof temporary,"%s/opening-%u.tmp",serial,0))return;
 FILE *f=fopen(temporary,"wb");if(!f)return;
 const char text[]="DJTG1\nTHE TAKEOVER\nOpening story\nPlease wait.\n";
 int good=fwrite(text,1,sizeof text-1,f)==sizeof text-1&&!ferror(f);if(fclose(f))good=0;
 if(good){
#ifdef _WIN32
  if(!MoveFileExA(temporary,file,MOVEFILE_REPLACE_EXISTING))remove(temporary);
#else
  if(rename(temporary,file))remove(temporary);
#endif
 }else remove(temporary);
}
int djtt_native_session_adopt_new(const DjttNativeNewHub *r,uint32_t users)
{
 if(!djtt_native_session_owned()||phase||!r||!r->serial||r->profile>=4||strcmp(r->bank,getenv("RECOMP_DJTT_SESSION_BANK"))||!span(users,0x5ac80))return 0;
 char nonce[65];if(!djtt_session_nonce(getenv("RECOMP_DJTT_SESSION_NONCE"),r->serial,nonce)||strcmp(nonce,r->nonce))return 0;
 uint32_t p=users+0x177c+r->profile*0x5950;if(!span(p,0x5950)||MEM8(p+8)!=1)return 0;
 DjttSessionManifest value;memset(&value,0,sizeof value);value.serial=r->serial;value.count=1;memcpy(value.bank,r->bank,17);memcpy(value.nonce,r->nonce,65);
 DjttSessionCharacter *c=&value.characters[0];c->index=r->profile;unsigned len=0;
 for(;len<8&&MEM8(p+0xc+len);++len)c->name[len]=(char)MEM8(p+0xc+len);
 if(!len||MEM8(p+0xc+len)||!djtt_session_folder(c->name,c->folder))return 0;
 memcpy(c->token,r->token,65);memcpy(c->capsule_hash,r->capsule_hash,65);
 char request[512];int n=snprintf(request,sizeof request,"DJNA1\n%s\n%u\n%u\n%s\n%s\n%s\n%s\n",r->bank,r->serial,r->profile,r->nonce,r->character_hash,r->token,r->capsule_hash);
 if(n<1||(size_t)n>=sizeof request)return 0;
 djtt_media_sha256(request,(size_t)n,request_hash);manifest=value;selected=&manifest.characters[0];selected_users=users;kind=2;phase=2;
 fprintf(stderr,"[DJTT-NATIVE-SESSION] NEW-BOUND serial=%u profile=%u receipt=%s token=%s request=%s; actual native creator character\n",r->serial,r->profile,r->character_hash,r->token,request_hash);return 1;
}
int djtt_native_session_profile_expected(const DjttSessionCharacter *row,uint32_t users)
{
 return djtt_native_session_owned()&&kind==1&&phase==1&&selected&&row==selected&&users==selected_users;
}
int djtt_native_session_retire_expected(unsigned serial,const char *nonce)
{
 return djtt_native_session_owned()&&kind==1&&phase==5&&selected&&serial==manifest.serial&&nonce&&!strcmp(nonce,manifest.nonce);
}
/* A read-only UI admission before the original Create/Load side effects. */
int djtt_native_session_profile_choice(int create,unsigned index)
{
 if(!djtt_native_session_owned())return 1;
 int allowed;
 if(phase)allowed=kind==1&&phase==1&&!create&&index<4&&
  (requested_profile<0||index==(unsigned)requested_profile)&&djtt_session_character(&manifest,index)!=NULL;
 else{int fresh=djtt_native_new_game_profile_choice(create);if(fresh<0)return 1;allowed=fresh;}
 fprintf(stderr,"[DJTT-PROFILE-CHOICE] create=%d profile=%u accepted=%d; read-only native menu admission\n",create,index,allowed);return allowed;
}
static void normalize_command(const char *text,char compact[192])
{
 unsigned at=0;
 for(;*text&&at<191;++text)if(!isspace((unsigned char)*text))compact[at++]=(char)tolower((unsigned char)*text);
 compact[at]=0;
}
int djtt_native_session_blocks(const char *text)
{
 if(!djtt_native_session_owned()||!text)return 0;
 if(phase==5||phase==6||phase==12||(phase==11&&djtt_native_bank_restore_required())){
  char compact[192];normalize_command(text,compact);
  /* Keep the native main-menu idle boundary until stock U: and T: return.
   * Observing a different screen or a profile choice would invalidate it. */
  return !strncmp(compact,"campaign.entry(",15)||!strncmp(compact,"memcard.",8)||
         !strncmp(compact,"game.startstorymode(",20)||
         (!strncmp(compact,"control.getscreeninfo(",22)&&
          strcmp(compact,"control.getscreeninfo(intmain/mainmenu.swf)"));
 }
 if(phase==11)return !strncmp(text,"Campaign.Entry(",15);
 if(phase)return !strcmp(text,"Campaign.Entry(new)")||!strcmp(text,"Campaign.Entry(continue)")||!strcmp(text,"Campaign.Entry(ffny)");
 return 0;
}
void djtt_native_session_note(const char *text)
{
 if(!djtt_native_session_owned()||!phase||!text)return;
 char compact[192];normalize_command(text,compact);
 if(phase==1&&!strncmp(compact,"memcard.setcurrentuserindex(",27)){
  const DjttSessionCharacter *row=NULL;char expected[80];
  for(unsigned i=0;i<4;++i){snprintf(expected,sizeof expected,"memcard.setcurrentuserindex(%u,0)",i);if(!strcmp(expected,compact))row=djtt_session_character(&manifest,i);}
  if(!row||(requested_profile>=0&&row->index!=(unsigned)requested_profile)){refuse("unbound-native-profile-choice");return;}
  unsigned char raw[0x5990];uint32_t users=0;
  if(!profile_file(row,raw)||!cache_matches(row,raw,&users)){refuse("native-loaded-character-differs");return;}
  selected=row;selected_users=users;char file[4096];size_t n=0;char *capsule=malloc(DJTT_NATIVE_HUB_LIMIT+1);
  if(!capsule){refuse("capsule-allocation");return;}
  int named=modern_catalogue()?path(file,sizeof file,"%s/profiles-capsule-%u.txt",row->index,0):
                               path(file,sizeof file,"%s/menu-%u-capsule-%u.txt",manifest.serial,row->index);
  int ok=named&&read_file(file,capsule,DJTT_NATIVE_HUB_LIMIT+1,&n)&&
   djtt_native_hub_admit_continue(row,capsule,n,users);
  free(capsule);if(!ok){refuse("Continue-source-admission");return;}
  phase=2;fprintf(stderr,"[DJTT-NATIVE-SESSION] BOUND serial=%u profile=%u commit=%s token=%s; actual original native profile choice\n",manifest.serial,row->index,row->commit,row->token);
 }
 if(phase==2&&!strcmp(compact,"memcard.save(story/crib.swf)"))phase=3;
 if(phase==3&&!strcmp(compact,"game.startmainmenu(3)"))phase=4;
 if(phase==4&&!strcmp(compact,"control.getscreeninfo(intmain/mainmenu.swf)")){
  phase=5;
  if((kind==1&&!djtt_native_hub_retire_continue(manifest.serial,manifest.nonce))||(kind==2&&!djtt_native_new_game_retired(manifest.serial,manifest.nonce))){refuse("Continue-source-retirement");return;}
  fprintf(stderr,"[DJTT-NATIVE-SESSION] %s serial=%u nonce=%s request=%s; original Save/Quit completed, source commit required\n",kind==2?"NEW-MENU":"MENU",manifest.serial,manifest.nonce,request_hash);fflush(stderr);
 }
 /* User-ID Back is not a source Save. It can cancel an unbound choice only. */
 if(phase==1&&!strcmp(compact,"control.getscreeninfo(intmain/mainmenu.swf)")){
  fprintf(stderr,"[DJTT-NATIVE-SESSION] CANCELLED serial=%u nonce=%s; no source character admitted\n",manifest.serial,manifest.nonce);phase=6;
 }
}
static void reset_session(void)
{
 phase=kind=0;requested_profile=-1;selected=NULL;selected_users=0;request_hash[0]=0;
 memset(&manifest,0,sizeof manifest);
}

static int restore_stock_bank(const char *reason)
{
 if(djtt_native_bank_cancel_continue())return 1;
 phase=12;fprintf(stderr,"[DJTT-NATIVE-SESSION] REFUSED reason=%s\n",reason);return 0;
}

void djtt_native_session_restore_cancelled(void)
{
 if(djtt_native_session_owned()&&phase==6&&djtt_native_bank_continue_idle()&&
    restore_stock_bank("cancelled-Continue-bank-return"))reset_session();
}

void djtt_native_session_tick(void)
{
 if(!djtt_native_session_owned())return;
 if(phase==6){djtt_native_session_restore_cancelled();return;}
 if(phase!=5||!djtt_native_bank_continue_idle())return;
 char file[4096],raw[512];size_t n=0;DjttSessionSaveAck ack;
 if(!path(file,sizeof file,"%s/save-%u.txt",manifest.serial,0))return;
 FILE *probe=fopen(file,"rb");if(!probe)return;fclose(probe);
 if(!read_file(file,raw,sizeof raw,&n)||!djtt_session_save_ack_parse(raw,n,&ack)||
    !djtt_session_manifest_matches(&manifest,ack.bank,ack.serial,ack.nonce)||strcmp(ack.request_hash,request_hash)){
  refuse("stale-or-malformed-save-ack");return;
 }
 DjttSessionCharacter saved=*selected;memcpy(saved.profile_hash,ack.profile_hash,65);unsigned char bytes[0x5990];
 if(!profile_file(&saved,bytes)){refuse("saved-native-character-differs");return;}
 if(kind==2&&(!djtt_native_new_game_can_release(manifest.serial,manifest.nonce)||
    !djtt_native_hub_release_new_episode(manifest.serial,manifest.nonce)||!djtt_native_new_game_release(manifest.serial,manifest.nonce))){refuse("owned-New-release-context");return;}
 if(!restore_stock_bank("saved-episode-bank-return"))return;
 fprintf(stderr,"[DJTT-NATIVE-SESSION] SAVED serial=%u profile=%u commit=%s token=%s profile-sha=%s; source CAS acknowledged\n",manifest.serial,selected->index,ack.commit,ack.token,ack.profile_hash);
 reset_session();
}


static int read_context(unsigned profile,uint32_t users,DjttNativeSessionContext *out,unsigned expected_phase)
{
 if(!djtt_native_session_owned()||phase!=expected_phase||!selected||!out||profile>=4||selected->index!=profile||users!=selected_users||!span(users,0x5ac80))return 0;
 uint32_t p=users+0x177c+profile*0x5950;
 if(!span(p,0x5950)||MEM8(p+8)!=1)return 0;
 size_t size=strlen(selected->name);for(size_t i=0;i<=size;++i)if(MEM8(p+0xc+(uint32_t)i)!=(unsigned char)selected->name[i])return 0;
 DjttNativeSessionContext value;memset(&value,0,sizeof value);value.serial=manifest.serial;value.profile=profile;
 memcpy(value.bank,manifest.bank,17);memcpy(value.nonce,manifest.nonce,65);memcpy(value.name,selected->name,size+1);*out=value;return 1;
}

int djtt_native_session_context(unsigned profile,uint32_t users,DjttNativeSessionContext*out)
{return read_context(profile,users,out,2);}
/* This separate getter never widens the original active-episode API. */
int djtt_native_session_save_context(unsigned profile,uint32_t users,DjttNativeSessionContext*out)
{return read_context(profile,users,out,3);}

int djtt_native_session_save_active(void)
{return djtt_native_session_owned()&&selected&&(phase==2||phase==3);}
int djtt_native_session_save_pending(unsigned menu,unsigned profile,const char*bank,const char*nonce)
{return djtt_native_session_owned()&&selected&&(phase==2||phase==3||phase==4||phase==5)&&bank&&nonce&&manifest.serial==menu&&selected->index==profile&&!strcmp(manifest.bank,bank)&&!strcmp(manifest.nonce,nonce);}


/* For typed observations, including the Continue attach immediately before
 * phase 2. Unlike mutation contexts this exposes no guest address. */
int djtt_native_session_phone_owner(DjttNativeSessionContext *out)
{
 if(!out||!djtt_native_session_owned()||!selected||phase<1||phase>5)return 0;
 memset(out,0,sizeof *out);out->serial=manifest.serial;out->profile=selected->index;
 memcpy(out->bank,manifest.bank,17);memcpy(out->nonce,manifest.nonce,65);
 return 1;
}
