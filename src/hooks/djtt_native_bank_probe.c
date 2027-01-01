/* Isolated native-save-bank experiment. Uses existing title U/T symbolic
 * links without changing D: or calling xbox_path_init again. */
#include "host.h"
#include "recomp/gen/recomp_types.h"
#include "kernel/kernel.h"
#include "djtt_native_bank_probe.h"
#include "djtt_native_session_owner.h"
#include "save_compat.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#ifdef _WIN32
#define DJTT_BANK_PATH_MAX (MAX_PATH * 4)
#else
#include <sys/stat.h>
#include <unistd.h>
#include <limits.h>
#define DJTT_BANK_PATH_MAX PATH_MAX
#endif

static int at_menu, exit_seen, profile_seen;
static void note_profile(void);
int djtt_native_bank_probe_enabled(void)
{
 const char *token=getenv("RECOMP_DJTT_NATIVE_BANK_PROBE"), *qa=getenv("RECOMP_TEST_OBSERVATIONS");
 if(!token||strlen(token)!=16)return 0;
 if(djtt_native_session_owned()){if(strcmp(token,getenv("RECOMP_DJTT_SESSION_BANK")))return 0;}
 else if(!qa||strcmp(qa,"1"))return 0;
 for(unsigned i=0;i<16;++i)if(!((token[i]>='0'&&token[i]<='9')||(token[i]>='a'&&token[i]<='f')))return 0;
 return 1;
}
void djtt_native_bank_probe_note(const char *text)
{
 if(!djtt_native_bank_probe_enabled()||!text)return;
 if(!strncmp(text,"Control.GetScreenInfo(",22))at_menu=!strcmp(text,"Control.GetScreenInfo(intMain/mainMenu.swf)");
 if(!strcmp(text,"Game.StartMainMenu(3)"))exit_seen=1;
 if(!strncmp(text,"MemCard.SetCurrentUserIndex(",27))profile_seen=1;
 if(!strcmp(text,"Control.GetScreenInfo(story/crib.swf)"))note_profile();
}
static int refuse(const char *reason)
{
 fprintf(stderr,"[DJTT-SAVE-BANK-PROBE] REFUSED reason=%s\n",reason);return 0;
}
static char old_targets[2][128], targets[2][128], roots[2][DJTT_BANK_PATH_MAX];
static int initialized, active;
static const char *links[]={"\\??\\U:","\\??\\T:"};
static int span(uint32_t p,unsigned n){return (p>=0x10000u&&p<=0x08000000u-n)||(p>=0x80010000u&&p<=0x88000000u-n);}
static void note_profile(void)
{
 uint32_t setup=MEM32(0x2fb1a8);
 if(!span(setup,0x1ad4))return;
 unsigned index=MEM8(setup+0x1abd);uint32_t users=MEM32(setup+4);
 if(index>=16||!span(users,0x177c+16*0x5950))return;
 uint32_t profile=users+0x177c+index*0x5950;
 fprintf(stderr,"[DJTT-SAVE-BANK-PROBE] PROFILE bank=%c index=%u loaded=%u equipment12=%08x cash=%u\n",active?'B':'A',index,MEM8(profile+8),MEM32(profile+0x5564+12*4),MEM32(profile+0x20));
}
static int same(const char *a,const char *b)
{
 if(!a||!b)return 0;
 while(*a&&*b){if(tolower((unsigned char)*a++)!=tolower((unsigned char)*b++))return 0;}
 while(*a=='\\')++a;while(*b=='\\')++b;return !*a&&!*b;
}
static int idle(int fresh)
{
 uint32_t manager=MEM32(0x2fb1a4),setup=MEM32(0x2fb1a8);
 if(!at_menu||(!exit_seen&&!(fresh&&!profile_seen))||!span(manager,0x28)||!span(setup,8)||MEM32(manager+0x24)||MEM32(manager+0x1c))return 0;
 uint32_t users=MEM32(setup+4);
 if(!span(users,0x177c+16*0x5950))return 0;
 for(unsigned i=0;i<16;++i)if(MEM8(users+0x177c+i*0x5950+8))return 0;
 return 1;
}
#ifdef _WIN32
static int canonical_dir(const xbox_host_char *path,char out[DJTT_BANK_PATH_MAX],int no_reparse)
{
 DWORD flags=FILE_FLAG_BACKUP_SEMANTICS|(no_reparse?FILE_FLAG_OPEN_REPARSE_POINT:0);
 HANDLE dir=CreateFileW(path,FILE_READ_ATTRIBUTES,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,
                        NULL,OPEN_EXISTING,flags,NULL);
 if(dir==INVALID_HANDLE_VALUE)return 0;
 BY_HANDLE_FILE_INFORMATION info;
 WCHAR final[MAX_PATH+8];
 DWORD n=0;
 if(GetFileInformationByHandle(dir,&info)&&(info.dwFileAttributes&FILE_ATTRIBUTE_DIRECTORY)&&
    !(no_reparse&&(info.dwFileAttributes&FILE_ATTRIBUTE_REPARSE_POINT)))
  n=GetFinalPathNameByHandleW(dir,final,MAX_PATH+8,FILE_NAME_NORMALIZED|VOLUME_NAME_DOS);
 CloseHandle(dir);
 if(!n||n>=MAX_PATH+8||wcsncmp(final,L"\\\\?\\",4))return 0;
 WCHAR *normalized=final+4;
 if(!wcsncmp(normalized,L"UNC\\",4)){
  normalized+=2;
  normalized[0]=L'\\';
 }
 for(WCHAR *c=normalized;*c;++c)if(*c==L'\\')*c=L'/';
 size_t length=wcslen(normalized);
 if(length&&normalized[length-1]==L'/')normalized[length-1]=0;
 return WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,normalized,-1,out,DJTT_BANK_PATH_MAX,NULL,NULL)!=0;
}

static int canonical_data(const char *path,char out[DJTT_BANK_PATH_MAX])
{
 WCHAR wide[MAX_PATH];
 return MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,path,-1,wide,MAX_PATH)&&
        canonical_dir(wide,out,0);
}

static size_t read_marker(const char *path,char receipt[18])
{
 WCHAR wide[MAX_PATH];
 if(!MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,path,-1,wide,MAX_PATH))return 0;
 HANDLE file=CreateFileW(wide,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,FILE_FLAG_OPEN_REPARSE_POINT,NULL);
 if(file==INVALID_HANDLE_VALUE)return 0;
 BY_HANDLE_FILE_INFORMATION info;
 DWORD n=0;
 if(GetFileType(file)==FILE_TYPE_DISK&&GetFileInformationByHandle(file,&info)&&
    !(info.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT))&&
    info.nFileSizeHigh==0&&info.nFileSizeLow==17){
  if(!ReadFile(file,receipt,18,&n,NULL))n=0;
 }
 CloseHandle(file);
 return n;
}
#else
static int canonical_dir(const xbox_host_char *path,char out[DJTT_BANK_PATH_MAX],int no_reparse)
{
 struct stat st;
 return (!no_reparse||(!lstat(path,&st)&&S_ISDIR(st.st_mode)))&&realpath(path,out)!=NULL;
}

static int canonical_data(const char *path,char out[DJTT_BANK_PATH_MAX])
{
 return realpath(path,out)!=NULL;
}

static size_t read_marker(const char *path,char receipt[18])
{
 struct stat st;
 if(lstat(path,&st)||!S_ISREG(st.st_mode)||st.st_size!=17)return 0;
 FILE *f=fopen(path,"rb");
 if(!f)return 0;
 size_t n=fread(receipt,1,18,f);
 fclose(f);
 return n;
}
#endif

static int prepare(void)
{
 const char *token=getenv("RECOMP_DJTT_NATIVE_BANK_PROBE"),*data=getenv("DEFJAM_DATA");
 char canonical[DJTT_BANK_PATH_MAX],expected[DJTT_BANK_PATH_MAX],actual[DJTT_BANK_PATH_MAX],marker[DJTT_BANK_PATH_MAX];
 xbox_host_char translated[MAX_PATH];
 if(!data||!canonical_data(data,canonical))return refuse("private data root unavailable");
 if(snprintf(expected,sizeof expected,"%s/save/UserData",canonical)>=(int)sizeof expected)return refuse("data path too long");
 if(!xbox_translate_path("\\Device\\Harddisk0\\Partition1\\UDATA",translated,MAX_PATH)||!canonical_dir(translated,actual,0)||strcmp(expected,actual))return refuse("UDATA is outside private data save root");
 strcpy(roots[0],actual);
 if(snprintf(roots[1],sizeof roots[1],"%s/CampaignScopes/%s",actual,token)>=(int)sizeof roots[1])return refuse("bank path too long");
 if(snprintf(marker,sizeof marker,"%s/%s",roots[1],djtt_native_session_owned()?"campaign.ready":"probe.ready")>=(int)sizeof marker)return refuse("marker path too long");
 char receipt[18]={0};size_t n=read_marker(marker,receipt);
 if(!n)return refuse("private bank marker absent");
 if(n!=17||memcmp(receipt,token,16)||receipt[16]!='\n')return refuse("private bank marker differs");
 for(unsigned i=0;i<2;++i){
  const char *kind=i?"TDATA":"UDATA";
  snprintf(expected,sizeof expected,"\\Device\\Harddisk0\\Partition1\\%s\\45410049",kind);
  const char *old=xbox_LookupSymbolicLink(links[i]);
  if(!same(old,expected)||strlen(old)>=sizeof old_targets[i])return refuse("unexpected native U/T mount");
  strcpy(old_targets[i],old);
  snprintf(targets[i],sizeof targets[i],"\\Device\\Harddisk0\\Partition1\\%s\\CampaignScopes\\%s\\45410049",kind,token);
  if(!xbox_translate_path(targets[i],translated,MAX_PATH)||!canonical_dir(translated,actual,1))return refuse("prepared bank directory missing");
  if(snprintf(expected,sizeof expected,"%s/save/%s/CampaignScopes/%s/45410049",canonical,i?"TitleData":"UserData",token)>=(int)sizeof expected||strcmp(expected,actual))return refuse("bank directory escaped private data root");
 }
 initialized=1;return 1;
}
static NTSTATUS replace(unsigned i,const char *target)
{
 XBOX_ANSI_STRING link={(USHORT)strlen(links[i]),(USHORT)(strlen(links[i])+1),(PCHAR)links[i]};
 XBOX_ANSI_STRING dest={(USHORT)strlen(target),(USHORT)(strlen(target)+1),(PCHAR)target};
 NTSTATUS status=xbox_IoDeleteSymbolicLink(&link);
 if(status!=STATUS_SUCCESS)return status;
 return xbox_IoCreateSymbolicLink(&link,&dest);
}
static int rollback(const char *before[2])
{
 int ok=1;
 for(unsigned i=0;i<2;++i){
  const char *current=xbox_LookupSymbolicLink(links[i]);
  if(!current||strcmp(current,before[i])){
   if(current){XBOX_ANSI_STRING link={(USHORT)strlen(links[i]),(USHORT)(strlen(links[i])+1),(PCHAR)links[i]};xbox_IoDeleteSymbolicLink(&link);}
   XBOX_ANSI_STRING link={(USHORT)strlen(links[i]),(USHORT)(strlen(links[i])+1),(PCHAR)links[i]};
   XBOX_ANSI_STRING dest={(USHORT)strlen(before[i]),(USHORT)(strlen(before[i])+1),(PCHAR)before[i]};
   xbox_IoCreateSymbolicLink(&link,&dest);
  }
  current=xbox_LookupSymbolicLink(links[i]);if(!current||strcmp(current,before[i]))ok=0;
 }
 return ok;
}
static int select_bank(int bank,int fresh)
{
 if(!djtt_native_bank_probe_enabled()||(bank!=0&&bank!=1))return 0;
 if(bank==0&&!initialized)return 1;
 if(bank==0&&!active){
  /* Back may already have restored stock without a Save/Quit callback.
   * An Original Story selection can reuse that verified mount pair. */
  for(unsigned i=0;i<2;++i){
   const char *current=xbox_LookupSymbolicLink(links[i]);
   if(!current||strcmp(current,old_targets[i]))return refuse("native stock mount changed outside probe");
  }
  return 1;
 }
 if(!idle(fresh))return refuse("requires original SaveQuit, idle native main menu and all16 caches clear");
 if(!initialized&&!prepare())return 0;
 const char *before[2]={active?targets[0]:old_targets[0],active?targets[1]:old_targets[1]};
 const char *after[2]={bank?targets[0]:old_targets[0],bank?targets[1]:old_targets[1]};
 for(unsigned i=0;i<2;++i){const char *current=xbox_LookupSymbolicLink(links[i]);if(!current||strcmp(current,before[i]))return refuse("native mount changed outside probe");}
 if(active==bank)return 1;
 for(unsigned i=0;i<2;++i)if(replace(i,after[i])!=STATUS_SUCCESS){
  if(!rollback(before)){
   /* This isolated QA process cannot continue after an un-restored mount.
    * The harness closes it before whole-save restoration. */
   fprintf(stderr,"[DJTT-SAVE-BANK-PROBE] FATAL rollback failed; stopping isolated process\n");fflush(stderr);abort();
  }
  return refuse("mount replacement failed; both original targets restored");
 }
 for(unsigned i=0;i<2;++i)if(!xbox_LookupSymbolicLink(links[i])||strcmp(xbox_LookupSymbolicLink(links[i]),after[i])){
  if(!rollback(before))abort();return refuse("mount verification failed; restored");
 }
 defjam_save_compat_init(roots[bank]);active=bank;
 fprintf(stderr,"[DJTT-SAVE-BANK-PROBE] SELECT bank=%c U=%s T=%s caches=clear original-savequit=%d cold-entry=%d source-campaign=0\n",bank?'B':'A',after[0],after[1],exit_seen,fresh);
 return 1;
}

int djtt_native_bank_probe_select(int bank){return select_bank(bank,0);}
int djtt_native_bank_probe_select_fresh(void){
 const char *v=getenv("RECOMP_DJTT_NATIVE_NEW_GAME_GATE");
 return v&&!strcmp(v,"1")&&select_bank(1,1);
}

int djtt_native_bank_select_continue(void){return djtt_native_session_owned()&&select_bank(1,1);}

int djtt_native_bank_restore_required(void)
{
 return djtt_native_session_owned()&&active;
}

int djtt_native_bank_profile_active(void){
 if(!djtt_native_bank_restore_required())return 0;
 for(unsigned i=0;i<2;++i){
  const char *current=xbox_LookupSymbolicLink(links[i]);
  if(!current||strcmp(current,targets[i]))return 0;
 }
 return 1;
}

int djtt_native_bank_continue_idle(void){
 return djtt_native_session_owned()&&idle(1);
}
int djtt_native_bank_cancel_continue(void){return djtt_native_session_owned()&&select_bank(0,1);}
