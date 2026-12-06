# Steam Deck owner playtest — PRs #339, #306 and #322

This is a private-use build branch, not a release or an upstream default change.
It combines Story haircut hue fix #339 (`3995460`) with the documented Stream 2
and Stream 3 stack and toolkit `0471f2e`. The Linux game's entry point defaults
`RECOMP_FENCE_WAIT=1` and `RECOMP_D3D_HLE_BULK=3` only when they are absent, so
explicit zero overrides still disable either optimization. A startup line
records both effective values. The draft PR defaults themselves remain off
pending the owner’s physical playtest.

The [native Deck qualification](runtime-stream2-deck.md) remains applicable to
the underlying runtime switches; the haircut change and default activation
require only focused checks and the owner's playtest, not a second identical
full regression. Existing data and mods are used by the installed playtest
build; independent qualification uses a disposable data root. Keep the prior
installation intact for rollback. No executable or game data is published.

## Installed build qualification, 2026-12-06

- Tested game source `aa3338b13880f600d0a7525ca6e5c296564c82de`, toolkit
  `0471f2ee954be1e955fdd4989798ee5b1ad2ec67`; native bundled Zig
  `posix-release`. No unresolved `ldd -r` dependencies. Executable SHA-256
  `32aa9f9b7c652f49c1f1edf390650f035b630423aeceb80f4f5bf243f531eea6`.
- #339 native compositor fixture on the Deck's Linux build container: 6 passed
  (`tests/unit/test_story_caf_hd_native.py`, `logs/deck-339-tests.log`).
  The owner will validate actual modded appearance; no new Story palette visual
  reference or full release qualification is claimed.
- Native game with both environment variables absent: startup reported
  `RECOMP_FENCE_WAIT=1 RECOMP_D3D_HLE_BULK=3` for both runs. Focused stock gate
  m2/fight **2/2**, loading golden and 120 seconds of fight at median 120
  presents per two seconds, minimum 117 (`logs/regress-20261206-130431.txt`).
  Disposable save guard resolved; source policy 1,110 tracked files / 0 failures.
- Installed into the existing Steam installation's `App/versions/` as a
  distinct version, keeping the existing Steam shortcut and `App/installed.json`
  scheme. The receipt and compatibility play wrapper point to this build;
  existing `Data` path, settings and mod inventory were unchanged. Previous
  1.2.4 executable remains intact. Backed up the receipt, wrapper, settings,
  mod manager metadata and verified 29 byte-identical save files before switching.
  Reverting only the receipt and wrapper from the local playtest backup (under
  `App/playtest-backups`) restores the previous executable without replacing
  later player saves. Do not use Repair/Update if intending to keep this
  experimental build; it is not an official app release.

D-new: Enable both experiments only in the owner’s Linux playtest build with
explicit overrides honored; preserve draft defaults pending manual acceptance.
