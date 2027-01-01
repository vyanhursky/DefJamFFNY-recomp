/* Observe original shop callbacks once, retaining guest registers and bytes.
 * This QA-only evidence adapter does not set prices, currency, inventory or
 * source state. Production shop admission remains a separate policy. */
#include "host.h"
#include "recomp/gen/recomp_types.h"
#include "djtt_native_shop_probe.h"
#include "djtt_native_session.h"
#include "djtt_native_session_owner.h"
#include "djtt_media_hash.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
extern void sub_0004CAB0(void);
extern void sub_0004CAF0(void);
#define PROFILE_BYTES 0x5910u
#define MAX_CONFIRMATIONS 4096u
static unsigned place,serial,argument_count;
static int item,option;
static int pending; /*1 purchase,2 refund; actual textual callback required */
static int gym_screen,store_screen;
static DjttNativeSessionContext gym_owner;
static uint32_t gym_users;
static unsigned confirmation_serial,pending_batch;
static struct {
 DjttNativeSessionContext owner;
 uint32_t users;
 unsigned levels[5],starting_levels[5],next,points,received;
 int authorized;
 uint64_t costs[5];
} training;
typedef struct {
 DjttNativeSessionContext owner;
 uint32_t users;
 unsigned batch,levels[5],observed_row;
} ExpiredTraining;
static ExpiredTraining expired[MAX_CONFIRMATIONS];
static unsigned expired_count;

static int same_gym_owner(const DjttNativeSessionContext *a,const DjttNativeSessionContext *b)
{
 return a->serial==b->serial&&a->profile==b->profile&&!strcmp(a->bank,b->bank)&&
        !strcmp(a->nonce,b->nonce)&&!strcmp(a->name,b->name);
}
int djtt_native_shop_probe_gym_needs_save(unsigned profile,uint32_t users)
{
 DjttNativeSessionContext current;
 return djtt_native_session_combat()&&djtt_native_session_context(profile,users,&current)&&
        ((gym_users&&users==gym_users&&same_gym_owner(&gym_owner,&current))||
         (training.authorized&&users==training.users&&same_gym_owner(&training.owner,&current)));
}
void djtt_native_shop_probe_gym_retired(void)
{
 gym_users=training.users=0;
 expired_count=0;
 training.authorized=pending=0;
 pending_batch=0;
 place=0;gym_screen=store_screen=0;
}

static const char *directory(void)
{
 const char *qa=getenv("RECOMP_TEST_OBSERVATIONS"),*dir=getenv("RECOMP_DJTT_NATIVE_SHOP_TRACE");
 return qa&&!strcmp(qa,"1")&&dir&&*dir?dir:NULL;
}
static void expire_training(const char *reason)
{
 unsigned observed_row=5;
 if(training.authorized&&pending_batch==confirmation_serial&&pending==1&&argument_count==2&&
    item>=0&&(unsigned)item==training.next&&(unsigned)option==training.levels[item])
  observed_row=(unsigned)item;
 pending=0;pending_batch=0;
 if(!training.authorized)return;
 training.authorized=0;
 /* A batch can expire only once, so the confirmation limit also bounds
  * the history of unspent rows in the current owned episode. */
 ExpiredTraining *batch=&expired[expired_count++];
 *batch=(ExpiredTraining){.owner=training.owner,.users=training.users,.batch=confirmation_serial,
                          .observed_row=observed_row};
 for(unsigned row=training.next;row<5;++row)batch->levels[row]=training.levels[row];
 fprintf(stderr,"[DJTT-NATIVE-GYM] EXPIRED batch=%u profile=%u received=%u reason=%s; bank=%s menu=%u nonce=%s\n",
         confirmation_serial,training.owner.profile,training.received,reason,
         training.owner.bank,training.owner.serial,training.owner.nonce);
}
int djtt_native_shop_probe_test_departure(void)
{
 /* The QA dispatcher can model the callback boundary without unloading
  * the Gym movie while its original confirmation script is on the stack. */
 if(!directory()||!djtt_native_session_combat()||!training.authorized||
    training.received!=1||training.next!=1||training.levels[0]!=1||training.levels[1]!=1||
    training.levels[2]||training.levels[3]||training.levels[4])return 0;
 place=0;
 expire_training("travel");
 return 1;
}
void djtt_native_shop_probe_purchase_denied(void)
{
 pending=0;
 pending_batch=0;
}
void djtt_native_shop_probe_note(const char *text)
{
 if(!directory()||!text)return;
 if(!strncmp(text,"Control.GetScreenInfo(",22)){
  gym_screen=!strcmp(text,"Control.GetScreenInfo(story/gym.swf)");
  static const char *stores[]={ "Control.GetScreenInfo(story/clothing.swf)",
   "Control.GetScreenInfo(story/tattoo.swf)","Control.GetScreenInfo(story/barber.swf)",
   "Control.GetScreenInfo(story/jeweller.swf)"};
  store_screen=place>=1&&place<=4&&!strcmp(text,stores[place-1]);
  if(!gym_screen)expire_training("movie");
  return;
 }
 unsigned travel;int a,b,n=0;
 if(sscanf(text,"Crib.Go2Place(%u)%n",&travel,&n)==1&&n>0&&!text[n]){
  store_screen=0;
  place=travel;
  if(place!=5)expire_training("travel");
  return;
 }
 const char *args=NULL;int action=0;
 if(!strncmp(text,"Shops.PurchaseItem(",19)){args=text+19;action=1;}
 else if(!strncmp(text,"Shops.UnpurchaseItem(",21)){args=text+21;action=2;}
 if(!args)return;
 pending=0;pending_batch=0;
 if(sscanf(args,"%d,%d)%n",&a,&b,&n)==2&&n>0&&!args[n]){
  pending=action;item=a;option=b;argument_count=2;
  if(training.authorized&&gym_screen&&place==5)pending_batch=confirmation_serial;
  return;
 }
 n=0;
 if(sscanf(args,"%d)%n",&a,&n)==1&&n>0&&!args[n]){pending=action;item=a;option=0;argument_count=1;}

}
int djtt_native_shop_probe_in_gym(void){return directory()&&gym_screen&&place==5;}
int djtt_native_shop_probe_travel_allowed(unsigned destination)
{
 const char *probe=getenv("RECOMP_DJTT_NATIVE_SHOP_PROBE");
 return probe&&!strcmp(probe,"1")&&destination>=1&&destination<=5;
}
int djtt_native_shop_probe_purchase_call(const char *text)
{ return !strncmp(text,"Shops.PurchaseItem(",19)||!strncmp(text,"Shops.UnpurchaseItem(",21); }
static int span(uint32_t p,unsigned n)
{ return(p>=0x10000u&&p<=0x08000000u-n)||(p>=0x80010000u&&p<=0x88000000u-n); }
static int training_cost(uint32_t profile,unsigned attribute,unsigned amount,uint64_t *cost)
{
 /* Train Skills displays twice the stored level and stops at 100 percent.
  * The original debit indexes the ten price tiers by stored level / 5. */
 unsigned level=MEM32(profile+0xfc+4*attribute);
 if(level>50||amount>50-level)return 0;
 for(unsigned next=level;next<level+amount;++next)
  *cost+=MEM32(0x2dbb70+4*(next/5));
 return 1;
}
static void next_training_row(void)
{
 while(training.next<5&&!training.levels[training.next])++training.next;
 if(training.next==5)training.authorized=0;
}
static int identical_dispatch_outstanding(unsigned row,unsigned amount,uint32_t users,
                                          const DjttNativeSessionContext *owner)
{
 for(unsigned i=0;i<expired_count;++i){
  const ExpiredTraining *batch=&expired[i];
  if(batch->users==users&&batch->observed_row==row&&batch->levels[row]==amount&&
     same_gym_owner(&batch->owner,owner))return 1;
 }
 return 0;
}
int djtt_native_shop_probe_training_available(unsigned index,uint32_t users)
{
 DjttNativeSessionContext owner;
 if(!djtt_native_shop_probe_in_gym()||!training.authorized||
    pending!=1||pending_batch!=confirmation_serial||argument_count!=2||item<0||item>=5||option<1||
    !training.users||users!=training.users||training.next!=(unsigned)item||
    training.levels[item]!=(unsigned)option||!djtt_native_session_context(index,users,&owner)||
    !same_gym_owner(&training.owner,&owner))return 0;
 uint32_t profile=users+0x177c+index*0x5950;
 uint64_t cost=0;
 return MEM32(profile+0xfc+4*(unsigned)item)==training.starting_levels[item]&&
        training_cost(profile,(unsigned)item,(unsigned)option,&cost)&&cost==training.costs[item]&&
        MEM32(profile+0x28)==training.points&&cost>0&&cost<=training.points;
}
int djtt_native_shop_probe_training_batch(const char *amounts,unsigned index,uint32_t users)
{
 /* The original Train Skills confirmation dispatches the five visible rows. */
 unsigned levels[5],starting[5];int end=0;uint64_t costs[5]={0},cost=0;char canonical[32];DjttNativeSessionContext owner;
 if(!djtt_native_shop_probe_in_gym()||training.authorized||index>=4||!span(users,0x5ac80)||!djtt_native_session_context(index,users,&owner)||
    sscanf(amounts,"%2u,%2u,%2u,%2u,%2u)%n",&levels[0],&levels[1],&levels[2],&levels[3],&levels[4],&end)!=5||
    end<=0||amounts[end])return 0;
 uint32_t profile=users+0x177c+index*0x5950;
 for(unsigned attribute=0;attribute<5;++attribute){
  starting[attribute]=MEM32(profile+0xfc+4*attribute);
  if(levels[attribute]&&(identical_dispatch_outstanding(attribute,levels[attribute],users,&owner)||
     !training_cost(profile,attribute,levels[attribute],&costs[attribute])))return 0;
  cost+=costs[attribute];
 }
 snprintf(canonical,sizeof canonical,"%u,%u,%u,%u,%u)",levels[0],levels[1],levels[2],levels[3],levels[4]);
 unsigned points=MEM32(profile+0x28);
 if(strcmp(canonical,amounts)||cost>points||confirmation_serial>=MAX_CONFIRMATIONS)return 0;
 pending=0;pending_batch=0;
 if(!cost)return !levels[0]&&!levels[1]&&!levels[2]&&!levels[3]&&!levels[4];
 training.owner=owner;training.users=users;training.points=points;training.next=training.received=0;training.authorized=1;
 memcpy(training.levels,levels,sizeof levels);memcpy(training.starting_levels,starting,sizeof starting);
 memcpy(training.costs,costs,sizeof costs);next_training_row();
 fprintf(stderr,"[DJTT-NATIVE-GYM] CONFIRM batch=%u profile=%u levels=%u,%u,%u,%u,%u dp=%u cost=%u; bank=%s menu=%u nonce=%s\n",
         ++confirmation_serial,index,levels[0],levels[1],levels[2],levels[3],levels[4],points,(unsigned)cost,
         owner.bank,owner.serial,owner.nonce);
 return 1;
}
static uint32_t selected(uint32_t manager,unsigned *index,uint32_t *users_out)
{
 if(!span(manager,0xe18))return 0;
 uint32_t setup=MEM32(manager+0xc0c);if(!span(setup,8))return 0;
 uint32_t users=MEM32(setup+4);if(!span(users,0x5ac80))return 0;
 *index=MEM32(users+0x5ac7c);if(*index>=4)return 0;
 *users_out=users;
 uint32_t profile=users+0x177c+*index*0x5950;
 return span(profile,PROFILE_BYTES)&&MEM8(profile+8)==1?profile:0;
}
static void copy_profile(unsigned char *out,uint32_t profile)
{for(unsigned i=0;i<PROFILE_BYTES;++i)out[i]=MEM8(profile+i);}
static uint32_t word(const unsigned char *p,unsigned at)
{return(uint32_t)p[at]|(uint32_t)p[at+1]<<8|(uint32_t)p[at+2]<<16|(uint32_t)p[at+3]<<24;}
static int output(const char *dir,unsigned seq,const char *kind,const void *data,size_t size)
{
 char path[4096];int n=snprintf(path,sizeof path,"%s/shop-%04u-%s",dir,seq,kind);
 if(n<0||(size_t)n>=sizeof path)return 0;
 FILE *f=fopen(path,"wbx");if(!f)return 0;
 int ok=fwrite(data,1,size,f)==size;if(fclose(f))ok=0;return ok;
}
static int native_argument(uint32_t address,int value)
{
 char text[16];int length=snprintf(text,sizeof text,"%d",value);
 if(length<1||(size_t)length>=sizeof text||!span(address,(unsigned)length+1))return 0;
 for(int i=0;i<=length;++i)if(MEM8(address+(unsigned)i)!=(unsigned char)text[i])return 0;
 return 1;
}
static int native_shop_arguments(unsigned count,int first,int second)
{
 if((count!=1&&count!=2)||!span(g_esp,12)||MEM32(g_esp+8)!=count)return 0;
 uint32_t args=MEM32(g_esp+4);
 return span(args,count*4)&&native_argument(MEM32(args),first)&&
        (count==1||native_argument(MEM32(args+4),second));
}
/* An expired row can still reach the original callback boundary.
 * Record its exact retired authorization without consuming a new batch. */
static int hold_expired_row(int action,unsigned index,uint32_t users,unsigned seq)
{
 DjttNativeSessionContext current;
 if(action!=1||!expired_count||!djtt_native_session_context(index,users,&current))return 0;
 ExpiredTraining *candidate=NULL;unsigned attribute=0;
 for(unsigned i=0;i<expired_count;++i){
  ExpiredTraining *batch=&expired[i];
  if(batch->users!=users||!same_gym_owner(&batch->owner,&current))continue;
  for(unsigned row=0;row<5;++row){
   if(!batch->levels[row]||!native_shop_arguments(2,(int)row,(int)batch->levels[row]))continue;
   if(!candidate||batch->observed_row==row){candidate=batch;attribute=row;}
   break;
  }
  if(candidate&&candidate->observed_row==attribute)break;
 }
 if(!candidate)return 0;
 unsigned levels=candidate->levels[attribute];
 candidate->levels[attribute]=0;
 fprintf(stderr,"[DJTT-NATIVE-GYM] HELD batch=%u serial=%u profile=%u row=%u levels=%u; bank=%s menu=%u nonce=%s\n",
         candidate->batch,seq,index,attribute,levels,current.bank,current.serial,current.nonce);
 return 1;
}
static void observe(int action)
{
 const char *dir=directory();uint32_t manager=g_ecx;
 unsigned index=0,after_index=0,seq=++serial,count=argument_count,selected_place=place;
 int selected_item=item,selected_option=option;
 uint32_t users=0,after_users=0;
 uint32_t profile=selected(manager,&index,&users);int valid=dir&&seq<=4096&&pending==action&&place>=1&&place<=5&&profile;
 const char *gym=getenv("RECOMP_DJTT_DEVELOPMENT_GYM"),*probe=getenv("RECOMP_DJTT_NATIVE_SHOP_PROBE");
 DjttNativeSessionContext before_owner,after_owner;
 int gym_enabled=gym&&!strcmp(gym,"1")&&probe&&!strcmp(probe,"1")&&djtt_native_session_combat();
 int gym_trace=gym_enabled&&gym_screen&&selected_place==5;
 int owned=gym_enabled&&profile&&djtt_native_session_context(index,users,&before_owner);
 int owned_gym=owned&&gym_trace;
 int owned_store=owned&&store_screen;
 /* Keep the callback scope until Save/Quit even after leaving the Gym
  * invalidates the remaining rows or a batch spends its last row. */
 int tracks_owned_gym=gym_enabled&&!owned_store&&(owned_gym||training.users||gym_users);
 int current_observation=training.authorized&&pending_batch==confirmation_serial&&
      action==1&&pending==1&&argument_count==2&&selected_item>=0&&selected_item<5&&selected_option>0&&
      native_shop_arguments(2,selected_item,selected_option);
 int selected_training=owned_gym&&current_observation&&djtt_native_shop_probe_training_available(index,users);
 uint64_t cost=selected_training?training.costs[selected_item]:0;
 /* A stale row with different native arguments does not consume the
  * observation belonging to the current authorized dispatch. */
 int expired_dispatch=tracks_owned_gym&&!current_observation&&hold_expired_row(action,index,users,seq);
 if(!expired_dispatch){pending=0;pending_batch=0;}
 int store_dispatch=valid&&owned_store&&native_shop_arguments(count,selected_item,selected_option);
 /* The native Wardrobe uses CreatePlayer methods. An owned Shops callback
  * outside the visible Gym or an identified retailer can never be a debit. */
 int store_scope=owned&&!owned_gym;
 unsigned char *before=valid&&(!tracks_owned_gym||selected_training)&&(!store_scope||store_dispatch)?malloc(PROFILE_BYTES*2):NULL;
 if((tracks_owned_gym||store_scope)&&!before){
  /* Both handlers return with RET 8, consuming the return word and two
   * stack arguments. An original callback held here has no result. */
  g_eax=0;g_esp+=12;
  if(store_scope)
   fprintf(stderr,"[DJTT-NATIVE-STORE] HELD serial=%u reason=unconfirmed-dispatch; no native debit\n",seq);
  else if(!expired_dispatch)
   fprintf(stderr,"[DJTT-NATIVE-GYM] REFUSED serial=%u reason=unconfirmed-dispatch; original purchase held\n",seq);
  return;
 }
 if(before)copy_profile(before,profile);
 /* Call the original exactly once; its return and callee stack cleanup remain. */
 if(action==1)sub_0004CAB0();else sub_0004CAF0();
 if(!before){
  fprintf(stderr,"%s REFUSED serial=%u reason=unbound-callback; original executed\n",
          owned_gym?"[DJTT-NATIVE-GYM]":"[DJTT-NATIVE-SHOP]",seq);return;
 }
 uint32_t after_profile=selected(manager,&after_index,&after_users);
 int owned_before=owned_gym||owned_store;
 int owned_after=(gym_trace||owned_store)&&after_profile&&djtt_native_session_context(after_index,after_users,&after_owner);
 if(after_profile!=profile||after_index!=index||after_users!=users||owned_before!=owned_after||
    (owned_before&&!same_gym_owner(&before_owner,&after_owner))){
  free(before);
  fprintf(stderr,"%s REFUSED serial=%u reason=changed-owner; original executed\n",
          owned_store?"[DJTT-NATIVE-STORE]":(owned_gym||owned_after)?"[DJTT-NATIVE-GYM]":"[DJTT-NATIVE-SHOP]",seq);return;
 }
 unsigned char *after=before+PROFILE_BYTES;copy_profile(after,profile);
 char left[65],right[65],record[1024],arguments[64];
 if(count==2)snprintf(arguments,sizeof arguments,"%d,%d",selected_item,selected_option);else snprintf(arguments,sizeof arguments,"%d",selected_item);djtt_media_sha256(before,PROFILE_BYTES,left);djtt_media_sha256(after,PROFILE_BYTES,right);
 int n=snprintf(record,sizeof record,"{\"schema\":\"djtt-native-shop-callback-observation-2\",\"ordinal\":%u,\"index\":%u,\"shop\":%u,\"action\":\"%s\",\"arguments\":[%s],\"native_before\":\"%s\",\"native_after\":\"%s\",\"before\":{\"cash\":%u,\"dp\":%u},\"after\":{\"cash\":%u,\"dp\":%u}}\n",
 seq,index,selected_place,action==1?"purchase":"refund",arguments,left,right,word(before,0x20),word(before,0x28),word(after,0x20),word(after,0x28));
 int ok=n>0&&(size_t)n<sizeof record&&output(dir,seq,"before.bin",before,PROFILE_BYTES)&&output(dir,seq,"after.bin",after,PROFILE_BYTES)&&output(dir,seq,"receipt.json",record,(size_t)n);
 if(owned_gym){
  if(word(after,0x28)!=training.points-cost||
     word(after,0xfc+4*(unsigned)selected_item)!=word(before,0xfc+4*(unsigned)selected_item)+(unsigned)selected_option){
   fprintf(stderr,"[DJTT-NATIVE-GYM] REFUSED serial=%u reason=confirmation-row; original executed\n",seq);
   free(before);return;
  }
  gym_owner=before_owner;gym_users=users;
  if(!ok){
   fprintf(stderr,"[DJTT-NATIVE-GYM] REFUSED serial=%u reason=capture-write; original executed\n",seq);
   free(before);return;
  }
  training.points=(unsigned)word(after,0x28);++training.received;++training.next;next_training_row();
 }
 char observed[1024];
 snprintf(observed,sizeof observed,"serial=%u profile=%u place=%u action=%s arguments=%s before=%s after=%s cash=%u:%u dp=%u:%u; original callback executed once, no source credit",
          seq,index,selected_place,action==1?"purchase":"refund",arguments,left,right,
          word(before,0x20),word(after,0x20),word(before,0x28),word(after,0x28));
 /* Keep the passive capture protocol for existing local QA readers. Only the
  * separately bound marker authorizes the installed worker's Gym debit. */
 fprintf(stderr,"[DJTT-NATIVE-SHOP] %s %s\n",ok?"CAPTURED":"REFUSED",observed);
 if(owned_gym)fprintf(stderr,"[DJTT-NATIVE-GYM] OWNED %s; bank=%s menu=%u nonce=%s\n",
                        observed,gym_owner.bank,gym_owner.serial,gym_owner.nonce);
 if(owned_store&&word(before,0x20)!=word(after,0x20)){
  if(ok){
   gym_owner=before_owner;gym_users=users;
   fprintf(stderr,"[DJTT-NATIVE-STORE] OWNED %s; bank=%s menu=%u nonce=%s\n",
           observed,before_owner.bank,before_owner.serial,before_owner.nonce);
  }else fprintf(stderr,"[DJTT-NATIVE-STORE] REFUSED serial=%u reason=capture-write\n",seq);
 }
 free(before);
}
static void purchase(void){observe(1);}
static void refund(void){observe(2);}
void (*djtt_native_shop_probe_callback(uint32_t address))(void)
{
 if(address!=0x0004cab0u&&address!=0x0004caf0u)return NULL;
 if(!directory())return NULL;
 if(address==0x0004cab0u)return purchase;
 if(address==0x0004caf0u)return refund;
 return NULL;
}
