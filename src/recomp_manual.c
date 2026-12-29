#include "hooks/djtt_native_runtime.h"
/**
 * Manual function overrides and ICALL diagnostics
 *
 * This file provides:
 *   - recomp_lookup_manual()  : intercept specific Xbox VAs with hand-written code
 *   - recomp_icall_fail_log() : log when an indirect call target can't be resolved
 *   - ICALL trace ring buffer  : globals used by the RECOMP_ICALL macro
 *
 * The recomp pipeline generates an auto-dispatch table (recomp_lookup) that
 * resolves most function addresses. recomp_lookup_manual() is called FIRST,
 * giving you a chance to override any function with a custom implementation.
 *
 * Common reasons to add manual overrides:
 *   - Trace a function to understand call flow (wrap the generated version)
 *   - Fix a function the lifter translated incorrectly
 *   - Stub out a function that crashes (return early, set eax to a safe value)
 *   - Redirect a function to a native implementation (e.g., skip CRT init)
 *   - Intercept D3D/audio calls for custom rendering or sound
 */

#include "hooks/save_activity.h"
#include "patches/photo_mode.h"
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include "host.h"
#include "kernel/xbox_memory_layout.h"
#include "hooks/djtt_native_hub.h"
#include "hooks/djtt_crib_save_io.h"

/* The generated register model: MEM8/16/32, XBOX_PTR, and the guest registers
 * declared RECOMP_TLS. Declaring them here by hand instead would resolve to
 * the image's TLS template rather than the running thread's copy, so an
 * override would read zeroes for every register. */
#include "recomp/gen/recomp_types.h"
#include "hooks/save_compat.h"
#include "hooks/test_observations.h"
#include "hooks/recorder.h"
#include "hooks/input_latency.h"
#include "hooks/input_consumption.h"
#include "hooks/input_late.h"
#include "hooks/fe_inject.h"
#include "hooks/scene_launcher.h"
#include "hooks/dev_module.h"
#include "hooks/pc_speech_subs.h"
#include "hooks/pc_songs.h"
#include "hooks/pc_restart_match.h"
#include "hooks/pc_startup_trace.h"
#include "patches/picture.h"
#include "patches/cheats.h"
#include "patches/battle_cpu.h"
#include "patches/song_store.h"
#include "patches/clothing.h"
#include "patches/song_cursor.h"
#include "patches/options_volume.h"
#include "patches/menu_geometry.h"
#include "patches/fighter_runtime.h"
#include "patches/story_randomizer.h"
#include "patches/fighter_ui.h"
#include "patches/fighter_motion.h"
#include "patches/fighter_voice.h"
#include "patches/fighter_animation.h"
#include "patches/fighter_ai.h"
#include "patches/fighter_cinematic.h"
#include "patches/fighter_finishers.h"
#include "patches/fighter_cpu_pool.h"
#include "patches/fighter_palette_context.h"
#include "patches/fighter_graph_proof.h"
#include "patches/fighter_film_proof.h"
#include "patches/fighter_film_async.h"
#include "patches/story_caf_hd.h"
#include "hooks/fighter_portraits.h"

/* Confirm the snapshot render and indexed copies came from the game's
 * created-fighter portrait flow. The original bodies still handle the save. */
void sub_00017D90_enter(void)
{
    if (MEM32(g_esp) == 0x000180BDu)
        defjam_portrait_begin(g_ecx, MEM32(g_esp + 4));
}

void sub_00018600_enter(void)
{
    if (MEM32(g_esp) == 0x000179F0u)
        defjam_portrait_store(128, MEM32(g_esp + 4), MEM32(g_esp + 8));
}

void sub_00018640_enter(void)
{
    if (MEM32(g_esp) == 0x000179E7u)
        defjam_portrait_store(32, MEM32(g_esp + 4), MEM32(g_esp + 8));
}

/* Observe the original retail compositor. Native functions still run with
 * their exact original ABI and stack cleanup; host hooks never call guests. */
extern void sub_0009A050_gen(void);
void sub_0009A050(void) {
    int scope=story_caf_begin(g_ecx);
    sub_0009A050_gen();
    if(scope)story_caf_end();
}
extern void sub_000213F0_gen(void);
void sub_000213F0(void) {
    uint32_t view=g_ecx,name=MEM32(g_esp+4);
    sub_000213F0_gen();
    story_caf_lookup(g_eax,view,name);
}
extern void sub_0006EC50_gen(void);
void sub_0006EC50(void) {
    uint32_t manager=g_ecx,path=MEM32(g_esp+4);
    sub_0006EC50_gen();story_caf_resource_open(manager,g_eax,path);
}
extern void sub_0006EE30_gen(void);
void sub_0006EE30(void) {
    uint32_t manager=g_ecx,handle=MEM32(g_esp+4),output=MEM32(g_esp+8);
    sub_0006EE30_gen();story_caf_resource_data(manager,handle,output);
}
void sub_0006EDC0_enter(void) {story_caf_resource_close(g_ecx,MEM32(g_esp+4));}
void sub_0006EB20_enter(void) {story_caf_resource_reset(g_ecx);}
extern void sub_00092BE0_gen(void);
void sub_00092BE0(void) {
    uint32_t source=MEM32(g_esp+4);
    sub_00092BE0_gen();story_caf_convert(source,g_eax);
}
extern void sub_00092C80_gen(void);
void sub_00092C80(void) {
    uint32_t source=MEM32(g_esp+4);
    sub_00092C80_gen();story_caf_convert(source,g_eax);
}
extern void sub_001DF5C2_gen(void);
void sub_001DF5C2(void) {
    uint32_t source=MEM32(g_esp+4);
    sub_001DF5C2_gen();story_caf_convert(source,g_eax);
}
extern void sub_000A4740_gen(void);
void sub_000A4740(void) {
    uint32_t dest=MEM32(g_esp+4);
    story_caf_layer(dest,MEM32(g_esp+8),MEM32(g_esp+12));
    sub_000A4740_gen();story_caf_layer_done(dest);
}
void sub_001DE887_enter(void) {story_caf_destroy(MEM32(g_esp+4));}
void sub_00099CC0_enter(void) {story_caf_invalidate(g_ecx,(int32_t)MEM32(g_esp+4));}
void sub_00098470_enter(void) {story_caf_invalidate(g_ecx,-1);}

void sub_000E68A0_enter(void) {
    if (!defjam_fighter_graph_preconstruct(MEM32(g_esp+4)) || !defjam_fighter_film_preconstruct(MEM32(g_esp+4))) {
        fprintf(stderr,"[FIGHTERS] graph seal stopped before native constructor\n");fflush(stderr);exit(1);
    }
}
void sub_000A1FA0_enter(void) { defjam_fighter_cinematic_bind(g_ecx); }

extern void sub_00021500_gen(void);
void sub_00021500(void) {
    FighterPaletteScope previous=defjam_fighter_palette_begin(g_ecx);
    sub_00021500_gen(); /* Native ret4; raw owned ELF is captured at109F80. */
    defjam_fighter_palette_end(previous,(g_eax & 255)!=0);
}
extern void sub_000215E0_gen(void);
void sub_000215E0(void) {
    FighterPaletteScope previous=defjam_fighter_palette_begin(g_ecx);
    sub_000215E0_gen(); /* Native ret8; created and ordinary borrowed faces. */
    defjam_fighter_palette_end(previous,(g_eax & 255)!=0);
}
void sub_00021670_enter(void) { defjam_fighter_palette_release(g_ecx); }
void sub_000216A0_enter(void) { defjam_fighter_palette_release(g_ecx); }

/* The archive loader calls this allocator indirectly. Direct callers retain
 * their original behavior; only admitted owned animation filenames get a
 * per-call native pool selector. Keep the original cdecl argument intact. */
extern void sub_00029500_gen(void);
void sub_00029500(void) {
    uint32_t address=g_esp+12,flags=MEM32(address),bytes=MEM32(g_esp+8);
    uint32_t routed=defjam_fighter_film_allocation(MEM32(g_esp),g_esi,bytes,flags);
    MEM32(address)=routed;sub_00029500_gen();MEM32(address)=flags;
    if (routed!=flags) defjam_fighter_cpu_result(g_eax,bytes);
}
extern void sub_0001AD30_gen(void);
void sub_0001AD30(void) {
    unsigned previous=defjam_fighter_film_request_begin(MEM32(g_esp+4));
    sub_0001AD30_gen();defjam_fighter_film_request_end(previous);
}
extern void sub_001E6690_gen(void);
void sub_001E6690(void) {sub_001E6690_gen();defjam_fighter_film_opened(g_eax);}
extern void sub_0001AA10_gen(void);
void sub_0001AA10(void) {
    FighterFilmAsyncScope previous=defjam_fighter_film_callback_begin(MEM32(g_esp+4));
    sub_0001AA10_gen();defjam_fighter_film_callback_end(previous);
}
void sub_0001ABA0_enter(void) {defjam_fighter_film_cancel(MEM32(g_esp+4));}
static void fighter_archive_allocate(void) {
    uint32_t address = g_esp + 12, flags = MEM32(address), bytes = MEM32(g_esp + 8);
    uint32_t routed = defjam_fighter_cpu_flags(MEM32(g_esp), MEM32(g_esp + 4), bytes, flags);
    MEM32(address) = routed;
    sub_00029500();
    MEM32(address) = flags;
    if (routed != flags) defjam_fighter_cpu_result(g_eax, bytes);
}

extern void sub_001A8260_gen(void);
void sub_001A8260(void) {
    uint32_t base = MEM32(g_esp + 4), count = MEM32(g_esp + 8), mask = MEM32(g_esp + 12);
    sub_001A8260_gen();
    defjam_fighter_finishers_mask(base, count, mask);
}
extern void sub_000A0C40_gen(void);
void sub_000A0C40(void) {
    uint32_t provider = g_ecx, caller = MEM32(g_esp);
    sub_000A0C40_gen();
    if (caller == 0x871C1) defjam_fighter_finishers_loaded(provider);
}
extern void sub_001D3800_gen(void);
void sub_001D3800(void) {
    FighterFinisherScope previous = defjam_fighter_finisher_enter(MEM32(g_esp + 4));
    sub_001D3800_gen();
    defjam_fighter_finisher_leave(previous);
}
extern void sub_001A85A0_gen(void);
void sub_001A85A0(void) {
    uint32_t address = g_esp + 8, motion = MEM32(address);
    MEM32(address) = defjam_fighter_finisher_motion(MEM32(g_esp + 4), motion, MEM32(g_esp + 12), MEM32(g_esp));
    sub_001A85A0_gen();
    MEM32(address) = motion; /* cdecl: preserve caller-owned argument storage. */
}
extern void sub_001A8150_gen(void);
void sub_001A8150(void) {
    uint32_t name = defjam_fighter_finisher_name(MEM32(g_esp + 4), MEM32(g_esp + 8), MEM32(g_esp));
    if (name) { g_eax = name; g_esp += 4; return; }
    sub_001A8150_gen();
}
extern void defjam_fighter_caf_decode_trace(uint32_t output, uint32_t source, uint32_t caller, int done);
extern void sub_001A38B0_gen(void);
void sub_001A38B0(void) {
    uint32_t address = g_esp + 8, source = MEM32(address);
    MEM32(address) = defjam_fighter_finisher_parameters(MEM32(g_esp + 4), source, MEM32(g_esp));
    defjam_fighter_caf_decode_trace(MEM32(g_esp + 4), source, MEM32(g_esp), 0);
    sub_001A38B0_gen();
    defjam_fighter_caf_decode_trace(0, source, 0, 1);
    MEM32(address) = source; /* cdecl; the decoder receives one complete donor row. */
}

extern void sub_0008ABF0_gen(void);
void sub_0008ABF0(void) {
    uint32_t manager = g_ecx;
    defjam_fighter_cinematic_cache_begin(manager);
    sub_0008ABF0_gen();
    defjam_fighter_cinematic_cache_finish(manager);
}
extern void sub_000296B0_gen(void);
void sub_000296B0(void) {
    uint32_t address = g_esp + 4, bytes = MEM32(address);
    MEM32(address) = defjam_fighter_cinematic_allocation(MEM32(g_esp), bytes);
    sub_000296B0_gen();
    MEM32(address) = bytes;
}
extern void sub_00088FF0_gen(void);
void sub_00088FF0(void) {
    uint32_t manager = g_ecx;
    sub_00088FF0_gen();
    defjam_fighter_cinematic_cache_poll(manager);
}
extern void sub_00089B30_gen(void);
void sub_00089B30(void) {
    if (!defjam_fighter_cinematic_cache_ready(g_ecx)) { g_esp += 4; return; }
    sub_00089B30_gen();
}
extern void sub_00088DD0_gen(void);
void sub_00088DD0(void) {
    uint32_t manager = g_ecx;
    sub_00088DD0_gen();
    g_eax = defjam_fighter_cinematic_cache_index(manager, g_eax);
}

extern void sub_00087AF0_gen(void);
void sub_00087AF0(void) {
    uint32_t request = MEM32(g_esp + 8);
    uint64_t previous = defjam_fighter_cinematic_enter(g_ecx, MEM32(g_esp + 4), request);
    sub_00087AF0_gen(); /* Native thiscall ret8; nested scope is host-only. */
    defjam_fighter_cinematic_leave(previous, request);
}
extern void sub_000A1F60_gen(void);
void sub_000A1F60(void) {
    uint32_t descriptor = g_ecx;
    sub_000A1F60_gen(); /* Preserve native post-call registers and ret4. */
    defjam_fighter_cinematic_name(descriptor);
}
extern void sub_000A3160_gen(void);
void sub_000A3160(void) {
    defjam_fighter_cinematic_selected(g_ecx, MEM32(g_esp + 4));
    sub_000A3160_gen(); /* Native owns its actor row and child loaders. */
}
extern void sub_000A3B60_gen(void);
void sub_000A3B60(void) {
    uint32_t descriptor=g_ecx;
    sub_000A3B60_gen(); /* Native thiscall ret4; retain its return/registers. */
    if (g_eax&255u) defjam_fighter_cinematic_camera(descriptor);
}

extern void sub_000C9110_gen(void);
extern void sub_000D6EE0_gen(void);
void sub_000D6EE0(void) {
    uint32_t output = MEM32(g_esp + 4), input = MEM32(g_esp + 8);
    sub_000D6EE0_gen(); /* cdecl; retain native registers and caller cleanup. */
    defjam_fighter_motion_ai_profiles(output, input);
}
void sub_000C9110(void) {
    uint32_t self = g_ecx, config = MEM32(g_esp + 4);
    defjam_fighter_ai_bind(config);
    char expected[128];
    uint32_t owned = defjam_fighter_motion_ai_capture(config, expected);
    sub_000C9110_gen(); /* Native thiscall ret4 and resource ownership. */
    defjam_fighter_motion_ai_verify(config, owned, expected);
    defjam_fighter_ai_loaded(self, config);
}

extern void sub_000C8A30_gen(void);
void sub_000C8A30(void) {
    /* C9110 has filled all three CPU attribute rows at this call, with the
     * AI archive still open. Native 1B0EC0 has yet to initialize CPU health. */
    if (MEM32(g_esp) == 0x000C9417u)
        defjam_story_randomizer_ai_stats(g_ebx, g_edi, MEM32(g_esp + 16));
    sub_000C8A30_gen();
}

/* Owned motion descriptors and generation boundaries. Real entry points retain
 * direct-call coverage after re-lift; native retail branches remain delegated. */
extern void sub_0003E170_gen(void);
extern int defjam_fighter_caf_audio(uint32_t input);
void sub_0003E170(void) {
    defjam_fighter_voice_select(MEM32(g_esp + 4));
    if (!defjam_fighter_caf_audio(MEM32(g_esp + 4)) && !defjam_fighter_motion_audio(MEM32(g_esp + 4))) sub_0003E170_gen();
    defjam_fighter_voice_restore();
}
extern void sub_0003DB00_gen(void);
void sub_0003DB00(void) {
    if (!defjam_fighter_voice_load(MEM32(g_esp + 4))) sub_0003DB00_gen();
}

/* Read-only, opt-in cinematic speech timing. The original event and dispatch
 * bodies always run unchanged. Recorder events use the same host clock as
 * presented-pose observations; they do not claim device playback timestamps.
 * A bounded trace captures the event59 callback and the nested native dispatch
 * separately, without replacing resources or changing either animation clock.
 */
static int cinematic_speech_trace(void) {
    const char *on = getenv("RECOMP_CAF_SPEECH_TRACE");
    return on && !strcmp(on, "1");
}
static void cinematic_speech_event(const char *phase, uint32_t slot,
                                   uint32_t caller, uint32_t result) {
    char fields[320];
    if (slot >= 4) return;
    snprintf(fields, sizeof fields,
        "\"phase\":\"%s\",\"slot\":%u,\"caller\":%u,\"result\":%u,"
        "\"stream_handle\":%u,\"event_seen\":%u,\"suppressed\":%u",
        phase, slot, caller, result, MEM32(0x331E90 + 4 * slot),
        MEM8(0x3403BC + 0x64 * slot), MEM8(0x340540));
    recorder_event("cinematic_speech", fields);
}
extern void sub_00034CF0_gen(void);
void sub_00034CF0(void) {
    static unsigned observations;
    int trace = cinematic_speech_trace() && observations < 32;
    uint32_t slot = 4, caller = 0;
    if (trace) {
        /* The native callback immediately reads this same participant value. */
        slot = MEM32(MEM32(g_esp + 8)); caller = MEM32(g_esp);
        ++observations;
        cinematic_speech_event("event_enter", slot, caller, 0);
    }
    sub_00034CF0_gen();
    if (trace) cinematic_speech_event("event_return", slot, caller, g_eax);
}
extern void sub_0001D1F0_gen(void);
void sub_0001D1F0(void) {
    static unsigned observations;
    int trace = cinematic_speech_trace() && observations < 32;
    uint32_t slot = 4, caller = 0;
    if (trace) {
        slot = MEM32(g_esp + 4); caller = MEM32(g_esp); ++observations;
        cinematic_speech_event("dispatch_enter", slot, caller, 0);
    }
    sub_0001D1F0_gen();
    if (trace) cinematic_speech_event("dispatch_return", slot, caller, g_eax & 255u);
}

extern void sub_00135CB0_gen(void);
void sub_00135CB0(void) {
    uint32_t family = MEM32(g_esp + 4), voice = MEM32(g_esp + 8);
    sub_00135CB0_gen();
    defjam_fighter_voice_observe(family, voice, g_eax);
}
extern void sub_001A47B0_gen(void);
void sub_001A47B0(void) {
    defjam_fighter_motion_register(g_eax);
    sub_001A47B0_gen();
}
extern void sub_00089310_gen(void);
void sub_00089310(void) {
    uint32_t manager = g_ecx;
    defjam_fighter_motion_release(g_ecx);
    defjam_fighter_cinematic_cache_release(g_ecx);
    sub_00089310_gen();
    defjam_fighter_finishers_release(manager); /* Provider no longer owns the mask. */
    defjam_fighter_film_release();
    defjam_fighter_cpu_released();
    /* Pause-menu Quit reaches CLogic teardown without front-end Game.Quit.
     * Retained selection can thaw only after native destruction and all owned
     * motion/film/pool lifetime checks above have completed. */
    defjam_fighter_match_unloaded();
}
extern void sub_000A02E0_gen(void);
void sub_000A02E0(void) {
    uint32_t address = g_esp + 8, bank = MEM32(address);
    MEM32(address) = defjam_fighter_animation_bank(bank, defjam_fighter_motion_bank(bank));
    sub_000A02E0_gen();
    MEM32(address) = bank; /* Native ret8 owns stack cleanup. */
}
extern void defjam_fighter_caf_actor_stats(uint32_t actor);
extern void sub_001B2090_gen(void);
void sub_001B2090(void) {
    uint32_t actor = MEM32(g_esp + 4);
    if (!defjam_fighter_motion_parameters(actor)) sub_001B2090_gen();
    defjam_fighter_caf_actor_stats(actor);
}
extern void sub_001B4930_gen(void);
void sub_001B4930(void) {
    if (!defjam_fighter_motion_state(MEM32(g_esp + 4), MEM32(g_esp + 8), MEM32(g_esp + 12))) sub_001B4930_gen();
}
extern void sub_001B4BA0_gen(void);
void sub_001B4BA0(void) {
    if (!defjam_fighter_motion_present(MEM32(g_esp + 4), MEM32(g_esp + 8))) sub_001B4BA0_gen();
}
extern void sub_001A7F30_gen(void);
void sub_001A7F30(void) {
    if (!defjam_fighter_motion_frame(g_ecx)) sub_001A7F30_gen();
}
extern void sub_001B2C60_gen(void);
void sub_001B2C60(void) {
    if (!defjam_fighter_motion_scale()) sub_001B2C60_gen();
}
extern void sub_001A8180_gen(void);
extern void defjam_fighter_caf_finishers(void);
void sub_001A8180(void) {
    FighterCombatMoves moves = {0};
    defjam_fighter_caf_finishers();
    defjam_fighter_combat_moves(&moves, 0);
    if (!defjam_fighter_motion_blazin_mask()) sub_001A8180_gen();
    defjam_fighter_combat_moves(&moves, 1);
}

/* Preserve native normalization math while avoiding its fixed model-ID table
 * during validated fighter research runs. Both direct and indirect calls must
 * reach these real entry points; lookup-only interception is insufficient. */
extern void sub_001813E0_gen(void);
void sub_001813E0(void) {
    if (!defjam_fighter_ui_normalize(MEM32(g_esp + 4))) sub_001813E0_gen();
}
extern void sub_0017F080_gen(void);
void sub_0017F080(void) {
    if (!defjam_fighter_ui_model_batch(MEM32(g_esp + 4), g_ebx, g_ecx)) {
        sub_0017F080_gen(); return;
    }
    g_eax = 0; g_ecx = 0; g_esp += 4;
}

/* Local R&D custom-name fallback. The original lookup owns retail/language
 * precedence; direct callers reach this wrapper through the v0.16 lifter. */
extern void sub_00045180_gen(void);
void sub_00045180(void)
{
    uint32_t text = pc_restart_match_pause_text(MEM32(g_esp));
    if (text) { g_eax = text; g_esp += 8; return; } /* ret 4 */
    uint32_t key = MEM32(g_esp + 4), self = g_ecx;
    sub_00045180_gen();
    g_eax = defjam_fighter_localized(key, g_eax, self);
    g_eax = clothing_localized(key, g_eax);   /* custom clothing names, src/patches/clothing.c */
}

/* The front-end initializer installs the Character SOD owner at 0x00341540.
 * Retire any previous validation even if the native allocation is reused. */
void sub_00054A30_enter(void)
{
    defjam_fighter_database_reset();
}

/* Packed Character handles cross a stable identity boundary here. Other SOD
 * tables retain the original implementation and tuple/sentinel behavior. */
extern void sub_000BE870_gen(void);
void sub_000BE870(void)
{
    uint32_t database = g_ecx, output = MEM32(g_esp + 4), table = MEM32(g_esp + 8);
    sub_000BE870_gen();
    defjam_fighter_handle_produced(database, table, output);
}
extern void sub_000BE760_gen(void);
void sub_000BE760(void)
{
    uint32_t argument = g_esp + 8, original = MEM32(argument), output = MEM32(g_esp + 4);
    uint32_t handle = original, caller = MEM32(g_esp);
    /* The two GetNextMatch Character lookups feed the full and compact
     * opponent cards. The Match identifier and progression stay authored. */
    if (caller == 0x00061782u || caller == 0x00060E44u)
        handle = defjam_story_randomizer_preview(g_esi, g_ecx, original);
    if (defjam_fighter_native_record(g_ecx, output, handle)) {
        g_eax = output; g_esp += 16; return; /* Original typed result and ret 12. */
    }
    MEM32(argument) = defjam_fighter_native_handle(handle);
    sub_000BE760_gen();
    MEM32(argument) = original;
}

/* Native menu producers keep their original filtering and retail context
 * ordering. Partition only the completed token list, never a shared roster
 * snapshot for a single participant. These wrappers are inactive normally. */
extern void sub_00053A10_gen(void);
void sub_00053A10(void)
{
    uint32_t entries = MEM32(g_esp + 4), count = MEM32(g_esp + 8);
    sub_00053A10_gen();
    defjam_fighter_order(MEM32(0x00341540u), entries, count, "Game.GetCharacterList");
}

extern void sub_00047BC0_gen(void);
void sub_00047BC0(void)
{
    uint32_t self = g_ecx;
    sub_00047BC0_gen();
    MEM32(self + 4) = defjam_fighter_filter_banks(0x003A07B0u, MEM32(self + 4));
    defjam_fighter_order(MEM32(self + 0x2C), 0x003A07B0u, MEM32(self + 4), "GameMode");
}

/* Standalone CAFs retain their fully initialized native participant contexts;
 * the debug cp_def XML path cannot supply an independent fighter recipe. */
extern int defjam_fighter_caf_context(uint32_t service, uint32_t participant, uint32_t *output);
extern void sub_0001E410_gen(void);
void sub_0001E410(void)
{
    uint32_t context;
    uint32_t participant = MEM32(g_esp + 4);
    if (defjam_fighter_caf_context(g_ecx, participant, &context) ||
        battle_cpu_model_context(g_ecx, participant, &context)) {
        g_eax = context; g_esp += 8; return; /* Original ret4. */
    }
    sub_0001E410_gen();
}
extern int defjam_fighter_caf_visual(uint32_t visual, uint32_t participant, int apply);
extern void sub_000994C0_gen(void);
void sub_000994C0(void)
{
    if (defjam_fighter_caf_visual(g_ecx, 0, 0)) { g_esp += 4; return; }
    sub_000994C0_gen();
}
extern void sub_0009D0E0_gen(void);
void sub_0009D0E0(void)
{
    if (defjam_fighter_caf_visual(g_ecx, MEM32(g_esp + 4), 1)) { g_esp += 8; return; }
    sub_0009D0E0_gen();
}

extern void sub_00020270_gen(void);
void sub_00020270(void)
{
    uint32_t self = g_ecx, handle = MEM32(g_esp + 4), fighters = MEM32(g_esp + 12);
    uint32_t original[4], changed = 0, variants = 0, original_variants = 0;
    /* C1240 holds the Story run module in ESI at this call. The Battle
     * builder is a different caller and never enters the randomizer. */
    if (MEM32(g_esp) == 0x000C18FCu) {
        variants = MEM32(g_esp + 28);
        changed = defjam_story_randomizer_apply(self, g_esi, fighters, MEM32(g_esp + 16), variants, original);
        if (changed) {
            /* A Story outfit number belongs to the authored fighter. Passing
             * it on would also select a different native AI identity. */
            original_variants = MEM32(variants);
            for (unsigned slot = 0; slot < 4; ++slot)
                if (changed & (1u << slot))
                    MEM8(variants + slot) = 0;
        }
    }
    BattleCpuBindings bindings;
    int cpu_profiles = MEM32(g_esp) == 0x000472CAu && battle_cpu_bind_profiles(self, &bindings);
    sub_00020270_gen();
    if (cpu_profiles)
        battle_cpu_restore_profiles(self, &bindings);
    defjam_fighter_materialized(self, handle);
    defjam_fighter_match_setup(self, fighters);
    if (changed) {
        MEM32(variants) = original_variants;
        for (unsigned slot = 0; slot < 4; ++slot)
            if (changed & (1u << slot))
                MEM32(fighters + 4 * slot) = original[slot];
    }
}

extern void sub_0001E8F0_gen(void);
void sub_0001E8F0(void)
{
    if (djtt_native_hub_isolate_profile_result(g_ecx, MEM32(g_esp), MEM32(g_esp + 4))) {
        SET_LO8(g_eax, 0xff);
        g_esp += 8;
        return;
    }
    uint32_t site = MEM32(g_esp);
    /* Native voice and model construction also look up the created fighter.
     * Keep the CPU profile out of the lookup used to award Battle progression. */
    if (site == 0x0003E261u || site == 0x0008B8B4u) {
        int profile = battle_cpu_match_profile(g_ecx, MEM8(g_esp + 4));
        if (profile >= 0) {
            g_eax = (g_eax & ~0xFFu) | (uint32_t)profile;
            g_esp += 8;
            return;
        }
    }
    sub_0001E8F0_gen();
}

extern void sub_000462C0_gen(void);
void sub_000462C0(void)
{
    sub_000462C0_gen();
    defjam_fighter_match_finished();
}

/* Bound the original fixed Options set before loading, insertion and staging.
 * Expansion cannot ship until its companion persistence is connected. */
extern void sub_000144B0_gen(void);
void sub_000144B0(void) {
    uint32_t self = g_ecx;
    sub_000144B0_gen();
    defjam_fighter_settings_bound(self);
}
/* Custom Story clothing (src/patches/clothing.c). The clothing state set is filled from the
 * database: added rows stay out of it. Its methods answer for the added rows' keys here (the
 * game's own methods would read and write past the save's fixed state block). */
extern void sub_000151C0_gen(void);
void sub_000151C0(void) { uint32_t set = g_ecx; sub_000151C0_gen(); clothing_after_build(set); }
extern void sub_00017260_gen(void);
void sub_00017260(void) {
    uint32_t r;
    if (clothing_set_call(CLOTHING_GET, g_ecx, MEM32(g_esp + 4), 0, 0, &r)) { g_eax = r; g_esp += 8; return; }
    sub_00017260_gen();
}
extern void sub_000173A0_gen(void);
void sub_000173A0(void) {
    uint32_t r;
    if (clothing_set_call(CLOTHING_SET, g_ecx, MEM32(g_esp + 4), MEM8(g_esp + 8), 0, &r)) { g_esp += 12; return; }
    sub_000173A0_gen();
}
extern void sub_00017410_gen(void);
void sub_00017410(void) {
    uint32_t r;
    if (clothing_set_call(CLOTHING_OR_ALL, g_ecx, MEM32(g_esp + 4), MEM32(g_esp + 8), MEM8(g_esp + 12), &r)) { g_esp += 16; return; }
    sub_00017410_gen();
}
extern void sub_00017310_gen(void);
void sub_00017310(void) {
    uint32_t r;
    if (clothing_set_call(CLOTHING_ANY, g_ecx, MEM32(g_esp + 4), 0, 0, &r)) { g_eax = r; g_esp += 8; return; }
    sub_00017310_gen();
}
extern void sub_00017480_gen(void);
void sub_00017480(void) {
    uint32_t r;
    if (clothing_set_call(CLOTHING_OR, g_ecx, MEM32(g_esp + 4), MEM8(g_esp + 8), 0, &r)) { g_esp += 12; return; }
    sub_00017480_gen();
}
extern void sub_000174D0_gen(void);
void sub_000174D0(void) {
    uint32_t r;
    if (clothing_set_call(CLOTHING_CLEAR, g_ecx, MEM32(g_esp + 4), MEM8(g_esp + 8), 0, &r)) { g_esp += 12; return; }
    sub_000174D0_gen();
}
extern void sub_000168E0_gen(void);
void sub_000168E0(void) { uint32_t set = g_ecx, state = MEM8(g_esp + 4); sub_000168E0_gen(); clothing_set_all(set, state); }
/* A profile row is copied into a save (cdecl (name, row); the copy is made before it returns)
 * and copied in from one: saves keep only retail clothing (src/patches/clothing.c). */
extern void sub_000D23B0_gen(void);
void sub_000D23B0(void) { clothing_before_save(MEM32(g_esp + 8)); sub_000D23B0_gen(); clothing_after_save(); }
extern void sub_000156D0_gen(void);
void sub_000156D0(void) { clothing_before_row_load(); sub_000156D0_gen(); clothing_after_row_load(); }
/* Sets up a profile slot (this = slot + 0x177C), for a load and for a new hero (sub_00016240). */
extern void sub_000148B0_gen(void);
void sub_000148B0(void) { clothing_slot_init(g_ecx); sub_000148B0_gen(); }
extern void sub_00016810_gen(void);
void sub_00016810(void) {
    defjam_fighter_unlock_inserting(g_ecx);
    sub_00016810_gen();
}
extern void sub_000D2300_gen(void);
void sub_000D2300(void) {
    defjam_fighter_settings_saving();
    sub_000D2300_gen();
    defjam_fighter_settings_saved();
}
/* Observe the game's own save writes and closes; nothing here changes them. A file
 * that was written and not yet closed is a save in progress, and closing the window
 * waits for it (src/hooks/save_activity.c). */
extern void sub_001F8D61_gen(void);
void sub_001F8D61(void) {
    uint32_t handle = MEM32(g_esp + 4);
    static int close_test = -1;
    save_activity_write(handle);
    sub_001F8D61_gen();
    /* RECOMP_TEST_CLOSE_DURING_SAVE=1: press the window's close button during the first
     * save write, so a run shows the close waiting for the file to be closed. */
    if (close_test < 0) {
        const char *value = getenv("RECOMP_TEST_CLOSE_DURING_SAVE");
        close_test = value && *value && strcmp(value, "0");
    }
    if (close_test == 1) {
        close_test = 2;
        fprintf(stderr, "[SAVES-TEST] closing the window during a save write (handle %08X)\n", handle);
        host_request_close();
    }
}
extern void sub_001F694D_gen(void);
void sub_001F694D(void) {
    uint32_t handle = MEM32(g_esp + 4);
    sub_001F694D_gen();
    save_activity_close(handle);
}
extern void sub_0001E700_gen(void);
void sub_0001E700(void) {
    sub_0001E700_gen();
}

extern void sub_000558E0_gen(void);
void sub_000558E0(void) {
    uint32_t stack = g_esp, arguments = MEM32(stack + 4);
    uint32_t selection = defjam_fighter_controller_submission(arguments);
    if (selection == UINT32_MAX) { sub_000558E0_gen(); return; }
    /* Keep all original command strings immutable. A complete temporary native
     * call frame owns the rewritten vector and text above the callee's stack. */
    g_esp -= 64;
    MEM32(g_esp) = MEM32(stack);
    MEM32(g_esp + 4) = g_esp + 16; MEM32(g_esp + 8) = MEM32(stack + 8);
    for (uint32_t i = 0; i < 4; ++i) MEM32(g_esp + 16 + i * 4) = MEM32(arguments + i * 4);
    MEM32(g_esp + 24) = g_esp + 32;
    /* Native bank keys are three digits, including a fork's moved banks (up to 127). */
    MEM8(g_esp + 32) = (uint8_t)('0' + selection / 100 % 10);
    MEM8(g_esp + 33) = (uint8_t)('0' + selection / 10 % 10);
    MEM8(g_esp + 34) = (uint8_t)('0' + selection % 10);
    MEM8(g_esp + 35) = 0;
    sub_000558E0_gen();
    g_esp = stack + 12; /* Native thiscall ret 8. */
}

/* Controller.ControllerSelect (Choose Teams) is reached through the script table, so
 * this wrapper sees every call. A custom fighter's logical id (+1) becomes its
 * participant bank's (+1), as ControllerSetup does above. */
extern void sub_00055A20(void);
static void team_select_wrap(void) {
    uint32_t stack = g_esp, arguments = MEM32(stack + 4);
    battle_cpu_team_selection(arguments);
    uint32_t value = defjam_fighter_team_selection(arguments);
    if (value == UINT32_MAX) { sub_00055A20(); return; }
    g_esp -= 64;
    MEM32(g_esp) = MEM32(stack);
    MEM32(g_esp + 4) = g_esp + 16; MEM32(g_esp + 8) = MEM32(stack + 8);
    for (uint32_t i = 0; i < 4; ++i) MEM32(g_esp + 16 + i * 4) = MEM32(arguments + i * 4);
    MEM32(g_esp + 24) = g_esp + 32;
    MEM8(g_esp + 32) = (uint8_t)('0' + value / 100 % 10); MEM8(g_esp + 33) = (uint8_t)('0' + value / 10 % 10);
    MEM8(g_esp + 34) = (uint8_t)('0' + value % 10); MEM8(g_esp + 35) = 0;
    sub_00055A20();
    g_esp = stack + 12; /* Native thiscall ret 8. */
}

/* Match-summary fid and GetMatchInfo participant fields are UI identities.
 * Adapt only these verified formatter callsites after their native byte reads.
 * Venue, mode, other fields, gameplay and the created sentinel stay native. */
extern void sub_0005F810_gen(void);
void sub_0005F810(void) {
    uint32_t stack = g_esp, value = MEM32(stack + 8), adapted = value;
    if (MEM32(stack) == 0x00065653u && MEM32(stack + 4) == 0x00298C70u)
        adapted = defjam_fighter_result_identity(g_ebx, value);
    else if (MEM32(stack) == 0x00046DA9u) {
        uint32_t story = defjam_story_randomizer_loading_identity(MEM32(stack + 4));
        adapted = story == UINT32_MAX ? defjam_fighter_loading_identity(value) : story;
    }
    if (adapted == value) { sub_0005F810_gen(); return; }
    g_esp -= 16;
    MEM32(g_esp) = MEM32(stack); MEM32(g_esp + 4) = MEM32(stack + 4); MEM32(g_esp + 8) = adapted;
    sub_0005F810_gen();
    g_esp = stack + 12;
}
#include "patches/cinema_timing.h"
#include "hooks/djtt_pose_trace.h"
#include "hooks/djtt_combat_capture.h"
#include "hooks/djtt_meter_stream.h"
#include "hooks/djtt_narration_audio.h"

/* Venue-only boundaries. The campaign input and setup observer at 0x20270
 * stays on its existing path. */
extern void djtt_venue_request_enter(void);
extern void djtt_venue_setup_enter(void);
extern void djtt_venue_battle_list_reset(void);
extern void djtt_venue_battle_list_next(void);
extern void djtt_venue_score_item(void);
extern void djtt_venue_score_begin(void);
extern void djtt_venue_inferno_record(void);
extern uint32_t djtt_venue_load_request(void);
extern void djtt_venue_load_observed(uint32_t path);

void sub_000461C0_enter(void) { djtt_venue_request_enter(); }
void sub_0001E280_enter(void) { djtt_venue_setup_enter(); }
void sub_00046B10_enter(void) { djtt_venue_battle_list_reset(); }
void sub_00064DB0_enter(void) { djtt_venue_score_item(); }
void sub_00065AA0_enter(void) { djtt_venue_score_begin(); }

extern void sub_00090260_gen(void);
void sub_00090260(void)
{
    sub_00090260_gen();
    djtt_venue_inferno_record();
}

extern void sub_00046B50_gen(void);
void sub_00046B50(void)
{
    sub_00046B50_gen();
    djtt_venue_battle_list_next();
}

extern void sub_001E46E0_gen(void);
void sub_001E46E0(void)
{
    uint32_t path = djtt_venue_load_request();
    sub_001E46E0_gen();
    djtt_venue_load_observed(path);
}

/* Read-only boundaries; originals perform all guest mutations. */
extern void sub_001BC8E0_gen(void);
void sub_001BC8E0(void)
{
    DjttMeterObservation o;uint32_t a[6]={MEM32(g_esp+4),0,0,0,0,0};
    int sampled=djtt_meter_stream_begin(&o,14,MEM32(g_esp),a);
    sub_001BC8E0_gen();if(sampled)djtt_meter_stream_end(&o,g_eax);
}

extern void sub_001BE7D0_gen(void);
void sub_001BE7D0(void)
{
    DjttMeterObservation o;uint32_t a[6]={MEM32(g_esp+4),0,0,0,0,0};
    int sampled=djtt_meter_stream_begin(&o,11,MEM32(g_esp),a);
    sub_001BE7D0_gen();if(sampled)djtt_meter_stream_end(&o,g_eax);
}
extern void sub_001C24D0_gen(void);
void sub_001C24D0(void)
{
    DjttMeterObservation o;uint32_t a[6]={MEM32(g_esp+4),MEM32(g_esp+8),MEM32(g_esp+12),0,0,0};
    int sampled=djtt_meter_stream_begin(&o,12,MEM32(g_esp),a);
    sub_001C24D0_gen();if(sampled)djtt_meter_stream_end(&o,g_eax);
}
extern void sub_001BE7F0_gen(void);
void sub_001BE7F0(void)
{
    DjttMeterObservation o;uint32_t a[6]={MEM32(g_esp+4),0,0,0,0,0};
    int sampled=djtt_meter_stream_begin(&o,13,MEM32(g_esp),a);
    sub_001BE7F0_gen();if(sampled)djtt_meter_stream_end(&o,g_eax);
}
extern void sub_001A53E0_gen(void);
void sub_001A53E0(void)
{
    DjttMeterObservation o;uint32_t a[6]={MEM32(g_esp+4),0,0,0,0,0};
    int sampled=djtt_meter_stream_begin(&o,3,MEM32(g_esp),a);
    sub_001A53E0_gen();if(sampled)djtt_meter_stream_end(&o,g_eax);
}
extern void sub_001A5490_gen(void);
void sub_001A5490(void)
{
    DjttMeterObservation o;uint32_t a[6]={MEM32(g_esp+4),0,0,0,0,0};
    int sampled=djtt_meter_stream_begin(&o,4,MEM32(g_esp),a);
    sub_001A5490_gen();if(sampled)djtt_meter_stream_end(&o,g_eax);
}
extern void sub_001BDAE0_gen(void);
void sub_001BDAE0(void)
{
    DjttMeterObservation o;uint32_t a[6]={MEM32(g_esp+4),0,0,0,0,0};
    int sampled=djtt_meter_stream_begin(&o,5,MEM32(g_esp),a);
    sub_001BDAE0_gen();if(sampled)djtt_meter_stream_end(&o,g_eax);
}
extern void sub_001BDB60_gen(void);
void sub_001BDB60(void)
{
    DjttMeterObservation o;uint32_t a[6]={g_ecx,0,0,0,0,0};
    int sampled=djtt_meter_stream_begin(&o,6,MEM32(g_esp),a);
    sub_001BDB60_gen();if(sampled)djtt_meter_stream_end(&o,g_eax);
}
extern void sub_001A55C0_gen(void);
void sub_001A55C0(void)
{
    DjttMeterObservation o;uint32_t a[6]={MEM32(g_esp+4),0,0,0,0,0};
    int sampled=djtt_meter_stream_begin(&o,7,MEM32(g_esp),a);
    sub_001A55C0_gen();if(sampled)djtt_meter_stream_end(&o,g_eax);
}
extern void sub_001D1990_gen(void);
void sub_001D1990(void)
{
    DjttMeterObservation o;uint32_t a[6]={g_esi,g_edi,0,0,0,0};
    int sampled=djtt_meter_stream_begin(&o,8,MEM32(g_esp),a);
    sub_001D1990_gen();if(sampled)djtt_meter_stream_end(&o,g_eax);
}
extern void sub_001A5DD0_gen(void);
void sub_001A5DD0(void)
{
    DjttMeterObservation o;uint32_t a[6];
    for(unsigned i=0;i<6;++i)a[i]=MEM32(g_esp+4+4*i);
    int sampled=djtt_meter_stream_begin(&o,10,MEM32(g_esp),a);
    sub_001A5DD0_gen();if(sampled)djtt_meter_stream_end(&o,g_eax);
}
extern void sub_001A5910_gen(void);
void sub_001A5910(void)
{
    DjttMeterObservation o;
    uint32_t arguments[6];
    for(unsigned i=0;i<6;++i)arguments[i]=MEM32(g_esp+4+4*i);
    int sampled=djtt_meter_stream_begin(&o,1,MEM32(g_esp),arguments);
    sub_001A5910_gen();
    if(sampled)djtt_meter_stream_end(&o,g_eax);
}
extern void sub_001A5190_gen(void);
void sub_001A5190(void)
{
    DjttCombatObservation o;
    DjttMeterObservation meter;
    uint32_t actor=MEM32(g_esp+4);
    uint32_t arguments[6]={actor,MEM32(g_esp+8),0,0,0,0};
    int meter_sampled=djtt_meter_stream_begin(&meter,2,MEM32(g_esp),arguments);
    int sampled=djtt_combat_capture_begin(&o,7,actor,0,actor+0xF50,MEM32(g_esp),MEM32(g_esp+8));
    sub_001A5190_gen();
    if(sampled)djtt_combat_capture_end(&o,g_eax);
    if(meter_sampled)djtt_meter_stream_end(&meter,g_eax);
}
extern void sub_001BCDD0_gen(void);
extern void sub_001BC900_gen(void);
extern void sub_001BCAE0_gen(void);
extern void sub_001A6870_gen(void);
extern void sub_001BCA50_gen(void);
void sub_001BCA50(void)
{
    DjttCombatObservation o;
    int sampled=djtt_combat_capture_begin(&o,6,MEM32(g_esp+4),0,0,MEM32(g_esp),0);
    sub_001BCA50_gen();
    if(sampled)djtt_combat_capture_end(&o,g_eax);
}
extern void sub_001C6CD0_gen(void);
void sub_001C6CD0(void)
{
    DjttCombatObservation o;
    uint32_t actor=MEM32(g_esp+4);
    int sampled=djtt_combat_capture_begin(&o,5,actor,MEM32(g_esp+8),actor+0xF50,MEM32(g_esp),MEM32(g_esp+12));
    sub_001C6CD0_gen();
    if(sampled)djtt_combat_capture_end(&o,g_eax);
}
void sub_001BCDD0(void)
{
    DjttCombatObservation o;
    int sampled=djtt_combat_capture_begin(&o,1,MEM32(g_esp+4),MEM32(g_esp+8),MEM32(g_esp+12),MEM32(g_esp),0);
    sub_001BCDD0_gen();
    if(sampled)djtt_combat_capture_end(&o,g_eax);
}
void sub_001BC900(void)
{
    DjttCombatObservation o;
    int sampled=djtt_combat_capture_begin(&o,2,MEM32(g_esp+4),0,MEM32(g_esp+12),MEM32(g_esp),MEM32(g_esp+8));
    sub_001BC900_gen();
    if(sampled)djtt_combat_capture_end(&o,g_eax);
}
void sub_001BCAE0(void)
{
    DjttCombatObservation o;
    int sampled=djtt_combat_capture_begin(&o,4,MEM32(g_esp+4),0,MEM32(g_esp+8),MEM32(g_esp),0);
    sub_001BCAE0_gen();
    if(sampled)djtt_combat_capture_end(&o,g_eax);
}
void sub_001A6870(void)
{
    DjttCombatObservation o;
    int sampled=djtt_combat_capture_begin(&o,3,MEM32(g_esp+4),0,0,MEM32(g_esp),MEM32(g_esp+8));
    sub_001A6870_gen();
    if(sampled)djtt_combat_capture_end(&o,g_eax);
}

/* DJTT seam investigation: optional read-only trace or bounded host-clip
 * selection. Preserve nested context and caller argument slots. */
extern void sub_0009ECB0_gen(void);
extern void sub_00023FF0_gen(void);
static HOST_TLS djtt_pose_context s_djtt_pose_context;
void sub_0009ECB0(void)
{
    if (!djtt_pose_trace_enabled()) { sub_0009ECB0_gen(); return; }
    djtt_pose_context saved = s_djtt_pose_context;
    uint32_t stack = g_esp;
    memset(&s_djtt_pose_context, 0, sizeof s_djtt_pose_context);
    s_djtt_pose_context.context = g_ecx;
    s_djtt_pose_context.mode = MEM32(g_esp + 4);
    s_djtt_pose_context.index = MEM32(g_esp + 8);
    s_djtt_pose_context.time_bits = MEM32(g_esp + 12);
    int forced = djtt_pose_playback_begin(&s_djtt_pose_context, stack);
    sub_0009ECB0_gen();
    djtt_pose_playback_finish(&s_djtt_pose_context);
    if (forced) {
        MEM32(stack+4) = s_djtt_pose_context.original_mode;
        MEM32(stack+8) = s_djtt_pose_context.original_index;
        MEM32(stack+12) = s_djtt_pose_context.original_time_bits;
    }
    s_djtt_pose_context = saved;
}
void sub_00023FF0(void)
{
    if (!djtt_pose_trace_enabled()) { sub_00023FF0_gen(); return; }
    uint32_t model = g_ecx, caller = MEM32(g_esp), pose = MEM32(g_esp + 8);
    sub_00023FF0_gen();
    if (caller == 0x9ECFEu)
        djtt_pose_trace_sample(&s_djtt_pose_context, model, pose);
}

/* Crowd test controls (src/hooks/crowd_control.c, RECOMP_TEST_CROWD; off unless set). */
void defjam_crowd_match_start(void);
void defjam_crowd_update(void);
void defjam_crowd_seed(uint32_t generator, uint32_t stack);
void defjam_crowd_step(void);

/* Read-only probes use the lifter's universal entry hooks. They do not alter
 * guest registers, stack, memory or the generated body. Off in normal play. */
void sub_001A4A30_enter(void) { defjam_test_update(); }
void sub_001A5DD0_enter(void)
{
    if (defjam_test_observations_enabled())
        defjam_test_hit(MEM32(g_esp + 4), MEM32(g_esp + 8), MEM32(g_esp));
}
void sub_001A50B0_enter(void)
{
    if (defjam_test_observations_enabled())
        defjam_test_health_begin(MEM32(g_esp + 4), MEM32(g_esp));
    cheats_health_change();     /* [cheats] infinite_health, no_regen (src/patches/cheats.c) */
}
void sub_001A6870_enter(void)
{
    if (defjam_test_observations_enabled())
        defjam_test_health_notify(MEM32(g_esp + 4), MEM32(g_esp + 8));
}
/* Widescreen: a fight HUD is up (src/patches/widescreen.c). The four fighter
 * slots the fight camera reads (0x340D70, stride 0xC8; a slot counts when set
 * and bit 3 of +0xC0 is clear): with 3 or 4 fighters the HUD has bottom rows. */
static int s_ws_hud_live;      /* the simulation step ran since the match last left a fighting state */
static void ws_hud_heartbeat(void)
{
    extern void nv2a_ws_hud_heartbeat(int bottom_rows);
    uint32_t i, fighters = 0;
    for (i = 0; i < 4; i++)
        if (MEM32(0x340D70 + i * 0xC8) != 0 && (MEM8(0x340D70 + i * 0xC8 + 0xC0) & 8) == 0)
            fighters++;
    nv2a_ws_hud_heartbeat(fighters >= 3);
}
/* Match telemetry (src/hooks/test_telemetry.c): the fight's simulation step,
 * match set-up, the result recorder and the random number generator's seeding.
 * Read-only, except that RECOMP_TEST_RNG_SEED replaces the seed argument. */
void sub_00087700_enter(void)
{
    photo_mode_simulation_step();
    if (!s_ws_hud_live)
        pc_speech_subs_reset();
    defjam_crowd_step();
    defjam_test_step();
    s_ws_hud_live = 1;
    ws_hud_heartbeat();
    cheats_fight_step();        /* [cheats] fight cheats (src/patches/cheats.c) */
}
/* The match's update (thiscall; the match at 0x349760, its state at +0x2D820).
 * Only states 5 and 8 run the simulation step above; any other state (intro,
 * special-move camera, match end) ends the live HUD. */
void sub_0008BE60_enter(void)
{
    uint32_t state = MEM32(g_ecx + 0x2D820);
    if (state != 5 && state != 8)
        s_ws_hud_live = 0;
}
/* A fight mode's per-frame tick: 0x79B60 in Battle (measured), 0x7A8F0 the other
 * mode built the same way (same match update and HUD calls; no route reaches it).
 * While the pause menu is open it skips the match update, so the step stops, but
 * it keeps running and the HUD stays on screen. Keep the widescreen HUD anchored
 * through a pause that began in a live fight (issue #95); otherwise no change. */
void sub_00079B60_enter(void) { if (s_ws_hud_live) ws_hud_heartbeat(); }
void sub_0007A8F0_enter(void) { if (s_ws_hud_live) ws_hud_heartbeat(); }
extern void sub_00079B60_gen(void);
void sub_00079B60(void)
{
    if (photo_mode_freeze(g_ecx)) {
        cheats_instant_ko_cancel();
        if (s_ws_hud_live) ws_hud_heartbeat();
        g_esp += 8; return; /* thiscall ret 4 */
    }
    pc_restart_match_tick(g_ecx, 0x2Cu);
    cheats_instant_ko_tick(g_ecx, 0x2Cu);
    sub_00079B60_gen();
}
extern void sub_0007A8F0_gen(void);
void sub_0007A8F0(void)
{
    if (photo_mode_freeze(g_ecx)) {
        cheats_instant_ko_cancel();
        if (s_ws_hud_live) ws_hud_heartbeat();
        g_esp += 8; return;
    }
    pc_restart_match_tick(g_ecx, 0x34u);
    cheats_instant_ko_tick(g_ecx, 0x34u);
    sub_0007A8F0_gen();
}
extern void sub_00079E40_gen(void);
void sub_00079E40(void) { photo_mode_render(g_ecx); sub_00079E40_gen(); }
/* The measured Battle screen uses 796A0; 79E40 belongs to the other screen
 * family. Route its indirect render callback without renaming the guest body. */
extern void sub_000796A0(void);
static void photo_battle_render(void) { photo_mode_render(g_ecx); sub_000796A0(); }
extern void sub_00079A50(void);
static void photo_battle_leave(void) { photo_mode_clear(); sub_00079A50(); }
/* These are the fight renderer's UI passes, after the world passes. Their
 * frame counters remain frozen too; other consumers of 6AFD0 are untouched. */
extern void sub_000B5AD0_gen(void);
void sub_000B5AD0(void)
{
    if (photo_mode_hide_hud()) { g_esp += 4; return; }
    sub_000B5AD0_gen();
}
extern void sub_000B70D0_gen(void);
void sub_000B70D0(void)
{
    if (photo_mode_hide_hud()) { g_esp += 4; return; }
    sub_000B70D0_gen();
}
extern void sub_0006AFD0_gen(void);
void sub_0006AFD0(void)
{
    if (photo_mode_hide_panel(g_ecx)) { g_esp += 4; return; }
    sub_0006AFD0_gen();
}
/* Observe Yes on our confirmation before the retail Quit handler. */
void sub_000CD0D0_enter(void)
{
    pc_restart_match_pause_button(g_ecx, MEM32(g_esp + 4));
}
void sub_0001B0B0_enter(void)
{
    if (pc_restart_match_pause_heading(MEM32(g_esp)))
        MEMF(g_esp + 12u) = 2.0f;
}
/* Native PauseTar quads, including the dimmer, are drawn here. Despite the
 * analysis category game_audio, this is the CCE60/CDDC0 pause object's paint.
 * Preserve its state and selection; suppress only this fight's owned object. */
extern void sub_000CE200_gen(void);
void sub_000CE200(void)
{
    if (photo_mode_hide_pause(g_ecx)) { g_esp += 4; return; }
    sub_000CE200_gen();
}
/* Root render continues through a pause. Guest calls must run here, never on
 * the GPU executor's frame-end/presentation callback (which has its own TLS). */
extern void sub_00077740_gen(void);
void sub_00077740(void)
{
    if (photo_mode_frame()) { g_esp += 4; return; }
    sub_00077740_gen();
}
/* DirectSound's AC'97 bus-master channel reset (the PCM and S/PDIF outputs; the
 * channel table at 0x27C4C8 holds 0x10 and 0x70). It writes RR, bit 1, to the
 * channel's control byte (0xFEC0011B or 0xFEC0017B), reads the byte back ONCE and
 * spins on that single read:
 *
 *     mov cl, [eax-0x13FFEF5] ; and cl, 2 ; L: test cl, cl ; jne L
 *
 * On hardware the controller has finished the reset before the read. Here the
 * toolkit's write trap (xbox_memory_layout.c, ac97_write_veh) clears RR when it
 * single-steps the faulting write, but while the page is open for one thread's
 * write, another guest thread's write lands without a fault, and its read-back
 * can still hold RR: that thread spins forever. Measured on the v1.3.0 candidate:
 * an untouched title screen's attract movie stalled after 8 to 12 loops on the
 * LLVM build (three runs out of three; the page was read-only and every RR bit
 * clear in the stalled process, the worker still spinning here), and not in 17
 * loops on MSVC or v1.2.4, which only makes the window less likely.
 *
 * The lifted body below is unchanged except at that read: the reset counts as
 * complete, as on hardware. */
extern void sub_00256A8C(void);
extern void sub_00267880(void);
extern void sub_00256AAE(void);
void sub_00267B3D(void)
{
    uint32_t ebp = g_ebp;   /* prologue saves caller's frame */
    PUSH32(g_esp, ebp);
    ebp = g_esp;
    g_ebp = ebp; g_seh_ebp = ebp;
    PUSH32(g_esp, g_ecx);
    PUSH32(g_esp, g_ecx);
    MEM32(ebp - 4) = MEM32(ebp - 4) & 0;
    PUSH32(g_esp, g_esi);
    g_esi = g_ecx;
    g_ecx = ebp - 8;
    g_ebp = ebp; g_seh_ebp = ebp;
    PUSH32(g_esp, 0x00267B51u); RECOMP_ABI_CALL(0x00256A8Cu, sub_00256A8C);   /* raise IRQL */
    g_eax = MEM32(g_esi);
    g_eax = MEM32(g_eax * 4 + 0x27C4C8);
    MEM8(g_eax - 0x13FFEF5u) = 2;                    /* RR: reset this channel's registers */
    g_eax = MEM32(g_esi);
    g_eax = MEM32(g_eax * 4 + 0x27C4C8);
    (void)MEM8(g_eax - 0x13FFEF5u);                  /* the title's single read-back ... */
    SET_LO8(g_ecx, 0);                               /* ... sees RR already clear, as on hardware */
    g_ecx = MEM32(g_esi + 0x1C);
    MEM32(g_eax - 0x13FFF00u) = g_ecx;               /* buffer descriptor list base */
    if (MEM32(g_esi) == 1) {
        g_eax = MEM32(g_esi + 0x28);
        MEM32(0xFEC0017Cu) = g_eax;
    }
    g_eax = MEM8(g_esi + 0x24);
    PUSH32(g_esp, 1);
    PUSH32(g_esp, 1);
    g_ecx = g_esi;
    PUSH32(g_esp, g_eax);
    g_eax = MEM8(g_esi + 0x25);
    PUSH32(g_esp, g_eax);
    g_ebp = ebp; g_seh_ebp = ebp;
    PUSH32(g_esp, 0x00267BA4u); RECOMP_ABI_CALL(0x00267880u, sub_00267880);
    g_ecx = ebp - 8;
    g_ebp = ebp; g_seh_ebp = ebp;
    PUSH32(g_esp, 0x00267BACu); RECOMP_ABI_CALL(0x00256AAEu, sub_00256AAE);   /* lower IRQL */
    POP32(g_esp, g_esi);
    g_esp = ebp;
    POP32(g_esp, ebp);                               /* leave */
    g_esp += 4;                                      /* ret */
}
void sub_001A4D90_enter(void) { defjam_fighter_combat_start(); photo_mode_clear(); defjam_test_match_start(); defjam_crowd_match_start(); cheats_match_start(); song_cursor_match_start(); pc_speech_subs_clear_match(); }
/* sub_0001D2C0 is the engine's internal sound/speech channel halt/reset function.
 * When called with argument 0 (channel 0), active speech audio is halted, so we
 * reset the active voice subtitle state to match. */
void sub_0001D2C0_enter(void)
{
    if (MEM32(g_esp + 4) == 0u)
        pc_speech_subs_reset();
}
/* Widescreen song notification (src/patches/widescreen.c, issue #118): the APT
 * movie loader (archive, name, &apt, &const), and the next step of the load,
 * which its only caller runs straight after it with the .apt data as its second
 * stack argument. */
void ws_apt_load_begin(uint32_t name);
void ws_apt_load_done(uint32_t apt);
void defjam_fighter_random_art_archive(uint32_t archive, uint32_t name);
void sub_001810B0_enter(void)
{
    uint32_t name = MEM32(g_esp + 8);
    ws_apt_load_begin(name);
    djtt_native_hub_apt_load(name);
    defjam_fighter_random_art_archive(MEM32(g_esp + 4), name);
}
void defjam_fighter_random_menu(uint32_t apt, uint32_t constants, uint32_t record);
void sub_00056F50_enter(void)
{
    uint32_t apt = MEM32(g_esp + 8);
    ws_apt_load_done(apt);
    /* This call site supplies the raw archive's APT, constants and live
     * loader record. The unrelated copy/assignment call does not. */
    if (MEM32(g_esp) == 0x0018201Au)
        defjam_fighter_random_menu(apt, MEM32(g_esp + 16), MEM32(g_esp + 20));
}

/* APT allocates its text records and deferred resource releases from this
 * descriptor. A full Beatbox builds two text fields per song in addition to
 * the front end's labels. In the stock 256-slot pool the last rows ran out of
 * records in sub_001801A0. Size both arrays before APT allocates them. */
void sub_00182950_enter(void)
{
    enum { STOCK_SLOTS = 256, EXPANDED_SLOTS = 320, OTHER_LABELS = 32 };
    if (pc_songs_rows() * 2 + OTHER_LABELS <= STOCK_SLOTS) return;
    uint32_t config = MEM32(g_esp + 0x14);
    if (MEM32(g_esp) != 0x00069FD8u || config != 0x002EAB78u ||
        MEM32(config + 4) != STOCK_SLOTS || MEM32(config + 8) != STOCK_SLOTS) return;
    MEM32(config + 4) = EXPANDED_SLOTS;
    MEM32(config + 8) = EXPANDED_SLOTS;
    if (getenv("RECOMP_SONGS_TRACE"))
        fprintf(stderr, "[SONGS] APT text and release arrays expanded to %u slots\n", (unsigned)EXPANDED_SLOTS);
}
/* DynamicLoader's ELF parser: the input descriptor's +0x10 is the raw header,
 * still before section fixup, relocation and vertex-buffer upload. */
void sub_00109F80_enter(void) {
    defjam_fighter_palette_input(g_ecx);
    defjam_fighter_model_input(g_ecx);
    menu_geometry_register(MEM32(g_ecx + 0x10));
}

/* ---- Story shops: no LOADING frame on an item change (issue #119) ------
 *
 * Changing an item in a shop, the Sketch Artist or the wardrobe ends with
 * CreatePlayer.ForceUpdate, whose callback (guest 0x0004A1A0) reconciles the
 * created player's parts and loads what changed. The part loaders
 * (0x000992E0, 0x0009A050, 0x0009AB90) announce a blocking load with event
 * 0xF0000038, and the observer registered for it (0x0005AF80) clears the frame,
 * draws the LOADING caption at the lower right, presents it and returns. On
 * the console the load came off the disc and the card was the feedback for
 * it; here it takes a few dozen milliseconds, so every item change flashes one
 * black LOADING frame over the 4:3 picture before the preview comes back.
 *
 * Within a ForceUpdate -- from its callback's entry until the game presents
 * its next ordinary frame -- the LOADING frame is skipped, so the preview
 * stays on screen until the new item is ready. The load, the event and its
 * other observers are untouched, and every other load keeps its card.
 * RECOMP_SHOP_LOADING_CARD=1 restores the card. */
static uint32_t s_presents;                     /* frames the game has presented */
static uint32_t s_refresh_at = 0xFFFFFFFFu;     /* s_presents when a ForceUpdate began */
void sub_00018DF0_enter(void) { s_presents++; }
void sub_0004A1A0_enter(void) { s_refresh_at = s_presents; }
extern void sub_0005AF80_gen(void);
void sub_0005AF80(void)
{
    static int keep = -1;
    if (keep < 0) {
        const char *e = getenv("RECOMP_SHOP_LOADING_CARD");
        keep = e && *e == '1';
    }
    if (!keep && s_refresh_at == s_presents) {
        static unsigned skipped;
        if (++skipped <= 4 || (skipped & (skipped - 1)) == 0)
            fprintf(stderr, "[SHOP] item refresh: LOADING frame skipped (%u so far)\n", skipped);
        g_esp += 4;     /* cdecl observer: consume the return address; the dispatcher pops its two args */
        return;
    }
    sub_0005AF80_gen();
}
void sub_001BC690_enter(void) { defjam_test_rng(g_esp); }
void sub_001AD220_enter(void) { defjam_test_ai_seed(g_esp); }
/* The seeding routine every generator of this kind goes through (thiscall). */
void sub_000AA0D0_enter(void) { defjam_test_generator_seed(g_ecx, g_esp); defjam_crowd_seed(g_ecx, g_esp); }
void sub_000C8820_enter(void) { defjam_test_logic_seed(g_ecx, g_esp); }
/* Every draw (RECOMP_TEST_DRAWS): the C runtime's rand, the match generator, and the two
 * wrappers the object-form generators are drawn through; then the background crowd's update. */
void sub_00200820_enter(void) { defjam_test_draw(1, MEM32(g_esp)); }
void sub_001BC6E0_enter(void) { defjam_test_draw(2, MEM32(g_esp)); }
void sub_000AA300_enter(void) { defjam_test_draw(g_ecx, MEM32(g_esp)); }
void sub_000AA340_enter(void) { defjam_test_draw(g_ecx, MEM32(g_esp)); }
void sub_000DB870_enter(void) { defjam_test_crowd_update(); defjam_crowd_update(); }
/* Story scenes (src/hooks/scene_launcher.c): the scene loader names every scene it loads, and
 * the mode system's update plays one on request (RECOMP_SCENE, the overlay) through the game's
 * own developer cinema mode. */
void sub_00073FD0_enter(void) { scene_launcher_loader_enter(); }
void sub_0002DFF0_enter(void) { scene_launcher_mode_enter(); }
/* The developer run module, rebuilt from the host (src/hooks/dev_module.c): the manager's tick
 * queues it on request; its methods are traced. RECOMP_DEV_MODULE; off unless set. */
/* Preserve one verified loaded native profile across the DJTT handoff's
 * cache invalidation; all profile body/stat/clothing/save bytes are untouched. */
extern void sub_000156A0_gen(void);
void sub_000156A0(void) {
    uint32_t profile=djtt_native_hub_keep_profile_cache(g_ecx,MEM32(g_esp));
    unsigned char loaded=profile?MEM8(profile+8):0;
    sub_000156A0_gen();
    if(profile)MEM8(profile+8)=loaded;
}
/* Read-only native campaign appearance tracing across asynchronous setup. */
void sub_00020270_enter(void) { djtt_native_hub_appearance_enter(0x00020270u,g_ecx,g_esp); }
void sub_000C1240_enter(void) { djtt_native_hub_appearance_enter(0x000C1240u,g_ecx,g_esp); }
void sub_000C1D70_enter(void) { djtt_native_hub_appearance_enter(0x000C1D70u,g_ecx,g_esp); }
extern void sub_0001E840_gen(void);
void sub_0001E840(void) {
    djtt_native_hub_appearance_enter(0x0001E840u,g_ecx,g_esp);
    if(djtt_native_hub_keep_battle_setup(0x0001E840u)){g_esp+=4;return;}
    sub_0001E840_gen();
}
extern void sub_0001EC50_gen(void);
void sub_0001EC50(void) {
    djtt_native_hub_appearance_enter(0x0001EC50u,g_ecx,g_esp);
    if(djtt_native_hub_keep_battle_setup(0x0001EC50u)){g_esp+=4;return;}
    sub_0001EC50_gen();
}
void sub_001A4F30_enter(void) { djtt_native_hub_appearance_enter(0x001A4F30u,g_ecx,g_esp); }
void sub_00077040_enter(void) {
    dev_module_manager_enter();cheats_game_tick();song_cursor_game_tick();djtt_native_hub_tick();
    if(djtt_narration_audio_enabled()) {
        /* Option.SetAnnouncerVolume's normalized speech setting and the
         * title-wide audio inhibit. Only this guest thread reads guest memory. */
        uint32_t bits=MEM32(0x0033EC20u);float gain;memcpy(&gain,&bits,sizeof gain);
        djtt_narration_audio_settings(gain,MEM8(0x00340540u)!=0);
    }
}
void sub_00077C40_enter(void) { dev_module_trace(1); }
void sub_00077A40_enter(void) { dev_module_trace(3); }
void sub_00077B20_enter(void) { dev_module_trace(4); }

/* v0.16 direct callers reach this wrapper too; retain the generated renderer.
 * No guest registers or return/stack words are changed by the wrapper itself. */
extern void sub_000766B0_gen(void);
void sub_000766B0(void) { defjam_cinema_render(sub_000766B0_gen); }
void sub_00077DD0_enter(void) { dev_module_trace(7); }
/* The per-fighter pad reader: RECOMP_TEST_INPUT replaces what it is about to read. */
void sub_001BAA00_enter(void) { defjam_test_input(MEM32(g_esp + 4)); }
/* Observe both sides of the calibrated fighter pad-consumption routine.
 * v0.16's manual dispatch sends direct calls through this wrapper too. */
extern void sub_001BAA00_gen(void);
void sub_001BAA00(void)
{
    uint32_t actor = MEM32(g_esp + 4);
    sub_001BAA00_gen();
    defjam_input_latency_actor(actor, 1);
}
extern void sub_0027E075_gen(void);
void sub_0027E075(void)
{
    if (input_latency_on() || input_consumption_on()) {
        uint32_t handle = MEM32(g_esp + 4), state = MEM32(g_esp + 8);
        input_latency_xdk_begin(handle);
        sub_0027E075_gen();
        input_consumption_xdk_end(handle, state, g_eax);
        input_late_capture(handle, state, g_eax);
    } else sub_0027E075_gen();
}
/* Optional fresh report at the controller manager's existing update, before
 * DD930/DCE00 advance history. Lifecycle functions serialize with this read. */
extern void sub_000DC970_gen(void);
void sub_000DC970(void)
{
    uint32_t device=g_ecx, report=MEM32(g_esp+4);
    sub_000DC970_gen();
    if ((g_eax&0xFFu) && input_late_on()) input_late_refresh(device,report);
}
extern void sub_001EB980_gen(void);
void sub_001EB980(void)
{
    uint32_t raw=input_late_raw();
    if (raw) { g_eax=raw;g_esp+=4; } else sub_001EB980_gen();
}
/* Songs (src/patches/song_store.c). The song store is built with buffers that hold every song
 * (this = the store); a profile load fills it from the save and the PC-side file (this = the
 * profile manager); the playlist builders hand back at most what the playlist holds; the
 * built playlist can be traced. */
extern void sub_00013340_gen(void);
void sub_00013340(void)
{
    song_store_before_build(g_ecx);
    sub_00013340_gen();
    song_store_after_build();
}
extern void sub_00014540_gen(void);
void sub_00014540(void)
{
    uint32_t manager=g_ecx;
    defjam_fighter_settings_validate(manager, MEM32(g_esp + 4));
    song_store_before_load(manager);
    sub_00014540_gen();
    song_store_after_load(manager);
    clothing_after_load(manager);          /* src/patches/clothing.c: custom Story clothing */
    options_volume_after_load(manager);    /* src/patches/options_volume.c: saved volumes to the mixer */
}
extern void sub_00020C40_gen(void);
void sub_00020C40(void) { song_store_build_playlist(sub_00020C40_gen, 0); }
/* Custom songs in order (src/patches/song_cursor.c): a music map context is set up
 * (sub_00131080), and a track plays the node it is on (sub_001350E0, cdecl (track), once per
 * segment and after every jump). */
void sub_00131080_enter(void) { song_cursor_map_load(); }
void sub_001350E0_enter(void) { song_cursor_play_node(MEM32(g_esp + 4)); }
extern void sub_0001CBE0_gen(void);
void sub_0001CBE0(void)
{
    uint32_t path = MEM32(g_esp + 4);
    sub_0001CBE0_gen();
    song_cursor_stream_loaded((g_eax & 0xFF) ? path : 0);
}
extern void sub_0001D000_gen(void);
void sub_0001D000(void)
{
    /* Both synchronous and asynchronous loading attach the bank before dispatching event 12.
     * The callers expect a successful cdecl return. Leave the bank and ready state intact. */
    if (MEM32(g_esp + 4) == 12) {
        g_eax = (g_eax & ~0xFFu) | 1u;
        g_esp += 4;
        return;
    }
    song_cursor_music_event(sub_0001D000_gen);
}
extern void sub_00131E90_gen(void);
void sub_00131E90(void)
{
    uint32_t source = MEM32(g_esp + 4);
    sub_00131E90_gen();
    song_cursor_effect_copy(source, g_eax);
}
extern void sub_00020D70_gen(void);
void sub_00020D70(void) { song_store_build_playlist(sub_00020D70_gen, 1); }
extern void sub_0004FD80_gen(void);
void sub_0004FD80(void) { song_jukebox_build(sub_0004FD80_gen); }
extern void sub_00050E00_gen(void);
void sub_00050E00(void) { song_jukebox_edit(sub_00050E00_gen, SONG_JUKEBOX_ENABLE); }
extern void sub_00051140_gen(void);
void sub_00051140(void) { song_jukebox_edit(sub_00051140_gen, SONG_JUKEBOX_DISABLE); }
extern void sub_00050A00_gen(void);
void sub_00050A00(void) { song_jukebox_edit(sub_00050A00_gen, SONG_JUKEBOX_UP); }
extern void sub_000505C0_gen(void);
void sub_000505C0(void) { song_jukebox_edit(sub_000505C0_gen, SONG_JUKEBOX_DOWN); }
extern void sub_0004EEC0_gen(void);
void sub_0004EEC0(void) { song_jukebox_play(sub_0004EEC0_gen); }
/* The music engine's song names: 36 fixed slots in the game, room for every song here
 * (src/patches/song_store.c, issue #230). */
void sub_00033590(void) { song_info_add(); }
void sub_00033630(void) { song_info_find(); }
extern void sub_0003BE50_gen(void);
void sub_0003BE50(void) { song_info_before_random(); sub_0003BE50_gen(); }
extern void sub_0003CFF0_gen(void);
void sub_0003CFF0(void)
{
    song_store_set_playlist(sub_0003CFF0_gen);
    song_store_playlist_built();
}
void sub_0003D060_enter(void) { song_playlist_tick(); }
void sub_0003CF70_enter(void) { song_playlist_frontend_start(); }
extern void sub_00049310_gen(void);
void sub_00049310(void) { song_playlist_frontend_stop(sub_00049310_gen); }
extern void sub_000D7BF0_gen(void);
void sub_000D7BF0(void)
{
    uint32_t port=MEM32(g_esp+8);
    sub_000D7BF0_gen();
    input_late_validate(port);
}
extern void sub_001EBBE0_gen(void);
void sub_001EBBE0(void)
{
    input_late_lock();sub_001EBBE0_gen();input_late_unlock();
}
extern void sub_001EBE10_gen(void);
void sub_001EBE10(void)
{
    input_late_lock();sub_001EBE10_gen();input_late_unlock();
}
extern void sub_001EBEA0_gen(void);
void sub_001EBEA0(void)
{
    input_late_lock();sub_001EBEA0_gen();input_late_unlock();
}
/* Equivalent human input producers for the three game-mode update paths.
 * sub_001AD380 is CPU-only. Include writer VA in each cache observation. */
extern void sub_0002D9E0_gen(void);
void sub_0002D9E0(void)
{
    if (input_latency_on()) {
        input_latency_pad_cache(0x003B8F48u, 0, 0x0002D9E0u);
        sub_0002D9E0_gen();
        input_latency_pad_cache(0x003B8F48u, 1, 0x0002D9E0u);
    } else sub_0002D9E0_gen();
}
extern void sub_00079280_gen(void);
void sub_00079280(void)
{
    if (input_latency_on()) {
        input_latency_pad_cache(0x003B8F48u, 0, 0x00079280u);
        sub_00079280_gen();
        input_latency_pad_cache(0x003B8F48u, 1, 0x00079280u);
    } else sub_00079280_gen();
}
extern void sub_00079FA0_gen(void);
void sub_00079FA0(void)
{
    if (input_latency_on()) {
        input_latency_pad_cache(0x003B8F48u, 0, 0x00079FA0u);
        sub_00079FA0_gen();
        input_latency_pad_cache(0x003B8F48u, 1, 0x00079FA0u);
    } else sub_00079FA0_gen();
}
void sub_001A6A80_enter(void)
{
    if (defjam_test_observations_enabled() || recorder_performance_on() || djtt_native_runtime_uses_frontend_log())
        defjam_test_result(MEM32(g_esp + 4), MEM32(g_esp + 8), MEM32(g_esp + 12));
}

/* â”€â”€ ICALL trace ring buffer â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */

/*
 * These globals are written by the RECOMP_ICALL macro (defined in
 * recomp_types.h) every time an indirect call is dispatched. When a
 * crash occurs, the VEH handler or recomp_icall_fail_log() can dump
 * the last 16 call targets to help you trace what happened.
 *
 * The runtime owns them: xbox_kernel defines all three in
 * src/kernel/xbox_memory_layout.c, and recomp_types.h declares them extern.
 * Declare, do not define -- a definition here as well is a duplicate symbol,
 * and a project copied from this template failed to link on all three:
 *
 *   xbox_memory_layout.obj : error LNK2005: g_icall_count already defined
 *                            in recomp_manual.obj
 */
extern volatile uint32_t g_icall_trace[16];
extern volatile uint32_t g_icall_trace_idx;
extern volatile uint64_t g_icall_count;

typedef void (*recomp_func_t)(void);

/* Upstream's lifter reports reached instructions it cannot translate. Keep
 * this visible in automated validation, with its optional first-hit trap. */
void recomp_unimpl(const char *text, uint32_t va)
{
    static volatile LONG printed;
    static volatile LONG known_printed;
    const char *trap = getenv("RECOMP_UNIMPL_TRAP");
    int stop = trap && *trap && *trap != '0';
    /* These instructions were already omitted in the accepted baseline
     * (TODO lines in its generated C). Keep them visible and separate from new
     * omissions; repeated IRQ/cache instructions must not exhaust that budget. */
    int known = !strcmp(text, "cli") || !strcmp(text, "sti") || !strcmp(text, "wbinvd");
    /* Exact PUSHFD/POPFD sites from the preserved baseline's lift summary and
     * generated TODOs. Other sites remain failures. Since toolkit v0.16 the
     * lifter translates both through a g_eflags image (#186), so these no
     * longer reach here; kept for code lifted by an older toolkit. */
    if (!strcmp(text, "pushfd"))
        known = va == 0x00088500u || va == 0x0009F2C0u || va == 0x00130B46u
             || va == 0x002470B8u || va == 0x002470C4u;
    else if (!strcmp(text, "popfd"))
        known = va == 0x000330A4u || va == 0x000C3FE4u || va == 0x00130B50u
             || va == 0x002470C3u;
    LONG n = InterlockedIncrement(known ? &known_printed : &printed);
    if (n <= (known ? 10 : 50) || stop) {
        fprintf(stderr, "%s untranslated instruction REACHED: `%s` at 0x%08X\n",
                known ? "[UNIMPL-KNOWN]" : "[UNIMPL]", text, va);
        fflush(stderr);
    }
    if (stop) abort();
}

/* Keep the corrected name hash, with a read-only fallback for saves created
 * before upstream fixed SHRD at count zero. A complete replacement ensures
 * direct and indirect callers both use the compatibility check. */
void sub_001F8360(void)
{
    uint32_t name = MEM32(g_esp + 4);
    uint32_t destination = MEM32(g_esp + 8);
    uint32_t capacity = MEM32(g_esp + 12);
    char folder[13];
    int legacy = defjam_save_directory_name((const uint16_t *)XBOX_PTR(name), folder);
    if (capacity >= sizeof(folder)) {
        memcpy((void *)XBOX_PTR(destination), folder, sizeof(folder));
        g_eax = (unsigned char)folder[0];
    } else {
        g_eax = 0;
    }
    if (legacy) {
        static volatile LONG printed;
        if (InterlockedIncrement(&printed) <= 8)
            fprintf(stderr, "[SAVE-COMPAT] using verified existing folder %s\n", folder);
    }
    g_esp += 16; /* stdcall: return address and three arguments */
}

/* â”€â”€ Manual overrides for this title â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
 *
 * memmove/memcpy, XDK 5849 CRT, guest 0x002016B0 (19 direct callers).
 *
 * The lifted version is wrong. MSVC's copy routine dispatches its
 * alignment and tail cases through jump tables embedded in the body
 * (`jmp dword ptr [edx*4 + 0x2017FC]` and friends). Function detection
 * ends the body at 0x00201952, but those tables' arms live at
 * 0x0020194C-0x002019D4, past that end -- so the lifter could not prove
 * they were intra-function, emitted an indirect call instead of a goto,
 * and at runtime the dispatch found no such function:
 *
 *   [ICALL] Failed to resolve VA 0x00201770 (total calls: 2485)
 *   [ICALL] Failed to resolve VA 0x00201954
 *
 * `rep movsd` still copied the aligned bulk, so most calls looked fine
 * and only the head/tail bytes were dropped. A pointer copied by one of
 * those calls came out half-written, which is where the null indirect
 * calls that followed came from.
 *
 * Reimplementing it natively is both the fix and a large speed-up; the
 * original is cdecl, returns the destination in eax, and handles
 * overlap, which is C memmove exactly. Callers must already treat
 * eax/ecx/edx as clobbered, so leaving ecx/edx alone is safe.
 */
void sub_002016B0(void)
{
    uint32_t dst = MEM32(g_esp + 4);
    uint32_t src = MEM32(g_esp + 8);
    uint32_t n   = MEM32(g_esp + 12);

    if (n)
        memmove((void *)XBOX_PTR(dst), (const void *)XBOX_PTR(src), (size_t)n);

    g_eax = dst;
    g_esp += 4;          /* cdecl: consume the return address, caller pops args */
}

/* DirectSound's idle-voice lookup, XDK DSOUND section, guest 0x0025FB7C.
 *
 * When the audio chip traps to say a hardware voice has gone idle, the
 * interrupt routine calls this with the voice's id (thiscall: ecx = the voice
 * manager, one stack argument, `ret 4`). It looks the voice's client up in the
 * manager's 256-entry table at +0x88 and, if the client still owns that voice
 * and is on a list, has sub_002626B5 take it off the hardware voice list.
 *
 * The original does not test the table entry for null: on a console a trapped
 * voice always has a client, because the trap is serviced within microseconds.
 * Here the chip model's frame thread raises the trap and the routine runs about
 * a millisecond later, and the model lets a later method overwrite the trapped
 * voice id, so the entry can be empty by then. With a null client and voice id
 * 0 every test below passes on zero-page reads and sub_002626B5 is called with
 * this == NULL: the read fault at 0xFFFFFFBE seen once in three Debug runs of
 * the four-fighter Terrordome match (docs/research/dsound-voice-list-crash.md).
 *
 * This is the original's logic with that one test added. An empty entry means
 * there is no client to take off any list, so returning is what the original
 * does for every other "nothing to do" case. The chip model's trap handling is
 * the real fault and is still to be fixed; the count below says how often the
 * guard is what saved a run. */
extern void sub_002626B5(void);
void sub_0025FB7C(void)
{
    uint32_t voice = MEM32(g_esp + 4);
    uint32_t manager = g_ecx;

    g_eax = voice;
    if (voice < 0x100u && MEM32(manager + 0x84) == 0) {
        uint32_t voices = MEM32(0x27CCB0);
        g_edx = voice << 7;
        if (!(MEM32(g_edx + voices + 4) & 0x800000u)) {
            uint32_t client = MEM32(manager + voice * 4 + 0x88);
            g_ecx = client;
            if (!client) {
                static volatile LONG empty;
                LONG n = InterlockedIncrement(&empty);
                if (n <= 8 || (n & (n - 1)) == 0) {
                    fprintf(stderr, "[DSOUND] idle trap for voice %u with no client; skipped (%ld so far)\n",
                            voice, (long)n);
                    fflush(stderr);
                }
            } else {
                g_edx = MEM8(client + 0x64);
                g_edx = MEM16(client + g_edx * 2 + 0xA);
                if (voice == g_edx) {
                    g_eax = client + 0x4C;
                    if (MEM32(g_eax) != g_eax) {
                        PUSH32(g_esp, 1);
                        PUSH32(g_esp, 0x0025FBC9u);
                        sub_002626B5();
                    }
                }
            }
        }
    }
    g_esp += 8;          /* ret 4: the return address and the argument */
}

/* DirectSound's GP DSP mailbox, XDK DSOUND section, guest 0x0025F530.
 *
 * DirectSound talks to the APU's DSP through a command block in shared
 * memory, [[[this+8]+0x10]]+0x800: it spins until the status word at +0x10
 * is 0 (the DSP took the last command), writes the next one and sets the
 * status to 2. Nothing here runs a DSP, so the first command posted stays
 * at 2 and the second spins for ever. Def Jam posts on tearing a fight's
 * audio down: "No" to a rematch called Game.Quit() and the main thread hung
 * in this loop with the status word (0x831F8810 in that run) at 2
 * (PROGRESS Â§6 2026-09-28).
 *
 * The same writes, minus the wait, with the command marked taken: with no
 * DSP there is nothing it would have done. thiscall, two stack arguments:
 * a length or offset (used when the second is non-zero) and a count; with
 * the second 0 the pending pair in [this+0x18]/[this+0x1C] is posted,
 * unless there is none (0x8000 / 0).
 *
 * sub_0025F394 posts command 3 to the same block and waits the same way; it
 * has not been seen to run, so it is left alone. */
/* ---- Fight judder: the frame clock's phase (issue #140) ------------------
 *
 * The game does not step once per drawn frame. Its frame clock (the timer
 * chain below, 60 Hz on the host's counter) queues one record per tick, and
 * the main loop's step gate (sub_000D75E0) runs one simulation step per queued
 * record before each frame it draws, 0 to 4 of them. The frames themselves
 * follow the guest vblank, which in the paced mode follows the display. Two
 * clocks of almost the same rate: their phase drifts slowly, and while a tick
 * falls within a millisecond of the gate's first check, host jitter puts it
 * before one check and after the next. A frame then runs no step and the next
 * two, at an even present rate: the fight's motion judders, for as long as a
 * minute until the phase drifts on (the owner's Club 357 fight: 43% of frames,
 * 73% at worst; some scripted fights 0%, others 40%; v0.12.1 alike).
 *
 * So each tick is steered, by at most 1% of a period, towards the middle
 * between two first checks of the gate. The title's own schedule is absolute
 * (each deadline is the last one plus a period, its lateness measured against
 * the delay it stored at +0x1A90), so the same shift goes into that stored
 * delay and the title keeps it instead of correcting it away. Only while the
 * loop runs at the clock's rate (its period within 2%), so a slow host still
 * catches up as before. RECOMP_FRAME_CLOCK_LOCK=0 (or RECOMP_TEST_FRAME_CLOCK_LOCK=0)
 * turns the steering off; RECOMP_FRAME_CLOCK_TRACE=1 (or RECOMP_TEST_...) logs the
 * steps per frame every 10 s either way. */
#define FRAME_CLOCK_OBJ    0x003A0178u   /* the clock: period +0x1A80, last arm +0x1A88, stored delay +0x1A90 */
#define FRAME_CLOCK_CB     0x000D7EA0u   /* its callback */
static volatile LONG64 s_fc_check;       /* TSC of the gate's latest first check */
static volatile LONG64 s_fc_frame;       /* smoothed time between two first checks, TSC ticks */
static unsigned s_fc_calls;              /* gate calls since the latest first check */
static unsigned s_fc_hist[4], s_fc_pairs, s_fc_frames, s_fc_prev_steps = 1;
static LONG64 s_fc_shift;                /* steering applied since the last report, TSC ticks */
static int fc_env(const char *name, const char *test_name)
{
    const char *e = getenv(name);
    if (!e || !*e) e = getenv(test_name);
    return !e || !*e ? -1 : *e != '0';
}
static int fc_lock_on(void)
{
    static int on = -1;
    if (on < 0) on = fc_env("RECOMP_FRAME_CLOCK_LOCK", "RECOMP_TEST_FRAME_CLOCK_LOCK") != 0;
    return on;
}
static int fc_trace_on(void)
{
    static int on = -1;
    if (on < 0) on = fc_env("RECOMP_FRAME_CLOCK_TRACE", "RECOMP_TEST_FRAME_CLOCK_TRACE") == 1;
    return on;
}
extern uint64_t xbox_ReadTimeStampCounter(void);
/* The step gate, thiscall on the frame queue: +0x1A5C counts this frame's
 * steps and is 0 on the frame's first check (the gate zeroes it when it says
 * stop), so a 0 there is the moment this frame starts taking steps. */
void sub_000D75E0_enter(void)
{
    LONG64 now, prev, d, f;
    unsigned steps;
    s_fc_calls++;
    if (MEM32(g_ecx + 0x1A5C) != 0)
        return;
    now = (LONG64)xbox_ReadTimeStampCounter();
    prev = s_fc_check;
    if (prev && now > prev) {
        d = now - prev;
        f = s_fc_frame;
        if (d < 12222222 * 4)                        /* a frame, not a pause */
            s_fc_frame = f ? f + (d - f) / 16 : d;
    }
    s_fc_check = now;
    /* The frame that just ended made s_fc_calls - 1 calls (this one is the new
     * frame's), the last of which said stop: one step fewer than its calls. */
    steps = s_fc_calls >= 2 ? s_fc_calls - 2 : 0;
    s_fc_calls = 1;
    if (!fc_trace_on() || !prev)
        return;
    s_fc_hist[steps < 3 ? steps : 3]++;
    if ((steps == 0 && s_fc_prev_steps == 2) || (steps == 2 && s_fc_prev_steps == 0))
        s_fc_pairs++;
    s_fc_prev_steps = steps;
    if (++s_fc_frames >= 600) {
        fprintf(stderr, "[FRAMECLOCK] %u frames: steps 0:%u 1:%u 2:%u 3+:%u, 0/2 alternations %u;"
                        " frame %.3f ms, lock %s, steering %+.3f ms\n",
                s_fc_frames, s_fc_hist[0], s_fc_hist[1], s_fc_hist[2], s_fc_hist[3], s_fc_pairs,
                (double)s_fc_frame / 733333.333, fc_lock_on() ? "on" : "off",
                (double)s_fc_shift / 733333.333);
        memset(s_fc_hist, 0, sizeof s_fc_hist);
        s_fc_pairs = s_fc_frames = 0;
        s_fc_shift = 0;
    }
}
/* The shift for a frame-clock tick due at `target`, or 0. Also writes it into
 * the title's stored delay so its next lateness correction keeps it. */
static LONG64 fc_steer(uint64_t target, uint64_t now)
{
    uint32_t clock = MEM32(FRAME_CLOCK_OBJ);
    LONG64 check = s_fc_check, frame = s_fc_frame, period, phase, err, shift;
    uint64_t stored;
    if (!clock || !check || frame <= 0)
        return 0;
    period = (LONG64)(((uint64_t)MEM32(clock + 0x1A84) << 32) | MEM32(clock + 0x1A80));
    if (period <= 0 || frame < period - period / 50 || frame > period + period / 50)
        return 0;                                    /* not running at the clock's rate */
    if ((LONG64)now - check > 3 * frame)
        return 0;                                    /* the loop is not taking steps now */
    phase = ((LONG64)target - check) % frame;
    if (phase < 0) phase += frame;
    err = phase - frame / 2;                         /* -frame/2 .. +frame/2: 0 is mid-frame */
    shift = -err / 8;
    if (shift > period / 100) shift = period / 100;
    if (shift < -period / 100) shift = -period / 100;
    if (!shift)
        return 0;
    stored = ((uint64_t)MEM32(clock + 0x1A94) << 32) | MEM32(clock + 0x1A90);
    stored += (uint64_t)shift;
    MEM32(clock + 0x1A90) = (uint32_t)stored;
    MEM32(clock + 0x1A94) = (uint32_t)(stored >> 32);
    s_fc_shift += shift;
    return shift;
}

/* Direct3D's timer callback (0x00216410, D3DDevice_SetTimerCallback's body:
 * time in TSC ticks, callback, context), with one change: a time already
 * past is armed at once instead of refused.
 *
 * Def Jam's frame clock is a chain of these: the callback (0x000D7EA0, run in
 * Direct3D's PTIMER DPC) asks for the next frame at now + period - lateness
 * (0x000D7DE0). Delivered more than a frame late, that time has passed, the
 * original returns 0x8876082A without arming anything, nothing retries, and
 * the title's tick never runs again -- the screen keeps drawing while its
 * timeline stands still. On the console the DPC is never that late; here a
 * host stall during start-up's loading made it so in about one start in four
 * (the legal screen), once the PTIMER count stopped running away (0074).
 * Armed at once, the callback runs, the title's own lateness correction
 * catches up, and the chain continues. Otherwise identical: raise to
 * DISPATCH_LEVEL, hand the delay to 0x00224082 on the device's timer object,
 * lower, return S_OK. */
extern void sub_00224082(void);
extern uint64_t xbox_ReadTimeStampCounter(void);
extern unsigned char __stdcall xbox_KeRaiseIrqlToDpcLevel(void);
extern void __fastcall xbox_KfLowerIrql(unsigned char NewIrql);

void sub_00216410(void)
{
    uint32_t t_lo = MEM32(g_esp + 4), t_hi = MEM32(g_esp + 8);
    uint32_t cb = MEM32(g_esp + 12), ctx = MEM32(g_esp + 16);
    uint64_t delta = 0;
    unsigned char old = xbox_KeRaiseIrqlToDpcLevel();

    if (cb) {
        uint64_t target = ((uint64_t)t_hi << 32) | t_lo;
        uint64_t now = xbox_ReadTimeStampCounter();
        if (cb == FRAME_CLOCK_CB && fc_lock_on())
            target += (uint64_t)fc_steer(target, now);   /* issue #140, above */
        if (target <= now + 0x28) {
            static unsigned late;
            if (late++ < 8 || (late & (late - 1)) == 0)
                fprintf(stderr, "[TIMER] callback 0x%08X asked for a time %llu us past;"
                                " armed at once (#%u)\n", cb,
                        (unsigned long long)((now - target) / 733), late);
            target = now + 0x28;
        }
        delta = target - now;
    }
    PUSH32(g_esp, ctx);
    PUSH32(g_esp, cb);
    PUSH32(g_esp, (uint32_t)(delta >> 32));
    PUSH32(g_esp, (uint32_t)delta);
    g_ecx = MEM32(0x00234768u) + 0x1C28u;
    PUSH32(g_esp, 0x00216478u);
    sub_00224082();                 /* thiscall, pops its return and 0x10 */
    xbox_KfLowerIrql(old);
    g_eax = 0;
    g_esp += 4 + 0x10;              /* ret 0x10 */
}

void sub_0025F530(void)
{
    uint32_t self = g_ecx;
    uint32_t a1 = MEM32(g_esp + 4), a2 = MEM32(g_esp + 8);
    uint32_t len, count, box;

    if (a2 == 0) {
        len = MEM32(self + 0x18);
        count = MEM32(self + 0x1C);
        if (len == 0x8000 || count == 0)
            goto done;
    } else {
        len = a1;
        count = a2;
    }
    box = MEM32(MEM32(MEM32(self + 8) + 0x10)) + 0x800;
    MEM32(box) = (len >> 2) - MEM32(box + 4) - 0x206;
    MEM32(box + 8) = len;
    MEM32(box + 0xC) = count >> 2;
    MEM32(box + 0x10) = 0;          /* 2 on hardware: posted, until the DSP takes it */
    MEM32(self + 0x1C) = 0;
    MEM32(self + 0x18) = 0x8000;
    g_eax = box;
    g_edx = count >> 2;
done:
    g_esp += 12;         /* thiscall, ret 8 */
}

/* â”€â”€ Manual function overrides â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */

/*
 * Return a function pointer to override the given Xbox VA, or NULL
 * to fall through to the auto-generated dispatch table.
 *
 * This is called on every indirect call (RECOMP_ICALL) and every
 * direct call through the dispatch table, so keep it fast. A chain
 * of if-statements on uint32_t compiles to a simple comparison
 * sequence; for large override tables, consider a sorted array
 * with binary search.
 *
 * Examples of common override patterns:
 *
 *   // Trace wrapper: log entry/exit around the generated function
 *   extern void sub_00012345(void);
 *   static void traced_sub_00012345(void) {
 *       fprintf(stderr, "[TRACE] sub_00012345 entered, eax=0x%08X\n", g_eax);
 *       sub_00012345();
 *       fprintf(stderr, "[TRACE] sub_00012345 returned, eax=0x%08X\n", g_eax);
 *   }
 *
 *   // Stub: skip a function entirely (return 0 in eax)
 *   static void stub_00067890(void) {
 *       g_eax = 0;
 *   }
 *
 *   // Fix: replace a broken lifted function with correct C
 *   static void fixed_sub_000ABCDE(void) {
 *       // Read arguments from stack/registers per calling convention
 *       uint32_t arg1 = g_ecx;
 *       uint32_t arg2 = MEM32(g_esp + 4);
 *       // ... correct implementation ...
 *       g_eax = result;
 *   }
 */


/* ---- A wrapper that does not wrap -------------------------------------
 *
 * Two attempts lived here: `_gen` wrappers on 0x00197650 and 0x0019B0C0, to
 * find out whether the front-end constructor ran and what its allocation
 * returned. Neither ever printed anything, and the reason is worth keeping.
 *
 * Declaring `extern void sub_X_gen(void);` does emit the real body under that
 * name -- and with toolkit v0.13 it also rewrote every direct call site to call
 * `sub_X_gen` instead, so a direct caller went straight to the original body
 * and the wrapper was never on the path. Since v0.16 (upstream #175) a direct
 * call to a wrapped function goes through the manual lookup and does reach the
 * wrapper; these two were not retried. The sleep trace below is reached
 * through a function pointer either way.
 *
 * To trace a function with direct callers, either replace it outright (define
 * it here without the `_gen` declaration and implement the behaviour), or put
 * a hardware watchpoint on something it writes -- src/hooks/watchpoint.c, and
 * scripts/guest-stack.py to read the call chain once it fires.
 */

/* ---- Who is sleeping? ------------------------------------------------
 *
 * The title reaches its loading screen and stays there, and the indirect-call
 * ring (scripts/icall-window.py) says the busiest thing it dispatches is
 * guest 0x000D1270, a two-instruction shim onto XAPI's Sleep. So game code is
 * running and it is waiting for something in a poll-and-sleep loop.
 *
 * Which code is the question this answers. The shim is reached through a
 * function pointer, so recomp_lookup_manual() can intercept it without the
 * lifter being involved at all: on entry the guest stack top is the caller's
 * return address, which names the call site exactly. Then the real body runs,
 * so behaviour is unchanged.
 *
 * Set RECOMP_TRACE_SLEEP to turn it on. Off by default: the interception costs
 * nothing, but the histogram is only meaningful while this question is open.
 */
extern void sub_000D1270(void);

static void trace_sleep_caller(void)
{
    enum { SLOTS = 24 };
    static uint32_t seen[SLOTS];
    static uint64_t hits[SLOTS];
    static int count;
    uint32_t ret = MEM32(g_esp);
    int i;

    for (i = 0; i < count; i++)
        if (seen[i] == ret)
            break;
    if (i == count) {
        if (count < SLOTS) {
            seen[count] = ret;
            hits[count] = 0;
            count++;
        } else {
            sub_000D1270();
            return;
        }
    }
    hits[i]++;
    /* Report at 1, 10, 100, ... so a rare caller shows up once and a loop
     * shows up as a progression, without a line per sleep. */
    {
        uint64_t n = hits[i];
        while (n >= 10 && n % 10 == 0)
            n /= 10;
        if (n == 1)
            fprintf(stderr, "[SLEEP] called from 0x%08X -- %llu time(s)\n",
                    ret, (unsigned long long)hits[i]);
        fflush(stderr);
    }
    sub_000D1270();
}

/* ---- The front end's calls into the game --------------------------------
 *
 * Each screen's ActionScript reaches the game through FuncCall, which hands a
 * string such as "Controller.ControllerBind(0)" or
 * "Control.GetScreenInfo(intMain/mainMenu.swf)" to GetURL, and the game's
 * handler, guest 0x00068BA0, dispatches it by module and method
 * (sub_000457D0). That handler is reached through a function pointer only, so
 * it can be wrapped here. Each call is printed as [FUNCCALL] -- the front
 * end's own account of what it is doing, a few a second at most -- and
 * offered to the script anchors, so a pad script can wait for a screen:
 * "@getscreeninfo(intmain/mainmenu" (matched without case).
 */
extern void defjam_skip_intro_enter(void);
void sub_0006BC90_enter(void) { defjam_skip_intro_enter(); }

/* A cutscene's subtitle set-up: show them in every Story cutscene when asked
 * (src/patches/subtitles.c). ecx is the subtitle state; read it before the body. */
extern void sub_000DA8A0_gen(void);
extern void defjam_subtitles_after_nis_setup(uint32_t state);
void sub_000DA8A0(void)
{
    uint32_t state = g_ecx;
    sub_000DA8A0_gen();
    defjam_subtitles_after_nis_setup(state);
}

/* The string-table load: the boot call (returning to 0x00012134) always asks for
 * language 1, US English; [language] game can make it 3, French
 * (src/patches/game_language.c). The argument is on the stack above the return address. */
extern void sub_00044FC0_gen(void);
extern uint32_t defjam_game_language_at_boot(uint32_t asked);
void sub_00044FC0(void)
{
    if (MEM32(g_esp) == 0x00012134u)
        MEM32(g_esp + 4) = defjam_game_language_at_boot(MEM32(g_esp + 4));
    sub_00044FC0_gen();
}

extern void sub_00068BA0(void);
/* FuncCall's native bridge copies the dispatcher's borrowed result through its
 * own allocator. Keep that original allocation/ownership path intact. */
extern void sub_000457D0_gen(void);
int defjam_fighter_random_ui_command(uint32_t command);
void sub_000457D0(void)
{
    uint32_t command = MEM32(g_esp + 4);
    if (!defjam_fighter_random_ui_command(command) && !defjam_fighter_ui_command(command)) {
        sub_000457D0_gen();
        return;
    }
    g_eax = 0; /* The original bridge normalizes NULL to its own empty string. */
    g_esp += 4; /* Original cdecl ret; caller owns the argument. */
}
extern void xbox_NoteAnchorEvent(const char *text);
extern void defjam_unlock_all_on_funccall(const char *text);

#include "hooks/djtt_native_entry.h"


static void funccall_hook(void)
{
    static long printed;
    static int reached_title;
    char text[192];
    uint32_t p = MEM32(g_esp + 4);
    int i;

    for (i = 0; p && i < (int)sizeof text - 1; i++) {
        char c = (char)MEM8(p + (uint32_t)i);
        if (!c)
            break;
        text[i] = c;
    }
    text[i] = 0;
    if (!reached_title && !strcmp(text, "Control.GetScreenInfo(intMain/preStart.swf)")) {
        reached_title = 1;
        pc_startup_mark("title_requested", NULL);
    }
    /* The installed worker consumes these native callbacks for the whole
     * story. The stock log keeps its existing diagnostic limit. */
    if (printed < 4000 || djtt_native_runtime_uses_frontend_log())
        fprintf(stderr, "[FUNCCALL] %s\n", text);
    if (printed < 4000)
        ++printed;
    recorder_event_text("fe", "text", text);
    if (recorder_performance_on() &&
        (!strncmp(text, "Control.GetScreenInfo(intMain/", sizeof("Control.GetScreenInfo(intMain/") - 1) ||
         !strncmp(text, "Game.StartMainMenu", sizeof("Game.StartMainMenu") - 1)))
        defjam_performance_match_end();
    xbox_NoteAnchorEvent(text);
    defjam_unlock_all_on_funccall(text);   /* RECOMP_UNLOCK_ALL, src/patches/dev_unlock.c */
    defjam_fighter_menu_event(text);
    cheats_on_funccall(text);              /* Story tracking and Story cheats, src/patches/cheats.c */
    djtt_native_hub_note_call(text);
    djtt_native_entry_note_call(text);
    if (djtt_native_entry_command(text)) djtt_native_entry_return();
    else {
        battle_cpu_on_funccall(text);
        song_store_on_funccall(text);          /* songs: the save's copy before MemCard.*, src/patches/song_store.c */
        clothing_on_funccall(text);            /* custom clothing: the save's copy before MemCard.*, src/patches/clothing.c */
        defjam_story_randomizer_before_call(text);
        sub_00068BA0();
        defjam_story_randomizer_after_call(text);
    }
    /* RECOMP_FE_INJECT: commands of a test's own, after a chosen call (src/hooks/fe_inject.c). */
    fe_inject_after_call(text);
    dev_module_after_call(text);
}

/* ---- Trace chosen functions, by guest address --------------------------
 *
 * The generalisation of the sleep trace below. Set

 *     RECOMP_TRACE_ICALL=0x000D7060,0x0019AB60
 *
 * and every call to one of those addresses is reported -- the first one, then
 * at ten, a hundred, a thousand, so a function called once and a function
 * called in a loop read differently without a line per call. The caller is
 * reported too: on entry the guest stack top is the return address.
 *
 * This only sees calls that arrive indirectly, through a vtable or a function
 * pointer, because that is all recomp_lookup_manual() is asked about. That
 * covers more than it sounds like: a title's per-frame work and all of its
 * state machines go through vtables, and a direct call compiles to an ordinary
 * C call that nothing can intercept without re-lifting.
 *
 * Answering "does this ever run at all" is what it is for. That question came
 * up for the intro sequence at 0x000D7060, which plays movies/eagames,
 * movies/thx and movies/intro from a six-state switch -- and none of those
 * files is ever opened.
 */

#define TRACE_SLOTS 8

static uint32_t s_trace_va[TRACE_SLOTS];
static uint64_t s_trace_hits[TRACE_SLOTS];
static int      s_trace_count = -1;

static void trace_parse(void)
{
    const char *list = getenv("RECOMP_TRACE_ICALL");
    s_trace_count = 0;
    if (!list || !*list)
        return;
    while (*list && s_trace_count < TRACE_SLOTS) {
        char *end;
        unsigned long v = strtoul(list, &end, 0);
        if (end == list)
            break;
        s_trace_va[s_trace_count++] = (uint32_t)v;
        list = (*end == ',' || *end == ' ') ? end + 1 : end;
    }
    fprintf(stderr, "[TRACE] watching %d indirect target(s)\n", s_trace_count);
    fflush(stderr);
}

static void trace_report(int slot)
{
    uint64_t n = ++s_trace_hits[slot];
    uint64_t m = n;

    while (m >= 10 && m % 10 == 0)
        m /= 10;
    if (m != 1)
        return;
    fprintf(stderr, "[TRACE] 0x%08X called from 0x%08X -- %llu time(s)\n",
            s_trace_va[slot], MEM32(g_esp), (unsigned long long)n);
    fflush(stderr);
}

/* One trampoline per slot, because a C function pointer carries no state and
 * the dispatcher hands the target nothing to identify itself with. Eight is
 * more than any one question has needed. */
extern recomp_func_t recomp_lookup(uint32_t xbox_va);

/* recomp_lookup() is the generated table and does not consult this file, so
 * calling it here dispatches the real body rather than recursing. */
static void trace_forward(int slot)
{
    recomp_func_t fn = recomp_lookup(s_trace_va[slot]);
    if (fn)
        fn();
}

static void trace_slot_0(void) { trace_report(0); trace_forward(0); }
static void trace_slot_1(void) { trace_report(1); trace_forward(1); }
static void trace_slot_2(void) { trace_report(2); trace_forward(2); }
static void trace_slot_3(void) { trace_report(3); trace_forward(3); }
static void trace_slot_4(void) { trace_report(4); trace_forward(4); }
static void trace_slot_5(void) { trace_report(5); trace_forward(5); }
static void trace_slot_6(void) { trace_report(6); trace_forward(6); }
static void trace_slot_7(void) { trace_report(7); trace_forward(7); }

static const recomp_func_t s_trace_slots[TRACE_SLOTS] = {
    trace_slot_0, trace_slot_1, trace_slot_2, trace_slot_3,
    trace_slot_4, trace_slot_5, trace_slot_6, trace_slot_7,
};

/* RECOMP_TRACE_VOICE=1: EA's software voice render (0x0012C310, reached
 * through the voice object's vtable) -- its history flag, pitch and saved
 * history on entry, what it returned and the first samples it wrote. Written
 * to find why every 512-sample block of the six-channel mix began with four
 * zero samples. */
extern recomp_func_t recomp_lookup(uint32_t xbox_va);
static void trace_voice_render(void)
{
    static unsigned shown;
    static uint64_t first;
    uint32_t st = MEM32(g_esp + 4), n = MEM32(g_esp + 8);
    uint32_t dec = MEM32(g_esp + 12), out = MEM32(g_esp + 16);
    uint16_t flag = MEM16(st + 0x28), pad = MEM16(st + 0x2A);
    uint32_t pitch = MEM32(st + 0x1C);
    float h[4];
    uint64_t now = GetTickCount64();
    int show;
    recomp_func_t fn = recomp_lookup(0x0012C310u);
    memcpy(h, (const void *)XBOX_PTR(st + 0x2C), sizeof h);
    if (!first)
        first = now;
    show = now - first > 30000 && shown < 60;
    if (fn)
        fn();
    if (show) {
        float o[6];
        memcpy(o, (const void *)XBOX_PTR(out), sizeof o);
        shown++;
        fprintf(stderr, "[VOICE] st %08X n %u pitch %08X flag %u pad %u hist %g %g %g %g"
                        " -> %u; out %g %g %g %g %g %g (dec %08X out %08X) resampler %08X pos %08X\n",
                st, n, pitch, flag, pad, h[0], h[1], h[2], h[3], g_eax,
                o[0], o[1], o[2], o[3], o[4], o[5], dec, out, MEM32(st + 0x24), MEM32(st + 0x20));
    }
}

/* Kernel file I/O interceptors for in-game voice subtitles (src/hooks/pc_speech_subs.c).
 * Thunk slots in Def Jam FFNY default.xbe:
 *   0xFE000064 (slot 25)  -> ordinal 219 (NtReadFile)
 *   0xFE000068 (slot 26)  -> ordinal 190 (NtCreateFile)
 *   0xFE00006C (slot 27)  -> ordinal 187 (NtClose)
 *   0xFE0000D0 (slot 52)  -> ordinal 202 (NtOpenFile)
 *   0xFE0001A8 (slot 106) -> ordinal 67  (IoCreateFile)
 */
static void extract_guest_oa_path(uint32_t obj_attrs_va, char *out, size_t cap)
{
    uint32_t ansi_va, buf_va;
    uint16_t len;
    out[0] = 0;
    if (!obj_attrs_va) return;
    ansi_va = MEM32(obj_attrs_va + 4);
    if (!ansi_va) return;
    len = MEM16(ansi_va);
    buf_va = MEM32(ansi_va + 4);
    if (!buf_va || !len) return;
    if (len >= cap) len = (uint16_t)(cap - 1);
    memcpy(out, (const void *)XBOX_PTR(buf_va), len);
    out[len] = 0;
}

/* Speech observes opens and closes before the general manual lookup can
 * select the campaign observer. Chain the two so a scoped profile gets its
 * checked close and speech still sees each handle exactly once. */
static recomp_func_t observed_file_call(uint32_t thunk_va)
{
    recomp_func_t observer = djtt_crib_save_io_bridge(thunk_va);
    return observer ? observer : recomp_lookup_kernel(thunk_va);
}

static void speech_wrap_open(uint32_t thunk_va)
{
    uint32_t handle_va = MEM32(g_esp + 4);
    uint32_t obj_attrs = MEM32(g_esp + 12);
    char path[256];
    recomp_func_t kfn;

    extract_guest_oa_path(obj_attrs, path, sizeof path);
    if (path[0])
        xbox_speech_notify_path(path);
    kfn = observed_file_call(thunk_va);
    if (kfn)
        kfn();
    if (g_eax == 0 && handle_va && path[0]) {
        uint32_t token = MEM32(handle_va);
        if (token)
            xbox_speech_notify_open(path, (void *)(uintptr_t)token);
    }
}

static void speech_wrap_NtCreateFile(void) { speech_wrap_open(0xFE000068u); }
static void speech_wrap_NtOpenFile(void)   { speech_wrap_open(0xFE0000D0u); }
static void speech_wrap_IoCreateFile(void) { speech_wrap_open(0xFE0001A8u); }

static void speech_wrap_NtClose(void)
{
    uint32_t token = MEM32(g_esp + 4);
    recomp_func_t kfn = observed_file_call(0xFE00006Cu);
    if (token)
        xbox_speech_notify_close((void *)(uintptr_t)token);
    if (kfn)
        kfn();
}

static void speech_wrap_NtReadFile(void)
{
    uint32_t token     = MEM32(g_esp + 4);
    uint32_t buffer_va = MEM32(g_esp + 24);
    uint32_t length    = MEM32(g_esp + 28);
    uint32_t offset_va = MEM32(g_esp + 32);
    uint64_t off       = offset_va ? (uint64_t)MEM32(offset_va) : 0ull;
    recomp_func_t kfn  = recomp_lookup_kernel(0xFE000064u);
    if (kfn)
        kfn();
    if ((g_eax == 0 || g_eax == 0x00000103u) && token && buffer_va && length >= 4)
        xbox_speech_notify_read((void *)(uintptr_t)token, off, (const void *)XBOX_PTR(buffer_va), length);
}

extern void sub_00034CF0(void);
extern void sub_00034DE0(void);
extern void sub_00034E10(void);
extern void sub_00034FA0(void);

/*
 * Fighter intro/extro wrappers and speech tracking:
 *
 * The engine stores match fighter state in a static array at 0x3403A4 (stride 0x64 bytes, up to 4 fighters):
 *   - Base + slot * 0x64 + 0x00 (0x3403A4): Character/fighter ID (0xFFFFFFFF = empty/inactive)
 *   - Base + slot * 0x64 + 0x10 (0x3403B4): Selected voice profile ID
 *   - Base + slot * 0x64 + 0x18 (0x3403BC): Intro speech played flag (byte, set to 1 by sub_00034CF0)
 *   - Base + slot * 0x64 + 0x19 (0x3403BD): Victory extro speech played flag (byte, set to 1 by sub_00034E10)
 *
 * sub_00034CF0 / sub_00034E10: Engine functions that trigger the fighter intro/extro voice line.
 * sub_00034DE0 / sub_00034FA0: Engine functions that stop the intro/extro voice line.
 */
static void speech_wrap_play_intro(void)
{
    /* In sub_00034CF0, esp+8 points to a pointer to the fighter index (0..3) */
    uint32_t p = MEM32(g_esp + 8);
    uint32_t fighter_idx = p ? MEM32(p) : 4u;
    uint8_t was_played = (fighter_idx < 4u) ? MEM8(fighter_idx * 0x64u + 0x3403BCu) : 1u;
    sub_00034CF0();
    if (fighter_idx < 4u && !was_played && MEM8(fighter_idx * 0x64u + 0x3403BCu) != 0u) {
        uint32_t slot = 0;
        for (uint32_t f = 0; f < fighter_idx; f++) {
            if (MEM32(f * 0x64u + 0x3403A4u) != 0xFFFFFFFFu &&
                MEM32(f * 0x64u + 0x3403B4u) != 0xFFFFFFFFu) {
                slot++;
            }
        }
        pc_speech_subs_play_intro(slot);
    }
}

static void speech_wrap_stop_intro(void)
{
    pc_speech_subs_reset();
    sub_00034DE0();
}

static void speech_wrap_play_extro(void)
{
    /* In sub_00034E10, esp+8 points to a pointer to the winning fighter index (0..3) */
    uint32_t p = MEM32(g_esp + 8);
    uint32_t fighter_idx = p ? MEM32(p) : 4u;
    uint8_t was_played = (fighter_idx < 4u) ? MEM8(fighter_idx * 0x64u + 0x3403BDu) : 1u;
    sub_00034E10();
    if (fighter_idx < 4u && !was_played && MEM8(fighter_idx * 0x64u + 0x3403BDu) != 0u) {
        pc_speech_subs_play_extro(fighter_idx);
    }
}

static void speech_wrap_stop_extro(void)
{
    pc_speech_subs_reset();
    sub_00034FA0();
}

recomp_func_t recomp_lookup_manual(uint32_t xbox_va)
{
    if (xbox_va == 0x000796A0u) return photo_battle_render;
    if (xbox_va == 0x00079A50u) return photo_battle_leave;
    if (xbox_va == 0xFE000064u) return speech_wrap_NtReadFile;
    if (xbox_va == 0xFE000068u) return speech_wrap_NtCreateFile;
    if (xbox_va == 0xFE00006Cu) return speech_wrap_NtClose;
    if (xbox_va == 0xFE0000D0u) return speech_wrap_NtOpenFile;
    if (xbox_va == 0xFE0001A8u) return speech_wrap_IoCreateFile;
    if (xbox_va == 0x00034CF0u) return speech_wrap_play_intro;
    if (xbox_va == 0x00034DE0u) return speech_wrap_stop_intro;
    if (xbox_va == 0x00034E10u) return speech_wrap_play_extro;
    if (xbox_va == 0x00034FA0u) return speech_wrap_stop_extro;
    if (xbox_va == 0x00029500u && defjam_fighter_research_active()) return fighter_archive_allocate;
    if (xbox_va >= 0xfe000000u) {
        recomp_func_t observer = djtt_crib_save_io_bridge(xbox_va);
        if (observer) return observer;
    }
    if (xbox_va == 0x0009ECB0u) return sub_0009ECB0;
    if (xbox_va == 0x00023FF0u) return sub_00023FF0;
    if (xbox_va == 0x000766B0u)
        return sub_000766B0;
    if (xbox_va == 0x001BAA00u && input_latency_on())
        return sub_001BAA00;
    if (xbox_va == 0x0027E075u && (input_latency_on() || input_consumption_on())) return sub_0027E075;
    if (xbox_va == 0x000DC970u && input_late_on()) return sub_000DC970;
    if (xbox_va == 0x001EB980u && input_late_on()) return sub_001EB980;
    if (xbox_va == 0x000D7BF0u && input_late_on()) return sub_000D7BF0;
    if (xbox_va == 0x001EBBE0u && input_late_on()) return sub_001EBBE0;
    if (xbox_va == 0x001EBE10u && input_late_on()) return sub_001EBE10;
    if (xbox_va == 0x001EBEA0u && input_late_on()) return sub_001EBEA0;
    if (xbox_va == 0x0002D9E0u && input_latency_on()) return sub_0002D9E0;
    if (xbox_va == 0x00079280u && input_latency_on()) return sub_00079280;
    if (xbox_va == 0x00079FA0u && input_latency_on()) return sub_00079FA0;
    if (xbox_va == 0x0012C310u && getenv("RECOMP_TRACE_VOICE"))
        return trace_voice_render;
    /* This hook sees indirect calls only, so it suits a trace wrapper or a
     * conditional override. A function with direct callers is replaced
     * instead by defining it in this file: the recompiler reads this file and
     * stops generating any body it finds here. */
    int i;

    if (xbox_va == 0x000D1270u && getenv("RECOMP_TRACE_SLEEP"))
        return trace_sleep_caller;
    if (xbox_va == 0x00068BA0u)
        return funccall_hook;
    if (xbox_va == 0x00055A20u) return team_select_wrap;
    if (xbox_va == 0x000557C0u) return battle_cpu_controller_return;
    if (xbox_va == 0x0004A3D0u) return battle_cpu_created_attributes;
    if (xbox_va == 0x0004C060u) return battle_cpu_result_thumb;
    { recomp_func_t native_hub = djtt_native_hub_callback(xbox_va);
      if (native_hub) return native_hub; }
    if (xbox_va == 0x00046E40u) {   /* Game.StartGame, src/patches/dev_unlock.c */
        extern recomp_func_t defjam_start_game_hook(void);
        recomp_func_t w = defjam_start_game_hook();
        if (w)
            return w;
    }

    if (s_trace_count < 0)
        trace_parse();
    for (i = 0; i < s_trace_count; i++)
        if (s_trace_va[i] == xbox_va)
            return s_trace_slots[i];

    return (recomp_func_t)0;
}

/* â”€â”€ ICALL failure logging â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */

/*
 * Called when RECOMP_ICALL cannot resolve a target address.
 * This usually means one of:
 *   - A vtable dispatch to an address not in the dispatch table
 *   - A function pointer loaded from uninitialized or corrupt memory
 *   - A kernel thunk address that the bridge doesn't handle
 *
 * During early bring-up you will see many of these. Most are harmless
 * (the ICALL macro pops the dummy return address and continues).
 * Focus on the ones that cause crashes or incorrect behavior.
 */
extern ptrdiff_t g_xbox_mem_offset;
#if defined(_MSC_VER)
extern __declspec(thread) uint32_t g_esp;
extern __declspec(thread) uint32_t g_ecx;
#else
extern __thread uint32_t g_esp;
extern __thread uint32_t g_ecx;
#endif

/* Set by RECOMP_ITAIL_AT around a tail jump, zero otherwise. */
#ifndef RECOMP_ITAIL_RUNTIME_OWNED
uint32_t g_itail_site;
#endif

void recomp_icall_fail_log(uint32_t va)
{
    fprintf(stderr, "[ICALL] Failed to resolve VA 0x%08X (total calls: %llu)\n",
            va, (unsigned long long)g_icall_count);

    if (g_itail_site) {
        /* A tail jump: no return address was pushed, so the stack says
         * nothing. The lifter recorded the jump site instead, and for a
         * switch that is the dispatch whose table was read out of
         * range. */
        fprintf(stderr, "  tail jump at guest 0x%08X (a switch dispatch; "
                        "its jump table read out of range)\n",
                g_itail_site);
        fflush(stderr);
        return;
    }

    /* Where the call was made from, which the target alone never says.
     *
     * The lifter pushes the guest return address immediately before an
     * indirect call, so it is the word at the top of the guest stack when
     * this runs. A target of 0x000000FF is plainly not an address, and the
     * only useful question about it is which call site read a byte where a
     * function pointer belonged. Printing the return address answers that
     * directly: it symbolizes straight back to the caller through the
     * lifted source. */
    if (g_esp) {
        uint32_t ret = *(volatile uint32_t *)((uintptr_t)g_esp
                                            + (uintptr_t)g_xbox_mem_offset);
        fprintf(stderr, "  called from guest 0x%08X (esp 0x%08X)\n", ret, g_esp);
    }

    /* Dump last 16 call targets from the ring buffer */
    fprintf(stderr, "  Recent ICALL targets:\n");
    for (int i = 0; i < 16; i++) {
        int idx = (g_icall_trace_idx - 16 + i) & 15;
        if (g_icall_trace[idx])
            fprintf(stderr, "    [%2d] 0x%08X\n", i, g_icall_trace[idx]);
    }
    fflush(stderr);
}

/* An indirect call whose target is not code: a null or wild function pointer.
 *
 * Skipping these is right -- calling a data address is worse -- but skipping
 * them *silently* is not. They almost always arrive inside a loop, so the
 * symptom is a hang with no output rather than a diagnosable null vtable call.
 *
 * Rate-limited per address: a spin can produce millions of these, and the
 * useful information is which addresses occur, not how often.
 */
void recomp_icall_not_code_log(uint32_t va)
{
    enum { SLOTS = 16 };
    static uint32_t seen[SLOTS];
    static uint64_t hits[SLOTS];
    static int count;
    int i;

    for (i = 0; i < count; i++)
        if (seen[i] == va)
            break;
    if (i == count) {
        if (count == SLOTS)
            return;
        seen[count] = va;
        hits[count] = 0;
        count++;
    }
    hits[i]++;
    /* Report at 1, 10, 100, 1000 ... rather than once. A single line says a
     * wild pointer was skipped; the progression says it is being skipped in a
     * loop, which is the difference between a curiosity and the reason the
     * title is hung. */
    {
        uint64_t n = hits[i];
        while (n >= 10 && n % 10 == 0)
            n /= 10;
        if (n != 1)
            return;
    }
    fprintf(stderr, "[ICALL] target 0x%08X is not code -- skipped %llu time(s) "
                    "(null or wild function pointer, at call #%llu)\n",
            va, (unsigned long long)hits[i],
            (unsigned long long)g_icall_count);

    /* And where from. RECOMP_ICALL_SAFE calls this before restoring the
     * stack, so the guest return address the lifter pushed for the call is
     * still the top word -- which turns "something called a null pointer"
     * into a line of lifted C. */
    if (g_esp) {
        uint32_t ret = *(volatile uint32_t *)((uintptr_t)g_esp
                                            + (uintptr_t)g_xbox_mem_offset);
        fprintf(stderr, "  called from guest 0x%08X\n", ret);
        /* And the object, since most of these are virtual calls: ecx is
         * the this pointer and the first word of it is the vtable. A null
         * slot in a real vtable and a null vtable on a half-built object
         * look identical from the call site and want different fixes. */
        fprintf(stderr, "  this 0x%08X\n", g_ecx);
        /* The stack too. A vtable thunk has no direct callers to grep for,
         * so the only way to learn who invoked it with a null object is to
         * read the frames above it while they are still there. A scan, so
         * some entries are stale -- scripts/guest-stack.py filters the same
         * shape against the real call sites. */
        {
            int k, shown = 0;
            for (k = 0; k < 256 && shown < 16; k++) {
                uint32_t slot = g_esp + (uint32_t)(k * 4);
                uint32_t v;
                if (slot < 0x1000u || slot >= 0x04000000u) break;
                v = *(volatile uint32_t *)((uintptr_t)slot
                                         + (uintptr_t)g_xbox_mem_offset);
                if (v >= 0x00010000u && v < 0x00400000u) {
                    fprintf(stderr, "    [esp+%-3d] 0x%08X\n", k * 4, v);
                    shown++;
                }
            }
        }
        if (g_ecx >= 0x1000u && g_ecx < 0x84000000u) {
            uint32_t vt = *(volatile uint32_t *)((uintptr_t)g_ecx
                                               + (uintptr_t)g_xbox_mem_offset);
            fprintf(stderr, "  this 0x%08X vtable 0x%08X\n", g_ecx, vt);
        }
    }
    fflush(stderr);
}


/*
 * Direct3D's fence insert (sub_0021EB90), entered: hold the calling thread
 * while the push-buffer executor is far behind.
 *
 * Direct3D numbers a fence every time it kicks the push buffer (the counter
 * at device+0x2C, in steps of two) and the GPU reports the last one it
 * reached through the semaphore the device's +0x30 points at. Its free-space
 * arithmetic finds the GPU's position from that fence in a small table, which
 * holds on a console because the GPU is never more than a few fences behind.
 * The optimised build submits faster than the executor draws: at 24 to 40
 * fence numbers of lag Direct3D judged space free that was not, wrote the next
 * lap over commands still to be run ("[PB] D3D overran the executor"), the
 * executor read the new data as commands, and the title died in its own
 * interrupt-time fixup a moment later. A debug build idles at a lag of 2 and
 * peaks around 12.
 *
 * So this waits, yielding, until the lag is back under 16 or 100 ms have
 * passed (the executor may itself be waiting on this thread).
 * RECOMP_FENCE_HOLD=0 turns it off.
 */
void sub_0021EB90_enter(void)
{
    static int on = -1, wait_on, stats;
    static LARGE_INTEGER freq;
    static unsigned holds, timeouts, checks, waits, signals;
    static double wall_ms;
    uint32_t dev, sem;
    LARGE_INTEGER t0, t1;

    if (on < 0) {
        const char *e = getenv("RECOMP_FENCE_HOLD");
        on = !(e && *e == '0');
        e = getenv("RECOMP_FENCE_WAIT");
        wait_on = e && *e == '1';
        e = getenv("RECOMP_STREAM2_STATS");
        stats = e && *e == '1';
        QueryPerformanceFrequency(&freq);
    }
    if (!on)
        return;
    dev = MEM32(0x234768);
    if (dev < 0x10000u)
        return;
    sem = MEM32(dev + 0x30);
    if (sem < 0x10000u || (uint32_t)(MEM32(dev + 0x2C) - MEM32(sem)) < 16u)
        return;
    QueryPerformanceCounter(&t0);
    for (;;) {
        if (wait_on) {
            uint32_t epoch = xbox_Nv2aProgressEpoch();
            unsigned remaining;
            /* Snapshot before the predicate; notify between it and Wait is
             * retained in the epoch. A 2 ms recheck covers guest-only writes. */
            if ((uint32_t)(MEM32(dev + 0x2C) - MEM32(sem)) < 16u) break;
            QueryPerformanceCounter(&t1);
            if ((t1.QuadPart - t0.QuadPart) * 10 > freq.QuadPart) { timeouts++; break; }
            remaining = (unsigned)(100 - (t1.QuadPart - t0.QuadPart) * 1000 / freq.QuadPart);
            if (!remaining) remaining = 1;
            waits++;
            signals += xbox_Nv2aProgressWait(epoch, remaining < 2 ? remaining : 2) != 0;
        } else SwitchToThread();
        if (stats) checks++;
        if ((uint32_t)(MEM32(dev + 0x2C) - MEM32(sem)) < 16u)
            break;
        QueryPerformanceCounter(&t1);
        if ((t1.QuadPart - t0.QuadPart) * 10 > freq.QuadPart) {
            timeouts++;
            break;
        }
    }
    if (stats) {
        QueryPerformanceCounter(&t1);
        wall_ms += (double)(t1.QuadPart - t0.QuadPart) * 1000.0 / freq.QuadPart;
    }
    holds++;
    if (stats && (holds <= 5 || (holds & (holds - 1)) == 0 || holds % 512 == 0))
        fprintf(stderr, "[S2FENCE] wait=%d holds=%u checks=%u waits=%u signals=%u timeouts=%u wall_ms=%.3f\n",
                wait_on, holds, checks, waits, signals, timeouts, wall_ms);
    if (holds <= 5 || (holds & (holds - 1)) == 0)
        fprintf(stderr, "[FENCE] held the title for the executor (#%u, %u timed out)\n",
                holds, timeouts);
}

/*
 * The display's gamma ramp.
 *
 * Direct3D's SetGammaRamp ends in sub_002203C6(this, ramp): 256 bytes each of
 * red, green and blue, written one at a time to the RAMDAC's palette port
 * (0xFD6813C9). That page is plain memory here, so the ramp went nowhere. The
 * title sets one at start-up and it is not the identity: an S curve (32 -> 18,
 * 64 -> 52, 128 -> 125, 192 -> 198, 224 -> 233) that deepens the shadows,
 * which is why everything looked lighter than the console. The runtime's
 * Direct3D layer already applies a ramp at presentation (d3d8_gamma.c); this
 * hands it the title's, after the player's brightness (src/patches/picture.c, which
 * also keeps g_recomp_gamma, the same ramp for captures, which are read before
 * presentation). RECOMP_GAMMA=0 leaves the title's ramp out.
 */
void sub_002203C6_enter(void)
{
    uint8_t ramp[3 * 256];
    static int on = -1;
    static unsigned sets;
    uint32_t src = MEM32(g_esp + 4);
    int i;

    if (on < 0) {
        const char *e = getenv("RECOMP_GAMMA");
        on = !(e && *e == '0');
    }
    if (!on || src < 0x10000u)
        return;
    for (i = 0; i < 3 * 256; i++)
        ramp[i] = MEM8(src + i);
    picture_title_ramp(ramp);
    if (sets++ < 4)
        fprintf(stderr, "[GAMMA] ramp set: 32 -> %u, 64 -> %u, 128 -> %u, 192 -> %u, 224 -> %u\n",
                ramp[32], ramp[64], ramp[128], ramp[192], ramp[224]);
}

/*
 * The venue vignette ([display] vignette, vignette_strength; src/patches/picture.c).
 * sub_000D9AF0 is the platform tint's per-frame draw, whose last argument turns the
 * "Vignette Quad" on; sub_00028460 sets a quad's colour, where a weaker vignette
 * gets its alpha and blend.
 */
void sub_000D9AF0_enter(void) { picture_tint_draw_enter(); }
void sub_00028460_enter(void) { picture_quad_color_enter(); }

/*
 * The rest of the venue post effects ([display] color_tint, scratches). sub_000D8C40 draws the
 * current variance each frame (its entry logs it with RECOMP_POSTFX_TRACE=1); sub_000D8AD0 is
 * the film scratch overlay it calls when the variance's ScratchesEnable is set (thiscall, no
 * arguments, plain ret), skipped when scratches are off.
 */
void sub_000D8C40_enter(void) { picture_postfx_enter(); }
extern void sub_000D8AD0_gen(void);
void sub_000D8AD0(void)
{
    if (!picture_scratches_on()) {
        g_esp += 4;     /* thiscall, no arguments: the return address */
        return;
    }
    sub_000D8AD0_gen();
}

/*
 * Widescreen (src/patches/widescreen.c, docs/widescreen/02-design.md).
 *
 * sub_0001A4E0 is the scene viewport's GetViewParams(this, mode, &fov, &aspect,
 * &y, &height), thiscall, `ret 0x14`, and the one place every 3D view gets its
 * aspect: a 4:3 literal (mode 0), the cutscenes' 16:9 letterbox (mode 1) or the
 * viewport's own width/height (mode 2). With widescreen off it does exactly what
 * the original did; on, full-screen views are widened (Hor+) and cutscenes follow
 * the cutscene setting.
 */
#include "patches/widescreen.h"

/* Sub-view rectangles follow the centred 2D (src/patches/widescreen.c). */
extern void ws_view_rect_enter(void);
void sub_0001A7A0_enter(void) { ws_view_rect_enter(); }

void sub_0001A4E0(void)
{
    ws_view_params(g_ecx, MEM32(g_esp + 4), MEM32(g_esp + 8), MEM32(g_esp + 12),
                   MEM32(g_esp + 16), MEM32(g_esp + 20));
    g_esp += 24; /* thiscall: return address and five arguments */
}

/* Investigation probes for the 2D placement work (RECOMP_WS_TRACE2D=1; off: nothing). */
extern void ws_trace_pos(void), ws_trace_vtx_arr(void), ws_trace_vtx(void);
void sub_00028F90_enter(void) { ws_trace_pos(); }
void sub_0002E390_enter(void) { ws_trace_vtx_arr(); }
void sub_0002E470_enter(void) { ws_trace_vtx(); }


/* Participant-local normal bindings: restore ownership before native part
 * destruction and validate private packed bytes at the actual stream consumer. */
#include "patches/fighter_caf_face.h"
void sub_00099BA0_enter(void) {defjam_caf_normals_release(g_ecx,MEM32(g_esp+4));}
extern void sub_00118030_gen(void);
void sub_00118030(void) {
    if(defjam_caf_normals_stream(MEM32(0x3a597c),MEM32(0x3a5978)))sub_00118030_gen();
    else {g_eax=MEM32(0x3a5388);MEM32(0x3a5978)+=8;g_esp+=4;} /* native parameter advance and ret */
}

/* Supply a participant-local copy of the skin matrices for the private eye rig. */
extern void sub_00118E30_gen(void);
extern uint32_t private_eye_palette(uint32_t,uint32_t);
void sub_00118E30(void) {
    uint32_t arg=g_esp+28, original=MEM32(arg);
    MEM32(arg)=private_eye_palette(MEM32(g_esp+4),original);
    sub_00118E30_gen();
    MEM32(arg)=original;
}
