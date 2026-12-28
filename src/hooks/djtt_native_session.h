#ifndef DJTT_NATIVE_SESSION_H
#define DJTT_NATIVE_SESSION_H
#include "djtt_native_session_data.h"
#include <stdint.h>
struct DjttNativeNewHub;
typedef struct DjttNativeSessionContext {
 unsigned serial,profile;
 char bank[17],nonce[65],name[9];
} DjttNativeSessionContext;
/* Current admitted character only; no save, bank switch or phase change. */
int djtt_native_session_context(unsigned profile,uint32_t users,DjttNativeSessionContext *out);
/* Active owned Source episode only; the configured Original Story is separate. */
int djtt_native_session_save_active(void);
int djtt_native_session_save_pending(unsigned menu,unsigned profile,const char *bank,const char *nonce);
/* Read-only current character after the real native Save callback only. */
int djtt_native_session_save_context(unsigned profile,uint32_t users,DjttNativeSessionContext *out);
int djtt_native_session_adopt_new(const struct DjttNativeNewHub *request,uint32_t users);
void djtt_native_session_new_requested(unsigned serial);
int djtt_native_session_begin_continue(unsigned serial);
int djtt_native_session_choose_continue(unsigned serial,unsigned profile);
void djtt_native_session_cancel_picker(void);
void djtt_native_session_restore_cancelled(void);
int djtt_native_session_prepare_new(unsigned serial);
int djtt_native_session_profile_choice(int create,unsigned index);
int djtt_native_session_blocks(const char *command);
void djtt_native_session_note(const char *command);
void djtt_native_session_tick(void);
int djtt_native_session_profile_expected(const DjttSessionCharacter *row,uint32_t users);
int djtt_native_session_retire_expected(unsigned serial,const char *nonce);
#endif
