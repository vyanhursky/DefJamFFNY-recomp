#ifndef DJTT_NATIVE_NEW_GAME_H
#define DJTT_NATIVE_NEW_GAME_H
#include <stdint.h>
struct DjttNativeNewHub;
int djtt_native_new_game_context_matches(const struct DjttNativeNewHub *request,uint32_t users);
int djtt_native_new_game_retire_expected(unsigned serial,const char *nonce);
int djtt_native_new_game_retired(unsigned serial,const char *nonce);
int djtt_native_new_game_can_release(unsigned serial,const char *nonce);
int djtt_native_new_game_release(unsigned serial,const char *nonce);
int djtt_native_new_game_enabled(void);
int djtt_native_new_game_initial_crib(unsigned serial,const char *nonce);
int djtt_native_new_game_begin(unsigned serial);
int djtt_native_new_game_begin_profile(unsigned serial);
void djtt_native_new_game_note(const char *text);
void djtt_native_new_game_tick(void);
int djtt_native_new_game_reply(void);
int djtt_native_new_game_profile_choice(int create);
int djtt_native_new_game_command(const char *text);
void djtt_native_new_game_flow(uint32_t code,uint32_t self,uint32_t stack);
#endif
