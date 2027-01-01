# Campaign packages

This describes the package and launcher interface under development. Installing a definition
and validating its content are separate from running a campaign in Story mode.

## Author a campaign

Put one UTF-8 file named `campaign.json` inside a ZIP folder named for your campaign ID.
Keep it under 256 KiB. Choose a stable lowercase ID using letters, digits and single hyphens.
Use that ID for the folder and catalogue entry across releases. The host reserves `ffny`
and `djtt`. Changing an installed campaign's adapter requires a separate identity.

Here is a synthetic `harbor/campaign.json` for testing the manager. The opponent and venue
names are illustrative. Runtime preparation must match these keys to its own supported roster
and locations.

```json
{
  "schema": 1,
  "id": "harbor",
  "name": "Harbor Cup",
  "version": "1.0.0",
  "adapter": "story-v1",
  "data": {
    "start": "pier",
    "fights": {
      "pier": {
        "title": "At the pier",
        "opponent": "rival",
        "venue": "dock",
        "win": "final",
        "loss": "retry"
      },
      "final": {
        "title": "Final",
        "opponent": "champion",
        "venue": "gym",
        "win": "end",
        "loss": "pier"
      }
    }
  }
}
```

The `story-v1` adapter accepts 1 to 256 fights. Both results can lead to another fight
or to `end`. A loss can also lead to `retry`. Every fight must be reachable from `start`,
and a series of wins must always reach an ending. The host validates these rules before
changing an installation. Packages cannot provide code, menu commands, paths or extra files.

For [Thunderstore distribution](mod-manager.md#thunderstore-packages), add the usual storefront
files at the ZIP root. The signed catalogue must declare `campaigns-v1`, the adapter capability
such as `campaign-story-v1`, and `thunderstore-zip-v1`. Use the same release number in the
campaign, catalogue and storefront. The manager also accepts a local ZIP without storefront files.

## The Takeover

The `takeover-v1` adapter uses ID `djtt`, capability `campaign-takeover-v1` and the data
object `{"edition":"usa"}`. The player selects their own supported USA ISO in the Campaigns
tab. The helper verifies the entire image before extracting selected files to the local data
cache. It verifies the resulting inventory and each file before activation. The original disc
image stays in place. Keep disc files, executable bytes, dialogue, converted media, generated
archives, save data and caches out of both the package and source control.

## Host adapter integration

Use `campaign_pack.load(folder)` to read a validated definition. For `story-v1`,
construct `StoryRuntime(definition, roster, venues, progress_root)` from
`scripts/story_v1_runtime.py` using host-owned ID maps and a profile-specific
directory. `next_match()` returns a match plan or `None` at the end. Pass the
same plan and the observed `win` or `loss` to `resolve_match`. Progress is
isolated by profile, campaign ID, version and graph. The native Story picker
and engine dispatch for third-party graphs are still in development.

The Takeover worker and its interpreter come from the installed game.
Enabling Takeover prepares private scenes, speech and venues under the data
directory. Disabling retains the local installation and campaign saves.
The packaged narration decoder requires macOS 12 or later. The normal game
remains compatible with macOS 11. Developers can supply an absolute compatible
decoder path through `RECOMP_DJTT_FFMPEG`. Converted speech must match the
accepted frame counts and checksums.
