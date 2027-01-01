#ifndef DJTT_VENUE_RUNTIME_H
#define DJTT_VENUE_RUNTIME_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum {
    DJTT_VENUE_API_VERSION = 1,
    DJTT_VENUE_NORMAL_ONE_ON_ONE = 1u << 0,
    DJTT_VENUE_INFERNO = 1u << 1
};

typedef struct {
    unsigned version, frontend_id, match_type;
    const char *key;
    const char *manifest_sha256;
} DjttVenueRequest;

typedef struct {
    unsigned frontend_id, match_type, capabilities;
    const char *key;
    const char *scene;
    char manifest_sha256[65];
} DjttVenueBinding;

int djtt_venue_resolve(const DjttVenueRequest *request, DjttVenueBinding *binding);
/* The Campaign caller authenticates the source/plan/epoch admission first. */
int djtt_venue_campaign_arm(const DjttVenueRequest *request, unsigned serial,
                            const char *admission_sha256);
/* Call after original StartGame setup and before the typed setup check. */
int djtt_venue_campaign_apply(unsigned serial, uint32_t game_data);
int djtt_venue_campaign_loaded(unsigned serial);
int djtt_venue_installed_pack_valid(const char *root,const char *manifest_sha256);
int djtt_venue_campaign_arm_installed(unsigned frontend,unsigned serial,const char *plan_hash);
void djtt_venue_campaign_retire(unsigned serial);

#ifdef __cplusplus
}
#endif

#endif
