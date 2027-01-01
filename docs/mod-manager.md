# Mod management

Open **Mods** in the launcher to manage **Textures**, **Languages**, **Fighters**
and **Clothing**. Use **Browse mods** to find verified catalogue releases, then
choose **Install and enable** on the mod's card. **Installed mods** shows what
you have and lets you change which packs are active.

## Thunderstore and local packs

Browse the [Def Jam Recompiled community on Thunderstore](https://thunderstore.io/c/def-jam-fight-for-ny-recompiled/)
for packages and their install instructions. The launcher's catalogue shows
thumbnails, descriptions and **View on Thunderstore** links for linked packages.
Use the launcher to install catalogue mods with its package checks.

- **Textures and translations.** Use the catalogue or follow the package's manual
  install instructions. See [HD textures](hd-textures.md),
  [texture pack creation](texture-modding-getting-started.md) and
  [language packs](language-packs.md).
- **Custom fighters.** In **Mods → Fighters**, choose **Install or update from ZIP**
  for a native Fighter ZIP, then enable the pack. You can also
  [import an FFNY Studio fighter or convert it to a native ZIP](fighter-mod-authoring.md#import-an-installed-ffny-studio-fighter).
  [Legacy fighter packages require conversion](fighter-mod-authoring.md#legacy-conversion-status).
- **Custom Story clothing.** Install and enable compatible ZIPs under
  **Mods → Clothing**. [Clothing packs](custom-clothing.md)

## How the manager works

Local and catalogue-managed texture packs use one shared Load Order window.
**Highest priority is shown at the top.** Use Higher/Lower
to choose which pack overrides matching textures. In the underlying semicolon-separated
INI list, later entries win; the launcher handles that conversion. Downloaded packs are
separate from locally generated Recomp HD (Faithful HD components). Give HD Widescreen
Menus higher priority than that optional baseline.

The launcher starts `setup/mods.py` with the installed version's retained Python.
It passes argv directly, polls a bounded atomic INI projection and stays responsive.
The game executable itself makes no network requests. Developer checkouts may set
`DEFJAM_MOD_PYTHON` to a Python with Pillow and cryptography; broken installed Python
must be repaired rather than silently using an unrelated system interpreter.

```sh
python setup/mods.py status --data-dir /path/to/data --runtime 0.10.6
python setup/mods.py refresh --data-dir /path/to/data --runtime 0.10.6
python setup/mods.py install --id example-pack --data-dir /path/to/data --runtime 0.10.6
python setup/mods.py rollback --id example-pack --data-dir /path/to/data
python setup/mods.py remove --id example-pack --data-dir /path/to/data
```

### Update notice on Home

When the launcher opens (unless `[launcher] check_updates` is off) it starts `mods.py check-updates`
once in the background. The helper asks for the signed catalogue only when the cached copy is more than
twelve hours old, with a five-second timeout; offline, a bad signature or a rollback ends the check without
a message and the last verified catalogue stays in use. It then rewrites `view.ini` like `status`. Home
reads that: when at least one installed mod has a newer compatible, non-revoked stable version (the
projection's `update=1` with `compatible=1`), the button reads **Mods (Updates Available)**. Nothing is
downloaded or installed, local packs without a receipt are never counted, and testing versions count
only after the Mods page's checkbox is ticked for a launcher session. The notice goes away when the
installed version catches up.

The check is invisible and never blocks anything: `mod_busy()` stays false while it runs, so Play and
the Mods buttons work, and it never writes the status line. The next mod command (or the game starting)
ends it first; the helper replaces its files atomically and its locks die with it. It does not run
while an interrupted install needs recovery.

Testing builds offer an explicit "Show testing versions (release candidates)" checkbox.
It affects catalogue choices and installs for this launcher session; stable-only
is the default. Turning it off does not remove an installed testing version.
The CLI equivalent is `--prerelease` for status, refresh and install.

These commands are examples; catalogue publication is tracked separately.
`--capability wide-v1` is appropriate only for a runtime with the wide-layer loader.
The launcher derives that capability from the toolkit compiled into the game.
Released builds with the wide-layer loader advertise it, allowing compatible wide
menu downloads to be offered. Builds from 0.13.0 also pass `--capability language-v1`:
translations are [language mods](language-packs.md), a folder with `language.ini` and
binary deltas (`.djd`), optionally with a `manifest.ini` and PNGs for HD versions of the
images they translate (checked like a texture pack's; the version then also declares
`textures-v1`). They install into the same mods
folder, are ticked on the same page (one language at a time, saved as
`[language] pack`), and are not in the Load Order: they change the game's own data
beneath every texture mod. Other game data/code/recipe mods are outside this
installer. General schema-2 overrides are future work. Full storefront/Quiver adapters are also future work; see the
[storefront assessment](research/mod-storefront-integration-2026-10-21.md).

### Clothing packs

A pack folder with `clothing.json` is a [Clothing pack](custom-clothing.md): new clothes for the Story
fighter. It installs from a ZIP on the **Clothing** tab (the same local install as Fighter ZIPs; it needs
the `clothing-v1` capability, which the launcher passes) and is ticked there. Ticking, unticking,
updating or removing an enabled pack compiles the enabled packs into `<data>/cache/clothing`
(`mods.py clothing-enable` / `clothing-disable --id <pack>`; `clothing-prepare` rebuilds it). With none
enabled the cache is removed and the game has its own clothes only.

### Campaign packages

**Mods → Campaigns** manages [campaign definitions](campaign-packages.md). The manager records
each enabled ID independently of texture priority. Install and enable are separate actions. Removing
the definition preserves campaign saves and locally prepared inputs.

### Thunderstore packages

A [Thunderstore](https://thunderstore.io/c/def-jam-fight-for-ny-recompiled/) upload is the
same pack folder plus `manifest.json`, `README.md`, `icon.png` (256x256) and optionally
`CHANGELOG.md` at the ZIP root. A catalogue version that points at such a ZIP lists the
capability `thunderstore-zip-v1`. The helper provides that capability itself, so helpers
without this support never offer the version and the catalogue schema stays unchanged.
Only those four exact root files are accepted beside the pack folder; any other root file
still fails. They are checked (well-formed `manifest.json` whose `version_number` equals the
catalogue version's release number, UTF-8 text, PNG size) and never installed. The archive's
`size` and `sha256` describe the whole ZIP; `file_count`, `unpacked_size` and `root` describe
the pack folder only. The catalogue remains the authority for identity, dependencies,
conflicts and order; Thunderstore `dependencies` are not resolved. Offline Fighter ZIP
imports accept the same layout.

Browse mods shows **View on Thunderstore** beside a mod whose catalogue lists a Thunderstore
download (`https://thunderstore.io/package/download/<Team>/<Name>/<X.Y.Z>/`), preferring the
version on offer and otherwise the newest one. The helper rebuilds the page link from the team
and package names and writes it to `view.ini` as `page=`. The launcher opens only a link of
the form `<community>/p/<Team>/<Name>/`, letters, digits and `_` only.

State lives at `<data>/mod-manager/`, outside runtime pack discovery:

- `catalogue.json`: signed exact bytes, signature, highest accepted revision/hash.
  The public key is pinned in `config/mods/catalogue-keys.json`, not fetched from
  the same site as the index. Empty/missing trust fails closed for fresh installs.
- `state.json`: managed receipts, stable folders, exact installed-file hashes and
  one previous-version receipt. Local matching folder names never establish ownership.
- `downloads/`: size/hash-addressed `.part` and verified ZIP cache. Resume accepts
  correct byte ranges; a server ignoring Range restarts the file, never appends it.
- `staging/` and `rollback/`: private same-filesystem complete folders. Journaled
  renames and state replacement recover process interruption. POSIX directory fsync
  and Windows write-through moves order commit durability; power-loss semantics
  still depend on the filesystem/hardware.
- `writer.lock`: OS-held single helper writer; `runtime.lock`: exclusive mutation,
  shared lifetime game use, including launch without UI. Stale filenames are harmless.
- `journal.json`: interrupted commit marker. Never delete this to bypass a recovery
  error without inspecting the preserved target/rollback files and receipts.
- `view.ini` / `progress.ini`: bounded atomic UI projections, never precedence authority.

The helper rejects unsafe archive paths, links, special/encrypted entries, case
collisions, unknown extensions, excessive expansion, unsupported manifest grammar,
missing/invalid referenced PNG/DDS files, incompatible capabilities and modified
managed/rollback folders. Runtime validation still owns comparison of replacement
scale/layout against a source texture seen in the game. Never treat a validator
pass as proof that a visual mapping is correct.

Catalogue source is [DefJamFFNY-mods](https://github.com/vyanhursky/DefJamFFNY-mods).
Publishing checks append-only history and every mirror, validates packages and
runs ClamAV in a job without signing credentials. Only a separate owner-approved
job signs metadata matching the reviewed source. Artwork stays on external hosts;
no artwork, private keys or executable game code enter either public source tree.

## Catalogue operations

The protected publisher issues metadata with a30-day expiry. New installs and
updates require fresh verified metadata; installed packs and ordinary offline
Play remain available. Republish through the reviewed main workflow and approve
the catalogue-release environment before expiry, even when package versions have
not changed. Revisions increase and existing package records stay immutable.


## Installed groups and priority display

Generated Recomp HD components are grouped only when their bounded builder-ownership marker, recipe ID, folder and mip policy agree. Custom lookalike names remain ordinary local mods. A partly enabled group stays partly enabled until its checkbox is clicked; grouping never silently changes component order. Contiguous components move together in Load Order. If a custom mod is interleaved, individual component priorities remain visible so grouping preserves every texture winner. Missing saved selections appear in a separate warning and retain their positions; a legacy `faithful-hd` selection is distinct from installed channels/opacity components.

Authors are displayed from verified catalogue metadata, without a hardcoded client override. The native order window uses generic next-launch guidance; the owner removed its mod-specific recommendation. Managed updates preserve enablement and relative order. `[textures] packs` remains texture precedence authority; manager receipts and UI projections do not override it.

## Command line

The launcher drives every mod operation through `setup/mods.py`. Another program (for
example a fork's own launcher) can call the same commands without a window. Use the Python
that Setup installed beside the game (`python/python.exe` on Windows, `python/bin/python3`
elsewhere); its packages are the ones the commands are tested with.

```
python setup/mods.py COMMAND --data-dir DATA --runtime VERSION --game-dir GAME
       --capability fighters-v1 --capability language-v1 [--capability wide-v1]
       [--language-pack DATA/mods/LANGUAGE] [--id PACK | --archive ZIP]
```

| Command | Does |
|---|---|
| `install-local --archive ZIP` | Installs or updates a Fighter ZIP (checked, journalled, with rollback). It does not enable it. |
| `fighter-enable --id PACK` / `fighter-disable --id PACK` | Enables or disables a whole installed pack, compiles the enabled set and writes the fighter manifest the game reads at Play. |
| `fighter-prepare` | Rebuilds the manifest for the current state (Play runs it only when the manifest is stale). |
| `fighter-digest` | Prints the `fighter-set-1` digest of the enabled packs as one JSON line. Changes no state and takes no lock, so it works while the game runs. |
| `status` | Refreshes `mod-manager/view.ini`. |
| `check-updates` | The launcher's start-up check: refreshes the catalogue only if the cached one is over twelve hours old (five-second timeout), then rewrites `view.ini`. Prints nothing and exits 0 whatever the network does. |

Each command prints JSON lines: `{"event": "progress", ...}` while it works, then
`{"event": "complete", "message": ...}` with exit code 0, or `{"event": "error",
"message": ...}` with exit code 1. `fighter-digest` prints one `{"event": "digest", ...}`
line instead.

Pass the same values the launcher passes, or the next Play will rebuild everything before
the window opens:

- **`--runtime` must be the game's version** (the launcher passes its own). It defaults to
  `0.0.0`; the manifest records it, and a mismatch makes the game rebuild the fighter cache
  at the next Play.
- **`--language-pack` must name the language pack chosen in the launcher**, or be left out
  when none is chosen, for the same reason.
- `--game-dir` is the folder holding the extracted dump (the installation's `game` link).
- `--data-dir` is the data folder the game uses (`DEFJAM_DATA`). A separate data folder
  keeps its own saves, unlocks and packs (see `docs/fighter-online-contract.md`).

`mod-manager/writer.lock` allows one writing command at a time; a second one fails at once
with `error`. While the game runs it holds `mod-manager/runtime.lock`, so `fighter-enable`,
`fighter-disable`, installs and removals fail at once with `error` and change nothing.

`scripts/fighter-contract.py validate --game DIR --pack PACK` checks a pack against an
extracted dump without a display (about ten seconds for a one-fighter pack); it needs that dump on
the machine that runs it. Pass absolute paths: a path containing `..` is refused, as is any path
through a link. It prints one JSON object with `"ok": true` or an `error`.

What is promised during the beta: the command names above, these arguments, the three event
names and the exit codes. Other fields of the JSON lines may change.
