# Retail Story fight stats

Reference for the original Xbox NTSC-U release of *Def Jam: Fight for NY*
(`45410049`). The match index covers all 95 retail Story `Match` definitions,
including the tutorial, optional fights, and individual tournament rounds.
Each fighter link opens the stat profile used for that slot or candidate.

## How to read the stats

- Each difficulty cell lists three rows in order (`attribute0`, `attribute1`,
  `attribute2`). The game uses row 0 to initialize the CPU, then can select a
  different row as its AI behavior state changes.
- The six values of each row are **Upper power, Lower power, Speed, Toughness,
  Health, Charisma**, in that order. Health is the raw attribute. The game
  computes starting HP separately.
- The match index omits the player’s `Hero` slot. It lists fixed fighters
  and conditional roles in authored order. Pools list every candidate and the
  number of fighters drawn. For `Friend1`, `Enemy1`, and `RejectedGirl`, the
  links show the dedicated profiles available for the slot’s variant. Story
  state resolves the role to a fighter when the fight is built.
- [Generic fallback](#char0001) is the stat profile the loader opens when the
  requested Story profile is absent. For a runtime role whose resolved fighter
  has no profile for the listed variant, use the same fallback.
- Shaniqua’s profile leaves rows 1 and 2 empty on all three difficulties.
  The table shows zero for each of those fields, matching the native integer
  parser’s result for an empty value.

On Normal, Trick opens with `2 2 0 1 2 4` at The Foundation (201.6 HP in
the native test) and `10 10 6 12 10 10` at The Limit. Crow’s final fight
also uses its own profile. [Story Randomizer scaling](../launcher-and-overlay.md#cheats)
uses the original CPU slot’s profile for a randomized fighter.

## Match index

Names in this index are the exact match record identifiers for lookup.

| Match | Fixed fighters or Story roles | Template draw |
| --- | --- | --- |
| `125Station_Story_Trejo` | [Trejo](#cha32023) | — |
| `Babylon_Club_ElephantMan` | [Elephant Man](#cha23038) | — |
| `Babylon_Club_JoeBudden` | [Joe Budden](#cha80031) | — |
| `Babylon_Club_Meca` | [Meca](#cha20075) | — |
| `Babylon_Club_Pockets` | [Pockets](#cha79064) | — |
| `Babylon_Club_Solo` | [Solo](#cha22062) | — |
| `Babylon_Story_Brother` | [Skull](#cha24071) | — |
| `Babylon_Story_Girlfight` | **ChosenGirl** (player role); **RejectedGirl** (variant 21 profiles: [Carmen Electra](#cha21045), [Cindy](#cha21048), [Kimora Lee](#cha21046), [Lil Kim](#cha21044), [Shaniqua](#cha21049), [Shawnna](#cha21047)) | — |
| `Babylon_Sub_Scarface` | [Scarface](#cha81022) | — |
| `Babylon_Sub_SeanPaul` | [Sean Paul](#cha25020) | — |
| `Bonus_ClubMurder_FFA_Final` | — | 3 of 3 (variant 0) · [Ice-T](#char0001), [Flava Flav](#char0001), [Slick Rick](#char0001) |
| `Bonus_ClubMurder_FFA_Round1` | — | 3 of 3 (variant 0) · [Bonecrusher](#char0001), [Lil Flip](#char0001), [Bubba Sparxxx](#char0001) |
| `Bonus_ClubMurder_FFA_Round2` | — | 3 of 3 (variant 0) · [Baxter](#char0001), [Stingray](#char0001), [Crazy Legs](#char0001) |
| `Bonus_ClubMurder_FFA_Round3` | — | 3 of 3 (variant 0) · [Banner](#char0001), [Fam Lay](#char0001), [Scarface](#char0001) |
| `Bonus_Pit_FFA_Final` | — | 3 of 3 (variant 0) · [Ghostface Killlah](#char0001), [Doc](#char0001), [Blaze](#char0001) |
| `Bonus_Pit_FFA_Round1` | — | 3 of 4 (variant 0) · [Stingray](#char0001), [Dan G](#char0001), [Baxter](#char0001), [Crazy Legs](#char0001) |
| `Bonus_Pit_FFA_Round2` | — | 3 of 3 (variant 0) · [Erick Sermon](#char0001), [Prodigy](#char0001), [Omar](#char0001) |
| `Bonus_Scrapyard_Challenge` | [D-Mob](#char0001) | — |
| `Bonus_Subway_FFASurvival_Final` | — | 3 of 3 (variant 0) · [Snowman](#char0001), [House](#char0001), [Pockets](#char0001) |
| `Bonus_Subway_FFASurvival_Round1` | — | 3 of 3 (variant 0) · [Havoc](#char0001), [Bless](#char0001), [Joe Budden](#char0001) |
| `Bonus_Subway_FFASurvival_Round2` | — | 3 of 3 (variant 0) · [Comp](#char0001), [Sean Paul](#char0001), [Warren G](#char0001) |
| `Bonus_Subway_FFASurvival_Round3` | — | 3 of 3 (variant 0) · [WC](#char0001), [Mack 10](#char0001), [Xzibit](#char0001) |
| `Bonus_Terrordome_TeamSurvival_Final` | [Crack](#char0001) | 2 of 2 (variant 0) · [Blaze](#char0001), [Doc](#char0001) |
| `Bonus_Terrordome_TeamSurvival_Round1` | [Crack](#char0001) | 2 of 2 (variant 0) · [NORE](#char0001), [Capone](#char0001) |
| `Bonus_Terrordome_TeamSurvival_Round2` | [Crack](#char0001) | 2 of 2 (variant 0) · [Scarface](#char0001), [Ludacris](#char0001) |
| `Chopshop_Club_WarrenG` | [Warren G](#cha52041) | — |
| `Chopshop_Club_WC` | [WC](#cha51024) | — |
| `Chopshop_Sub_Mack10` | [Mack 10](#cha53030) | — |
| `ChopShop_Tourn_Final` | **Friend1** (variant 90 profiles: [Ice-T](#cha90015), [Omar](#cha90012)); [Magic](#cha40011); **Enemy1** (variant 40 profiles: [Ice-T](#cha40015), [Magic](#cha40011), [Omar](#cha40012)) | — |
| `Chopshop_Tourn_Match1` | **Friend1** (variant 90 profiles: [Ice-T](#cha90015), [Omar](#cha90012)); [Havoc](#cha36033); [Prodigy](#cha36032) | — |
| `Chopshop_Tourn_Match2` | **Friend1** (variant 90 profiles: [Ice-T](#cha90015), [Omar](#cha90012)); [WC](#cha37024); [Mack 10](#cha37030) | — |
| `Chopshop_Tourn_Match3` | **Friend1** (variant 90 profiles: [Ice-T](#cha90015), [Omar](#cha90012)); [Sean Paul](#cha38020); [Elephant Man](#cha38038) | — |
| `Chopshop_Tourn_Match4` | **Friend1** (variant 90 profiles: [Ice-T](#cha90015), [Omar](#cha90012)); [Banner](#cha39016); [Bonecrusher](#cha39018) | — |
| `Club357_Boss_IceT` | [Ice-T](#cha19015) | — |
| `Club357Int_Boss_Doc` | [Doc](#cha85010) | — |
| `ClubMurder_Boss_Crack` | [Crack](#cha31017) | — |
| `CrowsOffice_Story_Crow` | [Crow](#cha88001) | — |
| `DragonHouse_Boss_Ghostface` | [Ghostface Killlah](#cha72021) | — |
| `DragonHouse_Club_Chiang` | [Chiang](#cha29066) | — |
| `DragonHouse_Club_Masa` | [Masa](#cha28067) | — |
| `DragonHouse_Club_Santos` | [Santos](#cha27073) | — |
| `FFA1` | [Havoc](#cha26033) | 2 of 4 (variant 26) · [Bo](#cha26056), [Trick](#cha26074), [Solo](#cha26062), [Meca](#cha26075) |
| `FFA2` | — | 3 of 6 (variant 41) · [Bless](#cha41039), [Memphis Bleek](#cha41025), [Baby Chris](#cha41040), [Joe Budden](#cha41031), [Comp](#cha41036), [Fam Lay](#cha41037) |
| `FFA3` | — | 3 of 6 (variant 46) · [NORE](#cha46014), [Erick Sermon](#cha46042), [Bonecrusher](#cha46018), [Banner](#cha46016), [Bubba Sparxxx](#cha46028), [Prodigy](#cha46032) |
| `FFA4` | [Lil Flip](#cha59034); [Manny](#cha59054) | 1 of 3 (variant 59) · [Pockets](#cha59064), [Warren G](#cha59041), [Capone](#cha59019) |
| `Found_Club_Bo` | [Bo](#cha11056) | — |
| `Found_Club_Nyne` | [Nyne](#cha12055) | — |
| `Found_Club_Trick` | [Trick](#cha13074) | — |
| `Found_Sub_Omar` | [Omar](#cha14012) | — |
| `Foundation_Boss_Capone` | [Capone](#cha77019) | — |
| `Gauntlet_Boss_LilFlip` | [Lil Flip](#cha47034) | — |
| `Gauntlet_Tourn_Final` | [Rollins](#cha68072) | — |
| `Gauntlet_Tourn_Match1` | — | 1 of 2 (variant 64) · [Nyne](#cha64055), [Skull](#cha64071) |
| `Gauntlet_Tourn_Match2` | — | 1 of 3 (variant 65) · [Masa](#cha65067), [Chiang](#cha65066), [Santos](#cha65073) |
| `Gauntlet_Tourn_Match3` | [Crack](#cha66017) | — |
| `Gauntlet_Tourn_Match4` | **Enemy1** (variant 67 profiles: [Ice-T](#cha67015), [Omar](#cha67012)) | — |
| `GunHillGarage_Story_Magic` | [Magic](#cha89011) | — |
| `Heights_Boss_NORE` | [NORE](#cha73014) | — |
| `Heights_Club_Bo` | [Bo](#cha60056) | — |
| `Heights_Club_DanG` | [Dan G](#cha61057) | — |
| `Heights_Club_Elephant` | [Elephant Man](#cha62038) | — |
| `Heights_Sub_Prodigy` | [Prodigy](#cha63032) | — |
| `Limit_Boss_Xzibit` | [Xzibit](#cha54013) | — |
| `Limit_Club_Chiang` | [Chiang](#cha74066) | — |
| `Limit_Club_Cruz` | [Cruz](#cha17060) | — |
| `Limit_Club_Skull` | [Skull](#cha15071) | — |
| `Limit_Club_Trick` | [Trick](#cha75074) | — |
| `Limit_Story_Suitor` | [Nyne](#cha16055) | — |
| `Limit_Sub_Bleek` | [Memphis Bleek](#cha76025) | — |
| `Limit_Sub_Trejo` | [Trejo](#cha18023) | — |
| `Pit_Boss_ErickSermon` | [Erick Sermon](#cha78042) | — |
| `Pit_Club_BubbaSparxxx` | [Bubba Sparxxx](#cha57028) | — |
| `Pit_Club_Cruz` | [Cruz](#cha55060) | — |
| `Pit_Club_Solo` | [Solo](#cha56062) | — |
| `Pit_Sub_Banner` | [Banner](#cha58016) | — |
| `Powerplant_Club_Bless` | [Bless](#cha43039) | — |
| `Powerplant_Club_Comp` | [Comp](#cha70036) | — |
| `Powerplant_Club_Havoc` | [Havoc](#cha44033) | — |
| `Powerplant_Club_House` | [House](#cha69063) | — |
| `Powerplant_Club_Rome` | [Rome](#cha42061) | — |
| `Powerplant_Sub_Freeway` | [Freeway](#cha71027) | — |
| `Powerplant_Sub_SlickRick` | [Slick Rick](#cha45029) | — |
| `RedHookTire_Story_Sticky` | [Sticky 2](#cha87008) | — |
| `RedRoom_Boss_WC` | [WC](#cha30024) | — |
| `Scrapyard_Boss_Teck` | [Teck](#cha84070) | — |
| `ScrapyardAH_Story_MagicCrack` | [Blaze 3](#cha86005); [Magic](#cha86011); [Crack](#cha86017) | — |
| `SeventhHeaven_Boss_Ludacris` | [Ludacris](#cha82004) | — |
| `SeventhHeaven_Club_BabyChris` | [Baby Chris](#cha48040) | — |
| `SeventhHeaven_Club_FamLay` | [Fam Lay](#cha49037) | — |
| `SeventhHeaven_Sub_Bonecrusher` | [Bonecrusher](#cha50018) | — |
| `Terrordome_Boss_FlavaFlav` | [Flava Flav](#cha83026) | — |
| `Terrordome_Club_Baxter` | [Baxter](#cha33058) | — |
| `Terrordome_Club_DanG` | [Dan G](#cha34057) | — |
| `Terrordome_Sub_CrazyLegs` | [Crazy Legs](#cha35035) | — |
| `Tutorial_Story_House` | [House](#cha10063) | — |

## CPU stat profiles

| Profile | Fighter | Easy | Normal | Hard |
| --- | --- | --- | --- | --- |
| <a id="char0001"></a>`char0001` | Generic fallback | `2 4 9 2 7 5`<br>`6 6 7 6 7 6`<br>`3 3 2 3 4 5` | `6 8 13 6 11 9`<br>`9 9 10 9 10 9`<br>`7 7 6 7 7 9` | `8 10 15 8 13 11`<br>`11 11 12 11 12 11`<br>`9 9 8 9 9 11` |
| <a id="cha10063"></a>`cha10063` | House | `2 1 1 2 1 1`<br>`7 7 7 7 7 7`<br>`1 1 0 1 1 1` | `2 1 1 2 3 1`<br>`9 9 9 9 9 9`<br>`3 3 2 3 3 3` | `3 2 2 3 2 3`<br>`11 11 11 11 11 11`<br>`6 6 5 6 6 6` |
| <a id="cha11056"></a>`cha11056` | Bo | `1 1 0 0 1 3`<br>`1 1 1 1 2 2`<br>`1 1 0 1 1 3` | `1 2 1 0 2 4`<br>`1 1 2 2 2 5`<br>`3 3 2 3 3 5` | `1 2 3 3 3 3`<br>`1 1 8 5 7 5`<br>`6 6 5 6 6 8` |
| <a id="cha12055"></a>`cha12055` | Nyne | `1 1 0 1 1 3`<br>`1 1 1 1 2 2`<br>`1 1 0 1 1 3` | `2 1 1 1 2 4`<br>`1 1 2 2 2 6`<br>`3 3 2 3 3 5` | `3 3 5 3 3 5`<br>`1 1 8 5 5 6`<br>`6 6 5 6 6 8` |
| <a id="cha13074"></a>`cha13074` | Trick | `1 1 0 1 1 3`<br>`1 1 0 1 2 3`<br>`1 1 0 1 1 3` | `2 2 0 1 2 4`<br>`1 1 1 2 2 6`<br>`3 3 1 3 3 5` | `4 4 3 4 3 4`<br>`1 1 8 5 6 6`<br>`6 6 4 6 6 8` |
| <a id="cha14012"></a>`cha14012` | Omar | `2 1 2 2 2 3`<br>`4 1 3 1 2 2`<br>`2 2 1 1 1 7` | `3 2 3 3 3 5`<br>`6 4 6 3 6 8`<br>`6 6 5 5 5 11` | `5 3 6 5 4 5`<br>`11 6 9 5 8 10`<br>`8 8 7 7 7 13` |
| <a id="cha15071"></a>`cha15071` | Skull | `1 1 0 0 1 3`<br>`1 1 1 2 2 3`<br>`1 1 0 1 1 3` | `2 1 1 2 2 4`<br>`1 1 2 2 2 5`<br>`3 3 2 3 3 5` | `4 2 4 4 3 4`<br>`2 2 4 4 4 7`<br>`6 6 5 6 6 8` |
| <a id="cha16055"></a>`cha16055` | Nyne | `2 1 1 1 1 2`<br>`2 2 3 1 3 2`<br>`2 2 2 2 2 2` | `3 3 4 2 2 4`<br>`3 2 4 2 7 8`<br>`4 4 4 4 4 4` | `4 4 6 4 4 6`<br>`4 4 8 4 4 7`<br>`6 6 6 6 6 6` |
| <a id="cha17060"></a>`cha17060` | Cruz | `2 1 0 1 2 3`<br>`2 2 1 1 3 2`<br>`1 1 0 1 1 3` | `2 1 1 2 3 4`<br>`3 2 2 2 7 8`<br>`3 3 2 3 3 5` | `4 2 4 3 4 3`<br>`4 4 8 4 4 7`<br>`6 6 5 6 6 8` |
| <a id="cha18023"></a>`cha18023` | Trejo | `2 1 1 3 2 1`<br>`4 1 4 2 3 3`<br>`1 1 1 1 1 7` | `3 2 2 4 4 6`<br>`7 3 6 6 5 8`<br>`5 5 5 5 5 11` | `4 4 4 5 5 3`<br>`9 5 6 6 7 10`<br>`7 7 7 7 7 13` |
| <a id="cha19015"></a>`cha19015` | Ice-T | `5 5 2 4 4 4`<br>`2 2 5 2 2 5`<br>`2 2 1 1 1 7` | `6 6 5 7 7 8`<br>`6 6 8 4 4 10`<br>`6 6 5 5 5 11` | `9 9 8 8 10 8`<br>`6 6 10 6 6 12`<br>`8 8 7 7 7 13` |
| <a id="cha20075"></a>`cha20075` | Meca | `3 4 2 4 4 3`<br>`2 2 2 2 4 4`<br>`2 2 1 1 1 7` | `4 5 4 7 6 6`<br>`6 6 7 6 8 8`<br>`6 6 1 5 5 11` | `6 7 6 8 9 6`<br>`8 8 9 8 10 10`<br>`8 8 1 7 7 13` |
| <a id="cha21044"></a>`cha21044` | Lil Kim | `4 3 6 6 4 6`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `8 7 10 10 8 10`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `10 9 12 12 10 12`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha21045"></a>`cha21045` | Carmen Electra | `4 4 5 2 6 8`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 3` | `8 8 9 6 10 12`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 5` | `10 10 11 8 12 14`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 7` |
| <a id="cha21046"></a>`cha21046` | Kimora Lee | `3 9 3 2 8 4`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `7 13 7 6 12 8`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `9 15 9 8 14 10`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha21047"></a>`cha21047` | Shawnna | `1 8 5 9 1 5`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `5 12 9 13 5 9`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `7 14 11 15 7 11`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha21048"></a>`cha21048` | Cindy | `8 2 8 4 3 4`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `12 6 12 8 7 8`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `14 8 14 10 9 10`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha21049"></a>`cha21049` | Shaniqua | `8 5 2 8 5 1`<br>`0 0 0 0 0 0`<br>`0 0 0 0 0 0` | `12 9 6 12 9 5`<br>`0 0 0 0 0 0`<br>`0 0 0 0 0 0` | `14 11 8 14 11 7`<br>`0 0 0 0 0 0`<br>`0 0 0 0 0 0` |
| <a id="cha22062"></a>`cha22062` | Solo | `4 3 2 4 4 4`<br>`4 4 1 3 3 4`<br>`2 2 1 2 2 3` | `5 4 4 7 6 6`<br>`8 8 5 7 7 8`<br>`4 4 3 4 4 5` | `7 6 7 8 9 8`<br>`9 9 7 9 9 10`<br>`6 6 5 6 6 7` |
| <a id="cha23038"></a>`cha23038` | Elephant Man | `3 4 3 3 4 4`<br>`7 7 5 7 7 7`<br>`2 2 2 2 2 2` | `5 6 5 7 6 7`<br>`9 9 8 9 9 9`<br>`4 4 4 4 4 4` | `7 8 8 8 9 7`<br>`11 11 10 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha24071"></a>`cha24071` | Skull | `4 2 3 4 4 3`<br>`7 7 4 7 7 7`<br>`2 2 1 2 2 2` | `6 4 5 8 6 6`<br>`9 9 7 9 9 9`<br>`4 4 3 4 4 4` | `8 5 7 9 10 7`<br>`11 11 9 11 11 11`<br>`6 6 5 6 6 6` |
| <a id="cha25020"></a>`cha25020` | Sean Paul | `2 4 4 3 6 4`<br>`2 2 6 2 8 8`<br>`2 2 0 1 1 7` | `4 6 6 7 9 8`<br>`6 6 12 6 12 12`<br>`6 6 1 5 5 11` | `7 9 11 9 12 9`<br>`8 8 14 8 14 14`<br>`8 8 1 7 7 13` |
| <a id="cha26033"></a>`cha26033` | Havoc | `2 1 2 2 1 3`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `3 2 4 4 2 4`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `7 6 6 9 7 6`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha26056"></a>`cha26056` | Bo | `1 1 1 2 2 3`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `1 2 2 3 3 3`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `5 6 4 9 8 6`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha26062"></a>`cha26062` | Solo | `1 1 2 2 1 4`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `2 2 2 3 2 3`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `6 5 4 8 7 7`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha26074"></a>`cha26074` | Trick | `2 2 2 2 1 3`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `3 3 2 3 2 3`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `8 7 3 9 8 7`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha26075"></a>`cha26075` | Meca | `1 3 1 2 1 3`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `3 4 2 4 3 3`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `7 9 5 9 8 7`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha27073"></a>`cha27073` | Santos | `3 5 2 5 5 3`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `4 7 6 8 6 4`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `6 9 8 10 9 6`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha28067"></a>`cha28067` | Masa | `4 5 5 4 5 3`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `6 7 6 8 6 4`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `8 9 8 9 10 7`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha29066"></a>`cha29066` | Chiang | `3 4 4 3 6 3`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `4 5 6 6 7 4`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `6 7 8 7 10 7`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha30024"></a>`cha30024` | WC | `4 4 4 5 6 4`<br>`4 4 7 4 4 9`<br>`9 3 2 7 5 5` | `6 6 7 8 8 8`<br>`8 8 11 8 8 13`<br>`13 7 6 11 9 9` | `8 8 10 9 12 9`<br>`10 10 13 10 10 15`<br>`15 9 8 13 11 11` |
| <a id="cha31017"></a>`cha31017` | Crack | `7 6 6 7 6 4`<br>`5 3 2 5 5 5`<br>`9 3 1 2 5 5` | `9 9 5 11 8 8`<br>`9 7 6 9 9 9`<br>`13 7 5 6 9 9` | `12 11 8 12 12 9`<br>`11 9 8 11 11 11`<br>`15 9 7 8 11 11` |
| <a id="cha32023"></a>`cha32023` | Trejo | `5 4 5 8 8 3`<br>`9 3 7 2 5 5`<br>`8 8 4 6 1 5` | `7 6 6 11 10 6`<br>`13 7 11 6 9 9`<br>`12 12 8 10 5 9` | `9 9 8 12 13 7`<br>`15 9 13 8 11 11`<br>`14 14 10 12 7 11` |
| <a id="cha33058"></a>`cha33058` | Baxter | `4 3 4 4 7 6`<br>`2 2 6 2 5 5`<br>`2 2 2 2 2 2` | `6 4 5 6 8 7`<br>`6 6 10 6 9 9`<br>`4 4 4 4 4 4` | `8 7 8 8 12 10`<br>`8 8 12 8 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha34057"></a>`cha34057` | Dan G | `3 3 6 7 4 6`<br>`3 5 5 2 5 5`<br>`2 2 2 2 2 2` | `5 5 7 9 6 7`<br>`7 9 9 6 9 9`<br>`4 4 4 4 4 4` | `8 8 9 11 10 10`<br>`9 11 11 8 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha35035"></a>`cha35035` | Crazy Legs | `4 6 3 5 4 4`<br>`4 4 7 4 4 9`<br>`2 2 9 2 8 8` | `6 8 7 8 6 6`<br>`8 8 11 8 8 13`<br>`6 6 13 6 12 12` | `8 10 10 10 10 8`<br>`10 10 13 10 10 15`<br>`8 8 15 8 14 14` |
| <a id="cha36032"></a>`cha36032` | Prodigy | `4 5 3 5 5 4`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `7 7 5 8 7 6`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `9 10 8 10 11 9`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha36033"></a>`cha36033` | Havoc | `4 3 3 6 5 3`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `6 5 7 9 7 5`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `9 8 10 11 11 7`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha37024"></a>`cha37024` | WC | `4 4 5 5 6 4`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `6 6 7 8 8 6`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `8 8 10 9 12 9`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha37030"></a>`cha37030` | Mack 10 | `5 5 2 5 5 3`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `8 8 6 8 7 5`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `10 10 9 9 10 7`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha38020"></a>`cha38020` | Sean Paul | `2 4 4 4 7 4`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `5 7 9 8 9 7`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `7 9 11 9 13 9`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha38038"></a>`cha38038` | Elephant Man | `4 5 5 5 5 4`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `6 8 8 8 7 7`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `9 10 10 10 10 9`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha39016"></a>`cha39016` | Banner | `6 2 3 7 6 3`<br>`8 8 4 6 1 5`<br>`2 2 2 2 2 2` | `9 5 5 11 9 6`<br>`12 12 8 10 5 9`<br>`4 4 4 4 4 4` | `12 7 8 13 12 8`<br>`14 14 10 12 7 11`<br>`6 6 6 6 6 6` |
| <a id="cha39018"></a>`cha39018` | Bonecrusher | `5 2 4 7 6 4`<br>`8 8 8 8 8 5`<br>`2 2 1 1 1 7` | `8 5 5 11 9 7`<br>`12 12 12 12 12 9`<br>`6 6 1 5 5 11` | `11 7 8 13 12 9`<br>`14 14 14 14 14 11`<br>`8 8 1 7 7 13` |
| <a id="cha40011"></a>`cha40011` | Magic | `5 4 5 7 8 4`<br>`8 8 4 6 5 5`<br>`5 5 4 9 8 5` | `7 6 5 11 11 7`<br>`12 12 8 10 9 9`<br>`9 9 8 13 12 9` | `10 9 8 13 15 10`<br>`14 14 10 12 11 11`<br>`11 11 10 15 14 11` |
| <a id="cha40012"></a>`cha40012` | Omar | `3 3 4 7 4 6`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `6 6 7 10 7 8`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `8 8 10 12 10 11`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha40015"></a>`cha40015` | Ice-T | `3 3 3 7 4 6`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `6 6 7 10 7 8`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `8 8 10 12 10 11`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha41025"></a>`cha41025` | Memphis Bleek | `4 3 4 4 7 3`<br>`8 8 6 1 1 5`<br>`2 2 1 1 1 7` | `6 4 5 6 9 5`<br>`12 12 10 5 5 9`<br>`6 6 1 5 5 11` | `8 6 7 8 12 7`<br>`14 14 12 7 7 11`<br>`8 8 1 7 7 13` |
| <a id="cha41031"></a>`cha41031` | Joe Budden | `4 3 4 4 7 3`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `5 5 6 6 8 4`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `7 7 8 8 12 7`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha41036"></a>`cha41036` | Comp | `6 4 3 6 5 4`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `7 5 4 9 6 6`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `10 8 6 10 10 8`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha41037"></a>`cha41037` | Fam Lay | `4 4 4 5 6 2`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `5 5 4 7 8 4`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `7 7 7 8 11 5`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha41039"></a>`cha41039` | Bless | `4 4 3 3 6 3`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `5 6 5 6 7 4`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `7 8 7 6 10 7`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha41040"></a>`cha41040` | Baby Chris | `3 4 4 4 6 3`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `4 5 4 6 7 4`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `6 7 6 6 10 6`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha42061"></a>`cha42061` | Rome | `5 3 2 4 8 5`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `7 5 7 8 11 8`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `10 7 9 9 14 10`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha43039"></a>`cha43039` | Bless | `4 6 4 3 7 5`<br>`2 2 8 2 6 8`<br>`2 2 2 2 2 2` | `7 8 7 7 9 8`<br>`6 6 12 6 10 12`<br>`4 4 4 4 4 4` | `9 11 9 8 13 10`<br>`8 8 14 8 12 14`<br>`6 6 6 6 6 6` |
| <a id="cha44033"></a>`cha44033` | Havoc | `4 3 6 7 5 4`<br>`2 2 9 2 8 8`<br>`2 2 1 1 1 7` | `7 6 8 10 8 7`<br>`6 6 13 6 12 12`<br>`6 6 1 5 5 11` | `9 8 11 12 11 9`<br>`8 8 15 8 14 14`<br>`8 8 1 7 7 13` |
| <a id="cha45029"></a>`cha45029` | Slick Rick | `4 3 4 7 6 5`<br>`7 3 5 6 4 7`<br>`6 6 6 6 6 6` | `7 6 7 10 8 8`<br>`11 7 9 10 8 11`<br>`8 8 8 8 8 8` | `9 8 9 12 12 10`<br>`13 9 11 12 10 13`<br>`10 10 10 10 10 10` |
| <a id="cha46014"></a>`cha46014` | NORE | `5 4 6 6 5 5`<br>`6 6 6 6 1 1`<br>`2 2 2 2 2 2` | `8 6 6 10 8 9`<br>`10 10 10 10 5 5`<br>`4 4 4 4 4 4` | `10 9 8 11 11 10`<br>`12 12 12 12 7 7`<br>`6 6 6 6 6 6` |
| <a id="cha46016"></a>`cha46016` | Banner | `5 4 4 6 5 4`<br>`2 2 9 2 8 8`<br>`2 2 1 1 1 7` | `7 6 6 10 7 7`<br>`6 6 13 6 12 12`<br>`6 6 1 5 5 11` | `10 8 9 11 10 9`<br>`8 8 15 8 14 14`<br>`8 8 1 7 7 13` |
| <a id="cha46018"></a>`cha46018` | Bonecrusher | `3 2 4 4 5 7`<br>`8 8 1 5 5 5`<br>`5 5 4 5 3 4` | `5 4 5 7 7 10`<br>`12 12 5 9 9 9`<br>`9 9 8 9 7 8` | `8 7 8 9 11 12`<br>`14 14 7 11 11 11`<br>`11 11 10 11 9 10` |
| <a id="cha46028"></a>`cha46028` | Bubba Sparxxx | `6 3 4 7 5 4`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `9 6 6 10 8 8`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `11 8 8 12 11 9`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha46032"></a>`cha46032` | Prodigy | `5 5 4 5 5 5`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `7 8 6 9 8 9`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `10 10 8 10 11 10`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha46042"></a>`cha46042` | Erick Sermon | `5 5 4 6 5 4`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `8 8 6 10 7 8`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `10 10 8 11 10 9`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha47034"></a>`cha47034` | Lil Flip | `4 4 4 4 9 6`<br>`2 2 9 2 8 8`<br>`9 3 7 2 5 5` | `7 7 9 8 12 10`<br>`6 6 13 6 12 12`<br>`13 7 11 6 9 9` | `10 9 11 10 15 12`<br>`8 8 15 8 14 14`<br>`15 9 13 8 11 11` |
| <a id="cha48040"></a>`cha48040` | Baby Chris | `4 6 2 4 8 5`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `6 9 7 7 11 8`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `8 11 10 9 14 9`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha49037"></a>`cha49037` | Fam Lay | `5 5 2 6 8 4`<br>`4 4 7 4 4 9`<br>`2 2 2 2 2 2` | `7 7 7 10 11 7`<br>`8 8 11 8 8 13`<br>`4 4 4 4 4 4` | `10 10 9 11 15 8`<br>`10 10 13 10 10 15`<br>`6 6 6 6 6 6` |
| <a id="cha50018"></a>`cha50018` | Bonecrusher | `6 3 3 8 7 6`<br>`5 5 4 9 8 5`<br>`8 8 1 5 5 5` | `8 5 6 12 9 9`<br>`9 9 8 13 12 9`<br>`12 12 5 9 9 9` | `11 7 8 14 13 11`<br>`11 11 10 15 14 11`<br>`14 14 7 11 11 11` |
| <a id="cha51024"></a>`cha51024` | WC | `4 4 5 5 7 6`<br>`4 4 7 4 4 9`<br>`6 6 6 2 2 1` | `7 7 8 9 9 9`<br>`8 8 11 8 8 13`<br>`10 10 10 6 6 5` | `9 9 11 10 13 11`<br>`10 10 13 10 10 15`<br>`12 12 12 8 8 7` |
| <a id="cha52041"></a>`cha52041` | Warren G | `3 3 6 6 7 6`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `6 6 9 10 10 9`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `8 8 12 12 14 11`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha53030"></a>`cha53030` | Mack 10 | `7 7 3 5 5 4`<br>`9 3 2 7 5 5`<br>`8 8 8 8 8 8` | `10 10 8 9 8 8`<br>`13 7 6 11 9 9`<br>`12 12 12 12 12 12` | `13 13 11 11 12 10`<br>`15 9 8 13 11 11`<br>`14 14 14 14 14 14` |
| <a id="cha54013"></a>`cha54013` | Xzibit | `3 7 6 8 7 4`<br>`8 8 6 1 6 5`<br>`2 2 1 1 1 7` | `6 10 8 12 10 8`<br>`12 12 10 5 10 9`<br>`6 6 1 5 5 11` | `9 13 11 15 14 10`<br>`14 14 12 7 12 11`<br>`8 8 1 7 7 13` |
| <a id="cha55060"></a>`cha55060` | Cruz | `6 3 6 5 8 4`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `9 6 7 9 11 8`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `12 8 10 11 15 9`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha56062"></a>`cha56062` | Solo | `5 3 5 6 6 7`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `7 6 7 10 8 11`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `10 8 10 12 12 13`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha57028"></a>`cha57028` | Bubba Sparxxx | `7 4 4 8 6 5`<br>`5 5 8 5 5 5`<br>`2 2 2 2 2 2` | `10 6 6 12 8 8`<br>`9 9 10 9 9 9`<br>`4 4 4 4 4 4` | `13 9 9 14 12 10`<br>`11 11 12 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha58016"></a>`cha58016` | Banner | `8 3 4 9 7 5`<br>`8 8 4 6 5 5`<br>`5 5 4 5 3 4` | `11 5 6 13 10 9`<br>`12 12 8 10 9 9`<br>`9 9 8 9 7 8` | `14 8 9 15 14 10`<br>`14 14 10 12 11 11`<br>`11 11 10 11 9 10` |
| <a id="cha59019"></a>`cha59019` | Capone | `4 5 5 5 9 4`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `7 8 9 9 12 7`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `10 11 12 11 15 9`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha59034"></a>`cha59034` | Lil Flip | `4 4 6 4 9 6`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `7 7 9 8 12 10`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `10 9 11 10 15 12`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha59041"></a>`cha59041` | Warren G | `3 3 5 6 7 6`<br>`8 8 6 1 6 5`<br>`2 2 2 2 2 2` | `6 6 9 10 10 9`<br>`12 12 10 5 10 9`<br>`4 4 4 4 4 4` | `8 8 12 12 14 11`<br>`14 14 12 7 12 11`<br>`6 6 6 6 6 6` |
| <a id="cha59054"></a>`cha59054` | Manny | `5 5 4 7 7 5`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `7 7 6 11 10 8`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `10 10 8 13 14 10`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha59064"></a>`cha59064` | Pockets | `4 4 5 4 8 5`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `7 7 9 7 11 9`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `10 10 12 9 15 11`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha60056"></a>`cha60056` | Bo | `3 4 7 9 9 5`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `5 7 8 13 12 9`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `8 9 11 15 15 10`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha61057"></a>`cha61057` | Dan G | `4 4 4 8 5 8`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `7 7 9 12 7 12`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `10 10 12 14 11 14`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha62038"></a>`cha62038` | Elephant Man | `5 7 3 6 5 6`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `8 10 10 10 8 10`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `11 13 13 12 12 12`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha63032"></a>`cha63032` | Prodigy | `6 7 4 6 6 6`<br>`4 4 7 4 4 9`<br>`2 2 3 1 1 5` | `9 10 7 11 9 11`<br>`8 8 11 8 8 13`<br>`6 6 7 5 5 3` | `12 13 10 13 13 13`<br>`10 10 13 10 10 15`<br>`8 8 9 7 7 1` |
| <a id="cha64055"></a>`cha64055` | Nyne | `5 4 6 5 6 7`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `8 7 9 9 9 11`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `11 10 12 11 12 12`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha64071"></a>`cha64071` | Skull | `7 3 4 8 6 5`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `10 5 7 12 9 9`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `13 8 10 14 13 11`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha65066"></a>`cha65066` | Chiang | `4 5 8 4 8 6`<br>`4 4 7 4 4 9`<br>`2 2 2 2 2 2` | `7 8 11 8 11 10`<br>`8 8 11 8 8 13`<br>`4 4 4 4 4 4` | `10 11 14 10 15 12`<br>`10 10 13 10 10 15`<br>`6 6 6 6 6 6` |
| <a id="cha65067"></a>`cha65067` | Masa | `6 7 5 7 5 4`<br>`8 8 6 1 6 5`<br>`2 2 1 1 9 7` | `9 10 8 11 8 8`<br>`12 12 10 5 10 9`<br>`6 6 5 5 13 11` | `12 14 11 13 12 10`<br>`14 14 12 7 12 11`<br>`8 8 7 7 15 13` |
| <a id="cha65073"></a>`cha65073` | Santos | `3 8 3 8 5 4`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `6 11 9 12 8 8`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `9 14 12 14 12 10`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha66017"></a>`cha66017` | Crack | `7 7 5 8 6 5`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `11 10 6 12 9 9`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `14 13 8 14 13 11`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha67012"></a>`cha67012` | Omar | `7 3 4 8 6 7`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `10 6 10 12 9 11`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `13 9 13 14 13 13`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha67015"></a>`cha67015` | Ice-T | `7 7 8 5 6 7`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `10 10 8 9 9 11`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `13 13 11 11 13 13`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha68072"></a>`cha68072` | Rollins | `7 7 9 8 9 5`<br>`9 9 9 9 9 9`<br>`9 3 7 2 5 5` | `10 10 8 12 12 9`<br>`13 13 13 13 13 13`<br>`13 7 11 6 9 9` | `13 13 11 14 15 11`<br>`15 15 15 15 15 15`<br>`15 9 13 8 11 11` |
| <a id="cha69063"></a>`cha69063` | House | `9 6 6 10 6 5`<br>`5 5 4 9 8 5`<br>`8 8 6 1 1 5` | `12 9 6 14 9 9`<br>`9 9 8 13 12 9`<br>`12 12 10 5 5 9` | `15 12 9 15 12 11`<br>`11 11 10 15 14 11`<br>`14 14 12 7 7 11` |
| <a id="cha70036"></a>`cha70036` | Comp | `9 5 7 9 6 7`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `12 8 6 13 9 11`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `15 11 9 15 13 13`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha71027"></a>`cha71027` | Freeway | `4 8 8 7 6 5`<br>`3 9 7 2 5 5`<br>`8 8 4 6 1 5` | `7 11 11 11 10 10`<br>`7 13 11 6 9 9`<br>`12 12 8 10 5 9` | `10 15 15 13 14 12`<br>`9 15 13 8 11 11`<br>`14 14 10 12 7 11` |
| <a id="cha72021"></a>`cha72021` | Ghostface Killlah | `9 6 3 9 7 4`<br>`2 2 3 1 1 5`<br>`4 4 7 4 4 9` | `12 9 7 14 10 8`<br>`6 6 7 5 5 3`<br>`8 8 11 8 8 13` | `16 12 10 15 15 10`<br>`8 8 9 7 7 1`<br>`10 10 13 10 10 15` |
| <a id="cha73014"></a>`cha73014` | NORE | `8 5 5 9 7 7`<br>`8 8 4 6 5 5`<br>`4 4 7 4 4 9` | `11 9 8 13 10 12`<br>`12 12 8 10 9 9`<br>`8 8 11 8 8 13` | `15 12 11 15 14 14`<br>`14 14 10 12 11 11`<br>`10 10 13 10 10 15` |
| <a id="cha74066"></a>`cha74066` | Chiang | `4 6 7 5 9 6`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `8 9 12 9 12 10`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `11 12 15 11 15 12`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha75074"></a>`cha75074` | Trick | `7 7 5 8 7 6`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `10 10 6 12 10 10`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `14 13 9 15 14 12`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha76025"></a>`cha76025` | Memphis Bleek | `7 4 8 5 11 6`<br>`2 2 9 2 8 8`<br>`2 2 1 1 9 7` | `10 7 9 10 14 10`<br>`6 6 13 6 12 12`<br>`6 6 5 5 13 11` | `13 10 12 12 15 13`<br>`8 8 15 8 14 14`<br>`8 8 7 7 15 13` |
| <a id="cha77019"></a>`cha77019` | Capone | `5 6 6 6 11 4`<br>`8 8 4 6 1 5`<br>`2 2 1 1 1 7` | `9 10 11 11 14 8`<br>`12 12 8 10 5 9`<br>`6 6 1 5 5 11` | `12 13 15 13 15 10`<br>`14 14 10 12 7 11`<br>`8 8 1 7 7 13` |
| <a id="cha78042"></a>`cha78042` | Erick Sermon | `7 7 6 8 6 5`<br>`6 6 6 6 1 5`<br>`5 5 5 5 5 5` | `10 10 7 12 9 9`<br>`10 10 10 10 5 3`<br>`9 9 9 9 9 9` | `13 13 10 14 12 11`<br>`12 12 12 12 7 1`<br>`11 11 11 11 11 11` |
| <a id="cha79064"></a>`cha79064` | Pockets | `5 5 7 4 10 6`<br>`7 7 7 7 7 7`<br>`2 2 1 1 9 7` | `8 8 11 8 13 10`<br>`9 9 9 9 9 9`<br>`6 6 5 5 13 11` | `11 11 14 10 15 12`<br>`11 11 11 11 11 11`<br>`8 8 7 7 15 13` |
| <a id="cha80031"></a>`cha80031` | Joe Budden | `6 5 3 5 10 5`<br>`7 7 7 7 7 7`<br>`2 2 1 1 9 7` | `9 8 10 10 13 10`<br>`9 9 9 9 9 9`<br>`6 6 5 5 13 11` | `12 11 13 12 15 12`<br>`11 11 11 11 11 11`<br>`8 8 7 7 15 13` |
| <a id="cha81022"></a>`cha81022` | Scarface | `6 6 6 7 10 7`<br>`6 6 15 6 6 15`<br>`2 2 1 1 9 7` | `9 9 7 11 13 11`<br>`10 10 15 6 6 15`<br>`6 6 5 5 13 11` | `12 12 10 13 15 13`<br>`12 12 15 8 8 15`<br>`8 8 7 7 15 13` |
| <a id="cha82004"></a>`cha82004` | Ludacris | `4 10 11 9 6 6`<br>`8 8 6 4 6 8`<br>`6 6 15 6 6 15` | `7 13 10 14 9 11`<br>`12 12 10 8 10 12`<br>`10 10 15 6 6 15` | `10 17 13 15 13 13`<br>`14 14 12 10 12 14`<br>`12 12 15 8 8 15` |
| <a id="cha83026"></a>`cha83026` | Flava Flav | `4 4 5 6 8 11`<br>`6 6 15 6 6 15`<br>`2 2 1 1 1 7` | `7 7 12 10 12 14`<br>`10 10 15 6 6 15`<br>`6 6 5 5 5 11` | `10 10 15 12 15 15`<br>`12 12 15 8 8 15`<br>`8 8 7 7 7 13` |
| <a id="cha84070"></a>`cha84070` | Teck | `5 6 11 10 11 5`<br>`6 6 15 6 6 15`<br>`5 5 4 2 2 4` | `8 9 9 15 15 9`<br>`10 10 15 6 6 15`<br>`9 9 8 6 6 8` | `12 13 13 15 15 12`<br>`12 12 15 8 8 15`<br>`11 11 10 8 8 10` |
| <a id="cha85010"></a>`cha85010` | Doc | `5 6 5 4 8 11`<br>`6 6 6 4 4 5`<br>`8 8 8 8 8 5` | `9 10 14 9 12 15`<br>`10 10 10 8 8 9`<br>`12 12 12 12 12 9` | `12 13 15 11 15 15`<br>`12 12 12 10 10 11`<br>`14 14 14 14 14 11` |
| <a id="cha86005"></a>`cha86005` | Blaze 3 | `13 13 7 7 10 14`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `11 12 8 8 9 15`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `10 13 8 7 10 14`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha86011"></a>`cha86011` | Magic | `7 5 9 10 11 7`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `10 8 7 15 15 11`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `13 11 9 15 15 13`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha86017"></a>`cha86017` | Crack | `9 8 8 9 7 6`<br>`7 7 7 7 7 7`<br>`2 2 2 2 2 2` | `13 12 7 14 10 10`<br>`9 9 9 9 9 9`<br>`4 4 4 4 4 4` | `15 15 9 15 14 12`<br>`11 11 11 11 11 11`<br>`6 6 6 6 6 6` |
| <a id="cha87008"></a>`cha87008` | Sticky 2 | `10 3 11 11 8 6`<br>`11 11 6 10 11 5`<br>`6 6 15 6 6 10` | `13 7 11 15 12 11`<br>`15 15 10 14 15 9`<br>`10 10 15 6 6 13` | `16 10 13 15 15 13`<br>`15 15 12 14 15 11`<br>`12 12 15 8 8 15` |
| <a id="cha88001"></a>`cha88001` | Crow | `9 9 9 9 15 9`<br>`9 9 9 9 9 9`<br>`2 2 3 1 1 5` | `10 10 13 12 13 10`<br>`13 13 13 13 13 13`<br>`6 6 7 5 5 3` | `13 10 10 13 15 12`<br>`15 15 15 15 15 15`<br>`8 8 9 7 7 1` |
| <a id="cha89011"></a>`cha89011` | Magic | `6 4 6 9 10 6`<br>`8 8 4 6 5 5`<br>`6 6 6 6 1 1` | `9 7 6 13 13 10`<br>`12 12 8 10 9 9`<br>`10 10 10 10 5 5` | `12 10 9 15 15 12`<br>`14 14 10 12 11 11`<br>`12 12 12 12 7 7` |
| <a id="cha90012"></a>`cha90012` | Omar | `11 9 4 12 13 10`<br>`9 9 9 9 9 9`<br>`2 2 2 2 2 2` | `10 6 10 11 11 10`<br>`11 11 10 7 7 9`<br>`4 4 4 4 4 4` | `10 8 9 10 12 9`<br>`13 13 12 9 9 11`<br>`6 6 6 6 6 6` |
| <a id="cha90015"></a>`cha90015` | Ice-T | `11 9 7 12 13 10`<br>`9 9 9 9 9 9`<br>`2 2 2 2 2 2` | `10 10 8 11 11 10`<br>`11 11 10 7 7 9`<br>`4 4 4 4 4 4` | `10 9 9 10 12 9`<br>`13 13 12 9 9 11`<br>`6 6 6 6 6 6` |

## Source and verification

The match index comes from the `Match` and `Character` records in `assets/djv2.sod`.
For each roster slot, the Story loader forms the profile number as `CoreID +
1000 × encounter variant`. The same rule uses the template variant for a pool
pick. Profile values come from the three `Attribute_list` difficulty sections
in `assets/ai/ai.viv`. In the retail executable, `0x000D6F79` selects the
Story profile name, `0x000C9110` loads its stat rows and fallback, and
`0x001B0EC0` applies the opening row before computing starting HP.

The offline comparison accounts for all 95 match records,
20 opponent pools with 64 listed candidates, and
117 dedicated Story profiles plus the generic fallback.
The archive also contains variant 46 profiles for Stingray and Snowman.
The retail `FFA3` draw pool lists six other fighters.
The Windows Normal playtest verified Trick’s opening row in stock Story and
on a seeded replacement. The remaining rows are read from the retail data.

| Source | SHA-256 |
| --- | --- |
| `assets/djv2.sod` | `90cc4655680e1f7c1c8ffb140eb81208648682259e5c68e4e8e8cf65b2c8a803` |
| `assets/ai/ai.viv` | `6b91192d87694b10fb00c4d4fd394b0826a6a8034dab909865a4cb4e55ceeb24` |
