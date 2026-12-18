/* Songs in the profile's jukebox and the music playlist (song_store.c). */
#ifndef DEFJAM_SONG_STORE_H
#define DEFJAM_SONG_STORE_H

#include <stdint.h>

/* Before sub_00013340 (the song store is built; this = store, arguments on the stack). */
void song_store_before_build(uint32_t store);
void song_store_after_build(void);

/* Around sub_00014540 (a profile's saved block copied into manager B, this = B). */
void song_store_before_load(uint32_t manager);
void song_store_after_load(uint32_t manager);

/* Every front-end command, before the game handles it (the MemCard ones save). */
void song_store_on_funccall(const char *text);

/* In place of sub_00020C40 (shuffled = 0) / sub_00020D70 (shuffled = 1): builder is the
 * generated body. */
void song_store_build_playlist(void (*builder)(void), int shuffled);

/* In place of sub_0003CFF0 (SetMusicPlaylist); set is the generated body. */
void song_store_set_playlist(void (*set)(void));
/* Feed the existing music tick from the wider host playlist. */
void song_playlist_tick(void);
uint32_t song_playlist_count(void);
uint32_t song_playlist_shortcut_index(int skip, int hold);
void song_playlist_frontend_stop(void (*stop)(void));
void song_playlist_frontend_start(void);

/* After sub_0003CFF0 (the music playlist is built): a trace with RECOMP_SONGS_TRACE. */
void song_store_playlist_built(void);

/* The expanded Beatbox, with the original body used when no song was added. */
typedef enum {
    SONG_JUKEBOX_ENABLE, SONG_JUKEBOX_DISABLE, SONG_JUKEBOX_UP, SONG_JUKEBOX_DOWN
} SongJukeboxEdit;
void song_jukebox_build(void (*original)(void));
void song_jukebox_play(void (*original)(void));
void song_jukebox_edit(void (*original)(void), SongJukeboxEdit edit);

/* RECOMP_TEST_SONGS_ONLY (a test aid). */
void song_store_test_only(void);

/* The music engine's table of song names (entity, title, artist, album; 0xA0 bytes each),
 * which the game keeps in 36 fixed slots at 0x33EC98: in place of sub_00033590 (add a song,
 * cdecl entity, title, artist, album) and sub_00033630 (find one by entity, cdecl, returns
 * the entry or 0), and before sub_0003BE50 (its random pick when no entry is given). */
void song_info_add(void);
void song_info_find(void);
void song_info_before_random(void);

#endif
