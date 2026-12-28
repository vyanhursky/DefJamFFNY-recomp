#ifndef DJTT_OWNED_CRIB_SAVE_H
#define DJTT_OWNED_CRIB_SAVE_H
#include <stddef.h>
typedef struct {char bank[17],nonce[65],token[65];unsigned menu,profile,ordinal;} DjttOwnedCribSave;
typedef struct {char request[65],cache[65],intent[65],checkpoint[65];} DjttOwnedCribAuthorization;
typedef struct {DjttOwnedCribAuthorization binding;char native[65],commit[65];} DjttOwnedCribCommit;
int djtt_owned_crib_save_parse(const char*,size_t,DjttOwnedCribSave*);
int djtt_owned_crib_authorization_parse(const char*,size_t,DjttOwnedCribAuthorization*);
int djtt_owned_crib_commit_parse(const char*,size_t,DjttOwnedCribCommit*);
/* APT Save/Yes marker, then a held original Save and optional exit. */
int djtt_owned_crib_save_begin(void);
int djtt_owned_crib_autosave_begin(void);
int djtt_owned_crib_save_command(const char*);
int djtt_owned_crib_save_hold_exit(const char*);
/* Passive witness collection can continue after the worker has exited. */
void djtt_owned_crib_save_observe(void);
void djtt_owned_crib_save_tick(void);
int djtt_owned_crib_save_ready(void);
#endif
