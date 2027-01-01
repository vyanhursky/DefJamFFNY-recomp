#ifndef DJTT_NATIVE_SESSION_DATA_H
#define DJTT_NATIVE_SESSION_DATA_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
#define DJTT_SESSION_MANIFEST_LIMIT 2048
#define DJTT_SESSION_PROFILES 4
typedef struct DjttSessionCharacter {
 unsigned index;
 char name[9],folder[13],profile_hash[65],commit[65],token[65],capsule_hash[65];
} DjttSessionCharacter;
typedef struct DjttSessionManifest {
 char bank[17],nonce[65];unsigned serial,count;
 DjttSessionCharacter characters[DJTT_SESSION_PROFILES];
} DjttSessionManifest;
typedef struct DjttSessionSaveAck {
 char bank[17],nonce[65],request_hash[65],commit[65],profile_hash[65],token[65];unsigned serial;
} DjttSessionSaveAck;
int djtt_session_save_ack_parse(const char *data,size_t size,DjttSessionSaveAck *out);
int djtt_session_manifest_parse(const char *data,size_t size,DjttSessionManifest *out);
int djtt_session_manifest_matches(const DjttSessionManifest *value,const char *bank,unsigned serial,const char *nonce);
const DjttSessionCharacter *djtt_session_character(const DjttSessionManifest *value,unsigned index);
int djtt_session_folder(const char *name,char out[13]);
int djtt_session_nonce(const char *process_nonce,unsigned serial,char out[65]);
int djtt_session_profile_matches(const DjttSessionCharacter *value,const unsigned char *raw,size_t size);
#ifdef __cplusplus
}
#endif
#endif
