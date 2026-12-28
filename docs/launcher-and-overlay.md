# Launcher and overlay

The launcher and in-game overlay edit the same settings and save as you change them. Both work with a
mouse, keyboard or gamepad on Windows, macOS and Linux, including the Steam Deck.

## Home and Advanced

![Launcher Home with quick settings and utility buttons](media/launcher.png)

The launcher opens before the game loads. Home has a quiet brickwork/paper design, a large **Play**
button and the common choices: display mode, window size, picture shape, render scale, VSync and local
HD textures. The live controller summary has **Configure controls**. **Quit** or closing the window
exits without starting the game. Startup-only settings apply to this launch when you press Play.

**Settings** opens the full settings view in the same window. **Mods**, **Songs** and
**Cheats+Hacks** open their respective pages from Home.
**Back to launcher**, Escape or the pad's B button returns to Home, except while capturing a binding
or using a popup. **Logs + Fix** opens logs, folders and repair options.
Enlarged text/narrow windows use a compact title and a category selector. The body scrolls; footer
actions remain available. Short windows with large text use a compact footer; the skip preference
remains in Interface. Display DPI and the existing text/control size setting still apply.

- **Skip:** select *Skip launcher next time* in the footer or Interface (`[launcher] skip`).
- **Bring it back:** hold Shift at startup or pass `--launcher`; `--no-launcher` skips it once.
  On macOS, hold Shift while opening the app, or use `open "Def Jam Recompiled.app" --args --launcher`.
- Test runs (`RECOMP_SETTINGS=none`) and headless runs (`RECOMP_HEADLESS=1`) do not show the launcher.
- On macOS the Metal launcher closes before the game window opens. Its red close button/Cmd+Q quits.

Save import is in **Logs + Fix → Saves → Import saves…** before Play. Choose an Xbox
or PS2 save export/folder, check the preview, then import. Existing profiles are
kept by default; replacements are backed up. See [Import Xbox and PS2 saves](importing-saves.md)
for PCSX2 export instructions, Options and backup recovery. Added in v1.2.3.

## The settings pages

![Advanced Display settings with brighter slider tracks and contextual help](media/launcher-advanced.png)

| Page | Contents |
|---|---|
| Graphics | Fullscreen, window dimensions, picture shape, filter, experimental frame rate, VSync, render scale, anti-aliasing (MSAA), game texture levels, anisotropic filtering; widescreen HUD/cutscene/side-fill/FOV options; brightness, game brightness curve, vignette, colour tint and film scratches |
| Controls | Players/devices and live stick/button feedback, rumble test, keyboard player, startup controller count/backend, dead zones, thresholds, rumble and pointer behavior; expand Gamepad button mapping or Keyboard and mouse bindings for Detect/Add/Clear/Default |
| Mods | Installed local/project packs, enablement and overlap winners; shared Load Order window; verified project catalogue downloads/updates, rollback and removal; Refresh local mods, Open Mods Folder, Memory and manual pack list. Home reads "Mods (Updates Available)" when an installed catalogue mod has a newer version (a background check at launch; [mod-manager.md](mod-manager.md)) |
| Interface | Launcher skip, startup movies, overlay key/pad chord, text/control size |
| Cheats | Experimental Story Randomizer, fight cheats (infinite health, max Blazin', no health regeneration, giant/tiny fighters, Instant KO), the Story fighter swap and, in-game, the Story profile one-shots (cash, development points, fighting styles) |
| Diagnostics | Recorder/capture/retention settings, texture authoring, save-affecting unlock tools and, in-game, Story scenes and EA's developer menu |
| Logs + Fix | Import Xbox or PS2 saves (launcher only); data/save/mod/install/settings/play-log paths with Open and Copy path; setup selection, reset settings, version and licenses |

New settings default to **Windowed, 1920×1080, Widescreen (Auto), 2× render scale**, with VSync on. Existing saved choices are preserved. Auto follows the monitor's shape, so a 16:10 monitor can show bars inside a 16:9 window. The Render scale tooltip explains internal heights: 2× is 960p, 3× is 1440p; window size is separate.

Home, Advanced and the overlay share the same controls and `settings.ini`. Environment overrides show
the effective value, name the variable and disable editing for that run. On a wide window an explanation
pane follows the focused or hovered setting. Existing INI names and saved values are retained.

### Mods

The launcher supports **Textures**, **Languages**, **Fighters** and **Clothing**.
Use **Mods → Browse mods** to see the curated catalogue and open linked packages
on Thunderstore. For Fighter ZIPs, FFNY Studio imports and Clothing ZIPs, see
the [mod manager guide](mod-manager.md).

Mods lists selected packs first, including missing selections, then other local folders. The origin badge
distinguishes manually installed packs from catalogue-managed downloads. Refresh local mods finds new
folders without enabling them. Unchecking keeps files. **Load Order...** shows all enabled local and
project packs together: highest priority at the top. Higher/Lower moves a pack;
the overlap readout names which final pack wins the same texture ID. Changes apply on the next launch.
Place HD Widescreen Menus above the optional Recomp HD baseline in the priority window. The advanced pack-list field and
`RECOMP_TEXTURE_PACKS` environment locks remain available; overly long lists are rejected visibly.

The **project catalogue** uses a separate Python helper for network operations. Refresh verifies the
signed catalogue; Install and Update verify archive size/hash and layout, then switch complete pack
folders with recoverable rollback. Installed updates retain the same stable folder and load order.
Choose **Install and enable** to activate a catalogue pack when downloading it. Offline Play
works with a missing or expired catalogue. New installs require current metadata. Incompatible or revoked versions cannot
be newly installed. **Restore previous version** retains one intact managed version. Disable a mod
before **Remove download**; local folders and edited managed files are never silently overwritten.

Catalogue mutation is launcher-only. During a helper job Play is disabled; Cancel keeps the prior
installation unless its short final commit has already completed. An OS-held lock also protects games
started without the launcher. An interrupted commit is recovered before Play; if recovery cannot safely
recognize files, it preserves them and offers Retry recovery. A saved skip-launcher preference is
bypassed for recovery without changing the preference. Old installations without the helper keep local
mod controls and Play. The signed project catalogue provides compatible reviewed downloads.

From the launcher, open **Mods → Fighters → Repair Fighter packs** to verify the enabled packs and
rebuild their generated resources and startup manifest. Repair works offline and preserves the pack
selection, installed source files and saves. If an installed pack is missing or edited, the status
identifies the pack to restore or disable. **Retry recovery** resumes an interrupted commit if the
launcher could not recover it automatically. When a mod job is running, the launcher waits for it
to finish before closing or starting Play.

For authoring, see [Texture Modding — Getting Started](texture-modding-getting-started.md);
for helper behavior, see [mod management](mod-manager.md).

### Folders, logs and setup

Open Folder offers Data, Saves, Mods, Installation and Settings file. Open Logs uses the installed
wrapper's play-log location; a developer checkout uses `logs`. Logs + Fix shows the resolved paths and
has Copy path, useful in Steam Gaming Mode when a file manager cannot open.

Update / Repair opens a dialog. Choose a locally available **Def Jam Setup** application, or use
**Download Setup** to visit the stable release page. On macOS select `Def Jam Setup.app`, on Windows the
setup `.exe`, on Linux the extracted `DefJamSetup.sh`; first open/extract a dmg/archive. Its location is
remembered in `launcher-setup-path.txt` in the data folder. `DEFJAM_SETUP_PATH` supplies it for one run.
This is only a tool path; gameplay settings remain in `settings.ini`.

**Open Setup** destroys the launcher window, opens the setup wizard and exits the
game process. Setup does not inherit the play lock. No installation starts automatically: choose the
release and operation in the wizard. New installed wrappers supply installation/data/log context, so
setup is prefilled. In the overlay, Logs + Fix directs you to close the game and return to the launcher
before updating. A missing or moved setup can be selected again.

### Cheats

The **Cheats** page (`[cheats]` in `settings.ini`) has these options.

- **Fight cheats** apply as you change them, in every mode, and are never saved: infinite health and max
  Blazin' (for player 1, every player or everyone), no health regeneration, and giant or tiny fighters.
  Max Blazin' fills the meter five seconds into a fight; start Blazin' as usual. Infinite health keeps
  you standing, but a fight with a time limit is still decided on points when the clock runs out.
- **Instant KO shortcut** lets Player 1 hold **R3 + R1 + R2** for one second to knock out opposing CPUs in
  supported duels, Four Way Free For All and 2v2 Team Match. A Story win and its rewards can be saved as usual.
  [Controller shortcuts](10-input.md#instant-ko)
- **Story Randomizer (Experimental)** assigns CPU fighters to venue matches when you create a
  new User ID in Story. It includes locked built-in fighters and enabled Fighter packs. The same fight
  keeps its assignments on retries and after a restart. Enable **Randomize Everything** to include
  major Story and girlfriend fights, such as Trejo's Subway fight or Sticky Fingaz at Red Hook.
  The map's opponent cards show the assigned fighter's portrait and roster stats, and the loading card
  shows the fighters entering the bout. Results and retry screens list the CPU opponents from
  the completed fight. Tournament cards and venue unlocks follow the campaign.
  The scripted tutorial, story scenes and challenge text still use the original cast. If a fighter
  pack is missing, its assignments use the original opponents until the pack is enabled again.
  Profile backups and imports carry the seed with the profile folder.
- **Enable native difficulty scaling for Randomizer** is on by default. Each randomized CPU
  fights with the combat stats of the original opponent for that slot. This carries over the
  stat handicap of early Story fights while keeping the assigned fighter's moves and appearance.
  Disable it to leave CPU stats to the game's usual AI profile selection, which can make early
  fights much harder.
  This setting applies to the next fight in new and existing randomized campaigns.
- Under **Battle CPU**, **CPU controls Player 1 in Battle** gives the CPU control of your fighter after
  the match begins. Start a Battle against CPU opponents to watch them fight each other. Player 1 can
  still pause and navigate menus.
  Change the checkbox in the overlay to hand control back during the match.
- To set up **Created CPU opponents**, open the overlay on the Battle ID screen and pick a saved created
  fighter for P2, P3, or P4 under **Cheats → Battle CPU**. On the next screen, highlight
  the created-fighter tile for that CPU slot and confirm it. Your own created fighter is available as
  usual when you sign in with its Battle ID.
- **Play Story fights as** swaps your created fighter for another fighter, with their look and moves, in
  Story fights only. Cutscenes, the crib and the shops still show your own fighter, and nothing is saved.
- **Story profile** one-shots, in the overlay while you play Story: **Max cash** ($999,999), **Max
  development points** (99,999) and **Change fighting styles** (a main style and up to two hybrids). These
  write into the Story profile, and the game saves it: the change is permanent. Each asks first; copy your
  save folder (Logs + Fix → Saves) before using them.

### Developer options

Diagnostics contains **Unlock all fighters and venues** (`[debug] unlock_all`, off by default).
It runs the developers' unlock routine on screen changes, giving every profile all 74 fighters, every
venue and 10,000 reward points. It changes the profile in memory and asks the game to save it: keep it
off for a save you care about. It applies on Play/next launch. `RECOMP_UNLOCK_ALL` overrides it for a run.
See [unlocking everything](research/unlock-everything.md).

Interface contains **Skip startup movies and legal screen**, preserving `[debug] skip_intro` and its
default off. It starts at Press Start after resource loading; Story scenes and idle attract playback
remain. `RECOMP_SKIP_INTRO` overrides it for a run. See [startup skipping](research/startup-skip-flow.md#recordertoolkit-integration-and-historical-v0101-acceptance).

## In-game overlay

Press **F1**, the pad's guide button, or hold both stick clicks for half a second. The same inputs close
it; Esc/B also closes it when no popup or binding capture is open. The game sees no pad/keyboard input
while the overlay is open, but **keeps running**; it does not pause. On a Mac keyboard use fn+F1 if F1 is
the brightness key, or change the shortcut in Interface. The pointer shows while the overlay is open.

Fullscreen, window size, 4:3/stretch, filter, VSync, texture levels, anisotropic filtering, brightness,
vignette, colour tint and film scratches apply live. Widescreen, render scale, anti-aliasing, the brightness
curve and other startup settings apply at the next launch; the footer lists pending changes. Settings in
the launcher say **on Play** instead. Widescreen transitions into or out of a wide canvas are tracked
separately from the two live picture shapes.

## Keyboard and gamepad

D-pad/left stick moves, A activates, B goes back/closes, shoulders switch Advanced categories, triggers
adjust sliders faster. Navigation uses the first pad to press a button, independently of the game's own
mapping. Esc cancels binding capture. Returning Home restores focus to its originating utility action.

## Implementation and test hooks

Dear ImGui 1.92.9b is fetched at its pinned hash (MIT, `thirdparty/imgui-LICENSE.txt`). Shared pages,
settings controls and overlay are in `src/hooks/pc_ui.cpp`; Home is `pc_launcher_home.cpp`, palette/fonts
and procedural geometry are `pc_ui_theme.cpp`, paths/setup handoff are `pc_ui_actions.cpp`, and the
renderer-independent inventory/timing helpers are `pc_ui_model.h`. No new artwork or font binary is used.

| | Windows | macOS/Linux |
|---|---|---|
| Launcher | Win32/D3D11 (`pc_launcher.cpp`) | SDL3 renderer, Metal on macOS (`pc_launcher_sdl.cpp`), first-thread event loop |
| Overlay | D3D11 presentation hook | Vulkan/MoltenVK presentation hook |
| Input | Window messages | SDL events from `src/host_posix.c` |

Off-by-default test hooks:

| Variable | Behavior |
|---|---|
| `RECOMP_WINDOW_SHOT=<file.bmp>` | Read back the launcher or overlay window to a 32-bit BMP; macOS/Linux |
| `RECOMP_WINDOW_SHOT_FRAME` | Overlay frame to capture, default 20 |
| `RECOMP_LAUNCHER_SCRIPT` | `<ms>:click:<x>:<y>`, `move`, `resize:<width>:<height>`, `shot:<file>`, `ui:<target>`, `uiopt:<target>` (as `ui`, silent if absent), `play`, `quit`, separated by semicolons; positions in window points |
| `RECOMP_HOST_SCRIPT` | Game window: `<ms>:key:<SDL name>`, `click`, `move`, `text`; times from opening |
| `RECOMP_INPUT_VIRTUAL_PADS`, `RECOMP_INPUT_VIRTUAL_CHORD_MS` | SDL virtual pad tests, including overlay stick-click/B paths ([input guide](10-input.md)) |

Named UI targets include Advanced, Mods, Configure, Back, all six categories, Play, Quit, SetupOpen and
setting keys such as `display.brightness` or `debug.unlock_all`, plus `pack.<folder>` and
`pack.earlier.<folder>` / `pack.later.<folder>`. Targets scroll into view, then receive
real SDL press/release events. A missing target is reported; tests do not change a setting directly.
Captures remain local and are never committed.
