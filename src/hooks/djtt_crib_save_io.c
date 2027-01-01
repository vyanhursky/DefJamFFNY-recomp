#include "host.h"
#include "recomp/gen/recomp_types.h"
#include "djtt_crib_save_io.h"
#include "djtt_native_session_data.h"
#ifndef _WIN32
#include <stdatomic.h>
#endif
#include <stdio.h>
#include <string.h>

/* Thunk entries for the verified FFNY build. The bridge addresses in these
 * entries are assigned at boot. Forward the original guest call unchanged. */
#define THUNK_CREATE 0x002852A8u
#define THUNK_WRITE  0x002852A0u
#define THUNK_CLOSE  0x002852ACu
#define PROFILE_BYTES 0x5990u
#define ARG(index) MEM32(g_esp+4u+4u*(index))

typedef struct {
    char path[32];
    uint32_t handle;
    unsigned written;
    int closed;
    const char *failure;
} CribSaveIo;

static CribSaveIo current;
static unsigned generation;
/* The guest file work may run on another thread. Hold this lock only for
 * observer state, never across a guest operation that can re-enter the bridge. */
#ifdef _WIN32
static volatile LONG active;
static SRWLOCK state_lock=SRWLOCK_INIT;
#else
static atomic_int active;
static atomic_flag state_lock=ATOMIC_FLAG_INIT;
#endif

#ifdef XBOXRECOMP_CHECKED_FILE_CLOSE
int xbox_kernel_close_current_file_checked(uint32_t xbox_va);
#endif

int djtt_crib_save_io_supported(void)
{
#ifdef XBOXRECOMP_CHECKED_FILE_CLOSE
    return 1;
#else
    return 0;
#endif
}

static void lock_state(void)
{
#ifdef _WIN32
    AcquireSRWLockExclusive(&state_lock);
#else
    while(atomic_flag_test_and_set_explicit(&state_lock,memory_order_acquire)){}
#endif
}

static void unlock_state(void)
{
#ifdef _WIN32
    ReleaseSRWLockExclusive(&state_lock);
#else
    atomic_flag_clear_explicit(&state_lock,memory_order_release);
#endif
}

static int is_active(void)
{
#ifdef _WIN32
    return InterlockedCompareExchange(&active,0,0)!=0;
#else
    return atomic_load_explicit(&active,memory_order_acquire)!=0;
#endif
}

static void set_active(int value)
{
#ifdef _WIN32
    InterlockedExchange(&active,value);
#else
    atomic_store_explicit(&active,value,memory_order_release);
#endif
}

int djtt_crib_save_io_begin(const char *character)
{
#ifndef XBOXRECOMP_CHECKED_FILE_CLOSE
    (void)character;
    return 0;
#endif
    char folder[13],path[32];
    if(!djtt_session_folder(character,folder))return 0;
    int length=snprintf(path,sizeof path,"U:\\%s\\%s",folder,character);
    if(length<1||(size_t)length>=sizeof path)return 0;
    lock_state();
    if(is_active()){
        unlock_state();
        return 0;
    }
    ++generation;
    memset(&current,0,sizeof current);
    memcpy(current.path,path,(size_t)length+1);
    set_active(1);
    unlock_state();
    return 1;
}

int djtt_crib_save_io_completed(void)
{
    lock_state();
    int complete=is_active()&&current.closed&&
                 !current.failure&&current.written==PROFILE_BYTES;
    unsigned written=current.written;
    int closed=current.closed;
    const char *failure=current.failure;
    unlock_state();
    if(!complete)
        fprintf(stderr,"[DJTT-CRIB-SAVE-IO] profile completion missing bytes=%u closed=%d reason=%s\n",
                written,closed,failure?failure:"no verified full write and close");
    return complete;
}

void djtt_crib_save_io_end(void)
{
    lock_state();
    ++generation;
    set_active(0);
    memset(&current,0,sizeof current);
    unlock_state();
}

static int mapped(uint32_t p, uint32_t count)
{
    return (p>=0x10000u&&p<=0x08000000u-count)||
           (p>=0x80010000u&&p<=0x88000000u-count);
}

static int path_matches(uint32_t attributes)
{
    if(!mapped(attributes,12))return 0;
    const uint32_t root=MEM32(attributes);
    if(root&&root!=0xfffffffdu)return 0;
    const uint32_t name=MEM32(attributes+4);
    if(!mapped(name,8))return 0;
    const unsigned count=MEM16(name), expected=(unsigned)strlen(current.path);
    const uint32_t buffer=MEM32(name+4);
    if((count!=expected&&count!=expected+4)||count>MEM16(name+2)||!mapped(buffer,count))return 0;
    unsigned offset=count-expected;
    if(offset&&(MEM8(buffer)!='\\'||MEM8(buffer+1)!='?'||MEM8(buffer+2)!='?'||MEM8(buffer+3)!='\\'))
        return 0;
    for(unsigned i=0;i<expected;++i){
        unsigned char actual=MEM8(buffer+offset+i);
        if(i==0&&actual=='u')actual='U';
        if(actual!=(unsigned char)current.path[i])return 0;
    }
    return 1;
}

static void create_file(void)
{
    const uint32_t output=ARG(0), options=ARG(8);
    lock_state();
    const unsigned operation=generation;
    /* The profile is opened for overwrite. Ignore read probes of that file. */
    const int matches=is_active()&&
                      ARG(7)==5&&path_matches(ARG(2));
    unlock_state();
    recomp_lookup_kernel(MEM32(THUNK_CREATE))();
    if(!matches)return;
    lock_state();
    if(generation==operation&&(g_eax||current.handle||current.closed||
       !mapped(output,4)||!(options&0x30u)||!(current.handle=MEM32(output))))
        current.failure="profile open failed or was not synchronous";
    unlock_state();
}

static void write_file(void)
{
    const uint32_t handle=ARG(0), ios=ARG(4), length=ARG(6), offset=ARG(7);
    lock_state();
    const unsigned operation=generation, written=current.written;
    const int matches=current.handle&&handle==current.handle;
    unlock_state();
    const int sequential=!offset||(mapped(offset,8)&&MEM32(offset+4)==0&&MEM32(offset)==written);
    recomp_lookup_kernel(MEM32(THUNK_WRITE))();
    if(!matches)return;
    lock_state();
    if(generation==operation){
        if(!sequential||current.written!=written||!length||length>PROFILE_BYTES-written||g_eax||
           !mapped(ios,8)||MEM32(ios)||MEM32(ios+4)!=length)
            current.failure="profile write failed, was short or was out of order";
        else
            current.written+=length;
    }
    unlock_state();
}

static void close_file(void)
{
    const uint32_t handle=ARG(0);
    lock_state();
    const unsigned operation=generation;
    const int matches=current.handle&&handle==current.handle;
    unlock_state();
    uint32_t close_va=MEM32(THUNK_CLOSE);
    int checked=0;
#ifdef XBOXRECOMP_CHECKED_FILE_CLOSE
    if(matches)checked=xbox_kernel_close_current_file_checked(close_va);
#endif
    if(!checked)recomp_lookup_kernel(close_va)();
    if(!matches)return;
    lock_state();
    if(generation==operation){
        current.closed=checked&&!g_eax;
        if(!current.closed||current.written!=PROFILE_BYTES)
            current.failure="profile flush or close failed, or file is incomplete";
        current.handle=0;
    }
    unlock_state();
}

recomp_func_t djtt_crib_save_io_bridge(uint32_t guest_va)
{
    if(!is_active()||guest_va<0xfe000000u)return NULL;
    if(guest_va==MEM32(THUNK_CREATE))return create_file;
    if(guest_va==MEM32(THUNK_WRITE))return write_file;
    if(guest_va==MEM32(THUNK_CLOSE))return close_file;
    return NULL;
}
