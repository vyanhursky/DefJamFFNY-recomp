# Fight for NY fighting styles and movesets

The Xbox game assembles each moveset from an action table, shared move and parameter records, and a fighter-specific animation bank. Two fighters can share a move exactly at the data-binding level, use the same animation under different inputs, or have the same display name for two different move bindings. Story Create-a-Fighter (CAF) style choices select one of 55 prebuilt cores.

Open the [moveset atlas](moveset-atlas.html) locally in a browser to browse fighter-by-fighter punches, kicks, grapples and ordinary P/K chains. The [action catalog](actions.csv) preserves the native IDs and animation references for editing and comparison. The extraction covers all **75 SODB fighter records** and all **141 motion cores**, including **55 CAF cores**. Multiple SODB records for Blaze, D-Mob and Sticky Fingaz share a core. The 75 records represent 70 distinct display names and 70 fighter-bound cores. [Fighter records](fighters.csv) · [Core inventory](cores.csv)

## Blaze

All three Blaze records bind to **core 5**, descriptor **4**, animation bank **wres005**. The roster classifies him as Wrestling. Move names below are from the original primary `NAME` chunk, with trailing padding stripped. The control labels come from input dispatch. A move selected by the Punch button can animate an elbow, backfist or other strike. [Blaze in the atlas](moveset-atlas.html#core-5)

| Input | Punch name | Slot / WAZA | Kick name | Slot / WAZA |
|---|---|---:|---|---:|
| Neutral | BUSTIN' CHOPS | 54 / 15 | GUT BUSTER | 71 / 47 |
| Forward | TWO FISTED HAMMER | 55 / 16 | BODY SHOT | 72 / 19 |
| Backward | TOXIC THUMPING | 56 / 7 | FULL CLIP | 73 / 3 |
| Strong neutral | PISTOL GRIP FUNK | 88 / 234 | TWO FOOTED FURY | 91 / 194 |
| Strong forward | FISTFULL OF LEAD | 89 / 231 | TAINTED TOUCH | 92 / 199 |
| Strong backward | PISTOL WHIP | 90 / 218 | LIGHTIN' IT UP | 93 / 189 |
| Running | CHITOWN STEAMROLLA | 94 / 606 | TWO FOOTED FURY | 95 / 595 |

Blaze’s strong-neutral kick and running kick share a display name. The former uses WAZA 194 and `N1122AA`. The latter uses WAZA 595 and `N1218AA`. For a transplant, use the slot and data IDs. Use the name for search and display.

| Grapple follow-up | Neutral (0x0) | Right (0x8) | Left (0x4) | Up (0x1) | Down (0x2) |
|---|---|---|---|---|---|
| Light + Punch, slots 1–5 | PLATINUM PUNCH | LOCKDOWN SLAM | BOW TO THA KING | SLAM DANCE | SNUFFED OUT |
| Light + Kick, slots 6–10 | BACKBONE BREAKA | RUFF E NUFF | CROOKLYN CATNAP | RUFF STYLIN' | CUSTOM MADE |
| Strong + Punch, slots 11–15 | RAW DEAL | BROKE TO PIECES | TOOTHLESS | RAISE THE ROOF | THE THIRD RAIL |
| Strong + Kick, slots 16–20 | PRESSIN' BONES | SHOULDER SHAFT | 6 FEET UNDER | RATED-R | CURTAIN CALL |

For a front grapple follow-up, hold a controller direction with the D-pad or left stick while pressing Punch or Kick. **Neutral** means no direction. These are physical input directions. The standing strike labels **Forward** and **Backward** use the opponent-relative calculation.

The rear family on slots 35–37 binds HIGH STAKES, TAILBONE BREAKER and `N0781_A`. Running grapple slots 46–49 use SENT FLYIN' twice and UP IN SMOKE twice. Four Blazin’ slots resolve to choice **2**, **The Prequel**, using `N06N5_A` and `N06N5_B`. The finisher name resolves from English game localization and agrees with the guide’s Blaze profile. [Prima guide, p. 37](https://www.scribd.com/document/982219292/Def-Jam-Fight-for-NY-Game-Guide)

Blaze has all four ordinary two-button routes at each opening direction. His six opener slots and four available follow-up slots yield **12** complete button sequences under the selector model. Every three-button route encounters a missing follow-up slot. For example:

| Input | Result |
|---|---|
| Neutral PP | 54 → 57, BUSTIN' CHOPS → FOREPLAY |
| Neutral PK | 54 → 58, BUSTIN' CHOPS → LIGHTNING STRIKES |
| Neutral KP | 71 → 74, GUT BUSTER → SPITTIN' TEEF |
| Neutral KK | 71 → 75, GUT BUSTER → FOOTWORKED |
| Forward PP | 55 → 74, TWO FISTED HAMMER → SPITTIN' TEEF |
| Forward KK | 72 → 58, BODY SHOT → LIGHTNING STRIKES |
| Backward PP | 56 → 57, TOXIC THUMPING → FOREPLAY |
| Neutral PPP | 54 → 57, then slot 59 fails the presence check |
| Forward PPP | 55 → 74, then slot 78 fails the presence check |

## How the game resolves a move

1. `assets/djv2.sod` binds a Character record to a one-based `coreID`. Actor initialization uses `coreID - 1` as the zero-based descriptor. The stock bank for the descriptor is `motion/wres_all.viv|wresNNN`, using the one-based number.
2. `motion/main_all.dat` contains two groups of `WAZA` move records, `FZUI` parameter records and `NAME` strings. The primary group has 826 WAZA rows, 2,088 FZUI rows and 826 names. The secondary group has 256 WAZA rows, 873 FZUI rows and 224 name entries. The file ends with 141 `WPAR` and `WWAZ` pairs.
3. Each `WWAZ` has 130 rows of three little-endian 16-bit words. In the ordinary path, subroutine `0x001B4930` uses the first word’s low 12 bits as the primary WAZA index and consumes the `0x8000` control bit. A first word of `0xFFFF` fails the explicit presence check in `0x001B4BA0`. The second word identifies a fighter-local motion start. The third word supplies a base for FZUI lookup.
4. Native `0x001A7F30` resolves local motion IDs through WWAZ boundaries, with a state-specific exception. The catalog records the ordinary interval lookup and owner. Several WWAZ rows can share a start, so copying an interval can affect multiple inputs. The bank’s `.mnl` lists the animation tokens in local ordinal order. The catalog validates their `_s` and `_t` records against the parsed `.ord` and `.orl` bank.
5. Slots 31–34 and 38–41 take the dynamic Blazin’ dispatch path. The selected WPAR/profile choice supplies secondary WAZA row `142 + choice`. WPAR’s four original choices come from decoded offsets `+0xD4..+0xE0`. SODB table `0x47D305FD` supplies the stable records and English localization keys. `assets/misc.viv|cmusen.loc` supplies all 82 localized names and `motion/blazin.viv|blazin.mnl` supplies the paired animation tokens. [Finisher catalog](finishers.csv)

The ordinary title lookup uses the resolved move index. Native `0x001BC900` calls `0x001A3610` against the primary or secondary name descriptor when it builds its score display state. Placeholders such as `NO NAME`, blank strings and labels that are themselves animation tokens are preserved. The [WAZA name index](waza-names.csv) includes all rows, including the secondary rows beyond the string table. A display title alone cannot identify the move.

### Input coverage and limits

| Family | Slots | Evidence |
|---|---|---|
| Light standing punch and kick | 54–56 and 71–73 | `0x001C85D0` picks an opener by button and direction relative to the target. |
| Strong standing punch and kick | 88–90 and 91–93 | `0x001C8840` picks by button and relative direction. `0x001C61C0` can also select a strong branch during a light chain. |
| Running punch and kick | 94–95 | `0x001C8C00` branches on the input bits. |
| Front grapple finish selection | 1–20 | `0x001D2C30` branches on grapple strength, follow-up button and four directional bits. |
| Rear, whip, running and ring corner grapples | 35–37, 42–45, 46–49, 50–51 | Grapple dispatch at `0x001D2C30` / `0x001D24A0` and gameplay event families at `0x001BE830`. |
| Whip, ground, rising and platform strikes | 98–99, 100–105, 106–109, 110–117 | Input handlers and/or scoring family classification. Some rows in these ranges are absent on every core. |
| Rope rebound and martial arts rebound | 118 and 119 | Direct skill IDs in the common scoring recipes and corresponding guide entries. |

Every slot, including the unlabeled state-specific rows, is preserved in `actions.csv`. **Present** means a non-sentinel slot. It does not establish that the action is reachable for a particular AI, arena or player state. Slots 21–30 and some other contextual rows retain their numeric IDs pending exact trigger identification. The catalog records **275** present starts beyond the names in their local bank, confined to five unbound development cores (77, 78, 79, 80 and 82). The selected branch or fallback for these incomplete banks remains open. `fighter.xml` supplies extra development references such as Checho and Crow2 and also lists alternate banks for several outfit names. Those are indexed alongside the SODB references so outfit labels can be traced to their shipped SODB bindings. [XML references](fighter-xml-references.csv)

### Front grapple direction bits

The Xbox pad word uses `0x1` Up, `0x2` Down, `0x4` Left and `0x8` Right. The held-input reader `0x001BAA00` also ORs left-stick directions into the same four bits. Its eight-sector table at `0x002EF570` is `[1, 9, 8, 10, 2, 6, 4, 5]`, clockwise from Up. The front grapple handler copies held input from actor offset `+0x9E0` to `+0x438` at `0x001D395C`. The move selector at `0x001D2ED0` reads it directly and tests Right, Left, Up, then Down. If no direction bit is set, it selects the neutral slot. If more than one is set, the first matching bit wins in this branch. For example, Up+Right selects Right. This also explains why the native slot order is neutral, right, left, up, down. The existing live combat telemetry independently recorded `0x8` from a scripted D-pad Right input. [Held-input reader](../fighter-record-fields.md#4-input) · [Combat telemetry](../combat-telemetry.md#confirmed-in-live-fights)

## Ordinary strike chains and score recipes

The ordinary strike state remembers the opener and the P/K history. `0x001C51F0` selects a follow-up from either a six-opener lookup or a mixed sequence calculation. It uses the opener for the same-button case. For a mixed sequence, it selects a base from the **current** action’s slot range and adds the encoded button history. The routine therefore can pick different slots for the same suffix depending on how the chain started. `0x001C61C0` checks WWAZ presence before accepting each continuation, and caps the chain at four hits. Its full simulation also accounts for timing and different modifier input.

The [combo route table](combos.csv) runs all 84 combinations of opening direction and two-, three-, or four-button input per core. Its 11,844 rows include 7,248 routes whose full slot chain is present. The 7,248 count describes slot presence and includes incomplete development banks. A blocked row lists its accepted prefix and the first rejected slot. The four possible two-button sequences are represented for each opening direction even where the guide does not list a corresponding scoring row.

`assets/combs.xml` describes **80 basic strike score recipes**, **43 common event score recipes** and seven empty entries. `0x001C1F70` can match an input skill ID directly or a normalized event ID from `0x001BE830`. A direct sequence match is recorded on 5,991 complete ordinary routes. A blank match means the selected slots do not exactly equal a listed recipe. Score timing, contact and normalized event rules remain part of the runtime. The named common sequences such as SMASH N GRAB combine combat events, which can include a running grapple, wall or crowd interaction. The [score recipe table](scoring.csv) gives their skill values, names, points and momentum. [Prima guide, pp. 4–7](https://www.scribd.com/document/982219292/Def-Jam-Fight-for-NY-Game-Guide)

## Story Create-a-Fighter styles

The profile stores one main style and up to two secondary styles. `0x001A4700` returns a zero-based core from the table at guest address `0x002EBF6F`. The career update at `0x0004ED7F` adds one before saving the selected Battle core. The extraction checks all **85 legal acquisition orders** against the original table bytes. Both orders of the same two secondary styles pick the same core. Choosing a different primary style can change the core.

| Profile style ID | Primary style | Single-style core | Core block |
|---:|---|---:|---:|
| 0 | Streetfighting | 87 | 87–97 |
| 1 | Kickboxing | 98 | 98–108 |
| 2 | Submissions | 109 | 109–119 |
| 3 | Wrestling | 120 | 120–130 |
| 4 | Martial Arts | 131 | 131–141 |

The SODB style table stores two different fields. **Order** at `+0x14` corresponds to the roster bit order used in the extraction (Kickboxing, Streetfighting, Martial Arts, Wrestling, Submissions). **Type** at `+0x18` gives the profile IDs above. The CAF table index follows Type. The shipped `CP B/K/S/W/M` labels and packed WPAR values independently agree with that profile order. The current checkout’s cheat overlay lists the five UI labels in the Order sequence. A caller supplying native profile IDs should use the Type sequence. [CAF core lookup](caf.csv)

Primary order changes actual moves. Streetfighting plus Kickboxing is core **88**, with forward punch WAZA **53** (`SMOKIN' JAB`, `N0162AA1`). Kickboxing plus Streetfighting is core **99**, with forward punch WAZA **75** (`NO NAME`, `N0191AA`). Both share neutral punch WAZA **43** (`STATEN SLICE`) and have **84** complete ordinary chains. The same number of chains can conceal different clips, names and grapple choices. A stock career can therefore treat a style purchase as selecting a full prebuilt moveset. Hero’s E3 Character record reuses CAF core 141.

## Using the catalog to design a hybrid

Use a destination core as the base and identify each donor by **core + slot**. Keep the donor’s resolved WAZA row, WWAZ control flags, FZUI rows, local interval and animation tokens together. Use `interval_owner` and `local_start` to check whether a destination slot shares its interval with another action. Treat two roles in a grapple as a pair, and keep all phases of a multi-part grapple together when comparing donors.

| Candidate or example | What the data establishes |
|---|---|
| Blaze and Bubba Sparxxx neutral punch | Both resolve slot 54 to WAZA **15**, FZUI **709**, and `N0113AA1`. The helper, face and hand numeric records match in the two banks. A full body/root curve comparison remains open. |
| Blaze and Slick Rick neutral strong punch | Both resolve slot 88 to WAZA **234**, FZUI **1007**, and `N1196AA`. |
| Base Blaze, candidate Sticky Fingaz neutral punch | Slot 54 on both cores has one motion and matching control flags. The donor row is WAZA **43** with FZUI **768** and `N0149AA1`. A hybrid could retain Blaze’s grapple map and follow-up slot graph while replacing the opener’s behavior and binding. This is a candidate layout, with cross-bank resource and runtime validation still required. |
| Blaze vs. Xzibit neutral strong grapple + Punch | Both use slot 11. Blaze’s action is a two-motion pair with the `0x8000` bit set. Xzibit’s action references a ten-motion interval with the bit clear. A simple one/two-motion substitution cannot preserve the donor setup. |

The [reuse index](shared-moves.csv) groups **708** combinations of WAZA row and first animation token that appear in multiple cores. Use it to locate donor candidates and check the full interval, especially for throws, submissions and multi-phase actions. The existing recomp compiler already has guarded same-bank action/interval selection and whole-core inheritance. A general cross-bank hybrid would also need the destination bank to resolve the donor records, compatible actor rigs and event roles, preserved FZUI boundaries, and validation of changed combo reachability. [Same-bank compiler](../../../setup/fighter_moveset.py) · [Core and bank registration](../fighter-behavior-definitions-2026-11-05.md) · [Whole retail core selection](../workshop-retail-movesets-2026-11-10.md)

## Reproduce and audit

This is a local, read-only analysis of the Xbox dump and the recomp readers at v1.3.4 (`8c6033b`). The [input hashes and totals](verification.json) identify the exact source set. [Motion reader](../../../setup/fighter_motion.py) · [WWAZ/FZUI reader](../../../setup/fighter_motion_links.py) · [Native core audit](../fighter-motion-core-table-audit-2026-11-04.md)

```powershell
python docs/research/moveset-atlas/extract.py --game game
```

Each CSV is UTF-8 with a header. Arrays are JSON inside cells. `core` is one-based throughout and WAZA, FZUI, action slots, local motion ordinals and Blazin’ choices are zero-based. The atlas and CSVs contain derived identifiers, bindings and names. Game animations and binaries remain in the local dump.

A focused playtest could check the timing window for a grapple follow-up and log the slot and animation selected by each input. For combo testing, it would show which routes land under live timing and contact rules. A cross-bank hybrid would need its own runtime check once implemented. The direction labels and the table joins can be checked offline, and this research ran without launching the game.
