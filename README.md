<p align="center"><img src="branding/fan/github/social-preview-1280x640.jpg" width="960" alt="Def Jam: Fight for NY — Fan Recomp"></p>

# Def Jam: Fight for NY — Recompiled

[![CI](https://github.com/vyanhursky/DefJamFFNY-recomp/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/vyanhursky/DefJamFFNY-recomp/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/vyanhursky/DefJamFFNY-recomp)](https://github.com/vyanhursky/DefJamFFNY-recomp/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Discord](https://img.shields.io/badge/Discord-Join%20the%20community-5865F2?logo=discord&logoColor=white)](https://discord.gg/xNvBs23ZBw)

<a href="https://recomplauncher.com/game/defjamffny-recomp"><picture><source media="(prefers-color-scheme: dark)" srcset="https://recomplauncher.com/assets/press/launcher/badge-light.svg"><img alt="Get it on RecompLauncher" src="https://recomplauncher.com/assets/press/launcher/badge-dark.svg" height="48"></picture></a>

Bring **Def Jam: Fight for NY** to Windows, macOS and Linux, including Steam Deck.
This unofficial native port recompiles the original Xbox game for your computer,
with higher rendering resolution, modern controls, local multiplayer and mod support.

You need **your own supported USA Xbox dump**. The app checks your copy and builds
the game on your computer. PS2 and GameCube copies cannot be used.

**[Download Def Jam Recompiled for your platform](https://github.com/vyanhursky/DefJamFFNY-recomp/releases/latest)** ·
[v1.4.1 notes](docs/releases/v1.4.1.md) ·
[Website](https://vyanhursky.github.io/DefJamFFNY-recomp/) ·
[Install guide](docs/install-guide.md) · [Documentation](docs/README.md) ·
[Report a problem](https://github.com/vyanhursky/DefJamFFNY-recomp/issues/new/choose) ·
[Join the Discord](https://discord.gg/xNvBs23ZBw)

## Gameplay

![Blaze vs Fat Joe at The Foundation: the original at 4:3 and 480p, and the recompiled game at 16:9 and 2× with HD mods](docs/media/readme-compare-foundation.jpg)

Blaze vs Fat Joe at The Foundation

![Nyne vs Trejo at The Limit: the original at 4:3 and 480p, and the recompiled game at 16:9 and 2× with HD mods](docs/media/readme-compare-fight.jpg)

Nyne vs Trejo at The Limit

![The main menu: the original at 4:3 and 480p, and the recompiled game at 16:9 and 2× with HD mods](docs/media/readme-compare-menu.jpg)

Main Menu

https://github.com/user-attachments/assets/3122b1fa-02f6-4ed0-806b-ad396332bd61

**[Drag the before-and-after sliders on the website](https://vyanhursky.github.io/DefJamFFNY-recomp/#screens)**

## One app for everything

![The Def Jam Recompiled launcher Home screen](docs/media/app-home.png)

**Def Jam Recompiled** sets up the game, then handles Play, settings, controls, mods,
updates, repair and uninstall. It holds no game files: it checks your own copy and builds
the game on your computer. See [the app and overlay guide](docs/launcher-and-overlay.md).

## Features

- **Native on three platforms.** Windows x64 uses Direct3D 11; Apple Silicon
  Macs and x86-64 Linux use Vulkan. Steam Deck runs the Linux version natively.
- **60 fps, up to 4× resolution.** The port targets 60 frames per second, with 1×–4×
  internal resolution in a resizable window or borderless full screen. Performance depends on
  your hardware, settings and the scene.
- **Widescreen, up to 32:9.** Windows, macOS and Linux/Steam Deck support 16:9 and 16:10
  ratios, as well as ultrawide up to 32:9. Download the HD Widescreen Menus mod in the app to
  get widescreen menu artwork. Original 4:3 is one setting away.
- **Play in your language.** Choose the original disc's French in Settings, or install
  ZARF's Spanish or the Brazilian Portuguese (PT-BR) translation from the launcher.
  [Language packs](docs/language-packs.md)
- **Mod support.** Install texture, translation and fighter mods, add custom clothing for
  your Story fighter, or import fighters from FFNY Studio. [Mod support](#mod-support)
- **Custom music.** Add MP3, FLAC, Ogg or WAV files to the menu and Beatbox library, build a
  separate Stage playlist for fights, and assign a custom Blazin' loop to each Stage track.
  The Beatbox holds up to 127 tracks in total, and the Stage library supports up to 256 custom
  tracks. [Custom songs](docs/custom-songs.md)
- **5.1 surround sound on Windows.** Enable discrete 5.1 PCM with a compatible playback device.
  Stereo is the default. [Sound settings](docs/settings-reference.md#audio)
- **Story Randomizer.** Enable the experimental option in **Cheats+Hacks** and start a new Story
  User ID for a campaign with seeded opponents.
  [Story and Battle options](docs/launcher-and-overlay.md#cheats)
- **CPU vs. CPU in Battle.** Hand control of Player 1 to the CPU during a match, take over again
  from the overlay, or assign saved created fighters to CPU slots. Choose **Random** on the
  Battle roster to roll a fighter. [Battle CPU settings](docs/launcher-and-overlay.md#cheats)
- **Controllers and keyboard.** Xbox, DualSense, Switch Pro and other supported gamepads,
  with remapping, hot-plug and rumble. Keyboard and mouse buttons can supply gameplay bindings;
  the app and settings support a pointer.
- **In-game overlay.** Press F1 or use your configured controller shortcut to change settings
  during play.
- **Cheat menu.** Infinite health, max Blazin', giant and tiny fighters, fighter swaps, Story
  cash and development points.
- **Add to Steam.** On Windows, Linux and Steam Deck, one button beside Play puts the game in
  your Steam library, artwork included.
- **Photo Mode.** Press **R3 + D-pad Down** together during a fight to freeze the action,
  move the camera freely, and save PNG screenshots. [Photo Mode controls](docs/photo-mode.md)
- **Upscaled Original Textures.** The app can generate 4× versions of the game's textures from
  your copy, on your computer, with no GPU, AI model or downloaded artwork. Further restored
  textures can be downloaded in Mods.
- **Up to four local players.** Play with gamepads and a keyboard player.
  Network multiplayer is not supported.
- **EA's developer menu, restored.** The game's own debug menu, cut off in the retail
  build, opens from the overlay (Diagnostics tab): set up any match with any fighters, venue and
  match type, play any Story scene, or look at a venue in the stage viewer. See
  [The developer menu](docs/developer-menu.md).

## Get started

1. Have your own USA Xbox disc image or extracted dump matching the
   [supported dump manifest](config/dump-manifest.json).
2. Download **Def Jam Recompiled** for your platform from the
   [latest release](https://github.com/vyanhursky/DefJamFFNY-recomp/releases/latest).
3. Open it, choose your copy and the Modern or Original experience, and optionally add Upscaled
   Original Textures. The app then verifies your copy, recompiles and builds the game.
4. Select **Play**.

| Platform | Download | Guide |
|---|---|---|
| Windows x64 | `DefJamRecompiled-<version>-windows-x64.exe` | [Windows](docs/install-guide.md#windows) |
| macOS, Apple Silicon | `DefJamRecompiled-<version>-macos-arm64.zip` | [macOS](docs/install-guide.md#macos) |
| Linux x86-64 / Steam Deck | `DefJamRecompiled-<version>-linux-x86_64.AppImage` | [Linux and Steam Deck](docs/install-guide.md#linux-and-steam-deck) |

Also available on [RecompLauncher](https://recomplauncher.com/game/defjamffny-recomp) and
[Quiver](https://quiverlauncher.com/apps/def-jam-fight-for-ny-def-jam-fight-for-ny-fan-recomp).

The app builds from your copy rather than downloading a precompiled game.
The [install guide](docs/install-guide.md) covers requirements, unsigned-app prompts,
disk space, updates and repairs, with a screenshot of each setup step.
Upscaled Original Textures need additional disk space and install time.

Choose **Use an existing installation** to carry over saves, settings and mods from an older
setup. For a manual source build, see [Build and play](docs/build-and-play.md#manual-build-prerequisites) on Windows or
[Build on macOS and Linux](docs/build-macos-linux.md).

[Latest release notes](https://github.com/vyanhursky/DefJamFFNY-recomp/releases/latest) ·
[Release history](https://github.com/vyanhursky/DefJamFFNY-recomp/releases)

## Customize your game

Use the app or F1 overlay to change display settings, controls and mods.
The same options are stored in `settings.ini` in your data folder.

- [App and overlay](docs/launcher-and-overlay.md)
- [Controllers, keyboard and mouse](docs/10-input.md)
- [Settings reference](docs/settings-reference.md)

Bring Xbox or PS2 Story profiles into your installation from **Logs + Fix → Saves →
Import saves…** in the launcher. The importer previews the profiles and backs up matching
profiles before replacement. [Import Xbox and PS2 saves](docs/importing-saves.md)

## Mod support

Open **Mods → Browse mods** in the launcher to install from the curated catalogue,
with Thunderstore thumbnails and descriptions for linked packages. For more downloads and
package instructions, visit the [Def Jam Recompiled community on Thunderstore](https://thunderstore.io/c/def-jam-fight-for-ny-recompiled/).

- **Custom fighters.** Install native Fighter ZIPs to add fighters to the roster. Use
  **Mods → Fighters** to import an FFNY Studio fighter or convert it to a native Fighter ZIP.
  [Fighter mod guide](docs/fighter-mod-authoring.md#import-an-installed-ffny-studio-fighter)
- **Custom Story clothing.** Install Clothing ZIPs for your Story fighter's wardrobe and shops.
  [Custom clothing](docs/custom-clothing.md)
- **Textures.** Generate Upscaled Original Textures from your copy or install packs such as
  HD Widescreen Menus, HD Fighters and Story customization textures.
  [HD textures](docs/hd-textures.md) · [Make a texture pack](docs/texture-modding-getting-started.md)
- **Translations.** Find ZARF's Spanish and **Português (Brasil)** in the launcher.
  The PT-BR pack adapts SanVG's translation with localized menus, subtitles and HD artwork.
  [Language packs](docs/language-packs.md) · [PT-BR on Thunderstore](https://thunderstore.io/c/def-jam-fight-for-ny-recompiled/p/JJalesTeam/Portuguese_Translation/)

Manage installed packs, texture priority, updates and rollback in the launcher's Mods page.
[Mod manager guide](docs/mod-manager.md)

## Where the project is heading

The project aims to preserve the original game's experience while making it
easier to play and customize on modern computers.

| Direction | Goal |
|---|---|
| Engine optimizations | Improve performance on low-spec machines, stay up to date with [xboxrecomp](https://github.com/sp00nznet/xboxrecomp), and contribute improvements upstream. |
| Port accuracy | Keep the visuals, tone and gameplay feel faithful to the original Xbox game. |
| Fully unlocked frame rates | Support frame rates above 60 fps while preserving game speed, timing and gameplay feel. Future work; not supported by the current release. |
| Widescreen refinement | Improve edge cases and broader aspect and venue coverage. |
| Additional HD texture packs | Expand coverage to stages and level textures. |
| Def Jam: The Takeover expansion | Bring the mechanics and story mode from Def Jam: The Takeover into this game. |
| Additional game modes | Expand the ways to play alongside Story and Battle. |
| Broader mod support | Custom stages, difficulty changes and restored cut content. |
| Build and release automation | Improve automation and the gameplay test harness so shipping builds have reliable, repeatable validation. |
| Deeper gameplay decompilation | Long-term stretch goal. |

These are directions, not promised release dates. [GitHub Issues](https://github.com/vyanhursky/DefJamFFNY-recomp/issues),
[milestones](https://github.com/vyanhursky/DefJamFFNY-recomp/milestones) and
[open PRs](https://github.com/vyanhursky/DefJamFFNY-recomp/pulls) track concrete work.

## Compatibility and known limits

The released build targets Windows x64, Apple Silicon macOS and x86-64 Linux.
Steam Deck has automated regression coverage and maintainer playtesting;
Proton is untested. Performance varies with hardware, settings and scenes.
Release-specific test qualifications are recorded with the release; open reports
and follow-up work are tracked in GitHub Issues.

Check both [GitHub Issues](https://github.com/vyanhursky/DefJamFFNY-recomp/issues) and the
[latest release notes](https://github.com/vyanhursky/DefJamFFNY-recomp/releases/latest).
Some release-specific fixes and validation limits appear in the notes first.

## Community

This project is in very active development, and the
**[Def Jam: Fight for NY Recomp Discord](https://discord.gg/xNvBs23ZBw)** is where
we collaborate and talk it through. Join to:

- follow and discuss development as it happens;
- share player feedback and ask for help getting set up;
- suggest enhancements and ideas for the port;
- talk about mods and texture packs.

Discord is for conversation. Please still file bugs as
[GitHub issues](https://github.com/vyanhursky/DefJamFFNY-recomp/issues/new/choose)
so they are tracked, and never share game files or dumps there either.

## Help improve the port

[Report a problem](https://github.com/vyanhursky/DefJamFFNY-recomp/issues/new/choose)
with your version, operating system, CPU/GPU, controller, reproduction steps and
relevant log lines. Remove personal paths, and please don't attach F9 bug bundles, game
files, saves or memory dumps. See [Contributing](CONTRIBUTING.md) for reporting guidance,
development setup and the tests a change needs.

Bug fixes, platform testing and documentation improvements are welcome.
The [gameplay test harness](docs/09-testing-harness.md) explains automated game
checks and their limits. GitHub CI also runs checks that need no game data;
a passing CI badge does not establish full campaign compatibility.

## How it works

The [xboxrecomp](https://github.com/sp00nznet/xboxrecomp) toolchain translates the
Xbox executable into C, which is compiled ahead of time. The game's code runs
through an Xbox compatibility runtime, with graphics, audio and input supplied
by your computer. This is a static recompilation port; deeper gameplay
decompilation remains future work.

The repository distributes maintained port code, build tools and documentation.
It does not distribute a disc image, playable game data, translated game source
or a compiled game executable. The repository does include selected approved
screenshots and branding artwork; those retain their original ownership.

## Credits and licensing

Maintained by **vyanhursky**, with development assistance from Claude Code and
Codex. Built on **sp00nz's xboxrecomp** and work from the Xbox emulation
community, including xemu hardware references and attributed toolkit components.
[Burnout 3](https://github.com/sp00nznet/burnout3) and
[Mercenaries Recompiled](https://github.com/KraftMacAndChee/Mercenaries-Recompiled)
are related projects that helped shape the documentation.

The project's code is [MIT licensed](LICENSE). Toolkit components retain their
own licenses; see the [toolkit NOTICE](https://github.com/vyanhursky/xboxrecomp/blob/d569ca10811cef67ec4e9fa2173088c2f9fd0580/NOTICE)
and [license texts](https://github.com/vyanhursky/xboxrecomp/tree/d569ca10811cef67ec4e9fa2173088c2f9fd0580/LICENSES).
The license grants no rights to the game or its artwork.

This is an unofficial fan project, not affiliated with Electronic Arts, AKI or
Def Jam. Def Jam: Fight for NY and its assets belong to their respective owners.
