#ifndef DJTT_PHONE_EVENTS_H
#define DJTT_PHONE_EVENTS_H
#include "djtt_native_session.h"

/* Host-only facts. No effect on the underlying guest dispatch. */
int djtt_phone_event(const DjttNativeSessionContext *owner, const char *token,
                     const char *kind, unsigned a, unsigned b, const char *hash);
/* Sequence and digest of the complete stream emitted by this process. */
int djtt_phone_boundary(unsigned *sequence, char digest[65]);
int djtt_native_session_phone_owner(DjttNativeSessionContext *owner);
#endif
