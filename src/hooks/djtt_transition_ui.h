#ifndef DJTT_TRANSITION_UI_H
#define DJTT_TRANSITION_UI_H
#include <stdint.h>
/* Presentation only. No guest state, input, result, acknowledgement or timer
 * completion is produced. Ready must follow a previously observed pending. */
typedef struct DjttTransitionView { unsigned serial,phase;uint64_t ready_at; } DjttTransitionView;
static inline float djtt_transition_alpha(DjttTransitionView *v,unsigned state,uint64_t now)
{
 if(!v)return 0;
 if(!state||state>200){v->serial=v->phase=0;v->ready_at=0;return 0;}
 unsigned serial=state>100?state-100:state;
 if(serial<2||serial>100){v->serial=v->phase=0;return 0;}
 if(state<=100){
  if(v->phase!=1||v->serial!=serial){v->serial=serial;v->phase=1;v->ready_at=0;}
  return 1;
 }
 if(v->serial!=serial||!v->phase)return 0;
 if(v->phase==1){v->phase=2;v->ready_at=now;}
 if(v->phase!=2)return 0;
 if(now<v->ready_at||now-v->ready_at>=250){v->phase=3;return 0;}
 return 1.0f-(float)(now-v->ready_at)/250.0f;
}
#endif
