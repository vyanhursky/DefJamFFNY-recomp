/* Game-state telemetry for the scenario harness, enabled by RECOMP_TEST_OBSERVATIONS=1.
 *
 * Emits two kinds of line on stderr:
 *
 *   [TEST-STATE] {...}   a sample of the match and the four fighter records every
 *                        STATE_PERIOD fight steps: raw fields, for calibration and
 *                        for a report to plot.
 *   [TEST-EVENT] {...}   an edge the harness asserts on: rng, match_start, movement,
 *                        attack, damage, result, match_over.
 *
 * Everything is specific to the verified USA dump. The addresses come from
 * docs/research/simulation-tick.md, match-end-state.md and fighter-record-fields.md;
 * docs/research/combat-telemetry.md says which were confirmed against live fights.
 *
 * "step" counts entries to sub_00087700, the routine that advances a live fight
 * by one simulation step. It restarts at each match start. It is not a count of
 * presented frames: the game runs zero to four steps per frame.
 *
 * The probes read guest memory and never write it, with opt-in exceptions
 * that exist so a scenario can be repeated:
 *   RECOMP_TEST_RNG_SEED=<n>  replaces the seed argument of the match's random
 *     number generator, which the game otherwise takes from the time-stamp counter;
 *   RECOMP_TEST_ISOLATE_CROWD=1  removes the other things that make two runs of one pinned
 *     fight differ on a slow host (docs/research/deck-determinism-98.md): the match logic's two
 *     time-seeded generators are seeded too, the fighters meet no spectators, and the general-
 *     purpose generator, which code outside the fight step also draws from, restarts from the
 *     step number at every step (all below). It changes how the fight plays, so a run with it
 *     has its own golden stream;
 *   RECOMP_TEST_INPUT=<file>  replaces a fighter's pad input, step by step (below).
 *   RECOMP_TEST_INPUT_AXES=<file> replaces only the selected pad's two left
 *     stick words at the same input boundary; no actor state is written.
 *   RECOMP_TEST_INPUT_RELEASES=1 derives pad release edges from the scripted
 *     button transitions so the original suppression mask can consume them.
 *   RECOMP_DJTT_HEALTH_CARRY_FILE=<file> initializes the bounded SE1170 CAP/Bless
 *     fixture's starting health once; see djtt_story_health_carry.c. This is an
 *     explicit current/recoverable/cached-ratio initialization, separate from
 *     combat telemetry.
 */
#include "host.h"
#include <stdarg.h>
#ifndef _MSC_VER
#include <stdatomic.h>
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "recomp/gen/recomp_types.h"
#include "recorder.h"
#include "test_observations.h"
#include "input_latency.h"
#include "input_consumption.h"
#ifdef XBOXRECOMP_HAVE_SDL3
#include <SDL3/SDL.h>
#include "input_host.h"
#endif
#include "test_input_axes.h"
#include "djtt_pose_trace.h"
#include "djtt_story_capture.h"
#include "djtt_combat_capture.h"
#include "djtt_story_health_carry.h"
#include "djtt_campaign_protocol.h"

#define ACTORS        0x003B92E0u
#define STRIDE        0x12E8u
#define SLOTS         4
#define STATE_PERIOD  30            /* fight steps between [TEST-STATE] samples */

/* Match globals (match-end-state.md, simulation-tick.md). */
#define G_FLAGS       0x003B9054u   /* bit 0x08: match decided */
#define G_PHASE       0x003B8F30u   /* 0 start, 1 fighting, 2 decided, 3 finished */
#define G_WINNER      0x003B8F40u
#define G_CLOCK_MIN   0x003B9030u
#define G_CLOCK_SEC   0x003B9034u
#define G_MATCH_TYPE  0x003B9084u
#define G_TIME_SCALE  0x003B8F2Cu
#define G_RNG_UTIL    0x0039C160u   /* a general-purpose generator also drawn outside the fight step */
#define G_RNG_STATE   0x003C1404u   /* the match random number generator's state word */

/* Fighter record fields (fighter-record-fields.md). */
#define F_SLOT        0x28u         /* 0xFFFFFFFF when the slot is unused */
#define F_CHARACTER   0x2Cu
#define F_STATE       0x30u
#define F_POS_X       0x44u
#define F_POS_Y       0x48u
#define F_POS_Z       0x4Cu
#define F_FACING      0x54u
#define F_HEALTH      0x350u
#define F_HEALTH_MAX  0x354u
#define F_CONTROL     0x937u        /* bit 0: CPU */
#define F_HELD        0x9E0u
#define F_PRESSED     0x9F0u
#define F_STICK_X     0x9FCu
#define F_STICK_Y     0xA00u

#define DIRECTION_BITS 0x3000Fu     /* d-pad nibble, left stick, right stick */
#define ACTION_BITS    0x30F0u      /* 0x10 0x20 0x40 0x80 0x1000 0x2000 */
#define MOVE_DISTANCE  2.0f         /* world units walked during one hold of a direction */
#define MOVE_STEP_MAX  1.0f         /* a larger change in one step is a reposition, not a walk */

#ifdef _MSC_VER
static volatile LONG64 owned_match_step;
#define atomic_store_explicit(ptr, n, order) InterlockedExchange64(ptr, n)
#define atomic_fetch_add_explicit(ptr, n, order) InterlockedExchangeAdd64(ptr, n)
#define atomic_load_explicit(ptr, order) InterlockedCompareExchange64(ptr, 0, 0)
#else
static atomic_uint_fast64_t owned_match_step;
#endif
static LONG64 s_step;               /* fight steps since the last match start */
static LONG s_match;                /* match ordinal in this process */
static volatile LONG s_performance_step = -1;
static int s_in_match, s_setup_due, s_over_reported;
static int s_moved[SLOTS], s_holding[SLOTS];
static float s_hold_x[SLOTS], s_hold_z[SLOTS], s_path[SLOTS];
static LONG64 s_press_step[SLOTS];
static uint32_t s_press_bits[SLOTS];
static LONG s_budget = 20000;       /* lines; a runaway must not fill the disk */
static int s_dump_pad;              /* RECOMP_TEST_PAD_DUMP=1: raw pad entries in the samples */

/* Each line is built whole and written with one call: stderr is shared with
 * every other thread's log, and a line assembled from several writes had other
 * output land in the middle of its JSON. */
static HOST_TLS char s_line[4096];
static HOST_TLS size_t s_len;

static void put(const char *format, ...)
{
    va_list args;
    int n;
    if (s_len >= sizeof(s_line) - 1) return;
    va_start(args, format);
    n = vsnprintf(s_line + s_len, sizeof(s_line) - s_len, format, args);
    va_end(args);
    if (n < 0) return;
    s_len += (size_t)n;
    if (s_len > sizeof(s_line) - 1) s_len = sizeof(s_line) - 1;
}

static void end_line(void)
{
    /* A line that filled the buffer was cut short and is not valid JSON: drop it. */
    if (s_len < sizeof(s_line) - 1) {
        fprintf(stderr, "%s}\n", s_line);
        /* And into the play-test recorder's events.jsonl, as {"kind":"game","tag":...}. */
        if (recorder_on() && s_line[0] == '[') {
            const char *close = strchr(s_line, ']');
            const char *brace = close ? strchr(close, '{') : NULL;
            if (brace) {
                char fields[4200];
                snprintf(fields, sizeof fields, "\"tag\":\"%.*s\",%s", (int)(close - s_line - 1), s_line + 1,
                         brace + 1);
                recorder_event("game", fields);
            }
        }
    }
    s_len = 0;
    s_line[0] = 0;
}

/* The fight step for the recorder's frame rows; -1 outside a fight or without the probes. */
long long defjam_test_current_step(void)
{
    return defjam_test_observations_enabled() && s_in_match ? (long long)s_step : -1;
}

long long defjam_performance_current_step(void)
{
    return InterlockedCompareExchange(&s_performance_step, 0, 0);
}

static uint32_t record(int slot) { return ACTORS + (uint32_t)slot * STRIDE; }

static float f32(uint32_t address)
{
    uint32_t bits = MEM32(address);
    float value;
    memcpy(&value, &bits, sizeof(value));
    return isfinite(value) ? value : 0.0f;
}

static int active(int slot) { return MEM32(record(slot) + F_SLOT) != 0xFFFFFFFFu; }

static int is_cpu(int slot)
{
    /* The byte at F_CONTROL, read through its containing dword. */
    return (int)((MEM32(record(slot) + (F_CONTROL & ~3u)) >> (8u * (F_CONTROL & 3u))) & 1u);
}

static int budget(void) { return InterlockedDecrement(&s_budget) >= 0; }

static void begin_line(const char *tag, const char *event)
{
    s_len = 0;
    put("[%s] {\"event\":\"%s\",\"match\":%ld,\"step\":%lld,\"host_ms\":%llu",
        tag, event, (long)s_match, (long long)s_step, (unsigned long long)GetTickCount64());
}

/* Isolated fighter lifecycle acceptance: actual SDL device removal/addition,
 * not a neutral guest-input override. SDL's joystick APIs are thread-safe.
 * The harness must end its menu script at Game.StartGame and have no combat
 * tail, otherwise its raw-report fallback could conceal a disconnected pad. */
#ifdef XBOXRECOMP_HAVE_SDL3
static SDL_Joystick *s_lifecycle_pad;
static SDL_JoystickID s_lifecycle_id;
static uint32_t s_lifecycle_characters[SLOTS], s_lifecycle_slots;

static void controller_lifecycle_fail(const char *why) {
    fprintf(stderr, "[TEST-EVENT] {\"event\":\"controller_lifecycle_error\",\"detail\":\"%s\"}\n", why);
    fflush(stderr); abort();
}

static void controller_lifecycle_cleanup(void) {
    if (!SDL_WasInit(SDL_INIT_JOYSTICK)) return;
    if (s_lifecycle_pad) SDL_CloseJoystick(s_lifecycle_pad);
    if (s_lifecycle_id) SDL_DetachVirtualJoystick(s_lifecycle_id);
    s_lifecycle_pad = NULL; s_lifecycle_id = 0;
}

static void controller_lifecycle_step(void) {
    static int enabled = -1;
    char name[80];
    XBOX_INPUT_STATE state;
    if (enabled < 0) {
        const char *flag = getenv("RECOMP_FIGHTER_TEST_HOTPLUG");
        enabled = flag && !strcmp(flag, "1");
    }
    if (!enabled) return;
    if (s_match != 1) controller_lifecycle_fail("Hotplug control requires a single match");
    if (s_step == 1) {
        int count = 0;
        SDL_JoystickID *ids = SDL_GetJoysticks(&count);
        if (!getenv("RECOMP_FIGHTER_WINDOW") || !getenv("RECOMP_FIGHTER_RESEARCH_SOD")
            || !xbox_HostInputActive() || !xbox_HostInputSlotIsVirtual(0)
            || xbox_HostInputSlotInfo(0, name, sizeof name) != 1 || strcmp(name, "Virtual test pad")
            || !ids || count != 1 || !SDL_IsJoystickVirtual(ids[0]))
            controller_lifecycle_fail("Hotplug control requires one isolated virtual pad and no physical devices");
        s_lifecycle_id = ids[0]; SDL_free(ids);
        s_lifecycle_pad = SDL_OpenJoystick(s_lifecycle_id);
        if (!s_lifecycle_pad) controller_lifecycle_fail("Cannot retain test joystick");
        atexit(controller_lifecycle_cleanup);
        for (int slot = 0; slot < SLOTS; ++slot) if (active(slot)) {
            s_lifecycle_slots |= 1u << slot;
            s_lifecycle_characters[slot] = MEM32(record(slot) + F_CHARACTER);
        }
    }
    for (int slot = 0; slot < SLOTS; ++slot) if (s_lifecycle_slots & (1u << slot))
        if (!active(slot) || MEM32(record(slot) + F_CHARACTER) != s_lifecycle_characters[slot])
            controller_lifecycle_fail("Participant identity changed during controller lifecycle");
    if (s_step == 900) {
        SDL_CloseJoystick(s_lifecycle_pad); s_lifecycle_pad = NULL;
        if (!SDL_DetachVirtualJoystick(s_lifecycle_id)) controller_lifecycle_fail("Cannot detach test joystick");
        begin_line("TEST-EVENT", "controller_detach"); put(",\"id\":%u,\"slot\":0", s_lifecycle_id); end_line();
        s_lifecycle_id = 0;
    }
    if (s_step == 1080) {
        DWORD status = xbox_HostInputCurrentState(0, &state);
        uint32_t held = MEM32(record(0) + F_HELD), pressed = MEM32(record(0) + F_PRESSED);
        if (status != ERROR_DEVICE_NOT_CONNECTED || (held | pressed) & (ACTION_BITS | DIRECTION_BITS))
            controller_lifecycle_fail("Disconnected controller did not produce neutral native input");
        begin_line("TEST-EVENT", "controller_neutral");
        put(",\"slot\":0,\"status\":%lu,\"held\":%u,\"pressed\":%u", (unsigned long)status, held, pressed); end_line();
    }
    if (s_step == 1200) {
        SDL_VirtualJoystickDesc desc;
        SDL_INIT_INTERFACE(&desc);
        desc.type = SDL_JOYSTICK_TYPE_GAMEPAD;
        desc.naxes = SDL_GAMEPAD_AXIS_COUNT; desc.nbuttons = SDL_GAMEPAD_BUTTON_COUNT;
        desc.name = "Fighter lifecycle test pad";
        s_lifecycle_id = SDL_AttachVirtualJoystick(&desc);
        s_lifecycle_pad = s_lifecycle_id ? SDL_OpenJoystick(s_lifecycle_id) : NULL;
        if (!s_lifecycle_pad) controller_lifecycle_fail("Cannot reattach test joystick");
        SDL_SetJoystickVirtualAxis(s_lifecycle_pad, SDL_GAMEPAD_AXIS_LEFT_TRIGGER, -32768);
        SDL_SetJoystickVirtualAxis(s_lifecycle_pad, SDL_GAMEPAD_AXIS_RIGHT_TRIGGER, -32768);
        begin_line("TEST-EVENT", "controller_reattach"); put(",\"id\":%u,\"slot\":0", s_lifecycle_id); end_line();
    }
    if (s_step == 1320) {
        if (xbox_HostInputSlotInfo(0, name, sizeof name) != 1 || strcmp(name, "Fighter lifecycle test pad")
            || xbox_HostInputCurrentState(0, &state) != ERROR_SUCCESS || state.Gamepad.sThumbLX != 32767)
            controller_lifecycle_fail("Reattached controller did not resume its original host slot");
        begin_line("TEST-EVENT", "controller_rejoined");
        put(",\"id\":%u,\"slot\":0,\"host_lx\":%d,\"guest_held\":%u,\"identities_unchanged\":true",
            s_lifecycle_id, state.Gamepad.sThumbLX, MEM32(record(0) + F_HELD)); end_line();
    }
    if (s_lifecycle_pad && s_step >= 1200) {
        /* The replacement belongs to this test, so the menu script cannot
         * overwrite its controls through the toolkit's private virtual IDs.
         * No guest memory or USB report writes are used. */
        static const SDL_GamepadButton buttons[] = { SDL_GAMEPAD_BUTTON_SOUTH, SDL_GAMEPAD_BUTTON_EAST,
                                                    SDL_GAMEPAD_BUTTON_WEST, SDL_GAMEPAD_BUTTON_NORTH };
        SDL_SetJoystickVirtualAxis(s_lifecycle_pad, SDL_GAMEPAD_AXIS_LEFTX, 32767);
        for (unsigned i = 0; i < 4; ++i)
            if (!SDL_SetJoystickVirtualButton(s_lifecycle_pad, buttons[i], (s_step + i * 12) % 48 < 9))
                controller_lifecycle_fail("Cannot drive test joystick buttons");
    }
}
#else
static void controller_lifecycle_step(void) {
    if (getenv("RECOMP_FIGHTER_TEST_HOTPLUG")) {
        fprintf(stderr, "[TEST-EVENT] {\"event\":\"controller_lifecycle_error\",\"detail\":\"SDL3 required\"}\n");
        abort();
    }
}
#endif

static void put_fighters(void)
{
    int slot, first = 1;
    put(",\"fighters\":[");
    for (slot = 0; slot < SLOTS; slot++) {
        uint32_t r = record(slot);
        if (!active(slot)) continue;
        put("%s{\"slot\":%d,\"character\":%u,\"cpu\":%d,\"state\":%u,"
            "\"x\":%.4g,\"y\":%.4g,\"z\":%.4g,\"facing\":%.4g,"
            "\"health\":%.6g,\"health_max\":%.6g,\"held\":%u,\"pressed\":%u,"
            "\"stick_x\":%.3g,\"stick_y\":%.3g}",
            first ? "" : ",", slot, MEM32(r + F_CHARACTER), is_cpu(slot), MEM32(r + F_STATE),
            (double)f32(r + F_POS_X), (double)f32(r + F_POS_Y), (double)f32(r + F_POS_Z),
            (double)f32(r + F_FACING), (double)f32(r + F_HEALTH), (double)f32(r + F_HEALTH_MAX),
            MEM32(r + F_HELD), MEM32(r + F_PRESSED),
            (double)f32(r + F_STICK_X), (double)f32(r + F_STICK_Y));
        if (s_dump_pad) {
            /* Calibration only: the raw pad-table entry the fighter reads. */
            int i;
            s_len--;                                   /* reopen the object */
            put(",\"pad\":\"");
            for (i = 0; i < 8; i++)
                put("%08x", MEM32(0x003B8F48u + (uint32_t)slot * 0x20u + 4u * (uint32_t)i));
            put("\"}");
        }
        first = 0;
    }
    put("]");
}

static void put_slot_list(const char *name, uint32_t list)
{
    int i, first = 1;
    put(",\"%s\":[", name);
    /* Up to four slot indices ended by -1, on the guest stack or in guest data.
     * Anything outside guest RAM is not followed. */
    if (list >= 0x10000u && list < 0x04000000u - 16u) {
        for (i = 0; i < SLOTS; i++) {
            uint32_t value = MEM32(list + 4u * (uint32_t)i);
            if (value >= SLOTS) break;
            put("%s%u", first ? "" : ",", value);
            first = 0;
        }
    }
    put("]");
}


/* RECOMP_TEST_DRAWS=1: count every draw from a random generator by generator and
 * calling site, and report the counts at a few points of a match. Two runs whose
 * counts differ at the same point drew a different number of values on the way
 * there, which is how host-timed code (menus, loading) leaks into a fight.
 * The last line of a report has the generators' states, the game's own count of
 * screen updates (0x340538) and the count of background-crowd updates.
 * Generator 1 is the C runtime's rand, 2 the match generator; anything else is the
 * address of an object-form generator. */
#define DRAW_MAX 256
static struct { uint32_t generator, caller; LONG count; } s_draws[DRAW_MAX];
static LONG s_draw_used;
static SRWLOCK s_draw_lock = SRWLOCK_INIT;
static int s_draws_on = -1;
static LONG s_crowd_updates;         /* calls of the background crowd's update */

void defjam_test_draw(uint32_t generator, uint32_t caller)
{
    LONG i;
    if (s_draws_on < 0) s_draws_on = defjam_test_observations_enabled() && getenv("RECOMP_TEST_DRAWS") != NULL;
    if (!s_draws_on) return;
    AcquireSRWLockExclusive(&s_draw_lock);
    for (i = 0; i < s_draw_used; i++)
        if (s_draws[i].generator == generator && s_draws[i].caller == caller) break;
    if (i == s_draw_used && s_draw_used < DRAW_MAX) {
        s_draws[i].generator = generator;
        s_draws[i].caller = caller;
        s_draws[i].count = 0;
        s_draw_used++;
    }
    if (i < DRAW_MAX) s_draws[i].count++;
    ReleaseSRWLockExclusive(&s_draw_lock);
}

static void draws_report(const char *when)
{
    LONG i;
    if (s_draws_on <= 0) return;
    for (i = 0; i < s_draw_used; i++) {
        begin_line("TEST-DRAWS", when);
        put(",\"generator\":%u,\"caller\":%u,\"count\":%ld", s_draws[i].generator, s_draws[i].caller, s_draws[i].count);
        end_line();
    }
    begin_line("TEST-DRAWS", when);
    put(",\"utility_state\":%u,\"logic_state\":%u,\"match_state\":%u,\"screen_updates\":%u,\"crowd_updates\":%ld",
        MEM32(0x39C160), MEM32(0x37705C), MEM32(0x3C1404), MEM32(0x340538), s_crowd_updates);
    end_line();
}

/* sub_000DB870: the background crowd's animation update. Counted for the draw
 * report: it is called once a screen update, and one call more or fewer while the
 * match loads is enough to put the crowd in a different pose for the whole fight
 * (docs/research/crowd-nondeterminism.md). */
void defjam_test_crowd_update(void)
{
    if (s_draws_on > 0) InterlockedIncrement(&s_crowd_updates);
}

/* sub_001A4D90: the match is being set up. The records are filled by this call,
 * so the match_start event waits for the first step after it. */
void defjam_test_match_start(void)
{
    if (recorder_performance_on()) InterlockedExchange(&s_performance_step, 0);
    atomic_store_explicit(&owned_match_step,0,memory_order_relaxed);
    if (!defjam_test_observations_enabled()) return;
    djtt_combat_capture_reset();
    defjam_test_input_releases_reset();
    InterlockedIncrement(&s_match);
    draws_report("setup");
    s_dump_pad = getenv("RECOMP_TEST_PAD_DUMP") != NULL;
    s_step = 0;
    s_in_match = 1;
    s_setup_due = 1;
    s_over_reported = 0;
    memset(s_moved, 0, sizeof(s_moved));
    memset(s_holding, 0, sizeof(s_holding));
    memset(s_press_step, 0, sizeof(s_press_step));
    memset(s_press_bits, 0, sizeof(s_press_bits));
}

/* sub_001BC690(seed, increment): the match's random number generator is seeded. */
void defjam_test_rng(uint32_t stack)
{
    const char *want;
    uint32_t seed, increment;
    int forced = 0;
    if (!defjam_test_observations_enabled()) return;
    seed = MEM32(stack + 4);
    increment = MEM32(stack + 8);
    want = getenv("RECOMP_TEST_RNG_SEED");
    if (want && *want) {
        seed = (uint32_t)strtoul(want, NULL, 0);
        MEM32(stack + 4) = seed;        /* the one deliberate write; see the header */
        forced = 1;
    }
    if (!budget()) return;
    begin_line("TEST-EVENT", "rng");
    put(",\"seed\":%u,\"increment\":%u,\"forced\":%s", seed, increment, forced ? "true" : "false");
    end_line();
}

/* RECOMP_TEST_ISOLATE_CROWD=1 (see the header). The seed the pinned generators start from is the
 * run's RECOMP_TEST_RNG_SEED, or a constant when there is none. */
static int isolating(void)
{
    static int on = -1;
    if (on < 0) { const char *e = getenv("RECOMP_TEST_ISOLATE_CROWD"); on = e && *e == '1'; }
    return on && defjam_test_observations_enabled();
}

static uint32_t isolation_seed(void)
{
    const char *e = getenv("RECOMP_TEST_RNG_SEED");
    return (e && *e) ? (uint32_t)strtoul(e, NULL, 0) : 0x00D19DEFu;
}

/* Fighters against spectators. sub_001B8760 walks the spectator slot table (count at 0x3494E0, entries of 0x34
 * bytes from the pointer at 0x3494E4) once per fighter per step and sets bit 0x12 of the flags byte at
 * 0x3B8F20 for a fighter that is close enough to one. The slots' positions come from the spectators'
 * animations, which advance with the host's timing, so the same fight meets them at different steps in
 * different runs and the flag then changes what the CPU fighter plans (the first field to differ was
 * always the CPU fighter's brain, then its position). An isolated run therefore shows the loop an empty
 * table. The count is cleared before every step and the game puts it back with the table. */
#define SPECTATOR_COUNT 0x003494E0u

/* sub_00087700: one simulation step of a live fight is about to run. */
void defjam_test_step(void)
{
    input_latency_step();
    if (djtt_native_session_combat()) {
        unsigned match = djtt_story_campaign_owned_capture_match();
        if (match)
            djtt_campaign_v2_observe(match,atomic_fetch_add_explicit(&owned_match_step,1,memory_order_relaxed)+1);
    }
    int slot;
    if (recorder_performance_on() && s_performance_step >= 0)
        InterlockedIncrement(&s_performance_step);
    if (!defjam_test_observations_enabled() || !s_in_match) return;
    s_step++;
    controller_lifecycle_step();
    djtt_story_health_carry((uint32_t)s_match,(uint64_t)s_step);
    if (!djtt_native_session_combat())
        djtt_campaign_v2_observe((uint32_t)s_match,(uint64_t)s_step);
    djtt_combat_capture_tick();
    djtt_pair_capture_step(); /* Read the completed prior step, before test controls below. */
    if (isolating()) {
        MEM32(SPECTATOR_COUNT) = 0;
        /* The general-purpose generator (G_RNG_UTIL) is also drawn by effects that run once per presented
         * frame, and a host presents a different number of frames between two steps in different runs, so
         * its state at a step differs. In two pinned runs that were otherwise the same it was the one word
         * that differed (the last sample, step 1,771). Whether the fight draws from it was not shown; this
         * removes the question. */
        MEM32(G_RNG_UTIL) = (uint32_t)s_step * 2654435761u + 12345u;
    }
    if (s_step == 1 || s_step == 300 || s_step == 900) draws_report(s_step == 1 ? "step1" : s_step == 300 ? "step300" : "step900");

    if (s_setup_due) {
        s_setup_due = 0;
        if (budget()) {
            begin_line("TEST-EVENT", "match_start");
            put(",\"match_type\":%u", MEM32(G_MATCH_TYPE));
            put_fighters();
            end_line();
        }
    }

    for (slot = 0; slot < SLOTS; slot++) {
        uint32_t r = record(slot), pressed, held;
        if (!active(slot) || is_cpu(slot)) continue;
        /* A human fighter's action press, remembered so a hit it lands can be
         * tied to an input rather than to whatever else was going on. */
        pressed = MEM32(r + F_PRESSED) & ACTION_BITS;
        if (pressed) {
            s_press_step[slot] = s_step;
            s_press_bits[slot] = pressed;
        }
        /* Movement is distance covered during one unbroken hold of a direction,
         * measured from where the hold began. Distance from the spawn point
         * would also count the walk-in before the fight and being thrown. */
        held = MEM32(r + F_HELD);
        if (!(held & DIRECTION_BITS) || MEM32(G_PHASE) != 1u) {
            s_holding[slot] = 0;
        } else if (!s_holding[slot]) {
            s_holding[slot] = 1;
            s_path[slot] = 0.0f;
            s_hold_x[slot] = f32(r + F_POS_X);
            s_hold_z[slot] = f32(r + F_POS_Z);
        } else if (!s_moved[slot]) {
            float dx = f32(r + F_POS_X) - s_hold_x[slot], dz = f32(r + F_POS_Z) - s_hold_z[slot];
            float delta = (float)sqrt((double)(dx * dx + dz * dz));
            s_hold_x[slot] = f32(r + F_POS_X);
            s_hold_z[slot] = f32(r + F_POS_Z);
            /* Walking covers a fraction of a unit per step. A larger jump is the
             * game placing the fighter (the walk-in ending, a throw): not counted. */
            if (delta <= MOVE_STEP_MAX)
                s_path[slot] += delta;
            if (s_path[slot] > MOVE_DISTANCE && budget()) {
                s_moved[slot] = 1;
                begin_line("TEST-EVENT", "movement");
                put(",\"slot\":%d,\"distance\":%.4g,\"held\":%u,\"stick_x\":%.3g,\"stick_y\":%.3g",
                    slot, (double)s_path[slot], held,
                    (double)f32(r + F_STICK_X), (double)f32(r + F_STICK_Y));
                end_line();
            }
        }
    }

    /* Phase 2 or 3 is the game's own "decided". Bit 0x08 of the flag word, which
     * a reading of the code suggested, stayed clear through a knockout in a live
     * One on One (flags went 0x2 -> 0x6: bit 0x04 is the end-of-fight slow motion). */
    if (!s_over_reported && MEM32(G_PHASE) >= 2u && MEM32(G_PHASE) <= 3u) {
        s_over_reported = 1;
        if (budget()) {
            begin_line("TEST-EVENT", "match_over");
            put(",\"winner_slot\":%u,\"phase\":%u,\"clock\":[%u,%u]",
                MEM32(G_WINNER), MEM32(G_PHASE), MEM32(G_CLOCK_MIN), MEM32(G_CLOCK_SEC));
            put_fighters();
            end_line();
        }
    }

    if (s_step % (s_dump_pad ? 6 : STATE_PERIOD) == 1 && budget()) {
        begin_line("TEST-STATE", "sample");
        put(",\"flags\":%u,\"phase\":%u,\"clock\":[%u,%u],\"time_scale\":%.4g,\"rng\":%u,\"rng_util\":%u",
            MEM32(G_FLAGS), MEM32(G_PHASE), MEM32(G_CLOCK_MIN), MEM32(G_CLOCK_SEC), (double)f32(G_TIME_SCALE),
            MEM32(G_RNG_STATE), MEM32(G_RNG_UTIL));
        put_fighters();
        end_line();
    }
}

/* Called from the hit-resolution hook (sub_001A5DD0) with validated slots. */
void defjam_test_attack(int attacker, int defender)
{
    if (!s_in_match || attacker < 0 || defender < 0 || is_cpu(attacker)) return;
    if (!s_press_step[attacker] || !budget()) return;
    begin_line("TEST-EVENT", "attack");
    put(",\"slot\":%d,\"target_slot\":%d,\"pressed\":%u,\"steps_since_press\":%lld",
        attacker, defender, s_press_bits[attacker], (long long)(s_step - s_press_step[attacker]));
    end_line();
}

/* Called from the health-notify hook with a validated record and its values. */
void defjam_test_damage(int defender, float before, float after)
{
    if (!s_in_match || defender < 0 || !(after < before) || !budget()) return;
    begin_line("TEST-EVENT", "damage");
    put(",\"slot\":%d,\"cpu\":%d,\"health_before\":%.6g,\"health_after\":%.6g,\"health_max\":%.6g",
        defender, is_cpu(defender), (double)before, (double)after,
        (double)f32(record(defender) + F_HEALTH_MAX));
    end_line();
}

/* sub_001A6A80(winners, losers, code): the game records a result. */
void defjam_test_instant_ko(int slot)
{
    if (!defjam_test_observations_enabled() || !s_in_match) return;
    begin_line("TEST-EVENT", "instant_ko");
    put(",\"slot\":%d", slot);
    end_line();
}

void defjam_performance_match_end(void)
{
    if (recorder_performance_on()) InterlockedExchange(&s_performance_step, -1);
}

void defjam_test_result(uint32_t winners, uint32_t losers, uint32_t code)
{
    defjam_performance_match_end();
    if (djtt_story_campaign_owned_capture_match()) {
        uint64_t step=atomic_load_explicit(&owned_match_step,memory_order_relaxed);
        if (step) djtt_story_capture_result(winners, losers, code, (long long)step);
    }
    if (!defjam_test_observations_enabled() || !s_in_match || !budget()) return;
    begin_line("TEST-EVENT", "result");
    put(",\"code\":%u,\"decisive\":%s,\"draw\":%s,\"time_up\":%s", code & 0xFFFFu,
        (code & 1u) ? "true" : "false", (code & 4u) ? "true" : "false", (code & 0x40u) ? "true" : "false");
    put_slot_list("winners", winners);
    put_slot_list("losers", losers);
    put(",\"clock\":[%u,%u]", MEM32(G_CLOCK_MIN), MEM32(G_CLOCK_SEC));
    put_fighters();
    end_line();
    if (!djtt_native_session_combat())
        djtt_story_capture_result(winners, losers, code, (long long)s_step);
}

/* ---- Step-timed input (RECOMP_TEST_INPUT=<file>) ------------------------------
 *
 * Scripted pad input normally arrives through the emulated USB pad on the host's
 * clock, so the same script meets the game at a different simulation step every
 * run and no two fights are alike. With RECOMP_TEST_INPUT the pad-table entry a
 * fighter is about to read is replaced, for the whole match, by what the file
 * says for the current fight step. That is a write to guest memory, and it is
 * the point: the fight's input becomes a function of the step alone.
 *
 * File: one interval per line, `<slot> <first step> <last step> <hex buttons>`,
 * steps counted from the match start, `#` starts a comment. Buttons are the bits
 * of the pad-table word (0x1 0x2 0x4 0x8 directions with 0x8 = right; 0x10 0x20
 * 0x40 0x80 the four face buttons). A slot with no interval at a step gets 0.
 * Only slots named in the file are touched. The table is at PAD_TABLE, 0x20
 * bytes a slot; only its first word (the buttons) is written.
 */
#define PAD_TABLE     0x003B8F48u
#define INPUT_MAX     16384

typedef struct { int slot; LONG64 first, last; uint32_t buttons; } InputSpan;
static InputSpan s_input[INPUT_MAX];
static int s_input_count = -1;      /* -1: not loaded */
static int s_input_slots;           /* bit n: slot n is scripted */

static void input_load(void)
{
    const char *path = getenv("RECOMP_TEST_INPUT");
    char line[256];
    FILE *f;
    s_input_count = 0;
    s_input_slots = 0;
    if (!path || !*path) return;
    f = fopen(path, "r");
    if (!f) {
        fprintf(stderr, "[TEST-EVENT] {\"event\":\"input_error\",\"detail\":\"cannot open the step-input file\"}\n");
        return;
    }
    while (fgets(line, sizeof(line), f) && s_input_count < INPUT_MAX) {
        InputSpan span;
        long long first, last;
        unsigned buttons;
        char *hash = strchr(line, '#');
        if (hash) *hash = 0;
        if (sscanf(line, "%d %lld %lld %x", &span.slot, &first, &last, &buttons) != 4) continue;
        if (span.slot < 0 || span.slot >= SLOTS || first < 1 || last < first) continue;
        span.first = first;
        span.last = last;
        span.buttons = buttons;
        s_input[s_input_count++] = span;
        s_input_slots |= 1 << span.slot;
    }
    fclose(f);
    fprintf(stderr, "[TEST-EVENT] {\"event\":\"input_loaded\",\"intervals\":%d,\"slots\":%d}\n",
            s_input_count, s_input_slots);
}

/* sub_001BAA00(record): a fighter is about to read its pad-table entry. */
void defjam_test_input(uint32_t actor)
{
    int slot, i;
    uint32_t buttons = 0;
    input_consumption_fighter(actor);
    defjam_input_latency_actor(actor, 0);
    if (!defjam_test_observations_enabled()) return;
    defjam_test_input_axes(actor,(long long)s_step,s_in_match);
    if (s_input_count < 0) input_load();
    if (!s_input_slots || !s_in_match) return;
    if (actor < ACTORS || actor >= ACTORS + SLOTS * STRIDE || (actor - ACTORS) % STRIDE) return;
    slot = (int)((actor - ACTORS) / STRIDE);
    if (!(s_input_slots & (1 << slot))) return;
    for (i = 0; i < s_input_count; i++)
        if (s_input[i].slot == slot && s_step >= s_input[i].first && s_step <= s_input[i].last)
            buttons |= s_input[i].buttons;
    MEM32(PAD_TABLE + (uint32_t)slot * 0x20u) = buttons;      /* the deliberate write; see above */
    defjam_test_input_releases((unsigned)slot,buttons,(long long)s_step);
}

void defjam_input_latency_actor(uint32_t actor, int after)
{
    uint32_t words[12];
    uint32_t pad;
    int slot, i;
    if (!input_latency_on() || actor < ACTORS || actor >= ACTORS + SLOTS * STRIDE ||
        (actor - ACTORS) % STRIDE) return;
    slot = (int)((actor - ACTORS) / STRIDE);
    pad=MEM32(actor+F_SLOT);
    if (pad>=8) return;
    pad=MEM32(0x003B9098u+pad*4u);
    if (pad>=8) return;
    for (i = 0; i < 8; i++) words[i] = MEM32(PAD_TABLE + pad * 0x20u + (uint32_t)i * 4u);
    words[8] = MEM32(actor + F_HELD);
    words[9] = MEM32(actor + F_PRESSED);
    words[10] = MEM32(actor + F_STATE);
    words[11] = (MEM32(actor + (F_CONTROL & ~3u)) >> (8u * (F_CONTROL & 3u))) & 1u;
    words[11] |= pad << 8;
    input_latency_guest(slot, words, after);
}

/* sub_001AD220(seed): the four per-fighter AI generators (0x3BFC70, 0x88 apart)
 * are seeded, each from this one word, which the game takes from the time-stamp
 * counter at every match start. That is what made two runs of the same fight
 * differ from the first half second (docs/research/fight-determinism.md).
 * RECOMP_TEST_RNG_SEED replaces it, as it does the match generator's seed. */
void defjam_test_ai_seed(uint32_t stack)
{
    const char *want;
    uint32_t seed;
    int forced = 0;
    if (!defjam_test_observations_enabled()) return;
    seed = MEM32(stack + 4);
    want = getenv("RECOMP_TEST_RNG_SEED");
    if (want && *want) {
        seed = (uint32_t)strtoul(want, NULL, 0);
        MEM32(stack + 4) = seed;        /* deliberate, opt-in; see the header */
        forced = 1;
    }
    if (!budget()) return;
    begin_line("TEST-EVENT", "ai_seed");
    put(",\"seed\":%u,\"forced\":%s", seed, forced ? "true" : "false");
    end_line();
}

/* ---- Captures at a fight step (RECOMP_TEST_SHOT_STEPS=600,1200,...) -------------
 *
 * The presenting thread asks, once a frame, whether a capture is due. One is due
 * when the fight has reached the next listed step; the step's number names the
 * file. The picture is of the first frame presented at or after that step, which
 * may show the state one or two steps later: the game runs up to four steps a
 * frame. Steps are counted from the match start, so the list restarts with each
 * match. */
#define SHOT_MAX 32
static LONG64 s_shot_steps[SHOT_MAX];
static int s_shot_count = -1, s_shot_next;
static LONG s_shot_match;

long defjam_test_shot_due(void)
{
    LONG64 step = s_step;       /* written by the game thread; a stale read only delays a frame */
    if (!defjam_test_observations_enabled() || !s_in_match) return 0;
    if (s_shot_count < 0) {
        const char *list = getenv("RECOMP_TEST_SHOT_STEPS");
        s_shot_count = 0;
        while (list && *list && s_shot_count < SHOT_MAX) {
            char *end;
            long long value = strtoll(list, &end, 10);
            if (end == list) break;
            if (value > 0) s_shot_steps[s_shot_count++] = value;
            list = (*end == ',') ? end + 1 : end;
        }
    }
    if (s_shot_match != s_match) {
        s_shot_match = s_match;
        s_shot_next = 0;
    }
    if (s_shot_next < s_shot_count && step >= s_shot_steps[s_shot_next]) {
        long due = (long)s_shot_steps[s_shot_next++];
        if (budget()) {
            begin_line("TEST-EVENT", "capture");
            put(",\"at_step\":%ld", due);
            end_line();
        }
        return due;
    }
    return 0;
}

/* sub_000AA0D0(this = generator, high, low): the routine every generator of this
 * kind is seeded through. Logged; changed only for 0x376FDC in an isolated run (below).
 *
 * Seven seedings were seen before a One on One: one at start-up (0x39C0E0, the
 * general-purpose generator), the four AI generators (0x3BFC70, 0x88 apart;
 * pinned above through their one seed word), and two more in the match set-up
 * (0x375F68 and 0x376FDC, the latter seeded from the time-stamp counter).
 *
 * Replacing the last three as well was tried on 2026-10-06, in the hope of
 * pinning the crowd, which is the one thing that differs between two frames of
 * the same pinned fight. It did not: the crowd still differed with all seven
 * seeds identical, so the crowd is not chosen from these generators' seeds
 * alone. And it changed the game-state stream, so at least one of them feeds the
 * fight even though their time-seeded values had never made two pinned runs
 * differ in thirty seconds. They are therefore left as the game seeds them, unless the run
 * asks to be isolated.
 *
 * On the Steam Deck (#98) two pinned runs part within a minute, and part of the reason is
 * 0x376FDC, which is CLogic+0x2D87C: the match logic's own generator, seeded from the
 * time-stamp counter at the start of every match. An isolated run seeds it from the
 * run's seed (sub_000C8820 below does the same for the second one, at 0x3773A4). The
 * crowd's generator at 0x375F68 stays as it was.
 *
 * Reported as [TEST-SEED], not [TEST-EVENT]: some seedings happen before the
 * match's own events and are not part of the recorded state stream. */
void defjam_test_generator_seed(uint32_t generator, uint32_t stack)
{
    if (!defjam_test_observations_enabled()) return;
    if (generator == 0x376FDCu && isolating()) {
        MEM32(stack + 4) = isolation_seed() >> 16;                  /* high, as the game splits the counter */
        MEM32(stack + 8) = isolation_seed() & 0xFFFFu;              /* low */
    }
    if (!budget()) return;
    begin_line("TEST-SEED", "generator");
    put(",\"generator\":%u,\"high\":%u,\"low\":%u", generator, MEM32(stack + 4), MEM32(stack + 8));
    end_line();
}

/* sub_000C8820(this, counter, word): seeds a generator of the same kind as the one above, and the match
 * logic calls it for its second one, CLogic+0x2DC44 (0x3773A4), with the time-stamp counter at every match
 * and round start (sub_0008B730 and sub_000891A0). An isolated run replaces the counter with the seed. */
void defjam_test_logic_seed(uint32_t self, uint32_t stack)
{
    if (self == 0x003773A4u && isolating()) MEM32(stack + 4) = isolation_seed();
}
