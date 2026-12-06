# Stream 3: packet batching on top of Stream 2

This branch contains only the common NV2A packet decoder optimization and its
measurement/validation tooling. It builds on Stream 2 (PR #306). The separate
experimental Xbox D3D entry hooks and direct GPU draw bridge are excluded.

`RECOMP_D3D_HLE_BULK=3` enables constant-register upload batching (mask value 1) and
packed 16-bit index batching (mask value 2). `RECOMP_D3D_HLE=0` is the tested setting.
All runtime optimizations remain off by default. Fence notifications remain
independently opt-in (`RECOMP_FENCE_WAIT=0` unless explicitly enabled).

The scanner batches only complete, contiguous, eligible packets. Partial PUTs,
unsupported methods, debug dumping, survey execution and invalid ranges retain
the scalar path. It preserves register contents, constant versions/cursors,
index order, timer word counts, translator counters and the original draw END.
The runtime source is shared by D3D11 and Vulkan, including MoltenVK.

## Test on Linux or macOS

Use the normal [native build guide](../build-macos-linux.md) and your own dump.
Check out this branch and initialize its exact published submodule pin:

```bash
git fetch origin perf/runtime-stream3-batching
git switch --detach origin/perf/runtime-stream3-batching
git submodule update --init --recursive
export DEFJAM_DATA=/absolute/path/to/your/disposable-test-data
python scripts/pipeline.py analyze
python scripts/pipeline.py recomp
python scripts/pipeline.py build --preset posix-release
python scripts/check-runtime-stream2.py --env RECOMP_D3D_HLE=0 --env RECOMP_D3D_HLE_BULK=3 --quick
```

The data folder must have `extracted/` pointing to your dump and a disposable
copy of your saves. Native CI builds contain no game executable or assets.
Compare the same scenes serially, with the same settings and warm caches:

```bash
python scripts/benchmark-runtime-stream3.py --label batching-control-a --hle 0 --bulk 0 --env RECOMP_D3D11_SHADER_CACHE=1 --env RECOMP_D3D11_STATE_CACHE=1 --env RECOMP_STREAM2_STATS=0 --env RECOMP_PRESENT_PACING=0
python scripts/benchmark-runtime-stream3.py --label batching-candidate-b --hle 0 --bulk 3 --env RECOMP_D3D11_SHADER_CACHE=1 --env RECOMP_D3D11_STATE_CACHE=1 --env RECOMP_STREAM2_STATS=0 --env RECOMP_PRESENT_PACING=0
```

Repeat B then A with fresh labels to reduce order/temperature effects. Fence
waits are off in both commands. D3D11 cache flags affect Windows; Vulkan uses
its existing shader/pipeline cache. Share the JSON summaries, machine/GPU,
driver and effective settings; do not publish logs containing private data.
The scene and fight samplers measure game-process CPU on Windows, Linux and
macOS. The December 5 results below cover Apple Silicon. Native Linux hardware
gameplay and performance remain open.

## Evidence

The Windows measurements used `46981e0e9cd60fba94663c3fda9b3297f5d64592`.
The v1.3.1 Mac integration pins `0471f2ee954be1e955fdd4989798ee5b1ad2ec67` on
[vyanhursky/xboxrecomp](https://github.com/vyanhursky/xboxrecomp/tree/perf/runtime-stream3-bulk).
Focused fixtures compare scalar/batched constants, complete vertex output,
method counters, packet traversal and debug/survey behavior. Native CI includes
these fixtures on Windows, Linux and macOS.

Fresh Windows verified lift/build succeeded (MSVC 19.29, RelWithDebInfo).
Executable SHA-256: `6b702cb65331ac29a56cfef7a32cd42e198c0575e3b14904e1b9b7510ee782db`.
Python checks: **2,007 passed**, 845 skipped, one slow deselected. Native CI:
**38/38 passed**, including Windows/Linux/macOS runtime and affected fixtures.
The clean Windows gate passed **7/7**: m2/m3/m4a images, fight, FFA, replay and
repeat. Fight ran 118 seconds (median 120/minimum 117 presents per two seconds);
FFA ran 150 seconds (median 120/minimum 106). Replay's 80 records over 1,800
steps and both fresh repeat runs match the golden hash. Both Stream 2 caches
were on and fence waits off. No run faults or save restoration failures.
Report: `logs/regress-20261125-164018.txt` (private local evidence).

Serial ABBA, the same executable, HLE=0, bulk=0/3/3/0, both Stream 2 caches on,
fence waits off, optional stats/pacing off, 16:9/scale3/1920x1080/60 fps cap:

| Scene | Control CPU (one core = 100%) | Batching CPU | Relative reduction |
|---|---:|---:|---:|
| sc00 | 134.62% | 126.41% | **6.1%** |
| sc07b | 136.53% | 131.69% | **3.5%** |

Each arm contains two complete scene windows. All eight windows held 60 fps,
p99 16.79–16.93 ms, no recorded hitches or audio underruns, and the same median
385/443 draws per frame. Candidate sc07b CPU varied 129.33–134.05%; retain that
spread. CPU savings are measured residency, not an FPS/power guarantee.
Machine: i7-13700K, 24 logical CPUs, 32 GiB RAM, RTX 4070 Ti SUPER, Windows,
144 Hz display with the game's timer pacing. Full source-only numbers and flags
are in [the numeric evidence](runtime-stream3-batching-results.json).

Initial validation attempts were rejected after an unrelated game-testing lane
started during them. They are excluded; the clean retry waited for an idle
machine and passed. Reference images and thresholds were not changed.

Historical November 24 prototype measurements used a different executable with
disabled experimental entry hooks: about 7–12% lower scene CPU with fence waits
on, and one fence-off pair about 2–7% lower. Isolated-crowd/P-core results were
about 21%, and are not ordinary gameplay measurements. These figures are not a
promise of performance on another machine. Frame rate remained capped at 60.

Retained historical qualifications: the story visual reference gate was 2/4 in
all modes, although candidate/control screenshots were byte-identical. One
unseeded combat assertion failed in a combined experimental mode; a bulk-only
rerun and seeded controls passed. Never update the references to hide a failure.


## Apple Silicon packet batching, 2026-12-05

On an M1 Pro using MoltenVK, bulk=3 reduced process CPU by 6.4% in sc00 and
4.8% in sc07b compared with bulk=0. Fence waits stayed off in both arms.
The diagnostic warm-up confirmed that both constant and index packets took
the fast paths. Diagnostics, including pacing counters, were off for timing.

| Scene | Bulk off, first / last | Bulk on, first / second | Mean CPU reduction |
|---|---:|---:|---:|
| sc00 | 135.17 / 135.12 | 126.19 / 126.70 | 6.4% |
| sc07b | 134.12 / 133.45 | 127.28 / 127.38 | 4.8% |

Numbers are game-process CPU as a percentage of one logical core. Serial
run order was control, fence, bulk, bulk, fence, control using the same
v1.3.1-based executable, toolkit `0471f2ee954be1e955fdd4989798ee5b1ad2ec67`,
and executable SHA-256
`dcafeb693d81f8bf90d981f9a3ae6a880cb7afbdb09cbeb4c5fc38f5b7aa83bf`.
On the 120 Hz display at 1920×1080, scale 3 and vsync on, the 12 measured
playbacks held 60.0 FPS, p99 18.34–18.36 ms, and zero audio-dry increments.
Per-arm reports live under `logs/stream2/mac-{control,fence,batch}{1,2}`
in the integration worktree. The seven packet-walk, shader and executor
fixture cases passed on the integrated toolkit. Native Linux game timings
remain open.

With fence waits and bulk batching both enabled, all seven focused Mac checks
passed (`logs/regress-20261205-125015.txt`). Loading, title and menu matched
the established goldens. The one-on-one fight held a median of 120 presents
per two seconds over 120 seconds (minimum 118). FFA held 120 over 150 seconds
(minimum 120). Replay and two fresh repeats each matched 80 golden records
over 1,800 steps using the preserved native Options fixture. All eight game
processes restored the guarded save byte-for-byte and reported zero faults.
The separate approved Story-tour image comparison was unavailable locally.

Two additional runs with both features enabled averaged 69.68% of one core
in sc00 and 51.47% in sc07b, reductions of 48.4% and 61.5% from the two
control runs. The individual readings were 69.57 / 69.78 and 51.41 / 51.54.
These combined confirmations ran after the interleaved individual comparisons
and the correctness checks. Across all 16 measured playbacks the mean frame
rate was 60.0 FPS, p99 ranged from 18.34 to 18.38 ms, and audio-dry increments
were zero. Local reports: `logs/stream2/mac-stack{1,2}/summary.json`.

## Steam Deck native qualification, 2026-12-06

The [Deck qualification report](runtime-stream2-deck.md) records the shared
stacked executable and all arms. Bulk alone reduced process CPU by 9.6% / 8.2%
(sc00/sc07b); both switches together reduced it by 36.4% / 48.8%. Measured
p99 remained 17.13–17.17 ms with bulk alone, 17.04–17.08 ms with both.
All three goldens and both fights passed; plain replay/repeat retain the
known Deck #98 qualification, while all four isolated replays and two stacked
repeats matched the existing 79-record golden. Native packet fixtures passed;
no new runtime defect requiring a patch. Physical Game Mode remains pending.
