#ifndef DJTT_NATIVE_ENTRY_H
#define DJTT_NATIVE_ENTRY_H
/* Native menu requests only. This interface never writes profile, source story,
 * combat, rewards or saves. Unknown custom calls are consumed and refused. */
int djtt_native_entry_command(const char *text);
void djtt_native_entry_return(void);
void djtt_native_entry_note_call(const char *text);
#endif
