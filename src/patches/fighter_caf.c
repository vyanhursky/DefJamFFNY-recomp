/* Retail CAF recipe adapter. Own-dump resources, original assembly and cleanup.
 * No profile import: compiler-owned records contain selections/training only. */
#include "fighter_config.h"
#include "fighter_caf.h"
#include "hooks/fighter_keys.h"
#include "fighter_runtime.h"
#include "fighter_fatal.h"
#include "fighter_motion.h"
#include "fighter_caf_face.h"
#include "fighter_caf_hd.h"
#include "fighter_caf_layout.h"
#include "hooks/guest_call.h"
#include "hooks/mod_sha256.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define CAF_MAX_ROWS (16384u*3u) /* 16384 fighters, three outfits each */
#define EXTRA_MAX (16u*1024u*1024u)
static uint32_t s_menu_selection[4],s_menu_outfit[4];
static uint8_t *s_extras;
static uint32_t s_extra_count;
static uint8_t *s_rows;
static uint32_t s_count;
static uint32_t s_profile_workspace;
static uint32_t s_contexts[4];
static uint32_t s_service;
static const uint8_t *s_recipes[4];
static uint8_t s_story_rows[4][CAF_ROW_STRIDE];
static uint32_t s_story_profiles[4];
static uint32_t s_finisher_before[4][4],s_finisher_applied[4][4];
static uint8_t s_finisher_live[4];
extern void sub_00063720(void), sub_00062850(void);
extern void sub_00062A00(void), sub_00063770(void);
extern void sub_00097D90(void), sub_00097DD0(void);
extern void sub_00064170(void), sub_0001EE80(void), sub_000296B0(void), sub_0003E170_gen(void);
extern void sub_00092BE0(void), sub_001DE887(void), sub_00098270(void);
extern void sub_0001E8F0(void);
extern void sub_0001E410_gen(void);
static uint32_t word(const uint8_t *p) { return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24; }
static void stop(const char *why) { defjam_fighter_fatal("CAF",why); }
static uint32_t row_outfit(const uint8_t *row) { return word(row+CAF_ROW_OUTFIT); }
static const uint8_t *recipe_row(uint32_t selection,uint32_t outfit) {
    for(uint32_t i=0;i<s_count;++i) {
        const uint8_t *row=s_rows+i*CAF_ROW_STRIDE;
        if(word(row+CAF_ROW_SELECTION)==selection && row_outfit(row)==outfit) return row;
    }
    return NULL;
}
uint32_t defjam_fighter_caf_selection(uint32_t participant) {
    return participant<4 && s_service && s_recipes[participant]?word(s_recipes[participant]+CAF_ROW_SELECTION):0;
}
void defjam_fighter_caf_menu_clear(uint32_t participant) {
    for(unsigned i=0;i<4;++i) if(participant==UINT32_MAX || participant==i) {s_menu_selection[i]=0;s_menu_outfit[i]=0;}
}
int defjam_fighter_caf_outfit(uint32_t participant,uint32_t selection,uint32_t outfit) {
    if(participant>=4 || !recipe_row(selection,outfit)) return 0;
    s_menu_selection[participant]=selection;s_menu_outfit[participant]=outfit;
    fprintf(stderr,"[FIGHTERS] outfit participant=%u logical=%u index=%u\n",participant,selection,outfit);
    return 1;
}
/* The outfit the participant confirmed for this fighter. A fighter reaches match setup without a
 * confirmation on routes that never run the clothing selector (random and CPU picks, a re-bind after
 * backing out); those play the default outfit, index 0. */
static uint32_t confirmed_outfit(uint32_t participant,uint32_t selection) {
    return participant<4 && s_menu_selection[participant]==selection?s_menu_outfit[participant]:0;
}
uint32_t defjam_fighter_caf_presentation(uint32_t participant,uint32_t selection) {
    uint32_t index=confirmed_outfit(participant,selection);
    const uint8_t *row=recipe_row(selection,index);
    return row?word(row+CAF_ROW_ALIAS):selection;
}
/* The extras section: count rows, then 256x256 RGBA atlas blocks. Atlas offsets count from the section start. */
static int extras_valid(const uint8_t *data,size_t size,uint32_t count) {
    if(size>EXTRA_MAX || !count || count>CAF_MAX_ROWS) return 0;
    size_t base=(size_t)count*CAF_EXTRA_STRIDE;
    if(base>size || (size-base)%CAF_ATLAS_BYTES) return 0;
    size_t blocks=(size-base)/CAF_ATLAS_BYTES;
    if(blocks>64) return 0;
    uint8_t used[64]={0};
    for(uint32_t i=0;i<count;++i) {
        const uint8_t *row=data+(size_t)i*CAF_EXTRA_STRIDE;
        uint32_t index=word(row+CAF_EXTRA_OUTFIT);
        if(!recipe_row(word(row+CAF_EXTRA_SELECTION),index) || word(row+CAF_EXTRA_HAS_FINISHERS)>1) return 0;
        for(uint32_t j=0;j<i;++j) {
            const uint8_t *before=data+(size_t)j*CAF_EXTRA_STRIDE;
            if(word(before+CAF_EXTRA_SELECTION)==word(row+CAF_EXTRA_SELECTION) && word(before+CAF_EXTRA_OUTFIT)==index) return 0;
            /* Every outfit of one fighter shares its finisher choices. */
            if(word(before+CAF_EXTRA_SELECTION)==word(row+CAF_EXTRA_SELECTION)
                && memcmp(before+CAF_EXTRA_HAS_FINISHERS,row+CAF_EXTRA_HAS_FINISHERS,4u+4u*CAF_EXTRA_FINISHER_COUNT)) return 0;
        }
        for(unsigned j=0;j<CAF_EXTRA_FINISHER_COUNT;++j) {
            uint32_t choice=word(row+CAF_EXTRA_FINISHER_AT(j));
            if(choice>81 || (!word(row+CAF_EXTRA_HAS_FINISHERS) && choice)) return 0;
        }
        for(unsigned j=0;j<CAF_EXTRA_ATLAS_COUNT;++j) {
            uint32_t offset=word(row+CAF_EXTRA_ATLAS_AT(j));
            if(!offset) continue;
            if(offset<base || (offset-base)%CAF_ATLAS_BYTES || offset>size || CAF_ATLAS_BYTES>size-offset) return 0;
            size_t block=(offset-base)/CAF_ATLAS_BYTES;
            if(block>=blocks) return 0;
            used[block]=1;
        }
    }
    for(size_t i=0;i<blocks;++i) if(!used[i]) return 0;
    return 1;
}
static const uint8_t *extra_row(uint32_t selection,uint32_t outfit) {
    for(uint32_t i=0;i<s_extra_count;++i) {
        const uint8_t *row=s_extras+(size_t)i*CAF_EXTRA_STRIDE;
        if(word(row+CAF_EXTRA_SELECTION)==selection && word(row+CAF_EXTRA_OUTFIT)==outfit) return row;
    }
    return NULL;
}
static int guest_span(uint32_t pointer,uint32_t bytes) {
    uint32_t offset=pointer>=0x80000000u?pointer-0x80000000u:pointer;
    return offset>=0x10000u && offset<0x4000000u && bytes<=0x4000000u-offset;
}
static uint32_t swizzle8(uint32_t value) {
    value=(value|(value<<4))&0x0F0Fu;
    value=(value|(value<<2))&0x3333u;
    return (value|(value<<1))&0x5555u;
}
static void apply_atlases(uint32_t visual,const uint8_t *extra) {
    if(!extra) return;
    uint32_t originals[6]={0},changed=0;
    for(unsigned atlas=0;atlas<CAF_EXTRA_ATLAS_COUNT;++atlas) {
        uint32_t offset=word(extra+CAF_EXTRA_ATLAS_AT(atlas));
        if(!offset) continue;
        uint32_t original=MEM32(visual+0xA234+atlas*4);
        if(!guest_span(original,16) || MEM16(original+4)!=256 || MEM16(original+6)!=256)
            stop("declared atlas has no original 256x256 native bitmap");
        /* 92BE0 makes the same owned 32-bit bitmap used by the retail
         * compositor. Borrowed base resources at A24C remain immutable. */
        uint32_t args[]={original,0x7D},bitmap=guest_call(sub_00092BE0,0,2,args);
        if(!guest_span(bitmap,16) || bitmap==original || MEM8(bitmap)!=0x7D
            || MEM16(bitmap+4)!=256 || MEM16(bitmap+6)!=256) stop("native RGBA atlas conversion failed");
        uint32_t pixels=bitmap+16;
        if(MEM32(bitmap+12)&0x1000u) pixels=bitmap+MEM32(bitmap+16);
        if(!guest_span(pixels,CAF_ATLAS_BYTES)) stop("native atlas pixels exceed guest memory");
        uint8_t *target=(uint8_t *)XBOX_PTR(pixels);
        const uint8_t *source=s_extras+offset;
        for(uint32_t pixel=0;pixel<256u*256u;++pixel) {
            /* Native conversion retains the FSH 0x2000 Morton layout flag.
             * PNG rows are linear. Keep alpha at its original native address. */
            uint32_t destination=(MEM32(bitmap+12)&0x2000u)
                ? swizzle8(pixel&255u)|(swizzle8(pixel>>8)<<1) : pixel;
            memcpy(target+destination*4,source+pixel*4,3);
        }
        originals[atlas]=original;MEM32(visual+0xA234+atlas*4)=bitmap;++changed;
        fprintf(stderr,"[FIGHTERS] CAF RGB atlas logical=%u slot=%u bitmap=%08X original-alpha=held\n",word(extra+CAF_EXTRA_SELECTION),atlas,bitmap);
    }
    if(!changed) return;
    /* Rebind cp_a..cp_d after replacing this visual's bitmap pointers, before
     * any frame uses it. This is context-local, never a global hash override. */
    guest_call(sub_00098270,visual,0,NULL);
    for(unsigned atlas=0;atlas<6;++atlas) if(originals[atlas] && originals[atlas]!=MEM32(visual+0xA24C+atlas*4)) {
        uint32_t args[]={originals[atlas]};guest_call(sub_001DE887,0,1,args);
    }
}
/* Restore only our last write. A native profile initializer may already own
 * this matrix again; never overwrite values it has installed since then. */
static void restore_finishers(void) {
    for(unsigned slot=0;slot<4;++slot) if(s_finisher_live[slot]) {
        int owned=1;
        for(unsigned i=0;i<4;++i) if(MEM32(0x3B9288u+slot*16+i*4)!=s_finisher_applied[slot][i]) owned=0;
        if(owned) for(unsigned i=0;i<4;++i) MEM32(0x3B9288u+slot*16+i*4)=s_finisher_before[slot][i];
        s_finisher_live[slot]=0;
    }
}
void defjam_fighter_caf_finishers(void) {
    for(unsigned slot=0;slot<4;++slot) {
        if(!s_recipes[slot]) continue;
        int standalone_appearance=s_recipes[slot][CAF_ROW_FLAGS]&CAF_FLAG_STANDALONE_APPEARANCE;
        if(!standalone_appearance && !s_contexts[slot]) continue;
        const uint8_t *extra=extra_row(word(s_recipes[slot]+CAF_ROW_SELECTION),row_outfit(s_recipes[slot]));
        int story=s_story_profiles[slot]!=0;
        if(!story && (!extra || !word(extra+CAF_EXTRA_HAS_FINISHERS))) continue;
        uint32_t context;
        if(story) {
            context=s_contexts[slot];
            if(!MEM8(context) || !MEM8(context+1) || !MEM32(context+8))stop("Story CAF context was not assembled by its native loader");
        } else if(!standalone_appearance && (!s_service || !defjam_fighter_caf_context(s_service,slot,&context)))
            stop("finisher CAF context is no longer active");
        uint32_t actor=0x3B92E0u+slot*0x12E8u;
        if(MEM32(actor+0x28)==UINT32_MAX || MEM32(actor+0x2C)+1!=word(s_recipes[slot]+CAF_ROW_CORE))
            stop("finisher actor differs from its CAF participant");
        int owned=s_finisher_live[slot];uint32_t choices[4];
        for(unsigned i=0;i<4;++i) if(MEM32(0x3B9288u+slot*16+i*4)!=s_finisher_applied[slot][i]) owned=0;
        for(unsigned choice=0;choice<4;++choice) {
            uint32_t address=0x3B9288u+slot*16+choice*4;
            uint32_t value=story?MEM32(address):word(extra+CAF_EXTRA_FINISHER_AT(choice));
            choices[choice]=value;
            if(value>=82) {
                /* A standalone sidecar is validated against the pool when it loads, so only a profile's own
                 * matrix can get here. Leave that choice to the original loader instead of stopping. */
                if(!story)stop("CAF finisher choice exceeds the original move pool");
                fprintf(stderr,"[FIGHTERS] Story CAF finisher choice %u of participant=%u is outside the original move pool; left to the original loader\n",choice,slot);
                continue;
            }
            if(!story) {
                if(!owned) s_finisher_before[slot][choice]=MEM32(address);
                s_finisher_applied[slot][choice]=value;
                MEM32(address)=value;
            }
            /* Original 1A8180 copies the profile matrix only for CAF cores.
             * Retail motion cores still need the CAF's four chosen moves. */
            MEM32(actor+0xbb8+choice*4)=value;
        }
        if(!story)s_finisher_live[slot]=1;
        fprintf(stderr,"[FIGHTERS] CAF finisher choices slot=%u: %u,%u,%u,%u\n",slot,
            choices[0],choices[1],choices[2],choices[3]);
        if(story) {
            /* Actor/WPAR initialization has consumed the requested retail core.
             * Subsequent model/intro/presentation gates still identify this as
             * the player's CAF. Keep that config identity independent of the
             * live actor's motion core and the saved Battle moveset byte. */
            MEM32(s_service+0x168+slot*4)=word(s_recipes[slot]+CAF_ROW_VOICE);
            fprintf(stderr,"[FIGHTERS] Story CAF presentation participant=%u career=%u motion=%u\n",slot,word(s_recipes[slot]+CAF_ROW_VOICE),MEM32(actor+0x2c)+1);
        }
    }
}
static int recipes_valid(const uint8_t *data,uint32_t count) {
    int valid=count && count<=CAF_MAX_ROWS;
    for (uint32_t i=0;valid && i<count;++i) {
        const uint8_t *row=data+(size_t)i*CAF_ROW_STRIDE;
        uint32_t core=word(row+CAF_ROW_CORE),styles=word(row+CAF_ROW_STYLE_COUNT);
        /* A retail moveset borrows a retail core; every other row is one of the 55 CAF style combinations. */
        uint8_t flags=row[CAF_ROW_FLAGS];
        int retail=flags&CAF_FLAG_RETAIL_MOVESET;
        valid=word(row+CAF_ROW_SELECTION)>=DEFJAM_FIGHTER_LOGICAL_FIRST && (retail?(core>=1&&core<=86):(core>=87&&core<=141)) && styles>=1 && styles<=CAF_ROW_STYLE_COUNT_MAX
            && word(row+CAF_ROW_VALUE_AT(0))<6 && word(row+CAF_ROW_VALUE_AT(1))<=36
            && word(row+CAF_ROW_VALUE_AT(5))>=1 && word(row+CAF_ROW_VALUE_AT(5))<=8;
        for (unsigned j=0;j<CAF_ROW_TRAINING_COUNT;++j) if (word(row+CAF_ROW_TRAINING_AT(j))>50u) valid=0;
        for (unsigned j=0;j<CAF_ROW_STYLE_COUNT_MAX;++j)
            if (row[CAF_ROW_STYLE_AT(j)]!=(j<styles?row[CAF_ROW_STYLE_AT(j)]:255) || (j<styles&&row[CAF_ROW_STYLE_AT(j)]>4)) valid=0;
        uint32_t index=word(row+CAF_ROW_OUTFIT),alias=word(row+CAF_ROW_ALIAS),previous=UINT32_MAX;
        if(index>2 || alias<DEFJAM_FIGHTER_LOGICAL_FIRST || alias>0x7FFFFFFEu || (!index && alias!=word(row+CAF_ROW_SELECTION))) valid=0;
        for (uint32_t j=0;j<i;++j) {
            const uint8_t *before=data+(size_t)j*CAF_ROW_STRIDE;
            if(word(before+CAF_ROW_ALIAS)==alias) valid=0;
            if(word(before+CAF_ROW_SELECTION)==word(row+CAF_ROW_SELECTION)) {
                uint32_t old_index=word(before+CAF_ROW_OUTFIT);
                /* Outfits of one fighter follow each other in order and differ only in appearance. */
                if(old_index>=index || memcmp(before+CAF_ROW_CORE,row+CAF_ROW_CORE,CAF_ROW_VALUES-CAF_ROW_CORE)
                    || memcmp(before+CAF_ROW_STYLES,row+CAF_ROW_STYLES,CAF_ROW_OUTFIT-CAF_ROW_STYLES)) valid=0;
                previous=old_index;
            }
        }
        if(index && previous!=index-1) valid=0;
        if(flags>(CAF_FLAG_RETAIL_MOVESET|CAF_FLAG_STANDALONE_APPEARANCE)
            || ((flags&CAF_FLAG_STANDALONE_APPEARANCE) && (index || !row[CAF_ROW_FINAL_STATS]))
            || row[CAF_ROW_FINAL_STATS]>1 || row[CAF_ROW_CHARISMA]>50
            || (!row[CAF_ROW_FINAL_STATS] && row[CAF_ROW_CHARISMA])) valid=0;
        if(word(row+CAF_ROW_VOICE)<1 || word(row+CAF_ROW_VOICE)>86) valid=0;
    }
    return valid;
}
static uint8_t *read_container(const char *path,size_t *size) {
    FILE *file;
#if defined(_WIN32)
    wchar_t wide[2048];if (!MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,path,-1,wide,2048)) return NULL;
    file=_wfopen(wide,L"rb");
#else
    file=fopen(path,"rb");
#endif
    if (!file) return NULL;
    /* Size the buffer from the file: the container may carry up to 128 MiB of HD pixels, but most are a few MB. */
    if (fseek(file,0,SEEK_END)) {fclose(file);return NULL;}
    long length=ftell(file);
    if (length<(long)CAF_CONTAINER_HEADER_BYTES || (unsigned long)length>CAF_CONTAINER_MAX_BYTES || fseek(file,0,SEEK_SET)) {fclose(file);return NULL;}
    uint8_t *data=(uint8_t *)malloc((size_t)length);
    if (!data) {fclose(file);return NULL;}
    *size=fread(data,1,(size_t)length,file);
    int bad=ferror(file) || *size!=(size_t)length;fclose(file);
    if (bad) {free(data);return NULL;}
    return data;
}
/* The header must describe sections that tile the file exactly: header, recipes, extras, hd, faces. */
int defjam_fighter_caf_container(const uint8_t *data,size_t size,CafContainer *out) {
    if(size<CAF_CONTAINER_HEADER_BYTES || size>CAF_CONTAINER_MAX_BYTES || memcmp(data,CAF_CONTAINER_MAGIC,4) || (word(data+4)!=CAF_CONTAINER_VERSION && word(data+4)!=CAF_CONTAINER_NORMAL_VERSION && word(data+4)!=3)) return 0;
    CafContainer c={word(data+CAF_HEADER_RECIPE_COUNT),word(data+CAF_HEADER_EXTRAS_COUNT),word(data+CAF_HEADER_EXTRAS_BYTES),
        word(data+CAF_HEADER_HD_COUNT),word(data+CAF_HEADER_HD_BYTES),word(data+CAF_HEADER_FACES_COUNT),0,0};
    if(word(data+4)==CAF_CONTAINER_NORMAL_VERSION || word(data+4)==3) {
        c.normals_count=word(data+CAF_HEADER_NORMALS_COUNT);c.normals_bytes=word(data+CAF_HEADER_NORMALS_BYTES);
        if(!c.normals_count || c.normals_count>CAF_MAX_ROWS || c.normals_bytes!=(size_t)c.normals_count*CAF_NORMAL_STRIDE)return 0;
    } else if(word(data+52)||word(data+56)||word(data+60))return 0;
    if(!c.recipe_count || c.recipe_count>CAF_MAX_ROWS || c.extras_count>CAF_MAX_ROWS || c.extras_bytes>EXTRA_MAX || (!c.extras_count && c.extras_bytes) || (c.extras_count && !c.extras_bytes)
        || c.hd_count>CAF_MAX_ROWS || c.hd_bytes>CAF_HD_MAX_BYTES || (!c.hd_count && c.hd_bytes) || (c.hd_count && !c.hd_bytes) || c.faces_count>CAF_MAX_ROWS) return 0;
    size_t recipes=CAF_CONTAINER_HEADER_BYTES,extras=recipes+(size_t)c.recipe_count*CAF_ROW_STRIDE,hd=extras+c.extras_bytes,faces=hd+c.hd_bytes;
    size_t normals=faces+(size_t)c.faces_count*CAF_FACE_STRIDE,total=normals+c.normals_bytes+(word(data+4)==3?751184u:0);
    if(c.normals_count && word(data+CAF_HEADER_NORMALS_OFFSET)!=normals)return 0;
    if(word(data+CAF_HEADER_RECIPE_OFFSET)!=recipes || word(data+CAF_HEADER_EXTRAS_OFFSET)!=extras || word(data+CAF_HEADER_HD_OFFSET)!=hd
        || word(data+CAF_HEADER_FACES_OFFSET)!=faces || word(data+CAF_HEADER_TOTAL_BYTES)!=total || total!=size) return 0;
    *out=c;return 1;
}
int defjam_fighter_caf_start(void) {
    const char *path=defjam_fighter_env("RECOMP_FIGHTER_CAF"),*hash=defjam_fighter_env("RECOMP_FIGHTER_CAF_SHA256");
    if (!path || !*path) return !hash || !*hash;
    if (!defjam_fighter_file_matches(path,hash) || s_rows) return 0;
    size_t size=0;uint8_t *data=read_container(path,&size);
    if (!data) return 0;
    CafContainer c;
    if (!defjam_fighter_caf_container(data,size,&c)) {free(data);return 0;}
    const uint8_t *extras=data+CAF_CONTAINER_HEADER_BYTES+(size_t)c.recipe_count*CAF_ROW_STRIDE,*hd=extras+c.extras_bytes,*faces=hd+c.hd_bytes;
    s_rows=data+CAF_CONTAINER_HEADER_BYTES;s_count=c.recipe_count;
    size_t refinement_size=word(data+4)==3?751184u:0;
    if (!head_start(data+size-refinement_size,refinement_size) || !recipes_valid(s_rows,c.recipe_count) || (c.extras_count && !extras_valid(extras,c.extras_bytes,c.extras_count))
        || (c.faces_count && !defjam_caf_faces_start(recipe_row,faces,c.faces_count))
        || (c.normals_count && !defjam_caf_normals_start(faces+(size_t)c.faces_count*CAF_FACE_STRIDE,c.normals_count))
        || (c.hd_count && !defjam_caf_hd_start(recipe_row,hd,c.hd_bytes,c.hd_count))) {
        /* Sections keep pointers into the container, so release them all before freeing it. */
        defjam_caf_faces_release();defjam_caf_hd_release();
        head_start(NULL,0);
        free(data);s_rows=NULL;s_count=0;return 0;
    }
    if (c.extras_count) {s_extras=(uint8_t *)extras;s_extra_count=c.extras_count;fprintf(stderr,"[FIGHTERS] validated %u CAF extras (%u bytes)\n",c.extras_count,c.extras_bytes);}
    fprintf(stderr,"[FIGHTERS] validated %u CAF recipes\n",c.recipe_count);return 1;
}
/* Called before each match/after it finishes: no stale context may be reused. */
void defjam_fighter_caf_clear(void) {
    defjam_caf_faces_clear();
    defjam_caf_hd_clear();
    restore_finishers();
    for(unsigned i=0;i<4;++i) if(s_story_profiles[i] && s_service && s_recipes[i]
        && MEM32(s_service+0x168+i*4)==word(s_recipes[i]+CAF_ROW_VOICE))
        MEM32(s_service+0x168+i*4)=word(s_recipes[i]+CAF_ROW_CORE);
    s_service=0;
    for(unsigned i=0;i<4;++i) {s_contexts[i]=0;s_recipes[i]=NULL;}
    memset(s_story_profiles,0,sizeof(s_story_profiles));
}
void defjam_fighter_caf_begin_match(void) {
    /* Original setup already published its new config. Do not restore an old
     * Story journal over an equal career core now owned by a new participant. */
    memset(s_story_profiles,0,sizeof(s_story_profiles));
    defjam_fighter_caf_clear();
}
/* Final attributes use the retail SOD/menu scale, not CAF training. Original
 * retail-scale conversion to battle integers is round(menu / 5):
 * e.g. Baby Chris 30/47/37/27/47/30 -> 6/9/7/5/9/6. Never reapply CAF bonuses. */
static void apply_final_stats(uint32_t service,uint32_t participant,const uint8_t *row) {
    if(participant>=4 || !row[CAF_ROW_FINAL_STATS]) return;
    uint32_t base=service+0x2b0+participant*0x1c;
    for(unsigned j=0;j<CAF_ROW_TRAINING_COUNT;++j)
        MEM32(base+j*4)=(word(row+CAF_ROW_TRAINING_AT(j))+2u)/5u;
    MEM32(base+0x18)=(row[CAF_ROW_CHARISMA]+2u)/5u;
}

/* Original 1B2090 treats an all-zero table as "no override". Apply the explicit
 * standalone recipe after both the original and owned-motion parameter paths,
 * including zero values, without touching Story profiles or unrelated actors. */
void defjam_fighter_caf_actor_stats(uint32_t actor) {
    if(!s_service || actor<0x3b92e0u || (actor-0x3b92e0u)%0x12e8u) return;
    uint32_t slot=(actor-0x3b92e0u)/0x12e8u;
    if(slot>=4 || s_story_profiles[slot] || !s_recipes[slot] || !s_recipes[slot][CAF_ROW_FINAL_STATS]
        || MEM32(actor+0x28)!=slot || MEM32(actor+0x2c)+1!=word(s_recipes[slot]+CAF_ROW_CORE)) return;
    const uint8_t *row=s_recipes[slot];
    for(unsigned j=0;j<CAF_ROW_TRAINING_COUNT;++j)
        MEM32(actor+0xb34+j*4)=(word(row+CAF_ROW_TRAINING_AT(j))+2u)/5u;
    MEM32(actor+0xb48)=0;
    MEM32(actor+0xb4c)=(row[CAF_ROW_CHARISMA]+2u)/5u;
    fprintf(stderr,"[FIGHTERS] CAF final attributes participant=%u logical=%u battle=%u/%u/%u/%u/%u/%u\n",
        slot,word(row+CAF_ROW_SELECTION),MEM32(actor+0xb34),MEM32(actor+0xb38),MEM32(actor+0xb3c),
        MEM32(actor+0xb40),MEM32(actor+0xb44),MEM32(actor+0xb4c));
}

static uint32_t prepare_profile(const uint8_t *row) {
    if(!s_profile_workspace) {
        uint32_t args[]={0x5c000,0x298908,0x100};
        s_profile_workspace=guest_call(sub_000296B0,0,3,args);
        if(!s_profile_workspace) stop("profile scratch allocation failed");
        memset((void *)XBOX_PTR(s_profile_workspace),0,0x5c000);
    }
    uint32_t profile=s_profile_workspace+0x177c,values=profile+0x5564,colors=profile+0x55fc;
    memset((void *)XBOX_PTR(profile),0,0x5920);
    memcpy((void *)XBOX_PTR(values),row+CAF_ROW_VALUES,4u*CAF_ROW_VALUE_COUNT);memcpy((void *)XBOX_PTR(colors),row+CAF_ROW_COLORS,CAF_ROW_COLOR_COUNT);
    MEM32(profile+0x5910)=values;MEM32(profile+0x5914)=colors;
    for(unsigned j=0;j<CAF_ROW_TRAINING_COUNT;++j) MEM32(profile+0xfc+j*4)=row[CAF_ROW_FINAL_STATS]?0:word(row+CAF_ROW_TRAINING_AT(j));
    /* Original style bonuses, no Story accomplishment bonuses or currency. */
    static const uint8_t bonuses[5][6]={{2,0,0,1,0,0},{0,2,1,0,0,0},{0,1,0,0,2,0},{1,0,0,2,0,0},{0,0,2,0,1,0}};
    for(unsigned j=0;j<word(row+CAF_ROW_STYLE_COUNT);++j) for(unsigned k=0;k<6;++k) MEM32(profile+0x114+k*4)+=bonuses[row[CAF_ROW_STYLE_AT(j)]][k];
    return profile;
}
/* Read-only diagnostics for the original per-CAF deform buffers. Never edits
 * archive geometry; used to qualify the custom-face ownership boundary. */
static void face_trace(uint32_t visual,uint32_t participant) {
    if(!defjam_fighter_env("RECOMP_FIGHTER_FACE_TRACE")) return;
    uint32_t part=visual+0x140+2u*0x420,model=MEM32(part+0x12c);
    if(model<0x10000 || model>0xfffe0000u) {fprintf(stderr,"[CAF-FACE] missing head model\n");return;}
    uint32_t group=MEM32(model+0xb8)+4;
    fprintf(stderr,"[CAF-FACE] participant=%u part=%08X model=%08X groups=%08X frame=%u morph=%08X\n",participant,part,model,group,MEM32(model+0xc0),MEM32(model+0xd4));
    for(unsigned channel=0;channel<16 && group>=0x10000 && group<0xfffe0000u;++channel) {
        uint32_t name=MEM32(group),count=MEM32(group+4);
        if(!name) break;
        if(name<0x10000 || name>0xfffe0000u || count>64) break;
        fprintf(stderr,"[CAF-FACE] channel=%u name=%.32s rows=%u\n",channel,(const char *)XBOX_PTR(name),count);
        for(uint32_t i=0;i<count;++i) {
            uint32_t at=group+8+16*i;
            fprintf(stderr,"[CAF-FACE] buffer=%u rm=%u vertices=%u encoding=%u stride=%u data=%08X\n",i,MEM32(at),MEM16(at+4),MEM16(at+6),MEM32(at+8),MEM32(at+12));
        }
        group+=8+16*count;
    }
}
static uint32_t construct_caf(uint32_t service,uint32_t participant,const uint8_t *row,uint32_t profile) {
    /* Original service owns four 0x1c contexts and destroys each through63770.
     * Use that same lifetime; never borrow another player's profile object. */
    uint32_t contexts=MEM32(service+0x1A9C);
    if(!contexts || MEM32(contexts-4)!=4) stop("native CAF context owner differs");
    uint32_t context=contexts+participant*0x1c;
    if(MEM8(context)) guest_call(sub_00063770,context,0,NULL);
    /* Match setup can run while the Crib still owns its single-CAF preview
     * arena. Use the original match allocators for this separate visual,
     * then restore the Crib allocation context until native teardown. */
    const uint32_t preview_arena=0x341D80u;
    uint32_t preview=MEM32(preview_arena), preview_args[]={MEM32(0x39BFA8u),MEM32(0x39BFACu)};
    if(preview) {
        MEM32(preview_arena)=0;
        guest_call(sub_00097DD0,0,0,NULL);
        fprintf(stderr,"[FIGHTERS] building match CAF outside active preview arena participant=%u\n",participant);
    }
    uint32_t resource_manager=guest_call(sub_00063720,0,0,NULL),load_args[]={0x400};
    guest_call(sub_00062850,resource_manager,1,load_args);
    guest_call(sub_00062A00,context,0,NULL);
    s_contexts[participant]=context;s_recipes[participant]=row;
    uint32_t args[]={profile};
    guest_call(sub_00064170,context,1,args);
    if(preview) {
        if(preview_args[0]) guest_call(sub_00097D90,0,2,preview_args);
        MEM32(preview_arena)=preview;
    }
    if(!MEM8(context+1)||!MEM32(context+8)) stop("native CAF construction did not complete");
    return context;
}

static uint32_t build_match_visual(uint32_t service, uint32_t participant, const uint8_t *row) {
    uint32_t context = construct_caf(service, participant, row, prepare_profile(row));
    uint32_t visual = MEM32(context + 8) + 0x8b0;
    uint32_t selection = word(row + CAF_ROW_SELECTION), outfit = row_outfit(row);
    defjam_caf_faces_apply(visual, participant, selection, outfit, row);
    face_trace(visual, participant);
    apply_atlases(visual, extra_row(selection, outfit));
    defjam_caf_hd_apply(visual, selection, outfit);
    return context;
}
/* The adapter cannot take over this slot. The profile still says what its career moveset is, so hand the
 * participant that core: native CAF handling then plays it exactly as an unedited save would, instead of
 * the game stopping. Only a profile with no readable career has nothing to fall back on. */
static void story_fallback(uint32_t service,uint32_t slot,uint32_t career,const char *why) {
    MEM32(service+0x168+slot*4)=career;
    fprintf(stderr,"[FIGHTERS] Story CAF retail moveset not applied participant=%u (%s); playing its career moveset %u\n",slot,why,career);
}
void defjam_fighter_caf_story(uint32_t service,uint32_t fighters) {
    /* A profile-owned fighter retains the original loader and its event timing.
     * Only track its context/voice/finishers for retail motion compatibility;
     * never preassemble or replace the player's real profile object. */
    if(!defjam_fighter_runtime_active())return; /* No pack: the game's own Story path, untouched. */
    uint32_t manager=MEM32(service+4),mode=MEM32(service+0x344);
    uint32_t game=MEM32(service);
    for(uint32_t slot=0;slot<4;++slot) {
        uint32_t core=MEM32(service+0x168+slot*4);
        int created=mode==1 ? MEM8(service+0x1aaa+slot*5)==99
            : mode==0 && MEM32(game+0x14)==slot && MEM8(game+0x18);
        if(!created || MEM32(fighters+slot*4)==UINT32_MAX || core<1 || core>86)continue;
        int32_t index=-1;
        if(mode==0 && guest_span(manager,0x5ac80))index=(int32_t)MEM32(manager+0x5ac7c);
        else if(mode==1)index=(int8_t)guest_call(sub_0001E8F0,service,1,&slot);
        /* These come from save contents, so they must never close the game: leave
         * the participant to the game's own Story handling, as without any pack. */
        if(index<0 || index>=16){fprintf(stderr,"[FIGHTERS] Story CAF participant=%u has no signed-in profile; left to the game\n",slot);continue;}
        uint32_t profile=manager+0x177c+(uint32_t)index*0x5950;
        if(!guest_span(profile,0x5950) || MEM8(profile+0x4d93)<87 || MEM8(profile+0x4d93)>141){
            fprintf(stderr,"[FIGHTERS] Story CAF participant=%u has no preserved career moveset; left to the game\n",slot);continue;}
        uint32_t career=MEM8(profile+0x4d93);
        if(MEM8(profile+0x143)!=core){story_fallback(service,slot,career,"saved moveset differs from the live one");continue;}
        uint8_t *row=s_story_rows[slot];memset(row,0,CAF_ROW_STRIDE);
        uint32_t value=99;memcpy(row+CAF_ROW_SELECTION,&value,4);memcpy(row+CAF_ROW_CORE,&core,4);
        memcpy(row+CAF_ROW_TRAINING,(const void *)XBOX_PTR(profile+0xfc),4u*CAF_ROW_TRAINING_COUNT);
        memcpy(row+CAF_ROW_VALUES,(const void *)XBOX_PTR(profile+0x5564),4u*CAF_ROW_VALUE_COUNT);
        memcpy(row+CAF_ROW_COLORS,(const void *)XBOX_PTR(profile+0x55fc),CAF_ROW_COLOR_COUNT);
        uint32_t count=0;int styles_ok=1;
        for(unsigned i=0;i<CAF_ROW_STYLE_COUNT_MAX;++i) {uint8_t style=MEM8(profile+0x140+i);row[CAF_ROW_STYLE_AT(i)]=style;if(style!=255){if(style>4)styles_ok=0;else ++count;}}
        if(!styles_ok||!count){story_fallback(service,slot,career,styles_ok?"no preserved style combination":"style slots are unsupported");continue;}
        memcpy(row+CAF_ROW_STYLE_COUNT,&count,4);
        value=MEM8(profile+0x4d93);memcpy(row+CAF_ROW_VOICE,&value,4); /* Original profile voice route. */
        s_story_profiles[slot]=profile;
        uint32_t context=guest_call(sub_0001E410_gen,service,1,&slot);
        if(!guest_span(context,0x1c) || (s_service && s_service!=service)){
            s_story_profiles[slot]=0;
            fprintf(stderr,"[FIGHTERS] Story CAF participant=%u has no usable native context; left to the game\n",slot);continue;}
        s_service=service;s_contexts[slot]=context;s_recipes[slot]=row;
        fprintf(stderr,"[FIGHTERS] Story CAF retail moveset participant=%u core=%u profile=%08X context=%08X career=%u\n",slot,core,profile,context,value);
    }
}

void defjam_fighter_caf_story_hero_swapped(uint32_t service, uint32_t participant) {
    if (service != s_service || participant >= 4 || !s_story_profiles[participant]) return;

    /* StartGame will use the retail fighter. Drop only this slot's CAF
     * bookkeeping. The native service still owns the context and profile. */
    s_story_profiles[participant] = 0;
    s_contexts[participant] = 0;
    s_recipes[participant] = NULL;
}

void defjam_fighter_caf_participant(uint32_t service,uint32_t participant,uint32_t selection) {
    uint32_t outfit=confirmed_outfit(participant,selection);
    const uint8_t *row=recipe_row(selection,outfit);
    if(!row) return;
    if(participant>=4 || (s_service && s_service!=service)) stop("CAF participant owner differs");
    s_service=service;
    if(row[CAF_ROW_FLAGS]&CAF_FLAG_STANDALONE_APPEARANCE) {
        s_recipes[participant]=row;
        apply_final_stats(service,participant,row);
        fprintf(stderr,"[FIGHTERS] CAF behavior with standalone appearance participant=%u logical=%u core=%u\n",
                participant,selection,word(row+CAF_ROW_CORE));
        return;
    }
    if(recipe_row(selection,1) && (participant>=4 || s_menu_selection[participant]!=selection))
        fprintf(stderr,"[FIGHTERS] CAF outfit not confirmed participant=%u logical=%u; using the default outfit\n",participant,selection);
    uint32_t context=build_match_visual(service,participant,row);
    uint32_t old_manager=MEM32(service+4),old_mode=MEM32(service+0x344);
    MEM32(service+4)=s_profile_workspace;MEM32(service+0x344)=0;MEM32(s_profile_workspace+0x5ac7c)=0;
    uint32_t stats_args[]={participant};guest_call(sub_0001EE80,service,1,stats_args);
    apply_final_stats(service,participant,row);
    MEM32(service+4)=old_manager;MEM32(service+0x344)=old_mode;
    MEM8(service+0x1e8+participant)=(uint8_t)(participant+1);
    MEM32(service+0x168+participant*4)=word(row+CAF_ROW_CORE);
    fprintf(stderr,"[FIGHTERS] CAF prepared participant=%u logical=%u core=%u context=%08X visual=%08X build=%u face=%u\n",
        participant,selection,word(row+CAF_ROW_CORE),context,MEM32(context+8),word(row+CAF_ROW_VALUE_AT(0)),word(row+CAF_ROW_VALUE_AT(5)));
    fprintf(stderr,"[FIGHTERS] CAF appearance participant=%u logical=%u outfit=%u portrait=%u\n",participant,selection,outfit,defjam_fighter_caf_presentation(participant,selection));
}

/* Original Battle lookup1E410 translates a participant through its signed-in
 * Story profile index. A standalone CPU has none: bind our exact live context
 * by participant, leaving native Story and retail lookups unchanged. */
int defjam_fighter_caf_context(uint32_t service,uint32_t participant,uint32_t *output) {
    if(service!=s_service || participant>=4 || !s_contexts[participant]) return 0;
    if(s_story_profiles[participant])return 0; /* Original profile lookup/assembly owns this path. */
    uint32_t context=s_contexts[participant];
    if(context!=MEM32(service+0x1a9c)+participant*0x1c || !MEM8(context) || !MEM8(context+1) || !MEM32(context+8))
        stop("CAF participant context is no longer valid");
    *output=context;return 1;
}

int defjam_fighter_caf_model_context(uint32_t service, uint32_t participant, uint32_t *output) {
    if (service == s_service && participant < 4 && !s_story_profiles[participant] && s_recipes[participant]) {
        uint32_t context = s_contexts[participant];
        uint32_t contexts = MEM32(service + 0x1a9c);
        /* Front-end teardown can destroy the first native CAF after match setup.
         * At the match loader's lookup, rebuild only a fully released slot still
         * owned by this service. The saved recipe carries the confirmed outfit. */
        if (context && contexts && context == contexts + participant * 0x1c &&
            !MEM8(context) && !MEM8(context + 1) && !MEM32(context + 8)) {
            build_match_visual(service, participant, s_recipes[participant]);
            fprintf(stderr, "[FIGHTERS] CAF rebuilt after native teardown participant=%u\n", participant);
        }
    }
    return defjam_fighter_caf_context(service, participant, output);
}

/* The original match loader initializes the same native visual again, then
 * reads assets/cp/cp_def<slot>.xml (debug preset). A standalone recipe replaces
 * only those two operations for its exact live context. Original Story CAFs
 * and every retail/owned visual retain their original implementations. */
int defjam_fighter_caf_visual(uint32_t visual, uint32_t participant, int apply) {
    for(unsigned i=0;i<4;++i) {
        uint32_t context=s_contexts[i];
        if(s_story_profiles[i] || !context || !MEM8(context) || !s_recipes[i] || MEM32(context+8)+0x8b0!=visual) continue;
        if(apply) {
            if(participant!=i) stop("CAF participant/context differs");
            if(!MEM8(context+1)) stop("CAF visual was not assembled before match loading");
            face_trace(visual,participant);
            fprintf(stderr,"[FIGHTERS] CAF assembled participant=%u logical=%u core=%u visual=%08X build=%u face=%u\n",
                i,word(s_recipes[i]+CAF_ROW_SELECTION),word(s_recipes[i]+CAF_ROW_CORE),visual,word(s_recipes[i]+CAF_ROW_VALUE_AT(0)),word(s_recipes[i]+CAF_ROW_VALUE_AT(5)));
        }
        return 1;
    }
    return 0;
}

void defjam_fighter_caf_decode_trace(uint32_t output,uint32_t source,uint32_t caller,int done) {
    static int checked,enabled;static unsigned count;
    if(!checked) {checked=1;enabled=defjam_fighter_env("RECOMP_FIGHTER_CAF_TRACE")!=NULL;}
    if(!enabled || !s_service) return;
    if(!done) ++count;
    if(count<=32 || !(count&(count-1))) {
        fprintf(stderr,"[CAF-TRACE] decode %s n=%u out=%08X source=%08X caller=%08X sp=%08X cursor=%u:%u\n",
            done?"end":"begin",count,output,source,caller,g_esp,MEM32(0x3BE108),MEM32(0x3BE104));
        uint32_t actor=0x3B92E0;
        fprintf(stderr,"[CAF-TRACE] actor core=%u state=%u mode=%u motion=%u ordinal=%u time=%g remaining=%g length=%g\n",
            MEM32(actor+0x2c),MEM32(actor+0x30),MEM32(actor+0x84),MEM32(actor+0x88),MEM32(actor+0x8c),
            MEMF(actor+0x9c),MEMF(actor+0xa0),MEMF(actor+0xa4));fflush(stderr);
    }
}

/* Native CAF motion rows do not supply standalone speech streams. Original
 * Story CAFs choose a voice from their profile instead. Bind our declared
 * retail voice donor on a nested audio-setup value; never rewrite actor cores. */
int defjam_fighter_caf_audio(uint32_t input) {
    if(MEM8(0x340540)) return 0; /* Native early-out may not supply a new setup. */
    int changed=0;
    for(unsigned i=0;i<4;++i) if(s_recipes[i]) {
        uint32_t core=MEM32(input+0x20+i*0x18);
        if(core!=word(s_recipes[i]+CAF_ROW_CORE) && (!s_story_profiles[i] || core!=word(s_recipes[i]+CAF_ROW_VOICE))) stop("CAF audio core differs from participant");
        changed=1;
    }
    if(!changed) return 0;
    uint32_t stack=g_esp;
    if(stack<0x1090) stop("invalid CAF audio adapter stack");
    g_esp-=0x90;uint32_t copy=g_esp;
    memcpy((void *)XBOX_PTR(copy),(const void *)XBOX_PTR(input),0x84);
    for(unsigned i=0;i<4;++i) if(s_recipes[i]) MEM32(copy+0x20+i*0x18)=word(s_recipes[i]+CAF_ROW_VOICE);
    /* A mixed match also needs owned motion cores translated on this copy.
     * Both adapters are synchronous; native setup runs once and the wrapper
     * restores owned voice IDs using the untouched original participant rows. */
    if(!defjam_fighter_motion_audio(copy)) g_eax=guest_call(sub_0003E170_gen,g_ecx,1,&copy);
    g_esp=stack+4;
    fprintf(stderr,"[FIGHTERS] CAF inherited audio templates %u/%u/%u/%u\n",
        MEM32(copy+0x20),MEM32(copy+0x38),MEM32(copy+0x50),MEM32(copy+0x68));
    return 1;
}
