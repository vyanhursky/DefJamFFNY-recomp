/* Quick Rematch uses the fight's native pause confirmation. The retail
 * post-match movie owns result processing and can leave the fight on No. */
#include "pc_restart_match.h"
#include "host.h"
#include "guest_call.h"
#include "input_host.h"
#include "pc_ui.h"
#include "djtt_native_hub.h"
#include "djtt_story_capture.h"
#include "save_activity.h"
#include "xinput_xbox.h"

#include <stdio.h>

extern void sub_00029680(void); /* guest allocator */
extern void sub_00077020(void); /* request restart on the mode manager's next tick */
extern void sub_000BD720(void); /* pause audio event */
extern void sub_000CCF20(void); /* initialize the native pause menu */
extern void sub_000D8DD0(void); /* venue post-effect event handler */

enum {
    MODE_MANAGER = 0x002FB1A4u,
    PAUSE_AUDIO_MANAGER = 0x002FB1BCu,
    MATCH_STATE = 0x00376F80u,
    MATCH_PHASE = 0x003B8F30u,
    MATCH_FLAGS = 0x0039C0C0u,
    REMATCH_FLAGS = 0x0037514Cu,
    REMATCH_FLAG = 0x400u,
    POST_EFFECT_MANAGER = 0x003A0188u,
    POST_EFFECT_PRESET = 0x80,
    POST_EFFECT_BLEND_TICKS = 0x84,
    POST_EFFECT_PREVIOUS_PRESET = 0x90,
    POST_EFFECT_BLAZIN_PRESET = 1,
    PORT_COUNT = 4,
    HOLD_MS = 1000,
    PAUSE_STATE = 0x24,
    PAUSE_ROW = 0x28,
    PAUSE_PORT = 0x2C,
    PAUSE_YES = 0x20,
    PAUSE_ENABLED = 0x23,
    PAUSE_MENU = 1,
    PAUSE_CONFIRMATION = 4,
    PAUSE_CONFIRM_BUTTON = 0x10,
};

static struct {
    uint64_t since;
    int holding, fired;
} s_hold[PORT_COUNT];

static struct {
    uint32_t screen, pause, return_port, return_row;
    int port, accepted;
} s_prompt;

static uint32_t s_question;

/* An unfinished campaign battle has no result to settle. The original
 * forfeit path opens the stock battle menu with the campaign bank mounted.
 * Offer an explicit window close instead. Only Crib Save/Quit can retire
 * the bank and return to the picker in the current process. */
static uint32_t campaign_pause, exit_question;
static unsigned exit_shown;
static const char exit_text[] = "EXIT GAME?\0CONTINUE FROM LAST SAVE ON RESTART.";

static int campaign_fight(void)
{
    unsigned match = djtt_story_campaign_owned_capture_match();
    return match && djtt_native_hub_input_is_bound(match) && MEM32(MATCH_PHASE) == 1;
}

static void observe_campaign_pause(uint32_t pause)
{
    if (pause != campaign_pause || !pause || MEM32(pause + PAUSE_STATE) != PAUSE_CONFIRMATION)
        exit_shown = 0;
    campaign_pause = pause;
    if (pause && !exit_question) {
        const uint32_t args[] = {sizeof(exit_text) * 2, 0x0029D4B4u, 0};
        exit_question = guest_call(sub_00029680, 0, 3, args);
        if (exit_question)
            for (unsigned i = 0; i < sizeof(exit_text); ++i)
                MEM16(exit_question + i * 2) = (uint16_t)exit_text[i];
    }
}

static int read_chord(int port, int *held)
{
    if (xbox_HostInputActive()) {
        InputRaw pad;
        int connected = xbox_HostInputRawPad(port, &pad);
        *held = connected && pad.src[INPUT_SRC_RIGHT_STICK_CLICK] >= 16384 &&
                pad.src[INPUT_SRC_LEFT_SHOULDER] >= 16384 &&
                pad.src[INPUT_SRC_RIGHT_SHOULDER] >= 16384;
        return connected;
    }

    XBOX_INPUT_STATE pad;
    int connected = xbox_InputGetState((DWORD)port, &pad) == ERROR_SUCCESS;
    *held = connected && (pad.Gamepad.wButtons & XBOX_GAMEPAD_RIGHT_THUMB) &&
            pad.Gamepad.bAnalogButtons[XBOX_BUTTON_WHITE] >= 128 &&
            pad.Gamepad.bAnalogButtons[XBOX_BUTTON_BLACK] >= 128;
    return connected;
}

static int prepare_question(void)
{
    static const uint16_t question[] = {'R','E','M','A','T','C','H','?',0};
    if (!s_question) {
        const uint32_t args[] = {sizeof(question), 0x0029D4B4u, 0};
        s_question = guest_call(sub_00029680, 0, 3, args);
        if (s_question)
            for (unsigned i = 0; i < sizeof(question) / sizeof(question[0]); ++i)
                MEM16(s_question + i * 2) = question[i];
    }
    return s_question != 0;
}

static void pause_audio(int paused)
{
    if (MEM32(PAUSE_AUDIO_MANAGER)) {
        const uint32_t args[] = {paused ? 0xF0000000u : 0xF0000001u, 0};
        guest_call(sub_000BD720, 0, 2, args);
    }
}

static void open_prompt(uint32_t screen, uint32_t pause, int port)
{
    uint32_t state = MEM32(pause + PAUSE_STATE);
    if (!prepare_question())
        return;

    if (!state) {
        guest_call(sub_000CCF20, pause, 0, NULL);
        pause_audio(1);
    }

    s_prompt.screen = screen;
    s_prompt.pause = pause;
    s_prompt.return_row = state ? MEM32(pause + PAUSE_ROW) : 0;
    s_prompt.return_port = state ? MEM32(pause + PAUSE_PORT) : (uint32_t)port;
    s_prompt.port = port;
    s_prompt.accepted = 0;
    MEM32(pause + PAUSE_PORT) = (uint32_t)port;
    MEM8(pause + PAUSE_YES) = 0; /* select No by default */
    MEM32(pause + PAUSE_STATE) = PAUSE_CONFIRMATION;
    fprintf(stderr, "[REMATCH] prompt opened by pad %d\n", port + 1);
}

void pc_restart_match_tick(uint32_t screen, uint32_t pause_offset)
{
    uint32_t manager = MEM32(MODE_MANAGER);
    uint32_t pause = MEM32(screen + pause_offset);
    uint32_t match_state = MEM32(MATCH_STATE);
    int eligible = manager && MEM32(manager + 0x18u) == screen &&
                   !MEM8(manager + 0x21u) && !MEM32(manager + 0x24u) &&
                   !MEM32(screen + 0x24u) && MEM32(MATCH_PHASE) == 1u &&
                   (match_state == 5u || match_state == 8u) &&
                   !(MEM32(MATCH_FLAGS) & 0x40u) && pause && MEM8(pause + PAUSE_ENABLED);
    uint64_t now = GetTickCount64();
    int allow_hold = eligible && !xbox_HostInputUiActive() && !pc_ui_overlay_open() &&
                     !s_prompt.pause && MEM32(pause + PAUSE_STATE) <= PAUSE_MENU;
    if (pause && !s_prompt.pause && campaign_fight() &&
        (MEM32(pause + PAUSE_STATE) == PAUSE_MENU || MEM32(pause + PAUSE_STATE) == PAUSE_CONFIRMATION))
        observe_campaign_pause(pause);
    else if (campaign_pause)
        observe_campaign_pause(0);
    int requester = -1;
    unsigned connected = 0;

    for (int port = 0; port < PORT_COUNT; ++port) {
        int held;
        if (read_chord(port, &held))
            connected |= 1u << port;
        if (!held) {
            s_hold[port].holding = s_hold[port].fired = 0;
        } else if (!allow_hold) {
            s_hold[port].fired = 1;
        } else if (!s_hold[port].holding) {
            s_hold[port].holding = 1;
            s_hold[port].since = now;
        } else if (!s_hold[port].fired && now - s_hold[port].since >= HOLD_MS) {
            s_hold[port].fired = 1;
            if (requester < 0)
                requester = port;
        }
    }

    if (s_prompt.pause) {
        if (screen != s_prompt.screen || pause != s_prompt.pause) {
            s_prompt.pause = 0;
            return;
        }

        int owner_connected = (connected & (1u << s_prompt.port)) != 0;
        if (!s_prompt.accepted && owner_connected &&
            MEM32(pause + PAUSE_STATE) == PAUSE_CONFIRMATION)
            return;

        s_prompt.pause = 0;
        if (s_prompt.accepted && eligible) {
            /* The native restart reuses the pause object. An active menu
             * gates the new match's simulation and leaves the world black. */
            MEM32(pause + PAUSE_STATE) = 0;
            pause_audio(0);
            /* The restart reuses the venue effect manager. Restore its
             * default preset if the Blazin' tint is active or fading out. */
            if (MEM32(POST_EFFECT_MANAGER + POST_EFFECT_PRESET) == POST_EFFECT_BLAZIN_PRESET ||
                (MEM32(POST_EFFECT_MANAGER + POST_EFFECT_BLEND_TICKS) &&
                 MEM32(POST_EFFECT_MANAGER + POST_EFFECT_PREVIOUS_PRESET) == POST_EFFECT_BLAZIN_PRESET)) {
                const uint32_t args[] = {0xF000000Cu, 0};
                guest_call(sub_000D8DD0, 0, 2, args);
            }
            MEM32(REMATCH_FLAGS) |= REMATCH_FLAG;
            guest_call(sub_00077020, manager, 0, NULL);
            fprintf(stderr, "[REMATCH] confirmed restart\n");
            return;
        }

        MEM32(pause + PAUSE_STATE) = PAUSE_MENU;
        MEM32(pause + PAUSE_ROW) = s_prompt.return_row;
        uint32_t return_port = s_prompt.return_port;
        if (return_port >= PORT_COUNT || !(connected & (1u << return_port))) {
            for (int port = 0; port < PORT_COUNT; ++port) {
                if (connected & (1u << port)) {
                    return_port = (uint32_t)port;
                    break;
                }
            }
        }
        MEM32(pause + PAUSE_PORT) = return_port;
        fprintf(stderr, "[REMATCH] returned to pause\n");
        return;
    }

    if (requester >= 0)
        open_prompt(screen, pause, requester);
}

void pc_restart_match_pause_button(uint32_t pause, uint32_t button)
{
    if (!s_prompt.pause && pause && button == PAUSE_CONFIRM_BUTTON &&
        MEM32(pause + PAUSE_STATE) == PAUSE_CONFIRMATION && MEM8(pause + PAUSE_YES) &&
        campaign_fight()) {
        MEM8(pause + PAUSE_YES) = 0;
        if (pause == campaign_pause && exit_shown && !save_activity_busy()) {
            exit_shown = 0;
            fprintf(stderr, "[DJTT-PAUSE] confirmed exit to desktop, retaining last save\n");
            host_request_close();
        }
        return;
    }
    if (s_prompt.pause == pause && button == PAUSE_CONFIRM_BUTTON &&
        MEM32(pause + PAUSE_STATE) == PAUSE_CONFIRMATION && MEM8(pause + PAUSE_YES)) {
        s_prompt.accepted = 1;
        /* Use the native dialog's No transition. It returns to pause before
         * the next fight tick requests a restart, without applying Quit. */
        MEM8(pause + PAUSE_YES) = 0;
    }
}

uint32_t pc_restart_match_pause_text(uint32_t caller)
{
    if (!s_prompt.pause && campaign_pause && exit_question && campaign_fight() &&
        MEM32(campaign_pause + PAUSE_STATE) == PAUSE_CONFIRMATION) {
        if (caller == 0x000CF3D3u) {
            exit_shown = 1;
            return exit_question;
        }
        if (caller == 0x000CF4A0u)
            return exit_question + 2 * sizeof("EXIT GAME?");
    }
    if (!s_prompt.pause)
        return 0;
    if (caller == 0x000CF3D3u) /* localized title of the native confirmation */
        return s_question;
    if (caller == 0x000CF4A0u) /* optional second line of the quit question */
        return s_question + 16; /* trailing UTF-16 NUL */
    return 0;
}

int pc_restart_match_pause_heading(uint32_t caller)
{
    /* The native pause painter sets the title font's X and Y scales before
     * it measures and centres the first line. Yes, No and Select use their
     * own font settings and the retail quit dialog uses its original scale. */
    return s_prompt.pause && (caller == 0x000CF3FCu || caller == 0x000CF40Cu);
}
