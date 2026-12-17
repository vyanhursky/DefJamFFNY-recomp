# Fighter cache retention audit for #247

The Fighter compiler keeps reusable outputs by content identity. A directory missing from the current manifest can still belong to an authenticated cache receipt, a prior launch, an installed pack rollback, or a selected texture pack. A receipt count also understates the number of outputs when validation writes caches without publishing a Play manifest.

## References to retain

| Data | Producer and consumers | Retention implication |
| --- | --- | --- |
| `mod-manager/fighter-cache/<hash>` | `fighter_packages.build` compiles the native database, bindings, and resources. `fighter_manifest.write` publishes their paths under `[environment]` and tracks input files. | Preserve files referenced by the current manifest and each retained authenticated receipt. Pack validation can generate a cache before Play publishes it. |
| `mod-manager/fighter-ui-cache/<hash>` | `fighter_presentation.prepare_portraits` builds screens. `VerifiedCache` stores the screens identity alongside the native output identity. | Follow both sides of each retained receipt. Multiple requests can share native or screens output. |
| `mod-manager/fighter-verified-cache/<request>.json` and its authentication key | `VerifiedCache` authenticates the receipt before resolving its output paths. A missing output directory is a cache miss. A changed file in a present output is an error. | Future retention should remove whole generations under the cache lock. Partially deleting a retained output makes a subsequent Play fail validation. |
| `mods/fighter-ui-<hash>` | `fighter_ui_hd.stage` derives the name from the native report's `portrait_hd_files`. The Play manifest names its active pack. The texture loader also accepts explicitly selected pack names. | Read the native reports and texture references before deciding that a generated directory is unreferenced. The prefix alone gives no proof of ownership or reachability. |
| `mod-manager/rollback` and `mod-manager/fighter-profiles` | The manager uses installed rollback receipts. `fighter_migrate` still reads `fighter-profiles/head.json` when a player upgrades across releases. | Keep rollback inputs and migration data. Release age gives no evidence that a profile can be removed. |

Current setup/runtime source has no writer for `fighter-session-*.ini` or `mod-manager/fighter-sessions`. Leave existing copies available until their contents and migration status can be established.

## Apple Silicon inventory

The read-only audit used two disposable copies that had completed Play with a managed fighter pack. The second copy also had a language pack active. The audit checked each receipt's HMAC, resolved the manifest's native and screens paths, and derived generated UI folder identities from the retained native reports. The two roots share a starting snapshot, so the counts describe each root independently.

| Disposable root | Native outputs | Screens outputs | Authenticated requests | Distinct native/screens receipt targets | Generated UI folders | UI folders reachable from native reports |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fighter pack | 2 | 3 | 2 | 1 / 1 | 2 | 2 |
| Fighter and language packs | 2 | 3 | 3 | 1 / 1 | 2 | 2 |

Each manifest named one active UI folder. Each root also held one native output and two screens outputs outside the authenticated request graph. The manifest records the current launch and the manager does not record the previous launch generation. The audit therefore found no UI deletion candidate and left the extra native and screens outputs unclassified.

## Prerequisites for cleanup

- Record both the current and previous launch references at manifest publication. A failed or interrupted build must leave the last usable references intact.
- Include authenticated receipt references, both launch generations, and installed or rollback texture selections. Treat incomplete or invalid metadata as a reason to keep the entry.
- Recheck reachability before removing whole generated entries while holding the manager, runtime, and cache locks in their existing order. A running game holds the shared runtime lock, including when the preparation helper is publishing a new manifest. Keep destructive maintenance out of that helper path.
