/* First owned native results-to-Crib gate; no outcome, credit or pad writes. */
#include "host.h"
#include "recomp/gen/recomp_types.h"
#include "djtt_owned_return.h"
#include "djtt_owned_wallet.h"
#include "djtt_native_session.h"
#include "djtt_native_session_owner.h"
#include "djtt_media_hash.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static int requested,returned,waiting_native;
static DjttNativeSessionContext requested_scope;
static unsigned requested_match;
static DjttOwnedPublication accepted;
static int on(const char*k){const char*v=getenv(k);return v&&!strcmp(v,"1");}
static int enabled(void){return (djtt_native_session_combat()||on("RECOMP_TEST_OBSERVATIONS"))&&on("RECOMP_DJTT_OWNED_WALLET")&&on("RECOMP_DJTT_OWNED_RETURN");}
int djtt_owned_return_predecessor(unsigned serial,const char *settlement)
{
 if(!settlement||!serial)return 0;
 if(serial==1)return strspn(settlement,"0")==64&&!settlement[64];
 return returned&&accepted.match==serial-1&&!strcmp(accepted.settlement,settlement);
}

int djtt_owned_result_continue(void)
{
 if(!enabled())return 0;DjttNativeOwnedMatch match;DjttNativeSessionContext scope;
 if(!djtt_native_hub_owned_match(&match)||!djtt_native_session_context(match.profile,match.users,&scope))return 0;
 if(requested&&djtt_native_session_combat()&&returned&&accepted.match+1==match.match)
  requested=returned=waiting_native=0;
 if(requested)return requested_match==match.match&&scope.serial==requested_scope.serial&&scope.profile==requested_scope.profile&&!strcmp(scope.bank,requested_scope.bank)&&!strcmp(scope.nonce,requested_scope.nonce);
 requested_scope=scope;requested=1;requested_match=match.match;fprintf(stderr,"[DJTT-OWNED-RESULT] CONTINUE menu=%u match=%u profile=%u nonce=%s; original results action, paired save required\n",scope.serial,match.match,scope.profile,scope.nonce);return 1;
}
int djtt_owned_result_next_round(unsigned parent,unsigned profile,uint32_t users)
{
 DjttNativeSessionContext scope;
 if(!djtt_native_session_compound()||!requested||returned||waiting_native||parent!=requested_match||
    !djtt_native_session_context(profile,users,&scope)||scope.serial!=requested_scope.serial||
    scope.profile!=requested_scope.profile||strcmp(scope.bank,requested_scope.bank)||
    strcmp(scope.nonce,requested_scope.nonce))return 0;
 requested=0;
 return 1;
}
static int proof_matches(const char *expected,unsigned match)
{
 const char*root=getenv("RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR");char path[4096],hash[65];unsigned char raw[8193];
 if(djtt_native_session_combat()){
  if(!djtt_owned_epoch_file(path,sizeof path,root,match,"owned-wallet-signed-save.json"))return 0;
 }else{
  int n=root?snprintf(path,sizeof path,"%s/owned-wallet-signed-save.json",root):-1;
  if(n<1||(size_t)n>=sizeof path)return 0;
 }
 FILE*f=fopen(path,"rb");if(!f)return 0;size_t size=fread(raw,1,sizeof raw,f);int ok=!ferror(f)&&size>0&&size<sizeof raw;fclose(f);if(!ok)return 0;djtt_media_sha256(raw,size,hash);return !strcmp(hash,expected);
}
int djtt_owned_return_waiting_save(void)
{
 if(!enabled()||!requested||returned)return 0;
 DjttOwnedWallet wallet;char request[65];
 if(!djtt_owned_wallet_applied(&wallet,request)||wallet.match!=requested_match||wallet.menu!=requested_scope.serial||wallet.profile!=requested_scope.profile||
    strcmp(wallet.bank,requested_scope.bank)||strcmp(wallet.nonce,requested_scope.nonce))return 0;
 /* The signed profile may precede save-image/preferences callbacks. Keep the
  * real results movie alive until the original queue releases its UI objects. */
 if(MEM8(0x39fcf8)||MEM8(0x39fcf9)||MEM8(0x39fcfa)){
  if(!waiting_native)fprintf(stderr,"[DJTT-OWNED-RESULT] WAIT-SAVE menu=%u active=%u head=%u count=%u; original native save callbacks still pending\n",wallet.menu,MEM8(0x39fcf8),MEM8(0x39fcf9),MEM8(0x39fcfa));
  waiting_native=1;return 1;
 }
 if(waiting_native)fprintf(stderr,"[DJTT-OWNED-RESULT] SAVE-IDLE menu=%u; original queue completed without guest writes\n",wallet.menu);
 waiting_native=0;return 0;
}
int djtt_owned_return_validate(const DjttNativeHub*before,const DjttNativeHub*after,const DjttNativeReturn*r,uint32_t users)
{
 if(!enabled()||!requested||returned||!before||!after||!r||before->version!=4||after->version!=4||before->profile!=after->profile||strcmp(before->archive_hash,after->archive_hash)||!strcmp(before->token,after->token)||r->version!=2||r->serial!=requested_match)return 0;
 DjttOwnedWallet wallet;char request[65];DjttNativeSessionContext scope;
 if(!djtt_owned_wallet_applied(&wallet,request)||!djtt_native_session_context(before->profile,users,&scope))return 0;
 char epoch_path[4096];const char*path=getenv("RECOMP_DJTT_OWNED_RETURN_AUTH");
 if(djtt_native_session_combat()){
  if(!djtt_owned_epoch_file(epoch_path,sizeof epoch_path,getenv("RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR"),r->serial,"return-authorize.txt"))return 0;
  path=epoch_path;
 }
 FILE*f=path&&*path?fopen(path,"rb"):NULL;if(!f)return 0;
 char raw[1024];size_t size=fread(raw,1,sizeof raw,f);int bad=ferror(f)||!feof(f);fclose(f);DjttOwnedPublication p;
 if(bad||!djtt_owned_publication_parse(raw,size,&p)||strcmp(p.bank,scope.bank)||p.menu!=scope.serial||strcmp(p.nonce,scope.nonce)||p.profile!=scope.profile||p.match!=wallet.match||strcmp(p.request,request)||
 p.menu!=requested_scope.serial||p.profile!=requested_scope.profile||strcmp(p.bank,requested_scope.bank)||strcmp(p.nonce,requested_scope.nonce)||
 p.profile!=wallet.profile||p.menu!=wallet.menu||strcmp(p.bank,wallet.bank)||strcmp(p.nonce,wallet.nonce)||strcmp(p.next,wallet.next)||strcmp(p.next,after->token)||strcmp(p.capsule,r->capsule_hash)||
 strcmp(wallet.token,before->token)||strcmp(wallet.token,r->token)||strcmp(wallet.plan,r->plan_hash)||strcmp(wallet.result,r->result_hash)||strcmp(wallet.summary,r->summary_hash)||!proof_matches(p.proof,p.match))return 0;
 uint64_t address=(uint64_t)users+0x177c+(uint64_t)p.profile*0x5950;
 if(address>0xffffffffu)return 0;uint32_t profile=(uint32_t)address;
 if(!((profile>=0x10000&&profile<=0x08000000u-0x5910)||(profile>=0x80010000u&&profile<=0x88000000u-0x5910))||MEM8(profile+8)!=1||MEM32(profile+0x20)!=wallet.cash_after||MEM32(profile+0x28)!=wallet.dp_after)return 0;
 accepted=p;returned=1;fprintf(stderr,"[DJTT-OWNED-RESULT] RETURN menu=%u match=%u profile=%u commit=%s settlement=%s token=%s; original native Crib route admitted\n",p.menu,p.match,p.profile,p.commit,p.settlement,p.next);return 1;
}
int djtt_owned_return_retirement(const char*token,unsigned profile,unsigned menu,const char*nonce)
{
 return enabled()&&returned&&token&&nonce&&profile==accepted.profile&&menu==accepted.menu&&!strcmp(token,accepted.next)&&!strcmp(nonce,accepted.nonce);
}
