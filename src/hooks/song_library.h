/* Custom songs: which music files there are and what the launcher's Songs page chose for them
 * (shared by the game and the game-free app). docs/custom-songs.md. */
#ifndef DEFJAM_SONG_LIBRARY_H
#define DEFJAM_SONG_LIBRARY_H

#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

#define SONG_LIBRARY_PATH 1024
#define SONG_LIBRARY_MAX  1024
#define SONG_BLAZIN_MAX   4096
/* Beatbox's shared shop list has 128 handles, including its end marker. */
#define SONG_BEATBOX_MAX 127
#define SONG_RETAIL_ROWS 32
#define SONG_STAGE_ROOM 256

typedef enum { SONG_MENU, SONG_STAGE, SONG_BLAZIN } SongPool;

typedef struct {
    char path[SONG_LIBRARY_PATH];   /* UTF-8 */
    char id[16];                    /* "u" + 8 hex digits of the path: the song's folder under music/ */
    int on;                         /* in the game (default) */
    char cue[24];                   /* Stage only: r:<retail id> or c:<custom id>; empty uses default */
} SongEntry;

/* Set overflow when another distinct file exists beyond max. */
int song_library_scan(const char *data_root, SongPool pool, SongEntry *out, int max, int *overflow);
int song_library_capacity(SongPool pool, int restored);
int song_library_save(const char *data_root, SongPool pool, const SongEntry *entries, int n);
void song_library_folder(const char *data_root, SongPool pool, char *out, size_t size);

typedef struct { const char *id, *label; } SongRetailCue;
/* One entry for each byte-distinct stock cue. The default is the first entry. */
const SongRetailCue *song_retail_cues(size_t *count);

#ifdef __cplusplus
}
#endif

#endif
