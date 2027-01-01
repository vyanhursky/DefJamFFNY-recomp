/* Private raw result evidence for DJTT story compatibility research.
 *
 * This does not translate results or write campaign state. The DJR1 payload
 * contains live game data and belongs outside the source tree. It records the
 * first decisive result, before the original recorder changes its globals.
 */
#include "host.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "recomp/gen/recomp_types.h"
#include "djtt_story_capture.h"
#include "djtt_combat_capture.h"
#include "djtt_campaign_protocol.h"
#include "recorder.h"

#define GLOBALS 0x003B8F00u
#define GLOBAL_BYTES 0x3E0u
#define ACTORS 0x003B92E0u
#define ACTOR_BYTES 0x12E8u

static HOST_TLS int result_done, summary_done;
static HOST_TLS unsigned authorized_match;
static volatile LONG owned_capture_match, owned_result_claim, owned_summary_claim;
static volatile LONG owned_result_ready, owned_summary_ready;
static HOST_TLS char authorized_plan[65];
static HOST_TLS int owned_launch_started;
static volatile LONG campaign_match, campaign_result_ok, campaign_summary_ok, campaign_ready;
extern void xbox_NoteAnchorEvent(const char *text);

static const char *campaign_dir(void)
{
    const char *dir=getenv("RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR");
    const char *observe=getenv("RECOMP_TEST_OBSERVATIONS");
    return dir && *dir && (djtt_native_session_combat() || (observe && !strcmp(observe,"1"))) ? dir : NULL;
}

unsigned djtt_story_campaign_match_number(void)
{
    return (unsigned)InterlockedCompareExchange(&campaign_match,0,0);
}

int djtt_story_campaign_arm_owned_launch(unsigned match,const char *plan_hash)
{
    if (!djtt_native_session_combat() || !match || !plan_hash || strlen(plan_hash)!=64 ||
        authorized_match || djtt_story_campaign_owned_capture_match() || owned_launch_started) return 0;
    authorized_match=match;
    memcpy(authorized_plan,plan_hash,sizeof authorized_plan);
    return 1;
}

int djtt_story_campaign_finish_owned_launch(void)
{
    int started=owned_launch_started;
    authorized_match=0;
    owned_launch_started=0;
    return started;
}

unsigned djtt_story_campaign_owned_capture_match(void)
{
    return (unsigned)InterlockedCompareExchange(&owned_capture_match,0,0);
}

void djtt_story_campaign_retire_owned_capture(unsigned match)
{
    if (match) InterlockedCompareExchange(&owned_capture_match,0,(LONG)match);
}

static int campaign_evidence_ready(unsigned match)
{
    if (djtt_native_session_combat())
        return match &&
            InterlockedCompareExchange(&owned_result_ready,0,0)==(LONG)match &&
            InterlockedCompareExchange(&owned_summary_ready,0,0)==(LONG)match;
    return InterlockedCompareExchange(&campaign_result_ok,0,0) &&
        InterlockedCompareExchange(&campaign_summary_ok,0,0);
}

int djtt_story_campaign_complete(unsigned match)
{
    return campaign_dir()&&match&&djtt_story_campaign_match_number()==match&&
        (!djtt_native_session_combat()||djtt_story_campaign_owned_capture_match()==match)&&
        campaign_evidence_ready(match);
}

int djtt_story_campaign_start(DjttCampaignPlan *plan)
{
    int owned=djtt_native_session_combat();
    if (owned && !authorized_match) return 0;
    if (!campaign_dir()) return owned ? -1 : 0;
    unsigned current=djtt_story_campaign_match_number();
    int v2=djtt_campaign_v2_enabled();
    if (owned) {
        unsigned expected=authorized_match;
        authorized_match=0;
        DjttCampaignPlan verified;
        char hash[65];
        if (!v2 || expected!=current+1 || !djtt_campaign_v2_peek(expected,&verified,hash) ||
            strcmp(hash,authorized_plan)) {
            fprintf(stderr,"[DJTT-CAMPAIGN-REFUSE] owned start no longer matches its authorized plan\n");
            return -1;
        }
    }
    if (getenv("RECOMP_DJTT_STORY_RESULT_CAPTURE") || getenv("RECOMP_DJTT_STORY_SUMMARY_CAPTURE") ||
        (!v2 && (current>1 || (current==1 && !InterlockedCompareExchange(&campaign_ready,0,0))))) {
        fprintf(stderr,"[DJTT-CAMPAIGN-REFUSE] unsupported, unverified or conflicting next start\n");
        return -1;
    }
    if(v2) {if(djtt_campaign_v2_start(plan,current)<0)return -1;}
    else *plan=(DjttCampaignPlan){.match=current+1,.opponent=current ? 74u : 10u,.venue=current ? 8u : 24u};
    result_done=summary_done=0;
    InterlockedExchange(&campaign_result_ok,0);
    InterlockedExchange(&campaign_summary_ok,0);
    InterlockedExchange(&campaign_ready,0);
    InterlockedExchange(&campaign_match,(LONG)plan->match);
    if (owned) {
        InterlockedExchange(&owned_capture_match,(LONG)plan->match);
        owned_launch_started=1;
    } else djtt_combat_capture_match(plan->match);
    fprintf(stderr,"[DJTT-CAMPAIGN] start match=%u opponent=%u venue=%u; native menu setup\n",
            plan->match,plan->opponent,plan->venue);
    return 1;
}

/* Rendering polls this while the original summary/menu keeps presenting. The
 * only cross-thread action is a thread-safe input-script anchor notification.
 * No guest calls, guest reads or guest writes run on the rendering thread. */
void djtt_story_campaign_poll(void)
{
    const char *dir=campaign_dir();
    if(djtt_campaign_v2_enabled()) {
        unsigned match=djtt_story_campaign_match_number();
        djtt_campaign_v2_poll(match,campaign_evidence_ready(match));
        return;
    }
    if (!dir || djtt_story_campaign_match_number()!=1 || !InterlockedCompareExchange(&campaign_result_ok,0,0) ||
        !InterlockedCompareExchange(&campaign_summary_ok,0,0) ||
        InterlockedCompareExchange(&campaign_ready,0,0)) return;
    char path[2048],bytes[256],expected[256],receipt[65],checkpoint[65];
    int n=snprintf(path,sizeof path,"%s/next-0001.txt",dir);
    if (n<0 || (size_t)n>=sizeof path) return;
    FILE *file=fopen(path,"rb");
    if (!file) return;
    size_t length=fread(bytes,1,sizeof bytes-1,file);
    int bad=ferror(file) || !feof(file);fclose(file);bytes[length]=0;
    unsigned serial,event,opponent,venue;
    if (bad || sscanf(bytes,"DJCG1\n%u\n%u %u %u\n%64s\n%64s",&serial,&event,&opponent,&venue,receipt,checkpoint)!=6 ||
        serial!=1 || event!=1169 || opponent!=74 || venue!=8 || strlen(receipt)!=64 || strlen(checkpoint)!=64) return;
    for (unsigned i=0;i<64;++i)
        if (!((receipt[i]>='0' && receipt[i]<='9') || (receipt[i]>='a' && receipt[i]<='f')) ||
            !((checkpoint[i]>='0' && checkpoint[i]<='9') || (checkpoint[i]>='a' && checkpoint[i]<='f'))) return;
    n=snprintf(expected,sizeof expected,"DJCG1\n1\n1169 74 8\n%s\n%s\n",receipt,checkpoint);
    if (n<0 || (size_t)n!=length || memcmp(bytes,expected,length)) return;
    if (InterlockedCompareExchange(&campaign_ready,1,0)) return;
    fprintf(stderr,"[DJTT-CAMPAIGN] verified external next checkpoint accepted; receipt=%.8s checkpoint=%.8s\n",receipt,checkpoint);
    xbox_NoteAnchorEvent("djtt.campaign.ready(1)");
}

static const char *capture_path(const char *kind,const char *legacy,char *buffer,size_t size,unsigned owned_match)
{
    const char *dir=campaign_dir();
    if (!dir) return getenv(legacy);
    unsigned match=djtt_native_session_combat()?owned_match:djtt_story_campaign_match_number();
    if (!match || match>(djtt_campaign_v2_enabled()?100u:2u)) return NULL;
    int n=snprintf(buffer,size,"%s/match-%04u-%s.bin",dir,match,kind);
    return n>=0 && (size_t)n<size ? buffer : NULL;
}

/* The launch and its native producers may use different host threads. The
 * previous serial is the only valid predecessor for an installed capture. */
static int claim_owned_capture(volatile LONG *claim,unsigned match)
{
    return djtt_story_campaign_owned_capture_match()==match &&
        InterlockedCompareExchange(claim,(LONG)match,(LONG)(match-1))==(LONG)(match-1);
}

static int slot_mask(uint32_t address, uint32_t *mask)
{
    *mask = 0;
    if (address < 0x10000u || address > 0x04000000u-20u) return 0;
    for (unsigned i=0; i<5; ++i) {
        uint32_t slot = MEM32(address+4*i);
        if (slot == UINT32_MAX) return 1;
        if (slot >= 4 || (*mask & (1u << slot)) ||
            MEM32(ACTORS+slot*ACTOR_BYTES+0x28) != slot) return 0;
        *mask |= 1u << slot;
    }
    return 0;
}

void djtt_story_capture_result(uint32_t winners, uint32_t losers, uint32_t code,
                               long long step)
{
    char output[2048];
    unsigned owned=djtt_story_campaign_owned_capture_match();
    const char *path = capture_path("result","RECOMP_DJTT_STORY_RESULT_CAPTURE",output,sizeof output,owned);
    const char *observe = getenv("RECOMP_TEST_OBSERVATIONS");
    if ((!owned && result_done) || !(code & 1u) || step < 1 || !path || !*path ||
        (!campaign_dir() && (!observe || strcmp(observe, "1")))) return;
    if (owned) {
        if (!claim_owned_capture(&owned_result_claim,owned)) return;
    } else result_done = 1;
    uint32_t win, lose;
    if (!slot_mask(winners, &win) || !slot_mask(losers, &lose) || (win & lose)) {
        fprintf(stderr, "[DJTT-STORY-CAPTURE] refused invalid result lists\n");
        return;
    }
    FILE *file = fopen(path, "wbx");
    if (!file) {
        fprintf(stderr, "[DJTT-STORY-CAPTURE] refused output create\n");
        return;
    }
    const uint32_t header[] = {0x31524A44u, 1, 64, GLOBALS, GLOBAL_BYTES,
        ACTORS, ACTOR_BYTES, 4, code & 0xffffu, win, lose,
        (uint32_t)step, (uint32_t)((uint64_t)step >> 32),
        MEM32(0x3B9084u), MEM32(0x3B9030u), MEM32(0x3B9034u)};
    unsigned char payload[GLOBAL_BYTES+4*ACTOR_BYTES];
    for (unsigned i=0; i<sizeof payload; ++i) payload[i] = MEM8(GLOBALS+i);
    int failed = fwrite(header, 1, sizeof header, file) != sizeof header;
    if (!failed) failed = fwrite(payload, 1, sizeof payload, file) != sizeof payload;
    failed |= ferror(file) != 0;
    failed |= fclose(file) != 0;
    if (!failed && owned) {
        if (djtt_story_campaign_owned_capture_match()==owned)
            InterlockedCompareExchange(&owned_result_ready,(LONG)owned,(LONG)(owned-1));
    } else if (!failed && campaign_dir()) InterlockedExchange(&campaign_result_ok,1);
    /* A CPU-controlled participant need not poll the scripted pad. Mark from
     * the successfully closed evidence instead; recorder_mark is thread-safe
     * and inert when recording is off. This does not qualify donor earnings. */
    const char *mark=getenv("RECOMP_DJTT_STORY_RECORD_WIN");
    if (!failed && win==1 && lose && mark && !strcmp(mark,"1"))
        recorder_mark("djtt-native-win");
    fprintf(stderr, "[DJTT-STORY-CAPTURE] result=%u winners=%u losers=%u step=%lld bytes=%zu io_error=%d; private raw evidence\n",
            code & 0xffffu, win, lose, step, sizeof header+sizeof payload, failed);
}

/* A separate format preserves DJR1 and its entry-time result evidence. These
 * counters and the original presentation snapshot are sampled after the first
 * normal summary call, when the original result recorder has finished. */
void djtt_story_capture_summary(const char *call)
{
    static const char prefix[] = "Game.GetMatchSummary(";
    char output[2048];
    unsigned owned=djtt_story_campaign_owned_capture_match();
    const char *path = capture_path("summary","RECOMP_DJTT_STORY_SUMMARY_CAPTURE",output,sizeof output,owned);
    const char *observe = getenv("RECOMP_TEST_OBSERVATIONS");
    if ((!owned && summary_done) || !path || !*path || (!campaign_dir() && (!observe || strcmp(observe,"1"))) || !call ||
        strncmp(call,prefix,sizeof prefix-1)) return;
    unsigned match_type=MEM32(0x3B9084u);
    if (match_type!=djtt_campaign_native_match_type() || MEM32(0x3BE624u)!=1) return;
    if ((match_type==21 || match_type==2 || match_type==19) && !djtt_campaign_mapped_active()) return;
    uint32_t result=MEM32(0x3BE13Cu), active=0;
    unsigned code=result>>16;
    int subway=owned&&match_type==4&&code==257;
    /* Dragon House can end decisively while both fighters still have HP.
     * The worker also verifies the installed venue and the authored stage. */
    int dragon=owned&&match_type==5&&code==2049;
    if (code!=33 && (!djtt_campaign_mapped_active() ||
        (code!=9 && (code!=65 || !owned) && !subway && !dragon))) return;
    for (unsigned i=0;i<4;++i)
        if (MEM32(ACTORS+i*ACTOR_BYTES+0x28)==i) active|=1u<<i;
    if (active!=3 || ((result&255u)!=0x12 && (result&255u)!=0x21)) return;
    if (owned) {
        if (!claim_owned_capture(&owned_summary_claim,owned)) return;
    } else summary_done=1;
    /* A visible complete summary must imply the combat stream is closed. */
    djtt_combat_capture_finish();
    FILE *file=fopen(path,"wbx");
    if (!file) {
        fprintf(stderr,"[DJTT-SUMMARY-CAPTURE] refused output create\n");
        return;
    }
    uint32_t header[16]={0x31534A44u,1,64,0x3BE160u,0x130u,4,
        0x340D58u,0x550u,match_type,MEM32(0x3BE130u),MEM32(0x3BE134u),1,
        result>>16,result&65535u,active,0};
    unsigned char payload[4*0x130+0x550];
    for (unsigned i=0;i<4*0x130;++i) payload[i]=MEM8(0x3BE160u+i);
    for (unsigned i=0;i<0x550;++i) payload[4*0x130+i]=MEM8(0x340D58u+i);
    int failed=fwrite(header,1,sizeof header,file)!=sizeof header;
    if (!failed) failed=fwrite(payload,1,sizeof payload,file)!=sizeof payload;
    failed|=ferror(file)!=0;
    failed|=fclose(file)!=0;
    if (!failed && owned) {
        if (djtt_story_campaign_owned_capture_match()==owned)
            InterlockedCompareExchange(&owned_summary_ready,(LONG)owned,(LONG)(owned-1));
    } else if (!failed && campaign_dir()) InterlockedExchange(&campaign_summary_ok,1);
    fprintf(stderr,"[DJTT-SUMMARY-CAPTURE] bytes=%zu io_error=%d; original native counters/snapshot, read-only\n",
            sizeof header+sizeof payload,failed);
}
