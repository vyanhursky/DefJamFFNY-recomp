/* Scoped native registration for a locally built DJTT venue. */
#include "host.h"
#include "djtt_media_hash.h"
#include "djtt_venue_runtime.h"
#include "djtt_native_session_owner.h"
#include "recomp/gen/recomp_types.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define DJTT_RED_HOOK_FE 34u
#define INFERNO_FE 24u
#define NORMAL_ONE_ON_ONE 5u
#define INFERNO_MODE 7u
#define UNMAPPED_VENUE_MODE 11u

extern uint32_t xbox_HeapAlloc(uint32_t size, uint32_t alignment);

static const char scene_name[] = "V2BG_07R";
static const char stock_scene_name[] = "V2BG_07A";
static const char red_hook_key[] = "djtt.red_hook";
static const char inferno_key[] = "djffny.inferno";
static const char pack_header[] = "DJVP2 djtt.red_hook V2BG_07R normal-1v1 34\n";
static const char campaign_header[] = "DJVP3 djtt.red_hook V2BG_07R normal-1v1 34 campaign-direct-map-2\n";
static const char campaign_pair_header[] = "DJVP3 djtt.red_hook V2BG_07R normal-1v1 34 campaign-native-options-1\n";
static const char staten_island_header[] = "DJVP4 staten-island battle normal-1v1 34-38\n";
static const char owned_pack_header[] = "DJVP5 takeover installed normal-1v1 34-38\n";
static struct BattleVenue {
    unsigned fe;
    const char *key, *scene, *row, *fe_field;
    uint32_t guest_scene, guest_row;
} battle_venues[] = {
    {34, red_hook_key, scene_name, "NAME=Unlocked&FE_ID=34&ID=48&DESCR=Stacks of tires and crates line this Red Hook warehouse.", "&FE_ID=34&", 0, 0},
    {35, "djtt.terminal_offload", "V2BG_21R", "NAME=Unlocked&FE_ID=35&ID=49&DESCR=A Staten Island freight terminal surrounded by shipping containers.", "&FE_ID=35&", 0, 0},
    {36, "djtt.barge", "V2BG_22R", "NAME=Unlocked&FE_ID=36&ID=50&DESCR=Fight on the open deck of a freight barge off Staten Island.", "&FE_ID=36&", 0, 0},
    {37, "djtt.bunker", "V2BG_23R", "NAME=Unlocked&FE_ID=37&ID=51&DESCR=An industrial bunker tucked beneath the freight terminal.", "&FE_ID=37&", 0, 0},
    {38, "djtt.dead_end", "V2BG_24R", "NAME=Unlocked&FE_ID=38&ID=52&DESCR=A narrow service alley boxed in by concrete and steel.", "&FE_ID=38&", 0, 0},
};
enum { battle_venue_count = sizeof battle_venues / sizeof battle_venues[0] };
static const char *const pack_files[] = {
    "venue.xml", "assets/entity.xml", "assets/v2bg.viv",
    "assets/nis.viv", "assets/v2ta.viv", "screens/screens.viv"
};
static uint32_t pending_game_data;
static unsigned observed_fe;
static unsigned battle_rows_pending;
static struct {
    DjttVenueBinding binding;
    unsigned serial, resources;
    int setup_applied, hazard_observed;
    char admission[65];
} campaign;

static int guest_span(uint32_t p, uint32_t size)
{
    return (p >= 0x10000u && p < 0x08000000u && size <= 0x08000000u - p) ||
           (p >= 0x80000000u && p < 0x88000000u && size <= 0x88000000u - p);
}

static int guest_string_has_prefix(uint32_t pointer, const char *prefix)
{
    size_t n = strlen(prefix);
    if (!guest_span(pointer, (uint32_t)n))
        return 0;
    for (size_t i = 0; i < n; ++i)
        if (MEM8(pointer + (uint32_t)i) != (unsigned char)prefix[i])
            return 0;
    return 1;
}

static int pack_file_valid(const char *path, const char *expected)
{
    FILE *file = fopen(path, "rb");
    if (!file)
        return 0;
    long size = fseek(file, 0, SEEK_END) ? -1 : ftell(file);
    if (size <= 0 || size > 256 * 1024 * 1024 || fseek(file, 0, SEEK_SET)) {
        fclose(file);
        return 0;
    }
    char *bytes = malloc((size_t)size);
    int read_ok = bytes && fread(bytes, 1, (size_t)size, file) == (size_t)size && !ferror(file);
    fclose(file);
    char actual[65];
    if (read_ok)
        djtt_media_sha256(bytes, (size_t)size, actual);
    free(bytes);
    return read_ok && !memcmp(actual, expected, 64);
}

static int validate_pack_at(const char *root, const char *manifest, const char *header, const char *expected)
{
    enum { file_count = sizeof pack_files / sizeof pack_files[0] };
    char receipt[sizeof campaign_pair_header + file_count * 65];
    size_t header_size = strlen(header);
    size_t expected_size = header_size + file_count * 65;
    char path[4096];
    int path_size=snprintf(path,sizeof path,"%s/%s",root,manifest);
    if(path_size<1||(size_t)path_size>=sizeof path)return 0;
    FILE *file = fopen(path, "rb");
    if (!file)
        return 0;
    size_t n = fread(receipt, 1, sizeof receipt, file);
    int valid = n == expected_size && feof(file) && !ferror(file)
                && !memcmp(receipt, header, header_size);
    fclose(file);
    if (valid && expected) {
        char hash[65];
        djtt_media_sha256(receipt, n, hash);
        valid = !strcmp(expected, hash);
    }
    for (unsigned i = 0; valid && i < file_count; ++i) {
        const char *row = receipt + header_size + i * 65;
        path_size=snprintf(path,sizeof path,"%s/%s",root,pack_files[i]);
        valid = path_size>0&&(size_t)path_size<sizeof path&&row[64] == '\n' && pack_file_valid(path, row);
        if (!valid)
            fprintf(stderr, "[DJTT-VENUE-REFUSE] incompatible archive receipt path=%s\n", pack_files[i]);
    }
    return valid;
}

static int validate_pack(const char *manifest, const char *header, const char *expected)
{
    return validate_pack_at("game",manifest,header,expected);
}

static int isolated_pack_present(void)
{
    return validate_pack("djtt-venue-runtime-2.txt", pack_header, NULL) ||
           validate_pack("djtt-venue-runtime-3.txt", campaign_pair_header, NULL);
}

static int staten_island_pack_present(void)
{
    return validate_pack("djtt-venue-runtime-4.txt", staten_island_header, NULL);
}

static struct BattleVenue *battle_venue(unsigned fe)
{
    for (unsigned i = 0; i < battle_venue_count; ++i)
        if (battle_venues[i].fe == fe)
            return &battle_venues[i];
    return NULL;
}

static int venue_enabled(void)
{
    const char *flag = getenv("RECOMP_DJTT_VENUES");
    return flag && !strcmp(flag, "1");
}

static int valid_digest(const char *text)
{
    return text && strlen(text) == 64 && strspn(text, "0123456789abcdef") == 64;
}

int djtt_venue_resolve(const DjttVenueRequest *request, DjttVenueBinding *binding)
{
    if (!venue_enabled() || !request || !binding || request->version != DJTT_VENUE_API_VERSION ||
        !request->key || !valid_digest(request->manifest_sha256))
        return 0;
    DjttVenueBinding resolved = {0};
    if (!strcmp(request->key, red_hook_key) && request->frontend_id == DJTT_RED_HOOK_FE &&
        request->match_type == NORMAL_ONE_ON_ONE) {
        resolved.frontend_id = DJTT_RED_HOOK_FE;
        resolved.match_type = NORMAL_ONE_ON_ONE;
        resolved.capabilities = DJTT_VENUE_NORMAL_ONE_ON_ONE;
        resolved.key = red_hook_key;
        resolved.scene = scene_name;
    } else if (!strcmp(request->key, inferno_key) && request->frontend_id == INFERNO_FE &&
               request->match_type == INFERNO_MODE) {
        resolved.frontend_id = INFERNO_FE;
        resolved.match_type = INFERNO_MODE;
        resolved.capabilities = DJTT_VENUE_INFERNO;
        resolved.key = inferno_key;
        resolved.scene = stock_scene_name;
    } else {
        return 0;
    }
    static const char path[] = "djtt-venue-runtime-3.txt";
    if (!validate_pack(path, campaign_pair_header, request->manifest_sha256) &&
        (resolved.frontend_id != DJTT_RED_HOOK_FE ||
         !validate_pack(path, campaign_header, request->manifest_sha256)))
        return 0;
    memcpy(resolved.manifest_sha256, request->manifest_sha256, sizeof resolved.manifest_sha256);
    *binding = resolved;
    return 1;
}

static void arm(const DjttVenueBinding *binding,unsigned serial,const char *admission)
{
    campaign.binding = *binding;
    campaign.serial = serial;
    memcpy(campaign.admission, admission, sizeof campaign.admission);
    fprintf(stderr, "[DJTT-VENUE-CAMPAIGN-ARM] serial=%u key=%s fe=%u mode=%u admission=%s pack=%s\n",
            serial, binding->key, binding->frontend_id, binding->match_type,
            campaign.admission, binding->manifest_sha256);
}

int djtt_venue_campaign_arm(const DjttVenueRequest *request, unsigned serial,
                            const char *admission_sha256)
{
    DjttVenueBinding binding;
    if (campaign.serial || !serial || serial > 100 || !valid_digest(admission_sha256) ||
        !djtt_venue_resolve(request, &binding))
        return 0;
    arm(&binding,serial,admission_sha256);
    return 1;
}

int djtt_venue_installed_pack_valid(const char *root,const char *manifest_sha256)
{
    return root&&*root&&valid_digest(manifest_sha256)&&
           validate_pack_at(root,"djtt-venue-runtime-5.txt",owned_pack_header,manifest_sha256);
}

int djtt_venue_campaign_arm_installed(unsigned frontend,unsigned serial,const char *plan_hash)
{
    struct BattleVenue *venue=battle_venue(frontend);
    if(!venue)return 1; /* A stock plan uses its original registered arena. */
    const char *root=getenv("RECOMP_DJTT_OWNED_VENUE_ROOT"),*receipt=getenv("RECOMP_DJTT_OWNED_VENUE_PACK");
    if(campaign.serial||!serial||serial>100||!valid_digest(plan_hash)||!djtt_native_session_combat()||
       !djtt_venue_installed_pack_valid(root,receipt))return 0;
    DjttVenueBinding binding={0};
    binding.frontend_id=frontend;binding.match_type=NORMAL_ONE_ON_ONE;binding.capabilities=DJTT_VENUE_NORMAL_ONE_ON_ONE;
    binding.key=venue->key;binding.scene=venue->scene;
    memcpy(binding.manifest_sha256,receipt,sizeof binding.manifest_sha256);
    arm(&binding,serial,plan_hash);
    return 1;
}

static uint32_t guest_constant(uint32_t *address, const char *text, uint32_t size)
{
    if (!*address) {
        uint32_t pointer = xbox_HeapAlloc(size, 16);
        if (!guest_span(pointer, size))
            return 0;
        for (uint32_t i = 0; i < size; ++i)
            MEM8(pointer + i) = (unsigned char)text[i];
        *address = pointer;
    }
    return *address;
}

void djtt_venue_battle_list_reset(void)
{
    battle_rows_pending = 0;
    if (!venue_enabled() || MEM32(g_esp + 8) != 1)
        return;
    uint32_t args = MEM32(g_esp + 4);
    if (!guest_span(args, 4) || !guest_string_has_prefix(MEM32(args), "0") ||
        !guest_span(MEM32(args), 2) || MEM8(MEM32(args) + 1))
        return;
    if (staten_island_pack_present())
        battle_rows_pending = (1u << battle_venue_count) - 1;
    else if (isolated_pack_present())
        battle_rows_pending = 1u;
    fprintf(stderr, "[DJTT-VENUE-LIST] battle mode=0 installed=%d mask=%02x\n",
            battle_rows_pending != 0, battle_rows_pending);
}

void djtt_venue_battle_list_next(void)
{
    if (!battle_rows_pending)
        return;
    if (g_eax) {
        /* Keep the original row if a later stock build owns an imported FE ID. */
        for (uint32_t i = 0; i < 256 && guest_span(g_eax + i, 1) && MEM8(g_eax + i); ++i)
            if (MEM8(g_eax + i) == '&')
                for (unsigned index = 0; index < battle_venue_count; ++index)
                    if (guest_string_has_prefix(g_eax + i, battle_venues[index].fe_field))
                        battle_rows_pending &= ~(1u << index);
        return;
    }
    for (unsigned i = 0; i < battle_venue_count; ++i) {
        if (!(battle_rows_pending & (1u << i)))
            continue;
        struct BattleVenue *venue = &battle_venues[i];
        battle_rows_pending &= ~(1u << i);
        g_eax = guest_constant(&venue->guest_row, venue->row, (uint32_t)strlen(venue->row) + 1);
        if (g_eax)
            fprintf(stderr, "[DJTT-VENUE-LIST] battle key=%s fe=%u\n", venue->key, venue->fe);
        return;
    }
}

void djtt_venue_request_enter(void)
{
    /* This return address belongs to original Game.StartGame. Calls from
     * other flows cannot arm this resolver or clear another context. */
    if (MEM32(g_esp) != 0x00046E92u)
        return;
    pending_game_data = 0;
    observed_fe = 0;
    unsigned fe = MEM32(g_esp + 4);
    struct BattleVenue *venue = battle_venue(fe);
    if ((!campaign.serial && !venue_enabled()) || (!venue && fe != INFERNO_FE))
        return;
    uint32_t gd = MEM32(g_esp + 8);
    int installed = campaign.serial ? (fe == campaign.binding.frontend_id && !campaign.setup_applied)
                  : !venue || staten_island_pack_present()
                           || (fe == DJTT_RED_HOOK_FE && isolated_pack_present());
    const char *key = venue ? venue->key : inferno_key;
    if (!guest_span(gd, 0x1AD4) || !installed) {
        fprintf(stderr, "[DJTT-VENUE-REFUSE] key=%s private scene pack is missing or incompatible\n", key);
        return;
    }
    pending_game_data = gd;
    observed_fe = fe;
    fprintf(stderr, "[DJTT-VENUE-REQUEST] key=%s fe=%u game_data=%08x\n", key, fe, gd);
}

static int apply_setup(uint32_t gd)
{
    if (!pending_game_data || gd != pending_game_data)
        return 0;
    pending_game_data = 0;
    uint32_t original_pointer = MEM32(gd + 0x164);
    uint32_t original_mode = MEM32(gd + 0x160);
    uint32_t original_venue = MEM32(gd + 0x1AD0);
    if (observed_fe == INFERNO_FE) {
        if (original_mode != INFERNO_MODE || original_venue != 7 ||
            !guest_string_has_prefix(original_pointer, stock_scene_name))
            return 0;
        fprintf(stderr, "[DJTT-VENUE-RESOLVED] key=%s mode=%u compact=%u\n",
                inferno_key, original_mode, original_venue);
        return 1;
    }
    if (!guest_string_has_prefix(original_pointer, "V2BG_") || original_venue != 0 ||
        original_mode != UNMAPPED_VENUE_MODE) {
        fprintf(stderr, "[DJTT-VENUE-REFUSE] native setup differs mode=%u compact=%u name=%08x\n",
                original_mode, original_venue, original_pointer);
        return 0;
    }
    struct BattleVenue *venue = battle_venue(observed_fe);
    if (!venue)
        return 0;
    uint32_t pointer = guest_constant(&venue->guest_scene, venue->scene, (uint32_t)strlen(venue->scene) + 1);
    if (!pointer) {
        fprintf(stderr, "[DJTT-VENUE-REFUSE] scene name allocation failed\n");
        return 0;
    }
    MEM32(gd + 0x160) = NORMAL_ONE_ON_ONE;
    MEM32(gd + 0x164) = pointer;
    fprintf(stderr, "[DJTT-VENUE-RESOLVED] key=%s scene=%s mode=%u prior_mode=%u compact=%u\n",
            venue->key, venue->scene, NORMAL_ONE_ON_ONE, original_mode, original_venue);
    return 1;
}

void djtt_venue_setup_enter(void)
{
    uint32_t caller = MEM32(g_esp);
    /* The explicit typed Campaign caller applies its scene before this use. */
    if (!campaign.serial && (caller == 0x000790DCu || caller == 0x0007A0CDu))
        apply_setup(g_ecx);
}

int djtt_venue_campaign_apply(unsigned serial, uint32_t game_data)
{
    if (!serial || serial != campaign.serial || campaign.setup_applied ||
        observed_fe != campaign.binding.frontend_id || !apply_setup(game_data))
        return 0;
    campaign.setup_applied = 1;
    return 1;
}

void djtt_venue_campaign_retire(unsigned serial)
{
    if (serial && serial == campaign.serial) {
        memset(&campaign, 0, sizeof campaign);
        pending_game_data = 0;
        observed_fe = 0;
    }
}

void djtt_venue_score_item(void)
{
    if (observed_fe && MEM32(g_esp) == 0x00065CB4u)
        fprintf(stderr, "[DJTT-VENUE-SCORE] fe=%u item=%u values=%u\n",
                observed_fe, MEM32(g_esp + 12), MEM32(g_esp + 20));
}

void djtt_venue_score_begin(void)
{
    if (observed_fe)
        fprintf(stderr, "[DJTT-VENUE-SCORE-BEGIN] fe=%u mode=%u\n", observed_fe, MEM32(0x003B9084u));
}

void djtt_venue_inferno_record(void)
{
    if (observed_fe)
        fprintf(stderr, "[DJTT-VENUE-INFERNO] fe=%u initializer=%u\n", observed_fe, g_eax & 0xffu);
    if (campaign.setup_applied)
        campaign.hazard_observed = 1 + (int)(g_eax & 0xffu);
}

int djtt_venue_campaign_loaded(unsigned serial)
{
    return serial && serial == campaign.serial && campaign.setup_applied &&
           campaign.resources == 63 && MEM32(0x003B9084u) == campaign.binding.match_type &&
           campaign.hazard_observed == (campaign.binding.frontend_id == INFERNO_FE ? 2 : 1);
}

uint32_t djtt_venue_load_request(void)
{
    if (!observed_fe)
        return 0;
    uint32_t path = MEM32(g_esp + 4);
    static const char archive[] = "assets/v2bg.viv|";
    if (!guest_string_has_prefix(path, archive) && !guest_string_has_prefix(path, "assets\\v2bg.viv|"))
        return 0;
    uint32_t member = path + sizeof archive - 1;
    if (observed_fe == INFERNO_FE || observed_fe == DJTT_RED_HOOK_FE)
        return guest_string_has_prefix(member, "V2BG_07") ? path : 0;
    struct BattleVenue *venue = battle_venue(observed_fe);
    return venue && guest_string_has_prefix(member, venue->scene) ? path : 0;
}

void djtt_venue_load_observed(uint32_t path)
{
    if (!path)
        return;
    char name[64] = {0};
    if (!guest_span(path, sizeof name))
        return;
    for (unsigned i = 0; i < sizeof name - 1; ++i) {
        name[i] = (char)MEM8(path + i);
        if (!name[i])
            break;
    }
    fprintf(stderr, "[DJTT-VENUE-RESOURCE] fe=%u path=%s loaded=%u\n",
            observed_fe, name, g_eax != 0);
    if (campaign.setup_applied && g_eax) {
        static const char *const extensions[] = {".cli", ".pfx", ".xml", "_O.xml", ".o", ".xsh"};
        char *member = strchr(name, '|');
        size_t scene_size = strlen(campaign.binding.scene);
        if (!member || strncmp(member + 1, campaign.binding.scene, scene_size))
            return;
        const char *suffix = member + 1 + scene_size;
        unsigned before = campaign.resources;
        for (unsigned i = 0; i < sizeof extensions / sizeof extensions[0]; ++i)
            if (!strcmp(suffix, extensions[i]))
                campaign.resources |= 1u << i;
        if (before != 63 && campaign.resources == 63)
            fprintf(stderr, "[DJTT-VENUE-CAMPAIGN-LOAD] serial=%u key=%s fe=%u scene=%s admission=%s pack=%s\n",
                    campaign.serial, campaign.binding.key, observed_fe, campaign.binding.scene,
                    campaign.admission, campaign.binding.manifest_sha256);
    }
}
