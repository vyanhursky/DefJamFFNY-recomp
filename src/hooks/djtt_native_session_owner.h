#ifndef DJTT_NATIVE_SESSION_OWNER_H
#define DJTT_NATIVE_SESSION_OWNER_H
#include <stdlib.h>
#include <string.h>
/* Configured by the installed game-owned campaign worker. This is independent
 * of test observation/input flags; no presence means original game behavior. */
static inline int djtt_native_session_owned(void)
{
 const char *root=getenv("RECOMP_DJTT_SESSION_ROOT"),*bank=getenv("RECOMP_DJTT_SESSION_BANK"),*nonce=getenv("RECOMP_DJTT_SESSION_NONCE");
 if(!root||!*root||!bank||strlen(bank)!=16||!nonce||strlen(nonce)!=64)return 0;
 for(unsigned i=0;i<64;++i){char c=nonce[i];if(!((c>='0'&&c<='9')||(c>='a'&&c<='f')))return 0;}
 for(unsigned i=0;i<16;++i){char c=bank[i];if(!((c>='0'&&c<='9')||(c>='a'&&c<='f')))return 0;}
 return 1;
}
/* Match transport is enabled only for an explicitly opted-in installed
 * session. QA telemetry and synthetic input keep their own opt-in. */
static inline int djtt_native_session_combat(void)
{
 const char *nonce=getenv("RECOMP_DJTT_SESSION_NONCE");
 const char *combat=getenv("RECOMP_DJTT_SESSION_COMBAT");
 return combat&&djtt_native_session_owned()&&!strcmp(combat,nonce);
}
static inline int djtt_native_session_compound(void)
{
 const char *compound=getenv("RECOMP_DJTT_SESSION_COMPOUND");
 return djtt_native_session_combat()&&compound&&!strcmp(compound,getenv("RECOMP_DJTT_SESSION_NONCE"));
}
/* Authored presentation is available to the installed owned session without
 * enabling the diagnostic/combat observation suite. Legacy QA stays opt-in. */
static inline int djtt_native_source_presentation_enabled(void)
{
 const char *qa=getenv("RECOMP_TEST_OBSERVATIONS");
 return djtt_native_session_owned()||(qa&&!strcmp(qa,"1"));
}
#endif
