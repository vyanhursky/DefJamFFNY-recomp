/* Exact producer arguments and signed meter returns, with word-delta storage. */
#include "host.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "recomp/gen/recomp_types.h"
#include "djtt_meter_stream.h"
#define ACTOR 0x3B92E0u
#define STRIDE 0x12E8u
#define COUNTERS 0x3BE160u
#define MAGIC 0x31504D44u
#define MAGIC_STATUS 0x32504D44u
#ifndef DJTT_METER_BYTE_LIMIT
#define DJTT_METER_BYTE_LIMIT (128u*1024u*1024u)
#endif
#define BYTE_LIMIT DJTT_METER_BYTE_LIMIT
_Static_assert(BYTE_LIMIT>=128u && BYTE_LIMIT<=128u*1024u*1024u,"meter trace byte limit");
#define RECORD_LIMIT 262144u
static FILE *output;
static int active,failed,used,timed,combo,status;
static uint32_t signature,version;
static uint32_t owner,sequence,records,calls,bytes_written,depth,max_depth;
static uint32_t previous[DJTT_METER_WORDS],encoded[2*DJTT_METER_WORDS];
static HOST_TLS uint32_t parent_call;
extern long long defjam_test_current_step(void);
static int participant(uint32_t pointer) {return pointer==ACTOR || pointer==ACTOR+STRIDE;}
static int readable(uint32_t pointer,unsigned size) {return pointer>=0x10000u && pointer<=0x04000000u-size;}
static void snapshot(uint32_t *words,uint32_t descriptor)
{
    unsigned at=0;
    for(unsigned slot=0;slot<2;++slot)
        for(unsigned i=0;i<STRIDE;i+=4)words[at++]=MEM32(ACTOR+slot*STRIDE+i);
    for(unsigned i=0;i<4*0x130;i+=4)words[at++]=MEM32(COUNTERS+i);
    for(unsigned i=0;i<104;i+=4) {
        uint32_t value=0;
        if(descriptor)for(unsigned byte=0;byte<4;++byte)value|=(uint32_t)MEM8(descriptor+i+byte)<<(8*byte);
        words[at++]=value;
    }
}
static uint32_t descriptor_role(uint32_t pointer)
{
    for(unsigned slot=0;slot<2;++slot) {
        if(pointer==ACTOR+slot*STRIDE+0xF50)return 1+slot*2;
        if(pointer==ACTOR+slot*STRIDE+0xFB8)return 2+slot*2;
    }
    return 0;
}
static void context(uint32_t *header)
{
    header[20]=MEM32(0x3B9078u);header[21]=MEM32(0x3B90A8u);
    header[22]=MEM8(0x3B907Eu);header[23]=MEM32(0x3B9084u);
    header[24]=MEM32(0x3B8F2Cu);header[25]=g_fp_control_word;
}
static void write_record(uint32_t *header,const uint32_t *words)
{
    if(failed)return;
    unsigned changed=0;
    for(unsigned i=0;i<DJTT_METER_WORDS;++i)if(words[i]!=previous[i]) {
        encoded[2*changed]=i;encoded[2*changed+1]=words[i];changed++;
    }
    uint32_t bytes=128+8*changed;header[31]=changed;
    if(records>=(combo ? 2u*RECORD_LIMIT : RECORD_LIMIT) || bytes>BYTE_LIMIT || bytes_written>BYTE_LIMIT-bytes ||
       fwrite(header,4,32,output)!=32 || fwrite(encoded,8,changed,output)!=changed) {failed=1;return;}
    memcpy(previous,words,sizeof previous);records++;bytes_written+=bytes;
}
void djtt_meter_stream_start(unsigned match)
{
    const char *path=getenv("RECOMP_DJTT_METER_TRACE");
    if(!path || !*path)return;
    const char *observe=getenv("RECOMP_TEST_OBSERVATIONS"),*paired=getenv("RECOMP_DJTT_COMBAT_PAIR_CONTEXT");
    if(active || used || match>1 || !observe || strcmp(observe,"1") || !paired || strcmp(paired,"1")) {
        failed=1;fprintf(stderr,"[DJTT-METER] refused capture context\n");return;
    }
    used=1;output=fopen(path,"wbx");
    if(!output) {failed=1;fprintf(stderr,"[DJTT-METER] refused output create\n");return;}
    if(MEM32(ACTOR+0x28)!=0 || MEM32(ACTOR+STRIDE+0x28)!=1) {failed=1;fclose(output);output=NULL;return;}
    active=1;owner=GetCurrentThreadId();sequence=records=calls=bytes_written=depth=max_depth=0;parent_call=0;
    memset(previous,0,sizeof previous);
    const char *timer_mode=getenv("RECOMP_DJTT_METER_TIMED");timed=timer_mode && !strcmp(timer_mode,"1");
    const char *combo_mode=getenv("RECOMP_DJTT_METER_COMBO");combo=combo_mode && !strcmp(combo_mode,"1");
    if(combo && !timed) {failed=1;active=0;fclose(output);output=NULL;fprintf(stderr,"[DJTT-METER] refused combo without timed capture\n");return;}
    const char *status_mode=getenv("RECOMP_DJTT_METER_STATUS");status=status_mode && !strcmp(status_mode,"1");
    if(status && !combo) {failed=1;active=0;fclose(output);output=NULL;fprintf(stderr,"[DJTT-METER] refused status without combo capture\n");return;}
    /* DMP2 is explicit. Old DMP1/FF never claimed the transient-clear hook. */
    signature=status ? MAGIC_STATUS : MAGIC;version=status ? 2u : 1u;
    uint32_t header[32]={signature,version,0,0,++sequence,0,0,0,0,0,0,0,DJTT_METER_WORDS,0,status ? 0x1FFu : combo ? 0xFFu : timed ? 0x7Fu : 0x2Fu};
    uint32_t words[DJTT_METER_WORDS];context(header);snapshot(words,0);write_record(header,words);
    fprintf(stderr,"[DJTT-METER] started producer/signed-update trace; limit=128MiB\n");
}
int djtt_meter_stream_begin(DjttMeterObservation *o,uint32_t kind,uint32_t caller,const uint32_t arguments[6])
{
    if(!active || failed)return 0;
    if(kind>=11 && !combo)return 0;
    if(kind==14 && !status)return 0;
    if(kind>=3 && !timed)return 0;
    if(GetCurrentThreadId()!=owner || (kind<1 || kind==9 || kind>14) || !participant(arguments[0]) ||
       ((kind==1 || kind==10) && ((arguments[1] && !participant(arguments[1])) ||
                    (arguments[2] && !participant(arguments[2]))))) {failed=1;return 0;}
    if(kind==8 && !participant(arguments[1])) {failed=1;return 0;}
    if(kind==12 && !participant(arguments[1])) {failed=1;return 0;}
    if(kind==2 && (arguments[1]&0x7fffffffu)>=0x7f800000u) {failed=1;return 0;}
    uint32_t descriptor=kind==12 ? arguments[2] : (kind==1 || kind==10) ? arguments[3] : arguments[0]+0xF50;
    if(!readable(descriptor,104)) {failed=1;return 0;}
    unsigned count=kind==12 ? 3u : (kind==1 || kind==10) ? 6u : (kind==2 || kind==8) ? 2u : 1u;
    long long step=defjam_test_current_step();
    uint32_t header[32]={signature,version,kind,0,++sequence,parent_call,arguments[0],
        (kind==1 || kind==8 || kind==10 || kind==12) ? arguments[1] : 0,descriptor,caller,(uint32_t)step,(uint32_t)((uint64_t)step>>32),
        DJTT_METER_WORDS,count};
    memcpy(header+14,arguments,count*4);context(header);header[26]=descriptor_role(descriptor);
    /* Before: global pause/step guard. After: original EAX. Coverage bit20
     * distinguishes a captured zero from historical missing information. */
    header[27]=MEM32(0x3B9054u);
    /* Damage has eight stack arguments. Retain the first six verbatim above,
     * plus the actual eighth hit-flags argument in this phase-specific slot.
     * Coverage40 distinguishes it from the earlier partial timed stream. */
    if(kind==10) {
        if(!readable(g_esp,0x24)) {failed=1;return 0;}
        header[28]=MEM32(g_esp+0x20);
    }
    memcpy(o->header,header,sizeof header);o->parent=parent_call;parent_call=header[4];calls++;
    depth++;if(depth>max_depth)max_depth=depth;
    snapshot(o->before,descriptor);return 1;
}
void djtt_meter_stream_end(DjttMeterObservation *o,uint32_t result)
{
    if(GetCurrentThreadId()!=owner || parent_call!=o->header[4] || !depth) {failed=1;return;}
    uint32_t words[DJTT_METER_WORDS],header[32];snapshot(words,o->header[8]);
    parent_call=o->parent;depth--;memcpy(header,o->header,sizeof header);
    write_record(header,o->before);
    header[3]=1;header[5]=o->header[4];header[4]=++sequence;header[27]=result;
    context(header);header[30]=g_fp_top;
    if(g_fp_top>7) {failed=1;return;}
    memcpy(header+28,&g_fp_stack[g_fp_top],8);
    write_record(header,words);
}
void djtt_meter_stream_finish(void)
{
    if(!active)return;
    if(GetCurrentThreadId()!=owner || parent_call || depth)failed=1;
    uint32_t header[32]={signature,version,9,1,++sequence,0,0,0,0,0,0,0,DJTT_METER_WORDS,0,records,calls,0,0,max_depth};
    uint32_t words[DJTT_METER_WORDS];context(header);snapshot(words,0);
    if(!failed)write_record(header,words);
    int error=failed || ferror(output);
    if(fflush(output))error=1;
    if(fclose(output))error=1;
    active=0;output=NULL;
    fprintf(stderr,"[DJTT-METER] finished records=%u calls=%u bytes=%u io_error=%d\n",records,calls,bytes_written,error);
}
