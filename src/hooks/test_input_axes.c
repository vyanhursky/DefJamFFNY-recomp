/* Optional simulation-step left-stick input; never writes fighter state. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "recomp/gen/recomp_types.h"
#include "test_input_axes.h"
#define ACTORS 0x3B92E0u
#define STRIDE 0x12E8u
#define PAD_TABLE 0x3B8F48u
#define MAX_SPANS 4096
typedef struct {long long first,last;uint32_t x,y;unsigned slot;} AxisSpan;
static AxisSpan spans[MAX_SPANS];
static int loaded,count;
static unsigned slots;
static uint32_t previous_buttons[4],released_buttons[4];
static long long release_step[4];
static void load(void)
{
    loaded=1;
    const char *path=getenv("RECOMP_TEST_INPUT_AXES");
    if(!path || !*path)return;
    FILE *f=fopen(path,"rb");
    if(!f) {fprintf(stderr,"[TEST-AXES] refused input open\n");return;}
    char line[192];long long ends[4]={0};int bad=0;
    if(fseek(f,0,SEEK_END) || ftell(f)<0 || ftell(f)>1024*1024 || fseek(f,0,SEEK_SET))bad=1;
    while(!bad && fgets(line,sizeof line,f)) {
        if(!strchr(line,'\n') && !feof(f)) {bad=1;break;}
        char *comment=strchr(line,'#');if(comment)*comment=0;
        if(strspn(line," \r\n\t")==strlen(line))continue;
        int slot;long long first,last;float x,y;char extra;
        if(count>=MAX_SPANS || sscanf(line,"%d %lld %lld %f %f %c",&slot,&first,&last,&x,&y,&extra)!=5 ||
           slot<0 || slot>=4 || first<1 || last<first || last>20000 || first<=ends[slot] ||
           !isfinite(x) || !isfinite(y) || x< -1 || x>1 || y< -1 || y>1) {bad=1;break;}
        AxisSpan *span=spans+count++;span->first=first;span->last=last;span->slot=(unsigned)slot;
        memcpy(&span->x,&x,4);memcpy(&span->y,&y,4);ends[slot]=last;slots|=1u<<slot;
    }
    if(ferror(f))bad=1;
    if(fclose(f))bad=1;
    if(bad || !count) {count=0;slots=0;fprintf(stderr,"[TEST-AXES] refused malformed/overlapping/unbounded input\n");return;}
    fprintf(stderr,"[TEST-AXES] loaded spans=%d slots=%u; pad axes only\n",count,slots);
}
void defjam_test_input_axes(uint32_t actor,long long step,int in_match)
{
    if(!in_match || step<1 || actor<ACTORS || actor>=ACTORS+4*STRIDE || (actor-ACTORS)%STRIDE)return;
    if(!loaded)load();
    unsigned slot=(actor-ACTORS)/STRIDE;
    if(!(slots&(1u<<slot)) || MEM32(actor+0x28)!=slot)return;
    uint32_t x=0,y=0;
    for(int i=0;i<count;++i)if(spans[i].slot==slot && step>=spans[i].first && step<=spans[i].last) {
        x=spans[i].x;y=spans[i].y;break;
    }
    MEM32(PAD_TABLE+slot*0x20+8)=x;MEM32(PAD_TABLE+slot*0x20+12)=y;
}
void defjam_test_input_releases(unsigned slot,uint32_t buttons,long long step)
{
    static int enabled=-1;
    if(enabled<0) {
        const char *value=getenv("RECOMP_TEST_INPUT_RELEASES");enabled=value && !strcmp(value,"1");
        if(enabled)fprintf(stderr,"[TEST-INPUT] scripted release edges enabled\n");
    }
    if(!enabled || slot>=4 || step<1)return;
    if(release_step[slot]!=step) {
        if(step<release_step[slot])previous_buttons[slot]=0;
        released_buttons[slot]=previous_buttons[slot]&~buttons;
        previous_buttons[slot]=buttons;release_step[slot]=step;
    }
    MEM32(PAD_TABLE+slot*0x20+4)=released_buttons[slot];
}
void defjam_test_input_releases_reset(void)
{
    memset(previous_buttons,0,sizeof previous_buttons);
    memset(released_buttons,0,sizeof released_buttons);
    memset(release_step,0,sizeof release_step);
}
