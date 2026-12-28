#ifndef DJTT_NARRATION_AUDIO_H
#define DJTT_NARRATION_AUDIO_H
#ifdef __cplusplus
extern "C" {
#endif
/* Off unless observations and narration-audio are explicitly enabled. Main thread lifecycle. */
void djtt_narration_audio_init(void);
int djtt_narration_audio_enabled(void);
void djtt_narration_audio_shutdown(void);
/* Guest-thread settings mirror; no guest memory reads by render/audio threads. */
void djtt_narration_audio_settings(float speech_gain,int inhibited);
/* Latest state only: 1 play, 2 pause, 3 stop. Empty token retires the old page. */
void djtt_narration_audio_request(const char *card,const char *token,const char *expected,int state);
int djtt_narration_audio_playing(const char *token);
/* Worker-confirmed active interval, not device sample position; -1 if unknown. */
double djtt_narration_audio_elapsed(const char *token);
/* Bounded pause barrier for retiring/reloading a live canvas. */
int djtt_narration_audio_pause(const char *card,const char *token,const char *expected);
#ifdef __cplusplus
}
#endif
#endif
