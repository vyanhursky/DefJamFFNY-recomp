/* Owned voice IDs have a separate namespace from fighter cores and inherited
 * audio templates. Research-only activation uses a compiler-owned archive.
 * Native HDR allocation, bank registration and unloading retain ownership.
 */
#ifndef _CRT_SECURE_NO_WARNINGS
#define _CRT_SECURE_NO_WARNINGS
#endif
#include "fighter_config.h"
#include "fighter_voice.h"
#include "fighter_fatal.h"
#include "fighter_runtime.h"
#include "fighter_behavior_identity.h"
#include "hooks/guest_call.h"
#include "hooks/mod_sha256.h"
#include <stdlib.h>

#define VOICE_CORE_LIMIT 16384u
#define VOICE_TABLE_LIMIT (48u + 12u * (VOICE_CORE_LIMIT + CAF_BEHAVIOR_MAX))
#define STEM_LIMIT 76u
#define STEM_BYTES 96u
static uint16_t s_voices[VOICE_CORE_LIMIT+CAF_BEHAVIOR_MAX];
static CafBehaviorBinding s_caf_bindings[CAF_BEHAVIOR_MAX];
static uint32_t s_caf_count;
static int s_logical;
static uint32_t s_identity[4], s_core[4];
int defjam_fighter_voice_matches(uint32_t slot, uint32_t core) {
    return slot < 4 && s_identity[slot] && core && core == s_core[slot];
}
void defjam_fighter_voice_participant(uint32_t slot, uint32_t selection, uint32_t core) {
    if (slot >= 4) return;
    s_identity[slot] = selection;
    s_core[slot] = core;
}
/* 0..7 is an owned category mask; FF means native/unrelated voice. */
static uint8_t s_masks[65536];
static uint32_t s_selected[4], s_count, s_observed;
static char s_archive[2048];
extern void sub_0001C960(void);

static void voice_stop(const char *message) { defjam_fighter_fatal("voice", message); }
static uint32_t voice_word(const uint8_t *p) {
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}
static FILE *voice_open(const char *path) {
#if defined(_WIN32)
    wchar_t wide[2048];
    if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path, -1, wide, 2048)) return NULL;
    return _wfopen(wide, L"rb");
#else
    return fopen(path, "rb");
#endif
}
int defjam_fighter_voice_start(void) {
    const char *path = defjam_fighter_env("RECOMP_FIGHTER_VOICES");
    const char *bindings = defjam_fighter_env("RECOMP_FIGHTER_VOICE_BINDINGS");
    const char *hash = defjam_fighter_env("RECOMP_FIGHTER_VOICES_SHA256");
    if (!path || !*path) return (!bindings || !*bindings) && (!hash || !*hash);
    if (!defjam_fighter_research_active() || s_count || !bindings || !*bindings
        || strlen(bindings) >= 2048 || !defjam_fighter_file_matches(path, hash)) return 0;
    FILE *file = voice_open(bindings);
    if (!file) return 0;
    uint8_t *table = (uint8_t *)malloc(VOICE_TABLE_LIMIT + 1);
    if (!table) { fclose(file); return 0; }
    size_t size = fread(table, 1, VOICE_TABLE_LIMIT + 1, file);
    int valid = !ferror(file) && size >= 48 && size <= VOICE_TABLE_LIMIT;
    if (fclose(file)) valid = 0;
    uint32_t count = valid ? voice_word(table + 8) : 0;
    s_logical = valid && !memcmp(table, "FVA4", 4) && voice_word(table+4)==4;
    int caf_version=s_logical || (valid && !memcmp(table,"FVA3",4) && voice_word(table+4)==3);
    uint32_t stride = caf_version || (valid && !memcmp(table, "FVA2", 4)) ? 12u : 8u;
    char encoded[65];
    if (valid) {
        hex(table + 16, encoded);
        valid = ((!memcmp(table, "FVA1", 4) && voice_word(table + 4) == 1)
                 || (!memcmp(table, "FVA2", 4) && voice_word(table + 4) == 2) || caf_version) && count
            && count <= (caf_version?VOICE_CORE_LIMIT+CAF_BEHAVIOR_MAX:VOICE_CORE_LIMIT-141) && size == 48u + count * stride
            && !strcmp(encoded, hash);
    }
    if (valid) {
        file = voice_open(path);
        if (!file) valid = 0;
        else {
            valid = !fseek(file, 0, SEEK_END);
            long bytes = valid ? ftell(file) : -1;
            valid = valid && bytes >= 16 && (uint64_t)bytes <= (512ull << 20)
                && (uint32_t)bytes == voice_word(table + 12);
            if (fclose(file)) valid = 0;
        }
    }
    s_caf_count=0;
    memset(s_voices, 0xFF, sizeof(s_voices));
    memset(s_masks, 0xFF, sizeof(s_masks));
    uint32_t previous = 140;
    for (uint32_t i = 0; valid && i < count; ++i) {
        uint32_t core = voice_word(table + 48 + i * stride), voice = voice_word(table + 52 + i * stride);
        uint32_t mask = stride == 12u ? voice_word(table + 56 + i * stride) : 7u;
        int caf=caf_version && caf_behavior_key(core);
        if (core <= previous || (!caf && core >= VOICE_CORE_LIMIT) || (caf && s_caf_count>=CAF_BEHAVIOR_MAX) || voice < 600 || voice >= 65535
            || mask > 7u || (s_masks[voice] != 255 && s_masks[voice] != mask)) {
            valid = 0; break;
        }
        previous=core;
        if(caf) {
            uint32_t index=VOICE_CORE_LIMIT+s_caf_count;
            s_caf_bindings[s_caf_count].selection=core&~CAF_BEHAVIOR_BIT;s_caf_bindings[s_caf_count++].index=index;core=index;
        }
        s_voices[core] = (uint16_t)voice;
        s_masks[voice] = (uint8_t)mask;
    }
    if (valid) {
        s_count = count; strcpy(s_archive, path);
        for (unsigned i = 0; i < 4; ++i) s_selected[i] = UINT32_MAX;
        fprintf(stderr, "[FIGHTERS] validated %u core-to-voice bindings\n", count);
    }
    free(table); return valid;
}
const char *defjam_fighter_voice_path(void) { return s_archive; }
void defjam_fighter_voice_select(uint32_t input) {
    if (!s_count || !defjam_fighter_research_active() || MEM8(0x340540)) return;
    for (uint32_t slot = 0; slot < 4; ++slot) {
        uint32_t core = MEM32(input + 0x20 + slot * 0x18);
        uint32_t binding=caf_behavior_index(s_caf_bindings,s_caf_count,slot);
        if (s_logical && binding == UINT32_MAX && defjam_fighter_voice_matches(slot, core)) {
            uint32_t lo = 0, hi = s_caf_count;
            while (lo < hi) {
                uint32_t mid = lo + (hi - lo) / 2;
                if (s_caf_bindings[mid].selection < s_identity[slot]) lo = mid + 1;
                else hi = mid;
            }
            if (lo < s_caf_count && s_caf_bindings[lo].selection == s_identity[slot])
                binding = s_caf_bindings[lo].index;
        }
        if(binding==UINT32_MAX && core && core<=VOICE_CORE_LIMIT)binding=core-1;
        s_selected[slot] = binding<VOICE_CORE_LIMIT+CAF_BEHAVIOR_MAX && s_voices[binding]!=UINT16_MAX?s_voices[binding]:UINT32_MAX;
        fprintf(stderr, "[FIGHTERS] voice selection refreshed slot=%u core_id=%u custom_voice=%u\n",
                slot, core, s_selected[slot]);
    }
}
void defjam_fighter_voice_restore(void) {
    if (!s_count || !defjam_fighter_research_active() || MEM8(0x340540)) return;
    /* A rematch rebuilds the native audio-template rows but can deliberately
     * retain the registered banks, bypassing3DB00. Restore only their owned
     * voice keys after setup as well; do not reload or replace live resources. */
    for (uint32_t slot = 0; slot < 4; ++slot) {
        uint32_t row = 0x3403A4 + slot * 0x64;
        if (s_selected[slot] == UINT32_MAX || MEM32(row) == UINT32_MAX
            || MEM32(row + 0x10) == s_selected[slot]) continue;
        MEM32(row + 0x10) = s_selected[slot];
        fprintf(stderr, "[FIGHTERS] retained voice restored slot=%u custom_voice=%u\n",
                slot, s_selected[slot]);
    }
}
static void add_stem(char stems[STEM_LIMIT][STEM_BYTES], uint32_t *count, const char *value) {
    if (*count >= STEM_LIMIT || strlen(value) >= STEM_BYTES) voice_stop("resource stem budget");
    strcpy(stems[(*count)++], value);
}
static int compare_stems(const void *left, const void *right) {
    return strcmp((const char *)left, (const char *)right);
}
/* Use the voice key from the native audio-template row. For Masa that is
 * 506 (a character bank only), even though the SODB row specifies 523
 * (no combat bank). Meca, Lauren, Rome and Jacob lack an environmental bank.
 * Preserve the original omissions when owned voice registration is active. */
static unsigned retail_categories(uint32_t voice) {
    switch (voice) {
    case 506: return 1; /* Masa combat audio template */
    case 523: return 0; /* Masa SODB voice identity */
    case 514: /* Meca */
    case 516: /* Lauren */
    case 526: /* Rome */
    case 528: return 3; /* Jacob */
    default: return 7;
    }
}

int defjam_fighter_voice_load(uint32_t selector) {
    if (!s_count || !defjam_fighter_research_active()) return 0;
    int changed = 0;
    for (uint32_t slot = 0; slot < 4; ++slot)
        if (s_selected[slot] != UINT32_MAX && MEM32(0x3403A4 + slot * 0x64) != UINT32_MAX) changed = 1;
    if (!changed) return 0;

    char stems[STEM_LIMIT][STEM_BYTES], name[STEM_BYTES];
    uint32_t count = 0, seen[4], seen_count = 0;
    uint32_t names = (selector & 255) ? 0x2DD8B8 : MEM8(0x33EBC0) ? 0x2DD6E0 : 0;
    if (names) {
        uint32_t i;
        for (i = 0; i < 64; ++i) {
            uint32_t text = MEM32(names + i * 4);
            if (!text) break;
            size_t length = 0;
            while (length < 64 && MEM8(text + (uint32_t)length)) ++length;
            if (length == 64) voice_stop("supplemental native name exceeds budget");
            int written = snprintf(name, sizeof(name), "speech/%s/%.*s",
                (selector & 255) ? "Tutorial" : "Heckles", (int)length, (const char *)XBOX_PTR(text));
            if (written < 0 || written >= (int)sizeof(name)) voice_stop("supplemental stem exceeds budget");
            add_stem(stems, &count, name);
        }
        if (i == 64) voice_stop("unterminated supplemental resource list");
    }
    static const char *categories[3] = {"Character", "Taunts", "Enviro"};
    for (uint32_t slot = 0; slot < 4; ++slot) {
        uint32_t row = 0x3403A4 + slot * 0x64;
        if (MEM32(row) == UINT32_MAX) { MEM8(row + 0x15) = 0; continue; }
        if (s_selected[slot] != UINT32_MAX) MEM32(row + 0x10) = s_selected[slot];
        uint32_t voice = MEM32(row + 0x10);
        if (voice == UINT32_MAX) continue;
        if (voice >= 65535) voice_stop("bank ID exceeds native WORD namespace");
        int found = 0;
        for (uint32_t i = 0; i < seen_count; ++i) if (seen[i] == voice) found = 1;
        if (!found) {
            seen[seen_count++] = voice;
            unsigned mask = s_masks[voice] == 255 ? retail_categories(voice) : s_masks[voice];
            for (unsigned category = 0; category < 3; ++category) {
                if (!(mask & (1u << category))) continue;
                int written = snprintf(name, sizeof(name), "speech/%s/Def_Jam_%sCharacters/%03u",
                    categories[category], voice >= 500 ? "IP_" : "", voice);
                if (written < 0 || written >= (int)sizeof(name)) voice_stop("bank stem exceeds budget");
                add_stem(stems, &count, name);
            }
        }
        MEM8(row + 0x15) = 1;
    }
    uint32_t available = 0;
    for (uint32_t i = 0; i < 256; ++i) if (MEM32(0x332330 + i * 0x88) == UINT32_MAX) ++available;
    if (available < count) voice_stop("native paired-resource cache has insufficient free slots");
    qsort(stems, count, sizeof(stems[0]), compare_stems);
    uint32_t stack = g_esp;
    if (stack < 0x1100) voice_stop("invalid loader stack");
    g_esp -= 0x100;
    uint32_t args[2] = {g_esp, 0x290E24};
    for (uint32_t i = 0; i < count; ++i) {
        memcpy((void *)XBOX_PTR(args[0]), stems[i], strlen(stems[i]) + 1);
        uint32_t result = guest_call(sub_0001C960, g_ecx, 2, args);
        if (result >= 256) {
            fprintf(stderr, "[FIGHTERS] bank registration refused %s (result %u)\n", stems[i], result);
            voice_stop("native bank registration failed");
        }
    }
    g_esp = stack + 4; g_eax = 0;
    fprintf(stderr, "[FIGHTERS] voice resources loaded: %u banks, IDs %u/%u/%u/%u\n",
        count, MEM32(0x3403B4), MEM32(0x340418), MEM32(0x34047C), MEM32(0x3404E0));
    return 1;
}
void defjam_fighter_voice_observe(uint32_t family, uint32_t voice, uint32_t result) {
    /* The native lookup accepts WORD keys; callers may leave high register
     * bits dirty when forwarding those arguments. Row zero is a valid hit. */
    family &= UINT16_MAX; voice &= UINT16_MAX;
    if (!s_count || (voice < 600 && !s_logical) || s_observed >= 64) return;
    ++s_observed;
    fprintf(stderr, "[FIGHTERS] voice request family=%u voice=%u bank_row=%u\n", family, voice, result & 65535);
}
