# Custom songs

Open **Songs** in the launcher's Advanced view. Add MP3, FLAC, Ogg Vorbis or WAV files to the
appropriate folder inside your data folder. Subfolders work in each library.

| Folder | Where it plays |
| --- | --- |
| `songs` | Main menu, Crib and Beatbox. Menu tracks play their original mix in order. |
| `stage-songs` | Fights. Use the mix you want to hear during the match. |
| `blazin-loops` | Custom loops that you can assign to individual Stage songs. |

Your existing files and Beatbox choices carry over to the menu library. If you want a track in
both libraries, add a copy to each folder. The optional `[songs] folders` setting still adds
folders to the menu library. Files are converted when the game starts and cached in
`<data>/cache/songs`. The title, artist and album come from tags or the file name.

## Stage songs and Blazin’

A Stage song needs one audio file. Choose its cue under **Blazin’ loop** in the launcher's Stage
music list. Each Stage song starts with a retail cue selected. The list offers one choice for
each byte-distinct retail cue, identified by the songs that use it. To supply your own cue, add
its file to `blazin-loops`, select **Look for songs again**, then choose the file in the Stage
song's cue picker. Multiple Stage songs can use the same cue. If a cue file goes missing, the
game uses the retail default until the file is available again.

When the first fighter activates Blazin’, the game starts the cue and holds the Stage song's
place. When the last fighter leaves Blazin’, it replays the interrupted segment and continues
with the Stage track. Fight-intro and Blazin’ exit cues still play. Loading-screen music is
silent, with stage music prepared during the load.

Battle uses the custom Stage library when it has playable entries. Story preserves the
opponent-specific tracks and follows with your Stage library. An empty Stage library uses the
retail fight playlist. Each fight advances the starting point in your Stage library so more
tracks get heard in short matches.

## Library limits

| Library | Capacity |
| --- | --- |
| Menu, Crib and Beatbox | 127 tracks total, with 32 stock tracks and up to 94 custom tracks while the restored 2Pac track is enabled. Turn off the restored track to make room for a 95th custom track. All 127 can be enabled at once. |
| Stage | 256 custom tracks, plus the opponent-specific tracks that open Story fights. |
| Blazin’ | 4,096 selectable custom cue files. Each Stage track uses one cue, and several tracks can share a cue. |

Existing disabled tracks stay disabled. You can switch them on in Beatbox or in the launcher.
The first start with a large library can spend more time converting new audio. Later starts
reuse the converted files in the song cache.

## Next song, song from the start

Any song, the game's or yours, in the menus and in fights:

| | Pad | Keyboard |
|---|---|---|
| Next song | hold the right stick in (R3), press D-pad right | F8 |
| The song from its start | hold the right stick in (R3), press D-pad left | F7 |

The game does not use the stick clicks, so holding R3 changes nothing else; the D-pad press does
reach the game as well (in a menu it moves the cursor one step). The shortcuts act as the game
does when a song ends, so the song banner shows the new song. In a Story fight, "next song" moves
on from the opponent's own song to the applicable fight playlist. Change or turn them off on the launcher's
Songs page (Shortcuts) or in [`[songs]`](settings-reference.md).

Settings: [`[songs]`](settings-reference.md). How it works: [research notes](research/custom-songs.md).
