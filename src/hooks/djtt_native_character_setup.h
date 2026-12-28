#ifndef DJTT_NATIVE_CHARACTER_SETUP_H
#define DJTT_NATIVE_CHARACTER_SETUP_H
#include <stdint.h>
int djtt_native_character_style(unsigned menu);
int djtt_native_character_receipt(unsigned serial,const char *token,int menu,int home);
uint32_t djtt_native_character_selected(uint32_t users);
int djtt_native_character_matches(uint32_t users,unsigned menu,unsigned index);
int djtt_native_character_receipt_episode(unsigned serial,const char *token,int menu,int home,const char *nonce,char hash[65]);
#endif
