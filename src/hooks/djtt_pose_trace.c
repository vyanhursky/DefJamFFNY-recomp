/* Opt-in pose observation and bounded host/donor clip preview.
 * Trace alone is read-only; donor mode requires a pinned private cache. */
#include "host.h"
#include "recomp/gen/recomp_types.h"
#include "djtt_pose_trace.h"
#include "djtt_mount.h"
#include "djtt_pose_cache.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

/* The telemetry clock counts simulation steps, not rendered frames. */
extern long long defjam_test_current_step(void);
static int donor_enabled(void)
{
    const char *value = getenv("RECOMP_DJTT_POSE_PLAYBACK");
    return value && strcmp(value, "donor") == 0;
}
static int playback_enabled(void)
{
    const char *value = getenv("RECOMP_DJTT_POSE_PLAYBACK");
    return value && (strcmp(value, "host") == 0 || strcmp(value, "donor") == 0);
}

static int submission_trace_enabled(void)
{
    static HOST_TLS int initialized, enabled;
    if (!initialized) {
        const char *value = getenv("RECOMP_DJTT_SUBMISSION_TRACE");
        enabled = value && strcmp(value, "1") == 0;
        initialized = 1;
    }
    return enabled;
}

static int pair_enabled(void)
{
    const char *mode=getenv("RECOMP_DJTT_PAIR_PLAYBACK");
    const char *observations=getenv("RECOMP_TEST_OBSERVATIONS");
    return mode && (!strcmp(mode,"audit") || !strcmp(mode,"donor"))
        && observations && !strcmp(observations,"1") && submission_trace_enabled()
        && !playback_enabled();
}
static void pair_finish(const djtt_pose_context *call);

int djtt_pose_trace_enabled(void)
{
    /* Thread-local initialization avoids a race between guest threads. */
    static HOST_TLS int initialized, enabled;
    if (!initialized) {
        const char *value = getenv("RECOMP_DJTT_POSE_TRACE");
        enabled = (value && strcmp(value, "1") == 0) || playback_enabled() || submission_trace_enabled();
        initialized = 1;
    }
    return enabled;
}

static int span(uint32_t address, uint32_t size)
{
    return (address >= 0x10000u && address < 0x08000000u && size <= 0x08000000u-address)
        || (address >= 0x80000000u && address < 0x88000000u && size <= 0x88000000u-address);
}
static uint32_t word(uint32_t address) { return span(address, 4) ? MEM32(address) : 0; }
static float number(uint32_t bits) { float f; memcpy(&f, &bits, 4); return f; }

/* Disposable CAP117/O.E. test: only the opponent's setup CPU word changes.
 * 8746B initializes pad mapping by slot; 8748B reads setup+0xB8 (=gd+0x178)
 * into 3B9088, which 1B320B uses for the fighter's CPU bit. No model, bank,
 * profile, move or fight-result field is changed. The harness guards saves. */
void djtt_cap_partner_fixture(uint32_t gd)
{
    const char *mode=getenv("RECOMP_DJTT_CAP_PARTNER");
    const char *observations=getenv("RECOMP_TEST_OBSERVATIONS");
    const char *input=getenv("RECOMP_TEST_INPUT");
    /* Winning-result capture uses the already loaded VY2/Chiang fixture.
     * Swap only control ownership: native CAP AI versus an idle controller.
     * Health, stats, models, moves, result flags and profiles are untouched. */
    if (mode && !strcmp(mode,"story-ai") && observations && !strcmp(observations,"1")) {
        if (!span(gd,0x1AC4)) return;
        if (MEM32(gd+0x344)!=1 || MEM8(gd+0x1AAA)!=99 || MEM8(gd+0x1AAF)!=13
            || MEM8(gd+0x1E8)!=1 || MEM8(gd+0x1E9)!=0
            || MEM32(gd+0x168)!=98 || MEM32(gd+0x16C)!=66
            || MEM32(gd+0x178)!=0 || MEM32(gd+0x17C)!=1
            || MEM8(gd+0x1AB4)!=157 || MEM8(gd+0x1AB9)!=157) {
            fprintf(stderr,"[DJTT-CAP-FIXTURE-REFUSE] story-ai requires loaded VY2/Chiang normal 1v1\n");
            return;
        }
        MEM32(gd+0x178)=1;
        MEM32(gd+0x17C)=0;
        fprintf(stderr,"[DJTT-CAP-FIXTURE] story-ai CAP slot0 versus idle Chiang slot1; two setup control words changed\n");
        return;
    }
    if (!mode || strcmp(mode,"controller") || !observations || strcmp(observations,"1")
        || !input || !*input) return;
    if (!span(gd,0x1AC4)) return;
    uint32_t model=MEM32(gd+0x20C);
    const char expected[]="V2IP_308A";
    int name_ok=span(model,sizeof expected);
    for (unsigned k=0;name_ok && k<sizeof expected;++k) name_ok=MEM8(model+k)==(unsigned char)expected[k];
    if (MEM32(gd+0x344)!=0 || MEM8(gd+0x1AAA)!=99 || MEM8(gd+0x1AAF)!=92
        || MEM8(gd+0x1E8)!=1 || MEM8(gd+0x1E9)!=0
        || MEM32(gd+0x168)!=118 || MEM32(gd+0x16C)!=12
        || MEM32(gd+0x178)!=0 || MEM32(gd+0x17C)!=1 || !name_ok
        || MEM8(gd+0x1AB4)!=157 || MEM8(gd+0x1AB9)!=157) {
        fprintf(stderr,"[DJTT-CAP-FIXTURE-REFUSE] mode=%u ids=%u,%u created=%u,%u core=%u,%u cpu=%u,%u model_match=%d\n",
                MEM32(gd+0x344),MEM8(gd+0x1AAA),MEM8(gd+0x1AAF),MEM8(gd+0x1E8),MEM8(gd+0x1E9),
                MEM32(gd+0x168),MEM32(gd+0x16C),MEM32(gd+0x178),MEM32(gd+0x17C),name_ok);
        return;
    }
    MEM32(gd+0x17C)=0;
    fprintf(stderr,"[DJTT-CAP-FIXTURE] O.E. controller slot1; one setup CPU word changed\n");
}

static int target_pair(const char *t, const char *s)
{
    if ((strcmp(t,"N04F4_A_t")==0 && strcmp(s,"N04F4_A_s")==0)
        || (strcmp(t,"N0304_A_t")==0 && strcmp(s,"N0304_A_s")==0)) return 1;
    for (unsigned clip=1; clip<=5; ++clip)
        for (unsigned role=0; role<2; ++role) {
            char tn[32], sn[32];
            snprintf(tn,sizeof tn,"N0530%u_%c_t",clip,'A'+role);
            snprintf(sn,sizeof sn,"N0530%u_%c_s",clip,'A'+role);
            if (!strcmp(t,tn) && !strcmp(s,sn)) return 1;
        }
    return 0;
}

/* E9380 reads parents at skeleton+0x1C+slot*112. The same serialized
 * records carry default SRT at +0,+16,+32, starting at skeleton+16.
 * Compare only ten SRT words: padding/parent words are not pose components.
 * Exact words in private logs allow offline world evaluation with live helpers. */
static void trace_helpers(unsigned sample, uint32_t skeleton, uint32_t pose)
{
    static const unsigned slots[]={2,5,9,15,36,59,84,87,91};
    static const unsigned offsets[]={0,4,8,16,20,24,28,32,36,40};
    if (!span(skeleton,16+94*112)) return;
    for (unsigned j=0; j<9; ++j) {
        unsigned slot=slots[j], differences=0, finite=1;
        uint32_t live=pose+slot*48, rest=skeleton+16+slot*112;
        float maximum=0;
        for (unsigned k=0; k<10; ++k) {
            uint32_t a=MEM32(live+offsets[k]), b=MEM32(rest+offsets[k]);
            float x=number(a), y=number(b), delta=fabsf(x-y);
            differences += a!=b;
            if (!isfinite(x) || !isfinite(y)) finite=0;
            if (delta>maximum) maximum=delta;
        }
        fprintf(stderr,"[DJTT-HELPER] sample=%u slot=%u parent=%d differences=%u finite=%u max_delta=%.9g live=",
                sample,slot,(int32_t)MEM32(rest+12),differences,finite,maximum);
        for (unsigned k=0; k<10; ++k) fprintf(stderr,"%s%08X",k?",":"",MEM32(live+offsets[k]));
        fprintf(stderr," default=");
        for (unsigned k=0; k<10; ++k) fprintf(stderr,"%s%08X",k?",":"",MEM32(rest+offsets[k]));
        fprintf(stderr,"\n");
    }
}

static int bank_entry(uint32_t bank, uint32_t index, char name[64], uint32_t *descriptor)
{
    uint32_t count, names, objects, string;
    name[0] = 0; *descriptor = 0;
    if (!span(bank, 0x18)) return 0;
    count = MEM32(bank+4); names = MEM32(bank+0x14); objects = MEM32(bank+0x10);
    if (count > 8192 || index >= count || !span(names, count*4) || !span(objects, count*4)) return 0;
    string = MEM32(names+index*4);
    if (!span(string, 64)) return 0;
    for (unsigned i=0; i<64; ++i) {
        unsigned char c = MEM8(string+i);
        if (!c) { name[i]=0; *descriptor=MEM32(objects+index*4); return 1; }
        if (c<32 || c>126) break;
        name[i]=(char)c;
    }
    name[0]=0;
    return 0;
}

/* This fingerprint covers 94 serialized SRT/parent records (44 bytes each),
 * not poses or heap addresses. Tests override it with a synthetic rig hash. */
#ifndef DJTT_POSE_PROFILE_FNV
#define DJTT_POSE_PROFILE_FNV UINT64_C(0xeaeda2f70c27ec9c)
#endif
#ifndef DJTT_POSE_CACHE_FNV
#define DJTT_POSE_CACHE_FNV UINT64_C(0x58c6a2f31df59a05)
#endif
static int playback_profile(uint32_t context, uint32_t *model)
{
    if (!span(context,0xAD20) || context!=MEM32(0x375120)
        || MEM32(0x3B9308)!=0 || MEM32(0x3B930C)!=4) return 0;
    *model=(MEM32(context+0xABB4)&1) ? MEM32(context+0x9D0) : context+0x30;
    if (!span(*model,0x270)) return 0;
    uint32_t skeleton=MEM32(*model+0x144);
    if (!span(skeleton,16+94*112) || MEM32(skeleton+8)!=94) return 0;
    uint64_t hash=UINT64_C(0xcbf29ce484222325);
    for (unsigned slot=0;slot<94;++slot)
        for (unsigned k=0;k<44;++k)
            hash=(hash^MEM8(skeleton+16+slot*112+k))*UINT64_C(0x100000001b3);
    return hash==DJTT_POSE_PROFILE_FNV;
}

static HOST_TLS struct {
    int stage; /* 0 wait, 1 armed, 2 playing, 3 stopped, 4 resumption logged */
    long long start;
    uint32_t context,model,td,sd;
    float duration;
    unsigned calls, current, incoming, writes, helper_skips;
    float *cache;
} playback;

int djtt_pose_playback_begin(djtt_pose_context *call, uint32_t stack)
{
    uint32_t model,styles,bodies,bank,td,sd;
    char tn[64],sn[64];
    call->forced=0;call->donor_written=0;
    if (submission_trace_enabled() && span(stack,24)) {
        call->root=MEM32(stack+16);call->pose=MEM32(stack+20);
    }
    if (!playback_enabled() || playback.stage>=3 || !span(stack,24)) return 0;
    long long step=defjam_test_current_step();
    if (step<0 || MEM32(0x3B8F30)!=1) {
        if (playback.stage) playback.stage=3;
        return 0;
    }
    if (!playback_profile(call->context,&model)) {
        if (playback.stage && call->context==playback.context) playback.stage=3;
        return 0;
    }
    if (playback.stage && (call->context!=playback.context || model!=playback.model)) {
        playback.stage=3; return 0;
    }
    /* Previously observed selector: group 0 / row 0. Resolve its loaded pair
     * anew and refuse a different clip; numeric ID alone is not identity. */
    styles=MEM32(call->context+0xAC4C);
    if (!span(styles,0x2C) || !MEM32(styles+4) || MEM32(styles+4)>1000) {
        if (playback.stage) playback.stage=3;
        return 0;
    }
    bodies=MEM32(styles+0xC);bank=MEM32(styles+0x20);
    if (!span(bodies,16)
        || !bank_entry(bank,MEM32(bodies+4),tn,&td) || !bank_entry(bank,MEM32(bodies+8),sn,&sd)
        || strcmp(tn,"N0304_A_t") || strcmp(sn,"N0304_A_s") || !td || !sd) {
        if (playback.stage) playback.stage=3;
        return 0;
    }
    if (!playback.stage) {
        if (donor_enabled()) {
            playback.cache=djtt_pose_cache_load(getenv("RECOMP_DJTT_POSE_CACHE"),146,DJTT_POSE_CACHE_FNV);
            if (!playback.cache) {
                playback.stage=3;
                fprintf(stderr,"[DJTT-DONOR-ABORT] cache rejected before selection\n");
                return 0;
            }
            fprintf(stderr,"[DJTT-DONOR-CACHE] frames=146 bytes=658752 fnv=%016llx endpoint=hold-145-through-146\n",
                    (unsigned long long)DJTT_POSE_CACHE_FNV);
        }
        playback.context=call->context;playback.model=model;
        playback.start=step+120;playback.stage=1;
        fprintf(stderr,"[DJTT-PLAY-ARM] step=%lld start=%lld mode=1 index=0 descriptors=%08X,%08X\n",
                step,playback.start,td,sd);
    }
    if (step<playback.start) return 0;
    if (playback.stage==1) { playback.stage=2;playback.start=step;playback.td=td;playback.sd=sd; }
    if (td!=playback.td || sd!=playback.sd) { playback.stage=3;return 0; }
    float time=(float)(step-playback.start)*0.25f;
    if (time>300 || (playback.duration>0 && time>playback.duration+0.25f)) {
        playback.stage=3;return 0;
    }
    if (playback.duration>0 && time>playback.duration) time=playback.duration;
    call->root=MEM32(stack+16);call->pose=MEM32(stack+20);
    if (!span(call->root,12) || !span(call->pose,94*48)) { playback.stage=3;return 0; }
    call->original_mode=call->mode;call->original_index=call->index;call->original_time_bits=call->time_bits;
    call->mode=1;call->index=0;memcpy(&call->time_bits,&time,4);
    call->forced=1;call->step=step;
    MEM32(stack+4)=call->mode;MEM32(stack+8)=call->index;MEM32(stack+12)=call->time_bits;
    return 1;
}

void djtt_pose_playback_finish(const djtt_pose_context *call)
{
    pair_finish(call);
    djtt_submission_trace_finish(call);
    if (!playback_enabled()) return;
    if (!call->forced) {
        if (playback.stage==3 && call->context==playback.context) {
            playback.stage=4;
            fprintf(stderr,"[DJTT-PLAY-END] calls=%u current=%u incoming=%u requested=%u,%u selected_mode=%u selected_index=%u\n",
                    playback.calls,playback.current,playback.incoming,call->mode,call->index,
                    MEM32(call->context+0xAD1C),word(call->context+(call->mode==1?0xAC9C:0xAC20)));
            fprintf(stderr,"[DJTT-DONOR-END] writes=%u helper_skips=%u\n",playback.writes,playback.helper_skips);
            djtt_pose_cache_free(playback.cache);playback.cache=NULL;
        }
        return;
    }
    uint32_t model=playback.model,pose=call->pose;
    float time=number(MEM32(model+0x200)),duration=number(MEM32(model+0x204));
    uint32_t d0=word(word(model+0x1E4)+0xC),d1=word(word(model+0x1E8)+0xC);
    int matched=(d0==playback.td && d1==playback.sd)||(d1==playback.td && d0==playback.sd);
    unsigned finite=1;
    for (unsigned k=0;k<3;++k) if (!isfinite(number(MEM32(call->root+4*k)))) finite=0;
    if (call->donor_written) {
        int root_match=1;
        for (unsigned k=0;k<3;++k) root_match &= MEM32(call->root+4*k)==call->donor_root[k];
        int stripped=number(MEM32(pose+32))==0 && MEM32(pose+36)==call->donor_root[1]
            && number(MEM32(pose+40))==0;
        int q1=MEM32(pose+64)==0 && MEM32(pose+68)==0 && MEM32(pose+72)==0
            && MEM32(pose+76)==0x3f800000;
        fprintf(stderr,"[DJTT-DONOR-ROOT] step=%lld match=%d stripped=%d q1_identity=%d\n",
                call->step,root_match,stripped,q1);
        if (!root_match || !stripped || !q1) playback.stage=3;
    }
    ++playback.calls;
    playback.current+=pose==MEM32(model+0x14C);playback.incoming+=pose==MEM32(model+0x150);
    fprintf(stderr,"[DJTT-PLAY] step=%lld request=%g time=%g duration=%g match=%d finite=%u pose=%08X current=%08X incoming=%08X original=%u,%u,%g root=%g,%g,%g pose_root=%g,%g,%g q1=%08X,%08X,%08X,%08X\n",
            call->step,number(call->time_bits),time,duration,matched,finite,pose,MEM32(model+0x14C),MEM32(model+0x150),
            call->original_mode,call->original_index,number(call->original_time_bits),
            number(MEM32(call->root)),number(MEM32(call->root+4)),number(MEM32(call->root+8)),
            number(MEM32(pose+32)),number(MEM32(pose+36)),number(MEM32(pose+40)),
            MEM32(pose+48+16),MEM32(pose+48+20),MEM32(pose+48+24),MEM32(pose+48+28));
    if (!matched || !finite || !isfinite(duration) || duration<=0 || duration>300 || !isfinite(time)) {
        playback.stage=3;
        fprintf(stderr,"[DJTT-PLAY-ABORT] invalid host sample\n");
    } else playback.duration=duration;
}

/* Runs after 23FF0's original sampler and before 9ECB0 root extraction.
 * The first write gate deliberately refuses non-default helper ancestors. */
static void donor_sample(djtt_pose_context *call,uint32_t model,uint32_t pose)
{
    static const unsigned helpers[]={2,5,9,15,36,59,84,87,91};
    static const unsigned components[]={0,1,2,4,5,6,7,8,9,10};
    if (!donor_enabled() || !call->forced || playback.stage!=2 || !playback.cache) return;
    uint32_t checked;
    if (!playback_profile(call->context,&checked) || checked!=model || model!=playback.model
        || pose!=call->pose || !span(pose,94*48)) goto abort_sample;
    uint32_t d0=word(word(model+0x1E4)+12),d1=word(word(model+0x1E8)+12);
    float time=number(MEM32(model+0x200)),duration=number(MEM32(model+0x204));
    if (!((d0==playback.td && d1==playback.sd)||(d1==playback.td && d0==playback.sd))
        || !isfinite(time) || time<0 || time>146 || duration!=146) goto abort_sample;
    uint32_t skeleton=MEM32(model+0x144);
    for (unsigned j=0;j<9;++j)
        for (unsigned k=0;k<10;++k) {
            unsigned offset=components[k]*4,slot=helpers[j];
            if (MEM32(pose+slot*48+offset)!=MEM32(skeleton+16+slot*112+offset)) {
                ++playback.helper_skips;
                fprintf(stderr,"[DJTT-DONOR-SKIP] step=%lld helper=%u component=%u\n",call->step,slot,components[k]);
                return;
            }
        }
    float candidate[94][12];
    uint32_t before[94][12];
    unsigned char selected[94][12]={{0}};
    for (unsigned j=0;j<94;++j)
        for (unsigned k=0;k<12;++k) before[j][k]=MEM32(pose+j*48+k*4);
    memcpy(candidate,before,sizeof candidate);
    float cache_time=time>145?145:time;
    if (!djtt_pose_cache_sample(playback.cache,146,cache_time,candidate)) goto abort_sample;
    for (unsigned j=0;j<27;++j)
        for (unsigned k=0;k<10;++k) selected[djtt_pose_slots[j]][components[k]]=1;
    unsigned changed=0;
    for (unsigned j=0;j<94;++j)
        for (unsigned k=0;k<12;++k) {
            uint32_t value;memcpy(&value,&candidate[j][k],4);
            if (!selected[j][k] && value!=before[j][k]) goto abort_sample;
            changed+=value!=before[j][k];
        }
    for (unsigned j=0;j<27;++j)
        for (unsigned k=0;k<10;++k) {
            unsigned slot=djtt_pose_slots[j],component=components[k];
            uint32_t value;memcpy(&value,&candidate[slot][component],4);
            MEM32(pose+slot*48+component*4)=value;
        }
    unsigned preserved=1;
    for (unsigned j=0;j<94;++j)
        for (unsigned k=0;k<12;++k)
            if (!selected[j][k] && MEM32(pose+j*48+k*4)!=before[j][k]) preserved=0;
    call->donor_written=1;
    for (unsigned k=0;k<3;++k) call->donor_root[k]=MEM32(pose+32+k*4);
    ++playback.writes;
    fprintf(stderr,"[DJTT-DONOR] step=%lld time=%g cache_time=%g changed=%u preserved=%u\n",
            call->step,time,cache_time,changed,preserved);
    if (!preserved) goto abort_sample;
    return;
abort_sample:
    playback.stage=3;
    fprintf(stderr,"[DJTT-DONOR-ABORT] sample identity, range or preservation guard\n");
}

/* Read the loaded secondary ID table. A numeric motion ID is not the bank's
 * clip ordinal or base-count plus that ordinal. Never install a guessed ID. */
static void trace_target(uint32_t secondary)
{
    uint32_t count, ids, bodies, wrappers;
    if (!span(secondary, 0x30)) return;
    count=MEM32(secondary+0x2C); ids=MEM32(secondary+0x14);
    bodies=MEM32(secondary+0x18); wrappers=MEM32(secondary+0x28);
    if (count>4096 || !span(ids,count*24) || !span(bodies,count*16) || !span(wrappers,count*12)) return;
    for (uint32_t i=0; i<count; ++i) {
        uint32_t bank=word(wrappers+i*12+4), t=word(bodies+i*16+4), s=word(bodies+i*16+8), td, sd;
        char tn[64], sn[64];
        if (bank_entry(bank,t,tn,&td) && bank_entry(bank,s,sn,&sd)
            && target_pair(tn,sn))
            fprintf(stderr,"[DJTT-TARGET] mode=0 index=%u row=%u bank=%08X t=%u s=%u descriptors=%08X,%08X names=%s,%s\n",
                    MEM32(ids+i*24),i,bank,t,s,td,sd,tn,sn);
    }
}

/* Mode 1 uses four 0x2C-byte style-bank records, addressed by index/1000;
 * index%1000 selects its 16-byte body row (A0830, 9FFA0, 9FFF0). */
static void trace_style_target(uint32_t styles)
{
    if (!span(styles,4*0x2C)) return;
    for (uint32_t group=0; group<4; ++group) {
        uint32_t entry=styles+group*0x2C, count=MEM32(entry+4), bodies=MEM32(entry+0xC), bank=MEM32(entry+0x20);
        if (count>1000 || !span(bodies,count*16)) continue;
        if (count) {
            char first[64]; uint32_t descriptor;
            bank_entry(bank,word(bodies+4),first,&descriptor);
            fprintf(stderr,"[DJTT-BANK] mode=1 group=%u rows=%u bank=%08X first_t=%s descriptor=%08X\n",
                    group,count,bank,first,descriptor);
        }
        for (uint32_t row=0; row<count; ++row) {
            uint32_t t=MEM32(bodies+row*16+4), s=MEM32(bodies+row*16+8), td, sd;
            char tn[64], sn[64];
            if (bank_entry(bank,t,tn,&td) && bank_entry(bank,s,sn,&sd)
                && target_pair(tn,sn))
                fprintf(stderr,"[DJTT-TARGET] mode=1 index=%u group=%u row=%u bank=%08X t=%u s=%u descriptors=%08X,%08X names=%s,%s\n",
                        group*1000+row,group,row,bank,t,s,td,sd,tn,sn);
        }
    }
}

/* A separate read-only observer covers all active fighter slots. It does not
 * broaden the Blaze identity/cache guards used by playback_profile(). */
static int submission_identity(const djtt_pose_context *call, uint32_t model,
                               uint32_t *slot, uint32_t *fighter, uint32_t *skeleton)
{
    if (!submission_trace_enabled() || MEM32(0x3B8F30)!=1
        || !span(call->context,0xAD20) || !span(model,0x270)) return 0;
    for (*slot=0; *slot<4; ++*slot)
        if (MEM32(0x375120+4 * *slot)==call->context) break;
    if (*slot==4) return 0;
    *fighter=0x3B92E0+*slot*0x12E8;
    if (MEM32(*fighter+0x28)!=*slot) return 0;
    if (model!=((MEM32(call->context+0xABB4)&1) ? MEM32(call->context+0x9D0) : call->context+0x30)) return 0;
    *skeleton=MEM32(model+0x144);
    if (!span(*skeleton,16)) return 0;
    uint32_t count=MEM32(*skeleton+8);
    return count>0 && count<=256 && span(*skeleton,16+count*112);
}

/* Diagnostic paired entry: donor body and heading are resampled to the host's
 * 81-unit timeline. The host owns events, holds/exits, root extraction/blending.
 * This is not DJTT move-timing or damage qualification. */
#ifndef DJTT_PAIR_RIG_A
#define DJTT_PAIR_RIG_A UINT64_C(0x94a87af9b50ed53b)
#define DJTT_PAIR_RIG_B UINT64_C(0xf70647bd10b95f02)
#define DJTT_PAIR_CACHE_A UINT64_C(0x62243fead54698a7)
#define DJTT_PAIR_CACHE_B UINT64_C(0x444870d9687628f8)
#define DJTT_PAIR_HEADING UINT64_C(0x4bd0b2bd2ecd19ea)
#endif
static HOST_TLS struct {
    int stage;
    float *cache[2],heading[82];
    uint32_t context[2],model[2];
    unsigned samples[2],writes[2],directions[2];
    int mount_ready;
    float mount_anchor[3],mount_facing,mount_owner[3],mount_owner_facing;
    unsigned mount_writes[2];
} pair_preview;

static uint64_t pair_hash(const unsigned char *raw,size_t bytes)
{
    uint64_t hash=UINT64_C(0xcbf29ce484222325);
    for (size_t i=0;i<bytes;++i) hash=(hash^raw[i])*UINT64_C(0x100000001b3);
    return hash;
}
static int pair_heading_load(void)
{
    const char *path=getenv("RECOMP_DJTT_PAIR_HEADING");
    if (!path || !*path) return 0;
    FILE *file=fopen(path,"rb");
    if (!file) return 0;
    int ok=fread(pair_preview.heading,1,sizeof pair_preview.heading,file)==sizeof pair_preview.heading
        && fgetc(file)==EOF && !ferror(file);
    fclose(file);
    if (!ok || pair_hash((const unsigned char*)pair_preview.heading,sizeof pair_preview.heading)!=DJTT_PAIR_HEADING) return 0;
    for (unsigned i=0;i<82;++i)
        if (!isfinite(pair_preview.heading[i]) || fabsf(pair_preview.heading[i])>3.142f) return 0;
    return 1;
}
static void pair_abort(const char *reason)
{
    if (pair_preview.stage!=2) fprintf(stderr,"[DJTT-PAIR-ABORT] %s\n",reason);
    pair_preview.stage=2;
    for (unsigned slot=0;slot<2;++slot) {
        djtt_pose_cache_free(pair_preview.cache[slot]);pair_preview.cache[slot]=NULL;
    }
}
static int pair_helpers(uint32_t skeleton,uint32_t pose)
{
    static const unsigned helpers[]={2,5,9,15,36,59,84,87,91};
    static const unsigned components[]={0,1,2,4,5,6,7,8,9,10};
    if (!span(pose,94*48)) return 0;
    for (unsigned j=0;j<9;++j)
        for (unsigned k=0;k<10;++k) {
            unsigned offset=components[k]*4,slot=helpers[j];
            if (MEM32(pose+slot*48+offset)!=MEM32(skeleton+16+slot*112+offset)) return 0;
        }
    return 1;
}
static int pair_rigs(uint32_t contexts[2],uint32_t models[2])
{
    const uint64_t pins[]={DJTT_PAIR_RIG_A,DJTT_PAIR_RIG_B};
    for (unsigned slot=0;slot<2;++slot) {
        uint32_t fighter=0x3B92E0+slot*0x12E8;
        if (MEM32(fighter+0x28)!=slot || MEM32(fighter+0x2C)!=(slot?11:117)
            || (MEM8(fighter+0x937)&1)) return 0;
        contexts[slot]=MEM32(0x375120+4*slot);
        if (!span(contexts[slot],0xAD20)) return 0;
        models[slot]=(MEM32(contexts[slot]+0xABB4)&1)?MEM32(contexts[slot]+0x9D0):contexts[slot]+0x30;
        if (!span(models[slot],0x270)) return 0;
        uint32_t skeleton=MEM32(models[slot]+0x144);
        if (!span(skeleton,16+94*112) || MEM32(skeleton+8)!=94) return 0;
        uint64_t hash=UINT64_C(0xcbf29ce484222325);
        for (unsigned j=0;j<94;++j)
            for (unsigned k=0;k<44;++k) hash=(hash^MEM8(skeleton+16+j*112+k))*UINT64_C(0x100000001b3);
        if (hash!=pins[slot] || !pair_helpers(skeleton,MEM32(models[slot]+0x14C))
            || !pair_helpers(skeleton,MEM32(models[slot]+0x150))) return 0;
    }
    return MEM32(0x3B92E0+2*0x12E8+0x28)==UINT32_MAX && MEM32(0x3B92E0+3*0x12E8+0x28)==UINT32_MAX;
}
static int pair_entry(uint32_t context,unsigned slot,uint32_t *td,uint32_t *sd)
{
    uint32_t style=MEM32(context+0xAC4C);
    if (!span(style,0x2C) || MEM32(style+4)!=174) return 0;
    uint32_t bodies=MEM32(style+0xC),bank=MEM32(style+0x20),row=40+slot;
    if (!span(bodies,174*16)) return 0;
    char tn[64],sn[64],want_t[32],want_s[32];
    snprintf(want_t,sizeof want_t,"N05301_%c_t",'A'+slot);
    snprintf(want_s,sizeof want_s,"N05301_%c_s",'A'+slot);
    return bank_entry(bank,MEM32(bodies+row*16+4),tn,td)
        && bank_entry(bank,MEM32(bodies+row*16+8),sn,sd)
        && !strcmp(tn,want_t) && !strcmp(sn,want_s) && *td && *sd;
}

/* Private pose evidence, taken before the next simulation update. Unlike the
 * sampler hook this observes the previous step's final current/blended buffer.
 * Binary records contain game data: the caller must keep the path private.
 * Only reads guest memory; never overwrites an existing output file. */
void djtt_pair_capture_step(void)
{
    static HOST_TLS FILE *file;
    static HOST_TLS int stopped;
    static HOST_TLS unsigned records;
    static HOST_TLS long long last_step,hold_start;
    const char *path=getenv("RECOMP_DJTT_PAIR_CAPTURE");
    if (stopped || !path || !*path || !pair_enabled() || !pair_preview.stage) return;
    long long step=defjam_test_current_step();
    if (step==last_step) return;
    uint32_t contexts[2],models[2];
    if (pair_preview.stage==2 || step<1 || step>UINT32_MAX || records>=512
        || !pair_rigs(contexts,models)
        || memcmp(contexts,pair_preview.context,sizeof contexts)
        || memcmp(models,pair_preview.model,sizeof models)) goto finish;
    if (MEM32(0x3B92E0+0x30)!=0x21) {
        if (!hold_start) hold_start=step;
        if (step-hold_start>=24) goto finish;
    }
    if (!file) {
        file=fopen(path,"wbx");
        if (!file) { stopped=1;fprintf(stderr,"[DJTT-PAIR-CAPTURE] refused output create\n");return; }
        const uint32_t header[]={0x31504A44,1,94,0xE0,0x300,48,2,0};
        if (fwrite(header,1,sizeof header,file)!=sizeof header) goto finish;
        fprintf(stderr,"[DJTT-PAIR-CAPTURE] begin previous-step final buffers; private payload\n");
    }
    for (unsigned slot=0;slot<2;++slot) {
        uint32_t model=models[slot],fighter=0x3B92E0+slot*0x12E8;
        uint32_t current=MEM32(model+0x14C),incoming=MEM32(model+0x150);
        if (!span(model,0x300) || !span(current,94*48) || !span(incoming,94*48)) goto finish;
        uint32_t header[]={(uint32_t)step,slot,fighter,contexts[slot],model,MEM32(model+0x144),current,incoming};
        unsigned char payload[0xE0+0x300+2*94*48];unsigned cursor=0;
        const uint32_t addresses[]={fighter,model,current,incoming};
        const unsigned lengths[]={0xE0,0x300,94*48,94*48};
        for (unsigned block=0;block<4;++block)
            for (unsigned i=0;i<lengths[block];++i) payload[cursor++]=MEM8(addresses[block]+i);
        if (fwrite(header,1,sizeof header,file)!=sizeof header
            || fwrite(payload,1,sizeof payload,file)!=sizeof payload) goto finish;
        ++records;
    }
    last_step=step;
    return;
finish:
    if (file) {
        int failed=ferror(file);failed|=fclose(file)!=0;file=NULL;
        fprintf(stderr,"[DJTT-PAIR-CAPTURE] end records=%u io_error=%d\n",records,failed);
    }
    stopped=1;
}
/* Explicit diagnostic placement only: the host still owns entry timing and
 * combat. Freeze the recipient's initial base instead of its standing-grapple
 * alignment, then use the independently checked PSP mounted-owner rule. */
static int pair_mount_placement(unsigned slot,float time,int donor)
{
    const char *mode=getenv("RECOMP_DJTT_PAIR_PLACEMENT");
    if (!mode || !*mode) return 1;
    if (strcmp(mode,"mount")) return 0;
    const uint32_t a=0x3B92E0,b=0x3BA5C8;
    if (!pair_preview.mount_ready) {
        if (slot || time!=1) return 0;
        for (unsigned k=0;k<3;++k) pair_preview.mount_anchor[k]=number(MEM32(b+0x44+4*k));
        pair_preview.mount_facing=number(MEM32(b+0x54));
    }
    if (!djtt_mount_place(pair_preview.mount_anchor,pair_preview.mount_facing,
            number(MEM32(a+0x48)),pair_preview.mount_owner,&pair_preview.mount_owner_facing)) return 0;
    if (!pair_preview.mount_ready) {
        fprintf(stderr,"[DJTT-PAIR-MOUNT] anchor=%g,%g,%g facing=%g owner=%g,%g,%g facing=%g write=%d; diagnostic placement only\n",
                pair_preview.mount_anchor[0],pair_preview.mount_anchor[1],pair_preview.mount_anchor[2],pair_preview.mount_facing,
                pair_preview.mount_owner[0],pair_preview.mount_owner[1],pair_preview.mount_owner[2],pair_preview.mount_owner_facing,donor);
        pair_preview.mount_ready=1;
    }
    if (donor) {
        uint32_t actor=slot?b:a;
        const float *position=slot?pair_preview.mount_anchor:pair_preview.mount_owner;
        float facing=slot?pair_preview.mount_facing:pair_preview.mount_owner_facing;
        uint32_t value;
        memcpy(&value,&position[0],4);MEM32(actor+0x44)=value;
        memcpy(&value,&position[2],4);MEM32(actor+0x4C)=value;
        memcpy(&value,&facing,4);MEM32(actor+0x54)=value;
        if (slot) MEM32(actor+0x388)=0;
        ++pair_preview.mount_writes[slot];
    }
    return 1;
}
static void pair_sample(djtt_pose_context *call,uint32_t model,uint32_t pose)
{
    if (!pair_enabled() || pair_preview.stage>=2 || call->mode!=1
        || (call->index!=40 && call->index!=41) || MEM32(0x3B8F30)!=1) return;
    unsigned slot=call->index-40;
    const uint32_t a=0x3B92E0,b=0x3BA5C8;
    if (MEM32(a+0xF54)!=445 || MEM32(a+0x30)!=0x21) return;
    uint32_t contexts[2],models[2],td,sd;
    if (MEM32(a)!=b || MEM32(b)!=a || MEM32(a+0x18)!=b || MEM32(b+0x18)!=0
        || MEM32(b+0x30)!=0x22 || MEM32(a+0xFB4)!=40 || MEM32(a+0xF98)!=0x30005581
        || !pair_rigs(contexts,models) || call->context!=contexts[slot] || model!=models[slot]
        || !span(call->root,12) || !span(pose,94*48) || pose!=call->pose
        || !pair_entry(call->context,slot,&td,&sd)) { pair_abort("pair, rig, helper or bank identity");return; }
    if (pair_preview.stage && (memcmp(contexts,pair_preview.context,sizeof contexts)
        || memcmp(models,pair_preview.model,sizeof models))) { pair_abort("model lifetime changed");return; }
    uint32_t d0=word(word(model+0x1E4)+12),d1=word(word(model+0x1E8)+12);
    float time=number(MEM32(model+0x200));
    if (!isfinite(time) || time<0 || time>81 || floorf(time)!=time || number(MEM32(model+0x204))!=81
        || !((d0==td && d1==sd)||(d0==sd && d1==td))
        || !pair_helpers(MEM32(model+0x144),pose)) { pair_abort("sample time, descriptors or helpers");return; }
    if (!pair_preview.stage) {
        pair_preview.cache[0]=djtt_pose_cache_load(getenv("RECOMP_DJTT_PAIR_CACHE_A"),82,DJTT_PAIR_CACHE_A);
        pair_preview.cache[1]=djtt_pose_cache_load(getenv("RECOMP_DJTT_PAIR_CACHE_B"),82,DJTT_PAIR_CACHE_B);
        if (!pair_preview.cache[0] || !pair_preview.cache[1] || !pair_heading_load()) { pair_abort("private cache rejected");return; }
        memcpy(pair_preview.context,contexts,sizeof contexts);memcpy(pair_preview.model,models,sizeof models);
        pair_preview.stage=1;
        fprintf(stderr,"[DJTT-PAIR-CACHE] host_duration=81 donor_duration=64 integer_samples=82; original host events retained\n");
    }
    static const unsigned components[]={0,1,2,4,5,6,7,8,9,10};
    float candidate[94][12];uint32_t before[94][12];unsigned char selected[94][12]={{0}};
    for (unsigned j=0;j<94;++j) for (unsigned k=0;k<12;++k) before[j][k]=MEM32(pose+j*48+k*4);
    memcpy(candidate,before,sizeof candidate);
    if (!djtt_pose_cache_sample(pair_preview.cache[slot],82,time,candidate)) { pair_abort("cache sample rejected");return; }
    for (unsigned j=0;j<27;++j) for (unsigned k=0;k<10;++k) selected[djtt_pose_slots[j]][components[k]]=1;
    for (unsigned j=0;j<94;++j) for (unsigned k=0;k<12;++k) {
        uint32_t value;memcpy(&value,&candidate[j][k],4);
        if (!selected[j][k] && value!=before[j][k]) { pair_abort("candidate preservation");return; }
    }
    const char *mode=getenv("RECOMP_DJTT_PAIR_PLAYBACK");
    if (!pair_mount_placement(slot,time,!strcmp(mode,"donor"))) { pair_abort("mounted placement contract");return; }
    call->pair_active=1;call->pair_slot=slot;call->step=defjam_test_current_step();
    memcpy(&call->pair_heading,&pair_preview.heading[(unsigned)time],4);
    for (unsigned k=0;k<3;++k) memcpy(&call->pair_root[k],&candidate[0][8+k],4);
    ++pair_preview.samples[slot];
    if (!strcmp(mode,"donor")) {
        for (unsigned j=0;j<27;++j) for (unsigned k=0;k<10;++k) {
            unsigned joint=djtt_pose_slots[j],component=components[k];uint32_t value;
            memcpy(&value,&candidate[joint][component],4);MEM32(pose+joint*48+component*4)=value;
        }
        call->pair_written=1;++pair_preview.writes[slot];
    }
    fprintf(stderr,"[DJTT-PAIR] step=%lld slot=%u host_time=%g donor_time=%g pose=%08X write=%u heading=%g root=%g,%g,%g\n",
            call->step,slot,time,time*(64.0f/81.0f),pose,call->pair_written,number(call->pair_heading),
            number(call->pair_root[0]),number(call->pair_root[1]),number(call->pair_root[2]));
}
static void pair_finish(const djtt_pose_context *call)
{
    if (!pair_enabled() || pair_preview.stage!=1) return;
    if (!call->pair_active) {
        if (MEM32(0x3B92E0+0x30)!=0x21) {
            fprintf(stderr,"[DJTT-PAIR-END] samples=%u,%u writes=%u,%u directions=%u,%u owner_state=%u\n",
                    pair_preview.samples[0],pair_preview.samples[1],pair_preview.writes[0],pair_preview.writes[1],
                    pair_preview.directions[0],pair_preview.directions[1],MEM32(0x3B92E0+0x30));
            if (pair_preview.mount_ready) fprintf(stderr,"[DJTT-PAIR-MOUNT-END] writes=%u,%u\n",
                    pair_preview.mount_writes[0],pair_preview.mount_writes[1]);
            for (unsigned slot=0;slot<2;++slot) { djtt_pose_cache_free(pair_preview.cache[slot]);pair_preview.cache[slot]=NULL; }
            pair_preview.stage=3;
        }
        return;
    }
    if (!call->pair_written) return;
    int root_match=1;
    for (unsigned k=0;k<3;++k) root_match&=MEM32(call->root+4*k)==call->pair_root[k];
    uint32_t pose=call->pose,context=call->context;
    int stripped=number(MEM32(pose+32))==0 && MEM32(pose+36)==call->pair_root[1] && number(MEM32(pose+40))==0;
    int identity=MEM32(pose+64)==0 && MEM32(pose+68)==0 && MEM32(pose+72)==0 && MEM32(pose+76)==0x3f800000;
    if (!root_match || !stripped || !identity || MEM32(context+0xAD1C)!=1
        || MEM32(context+0xAC9C)!=40+call->pair_slot || !isfinite(number(MEM32(context+0xAC98)))
        || fabsf(number(MEM32(context+0xAC98)))>1e-5f) { pair_abort("post-root or original direction contract");return; }
    MEM32(context+0xAC98)=call->pair_heading;++pair_preview.directions[call->pair_slot];
    fprintf(stderr,"[DJTT-PAIR-ROOT] step=%lld slot=%u match=1 stripped=1 q1_identity=1 direction_written=1\n",call->step,call->pair_slot);
}

static void submission_sample(const djtt_pose_context *call, uint32_t model, uint32_t pose)
{
    static HOST_TLS uint32_t seen_context[4], seen_skeleton[4];
    static HOST_TLS unsigned inventories[4];
    uint32_t slot,fighter,skeleton;
    if (!submission_identity(call,model,&slot,&fighter,&skeleton)) return;
    uint32_t count=MEM32(skeleton+8);
    if (count==94 && span(pose,94*48) && call->mode==1 && (call->index==40 || call->index==41)
        && MEM32(0x3B92E0+0xF54)==445 && MEM32(0x3B92E0+0x30)==0x21) {
        static const unsigned helpers[]={2,5,9,15,36,59,84,87,91};
        static const unsigned components[]={0,1,2,4,5,6,7,8,9,10};
        unsigned differences=0,finite=1;float maximum=0;
        uint64_t hash=UINT64_C(0xcbf29ce484222325);
        for (unsigned j=0;j<9;++j)
            for (unsigned k=0;k<10;++k) {
                unsigned component=components[k],joint=helpers[j];
                uint32_t live=MEM32(pose+joint*48+component*4);
                uint32_t rest=MEM32(skeleton+16+joint*112+component*4);
                float a=number(live),b=number(rest),delta=fabsf(a-b);
                differences+=live!=rest;finite&=isfinite(a)&&isfinite(b);
                if (delta>maximum) maximum=delta;
                for (unsigned byte=0;byte<4;++byte)
                    hash=(hash^((live>>(8*byte))&255))*UINT64_C(0x100000001b3);
            }
        fprintf(stderr,"[DJTT-PAIR-HELPERS] step=%lld slot=%u index=%u pose=%08X differences=%u finite=%u max_delta=%.9g fnv=%016llx\n",
                defjam_test_current_step(),slot,call->index,pose,differences,finite,maximum,(unsigned long long)hash);
    }
    if (!span(pose,count*48) || inventories[slot]>=4) return;
    if (seen_context[slot]==call->context && seen_skeleton[slot]==skeleton) return;
    seen_context[slot]=call->context;seen_skeleton[slot]=skeleton;++inventories[slot];
    uint64_t hash=UINT64_C(0xcbf29ce484222325);
    for (unsigned joint=0;joint<count;++joint)
        for (unsigned k=0;k<44;++k)
            hash=(hash^MEM8(skeleton+16+joint*112+k))*UINT64_C(0x100000001b3);
    fprintf(stderr,"[DJTT-RIG] slot=%u core=%u context=%08X model=%08X skeleton=%08X count=%u fnv=%016llx\n",
            slot,MEM32(fighter+0x2C),call->context,model,skeleton,count,(unsigned long long)hash);
    for (unsigned joint=0;joint<count;++joint) {
        uint32_t at=skeleton+16+joint*112;
        char line[256];int used=snprintf(line,sizeof line,"[DJTT-RIG-RECORD] slot=%u joint=%u words=",slot,joint);
        for (unsigned k=0;k<11;++k)
            used+=snprintf(line+used,sizeof line-(size_t)used,"%s%08X",k?",":"",MEM32(at+4*k));
        fprintf(stderr,"%s\n",line);
    }
    fprintf(stderr,"[DJTT-INVENTORY] slot=%u core=%u begin\n",slot,MEM32(fighter+0x2C));
    trace_target(MEM32(call->context+0xAC38));
    trace_style_target(MEM32(call->context+0xAC4C));
    fprintf(stderr,"[DJTT-INVENTORY] slot=%u end\n",slot);
}

void djtt_submission_trace_finish(const djtt_pose_context *call)
{
    static HOST_TLS unsigned lines[4];
    static HOST_TLS uint32_t last_state[4],last_index[4],last_mode[4];
    static HOST_TLS long long last_step[4];
    uint32_t slot,fighter,skeleton,context=call->context;
    if (!submission_trace_enabled() || !span(context,0xAD20)) return;
    uint32_t model=(MEM32(context+0xABB4)&1) ? MEM32(context+0x9D0) : context+0x30;
    if (!submission_identity(call,model,&slot,&fighter,&skeleton)
        || !span(call->root,12) || !span(call->pose,MEM32(skeleton+8)*48) || lines[slot]>=4096) return;
    uint32_t state=MEM32(fighter+0x30);
    long long step=defjam_test_current_step();
    int paired=(state==0x21 || state==0x22 || (state>=0x41 && state<=0x44));
    if (lines[slot] && last_state[slot]==state && last_index[slot]==call->index
        && last_mode[slot]==call->mode && step-last_step[slot]<(paired?1:60)) return;
    last_state[slot]=state;last_index[slot]=call->index;last_mode[slot]=call->mode;last_step[slot]=step;++lines[slot];
    uint32_t selected_mode=MEM32(context+0xAD1C);
    static const uint32_t direction_offsets[]={0xAC1C,0xAC98,0xAD08};
    float direction=selected_mode<3 ? number(MEM32(context+direction_offsets[selected_mode])) : 0;
    fprintf(stderr,"[DJTT-SUBMISSION] step=%lld slot=%u core=%u state=%u substate=%u state_time=%g"
            " mode=%u index=%u input=%g body_time=%g body_duration=%g pose=%08X current=%08X incoming=%08X"
            " position=%g,%g,%g facing=%g heading=%g direction_radians=%g root=%g,%g,%g waza=%u selector=%u flags=%08X"
            " waza_ordinal=%u held=%08X pressed=%08X action=%08X grapple_flags=%04X cpu=%u partner=%08X owner=%08X\n",
            step,slot,MEM32(fighter+0x2C),state,MEM32(fighter+0x34),number(MEM32(fighter+0x38)),
            call->mode,call->index,number(call->time_bits),number(MEM32(model+0x200)),number(MEM32(model+0x204)),
            call->pose,MEM32(model+0x14C),MEM32(model+0x150),number(MEM32(fighter+0x44)),
            number(MEM32(fighter+0x48)),number(MEM32(fighter+0x4C)),number(MEM32(fighter+0x54)),
            number(MEM32(fighter+0xD4)),direction,number(MEM32(call->root)),number(MEM32(call->root+4)),
            number(MEM32(call->root+8)),MEM32(fighter+0xF6C),MEM32(fighter+0xFB4),MEM32(fighter+0xF98),
            MEM32(fighter+0xF54),MEM32(fighter+0x9E0),MEM32(fighter+0x9F0),MEM32(fighter+0x450),
            (unsigned)MEM8(fighter+0x91A)|((unsigned)MEM8(fighter+0x91B)<<8),MEM8(fighter+0x937)&1u,
            MEM32(fighter),MEM32(fighter+0x18));
}

void djtt_pose_trace_sample(djtt_pose_context *call, uint32_t model, uint32_t pose)
{
    submission_sample(call,model,pose);
    pair_sample(call,model,pose);
    donor_sample(call,model,pose);
    static HOST_TLS unsigned samples, lines;
    static HOST_TLS uint32_t last_index = UINT32_MAX, last_mode = UINT32_MAX;
    static HOST_TLS uint32_t last_context;
    uint32_t context = call->context, skeleton, body0, body1, secondary;
    if (lines >= 512 || !span(context, 0xAD20) || context != MEM32(0x375120)
        /* Live character index 4 is Blaze; menu fighter.xml ID is 56. */
        || MEM32(0x3B9308) != 0 || MEM32(0x3B930C) != 4 || !span(model, 0x270)) return;
    if (model != ((MEM32(context+0xABB4)&1) ? MEM32(context+0x9D0) : context+0x30)) return;
    skeleton = MEM32(model+0x144);
    if (!span(skeleton, 16) || MEM32(skeleton+8) != 94 || !span(pose, 94*48)) return;
    ++samples;
    if (call->index == last_index && call->mode == last_mode && samples % 60) return;
    last_index = call->index; last_mode = call->mode; ++lines;
    body0 = MEM32(model+0x1E4); body1 = MEM32(model+0x1E8);
    secondary = MEM32(context+0xAC38);
    if (context != last_context && MEM32(0x3B8F30)==1) {
        last_context=context; trace_target(secondary); trace_style_target(MEM32(context+0xAC4C));
    }
    fprintf(stderr, "[DJTT-POSE] context=%08X model=%08X skeleton=%08X mode=%u index=%u selected=%u"
            " input=%g time=%g duration=%g pose=%08X current=%08X incoming=%08X"
            " runtime=%08X,%08X descriptor=%08X,%08X secondary=%08X base_count=%u"
            " root=%g,%g,%g\n",
            context,model,skeleton,call->mode,call->index,
            call->mode==0 ? MEM32(context+0xAC20) : call->mode==1 ? MEM32(context+0xAC9C) : UINT32_MAX,
            number(call->time_bits),number(MEM32(model+0x200)),number(MEM32(model+0x204)),
            pose,MEM32(model+0x14C),MEM32(model+0x150),body0,body1,
            word(body0+0xC),word(body1+0xC),secondary,MEM32(context+0xAC30),
            number(MEM32(pose+0x20)),number(MEM32(pose+0x24)),number(MEM32(pose+0x28)));
    trace_helpers(samples,skeleton,pose);
}
