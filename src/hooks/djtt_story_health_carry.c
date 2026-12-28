/* Bounded donor starting-health initialization for the offered Bless fixture.
 * Initializes current/recoverable health and cached ratio together. No result,
 * maximum capacity, limb, style, control, profile or AI writes. */
#include "host.h"
#include "recomp/gen/recomp_types.h"
#include "djtt_story_health_carry.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define PLAYER 0x003B92E0u
#define OPPONENT (PLAYER+0x12E8u)
#define CAPACITY_BITS 0x43300000u /* 176, shared by this native/donor fixture. */
#define LIMB_BITS 0x42480000u     /* All five limbs are uniformly 50. */

static struct {
    int loaded, enabled, finished;
    unsigned sequence, match, player, opponent, capacity, current, limb;
    char checkpoint[65];
} request;

static void refuse(const char *reason)
{
    request.finished=1;
    fprintf(stderr,"[DJTT-HEALTH-CARRY-REFUSE] %s\n",reason);
}

static void load_request(void)
{
    const char *path=getenv("RECOMP_DJTT_HEALTH_CARRY_FILE");
    const char *observe=getenv("RECOMP_TEST_OBSERVATIONS");
    char data[384],magic[16],extra[2];
    FILE *file;
    size_t count;
    float current;
    request.loaded=1;
    if (!path || !*path || !observe || strcmp(observe,"1")) return;
    file=fopen(path,"rb");
    if (!file) {refuse("cannot read initialization record");return;}
    count=fread(data,1,sizeof(data)-1,file);
    if (ferror(file) || (count==sizeof(data)-1 && fgetc(file)!=EOF)) {
        fclose(file);refuse("initialization record exceeds bounded format");return;
    }
    fclose(file);data[count]=0;
    if (sscanf(data,"%15s %u %u %u %u %x %x %x %64s %1s",magic,
        &request.sequence,&request.match,&request.player,&request.opponent,
        &request.capacity,&request.current,&request.limb,request.checkpoint,extra)!=9
        || strcmp(magic,"DJHC2") || request.sequence!=1170 || request.match!=1
        || request.player!=97 || request.opponent!=38 || request.capacity!=CAPACITY_BITS
        || request.limb!=LIMB_BITS || strlen(request.checkpoint)!=64) {
        refuse("unsupported initialization identity or shape");return;
    }
    for (unsigned i=0;i<64;++i) {
        char ch=request.checkpoint[i];
        if (!((ch>='0'&&ch<='9')||(ch>='a'&&ch<='f'))) {
            refuse("invalid checkpoint digest");return;
        }
    }
    memcpy(&current,&request.current,4);
    if (!isfinite(current) || current<=0 || current>176.0f) {
        refuse("unsupported donor starting health");return;
    }
    request.enabled=1;
}

void djtt_story_health_carry(uint32_t match, uint64_t step)
{
    unsigned state;
    float current,ratio;
    uint32_t ratio_bits;
    if (!request.loaded) load_request();
    if (!request.enabled || request.finished || match!=request.match) return;
    if (step>600) {refuse("initialization opportunity expired");return;}
    /* The original actor initializer must finish first. Apply only while
     * combat is active and the original native player is still at full health. */
    state=MEM32(PLAYER+0x30);
    if (MEM32(0x003B8F30u)!=1 || state==0) return;
    if (MEM32(0x003B9054u)!=2 || state<1 || state>3 || MEM32(0x003B9084u)!=5
        || MEM32(PLAYER+0x28)!=0 || MEM32(OPPONENT+0x28)!=1
        || MEM32(PLAYER+0x2C)!=request.player || MEM32(OPPONENT+0x2C)!=request.opponent
        || (MEM8(PLAYER+0x937)&1) || !(MEM8(OPPONENT+0x937)&1)
        || MEM32(PLAYER+0x354)!=request.capacity || MEM32(PLAYER+0x350)!=request.capacity
        || MEM32(PLAYER+0x358)!=request.capacity || MEM32(PLAYER+0x35C)!=0x3F800000u
        || MEM32(PLAYER+0x360)!=request.capacity) {
        refuse("native initialization differs from retained CAP/Bless fixture");return;
    }
    for (unsigned i=0;i<5;++i) {
        if (MEM32(PLAYER+0x820+4*i)!=request.limb) {
            refuse("nonuniform native limbs require another conversion");return;
        }
    }
    /* Original 1A4F30..1A4FA9 sets current and recoverable health together,
     * caches current/maximum and retains maximum as the initial minimum.
     * Do not call the damage service: that would invent damage statistics. */
    memcpy(&current,&request.current,4);ratio=current/176.0f;
    memcpy(&ratio_bits,&ratio,4);
    MEM32(PLAYER+0x350)=request.current;
    MEM32(PLAYER+0x358)=request.current;
    MEM32(PLAYER+0x35C)=ratio_bits;
    request.finished=1;
    fprintf(stderr,"[DJTT-HEALTH-CARRY2] sequence=%u match=%u step=%llu actor=%08X before=%08X after=%08X capacity=%08X recoverable=%08X ratio=%08X limbs=%08X checkpoint=%s\n",
        request.sequence,match,(unsigned long long)step,PLAYER,request.capacity,
        request.current,request.capacity,request.current,ratio_bits,request.limb,request.checkpoint);
}
