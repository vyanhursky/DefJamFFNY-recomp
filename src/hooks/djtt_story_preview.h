#ifndef DJTT_STORY_PREVIEW_H
#define DJTT_STORY_PREVIEW_H
#include <stddef.h>

typedef struct DjttStoryPreview {
    char title[192];
    char subtitle[192];
    char body[4096];
    int compact;
    int interactive;
    char page_token[65];
    int selection_count;
    int selection_maximum;
    char selection_labels[9][64];
    int picture_width;
    int picture_height;
    int narration_scene;
    int fighter_count;
    char fighter_labels[32][64];
    int narration_voice;
    int portrait;
    char media_sha256[65];
    char voice_sha256[65];
    char typeface_sha256[65]; /* Optional inert source glyph bundle. */
    int menu; /* Generic single-row choice; no fighter or campaign semantics. */
    int dialogue; /* Opt-in source-side comic panel. */
    int dialogue_side;
    char conversation_token[65];
    int input_guard; /* Noninteractive automated menu setup; block live host input. */
    int source_phone; /* 1 inbox, 2 message; presentation only. */
    int phone_messages;
    int phone_position;
    int phone_portrait;
    int phone_read[16]; /* -1 navigation, 0 unread, 1 read. */
    char phone_left[16][64];
    char phone_right[16][64];
    int source_map; /* 1 legacy, 2 source navigation, 3 selected source paper logos. */
    int map_kind[32]; /* 0 venue, 1 Crib, 2 page, 3 required story. */
    int map_x[32], map_y[32]; /* Original1024-unit city coordinates. */
    char map_borough[32][64];
    int source_crib; /* Only after a guarded native3D Crib load. */
    int crib_icon[6];
    int source_dialogue; /* Source paper, explicit current/previous panels. */
    int dialogue_active_portrait,dialogue_previous_portrait,dialogue_background;
    int dialogue_previous;
    char dialogue_previous_body[512];
    int map_initial,map_area_shops[5],map_area[32],map_links[32][4]; /* DJTW2: links1..count,0 means none. */
    int source_results,result_count; /* Presentation-only receipt rows; no credit. */
    char result_labels[8][64],result_values[8][32];
} DjttStoryPreview;

/* Bounded research card, or a page with an opaque confirmation token.
 * No executable commands, guest pointers or campaign writes. */
int djtt_story_preview_load(const char *path, DjttStoryPreview *out);
/* A UI confirmation writes only this page's opaque token into the explicitly
 * configured private directory. No guest actions or campaign credit. */
int djtt_story_preview_confirm(const DjttStoryPreview *page,const char *directory);

/* Bounded row-bitmask only; the controller maps rows to donor roster IDs. */
int djtt_story_preview_choose(const DjttStoryPreview *page,const char *directory,unsigned mask);

/* Single fighter row, including row0 for the created fighter. */
int djtt_story_preview_pick(const DjttStoryPreview *page,const char *directory,unsigned row);

/* Test-only request for a real Enter event; never writes an ACK. */
int djtt_story_preview_input_requested(const DjttStoryPreview *page,const char *directory);
/* Test-only crew Toggle request; caller must gate/consume the normal UI key. */
int djtt_story_preview_toggle_requested(const DjttStoryPreview *page,const char *directory);

/* Test-only host navigation, sequence1..64; returns1Down/2Up/3Left/4Right/5PreviousArea/6NextArea/7Back. */
int djtt_story_preview_navigation_requested(const DjttStoryPreview *page,const char *directory,unsigned sequence);

/* Read exact bounded RGBA pixels from the token-named sibling of this card. */
int djtt_story_preview_read_picture(const char *card,const DjttStoryPreview *page,void *pixels,size_t capacity);

typedef struct DjttTypeface {
    float height[2];
    float glyphs[2][128][5]; /* u0/v0/u1/v1/advance; -1 advance = absent. */
} DjttTypeface;
int djtt_story_preview_read_typeface(const char *card,const DjttStoryPreview *page,
    DjttTypeface *out,void *pixels,size_t capacity);

#endif
