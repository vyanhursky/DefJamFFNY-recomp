#ifndef DJTT_NATIVE_HUB_H
#define DJTT_NATIVE_HUB_H
#include <stddef.h>
#include <stdint.h>
#include "djtt_native_session_data.h"
#define DJTT_NATIVE_HUB_MESSAGES 171
#define DJTT_NATIVE_HUB_BODY 1200
#define DJTT_NATIVE_HUB_LIMIT 262144
/* Read-only research capsule: no guest pointers, scripts or combat results. */
typedef struct DjttNativeMessage { unsigned id,flag;char portrait[65],from[65],subject[129],body[DJTT_NATIVE_HUB_BODY]; } DjttNativeMessage;
typedef struct DjttNativeVenue { unsigned source_id,fe_id;char description[257]; } DjttNativeVenue;
typedef struct DjttNativeHub { char token[65],archive_hash[65];unsigned profile,count;DjttNativeMessage messages[DJTT_NATIVE_HUB_MESSAGES];unsigned version,venue_count;DjttNativeVenue venues[34]; } DjttNativeHub;
typedef struct DjttNativeRequiredMatch {
 char bank[17],nonce[65],token[65];
 unsigned menu,profile,source,pin,event;
} DjttNativeRequiredMatch;
int djtt_native_required_match_parse(const char *data,size_t size,DjttNativeRequiredMatch *out);
typedef struct DjttNativeLaunch { char token[65];unsigned venue,serial;char checkpoint[65],plan_hash[65];unsigned version; } DjttNativeLaunch;
int djtt_native_launch_parse(const char *data,size_t size,DjttNativeLaunch *out);
typedef struct DjttNativeReturn { char token[65];unsigned serial;char plan_hash[65],result_hash[65],summary_hash[65],capsule_hash[65];unsigned version; } DjttNativeReturn;
int djtt_native_return_parse(const char *data,size_t size,DjttNativeReturn *out);
/* Automatic continuation is distinct from a Map launch and a Crib return. */
typedef struct DjttNativeAutomatic { char token[65];unsigned profile,parent,serial;char parent_plan[65],result[65],summary[65],proof[65],receipt[65],checkpoint[65],plan[65]; } DjttNativeAutomatic;
int djtt_native_automatic_parse(const char *data,size_t size,DjttNativeAutomatic *out);
/* V2 names the source-selected family; V1 stays implicitly Jervis70. */
typedef struct DjttNativeAutomaticNext { DjttNativeAutomatic binding;unsigned event; } DjttNativeAutomaticNext;
int djtt_native_automatic_next_parse(const char *data,size_t size,DjttNativeAutomaticNext *out);

/* A pending-fight entry binds only a profile/plan; it is not a hub capsule. */
typedef struct DjttNativeEntry { char token[65];unsigned profile,event;char checkpoint[65],plan[65],proof[65]; } DjttNativeEntry;
int djtt_native_entry_parse(const char *data,size_t size,DjttNativeEntry *out);
int djtt_native_entry75_parse(const char *data,size_t size,DjttNativeEntry *out);
int djtt_native_return_capsule_compatible(const DjttNativeHub *before,const DjttNativeHub *after,unsigned pending,unsigned active,unsigned returned);

typedef struct DjttNativeRefresh { char token[65],next_token[65],capsule_hash[65];unsigned reads; } DjttNativeRefresh;
int djtt_native_refresh_parse(const char *data,size_t size,DjttNativeRefresh *out);
int djtt_native_refresh_matches(const DjttNativeHub *current,const DjttNativeHub *next,const DjttNativeRefresh *request,unsigned observed_reads);
/* Pure cleanup ownership predicate; contains no game-data pointers to dereference. */
typedef struct DjttNativeCleanup {
 uint32_t entry,caller,active,returned,typed,departing,current,destructor;
 uint32_t mode,phase,frontend,human,logical,bm,profile,custom,preserved,direct_finish;
} DjttNativeCleanup;
int djtt_native_cleanup_preserves_staged_battle(const DjttNativeCleanup *value);
int djtt_native_hub_keep_battle_setup(uint32_t entry);
/* A native result may resolve no native profile only for this typed DJTT epoch.
 * This prevents native Battle cash/stat credit; it never copies profile bytes. */
typedef struct DjttNativeProfileResult {
 uint32_t caller,active,isolating,typed,bound,setup,actual,slot;
} DjttNativeProfileResult;
int djtt_native_profile_result_isolated(const DjttNativeProfileResult *value);
int djtt_native_hub_isolate_profile_result(uint32_t setup,uint32_t caller,unsigned slot);

int djtt_native_profile_cache_retained(const DjttNativeCleanup *value,unsigned loaded);
int djtt_native_automatic_cache_retained(const DjttNativeCleanup *value,unsigned loaded,unsigned pending);
uint32_t djtt_native_hub_keep_profile_cache(uint32_t users,uint32_t caller);
/* Capture a validated native physical port before asynchronous setup disposal. */
int djtt_native_hub_note_input(unsigned serial,uint32_t setup);
void djtt_native_hub_tick(void);
int djtt_native_hub_input_is_bound(unsigned serial);
int djtt_native_hub_owned_combat_plan(unsigned serial,const char *hash);
int djtt_native_hub_owned_actions_ready(void);
int djtt_native_hub_required_pending(void);
/* Read-only current owned generation6 result scope, before any return. */
typedef struct DjttNativeOwnedMatch {unsigned match,profile;uint32_t users;char token[65],plan[65];} DjttNativeOwnedMatch;
int djtt_native_hub_owned_match(DjttNativeOwnedMatch *out);
struct DjttNativeSessionContext;
/* Current owned idle/settled Crib, active or specifically saving phase. */
int djtt_native_hub_owned_crib(struct DjttNativeSessionContext*,uint32_t*,char token[65],int saving);
int djtt_native_hub_owned_initial(unsigned menu,const char *nonce,struct DjttNativeSessionContext *out,uint32_t *users,char token[65]);
int djtt_native_hub_physical_apply(unsigned serial,uint32_t setup,const char *admission);
int djtt_native_hub_physical_loaded(unsigned serial,const char *admission);
/* Atomic host presentation state:0off,1..100pending,101..200actor/input ready. */
unsigned djtt_native_transition_state(void);
int djtt_native_hub_parse(const char *data,size_t size,DjttNativeHub *out);
int djtt_native_map_photo_pin(const char *leaf,unsigned version,unsigned *pin);
/* Called on the guest frontend thread only. Default-off and independent of overlays. */
/* Read-only: never loads a capsule or changes native/source admission. */
/* New-character admission is a separate, nonce-bound data-only protocol. */
typedef struct DjttNativeNewHub {
 char bank[17],nonce[65],character_hash[65],token[65],capsule_hash[65];
 unsigned serial,profile;
} DjttNativeNewHub;
int djtt_native_new_hub_parse(const char *data,size_t size,DjttNativeNewHub *out);
int djtt_native_new_hub_matches(const DjttNativeNewHub *request,const char *bank,unsigned serial,unsigned profile,const char *nonce,const char *character_hash);
int djtt_native_hub_source_phone(void);
int djtt_native_hub_named_map(void);
int djtt_native_hub_gym_needs_save(void);
int djtt_native_hub_adopt_autosave(const char*, const char*, const char*);
int djtt_native_hub_admit_continue(const DjttSessionCharacter *row,const char *capsule,size_t size,uint32_t users);
int djtt_native_hub_retire_continue(unsigned serial,const char *nonce);
int djtt_native_hub_release_new_episode(unsigned serial,const char *nonce);
/* Initial no-fight New episode only; an active campaign is never reset here. */
int djtt_native_hub_attach_new_character(const DjttNativeNewHub *request,const char *capsule,size_t size,uint32_t users);
int djtt_native_hub_retire_new_character(unsigned serial,const char *nonce);
void djtt_native_hub_note_call(const char *text);
/* At APT loader entry, select the local Takeover phone or observe a Map photo. */
void djtt_native_hub_apt_load(uint32_t name);
int djtt_native_hub_selected(unsigned *venue,char token[65]);
void (*djtt_native_hub_callback(uint32_t address))(void);
/* Opt-in read-only lifecycle snapshot; called before original guest bodies. */
void djtt_native_hub_appearance_enter(uint32_t code,uint32_t self,uint32_t stack);
int djtt_native_entry75_first_return_compatible(const DjttNativeHub *,const DjttNativeHub *,unsigned,unsigned,unsigned);
#endif
