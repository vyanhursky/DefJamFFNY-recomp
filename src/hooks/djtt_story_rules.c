/* Bounded opening-fight rules experiment. No campaign or result writes. */
#include "host.h"
#include "recomp/gen/recomp_types.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int span(uint32_t p, uint32_t size)
{
    return (p >= 0x10000u && p < 0x08000000u && size <= 0x08000000u-p)
        || (p >= 0x80000000u && p < 0x88000000u && size <= 0x88000000u-p);
}

void djtt_story_opening_rules(uint32_t game, uint32_t gd)
{
    const char *mode=getenv("RECOMP_DJTT_OPENING_RULES");
    const char *observe=getenv("RECOMP_TEST_OBSERVATIONS");
    if (!mode || (strcmp(mode,"normal") && strcmp(mode,"normal-ai"))
        || !observe || strcmp(observe,"1")) return;
    unsigned cpu=!strcmp(mode,"normal-ai");
    /* 1E280 returns gd+C0. 871F0 copies its +A0 (=gd+160) to
     * 3B9084 before combat. StartGame has already loaded the native CAP and
     * Meca and selected Red Hook resources. Do not change the compact venue
     * key, resources, stats, health, result or profile. The separately opt-in
     * normal-ai control starts from that same validated human setup and makes
     * only slot zero CPU-controlled before original actor initialization. */
    if (!span(game,0xCA8) || !span(gd,0x1AD4)
        || MEM32(game+0xCA4)!=24 || MEM32(gd+0x344)!=1
        || MEM32(gd+0xB8)!=0 || MEM32(gd+0xBC)!=0
        || MEM32(gd+0x160)!=7 || MEM32(gd+0x1AD0)!=7
        || MEM8(gd+0x1AAA)!=99 || MEM8(gd+0x1AAF)!=10
        || MEM8(gd+0x1E8)!=1 || MEM8(gd+0x1E9)!=0
        || MEM32(gd+0x168)!=98 || MEM32(gd+0x16C)!=75
        || MEM32(gd+0x178)!=0 || MEM32(gd+0x17C)!=1
        || MEM8(gd+0x1AB4)!=157 || MEM8(gd+0x1AB9)!=157) {
        fprintf(stderr,"[DJTT-OPENING-RULES-REFUSE] requires original Red Hook CAP/Meca normal one-on-one setup\n");
        return;
    }
    MEM32(gd+0x160)=5;
    if(cpu) MEM32(gd+0x178)=1;
    fprintf(stderr,"[DJTT-OPENING-RULES] setup rule 7->5; native Red Hook resources retained; setup words changed=%u player_cpu=%u\n",1+cpu,cpu);
}
