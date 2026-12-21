# Troubleshooting

Start with the [latest release](https://github.com/vyanhursky/DefJamFFNY-recomp/releases/latest),
the [setup guide](setup-installer.md) and the guide for the affected feature.
Search [GitHub Issues](https://github.com/vyanhursky/DefJamFFNY-recomp/issues)
before reporting a problem. Bugs and planned work are tracked there; release-specific
test failures and omissions stay in the [versioned release notes](releases).

## Setup or startup fails

Keep the install folder and data folder selected in Setup consistent with the
installation you intend to repair or update. Leave the game-copy field blank to
reuse an existing verified extraction. Use **Clean Update** when changing versions;
**Clean Rebuild** rebuilds the selected version. An operation refused before the
build is not evidence of a new runtime crash. See [update and recovery](setup-installer.md#update-repair-and-uninstall).

- **The game closed by itself.** When the game refuses to start or stops, it shows a
  message and also writes it to `last-error.txt` in the data folder. The launcher
  shows that message on Home at the next start until you dismiss it, so a message
  hidden behind the game window (Steam Deck Game Mode, macOS full screen) is not lost.
- **Windows: a data folder whose path has accents or non-Latin letters.** Builds before
  v1.2.0-beta.3 could not open their save folder there and closed at once. The game
  now uses UTF-8 for every path, like the app.
- **macOS: “python3” Not Opened.** Setups through v0.10.3 inherited download quarantine
  on the bundled Python. Use a current Setup; v0.10.4 corrected extraction. For a
  historical copy, the original recovery procedure is in the
  [v0.10.4 notes](releases/v0.10.4.md).
- **Windows: LNK1000 / IncrCalcPtrs at the final link.** v0.10.7 disables incremental
  linking for this large image. Use a current Setup and rebuild. The resource file
  named in the linker error does not establish that the icon is corrupt.
- **Windows: closes immediately after setup.** v0.10.7 fixed incomplete guest-memory
  placement. For a failure on a current build, supply its version and newest crash
  text; see [startup diagnosis](research/issue72-windows-startup-memory-layout.md).
- **Linux: game started inside a build container has no sound.** Start the installed
  launcher on the host, where the audio service/libraries are available. The
  container is for building; see [Linux builds](build-macos-linux.md).

## Created-fighter thumbnail remains blank

v0.12.1 fixes creation of new snapshots, but a profile previously saved with an
empty snapshot needs a fresh one: load Story, enter and leave the Wardrobe, then
Crib → Exit → Yes to save. See the [fix and coverage](research/v0121-created-fighter-thumbnail.md).

## HD packs, side bars or uneven presentation

Check pack enablement and priority in [Mods](mod-manager.md), then restart after
changing texture selections. The replacement cache budget is separate from total
process memory. The v0.13 tests used 2048 MiB; their results do not resolve the
older 512 MiB thrashing report or establish that memory growth is a leak. See
[HD settings](hd-textures.md) and the [release qualifications](releases/v0.13.0.md).

For a presentation comparison, try a 60 Hz display mode and render scale2, then
record the mode and the log's `[DISPLAY]` line. A steady frame counter alone does
not establish even presentation. [Display settings](settings-reference.md#display)
describe the available controls; ongoing reports belong in Issues.

## What to include in a report

For stutter, low FPS, freezes or audio lag, use [Performance reporting](#performance-reporting).
Include the scene or venue, whether the issue started after an update, and the
display refresh rate, VRR setting and active mod packs.

Give the release/commit, installation route, operating system, CPU/GPU, controller,
exact steps and relevant textual log lines. Source runs write `logs/run-*.log.err`;
Setup's **Open logs** opens its current log. Remove personal paths. If a Windows
crash is too early for a run log, include the Application Error text from Event
Viewer and the output of launching from PowerShell in the install folder.

The [play-test recorder](playtest-recorder.md) and F9 bundle support local analysis.
Raw bundles contain game pictures/audio: keep them local and share only permitted
textual diagnostics. Do not attach game files, saves, translated code, captures,
audio or memory dumps. See [Contributing](../CONTRIBUTING.md).

## Performance reporting

Open **Help → Performance reporting** in the launcher or F1 overlay. Choose
**Timings** for a compact summary or **Detailed** for the same summary plus up
to 30 seconds of individual frame measurements. Restart the game to begin.
After reproducing the slowdown, open **F1 → Help → Save marked report**.
The performance report action is available from the in-game settings with a
keyboard or controller.

Choose **Open report folder** in Help. Review the JSON file and attach it to
the [relevant issue](https://github.com/vyanhursky/DefJamFFNY-recomp/issues).

| File | When to share it |
| --- | --- |
| `marked.json` | You marked the moment after it happened. |
| `stall.json` | The longest automatically captured gap in this run, from a frame of at least 250 ms or a period of at least two seconds without a present. |
| `startup.json` | Startup was slow and reached Press Start. |
| `latest.json` | You want the most recent window or startup did not reach Press Start. The report refreshes while the game runs. |

Files stay in the data folder's `performance-reports` directory through a
Clean Update. Each file is replaced when another report of that kind is made.
Copy it before trying a different release or setting. Reporting starts off
and sends no data automatically. Report files exclude paths, account names,
raw logs, game files, saves, screenshots, audio, stacks and memory dumps.
You can also enable the developer media recorder in the same run. Its
configured mark key and pad shortcut still save developer bug bundles.

Summaries show average FPS, 1% low FPS (1000 divided by the mean of the
slowest 1% of intervals), frame-time percentiles, long-frame counts, fight
step deltas, audio underruns and texture activity. Startup timing starts
when the game enables reporting after the launcher. Presentation timings
measure calls from the game and do not measure when pixels reach the screen
or the offset between speech and video. Hardware values of zero and timing
values of −1 indicate unavailable measurements for those fields.
