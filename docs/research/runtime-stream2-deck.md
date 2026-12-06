# Steam Deck runtime experiments — 2026-12-06

Tested on the stacked #322 head `45a2941`, toolkit `0471f2e` (includes #306 `b208de9`). Fresh recursive checkout, verified dump, fresh analysis/lift, `posix-release` with bundled Zig; Linux native Vulkan, Deck OLED (Galileo), SteamOS 3.9.5, kernel 7.2.7, Mesa RADV 26.2 development build. Desktop Mode/headless Gamescope 1280×800 / 90 Hz; game reports 1920×1080 window, 16:9, render scale 1; timer pacing because 90 Hz is not a multiple of 60. APU/GPU cap reported 15 W. Measured repeats on AC; four warm arms excluded. Same binary/save root/cache, HLE off, constant fast on, diagnostics off for timing.

Raw CPU readings, percent of one logical core (two measured runs per arm):

| Arm | sc00 | sc07b |
|---|---:|---:|
| Control | 152.59 / 152.43 | 153.49 / 153.54 |
| Fence only | 107.31 / 107.29 | 92.08 / 91.91 |
| Bulk only | 138.03 / 137.80 | 141.18 / 140.70 |
| Stack | 97.14 / 96.89 | 78.83 / 78.36 |

Two interleaved measured trials per configuration (control/fence/bulk/stack/stack/bulk/fence/control); CPU is percent of one logical core.

| Scene | Control CPU | Fence-only CPU | Reduction | Both on CPU | Reduction vs control |
|---|---:|---:|---:|---:|---:|
| sc00 | 152.51 | 107.30 | **29.6%** | 97.01 | **36.4%** |
| sc07b | 153.51 | 92.00 | **40.1%** | 78.59 | **48.8%** |

Packet batching alone (PR #322) used 137.92% / 140.94% CPU in sc00/sc07b (9.6% / 8.2% less than control); p99 17.17 / 17.13–17.14 ms.

Fence-only p99 regressed reproducibly: sc00 control 17.19–17.40 ms → 20.22–20.30 ms; sc07b 17.13–17.15 → 18.28–18.41. Both on restored p99 to 17.08 / 17.04–17.05 ms. FPS remained ~60 (fence-only 59.55–59.70); zero audio dry increments. CPU headroom, not a power/battery-life or FPS improvement claim. Peak recorder memory stayed ~203–212 MB in measured runs.

## Correctness and controls

- Native fixtures: **8/8** executions (including the real two-waiter wake/reacquire, 288 constant-upload cases with and without trace, packet walk with and without survey, FFP/counters). Python runner tests **12 passed / 1 skipped**. Source policy 1,108 tracked files / 0 failures. Native game linked and `ldd -r` has no unresolved symbols.
- Independent fence, independent bulk, and stacked game gates each passed all 3 loading/title/menu goldens and both fights: **5/7 plain gates for each arm**, preserving replay/repeat failures below. All fights held median 120 presents per 2 s. One-on-one 120 s (min 119/119/116 for fence/bulk/stack); FFA 150 s (min 119 in each). Both bulk paths active: periodic reports reached 95,420,416 constant blocks (1,469,761,088 words) and 9,306,112 index blocks (370,677,215 words). Fence waiting signalled repeatedly; maximum sampled per-run holds 71,680, with 71,663 signals. No timeouts in the two long scripted fights with both on; occasional single escapes in seeded replay runs with wait both on and off, no repeated timeout or hang.
- **Plain replay/repeat (retain failures):** control 79/80 and repeat diverges at step 541 (clock/cpu/event/fighters), reproducing #98 exactly. Fence-only replay 87/80 and repeat divergence step 751 (fighters). Bulk-only replay 84/80, repeat **79 records identical** but wrong cross-platform golden. Both-on replay 88/80, repeat divergence step 1471 (rng_util). Control replay stream hash is identical to the first stacked repeat stream (`4b491ccac716…`); the fence first repeat stream is identical to the bulk replay (`0f8a6c7ddd9d…`). This is consistent with existing timing-sensitive crowd/RNG behavior, not evidence of a new packet or fence correctness defect.
- **Crowd-isolated #98 diagnostic:** all-off, fence-only, bulk-only and both-on replay each matched **79 records over 1,800 steps**, exact existing isolated golden SHA-256 `6f8b8f327f23872356582944bea6ceadbb7ef99a53a0ac1992a7ce2d39971a28`. Two independent stacked repeats matched the same hash as well (second run resumed as a fresh scenario after external termination). Goldens unchanged; no failures relabeled as passes.
- **57/57 completed guarded game launches** (24 benchmark scenes, 33 regression/control runs) restored saves byte-identically and had no recorded runtime faults. Two externally terminated regression attempts were excluded and affected checks restarted; no unresolved guard. Spot-checked captures, but no approved Deck Story-tour image baseline or exhaustive visual equivalence check. No physical Game Mode controller/audio-by-ear test; no wattage or battery measurement.

## Recommendation

**Qualified for scripted native Deck gameplay with the known #98 exception, not an unconditional default-on recommendation for fence-only.** The CPU savings are large, but the repeatable isolated fence-only p99 regression at timer-paced 90 Hz warrants checking physical Game Mode and other refresh/power settings. The stack with #322 removed that pacing cost on both measured scenes while increasing CPU savings. Keep the off switch. The notified epoch and timed guest-only recheck, plus restoring the guest turn after releasing the progress lock, are important safeguards. No new runtime bug was established that justifies a source patch; no fix commits pushed. Do not merge/release automatically.

Local evidence: `logs/stream2/deck-20261206-061038-*/summary.json`; `logs/regress-20261206-{070731,072838,075107,080128,080454,081912,082238}.txt`; `logs/scenarios/stack-isolated-repeat-resume/report.json`; `logs/stream2/validation-*.json`; `logs/deck-build.log`. Executable SHA-256 `130c1e6260ded094b8e9fe3a54f77867e6ccec8a0bb63c0a81f5d9e5d004d48e`. No game bytes, executable, screenshot or saves published. Both branches remained draft at the time of qualification. D-new: keep experimental flags independently controllable and qualify Deck with known #98 retained; recommend the stack over fence-only activation at the tested refresh.
