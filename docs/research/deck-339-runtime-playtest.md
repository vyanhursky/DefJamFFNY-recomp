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
