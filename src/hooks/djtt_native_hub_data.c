/* Strict bounded source-data capsule for the native frontend research adapter. */
#include "djtt_native_hub.h"
#include "djtt_media_hash.h"
#include <string.h>
#include <limits.h>
#include <stdlib.h>
#include <stdio.h>
static const unsigned named_source_pins[24]={14,1,7,11,8,18,34,4,21,0,13,19,10,26,17,6,2,12,16,9,35,36,37,38};

/* Actual native APT requests can omit the file extension, including the
 * imported centered-card S suffix. This observer never authorizes travel. */
int djtt_native_map_photo_pin(const char *leaf,unsigned version,unsigned *pin)
{
 if(!leaf||!pin||version<1||version>4||strlen(leaf)>32||leaf[0]!='v'||leaf[1]!='p'||leaf[2]<'0'||leaf[2]>'9')return 0;
 char *end=NULL;unsigned long picture=strtoul(leaf+2,&end,10);
 if(*end&&strcmp(end,".swf")&&strcmp(end,".apt")&&!(version==4&&(!strcmp(end,"s")||!strcmp(end,"s.swf")||!strcmp(end,"s.apt"))))return 0;
 if(picture<1||picture>(version==4?39:34))return 0;
 *pin=(unsigned)picture-1;return 1;
}
static int line(const char *s,size_t n,size_t *at,char *out,size_t cap)
{
 size_t start=*at,i=start;
 while(i<n&&s[i]!='\n'){if((unsigned char)s[i]<32||(unsigned char)s[i]>126)return 0;++i;}
 if(i==n||i-start>=cap)return 0;
 memcpy(out,s+start,i-start);out[i-start]=0;*at=i+1;return 1;
}
static int number(const char *s,unsigned max,unsigned *out)
{
 if(!s||!*s)return 0;unsigned v=0;
 for(;*s;++s){if(*s<'0'||*s>'9'||v>(max-(unsigned)(*s-'0'))/10)return 0;v=v*10+(unsigned)(*s-'0');if(v>max)return 0;}
 *out=v;return 1;
}
static int hex(const char *s)
{
 if(strlen(s)!=64)return 0;
 for(unsigned i=0;i<64;++i)if(!((s[i]>='0'&&s[i]<='9')||(s[i]>='a'&&s[i]<='f')))return 0;
 return 1;
}
static int field(const char *s)
{
 if(s[0]!='@')return 0;
 for(;*s;++s)if(*s=='&')return 0;
 return 1;
}
static int digit(char c){return c>='0'&&c<='9'?c-'0':c>='a'&&c<='f'?c-'a'+10:-1;}
static int text_field(const char *s,size_t n,size_t *at,char *out,size_t cap)
{
 size_t used=0;
 while(*at<n&&s[*at]!='\n'){
  if(*at+1>=n||used+1>=cap)return 0;
  int a=digit(s[*at]),b=digit(s[*at+1]);if(a<0||b<0)return 0;*at+=2;
  unsigned c=(unsigned)(a*16+b);
  if((c<32&&c!=10)||c>126||c=='&')return 0;out[used++]=(char)c;
 }
 if(*at>=n)return 0;++*at;out[used]=0;return 1;
}
static int portrait(const char *s)
{
 if(!*s)return 0;
 for(;*s;++s)if(!((*s>='A'&&*s<='Z')||(*s>='0'&&*s<='9')||*s==' '||*s=='.'||*s=='_'||*s=='-'))return 0;
 return 1;
}
int djtt_native_hub_parse(const char *s,size_t n,DjttNativeHub *out)
{
 char text[128],expected[65],actual[65];size_t at=0;unsigned seen[DJTT_NATIVE_HUB_MESSAGES]={0};
 if(!s||!out||n>DJTT_NATIVE_HUB_LIMIT||n<74||(memcmp(s,"DJNH1\n",6)&&memcmp(s,"DJNH2\n",6)&&memcmp(s,"DJNH3\n",6)&&memcmp(s,"DJNH4\n",6)))return 0;
 at=6;if(!line(s,n,&at,expected,sizeof expected)||!hex(expected))return 0;
 djtt_media_sha256(s+at,n-at,actual);if(strcmp(expected,actual))return 0;
 memset(out,0,sizeof *out);out->version=(unsigned)(s[4]-'0');
 if(!line(s,n,&at,out->token,sizeof out->token)||!hex(out->token))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,3,&out->profile))return 0;
 if(out->version>=3&&(!line(s,n,&at,out->archive_hash,sizeof out->archive_hash)||!hex(out->archive_hash)))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,DJTT_NATIVE_HUB_MESSAGES,&out->count))return 0;
 for(unsigned i=0;i<out->count;++i){
  DjttNativeMessage *m=&out->messages[i];
  if(!line(s,n,&at,text,sizeof text)||!number(text,170,&m->id)||seen[m->id]++)return 0;
  if(!line(s,n,&at,text,sizeof text)||!number(text,3,&m->flag)||m->flag<1)return 0;
  if(out->version>=3){
   if(!text_field(s,n,&at,m->from,sizeof m->from)||!m->from[0])return 0;
   if(!text_field(s,n,&at,m->subject,sizeof m->subject)||!text_field(s,n,&at,m->body,sizeof m->body))return 0;
   if(!line(s,n,&at,m->portrait,sizeof m->portrait)||!portrait(m->portrait))return 0;
  }else{
   if(!line(s,n,&at,m->from,sizeof m->from)||!field(m->from)||strlen(m->from)<2)return 0;
   if(!line(s,n,&at,m->subject,sizeof m->subject)||!field(m->subject))return 0;
   if(!line(s,n,&at,m->body,sizeof m->body)||!field(m->body))return 0;
  }
 }
 if(out->version>=2){
  unsigned source_seen[29]={0},front_seen[39]={0};
  if(!line(s,n,&at,text,sizeof text)||!number(text,out->version==4?24:34,&out->venue_count))return 0;
  for(unsigned i=0;i<out->venue_count;++i){
   DjttNativeVenue *v=&out->venues[i];
   if(!line(s,n,&at,text,sizeof text)||!number(text,out->version==4?23:28,&v->source_id)||source_seen[v->source_id]++)return 0;
   if(!line(s,n,&at,text,sizeof text)||!number(text,out->version==4?38:33,&v->fe_id)||front_seen[v->fe_id]++||(out->version==4&&v->fe_id!=named_source_pins[v->source_id]))return 0;
   if(!line(s,n,&at,v->description,sizeof v->description)||!field(v->description))return 0;
  }
 }
 return at==n;
}

int djtt_native_required_match_parse(const char *s,size_t n,DjttNativeRequiredMatch *out)
{
 char text[32],canonical[256];size_t at=6;DjttNativeRequiredMatch value={0};
 if(!s||!out||n<6||n>=sizeof canonical||memcmp(s,"DJMQ2\n",6))return 0;
 if(!line(s,n,&at,value.bank,sizeof value.bank)||strlen(value.bank)!=16||
    strspn(value.bank,"0123456789abcdef")!=16)return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,UINT_MAX,&value.menu)||!value.menu||
    !line(s,n,&at,text,sizeof text)||!number(text,3,&value.profile)||
    !line(s,n,&at,value.nonce,sizeof value.nonce)||!hex(value.nonce)||
    !line(s,n,&at,value.token,sizeof value.token)||!hex(value.token)||
    !line(s,n,&at,text,sizeof text)||!number(text,23,&value.source)||
    !line(s,n,&at,text,sizeof text)||!number(text,38,&value.pin)||value.pin!=named_source_pins[value.source]||
    !line(s,n,&at,text,sizeof text)||!number(text,1269,&value.event)||!value.event||at!=n)return 0;
 int count=snprintf(canonical,sizeof canonical,"DJMQ2\n%s\n%u\n%u\n%s\n%s\n%u\n%u\n%u\n",
                    value.bank,value.menu,value.profile,value.nonce,value.token,value.source,value.pin,value.event);
 if(count<1||(size_t)count!=n||memcmp(canonical,s,n))return 0;
 *out=value;
 return 1;
}

/* V1 is frozen to one shot; V2 explicitly admits bounded serial epochs. */
int djtt_native_launch_parse(const char *s,size_t n,DjttNativeLaunch *out)
{
 char text[32],canonical[256];size_t at=6;
 if(!s||!out||n<6||n>=sizeof canonical||(memcmp(s,"DJNL1\n",6)&&memcmp(s,"DJNL2\n",6)))return 0;
 memset(out,0,sizeof *out);out->version=(unsigned)(s[4]-'0');
 if(!line(s,n,&at,out->token,sizeof out->token)||!hex(out->token))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,28,&out->venue))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,out->version==1?1:100,&out->serial)||out->serial<1)return 0;
 if(!line(s,n,&at,out->checkpoint,sizeof out->checkpoint)||!hex(out->checkpoint))return 0;
 if(!line(s,n,&at,out->plan_hash,sizeof out->plan_hash)||!hex(out->plan_hash)||at!=n)return 0;
 int count=snprintf(canonical,sizeof canonical,"DJNL%u\n%s\n%u\n%u\n%s\n%s\n",out->version,out->token,out->venue,out->serial,out->checkpoint,out->plan_hash);
 return count>0&&(size_t)count==n&&!memcmp(s,canonical,n);
}

int djtt_native_return_parse(const char *s,size_t n,DjttNativeReturn *out)
{
 char text[32],canonical[512];size_t at=6;
 if(!s||!out||n<6||n>=sizeof canonical||(memcmp(s,"DJNR1\n",6)&&memcmp(s,"DJNR2\n",6)))return 0;
 memset(out,0,sizeof *out);out->version=(unsigned)(s[4]-'0');
 if(!line(s,n,&at,out->token,sizeof out->token)||!hex(out->token))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,out->version==1?1:100,&out->serial)||out->serial<1)return 0;
 if(!line(s,n,&at,out->plan_hash,sizeof out->plan_hash)||!hex(out->plan_hash))return 0;
 if(!line(s,n,&at,out->result_hash,sizeof out->result_hash)||!hex(out->result_hash))return 0;
 if(!line(s,n,&at,out->summary_hash,sizeof out->summary_hash)||!hex(out->summary_hash))return 0;
 if(!line(s,n,&at,out->capsule_hash,sizeof out->capsule_hash)||!hex(out->capsule_hash)||at!=n)return 0;
 int count=snprintf(canonical,sizeof canonical,"DJNR%u\n%s\n%u\n%s\n%s\n%s\n%s\n",out->version,out->token,out->serial,out->plan_hash,out->result_hash,out->summary_hash,out->capsule_hash);
 return count>0&&(size_t)count==n&&!memcmp(s,canonical,n);
}


/* Compare only against flags already changed by actual native callbacks. */
int djtt_native_refresh_matches(const DjttNativeHub *current,const DjttNativeHub *next,const DjttNativeRefresh *request,unsigned reads)
{
 if(!current||!next||!request||current->version!=3||!reads||reads>171||request->reads!=reads||strcmp(request->token,current->token)||strcmp(request->next_token,next->token)||!strcmp(current->token,next->token))return 0;
 size_t skip=sizeof current->token;
 return !memcmp((const char*)current+skip,(const char*)next+skip,sizeof *current-skip);
}

/* Explicit read-only view refresh after actual native phone callbacks. */
int djtt_native_refresh_parse(const char *s,size_t n,DjttNativeRefresh *out)
{
 char text[32],canonical[256];size_t at=6;
 if(!s||!out||n<6||n>=sizeof canonical||memcmp(s,"DJNU1\n",6))return 0;
 memset(out,0,sizeof *out);
 if(!line(s,n,&at,out->token,sizeof out->token)||!hex(out->token))return 0;
 if(!line(s,n,&at,out->next_token,sizeof out->next_token)||!hex(out->next_token)||!strcmp(out->token,out->next_token))return 0;
 if(!line(s,n,&at,out->capsule_hash,sizeof out->capsule_hash)||!hex(out->capsule_hash))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,171,&out->reads)||!out->reads||at!=n)return 0;
 int count=snprintf(canonical,sizeof canonical,"DJNU1\n%s\n%s\n%s\n%u\n",out->token,out->next_token,out->capsule_hash,out->reads);
 return count>0&&(size_t)count==n&&!memcmp(s,canonical,n);
}

/* A departing Story flow must not erase the freshly configured Battle flow.
 * Every other native reset keeps its original behavior, including a current
 * Battle destructor, another source epoch, and a later reused object address. */
static int staged_epoch(const DjttNativeCleanup *v)
{
 /* Later Crib visits retain the preceding result's phase3 until the next
  * actor initializes. The same exact next epoch and stale-flow ownership
  * checks are required; a live result/battle is never a pending handoff. */
 return v&&v->active>v->returned&&v->active-v->returned==1&&
  (v->phase==0||(v->phase==3&&v->returned>0)||
   (v->returned>0&&v->direct_finish==v->returned));
}
int djtt_native_cleanup_preserves_staged_battle(const DjttNativeCleanup *v)
{
 if(!staged_epoch(v))return 0;
 unsigned bit=v->entry==0x0001e840u?1u:v->entry==0x0001ec50u?2u:0u;
 if(!bit||(v->preserved&bit))return 0;
 if((bit==1&&v->caller!=0x000c1db1u)||(bit==2&&v->caller!=0x000c1dd5u))return 0;
 return v->active>v->returned&&v->typed==v->active&&v->departing&&v->current&&
  v->current!=v->departing&&v->destructor==v->departing&&v->mode==1&&
  v->frontend==99&&v->human==0&&v->logical==0&&v->profile<=3&&v->bm==v->profile&&v->custom==1;
}

/* Retain only the already loaded selected profile during the two observed
 * native handoff invalidations. No profile can be activated from unloaded data. */
int djtt_native_profile_cache_retained(const DjttNativeCleanup *v,unsigned loaded)
{
 if(!staged_epoch(v)||loaded!=1||v->entry!=0x000156a0u||v->profile>3||v->mode!=1||!v->departing)return 0;
 if(v->caller==0x0001ec84u)return v->typed!=v->active&&!(v->preserved&1);
 if(v->caller==0x000c1daau)return v->typed==v->active&&!(v->preserved&2)&&
  v->current&&v->current!=v->departing&&v->destructor==v->departing;
 return 0;
}

/* Only the authenticated automatic exit may retain the selected loaded flag
 * through the original main-menu load's match reset. It never activates a profile
 * that was already unloaded, nor extends an ordinary staged Battle contract. */
int djtt_native_automatic_cache_retained(const DjttNativeCleanup *v,unsigned loaded,unsigned pending)
{
 return v&&pending==1&&loaded==1&&v->entry==0x000156a0u&&v->caller==0x0001ec84u&&
  v->active>=1&&v->active<100&&v->active>v->returned&&v->active-v->returned==1&&
  v->typed==v->active&&v->profile<=3&&v->mode==1&&v->phase==3&&
  v->departing&&v->current&&v->current!=v->departing&&!v->preserved;
}


int djtt_native_automatic_parse(const char *s,size_t n,DjttNativeAutomatic *out)
{
 char text[32],canonical[768];size_t at=6;
 if(!s||!out||n<6||n>=sizeof canonical||memcmp(s,"DJNA1\n",6))return 0;
 memset(out,0,sizeof *out);
 if(!line(s,n,&at,out->token,sizeof out->token)||!hex(out->token))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,3,&out->profile))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,99,&out->parent)||!out->parent)return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,100,&out->serial)||out->serial!=out->parent+1)return 0;
 char *fields[]={out->parent_plan,out->result,out->summary,out->proof,out->receipt,out->checkpoint,out->plan};
 for(unsigned i=0;i<7;++i)if(!line(s,n,&at,fields[i],65)||!hex(fields[i]))return 0;
 if(at!=n)return 0;
 int count=snprintf(canonical,sizeof canonical,"DJNA1\n%s\n%u\n%u\n%u\n%s\n%s\n%s\n%s\n%s\n%s\n%s\n",
  out->token,out->profile,out->parent,out->serial,out->parent_plan,out->result,out->summary,out->proof,out->receipt,out->checkpoint,out->plan);
 return count>0&&(size_t)count==n&&!memcmp(s,canonical,n);
}

int djtt_native_entry_parse(const char *s,size_t n,DjttNativeEntry *out)
{
 char text[32],canonical[512];size_t at=6;
 if(!s||!out||n<6||n>=sizeof canonical||memcmp(s,"DJNE1\n",6))return 0;
 memset(out,0,sizeof *out);
 if(!line(s,n,&at,out->token,sizeof out->token)||!hex(out->token))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,3,&out->profile))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,1269,&out->event))return 0;
 char *hashes[]={out->checkpoint,out->plan,out->proof};
 for(unsigned i=0;i<3;++i)if(!line(s,n,&at,hashes[i],65)||!hex(hashes[i]))return 0;
 if(at!=n)return 0;
 int count=snprintf(canonical,sizeof canonical,"DJNE1\n%s\n%u\n%u\n%s\n%s\n%s\n",out->token,out->profile,out->event,out->checkpoint,out->plan,out->proof);
 return count>0&&(size_t)count==n&&!memcmp(canonical,s,n);
}

/* A profile-only loading context may acquire its FIRST source hub only after
 * the first actual physical result. The runtime also verifies its mounted
 * V3 phone archive. Normal hub returns keep their original version/archive. */
int djtt_native_return_capsule_compatible(const DjttNativeHub *before,const DjttNativeHub *after,unsigned pending,unsigned active,unsigned returned)
{
 if(!before||!after||pending>1||!active||active>100||returned>=active||before->profile>3||
    after->profile!=before->profile||!hex(before->token)||!hex(after->token)||!strcmp(before->token,after->token))return 0;
 if(pending)return before->version==0&&before->count==0&&before->venue_count==0&&!before->archive_hash[0]&&
    active==1&&returned==0&&after->version==3&&hex(after->archive_hash);
 return before->version>=1&&before->version<=3&&after->version==before->version&&
    !strcmp(after->archive_hash,before->archive_hash);
}


/* Separate wire generation for the measured source-selected SE148 pool.
 * It cannot widen DJNA1, and does not choose or replace the resolved opponent. */
int djtt_native_automatic_next_parse(const char *s,size_t n,DjttNativeAutomaticNext *out)
{
 char text[32],canonical[768];size_t at=6;
 if(!s||!out||n<6||n>=sizeof canonical||memcmp(s,"DJNA2\n",6))return 0;
 memset(out,0,sizeof *out);DjttNativeAutomatic *v=&out->binding;
 if(!line(s,n,&at,v->token,sizeof v->token)||!hex(v->token))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,3,&v->profile))return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,99,&v->parent)||!v->parent)return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,100,&v->serial)||v->serial!=v->parent+1)return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,1269,&out->event)||(out->event!=70&&out->event!=148))return 0;
 char *fields[]={v->parent_plan,v->result,v->summary,v->proof,v->receipt,v->checkpoint,v->plan};
 for(unsigned i=0;i<7;++i)if(!line(s,n,&at,fields[i],65)||!hex(fields[i]))return 0;
 if(at!=n)return 0;
 int count=snprintf(canonical,sizeof canonical,"DJNA2\n%s\n%u\n%u\n%u\n%u\n%s\n%s\n%s\n%s\n%s\n%s\n%s\n",
  v->token,v->profile,v->parent,v->serial,out->event,v->parent_plan,v->result,v->summary,v->proof,v->receipt,v->checkpoint,v->plan);
 return count>0&&(size_t)count==n&&!memcmp(s,canonical,n);
}

/* Separate cold-resume family after settled70 -> unconsumed75. The old reader
 * and its bytes keep their original interpretation. Runtime opt-in is separate. */
int djtt_native_entry75_parse(const char *s,size_t n,DjttNativeEntry *out)
{
 char copy[512];
 if(!s||!out||n<6||n>=sizeof copy||memcmp(s,"DJNE2\n",6))return 0;
 memcpy(copy,s,n);copy[4]='1';
 return djtt_native_entry_parse(copy,n,out)&&out->event==75;
}

/* Cold75 has its own entry generation; no legacy pending mode is widened. */
int djtt_native_entry75_first_return_compatible(const DjttNativeHub *before,const DjttNativeHub *after,unsigned entry,unsigned active,unsigned returned)
{
 return entry==2&&djtt_native_return_capsule_compatible(before,after,1,active,returned);
}

/* Measured associated-user getter callers: native summary credit, aggregate
 * match statistics, and win/loss statistics. Portrait/appearance/user lookups
 * are deliberately excluded. Normal Story/Battle and old policies opt out. */
int djtt_native_profile_result_isolated(const DjttNativeProfileResult *v)
{
 return v&&v->active&&v->active<=100&&v->isolating==v->active&&
  v->typed==v->active&&v->bound==v->active&&v->setup&&v->setup==v->actual&&v->slot<=3&&
  (v->caller==0x00065832u||v->caller==0x00064efcu||v->caller==0x00067008u);
}


/* A current New Game source hub, never a launch/result or legacy hub packet.
 * Parse into a local value: rejection cannot partially replace admission data. */
int djtt_native_new_hub_parse(const char *s,size_t n,DjttNativeNewHub *out)
{
 if(!s||!out||n<6||n>=512||memcmp(s,"DJNA1\n",6))return 0;
 DjttNativeNewHub value;memset(&value,0,sizeof value);size_t at=6;char text[32],canonical[512];
 if(!line(s,n,&at,value.bank,sizeof value.bank)||strlen(value.bank)!=16)return 0;
 for(unsigned i=0;i<16;++i)if(digit(value.bank[i])<0)return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,0xffffffffu,&value.serial)||!value.serial)return 0;
 if(!line(s,n,&at,text,sizeof text)||!number(text,3,&value.profile))return 0;
 if(!line(s,n,&at,value.nonce,sizeof value.nonce)||!hex(value.nonce))return 0;
 if(!line(s,n,&at,value.character_hash,sizeof value.character_hash)||!hex(value.character_hash))return 0;
 if(!line(s,n,&at,value.token,sizeof value.token)||!hex(value.token))return 0;
 if(!line(s,n,&at,value.capsule_hash,sizeof value.capsule_hash)||!hex(value.capsule_hash)||at!=n)return 0;
 int count=snprintf(canonical,sizeof canonical,"DJNA1\n%s\n%u\n%u\n%s\n%s\n%s\n%s\n",value.bank,value.serial,value.profile,value.nonce,value.character_hash,value.token,value.capsule_hash);
 if(count<1||(size_t)count!=n||memcmp(s,canonical,n))return 0;
 *out=value;return 1;
}
int djtt_native_new_hub_matches(const DjttNativeNewHub *r,const char *bank,unsigned serial,unsigned profile,const char *nonce,const char *character_hash)
{
 return r&&bank&&nonce&&character_hash&&serial&&profile<=3&&r->serial==serial&&r->profile==profile&&
  !strcmp(r->bank,bank)&&!strcmp(r->nonce,nonce)&&!strcmp(r->character_hash,character_hash);
}
