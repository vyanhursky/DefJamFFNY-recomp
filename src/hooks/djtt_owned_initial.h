#ifndef DJTT_OWNED_INITIAL_H
#define DJTT_OWNED_INITIAL_H
#include <stddef.h>
typedef struct DjttOwnedInitial {char bank[17],nonce[65],token[65];unsigned menu,profile;} DjttOwnedInitial;
typedef struct DjttOwnedInitialAuthorization {char request[65],cache[65],intent[65];} DjttOwnedInitialAuthorization;
typedef struct DjttOwnedInitialCommit {DjttOwnedInitialAuthorization binding;char native[65],commit[65];} DjttOwnedInitialCommit;
int djtt_owned_initial_parse(const char*,size_t,DjttOwnedInitial*);
int djtt_owned_initial_authorization_parse(const char*,size_t,DjttOwnedInitialAuthorization*);
int djtt_owned_initial_commit_parse(const char*,size_t,DjttOwnedInitialCommit*);
/* Default1 preserves old New flow. Opt-in0 waits; -1 refuses;1 verified pair. */
int djtt_owned_initial_step(unsigned menu,const char *nonce);
void djtt_owned_initial_observe(void);
int djtt_owned_initial_ready(unsigned menu,const char *nonce);
#endif
