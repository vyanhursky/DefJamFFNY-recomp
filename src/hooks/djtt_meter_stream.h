#ifndef DEFJAM_DJTT_METER_STREAM_H
#define DEFJAM_DJTT_METER_STREAM_H
#include <stdint.h>
/* Private read-only evidence. Output contains game bytes, never distribute it. */
#define DJTT_METER_WORDS ((2*0x12E8+4*0x130+104)/4)
typedef struct DjttMeterObservation {
    uint32_t header[32];
    uint32_t before[DJTT_METER_WORDS];
    uint32_t parent;
} DjttMeterObservation;
void djtt_meter_stream_start(unsigned match);
void djtt_meter_stream_finish(void);
int djtt_meter_stream_begin(DjttMeterObservation *observation,uint32_t kind,
    uint32_t caller,const uint32_t arguments[6]);
void djtt_meter_stream_end(DjttMeterObservation *observation,uint32_t result);
#endif
