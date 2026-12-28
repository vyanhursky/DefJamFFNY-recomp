/* Private read-only evidence for one qualified CAP117/O.E. paired hit.
 * DJD1 records contain live game state and must remain outside source control.
 * Phase1 is the dispatcher entry; phase2 is its health-service entry. */
#include "host.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "recomp/gen/recomp_types.h"
#include "djtt_damage_capture.h"
#include "djtt_damage_service.h"

#define ACTORS 0x3B92E0u
#define STRIDE 0x12E8u
#define RECORD_BYTES (64u+32u+2u*STRIDE+104u+128u)

static HOST_TLS FILE *output;
static HOST_TLS unsigned stage;
static HOST_TLS uint32_t source, target, context;
static HOST_TLS long long hit_step;
extern long long defjam_test_current_step(void);

void djtt_damage_capture_current(unsigned phase)
{
    djtt_damage_capture(phase,g_esp,defjam_test_current_step());
}

static int span(uint32_t address, uint32_t size)
{
    return address >= 0x10000u && size <= 0x04000000u && address <= 0x04000000u-size;
}

static int write_record(unsigned phase, uint32_t stack, long long step)
{
    static const uint32_t parameters[] = {0x2F04BC,0x2F04C0,0x2F04C8,0x2C0D54,
        0x2A2C3C,0x2972C4,0x298FB8,0x286D2C,0x29238C,0x2C1060,0x28BFCC,
        0x29F7D4,0x2A857C,0x2F03A8,0x292378,0x289478};
    unsigned count = phase == 1 ? 8 : 4;
    uint32_t header[] = {0x31444A44u,1,RECORD_BYTES,phase,(uint32_t)step,
        (uint32_t)((uint64_t)step>>32),source,target,context,count,MEM32(stack),
        MEM32(source+0x2C),MEM32(target+0x2C),MEM32(0x3B9084),0,0};
    uint32_t args[8] = {0}, values[32];
    unsigned char actors[2*STRIDE], move[104];
    for (unsigned i=0;i<count;++i) args[i]=MEM32(stack+4+4*i);
    for (unsigned i=0;i<STRIDE;++i) { actors[i]=MEM8(source+i);actors[STRIDE+i]=MEM8(target+i); }
    for (unsigned i=0;i<sizeof move;++i) move[i]=MEM8(context+i);
    for (unsigned i=0;i<16;++i) { values[2*i]=parameters[i];values[2*i+1]=MEM32(parameters[i]); }
    int failed = fwrite(header,1,sizeof header,output)!=sizeof header;
    if (!failed) failed = fwrite(args,1,sizeof args,output)!=sizeof args;
    if (!failed) failed = fwrite(actors,1,sizeof actors,output)!=sizeof actors;
    if (!failed) failed = fwrite(move,1,sizeof move,output)!=sizeof move;
    if (!failed) failed = fwrite(values,1,sizeof values,output)!=sizeof values;
    failed |= fflush(output)!=0 || ferror(output)!=0;
    fprintf(stderr,"[DJTT-DAMAGE-CAPTURE] phase=%u step=%lld bytes=%u io_error=%d; private read-only evidence\n",
            phase,step,RECORD_BYTES,failed);
    return !failed;
}

void djtt_damage_capture(unsigned phase, uint32_t stack, long long step)
{
    const char *path=getenv("RECOMP_DJTT_DAMAGE_CAPTURE"),*enabled=getenv("RECOMP_TEST_OBSERVATIONS");
    if (stage==2 || !path || !*path || !enabled || strcmp(enabled,"1") || step<1 || !span(stack,36)) return;
    if (phase==1 && stage==0) {
        uint32_t a=MEM32(stack+4),b=MEM32(stack+8),m=MEM32(stack+16);
        if (a!=ACTORS || b!=ACTORS+STRIDE || MEM32(stack+12)!=0 || m!=b+0xFB8
            || MEM32(0x3B8F30)!=1 || MEM32(a+0x28)!=0 || MEM32(b+0x28)!=1
            || MEM32(a+0x2C)!=117 || MEM32(b+0x2C)!=11
            || MEM32(a+0x30)!=0x21 || MEM32(b+0x30)!=0x22
            || MEM32(a+0xF54)!=445 || MEM32(m+4)!=445 || MEM32(a+0xF98)!=0x30005581
            || MEM32(a+0xFB4)!=40 || MEM32(a)!=b || MEM32(b)!=a
            || MEM32(ACTORS+2*STRIDE+0x28)!=UINT32_MAX || MEM32(ACTORS+3*STRIDE+0x28)!=UINT32_MAX) return;
        source=a;target=b;context=m;hit_step=step;
        output=fopen(path,"wbx");
        if (!output) { stage=2;fprintf(stderr,"[DJTT-DAMAGE-CAPTURE] refused output create\n");return; }
        stage=1;
        if (!write_record(1,stack,step)) { fclose(output);output=NULL;stage=2; }
    } else if (phase==2 && stage==1 && MEM32(stack)==0x1A605Bu && MEM32(stack+4)==target && step==hit_step) {
        write_record(2,stack,step);
        int failed=fclose(output)!=0;output=NULL;stage=2;
        if (failed) fprintf(stderr,"[DJTT-DAMAGE-CAPTURE] close failed\n");
    }
}
