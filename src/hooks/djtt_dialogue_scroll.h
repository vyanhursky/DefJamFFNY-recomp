#ifndef DJTT_DIALOGUE_SCROLL_H
#define DJTT_DIALOGUE_SCROLL_H
#include <stddef.h>
// Original dialogue has five line nodes. The last window gates Continue;
// Down/Up move one authored line. This policy cannot advance a campaign.
static inline int djtt_dialogue_lines(const char *body)
{
    int lines=0,width=0;
    if(!body||!*body)return 0;
    for(const char *p=body;*p;++p) {
        if(*p=='\n') { if(width>39)return 0;++lines;width=0; }
        else if(++width>39)return 0;
    }
    if(width)++lines;
    return lines>0&&lines<=8?lines:0;
}
static inline int djtt_dialogue_maximum(int lines) { return lines>5?lines-5:0; }
static inline int djtt_dialogue_step(int offset,int lines,int direction)
{
    int maximum=djtt_dialogue_maximum(lines),next=offset+direction;
    return next<0?0:next>maximum?maximum:next;
}
static inline void djtt_dialogue_window(const char *body,int offset,char out[202])
{
    while(offset>0&&*body)if(*body++=='\n')--offset;
    int lines=0;size_t used=0;
    while(*body&&lines<5&&used<201) {
        char c=*body++;out[used++]=c;if(c=='\n')++lines;
    }
    out[used]=0;
}
#endif
