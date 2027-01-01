/* Ordered original combat boundaries. No guest writes, calls or input changes. */
#include "host.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "recomp/gen/recomp_types.h"
#include "djtt_combat_capture.h"
#include "djtt_meter_stream.h"
#include "djtt_campaign_protocol.h"
#define ACTOR 0x3B92E0u
#define STRIDE 0x12E8u
#define COUNTERS 0x3BE160u
#define LIMIT 65536u
static FILE *output;
static int armed,active,failed,used;
static uint32_t sequence,records,unchanged;
static uint32_t owner;
static unsigned campaign_match;
static unsigned payload_bytes=DJTT_COMBAT_BYTES;
static int pair_context;
static int meter_context;
static uint32_t signature,version;
static HOST_TLS uint32_t parent_call;
extern long long defjam_test_current_step(void);
static const char *wanted(void)
{
    const char *path=getenv("RECOMP_DJTT_COMBAT_TRACE"), *dir=getenv("RECOMP_DJTT_COMBAT_TRACE_DIR");
    const char *observe=getenv("RECOMP_TEST_OBSERVATIONS");
    if(dir && *dir)path=dir;
    return path && *path && observe && !strcmp(observe,"1") ? path : NULL;
}
static int per_match(void)
{
    const char *dir=getenv("RECOMP_DJTT_COMBAT_TRACE_DIR");
    return dir && *dir;
}
void djtt_combat_capture_match(unsigned match)
{
    if(!wanted() || !per_match())return;
    if(active || armed || match!=campaign_match+1 || match>(djtt_campaign_v2_enabled()?100u:2u)) {failed=1;return;}
    campaign_match=match;
}
static int readable(uint32_t at,unsigned size) { return at>=0x10000u && at<=0x04000000u-size; }
static void snapshot(unsigned char *bytes,uint32_t descriptor)
{
    for(unsigned i=0;i<STRIDE;++i)bytes[i]=MEM8(ACTOR+i);
    for(unsigned i=0;i<0x60;++i)bytes[STRIDE+i]=descriptor ? MEM8(descriptor+i) : 0;
    for(unsigned i=0;i<4*0x130;++i)bytes[STRIDE+0x60+i]=MEM8(COUNTERS+i);
    if(pair_context)
        for(unsigned i=0;i<STRIDE;++i)bytes[DJTT_COMBAT_BYTES+i]=MEM8(ACTOR+STRIDE+i);
}
static void write_record(uint32_t *header,const unsigned char *bytes)
{
    if(failed)return;
    if(records>=LIMIT || fwrite(header,4,16,output)!=16 ||
       fwrite(bytes,1,payload_bytes,output)!=payload_bytes) {failed=1;return;}
    records++;
}
void djtt_combat_capture_reset(void)
{
    if(!wanted())return;
    if(active || (per_match() ? armed || !campaign_match || campaign_match!=(unsigned)used+1 : used)) {failed=1;return;}
    armed=1;
}
void djtt_combat_capture_tick(void)
{
    if(!armed || active || failed || !wanted())return;
    const char *pair=getenv("RECOMP_DJTT_COMBAT_PAIR_CONTEXT");
    pair_context=pair && !strcmp(pair,"1");
    const char *meter=getenv("RECOMP_DJTT_COMBAT_METER_CONTEXT");
    meter_context=meter && !strcmp(meter,"1");
    if(meter_context && !pair_context) {failed=1;return;}
    version=meter_context ? 3u : pair_context ? 2u : 1u;
    signature=meter_context ? 0x33584344u : pair_context ? 0x32584344u : 0x31584344u;
    payload_bytes=pair_context ? DJTT_COMBAT_PAIR_BYTES : DJTT_COMBAT_BYTES;
    if(pair_context && MEM32(ACTOR+STRIDE+0x28)!=1) {failed=1;return;}
    char path[2048];const char *target=wanted();
    if(per_match()) {
        const char *legacy=getenv("RECOMP_DJTT_COMBAT_TRACE");
        const char *dir=getenv("RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR");
        int n=snprintf(path,sizeof path,"%s/match-%04u-combat.bin",target,campaign_match);
        if((legacy && *legacy) || !dir || strcmp(dir,target) || n<0 || (size_t)n>=sizeof path) {failed=1;return;}
        target=path;
    }
    armed=0;used=per_match() ? (int)campaign_match : 1;output=fopen(target,"wbx");
    if(!output) {failed=1;fprintf(stderr,"[DJTT-COMBAT] refused output create\n");return;}
    active=1;sequence=records=unchanged=0;parent_call=0;owner=GetCurrentThreadId();
    uint32_t header[16]={signature,version,
        0,0,++sequence,0,ACTOR,0,0,0,0,0,payload_bytes,meter_context ? 0x1feu : pair_context ? 0xfeu : 0x7eu,0,0};
    unsigned char bytes[DJTT_COMBAT_PAIR_BYTES];snapshot(bytes,0);write_record(header,bytes);
    djtt_meter_stream_start(campaign_match);
    fprintf(stderr,"[DJTT-COMBAT] started original-boundary trace; P1 only\n");
}
int djtt_combat_capture_begin(DjttCombatObservation *o,uint32_t kind,
    uint32_t actor,uint32_t opponent,uint32_t descriptor,uint32_t caller,uint32_t argument)
{
    if(!active || failed || actor!=ACTOR)return 0;
    if(GetCurrentThreadId()!=owner) {failed=1;return 0;}
    /* Version3 explicitly adds finite positive meter inputs, including calls
     * suppressed by the original active-Blazin branch. Nonpositive decay calls
     * cannot reach the donor crowd updater and remain outside this trace. */
    if(kind==7) {
        if(!meter_context)return 0;
        if((argument&0x7fffffffu)>=0x7f800000u) {failed=1;return 0;}
        if(!argument || argument&0x80000000u)return 0;
    }
    if(MEM32(ACTOR+0x28)!=0 || (descriptor && !readable(descriptor,0x60)) ||
       (opponent && !readable(opponent,STRIDE)) || (pair_context &&
        (MEM32(ACTOR+STRIDE+0x28)!=1 || (opponent && opponent!=ACTOR+STRIDE)))) {failed=1;return 0;}
    long long step=defjam_test_current_step();
    uint32_t header[16]={signature,version,
        kind,0,++sequence,parent_call,actor,opponent,
        descriptor,caller,(uint32_t)step,(uint32_t)((uint64_t)step>>32),payload_bytes,argument,
        opponent ? MEM32(opponent+0x30) : 0,opponent ? MEM16(opponent+0x932) : 0};
    if(kind==3)header[14]=MEM32(0x3494E8u);
    if(kind==7) {header[14]=MEM32(0x3B90A8u);header[15]=MEM32(0x3B9078u);}
    memcpy(o->header,header,sizeof header);o->parent=parent_call;parent_call=header[4];
    snapshot(o->before,descriptor);return 1;
}
void djtt_combat_capture_end(DjttCombatObservation *o,uint32_t result)
{
    if(GetCurrentThreadId()!=owner) {failed=1;return;}
    unsigned char after[DJTT_COMBAT_PAIR_BYTES];snapshot(after,o->header[8]);parent_call=o->parent;
    uint32_t header[16];memcpy(header,o->header,sizeof header);
    /* Native writer has no actor side effects. Omit identical setters only;
     * history/award/adder boundaries and action increments remain explicit. */
    if(header[2]==3 && !memcmp(o->before+STRIDE+0x60,after+STRIDE+0x60,0x130)) {unchanged++;return;}
    write_record(header,o->before);
    header[3]=1;header[5]=o->header[4];header[4]=++sequence;header[13]=result;
    write_record(header,after);
}
void djtt_combat_capture_finish(void)
{
    if(!active)return;
    djtt_meter_stream_finish();
    if(GetCurrentThreadId()!=owner || parent_call)failed=1;
    uint32_t header[16]={signature,version,
        9,1,++sequence,0,ACTOR,0,0,0,0,0,payload_bytes,records,unchanged,0};
    unsigned char bytes[DJTT_COMBAT_PAIR_BYTES];snapshot(bytes,0);
    if(!failed)write_record(header,bytes);
    int error=failed || ferror(output);
    if(fflush(output))error=1;
    if(fclose(output))error=1;
    active=0;output=NULL;
    fprintf(stderr,"[DJTT-COMBAT] finished records=%u unchanged_setters=%u io_error=%d\n",records,unchanged,error);
}
