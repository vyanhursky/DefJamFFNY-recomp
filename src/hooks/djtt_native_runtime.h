#ifndef DJTT_NATIVE_RUNTIME_H
#define DJTT_NATIVE_RUNTIME_H
#ifdef __cplusplus
extern "C" {
#endif
/* Optional installed expansion. 0 absent,1 ready,-1 configured but refused.
 * No input hooks or automatic menu/fight choices are installed here. */
int djtt_native_runtime_start(void);
/* Poll on the guest front-end thread. Failure stays latched for this run. */
int djtt_native_runtime_healthy(void);
int djtt_native_runtime_uses_frontend_log(void);
const char *djtt_native_runtime_game_directory(const char *original);
#ifdef __cplusplus
}
#endif
#endif
