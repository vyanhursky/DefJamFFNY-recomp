#ifndef DJTT_NATIVE_BANK_PROBE_H
#define DJTT_NATIVE_BANK_PROBE_H
/* Private storage experiment only; not source campaign admission. */
void djtt_native_bank_probe_note(const char *text);
int djtt_native_bank_probe_enabled(void);
int djtt_native_bank_probe_select(int bank);
int djtt_native_bank_probe_select_fresh(void);
int djtt_native_bank_select_continue(void);
int djtt_native_bank_profile_active(void);
/* The stock pair must be restored even if a campaign link has drifted. */
int djtt_native_bank_restore_required(void);
int djtt_native_bank_continue_idle(void);
int djtt_native_bank_cancel_continue(void);
#endif
