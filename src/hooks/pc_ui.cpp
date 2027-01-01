#include "djtt_native_session_owner.h"
// The settings screen, shared by the launcher and the in-game overlay, and the overlay itself.
//
// One screen edits settings.ini through the settings library, so a change made here is the value
// everywhere (the file, the hotkeys, the other front end), and is saved as it is made. The overlay
// draws over the picture in the presentation step (toolkit d3d8_present_set_overlay) and takes the
// keyboard and mouse from the window; while it is open the game is polled at rest. The launcher
// (pc_launcher.cpp) is the same screen in a window of its own before the game starts.
//
// Built with DEFJAM_APP for the app (src/app), which has no running game: the overlay and the
// Debug page's controls for this run (the recorder, Story scenes, EA's developer menu) are left out.
//
// Threads: the window's thread delivers input events, the thread that presents draws. One lock keeps
// them out of ImGui at the same time. Nothing here touches ImGui while the overlay is closed except
// to look for its hotkeys.

#define _CRT_SECURE_NO_WARNINGS
// PCUI_WIN32: the game's window on Windows, Win32 with Direct3D 11. Everything else (the game off
// Windows, and the app on every platform) is an SDL window; pc_ui_internal.h says the same.
#if defined(_WIN32) && !defined(DEFJAM_APP)
#define PCUI_WIN32 1
#endif
#if defined(_WIN32)
#include <windows.h>
#include <shellapi.h>
#else
#include <spawn.h>
#include <unistd.h>
#endif
#if defined(PCUI_WIN32)
#include <d3d11.h>
#else
#include <sys/stat.h>
#include <chrono>
#include <mutex>
#include <SDL3/SDL.h>
#endif
#include <ctype.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include <algorithm>
#include <array>
#include <thread>
#include <chrono>
#include <atomic>
#include <string>
#include <vector>
#include <map>
#include <fstream>
#include <filesystem>
#include <iterator>
#include "pc_ui_model.h"
#include "pc_mods.h"
#include "pc_save_import.h"
#include "pc_ui_theme.h"
#include "pc_ui_actions.h"
#include "pc_launcher_home.h"

#include "imgui.h"
#include "imgui_internal.h" // ImGui renderer-managed thumbnails on SDL, D3D11 and Vulkan.
#if !defined(DEFJAM_APP)
#include "djtt_narration_scene.h"
#include "djtt_narration_audio.h"
#endif
#if defined(PCUI_WIN32)
#include "imgui_impl_win32.h"
#include "imgui_impl_dx11.h"
#elif !defined(DEFJAM_APP)
#include "imgui_impl_vulkan.h"
#endif

extern "C" {
#include "recomp_settings.h"
#if !defined(DEFJAM_APP)
#include "recorder.h"
#include "scene_launcher.h"
#include "dev_module.h"
#include "patches/song_cursor.h"
#include "patches/photo_mode.h"
#include "djtt_story_preview.h"
#include "djtt_story_capture.h"
#include "djtt_native_hub.h"
#include "djtt_transition_ui.h"
#endif
#include "patches/cheats.h"
#include "patches/battle_cpu.h"
#include "input_host.h"
#include "input_map.h"
}
#include "pc_input.h"
#include "pc_settings.h"
#include "pc_speech_subs.h"
#include "pc_ui.h"

#if defined(_WIN32) && !defined(DEFJAM_APP)
extern "C" int xa2_output_channels(void);   // XboxRecomp Windows audio backend
#endif
#include "pc_ui_internal.h"
#include "song_convert.h"
#include "song_library.h"

#ifndef DEFJAM_VERSION
#define DEFJAM_VERSION "dev"
#endif

// ---- the lock -------------------------------------------------------------------------------

#if defined(_WIN32)
typedef ULONGLONG UiTick;
static UiTick ui_ticks() { return GetTickCount64(); }

static CRITICAL_SECTION g_cs;
static INIT_ONCE g_cs_once = INIT_ONCE_STATIC_INIT;

static BOOL CALLBACK init_cs(PINIT_ONCE, PVOID, PVOID *)
{
    InitializeCriticalSection(&g_cs);
    return TRUE;
}

void ui_lock()
{
    InitOnceExecuteOnce(&g_cs_once, init_cs, nullptr, nullptr);
    EnterCriticalSection(&g_cs);
}

void ui_unlock() { LeaveCriticalSection(&g_cs); }
#else
typedef unsigned long long UiTick;
static UiTick ui_ticks()
{
    using namespace std::chrono;
    return (UiTick)duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}

// Recursive, like a critical section: a setting changed inside the screen calls back into it.
static std::recursive_mutex g_mutex;
void ui_lock() { g_mutex.lock(); }
void ui_unlock() { g_mutex.unlock(); }
#endif

#if !defined(DEFJAM_APP)
// Private story research cards use the existing presentation overlay. The
// external experiment owns sequencing; this reader cannot issue game actions.
static DjttStoryPreview g_story_preview;
static std::atomic<bool> g_story_input(false);
static bool g_story_test_ready;
static ImTextureData *g_story_picture;
static char g_story_picture_token[65],g_story_picture_announced[65];
static unsigned g_story_picture_revision;
static void story_picture_update(ImTextureData *texture)
{
#if defined(PCUI_WIN32)
    ImGui_ImplDX11_UpdateTexture(texture);
#else
    ImGui_ImplVulkan_UpdateTexture(texture);
#endif
}
#include "djtt_typeface_ui.h"
static void story_picture_retire()
{
    if(!g_story_picture)return;
    g_story_test_ready=false;
    // The Vulkan presenter waits all frame slots before this callback; DX11
    // retains resources referenced by its queued commands. Retire before a
    // backend generation is shut down, or on the first cleanup-only present.
    g_story_picture->WantDestroyNextFrame=true;
    g_story_picture->UnusedFrames=INT_MAX;
    g_story_picture->SetStatus(ImTextureStatus_WantDestroy);
    story_picture_update(g_story_picture);
    delete g_story_picture;g_story_picture=nullptr;
    fprintf(stderr,"[DJTT-PICTURE-RESOURCE] token=%s action=destroy alive=0\n",g_story_picture_token);fflush(stderr);
    g_story_picture_token[0]=0;
}
static void story_picture_sync(bool active)
{
    bool needed=active&&g_story_preview.picture_width>0&&!g_story_preview.narration_scene;
    if(!needed) { story_picture_retire();return; }
    if(g_story_picture&&!strcmp(g_story_picture_token,g_story_preview.page_token)&&
       g_story_picture->Width==g_story_preview.picture_width&&g_story_picture->Height==g_story_preview.picture_height)return;
    story_picture_retire();
    static char attempted[65];static UiTick last_attempt;
    UiTick now=ui_ticks();
    if(!strcmp(attempted,g_story_preview.page_token)&&now-last_attempt<1000)return;
    memcpy(attempted,g_story_preview.page_token,sizeof attempted);last_attempt=now;
    ImTextureData *texture=new ImTextureData();
    texture->Create(ImTextureFormat_RGBA32,g_story_preview.picture_width,g_story_preview.picture_height);
    if(!djtt_story_preview_read_picture(getenv("RECOMP_DJTT_STORY_PREVIEW"),&g_story_preview,
            texture->Pixels,(size_t)texture->GetSizeInBytes())) {
        delete texture;
        fprintf(stderr,"[DJTT-PICTURE-RESOURCE] token=%s action=read-refused alive=0\n",attempted);fflush(stderr);return;
    }
    // Public backend upload helpers use their own transfer command buffer.
    // The toolkit's Vulkan overlay buffer is already inside its render pass.
    story_picture_update(texture);
    if(texture->Status!=ImTextureStatus_OK||texture->GetTexID()==ImTextureID_Invalid) {
        g_story_picture=texture;memcpy(g_story_picture_token,attempted,sizeof attempted);story_picture_retire();return;
    }
    texture->DestroyPixels();g_story_picture=texture;
    memcpy(g_story_picture_token,attempted,sizeof attempted);++g_story_picture_revision;g_story_test_ready=false;
    fprintf(stderr,"[DJTT-PICTURE-RESOURCE] token=%s action=upload width=%d height=%d alive=1\n",
        attempted,texture->Width,texture->Height);fflush(stderr);
}
static DjttNarrationScene g_story_scene_data;
static std::vector<ImTextureData *> g_story_scene_textures;
static char g_story_scene_token[65],g_story_scene_announced[65];
static char g_story_scene_media_hash[65],g_story_scene_voice_hash[65],g_story_audio_fault[65];
struct StorySceneClock {
    char token[65]={};UiTick since=0,paused=0,paused_total=0;bool ended=false,stopped=false;
};
static StorySceneClock g_story_scene_clock;
static void story_scene_retire()
{
    if(g_story_scene_textures.empty())return;
    UiTick prior_pause=g_story_scene_clock.paused;
    g_story_test_ready=false;
    if(!strcmp(g_story_scene_clock.token,g_story_scene_token)&&!g_story_scene_clock.paused)
        g_story_scene_clock.paused=ui_ticks();
    if(g_story_preview.narration_voice&&!strcmp(g_story_preview.page_token,g_story_scene_token)&&
       g_story_scene_voice_hash[0]&&!g_story_scene_clock.ended&&!g_story_scene_clock.stopped&&
       !strcmp(g_story_scene_clock.token,g_story_scene_token)) {
        if(!djtt_narration_audio_pause(getenv("RECOMP_DJTT_STORY_PREVIEW"),g_story_scene_token,g_story_scene_voice_hash)) {
            memcpy(g_story_audio_fault,g_story_scene_token,65);
            djtt_narration_audio_request(getenv("RECOMP_DJTT_STORY_PREVIEW"),g_story_scene_token,g_story_scene_voice_hash,3);
            fprintf(stderr,"[DJTT-NARRATION-VOICE] token=%s action=refused; pause barrier failed; page blocked\n",g_story_scene_token);fflush(stderr);
        }
        if(!prior_pause)g_story_scene_clock.paused=ui_ticks();
    }
    unsigned count=(unsigned)g_story_scene_textures.size();
    for(auto *t:g_story_scene_textures) {
        t->WantDestroyNextFrame=true;t->UnusedFrames=INT_MAX;t->SetStatus(ImTextureStatus_WantDestroy);
        story_picture_update(t);delete t;
    }
    g_story_scene_textures.clear();g_story_scene_data=DjttNarrationScene{};
    fprintf(stderr,"[DJTT-NARRATION-RESOURCE] token=%s action=destroy textures=%u alive=0\n",g_story_scene_token,count);fflush(stderr);
    g_story_scene_token[0]=0;g_story_scene_media_hash[0]=g_story_scene_voice_hash[0]=0;
}
static void story_scene_sync(bool active)
{
    if(!active||!g_story_preview.narration_scene) { story_scene_retire();return; }
    bool test_reload=false;
    if(!g_story_scene_textures.empty()&&!strcmp(g_story_scene_token,g_story_preview.page_token)&&
       !strcmp(g_story_scene_media_hash,g_story_preview.media_sha256)&&!strcmp(g_story_scene_voice_hash,g_story_preview.voice_sha256)) {
        static char reloaded[65];const char *request=getenv("RECOMP_DJTT_UI_RELOAD_MS");
        unsigned delay=request?(unsigned)strtoul(request,nullptr,10):0;
        if(!request||delay<1||delay>30000||!g_story_scene_clock.since||g_story_scene_clock.ended||g_story_scene_clock.stopped||
           !strcmp(reloaded,g_story_scene_token)||(g_story_scene_clock.paused?g_story_scene_clock.paused:ui_ticks())-g_story_scene_clock.since-g_story_scene_clock.paused_total<delay)return;
        memcpy(reloaded,g_story_scene_token,65);test_reload=true;
        fprintf(stderr,"[DJTT-NARRATION-RELOAD] token=%s; test retirement at shared generation boundary\n",reloaded);fflush(stderr);
    }
    story_scene_retire();
    if(test_reload) {
        const char *e=getenv("RECOMP_DJTT_UI_RELOAD_DELAY_MS");unsigned delay=e?(unsigned)strtoul(e,nullptr,10):0;
        if(delay&&delay<=500)std::this_thread::sleep_for(std::chrono::milliseconds(delay));
    }
    static char attempted[65];static UiTick last_attempt;
    UiTick now=ui_ticks();
    if(!strcmp(attempted,g_story_preview.page_token)&&now-last_attempt<1000)return;
    memcpy(attempted,g_story_preview.page_token,sizeof attempted);last_attempt=now;
    DjttNarrationScene scene;
    if(!djtt_scene_load(getenv("RECOMP_DJTT_STORY_PREVIEW"),attempted,g_story_preview.media_sha256,scene)) {
        fprintf(stderr,"[DJTT-NARRATION-RESOURCE] token=%s action=read-refused alive=0\n",attempted);fflush(stderr);return;
    }
    memcpy(g_story_scene_token,attempted,sizeof attempted);
    for(auto &source:scene.textures) {
        auto *texture=new ImTextureData();texture->Create(ImTextureFormat_RGBA32,(int)source.width,(int)source.height);
        memcpy(texture->Pixels,source.pixels.data(),source.pixels.size());story_picture_update(texture);
        g_story_scene_textures.push_back(texture);
        if(texture->Status!=ImTextureStatus_OK||texture->GetTexID()==ImTextureID_Invalid) { story_scene_retire();return; }
        texture->DestroyPixels();source.pixels.clear();source.pixels.shrink_to_fit();
    }
    memcpy(g_story_scene_media_hash,g_story_preview.media_sha256,65);memcpy(g_story_scene_voice_hash,g_story_preview.voice_sha256,65);
    if(strcmp(g_story_audio_fault,attempted))g_story_audio_fault[0]=0;
    g_story_scene_data=std::move(scene);++g_story_picture_revision;g_story_test_ready=false;
    fprintf(stderr,"[DJTT-NARRATION-RESOURCE] token=%s action=upload textures=%u alive=%u load_upload_ms=%u\n",attempted,
        (unsigned)g_story_scene_textures.size(),(unsigned)g_story_scene_textures.size(),(unsigned)(ui_ticks()-now));fflush(stderr);
}
static void story_audio_sync(bool active,bool runnable)
{
    const char *card=getenv("RECOMP_DJTT_STORY_PREVIEW");
    if(!card)return;
    if(!active||!g_story_preview.narration_voice) {
        djtt_narration_audio_request(card,"","",3);return;
    }
    const auto &c=g_story_scene_clock;
    if(!strcmp(c.token,g_story_preview.page_token)&&(c.ended||c.stopped))
        djtt_narration_audio_request(card,g_story_preview.page_token,g_story_preview.voice_sha256,3);
    else if(!runnable||g_story_scene_textures.empty())
        djtt_narration_audio_request(card,g_story_preview.page_token,g_story_preview.voice_sha256,2);
    // The visible canvas requests play. Hidden/invalid graphics never start a voice.
}
static void story_scene_pause(bool runnable)
{
    auto &c=g_story_scene_clock;
    if(!c.since||strcmp(c.token,g_story_preview.page_token))return;
    runnable=runnable&&g_story_preview.narration_scene&&!g_story_scene_textures.empty()&&!c.stopped;
    if(g_story_preview.narration_voice&&!c.ended&&!c.stopped)runnable=runnable&&djtt_narration_audio_playing(g_story_preview.page_token);
    if(!runnable&&!c.paused) {
        if(g_story_preview.narration_voice&&!c.ended&&!c.stopped&&
           !djtt_narration_audio_pause(getenv("RECOMP_DJTT_STORY_PREVIEW"),c.token,g_story_preview.voice_sha256)) {
            memcpy(g_story_audio_fault,c.token,65);
            djtt_narration_audio_request(getenv("RECOMP_DJTT_STORY_PREVIEW"),c.token,g_story_preview.voice_sha256,3);
            fprintf(stderr,"[DJTT-NARRATION-VOICE] token=%s action=refused; pause barrier failed; page blocked\n",c.token);fflush(stderr);
        }
        c.paused=ui_ticks();g_story_test_ready=false;
    }
    else if(runnable&&c.paused) {
        c.paused_total+=ui_ticks()-c.paused;c.paused=0;++g_story_picture_revision;g_story_test_ready=false;
    }
}
static bool story_scene_draw(const ImVec2 &display,bool fullscreen=false)
{
    if(g_story_scene_textures.empty()||strcmp(g_story_scene_token,g_story_preview.page_token)||!strcmp(g_story_audio_fault,g_story_preview.page_token))return false;
    auto &clock=g_story_scene_clock;
    float available=fullscreen?display.x:ImGui::GetContentRegionAvail().x;
    float h=std::min(display.y*(fullscreen?1.f:0.38f),available*272.0f/480.0f),w=h*480.0f/272.0f;
    if(fullscreen)ImGui::SetCursorScreenPos(ImVec2((display.x-w)*.5f,(display.y-h)*.5f));
    else ImGui::SetCursorPosX(ImGui::GetCursorPosX()+std::max(0.0f,(available-w)*0.5f));
    ImVec2 origin=ImGui::GetCursorScreenPos(),end(origin.x+w,origin.y+h);ImGui::Dummy(ImVec2(w,h));
    if(!ImGui::IsItemVisible()) {
        if(g_story_preview.narration_voice&&!clock.ended&&!clock.stopped)
            djtt_narration_audio_request(getenv("RECOMP_DJTT_STORY_PREVIEW"),g_story_scene_token,g_story_scene_voice_hash,2);
        return false;
    }
    bool fresh=strcmp(clock.token,g_story_scene_token)!=0;
    if(g_story_preview.narration_voice&&(fresh||(!clock.ended&&!clock.stopped))) {
        djtt_narration_audio_request(getenv("RECOMP_DJTT_STORY_PREVIEW"),g_story_scene_token,g_story_scene_voice_hash,1);
        if(!djtt_narration_audio_playing(g_story_scene_token))return false;
    }
    UiTick now=ui_ticks();
    if(fresh) {
        clock=StorySceneClock{};memcpy(clock.token,g_story_scene_token,sizeof clock.token);clock.since=now;
    }
    if(clock.paused&&!clock.stopped) { clock.paused_total+=now-clock.paused;clock.paused=0;++g_story_picture_revision;g_story_test_ready=false; }
    if(clock.paused)now=clock.paused;
    double seconds=g_story_preview.narration_voice ? djtt_narration_audio_elapsed(g_story_scene_token) :
        (double)(now-clock.since-clock.paused_total)/1000.;
    if(seconds<0)return false;
    std::size_t index=djtt_scene_frame(g_story_scene_data,seconds);
    ImDrawList *draw=ImGui::GetWindowDrawList();draw->PushClipRect(origin,end,true);
    draw->AddRectFilled(origin,end,IM_COL32(0,0,0,255));
    auto &platform=ImGui::GetPlatformIO();
    if(platform.DrawCallback_SetSamplerNearest)draw->AddCallback(platform.DrawCallback_SetSamplerNearest,nullptr);
    for(const auto &q:g_story_scene_data.frames[index].quads) {
        ImVec2 p[4],uv[4];
        for(unsigned n=0;n<4;++n) {
            p[n]=ImVec2(origin.x+q.vertices[n].x*w/480.0f,origin.y+q.vertices[n].y*h/272.0f);
            uv[n]=ImVec2(q.vertices[n].u,q.vertices[n].v);
        }
        draw->AddImageQuad(g_story_scene_textures[q.texture]->GetTexRef(),p[0],p[1],p[2],p[3],uv[0],uv[1],uv[2],uv[3],q.color);
    }
    if(platform.DrawCallback_SetSamplerLinear)draw->AddCallback(platform.DrawCallback_SetSamplerLinear,nullptr);
    draw->PopClipRect();
    unsigned duration_ms=(unsigned)(g_story_scene_data.duration*1000.+.5);
    if(strcmp(g_story_scene_announced,g_story_scene_token)) {
        memcpy(g_story_scene_announced,g_story_scene_token,sizeof g_story_scene_announced);
        fprintf(stderr,"[DJTT-SCENE-ANIMATION] token=%s frames=%u textures=%u duration_ms=%u; source keys playing\n",
            g_story_scene_token,(unsigned)g_story_scene_data.frames.size(),(unsigned)g_story_scene_textures.size(),duration_ms);fflush(stderr);
    }
    if(!clock.ended&&seconds>=g_story_scene_data.duration) {
        clock.ended=true;
        if(g_story_preview.narration_voice)djtt_narration_audio_request(getenv("RECOMP_DJTT_STORY_PREVIEW"),g_story_scene_token,g_story_scene_voice_hash,3);
        fprintf(stderr,"[DJTT-SCENE-END] token=%s frame=%u duration_ms=%u elapsed_ms=%u; awaiting confirmation\n",
            g_story_scene_token,(unsigned)index,duration_ms,(unsigned)(seconds*1000));fflush(stderr);
    }
    return true;
}
static bool story_media_live() { return g_story_picture||g_story_typeface||!g_story_scene_textures.empty(); }
static DjttTransitionView g_transition_view;
static float g_transition_alpha;
static unsigned g_transition_drawn,g_transition_retired;
static bool story_transition_active()
{
    g_transition_alpha=djtt_transition_alpha(&g_transition_view,djtt_native_transition_state(),ui_ticks());
    if(g_transition_drawn&&g_transition_alpha<=0&&g_transition_retired!=g_transition_drawn) {
        fprintf(stderr,"[DJTT-TRANSITION-UI] RETIRED serial=%u; presentation only\n",g_transition_drawn);fflush(stderr);
        g_transition_retired=g_transition_drawn;
    }
    return g_transition_alpha>0;
}
static void story_transition_draw()
{
    if(g_transition_alpha<=0)return;
    ImGuiIO &io=ImGui::GetIO();ImDrawList *bg=ImGui::GetBackgroundDrawList();
    unsigned alpha=(unsigned)(255.0f*g_transition_alpha);
    bg->AddRectFilled(ImVec2(0,0),io.DisplaySize,IM_COL32(0,0,0,alpha));
    const char *label="LOADING...";ImVec2 text=ImGui::CalcTextSize(label);
    bg->AddText(ImVec2(io.DisplaySize.x-text.x-32,io.DisplaySize.y-text.y-28),IM_COL32(225,217,191,alpha),label);
    if(g_transition_drawn!=g_transition_view.serial) {
        g_transition_drawn=g_transition_view.serial;
        fprintf(stderr,"[DJTT-TRANSITION-UI] DRAW serial=%u alpha=%u; opaque lifecycle cover\n",g_transition_drawn,alpha);fflush(stderr);
    }
}
static char g_story_visible_token[65];
// Research-only key event queue, independent of the guest pad script. It uses
// the same ImGui input/gating path as Enter and cannot write an acknowledgment.
static void story_preview_test_input(bool active)
{
    static ImGuiKey release=ImGuiKey_None;static char used[65],navigation_token[65],toggle_used[65];static unsigned navigation_sequence;
    ImGuiIO &io=ImGui::GetIO();
    if(release!=ImGuiKey_None){io.AddKeyEvent(release,false);release=ImGuiKey_None;return;}
    const char *directory=getenv("RECOMP_DJTT_UI_INPUT_DIR");
    const char *toggle_qa=getenv("RECOMP_DJTT_UI_TOGGLE_QA");
    if(toggle_qa&&!strcmp(toggle_qa,"1")&&active&&g_story_test_ready&&
       !strcmp(g_story_visible_token,g_story_preview.page_token)&&strcmp(toggle_used,g_story_preview.page_token)&&
       djtt_story_preview_toggle_requested(&g_story_preview,directory)) {
        memcpy(toggle_used,g_story_preview.page_token,sizeof toggle_used);
        io.AddKeyEvent(ImGuiKey_Space,true);release=ImGuiKey_Space;
        fprintf(stderr,"[DJTT-UI-INPUT] token=%s key=Toggle; test input event queued\n",toggle_used);fflush(stderr);return;
    }
    if(active&&g_story_preview.interactive&&g_story_test_ready&&!strcmp(g_story_visible_token,g_story_preview.page_token)) {
        if(strcmp(navigation_token,g_story_preview.page_token)){memcpy(navigation_token,g_story_preview.page_token,sizeof navigation_token);navigation_sequence=0;}
        int key=djtt_story_preview_navigation_requested(&g_story_preview,directory,navigation_sequence+1);
        if(key) {
            const ImGuiKey keys[]={ImGuiKey_DownArrow,ImGuiKey_UpArrow,ImGuiKey_LeftArrow,ImGuiKey_RightArrow,ImGuiKey_Q,ImGuiKey_E,ImGuiKey_Escape};
            const char *names[]={"Down","Up","Left","Right","PreviousArea","NextArea","Back"};
            release=keys[key-1];io.AddKeyEvent(release,true);++navigation_sequence;
            fprintf(stderr,"[DJTT-UI-INPUT] token=%s key=%s; test input event queued\n",navigation_token,names[key-1]);fflush(stderr);return;
        }
    }
    if(active&&g_story_preview.interactive&&g_story_test_ready&&
       !strcmp(g_story_visible_token,g_story_preview.page_token)&&strcmp(used,g_story_preview.page_token)&&
       djtt_story_preview_input_requested(&g_story_preview,directory)) {
        memcpy(used,g_story_preview.page_token,sizeof used);io.AddKeyEvent(ImGuiKey_Enter,true);release=ImGuiKey_Enter;
        fprintf(stderr,"[DJTT-UI-INPUT] token=%s key=Enter; test input event queued\n",used);fflush(stderr);
    }
}
namespace { static void story_input_changed(bool active); }
static bool story_preview_active()
{
    const char *path = getenv("RECOMP_DJTT_STORY_PREVIEW");
    const char *campaign = getenv("RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR");
    if ((!path || !*path) && (!campaign || !*campaign)) return false;
    if (!djtt_native_source_presentation_enabled()) return false;
    static UiTick last;
    static bool active;
    UiTick now = ui_ticks();
    if (!last || now-last >= 200) {
        last = now;
        djtt_story_campaign_poll();
        active = path && *path && djtt_story_preview_load(path, &g_story_preview) != 0;
        const char *ack=getenv("RECOMP_DJTT_SCENE_ACK_DIR");
        if(active && g_story_preview.interactive && (!ack||!*ack))active=false;
        // Scripted report input continues below the host layer, while physical
        // controls and keyboard cannot steer the automated stock menu route.
    }
    story_input_changed((active && (g_story_preview.interactive || g_story_preview.input_guard)) || story_transition_active());
    if(!active||!g_story_preview.narration_voice)djtt_narration_audio_request(path?path:"","","",3);
    return active;
}

#include "djtt_comic_ui.h"
#include "djtt_phone_ui.h"
#include "djtt_map_ui.h"
#include "djtt_crib_ui.h"
#include "djtt_results_ui.h"
#include "djtt_cinematic_ui.h"

static void story_preview_draw()
{
    const ImVec2 size = ImGui::GetIO().DisplaySize;
    g_story_test_ready=false;
    if(!story_typeface_ready()) {
        ImGui::SetNextWindowPos(ImVec2(20,20));
        ImGui::Begin("##djtt-font-loading",nullptr,ImGuiWindowFlags_NoDecoration|ImGuiWindowFlags_AlwaysAutoResize);
        ImGui::TextUnformatted("Loading verified source typeface...");ImGui::End();return;
    }
    if(story_cinematic_draw(size)||story_results_draw(size)||story_comic_draw(size)||story_phone_draw(size)||story_map_draw(size)||story_crib_draw(size))return;
    if (g_story_preview.compact) {
        ImGui::SetNextWindowPos(ImVec2(12, size.y-12), ImGuiCond_Always, ImVec2(0, 1));
        ImGui::SetNextWindowSize(ImVec2(std::min(size.x-24, ImGui::GetStyle().FontSizeBase*45), 0), ImGuiCond_Always);
        ImGui::SetNextWindowBgAlpha(0.85f);
        ImGui::Begin("##djtt-story-notice", nullptr,
                     ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_AlwaysAutoResize |
                     ImGuiWindowFlags_NoInputs | ImGuiWindowFlags_NoSavedSettings |
                     ImGuiWindowFlags_NoFocusOnAppearing);
        ImGui::PushTextWrapPos(0);
        ImGui::TextColored(ImVec4(0.92f, 0.74f, 0.36f, 1), "%s", g_story_preview.subtitle);
        ImGui::TextUnformatted(g_story_preview.body);
        ImGui::PopTextWrapPos();
        ImGui::End();
        return;
    }
    const char *presentation=getenv("RECOMP_DJTT_UI_STYLE");
    const bool takeover=presentation&&!strcmp(presentation,"takeover");
    const bool comic=takeover&&g_story_preview.dialogue;
    const bool phone=takeover&&!strcmp(g_story_preview.title,"MESSAGE CENTER");
    if(takeover) {
        ImGui::GetBackgroundDrawList()->AddRectFilled(ImVec2(0,0),size,IM_COL32(13,16,18,comic?125:249));
        ImGui::PushStyleColor(ImGuiCol_WindowBg,comic?ImVec4(.91f,.84f,.66f,1):phone?ImVec4(.84f,.90f,.95f,1):ImVec4(.07f,.09f,.10f,1));
        ImGui::PushStyleColor(ImGuiCol_Text,comic||phone?ImVec4(.07f,.07f,.06f,1):ImVec4(.94f,.93f,.87f,1));
        ImGui::PushStyleColor(ImGuiCol_TextDisabled,comic||phone?ImVec4(.29f,.30f,.30f,1):ImVec4(.66f,.69f,.67f,1));
        ImGui::PushStyleColor(ImGuiCol_Header,phone?ImVec4(.34f,.54f,.72f,.8f):ImVec4(.55f,.15f,.10f,.85f));
        ImGui::PushStyleColor(ImGuiCol_HeaderHovered,phone?ImVec4(.30f,.50f,.70f,1):ImVec4(.65f,.20f,.12f,1));
        ImGui::PushStyleColor(ImGuiCol_Button,comic?ImVec4(.72f,.64f,.46f,1):phone?ImVec4(.37f,.57f,.74f,1):ImVec4(.40f,.14f,.10f,1));
        ImGui::PushStyleColor(ImGuiCol_ButtonHovered,comic?ImVec4(.82f,.74f,.56f,1):phone?ImVec4(.47f,.67f,.84f,1):ImVec4(.55f,.20f,.14f,1));
    }
    // Retain the other speaker's last text within this conversation. Source
    // portraits are currently drawn only for the active panel; no substitute
    // portrait or venue background is invented for an unqualified asset.
    static char conversation[65];static std::string previous_text[2],previous_name[2];
    if(comic) {
        if(strcmp(conversation,g_story_preview.conversation_token)) {
            memcpy(conversation,g_story_preview.conversation_token,sizeof conversation);
            previous_text[0].clear();previous_text[1].clear();previous_name[0].clear();previous_name[1].clear();
        }
        int side=g_story_preview.dialogue_side,other=1-side;
        previous_text[side]=g_story_preview.body;previous_name[side]=g_story_preview.subtitle;
        if(!previous_text[other].empty()) {
            ImVec2 origin(other?size.x*.19f:size.x*.025f,other?size.y*.03f:size.y*.60f);
            ImVec2 end(origin.x+size.x*.78f,origin.y+size.y*.34f);
            ImDrawList *draw=ImGui::GetBackgroundDrawList();
            draw->AddRectFilled(origin,end,IM_COL32(119,112,95,245));
            draw->AddRect(origin,end,IM_COL32(40,37,30,255),0.0f,2.0f);
            float font=ImGui::GetFontSize()*1.2f;
            ImVec4 clip(origin.x+24,origin.y+20,end.x-24,end.y-16);
            draw->AddText(ImGui::GetFont(),font,ImVec2(clip.x,clip.y),IM_COL32(35,33,28,255),previous_text[other].c_str(),nullptr,end.x-origin.x-48,&clip);
        }
    } else {conversation[0]=0;previous_text[0].clear();previous_text[1].clear();}
    ImGui::PushFont(nullptr, ImGui::GetStyle().FontSizeBase*1.2f);
    ImGui::SetNextWindowPos(comic?ImVec2(size.x*(g_story_preview.dialogue_side?.19f:.025f),size.y*(g_story_preview.dialogue_side?.03f:.60f)):ImVec2(size.x*.5f,size.y*(takeover?.52f:.58f)),ImGuiCond_Always,comic?ImVec2(0,0):ImVec2(.5f,.5f));
    ImGui::SetNextWindowSize(ImVec2(comic?size.x*.78f:std::min(size.x*.84f,ImGui::GetFontSize()*(takeover?46:34)),0),ImGuiCond_Always);
    ImGui::SetNextWindowBgAlpha(0.96f);
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(24, 20));
    ImGui::PushStyleVar(ImGuiStyleVar_WindowRounding, takeover?0:6);
    ImGui::Begin("##djtt-story-preview", nullptr,
                 ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_AlwaysAutoResize |
                 (g_story_preview.interactive ? 0 : ImGuiWindowFlags_NoInputs) | ImGuiWindowFlags_NoSavedSettings |
                 ImGuiWindowFlags_NoFocusOnAppearing);
    if(!comic)ImGui::TextColored(phone?ImVec4(.08f,.22f,.35f,1):ImVec4(.92f,.74f,.36f,1),"%s",g_story_preview.title);
    if(!comic) {
        ImGui::TextUnformatted(g_story_preview.subtitle);
        ImGui::Spacing();ImGui::Separator();ImGui::Spacing();
    }
    bool picture_drawn=false;
    float body_x=ImGui::GetCursorPosX(),body_y=ImGui::GetCursorPosY(),portrait_w=0,portrait_h=0;
    if(g_story_preview.picture_width) {
        if(g_story_preview.narration_scene) {
            picture_drawn=story_scene_draw(size);
            if(!picture_drawn)ImGui::TextDisabled(g_story_preview.narration_voice ? "Waiting for the story narration..." : "Waiting for the story animation...");
        } else if(g_story_picture&&!strcmp(g_story_picture_token,g_story_preview.page_token)) {
            float available=ImGui::GetContentRegionAvail().x;
            // ANM geometry0 occupies the authored480x272 viewport. The PSP
            // texture's512x256 storage extent is not its displayed aspect.
            float aspect=g_story_preview.portrait ? (float)g_story_preview.picture_width/g_story_preview.picture_height : 480.0f/272.0f;
            float h=std::min(size.y*(g_story_preview.portrait ? .22f : .38f),available/aspect),w=h*aspect;
            if(comic) {
                h=std::min(size.y*.245f,available*.24f/aspect);w=h*aspect;portrait_w=w;portrait_h=h;
                ImGui::SetCursorPosX(body_x+(g_story_preview.dialogue_side?available-w:0));
            } else ImGui::SetCursorPosX(ImGui::GetCursorPosX()+std::max(0.0f,(available-w)*0.5f));
            ImGui::Image(g_story_picture->GetTexRef(),ImVec2(w,h));
            picture_drawn=ImGui::IsItemVisible();
        } else ImGui::TextDisabled("Waiting for the story illustration...");
        if(picture_drawn&&strcmp(g_story_picture_announced,g_story_preview.page_token)) {
            memcpy(g_story_picture_announced,g_story_preview.page_token,sizeof g_story_picture_announced);
            fprintf(stderr,"[DJTT-SCENE-PICTURE] token=%s width=%d height=%d; source RGBA drawn\n",
                g_story_preview.page_token,g_story_preview.picture_width,g_story_preview.picture_height);fflush(stderr);
        }
        ImGui::Spacing();
    }
    if(comic&&portrait_w)ImGui::SetCursorPos(ImVec2(body_x+(g_story_preview.dialogue_side?0:portrait_w+24),body_y));
    ImGui::PushTextWrapPos(comic&&portrait_w&&g_story_preview.dialogue_side?ImGui::GetWindowWidth()-portrait_w-48:0);
    ImGui::TextUnformatted(g_story_preview.body);
    ImGui::PopTextWrapPos();
    ImGui::Spacing();
    if(comic&&portrait_w)ImGui::SetCursorPos(ImVec2(body_x,std::max(ImGui::GetCursorPosY(),body_y+portrait_h+8)));
    if(!takeover)ImGui::TextDisabled(g_story_preview.portrait ? "Story portrait preview" : g_story_preview.narration_voice ? "Narrated story preview" : g_story_preview.narration_scene ? "Animated narration preview" : g_story_preview.picture_width ? "Illustrated narration preview" : g_story_preview.interactive ? "Story text prototype" : "Research preview / DJFFNY combat");
    if(g_story_preview.interactive&&(!g_story_preview.picture_width||picture_drawn)) {
        static char token[65];static UiTick since;static unsigned frames,selected_mask,picture_revision;static int crew_cursor,fighter_cursor;static bool armed,sent;
        if(strcmp(token,g_story_preview.page_token)) {
            memcpy(token,g_story_preview.page_token,sizeof token);memcpy(g_story_visible_token,token,sizeof token);since=ui_ticks();frames=selected_mask=0;crew_cursor=fighter_cursor=0;armed=sent=false;picture_revision=g_story_picture_revision;
            fprintf(stderr,"[DJTT-SCENE-PAGE] token=%s; awaiting UI confirmation\n",token);
            fflush(stderr);
        }
        if(g_story_preview.picture_width&&picture_revision!=g_story_picture_revision&&!sent) {
            picture_revision=g_story_picture_revision;since=ui_ticks();frames=0;armed=false;
        }
        ++frames;
        bool held=ImGui::IsKeyDown(ImGuiKey_Enter)||ImGui::IsKeyDown(ImGuiKey_GamepadStart)||
            (g_story_preview.selection_count&&(ImGui::IsKeyDown(ImGuiKey_Space)||ImGui::IsKeyDown(ImGuiKey_GamepadFaceDown)));
        if(!held)armed=true;
        bool ready=armed&&!sent&&frames>=3&&ui_ticks()-since>=250;
        g_story_test_ready=ready;
        if(g_story_preview.selection_count) {
            ImGui::TextUnformatted("Up / Down: choose row. Space / A: toggle. Enter / Start: confirm.");
            // Own row navigation explicitly. ImGui's first gamepad activation
            // can otherwise just enter navigation mode and discard a toggle.
            ImGui::PushItemFlag(ImGuiItemFlags_NoNav,true);
            if(ready) {
                if(ImGui::IsKeyPressed(ImGuiKey_UpArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadUp))
                    crew_cursor=(crew_cursor+g_story_preview.selection_count-1)%g_story_preview.selection_count;
                if(ImGui::IsKeyPressed(ImGuiKey_DownArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadDown))
                    crew_cursor=(crew_cursor+1)%g_story_preview.selection_count;
                if(ImGui::IsKeyPressed(ImGuiKey_Space,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadFaceDown,false)) {
                    unsigned count=0;for(unsigned bits=selected_mask;bits;bits>>=1)count+=bits&1;
                    if(selected_mask&(1u<<crew_cursor))selected_mask&=~(1u<<crew_cursor);
                    else if(count<(unsigned)g_story_preview.selection_maximum)selected_mask|=1u<<crew_cursor;
                }
            }
            ImGui::BeginDisabled(!ready);
            for(int i=0;i<g_story_preview.selection_count;++i) {
                bool chosen=(selected_mask&(1u<<i))!=0;
                ImGui::PushID(i);
                ImGui::TextUnformatted(i==crew_cursor ? ">" : " ");ImGui::SameLine();
                if(ImGui::Checkbox(g_story_preview.selection_labels[i],&chosen)) {
                    crew_cursor=i;
                    unsigned count=0;for(unsigned bits=selected_mask;bits;bits>>=1)count+=bits&1;
                    if(!chosen)selected_mask&=~(1u<<i);
                    else if(count<(unsigned)g_story_preview.selection_maximum)selected_mask|=1u<<i;
                }
                ImGui::PopID();
            }
            ImGui::EndDisabled();
        }
        if(g_story_preview.fighter_count) {
            ImGui::TextUnformatted(g_story_preview.menu ? "Up / Down: choose. Enter / Start: confirm." : "Up / Down: choose fighter. Enter / Start: confirm.");
            ImGui::PushItemFlag(ImGuiItemFlags_NoNav,true);
            bool moved=false;
            if(ready) {
                if(ImGui::IsKeyPressed(ImGuiKey_UpArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadUp)) {
                    fighter_cursor=(fighter_cursor+g_story_preview.fighter_count-1)%g_story_preview.fighter_count;moved=true;
                }
                if(ImGui::IsKeyPressed(ImGuiKey_DownArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadDown)) {
                    fighter_cursor=(fighter_cursor+1)%g_story_preview.fighter_count;moved=true;
                }
            }
            float list_height=std::min(size.y*.30f,ImGui::GetTextLineHeightWithSpacing()*(g_story_preview.fighter_count+1));
            ImGui::BeginChild("##crew-fighter-list",ImVec2(0,list_height),ImGuiChildFlags_Borders);
            ImGui::BeginDisabled(!ready);
            for(int i=0;i<g_story_preview.fighter_count;++i) {
                ImGui::PushID(i);
                if(ImGui::Selectable(g_story_preview.fighter_labels[i],i==fighter_cursor))fighter_cursor=i;
                if(moved&&i==fighter_cursor)ImGui::SetScrollHereY(.5f);
                ImGui::PopID();
            }
            ImGui::EndDisabled();ImGui::EndChild();
            ImGui::Text("Selected: %s",g_story_preview.fighter_labels[fighter_cursor]);
        }
        ImGui::BeginDisabled(!ready);
        bool clicked=ImGui::Button(comic ? "NEXT (Enter / Start)" : g_story_preview.menu ? "Confirm (Enter / Start)" : g_story_preview.fighter_count ? "Use fighter (Enter / Start)" : g_story_preview.selection_count ? "Confirm crew (Enter / Start)" : "Continue (Enter / Start)");
        ImGui::EndDisabled();
        if(g_story_preview.selection_count||g_story_preview.fighter_count)ImGui::PopItemFlag();
        bool pressed=ImGui::IsKeyPressed(ImGuiKey_Enter,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadStart,false);
        bool confirmed=false;
        if(ready&&(clicked||pressed)) {
            confirmed=g_story_preview.fighter_count ?
                djtt_story_preview_pick(&g_story_preview,getenv("RECOMP_DJTT_SCENE_ACK_DIR"),(unsigned)fighter_cursor)!=0 : g_story_preview.selection_count ?
                djtt_story_preview_choose(&g_story_preview,getenv("RECOMP_DJTT_SCENE_ACK_DIR"),selected_mask)!=0 :
                djtt_story_preview_confirm(&g_story_preview,getenv("RECOMP_DJTT_SCENE_ACK_DIR"))!=0;
        }
        if(confirmed) {
            sent=true;
            if(g_story_preview.narration_voice) {
                g_story_scene_clock.stopped=true;
                if(!g_story_scene_clock.paused)g_story_scene_clock.paused=ui_ticks();
                fprintf(stderr,"[DJTT-NARRATION-CONFIRM] token=%s; voice confirmation accepted\n",token);fflush(stderr);
                djtt_narration_audio_request(getenv("RECOMP_DJTT_STORY_PREVIEW"),token,g_story_preview.voice_sha256,3);
            }
            if(g_story_preview.fighter_count)
                fprintf(stderr,g_story_preview.menu ? "[DJTT-MENU-SELECTION] token=%s row=%d; UI row only\n" : "[DJTT-FIGHTER-SELECTION] token=%s row=%d; UI row only\n",token,fighter_cursor);
            if(g_story_preview.selection_count)
                fprintf(stderr,"[DJTT-CREW-SELECTION] token=%s mask=%u; UI rows only\n",token,selected_mask);
            fprintf(stderr,"[DJTT-SCENE-ACK] token=%s drawn_frames=%u; UI confirmation only\n",token,frames);
            fflush(stderr);
        }
        if(sent)ImGui::TextDisabled("Continuing...");
    }
    ImGui::End();
    ImGui::PopStyleVar(2);
    ImGui::PopFont();
    if(takeover)ImGui::PopStyleColor(7);
}
#endif

// ---- small helpers --------------------------------------------------------------------------

static RecompSetting *find(const char *section, const char *key)
{
    return recomp_settings_find(section, key);
}

static std::string get_text(const char *section, const char *key)
{
    char buf[RECOMP_SETTING_TEXT_MAX];
    recomp_settings_get_text(section, key, buf, sizeof(buf), "");
    return buf;
}

static bool g_save_failed = false;

// A Mods job that may compile fighter packs: compose them for the chosen language,
// so the manifest still matches at Play and Play needs no Python (review feedback S4).
static bool mod_job(const char *command, const std::string &id)
{
    char language[RECOMP_SETTING_TEXT_MAX];
    recomp_settings_get_text("language", "pack", language, sizeof language, "");
    pcui::mod_set_language(language);
    return pcui::mod_start(command, id);
}
static void commit()
{
    pcui::clear_action_status();
    g_save_failed = pc_settings_save_checked() != 0;
}
static UiMode g_mode = UI_LAUNCHER;
struct UiTestTarget
{
    ImVec2 center;
    bool visible;
};
static std::map<std::string, UiTestTarget> g_targets;
static std::string g_reveal_target;
static std::string g_help;
void ui_target(const char *name)
{
    if (!getenv("RECOMP_LAUNCHER_SCRIPT"))
        return;
    ImVec2 a = ImGui::GetItemRectMin(), b = ImGui::GetItemRectMax();
    ImVec2 center((a.x + b.x) * .5f, (a.y + b.y) * .5f);
    auto *draw = ImGui::GetWindowDrawList();
    ImVec2 lo = draw->GetClipRectMin(), hi = draw->GetClipRectMax();
    bool visible =
        ImGui::IsItemVisible() && center.x >= lo.x && center.y >= lo.y && center.x < hi.x && center.y < hi.y;
    g_targets[name] = {center, visible};
    if (g_reveal_target == name && !visible)
        ImGui::SetScrollHereY(.5f);
}
bool ui_test_target(const char *name, float *x, float *y)
{
    auto it = g_targets.find(name);
    if (it == g_targets.end() || !it->second.visible)
    {
        g_reveal_target = name;
        return false;
    }
    g_reveal_target.clear();
    *x = it->second.center.x;
    *y = it->second.center.y;
    return true;
}

static const char *k_control_labels[INPUT_CONTROL_COUNT] = {
    "D-pad up",
    "D-pad down",
    "D-pad left",
    "D-pad right",
    "Start",
    "Back",
    "Left stick click",
    "Right stick click",
    "A",
    "B",
    "X",
    "Y",
    "Black",
    "White",
    "Left trigger",
    "Right trigger",
    "Left stick up",
    "Left stick down",
    "Left stick left",
    "Left stick right",
    "Right stick up",
    "Right stick down",
    "Right stick left",
    "Right stick right",
};

static const char *friendly(const char *section, const char *key)
{
    struct Label { const char *section, *key, *text; };
    static const Label labels[] = {
        {"language", "pack", "Language mod"},
        {"language", "story_subtitles", "Story cutscene subtitles"},
        {"language", "voice_subtitles", "Voice subtitles (intros, fights, shops)"},
        {"language", "subtitle_size", "Subtitle size"},
        {"language", "game", "Game language"},
        {"audio", "output", "Audio output"},
        {"display", "fullscreen", "Full screen"},
        {"display", "window_width", "Window width"},
        {"display", "window_height", "Window height"},
        {"display", "aspect", "Aspect ratio"},
        {"display", "render_scale", "Render resolution"},
        {"display", "filter", "Image scaling"},
        {"display", "vsync", "Vsync"},
        {"display", "gamma", "Original brightness curve"},
        {"display", "brightness", "Brightness"},
        {"display", "vignette", "Vignette"},
        {"display", "vignette_strength", "Vignette strength (%)"},
        {"display", "color_tint", "Colour tint (%)"},
        {"display", "scratches", "Film scratches"},
        {"display", "texture_mips", "Reduce texture shimmer (mipmaps)"},
        {"display", "anisotropy", "Anisotropic filtering"},
        {"display", "msaa", "Anti-aliasing (MSAA)"},
        {"display", "widescreen_hud", "Fight HUD position"},
        {"display", "widescreen_cutscenes", "Story cutscenes"},
        {"display", "widescreen_side_fill", "Side bars"},
        {"display", "widescreen_fov_cap", "Widest field of view (degrees)"},
        {"textures", "enabled", "Enable texture mods"},
        {"textures", "packs", "Pack folders"},
        {"textures", "cache_mb", "Texture memory budget (MiB)"},
        {"textures", "dump", "Capture source textures"},
        {"textures", "dump_limit", "Maximum new captures"},
        {"input", "keyboard_player", "Keyboard and mouse play as"},
        {"input", "players", "Reserved player slots"},
        {"input", "backend", "Controller compatibility mode"},
        {"input", "rumble", "Vibration strength"},
        {"input", "rumble_floor", "Minimum vibration strength"},
        {"input", "rumble_min_ms", "Minimum vibration duration (ms)"},
        {"input", "rumble_on_connect", "Buzz a pad when it connects"},
        {"input", "hide_cursor", "Hide the pointer when idle"},
        {"input", "confine_cursor", "Keep the pointer in the window (full screen)"},
        {"gamepad", "left_deadzone", "Left stick dead zone"},
        {"gamepad", "right_deadzone", "Right stick dead zone"},
        {"gamepad", "trigger_threshold", "Trigger threshold"},
        {"gamepad", "button_threshold", "Button threshold"},
        {"gamepad", "left_stick", "Left stick comes from"},
        {"gamepad", "right_stick", "Right stick comes from"},
        {"launcher", "skip", "Skip the launcher at start"},
        {"launcher", "check_updates", "Check for updates when the app starts"},
        {"ui", "scale", "Text and control size"},
        {"debug", "unlock_all", "Unlock all fighters and venues"},
        {"debug", "skip_intro", "Skip startup movies and legal screen"},
        {"ui", "overlay_pad", "Open PC settings (controller shortcut)"},
        {"ui", "overlay_key", "Open PC settings (keyboard shortcut)"},
        {"debug", "record", "Record a diagnostic session"},
        {"debug", "performance_report", "Report detail"},
        {"debug", "mark_key", "Mark key"},
        {"debug", "mark_pad", "Mark pad buttons"},
        {"debug", "record_fps", "Pictures kept a second"},
        {"debug", "record_seconds", "Seconds kept before a mark"},
        {"debug", "record_audio", "Keep the sound"},
        {"debug", "record_game_state", "Log fighters and match events"},
        {"debug", "auto_bundle_hitch_ms", "Bundle a hitch longer than (ms)"},
        {"debug", "hang_seconds", "Bundle a hang after (s)"},
        {"debug", "keep_sessions", "Sessions kept whole"},
        {"debug", "record_guest_ram", "Crash bundles hold game memory"},
        {"songs", "restored", "Restore Holler If Ya Hear Me - 2Pac (menu and stage)"},
        {"songs", "custom", "Your own songs"},
        {"songs", "folders", "More song folders"},
        {"songs", "skip_pad", "Next song (pad)"},
        {"songs", "restart_pad", "Song from the start (pad)"},
        {"songs", "skip_key", "Next song (key)"},
        {"songs", "restart_key", "Song from the start (key)"},
        {"cheats", "infinite_health", "Infinite health"},
        {"cheats", "max_blazin", "Max Blazin'"},
        {"cheats", "no_regen", "No health regeneration"},
        {"cheats", "fighter_size", "Fighter size"},
        {"cheats", "instant_ko", "Instant KO shortcut"},
        {"cheats", "battle_cpu_p1", "CPU controls Player 1 in Battle"},
        {"cheats", "story_hero", "Play Story fights as"},
        {"cheats", "story_randomizer", "Story Randomizer (Experimental)"},
        {"cheats", "story_randomizer_all", "Randomize Everything"},
        {"cheats", "story_randomizer_native_scaling", "Enable native difficulty scaling for Randomizer"},
    };
    for (const Label &l : labels)
        if (!strcmp(l.section, section) && !strcmp(l.key, key)) return l.text;
    return key;
}

// ---- restart-needed tracking ----------------------------------------------------------------

struct StartValue { std::string section, key, text; };
static std::vector<StartValue> g_start_values;

static std::string value_text(const RecompSetting *s)
{
    char buf[RECOMP_SETTING_TEXT_MAX];
    return recomp_settings_format(s, s->stored, buf, sizeof(buf));
}

static void remember_start_values()
{
    if (!g_start_values.empty()) return;
    for (size_t i = 0; i < recomp_settings_count(); i++) {
        RecompSetting *s = recomp_settings_at(i);
        if ((s->flags & RECOMP_SETTING_RESTART) ||
            (!strcmp(s->section, "display") && !strcmp(s->key, "aspect")))
            g_start_values.push_back({ s->section, s->key, value_text(s) });
    }
}

static std::string restart_needed()
{
    std::string out;
    for (const StartValue &v : g_start_values) {
        RecompSetting *s = find(v.section.c_str(), v.key.c_str());
        if (s && value_text(s) != v.text) {
            if (v.key == "aspect")
            {
                int before = 0;
                for (int i = 0; s->choices[i]; i++)
                    if (v.text == s->choices[i])
                        before = i;
                if (!pcui::aspect_next_launch(before, s->stored))
                    continue;
            }
            if (!out.empty()) out += ", ";
            out += friendly(v.section.c_str(), v.key.c_str());
        }
    }
    return out;
}

// ---- learning a key or a pad button ------------------------------------------------------------

namespace {

struct Capture {
    enum Kind { NONE, KEY, PAD } kind = NONE;
    std::string section, key;       // the setting that gets the result
    bool append = false;            // keyboard bindings take up to four keys; others take one
    UiTick armed_at = 0;
};

Capture g_capture;
bool g_pad_prev[INPUT_SRC_COUNT];

void capture_start(Capture::Kind kind, const char *section, const char *key, bool append)
{
    g_capture.kind = kind;
    g_capture.section = section;
    g_capture.key = key;
    g_capture.append = append;
    g_capture.armed_at = ui_ticks() + 250;     // the click that started it is not the answer
    memset(g_pad_prev, 1, sizeof(g_pad_prev));       // a button already down does not count
}

void capture_cancel() { g_capture.kind = Capture::NONE; }

void capture_commit_key(int vk)
{
    const char *raw_name = xbox_InputMap_KeyName(vk);
    if (!raw_name) return;
    std::string name = raw_name;
    if (name.size() > 1) name[0] = (char)toupper((unsigned char)name[0]);     // "space" -> "Space"
    std::string text = name;
    if (g_capture.append) {
        std::string old = get_text(g_capture.section.c_str(), g_capture.key.c_str());
        InputBindings b;
        memset(&b, 0, sizeof(b));
        xbox_InputMap_BindingsParse(&b, 0, old.c_str());
        for (int i = 0; i < b.count[0]; i++)
            if (b.key[0][i] == vk) { capture_cancel(); return; }       // already there
        if (b.count[0] >= INPUT_BINDINGS_PER_CONTROL) { capture_cancel(); return; }
        if (!old.empty() && old != "none") text = old + ", " + name;
    }
    recomp_settings_set_text(g_capture.section.c_str(), g_capture.key.c_str(), text.c_str());
    commit();
    capture_cancel();
}

} // namespace

bool ui_capturing() { return g_capture.kind != Capture::NONE; }

#if defined(PCUI_WIN32)
bool ui_capture_message(HWND, UINT msg, WPARAM wp, LPARAM lp)
{
    if (g_capture.kind != Capture::KEY) return false;
    bool armed = ui_ticks() >= g_capture.armed_at;
    switch (msg) {
    case WM_KEYDOWN: case WM_SYSKEYDOWN: {
        int vk = pc_input_vk_from_message(wp, lp);
        if (vk == VK_ESCAPE) { capture_cancel(); return true; }
        if (armed && vk != VK_F11 && vk != VK_MENU) capture_commit_key(vk);
        return true;
    }
    case WM_KEYUP: case WM_SYSKEYUP: case WM_CHAR: case WM_SYSCHAR:
        return true;
    case WM_LBUTTONDOWN: case WM_RBUTTONDOWN:     // clicks are the menu's: the left and right buttons have buttons of their own
        return false;
    case WM_MBUTTONDOWN: if (armed) capture_commit_key(VK_MBUTTON); return true;
    case WM_XBUTTONDOWN:
        if (armed) capture_commit_key(HIWORD(wp) == XBUTTON1 ? VK_XBUTTON1 : VK_XBUTTON2);
        return true;
    case WM_MOUSEWHEEL:
        if (armed) capture_commit_key(GET_WHEEL_DELTA_WPARAM(wp) > 0 ? XBOX_VK_WHEEL_UP : XBOX_VK_WHEEL_DOWN);
        return true;
    }
    return false;
}
#else
bool ui_capture_sdl_event(const SDL_Event *e)
{
    if (g_capture.kind != Capture::KEY) return false;
    bool armed = ui_ticks() >= g_capture.armed_at;
    switch (e->type) {
    case SDL_EVENT_KEY_DOWN: {
        int vk = host_posix_vk_from_scancode(e->key.scancode);
        if (vk == VK_ESCAPE) { capture_cancel(); return true; }
        if (armed && vk && !e->key.repeat && vk != VK_F11 && vk != VK_MENU && vk != 0xA4 && vk != 0xA5)
            capture_commit_key(vk);
        return true;
    }
    case SDL_EVENT_KEY_UP: case SDL_EVENT_TEXT_INPUT:
        return true;
    case SDL_EVENT_MOUSE_BUTTON_DOWN:
        // Clicks are the menu's: the left and right buttons have buttons of their own.
        if (e->button.button == SDL_BUTTON_MIDDLE) { if (armed) capture_commit_key(VK_MBUTTON); return true; }
        if (e->button.button == SDL_BUTTON_X1) { if (armed) capture_commit_key(VK_XBUTTON1); return true; }
        if (e->button.button == SDL_BUTTON_X2) { if (armed) capture_commit_key(VK_XBUTTON2); return true; }
        return false;
    case SDL_EVENT_MOUSE_WHEEL:
        if (armed && e->wheel.y != 0)
            capture_commit_key(e->wheel.y > 0 ? XBOX_VK_WHEEL_UP : XBOX_VK_WHEEL_DOWN);
        return true;
    }
    return false;
}
#endif

// Pads: the first button pressed on any of them becomes the answer.
static void capture_poll_pad()
{
    if (g_capture.kind != Capture::PAD) return;
    for (int slot = 0; slot < 4; slot++) {
        InputRaw raw;
        if (!xbox_HostInputRawPad(slot, &raw)) continue;
        for (int s = INPUT_SRC_SOUTH; s < INPUT_SRC_COUNT; s++) {
            bool down = raw.src[s] >= 16384;
            if (down && !g_pad_prev[s] && ui_ticks() >= g_capture.armed_at) {
                recomp_settings_set_text(g_capture.section.c_str(), g_capture.key.c_str(), xbox_InputMap_SourceName(s));
                commit();
                capture_cancel();
                return;
            }
            g_pad_prev[s] = down;
        }
    }
}

// ---- pads drive the menu --------------------------------------------------------------------------

void ui_feed_gamepad()
{
    ImGuiIO &io = ImGui::GetIO();
    InputRaw all;
    memset(&all, 0, sizeof(all));
    for (int slot = 0; slot < 4; slot++) {
        InputRaw raw;
        if (!xbox_HostInputRawPad(slot, &raw)) continue;
        for (int s = 0; s < INPUT_SRC_COUNT; s++)
            if (raw.src[s] > all.src[s]) all.src[s] = raw.src[s];
    }
    io.BackendFlags |= ImGuiBackendFlags_HasGamepad;
    auto key = [&](ImGuiKey k, int src) { io.AddKeyEvent(k, all.src[src] >= 16384); };
    auto analog = [&](ImGuiKey k, int src) {
        float v = all.src[src] / 32767.0f;
        io.AddKeyAnalogEvent(k, v > 0.25f, v > 0.25f ? v : 0.0f);
    };
    // Detecting a button for a binding must not also press the menu.
    bool detecting = g_capture.kind == Capture::PAD;
    if (detecting) {
        for (int k = ImGuiKey_GamepadStart; k <= ImGuiKey_GamepadRStickRight; k++) io.AddKeyEvent((ImGuiKey)k, false);
        return;
    }
    key(ImGuiKey_GamepadDpadUp, INPUT_SRC_DPAD_UP);      key(ImGuiKey_GamepadDpadDown, INPUT_SRC_DPAD_DOWN);
    key(ImGuiKey_GamepadDpadLeft, INPUT_SRC_DPAD_LEFT);  key(ImGuiKey_GamepadDpadRight, INPUT_SRC_DPAD_RIGHT);
    key(ImGuiKey_GamepadFaceDown, INPUT_SRC_SOUTH);      key(ImGuiKey_GamepadFaceRight, INPUT_SRC_EAST);
    key(ImGuiKey_GamepadFaceLeft, INPUT_SRC_WEST);       key(ImGuiKey_GamepadFaceUp, INPUT_SRC_NORTH);
    key(ImGuiKey_GamepadL1, INPUT_SRC_LEFT_SHOULDER);    key(ImGuiKey_GamepadR1, INPUT_SRC_RIGHT_SHOULDER);
    key(ImGuiKey_GamepadStart, INPUT_SRC_START);         key(ImGuiKey_GamepadBack, INPUT_SRC_BACK);
    analog(ImGuiKey_GamepadL2, INPUT_SRC_LEFT_TRIGGER);  analog(ImGuiKey_GamepadR2, INPUT_SRC_RIGHT_TRIGGER);
    analog(ImGuiKey_GamepadLStickUp, INPUT_SRC_LSTICK_UP);     analog(ImGuiKey_GamepadLStickDown, INPUT_SRC_LSTICK_DOWN);
    analog(ImGuiKey_GamepadLStickLeft, INPUT_SRC_LSTICK_LEFT); analog(ImGuiKey_GamepadLStickRight, INPUT_SRC_LSTICK_RIGHT);
}

// ---- context, fonts, style -----------------------------------------------------------------------

// Beyond the display's own scaling, a window much bigger than the game's 1280x960 default (full screen
// on a large monitor) gets bigger text, so the screen is as easy to read as it is in a window.
static float g_extra_scale = 1.0f;

static float display_scale(UiWindow window)
{
    float dpi = g_extra_scale;
#if defined(PCUI_WIN32)
    if (window) {
        UINT d = GetDpiForWindow(window);
        if (d) dpi *= d / 96.0f;
    }
#elif defined(_WIN32)
    // The app's SDL window on Windows: SDL measures it in pixels and reports the display's scaling
    // apart (docs/README-highdpi.md in SDL), so the screen is enlarged by it here.
    if (window) {
        float s = SDL_GetWindowDisplayScale((SDL_Window *)window) / SDL_GetWindowPixelDensity((SDL_Window *)window);
        if (s > 0.0f) dpi *= s;
    }
#else
    // The window's points are not its pixels on a Retina display, and the screen is drawn in points
    // (the launcher) or already sized by the picture's height (the overlay): nothing to add.
    (void)window;
#endif
    int percent = recomp_settings_get("ui", "scale", 100);
    return dpi * (percent / 100.0f);
}

static float g_scale_applied;

struct ModThumbnail {
    ImTextureData texture;
    std::string version;
    bool ready = false;
};
static std::map<std::string, ModThumbnail> g_mod_thumbnails;

void ui_apply_scale(UiWindow window)
{
    float s = display_scale(window);
    float &applied = g_scale_applied;
    ImGuiStyle &style = ImGui::GetStyle();
    if (s == applied) return;
    applied = s;
    pcui::theme(s);
}

void ui_context_begin(UiWindow window)
{
    IMGUI_CHECKVERSION();
    ImGui::CreateContext();
    pcui::clear_action_status();
    ImGuiIO &io = ImGui::GetIO();
    io.IniFilename = nullptr;
    io.LogFilename = nullptr;
    io.ConfigFlags |= ImGuiConfigFlags_NavEnableKeyboard | ImGuiConfigFlags_NavEnableGamepad;
    io.ConfigNavCaptureKeyboard = true;
    g_scale_applied = 0.0f;                 // a new context has not been styled yet
    // The system's UI font reads better than the built-in one at small sizes.
#if defined(_WIN32)
    char font[MAX_PATH];
    if (GetWindowsDirectoryA(font, sizeof(font))) {
        strcat(font, "\\Fonts\\segoeui.ttf");
        if (GetFileAttributesA(font) != INVALID_FILE_ATTRIBUTES)
            io.Fonts->AddFontFromFileTTF(font, 17.0f);
    }
#else
    static const char *const fonts[] = {
        "/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    };
    struct stat st;
    for (const char *font : fonts)
        if (stat(font, &st) == 0 && io.Fonts->AddFontFromFileTTF(font, 17.0f)) break;
#endif
    if (io.Fonts->Fonts.empty()) io.Fonts->AddFontDefault();
    pcui::load_display_font();
    ui_apply_scale(window);
    remember_start_values();
}

void ui_context_end()
{
    // The renderer has already shut down and released the GPU copies.
    for (auto &entry : g_mod_thumbnails)
        if (entry.second.texture.RefCount) ImGui::UnregisterUserTexture(&entry.second.texture);
    g_mod_thumbnails.clear();
    ImGui::DestroyContext();
    g_capture.kind = Capture::NONE;
    g_start_values.clear();         // what was changed in the launcher has been applied: the overlay starts afresh
}

// ---- generic setting widgets --------------------------------------------------------------------------

// A hover tooltip for the last item, wrapped: ImGui's own one-line tooltip does not wrap, and the longer
// help texts ran past the right edge of the window and were cut off.
static void item_tooltip(const char *text)
{
    if (!ImGui::IsItemHovered(ImGuiHoveredFlags_ForTooltip))
        return;
    const auto &style = ImGui::GetStyle();
    ImVec2 area = ImGui::GetIO().DisplaySize;
    float margin = 8 * style.FontScaleMain;
    float font_size = ImGui::GetFontSize(), minimum_font = std::min(font_size, 17.0f);
    float wrap;
    ImVec2 text_size;
    for (;;)
    {
        ImGui::PushFont(nullptr, font_size / style.FontScaleMain);
        wrap = std::max(1.0f, std::min(ImGui::GetFontSize() * 35.0f,
                                     area.x - 2 * (margin + style.WindowPadding.x)));
        text_size = ImGui::CalcTextSize(text, nullptr, false, wrap);
        if (text_size.y + 2 * style.WindowPadding.y <= area.y - 2 * margin || font_size <= minimum_font)
            break;
        ImGui::PopFont();
        font_size = std::max(minimum_font, font_size * .9f);
    }
    ImVec2 size(text_size.x + 2 * style.WindowPadding.x, text_size.y + 2 * style.WindowPadding.y);
    ImVec2 mouse = ImGui::GetIO().MousePos;
    // ImGui may place a tall tooltip outside the viewport when no side of the pointer fits it.
    ImGui::SetNextWindowPos(ImVec2(
        std::clamp(mouse.x + 12 * style.FontScaleMain, margin, std::max(margin, area.x - margin - size.x)),
        std::clamp(mouse.y + 20 * style.FontScaleMain, margin, std::max(margin, area.y - margin - size.y))));
    if (!ImGui::BeginTooltip())
    {
        ImGui::PopFont();
        return;
    }
    ImGui::PushTextWrapPos(ImGui::GetCursorPosX() + wrap);
    ImGui::TextUnformatted(text);
    ImGui::PopTextWrapPos();
    ImGui::EndTooltip();
    ImGui::PopFont();
}

// A bool, integer, choice or text setting as its natural control. Returns true when it changed.
static bool setting_widget(RecompSetting *s, const char *label = nullptr, bool stacked = false)
{
    if (!s)
        return false;
    if (!label)
        label = friendly(s->section, s->key);
    // An explicit pack list enables/disables texture replacements independently of the file switch.
    RecompSetting *packs = find("textures", "packs");
    bool pack_override = !strcmp(s->section, "textures") && !strcmp(s->key, "enabled") && packs &&
                         packs->source == RECOMP_SETTING_FROM_ENV;
    bool quick_field = stacked;
    stacked = stacked || ImGui::GetContentRegionAvail().x < ImGui::GetFontSize() * 36;
    bool locked = s->source == RECOMP_SETTING_FROM_ENV || pack_override, changed = false;
    int value = pack_override ? packs->value_text[0] != 0 : locked ? s->value : s->stored;
    ImGui::PushID(s);
    const char *control = stacked ? "##value" : label;
    if (stacked)
    {
        ImGui::PushStyleColor(ImGuiCol_Text, ImGui::GetStyleColorVec4(ImGuiCol_TextDisabled));
        ImGui::TextWrapped("%s", label);
        ImGui::PopStyleColor();
        ImGui::SetNextItemWidth(-1);
    }
    if (locked)
        ImGui::BeginDisabled();
    switch (s->type)
    {
    case RECOMP_SETTING_BOOL:
        if (stacked)
        {
            const char *off = !strcmp(s->key, "fullscreen") ? "Windowed" : "Off";
            const char *on = !strcmp(s->key, "fullscreen") ? "Borderless fullscreen" : "On";
            if (ImGui::BeginCombo(control, value ? on : off))
            {
                for (int i = 0; i < 2; i++)
                {
                    if (ImGui::Selectable(i ? on : off, value == i))
                        changed = recomp_settings_set(s->section, s->key, i) > 0;
                    ui_target((std::string(s->section) + "." + s->key + (i ? ".on" : ".off")).c_str());
                }
                ImGui::EndCombo();
            }
        }
        else
        {
            bool v = value != 0;
            if (ImGui::Checkbox(control, &v))
                changed = recomp_settings_set(s->section, s->key, v) > 0;
        }
        break;
    case RECOMP_SETTING_INT: {
        if (!stacked)
            ImGui::SetNextItemWidth(ImGui::GetFontSize() * 14);
        int v = value;
        if (!strcmp(s->key, "render_scale"))
        {
            char current[64];
            snprintf(current, sizeof current, "%dx (%dp)%s", v, v * 480, v == 2 ? " - Balanced" : v == 3 ? " - Sharper" : "");
            if (ImGui::BeginCombo(control, current))
            {
                for (int i = 1; i <= 4; i++)
                {
                    char item[64];
                    snprintf(item, sizeof item, "%dx (%dp)%s", i, i * 480, i == 2 ? " - Balanced" : i == 3 ? " - Sharper" : "");
                    if (ImGui::Selectable(item, v == i))
                        changed = recomp_settings_set(s->section, s->key, i) > 0;
                }
                ImGui::EndCombo();
            }
        }
        else if (s->max - s->min > 2000)
        {
            if (ImGui::InputInt(control, &v, 10, 100))
                changed = recomp_settings_set(s->section, s->key, v) > 0;
        }
        else if (pcui::slider_int(control, &v, s->min, s->max))
            changed = recomp_settings_set(s->section, s->key, v) > 0;
        break;
    }
    case RECOMP_SETTING_ENUM:
        if (!stacked)
            ImGui::SetNextItemWidth(ImGui::GetFontSize() * 14);
        if (ImGui::BeginCombo(control, s->choices[value]))
        {
            for (int i = 0; s->choices[i]; i++)
                if (ImGui::Selectable(s->choices[i], i == value))
                    changed = recomp_settings_set(s->section, s->key, i) > 0;
            ImGui::EndCombo();
        }
        break;
    case RECOMP_SETTING_STRING: {
        char buf[RECOMP_SETTING_TEXT_MAX];
        snprintf(buf, sizeof buf, "%s", locked ? s->value_text : s->stored_text);
        if (!stacked)
            ImGui::SetNextItemWidth(ImGui::GetFontSize() * 22);
        if (ImGui::InputText(control, buf, sizeof buf))
            recomp_settings_set_text(s->section, s->key, buf);
        changed = ImGui::IsItemDeactivatedAfterEdit();
        break;
    }
    }
    std::string id = std::string(s->section) + "." + s->key;
    ui_target(id.c_str());
    if (ImGui::IsItemHovered(ImGuiHoveredFlags_AllowWhenDisabled) || ImGui::IsItemFocused())
        g_help = s->help ? s->help : label;
    if (locked)
        ImGui::EndDisabled();
    if (s->help)
        item_tooltip(s->help);
    if (locked)
    {
        ImGui::TextDisabled("Set for this run by %s", pack_override ? "RECOMP_TEXTURE_PACKS"
                                                      : s->env      ? s->env
                                                                    : "the environment");
    }
    else if (!quick_field && (s->flags & RECOMP_SETTING_RESTART))
    {
        if (!stacked)
            ImGui::SameLine();
        ImGui::TextDisabled(g_mode == UI_LAUNCHER ? "(on Play)" : "(next launch)");
    }
    ImGui::PopID();
    if (changed)
        commit();
    return changed;
}

static void settings_group(const char *section, std::initializer_list<const char *> keys)
{
    for (const char *key : keys) {
        RecompSetting *s = find(section, key);
        if (s) setting_widget(s);
    }
}

// ---- the pages ----------------------------------------------------------------------------------------------

static void experience_widget()
{
    int current = pc_experience_current();
    ImGui::Text("Experience: %s", current == 0 ? "Original" : current == 1 ? "Modern" : "Custom");
    if (ImGui::GetContentRegionAvail().x > 400 * ImGui::GetStyle().FontScaleMain) ImGui::SameLine();
    static std::string preset_error;
    static int proposed = 1;
    if (ImGui::Button("Change experience")) {
        proposed = current == 0 ? 0 : 1;
        preset_error.clear();
        ImGui::OpenPopup("Choose experience");
    }
    ui_target("experience.change");
    ImVec2 area = ImGui::GetIO().DisplaySize;
    ImGui::SetNextWindowSize(ImVec2(std::min(560.0f * ImGui::GetStyle().FontScaleMain, area.x - 24),
                                  std::min(460.0f * ImGui::GetStyle().FontScaleMain, area.y - 24)), ImGuiCond_Appearing);
    if (ImGui::BeginPopupModal("Choose experience", nullptr, ImGuiWindowFlags_NoResize)) {
        ImGui::BeginChild("preset choices", ImVec2(0, -ImGui::GetFrameHeightWithSpacing() * 1.4f));
        ImGui::RadioButton("Modern - recommended", &proposed, 1);
        ui_target("experience.modern");
        ImGui::TextWrapped("Widescreen Auto, 2x (960p), high-quality scaling, mipmaps, 2x anti-aliasing and 16x texture filtering. Keeps the original scene effects. Upscaled Original Textures and downloadable texture packs are optional.");
        ImGui::Spacing();
        ImGui::RadioButton("Original", &proposed, 0);
        ui_target("experience.original");
        ImGui::TextWrapped("4:3, 1x (480p), original textures, mipmaps and 2x anti-aliasing. Keeps the original scene effects.");
        ImGui::Separator();
        ImGui::TextWrapped("Replaces graphics customisations, including brightness and widescreen framing. Keeps your display mode, window size, bindings, language, saves and installed mods. Original turns texture mods off; Modern keeps their current state.");
        if (!preset_error.empty()) ImGui::TextWrapped("%s", preset_error.c_str());
        ImGui::EndChild();
        if (ImGui::Button("Apply experience")) {
            int status = pc_experience_apply(proposed);
            g_save_failed = status > 0;
            if (status < 0) preset_error = "A launch environment override locks part of this preset. Remove the override before changing experience.";
            else ImGui::CloseCurrentPopup();
        }
        ui_target("experience.apply");
        ImGui::SameLine();
        if (ImGui::Button("Cancel") || ImGui::IsKeyPressed(ImGuiKey_Escape) || ImGui::IsKeyPressed(ImGuiKey_GamepadFaceRight)) ImGui::CloseCurrentPopup();
        ImGui::EndPopup();
    }
}
static void reset_topic(const char *label, std::initializer_list<const char *> sections)
{
    ImGui::PushID(label);
    if (ImGui::Button(label)) ImGui::OpenPopup("Reset this category?");
    ImVec2 area = ImGui::GetIO().DisplaySize;
    ImGui::SetNextWindowSizeConstraints(ImVec2(0, 0), ImVec2(area.x - 24, area.y - 24));
    if (ImGui::BeginPopupModal("Reset this category?", nullptr, ImGuiWindowFlags_AlwaysAutoResize)) {
        ImGui::PushTextWrapPos(ImGui::GetCursorPosX() + std::min(440.0f * ImGui::GetStyle().FontScaleMain, area.x - 70));
        ImGui::TextWrapped("Restore factory defaults for this category? Other settings, installed mods and saves stay as they are. Graphics factory defaults differ from Original and Modern presets.");
        ImGui::PopTextWrapPos();
        if (ImGui::Button("Reset category")) {
            for (size_t i = 0; i < recomp_settings_count(); ++i) {
                auto setting = recomp_settings_at(i);
                for (auto section : sections) if (!strcmp(setting->section, section))
                    recomp_settings_reset_to_default(setting->section, setting->key);
            }
            commit(); ImGui::CloseCurrentPopup();
        }
        ImGui::SameLine();
        if (ImGui::Button("Cancel") || ImGui::IsKeyPressed(ImGuiKey_Escape) || ImGui::IsKeyPressed(ImGuiKey_GamepadFaceRight)) ImGui::CloseCurrentPopup();
        ImGui::EndPopup();
    }
    ImGui::PopID();
}

static void page_display()
{
    experience_widget();
    ImGui::SeparatorText("Graphics and display");
    settings_group("display", {"fullscreen", "aspect", "render_scale", "brightness"});
    bool quality = ImGui::CollapsingHeader("Image quality");
    ui_target("graphics.quality");                  // scripted tests open the sections by name
    if (quality)
        settings_group("display", {"filter", "msaa", "texture_mips", "anisotropy", "vsync"});
    bool effects = ImGui::CollapsingHeader("Original visual effects");
    ui_target("graphics.effects");
    if (effects)
        settings_group("display", {"vignette", "vignette_strength", "color_tint", "scratches"});
    if (recomp_settings_get("display", "aspect", 0) >= 2 && ImGui::CollapsingHeader("Widescreen framing")) {
        settings_group("display", {"widescreen_hud", "widescreen_cutscenes", "widescreen_side_fill"});
        ImGui::TextWrapped("Auto chooses 16:9 or 16:10. Wider ratios are experimental. Original framing preserves the game's cutscene composition.");
    }
    bool advanced = ImGui::CollapsingHeader("Advanced graphics");
    ui_target("graphics.advanced");
    if (advanced) {
        settings_group("display", {"window_width", "window_height", "widescreen_fov_cap", "gamma"});
        reset_topic("Reset graphics to factory defaults", {"display"});
        ImGui::TextWrapped("Custom window dimensions do not change internal render resolution. The field-of-view limit only affects very wide screens.");
    }
}

static std::vector<pcui::Pack> g_packs;
static std::vector<pcui::ModGroup> g_mod_groups;
static std::string g_pack_key, g_pack_path, g_pack_status;
static std::map<std::string,std::string> g_pack_conflicts;
static void refresh_packs(bool force = false)
{
    std::string packs = get_text("textures", "packs"), language = get_text("language", "pack");
    std::string key = packs + "\n" + language, path = pcui::folder_path(pcui::Folder::Mods);
    if (force || key != g_pack_key || path != g_pack_path)
    {
        g_pack_key = key;
        g_pack_path = path;
        g_packs = pcui::inventory(std::filesystem::u8path(path), packs, language);
        g_mod_groups = pcui::mod_groups(std::filesystem::u8path(path),g_packs);
        g_pack_conflicts = pcui::pack_conflicts(std::filesystem::u8path(path),g_packs);
    }
}
static bool packs_available()
{
    refresh_packs();
    for (auto &p : g_packs)
        if (p.selected && p.problem.empty() && !p.language && !p.fighter)
            return true;
    return false;
}
static void save_packs()
{
    auto text = pcui::selected_packs(g_packs);
    if (text.size() >= RECOMP_SETTING_TEXT_MAX)
    {
        g_pack_status = "Pack list is too long; change was not saved.";
        g_pack_path.clear(); // Reload inventory next frame, even when the saved list is empty.
        return;
    }
    auto language = pcui::selected_language(g_packs);
    recomp_settings_set_text("textures", "packs", text.c_str());
    // A language mod is on or off here too; it is saved as [language] pack, not in the order.
    if (find("language", "pack")->source != RECOMP_SETTING_FROM_ENV)
        recomp_settings_set_text("language", "pack", language.c_str());
    commit();
    g_pack_key = text + "\n" + get_text("language", "pack");
    g_pack_conflicts = pcui::pack_conflicts(std::filesystem::u8path(g_pack_path),g_packs);
    g_pack_status = g_save_failed ? "Could not save mod selections. Retry save below." : "Selections saved for next launch. Higher priority overrides lower priority.";
}
static void draw_mod_thumbnail(const pcui::ModRow &mod, float side)
{
    const ImVec2 size(side, side);
    if (!ImGui::IsRectVisible(size)) {
        ImGui::Dummy(size);
        return;
    }
    if (!mod.thumbnail.empty() && (ImGui::GetIO().BackendFlags & ImGuiBackendFlags_RendererHasTextures)) {
        auto &thumbnail = g_mod_thumbnails[mod.id];
        if (thumbnail.version != mod.thumbnail) {
            constexpr int pixels_wide = pcui::mod_thumbnail_side;
            std::array<unsigned char, pixels_wide * pixels_wide * 4> pixels;
            thumbnail.version = mod.thumbnail;
            thumbnail.ready = pcui::mod_thumbnail_pixels(mod, pixels.data());
            if (thumbnail.ready) {
                if (!thumbnail.texture.RefCount) {
                    thumbnail.texture.Create(ImTextureFormat_RGBA32, pixels_wide, pixels_wide);
                    ImGui::RegisterUserTexture(&thumbnail.texture);
                }
                memcpy(thumbnail.texture.GetPixels(), pixels.data(), pixels.size());
                ImTextureDataQueueUpload(&thumbnail.texture, 0, 0, pixels_wide, pixels_wide);
            }
        }
        if (thumbnail.ready) {
            ImGui::Image(thumbnail.texture.GetTexRef(), size);
            return;
        }
    }
    ImVec2 corner = ImGui::GetCursorScreenPos();
    ImGui::GetWindowDrawList()->AddRectFilled(corner, ImVec2(corner.x + side, corner.y + side),
                                             ImGui::GetColorU32(ImGuiCol_WindowBg), 4);
    ImGui::Dummy(size);
}

static void mod_catalogue_card(const pcui::ModRow &mod, bool launcher)
{
    const float scale = ImGui::GetStyle().FontScaleMain;
    const float side = std::min(96 * scale, ImGui::GetContentRegionAvail().x * .22f);
    ImGui::PushID(mod.id.c_str());
    ImGui::PushStyleVar(ImGuiStyleVar_CellPadding, ImVec2(12 * scale, 10 * scale));
    if (ImGui::BeginTable("card", 2, ImGuiTableFlags_BordersOuter | ImGuiTableFlags_SizingStretchProp)) {
        ImGui::TableSetupColumn("thumbnail", ImGuiTableColumnFlags_WidthFixed, side);
        ImGui::TableSetupColumn("details", ImGuiTableColumnFlags_WidthStretch);
        ImGui::TableNextRow();
        ImGui::TableSetBgColor(ImGuiTableBgTarget_RowBg0, ImGui::GetColorU32(ImGuiCol_FrameBg));
        ImGui::TableNextColumn();
        draw_mod_thumbnail(mod, side);
        ImGui::TableNextColumn();
        ImGui::PushFont(nullptr, 21);
        ImGui::TextWrapped("%s", mod.name.c_str());
        ImGui::PopFont();
        if (!mod.authors.empty()) ImGui::TextWrapped("By %s", mod.authors.c_str());
        if (!mod.description.empty()) {
            ImGui::Spacing();
            ImGui::TextWrapped("%s", mod.description.c_str());
        }
        ImGui::Spacing();
        if (mod.revoked) ImGui::TextWrapped("Installed version withdrawn from the catalogue. Disable it or choose a reviewed replacement.");
        if (mod.update && mod.compatible) ImGui::TextColored(pcui::gold(), "Update available");
        if (!mod.installed.empty()) ImGui::TextWrapped("Installed v%s", mod.installed.c_str());
        if (!mod.latest.empty()) ImGui::TextWrapped("Available v%s  /  %.1f MB", mod.latest.c_str(), mod.bytes / 1000000.0);
        else ImGui::TextWrapped("No compatible version for this runtime and selected channel.");
        if (mod.channel == "prerelease") ImGui::TextWrapped("Testing version: please report problems before the final release.");
        ImGui::BeginDisabled(!launcher || pcui::mod_busy() || !mod.compatible || (!mod.installed.empty() && !mod.update));
        const bool auto_enable = mod.installed.empty() && mod.category != "campaigns";
        const char *action = mod.installed.empty() ? (auto_enable ? "Install and enable" : "Install") : mod.update ? "Update" : "Installed";
        float remaining = ImGui::GetContentRegionAvail().x - ImGui::CalcTextSize(action).x -
                          ImGui::GetStyle().FramePadding.x * 4 - ImGui::GetStyle().ItemSpacing.x;
        if (ImGui::Button(action)) mod_job(auto_enable ? "install-enable" : "install", mod.id);
        ui_target(("mod.install." + mod.id).c_str());
        ImGui::EndDisabled();
        if (!mod.page.empty()) {
            const char *store_button = "View on Thunderstore";
            if (remaining >= ImGui::CalcTextSize(store_button).x) ImGui::SameLine();
            if (ImGui::Button(store_button)) pcui::open_path(mod.page);
            ui_target(("mod.page." + mod.id).c_str());
        }
        if (!mod.load_after.empty() && ImGui::TreeNode("Load order suggestion")) {
            ImGui::TextWrapped("Load after %s", mod.load_after.c_str());
            ImGui::TreePop();
        }
        ImGui::EndTable();
    }
    ImGui::PopStyleVar();
    ImGui::Spacing();
    ImGui::PopID();
}

static void mod_catalogue(int category)
{
    const bool launcher = g_mode == UI_LAUNCHER;
    if (category == 2) ImGui::SeparatorText("Browse mods");
    if (!launcher) ImGui::TextWrapped("Return to the launcher to download, update or remove mods. Current packs stay in use during this game.");
    ImGui::BeginDisabled(!launcher || pcui::mod_busy());
    if (ImGui::Button("Refresh catalogue")) pcui::mod_start("refresh");
    ui_target("mods.catalogue-refresh");
    if (ImGui::GetContentRegionAvail().x >= ImGui::CalcTextSize("Refresh catalogue  Catalogue options  Cancel").x +
        ImGui::GetStyle().FramePadding.x * 6) ImGui::SameLine();
    if (ImGui::Button("Catalogue options")) ImGui::OpenPopup("Catalogue options");
    ui_target("mods.catalogue-options");
    if (ImGui::BeginPopup("Catalogue options")) {
        bool testing_versions = pcui::mod_prerelease();
        if (ImGui::Checkbox("Show testing versions", &testing_versions)) {
            pcui::mod_set_prerelease(testing_versions);
            pcui::mod_start("status");
            ImGui::CloseCurrentPopup();
        }
        ui_target("mods.testing-versions");
        ImGui::EndPopup();
    }
    ImGui::EndDisabled();
    if (pcui::mod_busy() && category != 2) {   // the Fighters page has its own progress bar and Cancel
        ImGui::SameLine();
        if (ImGui::Button("Cancel")) pcui::mod_cancel();
        ui_target("mods.cancel");
    }
    const bool show_status = pcui::mod_busy() || pcui::mod_failed() || pcui::mod_command() != "refresh";
    if (category != 2 && show_status && !pcui::mod_status().empty()) ImGui::TextWrapped("%s", pcui::mod_status().c_str());
    if (!pcui::mod_view().catalogue.empty()) ImGui::TextWrapped("%s",pcui::mod_view().catalogue.c_str());
    bool category_available = false;
    for (const auto &mod : pcui::mod_view().catalogue_mods) {
        if ((category == 2) != (mod.category == "fighters") || (category == 1) != (mod.category == "language")
            || (category == 3) != (mod.category == "campaigns")) continue;
        category_available = true;
        mod_catalogue_card(mod, launcher);
    }
    if (!category_available && !pcui::mod_busy())
        ImGui::TextWrapped("No catalogue entries available for this category. Select Refresh catalogue to check again.");
    ImGui::Separator();
    ImGui::TextWrapped("These mods are also listed on the project's Thunderstore community. Install them here so the launcher checks every file.");
    if (ImGui::Button("Open the Thunderstore community")) pcui::open_path(pcui::mod_store_community);
    ui_target("mods.community");
}

#if defined(DEFJAM_APP)
void pc_app_setup_hd();
#endif
static void page_textures(int category)
{
    const bool launcher = g_mode == UI_LAUNCHER;
    static bool requested = false;
    if (launcher && !requested) { pcui::mod_start("status"); requested = true; }
    refresh_packs();
    bool locked = find("textures", "packs")->source == RECOMP_SETTING_FROM_ENV;
    bool language_locked = find("language", "pack")->source == RECOMP_SETTING_FROM_ENV;
    static bool browse = false, browse_requested = false;
    if (ImGui::BeginTabBar("mod views", ImGuiTabBarFlags_NoCloseWithMiddleMouseButton |
                                      ImGuiTabBarFlags_DrawSelectedOverline)) {
        bool installed_active = ImGui::BeginTabItem("Installed mods");
        ui_target("mods.installed");
        if (installed_active) { browse = false; ImGui::EndTabItem(); }
        bool browse_active = ImGui::BeginTabItem("Browse mods");
        ui_target("mods.browse");
        if (browse_active) { browse = true; ImGui::EndTabItem(); }
        ImGui::EndTabBar();
    }
    if (browse && launcher && !browse_requested && !pcui::mod_busy()) {
        browse_requested = pcui::mod_start("refresh");
    }
    if (!browse && !pcui::mod_status().empty()) ImGui::TextWrapped("%s", pcui::mod_status().c_str());
    if (!browse) {
    ImGui::SeparatorText("Installed mods");
#if defined(DEFJAM_APP)
    if (category == 0) {
    if (ImGui::Button("Generate upscaled textures")) pc_app_setup_hd();
    ui_target("mods.setup-hd");
    ImGui::TextWrapped("Upscaled Original Textures are higher-resolution versions of the original textures, generated from your game copy. Find downloadable texture packs and language mods in the Browse mods tab.");
    }
#endif
    if (pcui::mod_recovery_needed()) {
        ImGui::TextWrapped("An interrupted installation needs recovery before Play. If recovery fails, files are preserved in the data folder under mod-manager; see the status below.");
        ImGui::BeginDisabled(!launcher || pcui::mod_busy());
        if (ImGui::Button("Retry recovery")) pcui::mod_start("recover");
        ui_target("mods.recover");
        ImGui::EndDisabled();
    }
    if (packs_available() && !recomp_settings_get("textures", "enabled", 0))
        ImGui::TextWrapped("Texture mods are globally off. Enable a mod below to turn them on.");
    if (locked) ImGui::TextWrapped("Pack selection is set for this run by RECOMP_TEXTURE_PACKS.");
    if (language_locked) ImGui::TextWrapped("The language is set for this run by RECOMP_LANGUAGE_PACK.");
    if (find("textures", "enabled")->source == RECOMP_SETTING_FROM_ENV) ImGui::TextWrapped("Texture mod activation is locked by a launch environment override.");
    if (ImGui::Button("Refresh local mods")) {
        refresh_packs(true);
        if (launcher) pcui::mod_start("status");
    }
    ui_target("mods.local-refresh");
    ImGui::SameLine();
    if (ImGui::Button("Open Mods Folder")) pcui::open_path(g_pack_path);
    if (category == 0) {
        if (ImGui::Button("Load Order...")) ImGui::OpenPopup("Load Order");
        ui_target("mods.order");
        ImGui::TextWrapped("Enable installed mods below. Load Order sets which mod wins when textures overlap.");
    } else ImGui::TextWrapped("A language mod translates the game itself, sits beneath every texture mod, and only one is on at a time; with none the game is in English.");
    const auto &managed = pcui::mod_view().installed;
    auto display_name = [&](const pcui::ModGroup &group) {
        const auto &first=g_packs[group.members.front()];
        auto found=managed.find(first.name);
        if (group.builtin) return group.name;
        if (found!=managed.end()) return found->second.name;
        return first.language && !first.title.empty() ? first.title : group.name;
    };
    const float scale=ImGui::GetStyle().FontScaleMain;
    const float available=ImGui::GetContentRegionAvail().x;
    ImGui::BeginDisabled(pcui::mod_busy());
    if(ImGui::BeginTable("installed mod table",3,ImGuiTableFlags_Borders | ImGuiTableFlags_RowBg | ImGuiTableFlags_SizingStretchProp)) {
        ImGui::TableSetupColumn("On",ImGuiTableColumnFlags_WidthFixed,ImGui::GetFrameHeight()+8);
        ImGui::TableSetupColumn("Mod",ImGuiTableColumnFlags_WidthStretch);
        ImGui::TableSetupColumn("Status",ImGuiTableColumnFlags_WidthFixed,std::min(145*scale,available*.30f));
        ImGui::TableHeadersRow();
        for(const auto &group:g_mod_groups) {
            // Missing saved names are warnings, not installed mods to download.
            if(!group.builtin && g_packs[group.members.front()].problem=="Not installed") continue;
            auto &p=g_packs[group.members.front()];
            if (p.fighter || p.language != (category == 1)) continue;
            const std::string pack_id=p.name;
            auto found=managed.find(pack_id);
            size_t selected=0; bool valid=true;
            for(auto i:group.members) { selected+=g_packs[i].selected; valid &= g_packs[i].problem.empty(); }
            ImGui::PushID(group.id.c_str());
            ImGui::TableNextRow(); ImGui::TableNextColumn();
            bool checked=selected==group.members.size();
            ImGui::BeginDisabled((p.language ? language_locked : locked || find("textures", "enabled")->source == RECOMP_SETTING_FROM_ENV) || (!valid && !selected));
            if(ImGui::Checkbox("##enabled",&checked)) {
                pcui::select_mod(g_packs,group,checked);
                if (checked && !p.language) recomp_settings_set("textures", "enabled", 1);
                save_packs();
            }
            ui_target(("pack."+group.id).c_str());
            ImGui::EndDisabled();
            ImGui::TableNextColumn();
            ImGui::TextWrapped("%s",display_name(group).c_str());
            if(p.language) ImGui::TextDisabled(found==managed.end() ? "Language mod (local)" : "Language mod (project catalogue)");
            else ImGui::TextDisabled(group.builtin ? "Built-in / generated locally" : found==managed.end() ? "Local mod" : "Project catalogue");
            if(group.builtin && ImGui::TreeNode("Components and details")) {
                ImGui::TextWrapped("Generated from your own dump. Transparency textures preserve menu edges; material-channel textures preserve surface data. Both belong to Upscaled Original Textures.");
                for(auto i:group.members) ImGui::TextWrapped("%s: %s",g_packs[i].name.c_str(),g_packs[i].selected?"Enabled":"Disabled");
                ImGui::TreePop();
            }
            for(auto i:group.members) {
                if(!g_packs[i].problem.empty()) ImGui::TextWrapped("%s",g_packs[i].problem.c_str());
                if(!g_pack_conflicts[g_packs[i].name].empty()) ImGui::TextWrapped("%s",g_pack_conflicts[g_packs[i].name].c_str());
            }
            if(found!=managed.end() && launcher) {
                if(found->second.rollback) {
                    if(ImGui::SmallButton("Restore previous version")) mod_job("rollback",pack_id);
                    ui_target(("mod.rollback."+pack_id).c_str());
                }
                ImGui::BeginDisabled(p.selected);
                if(ImGui::SmallButton("Uninstall mod")) mod_job("remove",pack_id);
                ui_target(("mod.remove."+pack_id).c_str());
                ImGui::EndDisabled();
                if(p.selected) ImGui::TextWrapped("Disable before uninstalling.");
            }
            ImGui::TableNextColumn();
            ImGui::TextWrapped("%s",!valid ? "Needs attention" : !selected ? "Installed - off" : !p.language && !recomp_settings_get("textures", "enabled", 0) ? "Globally off" : selected && !checked ? "Partly enabled" : "On next launch");
            if(group.builtin) {
                ImGui::TextWrapped("%zu component%s",group.members.size(),group.members.size()==1?"":"s");
                if(group.members.size()==1) ImGui::TextWrapped("Only one generated component found. Setup can generate the full set.");
            } else if(found!=managed.end()) ImGui::TextWrapped("%s",found->second.version.c_str());
            ImGui::PopID();
        }
        ImGui::EndTable();
    }
    ImGui::EndDisabled();
    bool missing=false;
    for(const auto &p:g_packs) if(p.problem=="Not installed") missing=true;
    if(missing && ImGui::CollapsingHeader("Unavailable saved pack selections")) {
        ImGui::TextWrapped("These saved names have no installed folder. They are not extra components that need downloading. Existing selections are kept until you change them.");
        for(auto &p:g_packs) if(p.problem=="Not installed") {
            ImGui::PushID(p.name.c_str());
            bool selected=p.selected;
            ImGui::BeginDisabled((p.language ? language_locked : locked) || pcui::mod_busy());
            if(ImGui::Checkbox(p.name.c_str(),&selected)) { p.selected=selected; save_packs(); }
            ImGui::EndDisabled();
            if(p.name=="faithful-hd") ImGui::TextWrapped("Legacy default name. The generated Upscaled Original Textures components appear together in the table above when installed.");
            ImGui::PopID();
        }
    }
    if(g_packs.empty()) ImGui::TextWrapped("No local packs found. Setup can generate Upscaled Original Textures from your own dump.");
    const float modal_scale = ImGui::GetStyle().FontScaleMain;
    const auto viewport = ImGui::GetMainViewport();
    ImGui::SetNextWindowSize(ImVec2(std::min(760 * modal_scale, viewport->WorkSize.x - 24), std::min(460 * modal_scale, viewport->WorkSize.y - 24)), ImGuiCond_Appearing);
    ImGui::SetNextWindowPos(ImVec2(viewport->WorkPos.x + viewport->WorkSize.x * .5f, viewport->WorkPos.y + viewport->WorkSize.y * .5f), ImGuiCond_Appearing, ImVec2(.5f,.5f));
    if (ImGui::BeginPopupModal("Load Order", nullptr, ImGuiWindowFlags_None)) {
        ImGui::TextWrapped("Highest priority at the top. Mods above override matching textures from mods below. Priority is shown in descending order.");
        ImGui::BeginChild("ordered mods", ImVec2(0, std::min(250 * modal_scale, viewport->WorkSize.y * .35f)));
        ImGui::BeginDisabled(locked || pcui::mod_busy());
        auto order=pcui::priority_groups(g_packs,g_mod_groups);
        size_t priority=0;
        for(const auto &p:g_packs) if(p.selected && !p.language) ++priority;
        if(ImGui::BeginTable("priority table",3,ImGuiTableFlags_Borders | ImGuiTableFlags_RowBg | ImGuiTableFlags_SizingStretchProp)) {
            ImGui::TableSetupColumn("Priority",ImGuiTableColumnFlags_WidthFixed,75*modal_scale);
            ImGui::TableSetupColumn("Mod",ImGuiTableColumnFlags_WidthStretch);
            ImGui::TableSetupColumn("Change",ImGuiTableColumnFlags_WidthFixed,85*modal_scale);
            ImGui::TableHeadersRow();
            for(size_t n=0;n<order.size();++n) {
                const auto &group=order[n];
                ImGui::PushID(group.id.c_str());
                ImGui::TableNextRow(); ImGui::TableNextColumn();
                if(group.members.size()>1) ImGui::Text("%zu - %zu",priority,priority-group.members.size()+1);
                else ImGui::Text("%zu",priority);
                priority-=group.members.size();
                ImGui::TableNextColumn();
                ImGui::TextWrapped("%s",display_name(group).c_str());
                if(group.builtin && group.members.size()>1) ImGui::TextWrapped("Both built-in components");
                if(!g_packs[group.members.front()].problem.empty()) ImGui::TextWrapped("%s (saved selection)",g_packs[group.members.front()].problem.c_str());
                ImGui::TableNextColumn();
                bool moved=false;
                ImGui::BeginDisabled(n==0);
                if(ImGui::SmallButton("Higher")) moved=pcui::move_priority(g_packs,g_mod_groups,n,true);
                ui_target(("pack.higher."+group.id).c_str());
                ui_target(("pack.later."+group.id).c_str()); // Existing automation alias, same loader direction.
                ImGui::EndDisabled();
                ImGui::BeginDisabled(n+1==order.size());
                if(ImGui::SmallButton("Lower")) moved=pcui::move_priority(g_packs,g_mod_groups,n,false);
                ui_target(("pack.lower."+group.id).c_str());
                ui_target(("pack.earlier."+group.id).c_str());
                ImGui::EndDisabled(); ImGui::PopID();
                if(moved) { save_packs(); refresh_packs(true); break; }
            }
            ImGui::EndTable();
        }
        ImGui::EndDisabled(); ImGui::EndChild();
        ImGui::TextWrapped("Changes apply on the next game start.");
        if (ImGui::Button("Done") || ImGui::IsKeyPressed(ImGuiKey_Escape) || ImGui::IsKeyPressed(ImGuiKey_GamepadFaceRight)) ImGui::CloseCurrentPopup();
        ui_target("mods.order-done");
        ImGui::EndPopup();
    }
    if (!g_pack_status.empty()) ImGui::TextWrapped("%s",g_pack_status.c_str());
    bool advanced_mods = ImGui::CollapsingHeader("Advanced mods");
    ui_target("mods.advanced");
    if (advanced_mods && category == 0) {
        settings_group("textures", {"enabled", "cache_mb"});
        ImGui::TextWrapped("%s", find("textures", "cache_mb")->help);
        settings_group("textures", {"packs"});
    }
    } else {
        mod_catalogue(category);
    }
}

static void page_fighters()
{
    const bool launcher = g_mode == UI_LAUNCHER;
    ImGui::SeparatorText("Fighter Mod Support");
    ImGui::TextWrapped("Enable one or more fighter packs. Every fighter in a pack is enabled together. Changes apply on Play; disabling a pack keeps its saved progress.");
    if (!launcher) ImGui::TextWrapped("Return to the launcher to change fighter packs. The current roster stays fixed while playing.");
    static char archive[2048] = "";
    static bool was_busy = false;
    static bool studio_open = false;
    static bool studio_action = false;
    static bool donor_fallback = false, standalone = false;
    static char studio_folder[4096] = "", zip_folder[4096] = "";
    {   // A file dropped on the window, or chosen with Browse, only fills in the ZIP line; Install starts it.
        std::string arrived;
        if (pcui::archive_take(arrived)) {
            if (studio_open && arrived.size() < sizeof studio_folder) {
                memcpy(studio_folder, arrived.c_str(), arrived.size() + 1);
                studio_action = donor_fallback = standalone = false;
            }
            else if (!studio_open && arrived.size() < sizeof archive)
                memcpy(archive, arrived.c_str(), arrived.size() + 1);
        }
        if (pcui::studio_output_take(arrived) && arrived.size() < sizeof zip_folder)
            memcpy(zip_folder, arrived.c_str(), arrived.size() + 1);
    }
    const bool busy = pcui::mod_busy();
    ImGui::BeginDisabled(!launcher || busy);
    {
        const float height = ImGui::GetFontSize() * 4.0f;
        const ImVec2 corner = ImGui::GetCursorScreenPos();
        const ImVec2 size(std::max(ImGui::GetContentRegionAvail().x, 50.0f), height);
        const bool clicked = ImGui::InvisibleButton("fighter zip zone", size);
        const bool hot = ImGui::IsItemHovered() && !busy;
        ImDrawList *draw = ImGui::GetWindowDrawList();
        const ImVec2 far_corner(corner.x + size.x, corner.y + size.y);
        draw->AddRectFilled(corner, far_corner, hot ? IM_COL32(70, 62, 45, 255) : IM_COL32(40, 36, 30, 255), 6.0f);
        draw->AddRect(corner, far_corner, hot ? IM_COL32(235, 190, 90, 255) : IM_COL32(150, 130, 90, 255), 6.0f, 0, 2.0f);
        std::string name = archive;
        const size_t slash = name.find_last_of("/\\");
        if (slash != std::string::npos) name = name.substr(slash + 1);
        const char *top = archive[0] ? name.c_str() : "Drop a Fighter ZIP here";
        const char *bottom = archive[0] ? "Ready. Press Install or update from ZIP, or click here to pick another file."
                                         : "or click here to browse for it";
        const ImVec2 a = ImGui::CalcTextSize(top), b = ImGui::CalcTextSize(bottom);
        const ImU32 text = ImGui::GetColorU32(ImGuiCol_Text);
        draw->AddText(ImVec2(corner.x + (size.x - a.x) * .5f, corner.y + height * .5f - a.y - 2), text, top);
        draw->AddText(ImVec2(corner.x + (size.x - b.x) * .5f, corner.y + height * .5f + 4), ImGui::GetColorU32(ImGuiCol_TextDisabled), bottom);
        ui_target("mods.fighters.zone");
        if (clicked) pcui::archive_choose();
    }
    if (ImGui::Button("Browse for ZIP...")) pcui::archive_choose();
    ui_target("mods.fighters.browse");
    ImGui::SameLine();
    ImGui::BeginDisabled(!archive[0]);
    if (ImGui::Button("Install or update from ZIP")) mod_job("install-local", archive);
    ui_target("mods.fighters.import");
    ImGui::EndDisabled();
    ImGui::SameLine();
    if (ImGui::Button("Refresh Fighter packs")) pcui::mod_start("status");
    ui_target("mods.fighters.refresh");
    if (ImGui::Button("Install FFNY-Studio fighter")) {
        studio_open = true;
        studio_action = donor_fallback = standalone = false;
        ImGui::OpenPopup("Install FFNY-Studio fighter");
    }
    ui_target("mods.fighters.studio");
    ImGui::EndDisabled();
    const auto space = ImGui::GetMainViewport()->WorkSize;
    const float em = ImGui::GetFontSize();
    ImGui::SetNextWindowSize(ImVec2(std::min(42 * em, space.x - 24), std::min(39 * em, space.y - 24)), ImGuiCond_Appearing);
    if (ImGui::BeginPopupModal("Install FFNY-Studio fighter", &studio_open)) {
        ImGui::BeginChild("Studio import", ImVec2(0, -ImGui::GetFrameHeightWithSpacing()));
        ImGui::TextWrapped("Drop a fighter folder here or browse to it.");
        ImGui::BeginDisabled(busy);
        ImGui::SetNextItemWidth(-ImGui::CalcTextSize("Browse...").x - 2 * ImGui::GetStyle().FramePadding.x - ImGui::GetStyle().ItemSpacing.x);
        if (ImGui::InputTextWithHint("##Fighter folder", "Fighter folder", studio_folder, sizeof studio_folder))
            studio_action = donor_fallback = standalone = false;
        ui_target("mods.fighters.studio.source");
        ImGui::SameLine();
        if (ImGui::Button("Browse...##studio-source")) pcui::studio_folder_choose(false);
        ImGui::TextUnformatted("For Studio skins");
        if (ImGui::RadioButton("Outfit on the original fighter", !standalone) && standalone) {
            standalone = false;
            studio_action = donor_fallback = false;
        }
        if (ImGui::RadioButton("Independent fighter", standalone) && !standalone) {
            standalone = true;
            studio_action = donor_fallback = false;
        }
        ImGui::TextWrapped("%s", standalone
            ? "Adds a roster entry with its own progress. Keeps supported stats, styles, Blazins and voice."
            : "Uses an outfit slot. Shares the original fighter's progress, stats, moves and voice.");
        ImGui::BeginDisabled(!studio_folder[0]);
        if (ImGui::Button("Check compatibility")) {
            donor_fallback = false;
            studio_action = true;
            pcui::mod_start_studio(studio_folder, "", false, standalone, true);
        }
        ui_target("mods.fighters.studio.check");
        ImGui::EndDisabled();
        ImGui::EndDisabled();

        const std::string &result = pcui::mod_status();
        const bool changes = studio_action && result.find("Can install with changes | ") == 0;
        const bool blocked = studio_action && result.find("Cannot install | ") == 0;
        if (studio_action) {
            ImGui::Separator();
            // Each row occupies its own wrapped paragraph, including narrow windows.
            size_t start = 0;
            while (start < result.size()) {
                const auto end = result.find(" | ", start);
                const auto row = result.substr(start, end - start);
                if (!start && (changes || blocked))
                    ImGui::PushStyleColor(ImGuiCol_Text, blocked ? ImVec4(1,.55f,.5f,1) : ImVec4(1,.8f,.42f,1));
                ImGui::TextWrapped("%s", row.c_str());
                if (!start && (changes || blocked)) ImGui::PopStyleColor();
                if (end == std::string::npos) break;
                start = end + 3;
            }
            ImGui::Separator();
        }
        ImGui::BeginDisabled(busy);
        if (changes) ImGui::Checkbox("I accept the changes listed above", &donor_fallback);
        ImGui::BeginDisabled(!studio_folder[0] || blocked || (changes && !donor_fallback));
        if (ImGui::Button("Install fighter")) {
            studio_action = true;
            pcui::mod_start_studio(studio_folder, "", changes && donor_fallback, standalone, false);
        }
        ui_target("mods.fighters.studio.install");
        ImGui::EndDisabled();
        if (ImGui::CollapsingHeader("Export a native Fighter ZIP")) {
            ImGui::InputText("ZIP output folder", zip_folder, sizeof zip_folder);
            ui_target("mods.fighters.studio.output");
            if (ImGui::Button("Browse...##studio-output")) pcui::studio_folder_choose(true);
            ImGui::BeginDisabled(!studio_folder[0] || !zip_folder[0] || (changes && !donor_fallback));
            if (ImGui::Button("Convert to native ZIP")) {
                studio_action = true;
                pcui::mod_start_studio(studio_folder, zip_folder, changes && donor_fallback, standalone, false);
            }
            ui_target("mods.fighters.studio.convert");
            ImGui::EndDisabled();
        }
        ImGui::EndDisabled();
        ImGui::EndChild();
        if (busy && ImGui::Button("Cancel")) pcui::mod_cancel();
        if (!busy && ImGui::Button("Done")) {
            studio_open = false;
            ImGui::CloseCurrentPopup();
        }
        ImGui::EndPopup();
    }
    if (busy) {
        ImGui::SameLine();
        if (ImGui::Button("Cancel")) pcui::mod_cancel();
        ui_target("mods.cancel");
    }
    // What the helper is doing, right under the buttons that started it.
    if (busy) {
        const float fraction = pcui::mod_fraction();
        const int seconds = pcui::mod_elapsed();
        char overlay[48];
        if (fraction >= 0) snprintf(overlay, sizeof overlay, "%d%%   %d:%02d", (int)(fraction * 100.0f), seconds / 60, seconds % 60);
        else snprintf(overlay, sizeof overlay, "%d:%02d", seconds / 60, seconds % 60);
        ImGui::ProgressBar(fraction >= 0 ? fraction : -1.0f * (float)ImGui::GetTime(), ImVec2(-1, ImGui::GetFontSize() * 1.6f), overlay);
        ui_target("mods.fighters.progress");
        ImGui::TextWrapped("%s", pcui::mod_status().c_str());
        if (fraction < 0 && pcui::mod_command() == "install-local")
            ImGui::TextDisabled("A large pack can take a few minutes to prepare. The bar keeps moving while it works; Cancel keeps what was installed before.");
    } else if (!pcui::mod_status().empty()) {
        const bool failed = pcui::mod_failed();
        ImGui::PushStyleColor(ImGuiCol_Text, failed ? ImVec4(1.0f, 0.5f, 0.45f, 1.0f) : ImVec4(0.55f, 0.88f, 0.55f, 1.0f));
        ImGui::TextWrapped("%s", pcui::mod_status().c_str());
        ImGui::PopStyleColor();
    }
    if (was_busy && !busy && !pcui::mod_failed() && pcui::mod_command() == "install-local") archive[0] = 0;
    was_busy = busy;
    if (launcher && ImGui::CollapsingHeader("Type or paste a file path instead")) {
        ImGui::BeginDisabled(busy);
        ImGui::InputText("Fighter ZIP file", archive, sizeof archive);
        ui_target("mods.fighters.archive");
        ImGui::EndDisabled();
    }
    bool any = false;
    for (const auto &entry : pcui::mod_view().installed) {
        const auto &pack = entry.second;
        if (pack.category != "fighters") continue;
        any = true;
        ImGui::PushID(entry.first.c_str()); ImGui::Separator();
        ImGui::BeginDisabled(!launcher || pcui::mod_busy());
        bool selected = pack.enabled;
        if (ImGui::Checkbox(pack.name.c_str(), &selected)) mod_job(selected ? "fighter-enable" : "fighter-disable", entry.first);
        ui_target(("mods.fighters.enable." + entry.first).c_str());
        ImGui::Text("%s  |  %u fighter%s", pack.version.c_str(), pack.fighters, pack.fighters == 1 ? "" : "s");
        if (pack.rollback) {
            if (ImGui::Button("Restore previous version")) mod_job("rollback", entry.first);
            ui_target(("mods.fighters.rollback." + entry.first).c_str());
        }
        ImGui::BeginDisabled(pack.enabled);
        if (ImGui::Button("Remove pack")) mod_job("remove", entry.first);
        ui_target(("mods.fighters.remove." + entry.first).c_str());
        ImGui::EndDisabled(); ImGui::EndDisabled();
        if (pack.enabled) ImGui::TextWrapped("Disable this pack before removing it.");
        ImGui::PopID();
    }
    if (!any) ImGui::TextWrapped("No Fighter packs installed. Import a Fighter Mod Support ZIP above.");
    mod_catalogue(2);
}

// Custom Story clothing packs (docs/custom-clothing.md): install from a ZIP, enable, remove.
// Enabling or disabling compiles the enabled packs (setup/clothing_pack.py) before Play.
static void page_clothing()
{
    const bool launcher = g_mode == UI_LAUNCHER;
    ImGui::SeparatorText("Custom clothing for your Story fighter");
    ImGui::TextWrapped("Enable one or more clothing packs. Wardrobe items are in your Wardrobe from the start; "
                       "shop items are sold in the stores. Changes apply on Play. Saves stay readable without the pack: "
                       "a custom item you wear is saved as the item it is based on.");
    if (!launcher) ImGui::TextWrapped("Return to the launcher to change clothing packs.");
    static char archive[2048] = "";
    {
        std::string arrived;
        if (pcui::archive_take(arrived) && arrived.size() < sizeof archive) memcpy(archive, arrived.c_str(), arrived.size() + 1);
    }
    const bool busy = pcui::mod_busy();
    ImGui::BeginDisabled(!launcher || busy);
    ImGui::InputText("Clothing ZIP file", archive, sizeof archive);
    ui_target("mods.clothing.archive");
    if (ImGui::Button("Browse for ZIP...")) pcui::archive_choose();
    ui_target("mods.clothing.browse");
    ImGui::SameLine();
    ImGui::BeginDisabled(!archive[0]);
    if (ImGui::Button("Install or update from ZIP")) mod_job("install-local", archive);
    ui_target("mods.clothing.import");
    ImGui::EndDisabled();
    ImGui::EndDisabled();
    if (busy) {
        ImGui::SameLine();
        if (ImGui::Button("Cancel")) pcui::mod_cancel();
        ui_target("mods.cancel");
        ImGui::TextWrapped("%s", pcui::mod_status().c_str());
    } else if (!pcui::mod_status().empty()) {
        const bool failed = pcui::mod_failed();
        ImGui::PushStyleColor(ImGuiCol_Text, failed ? ImVec4(1.0f, 0.5f, 0.45f, 1.0f) : ImVec4(0.55f, 0.88f, 0.55f, 1.0f));
        ImGui::TextWrapped("%s", pcui::mod_status().c_str());
        ImGui::PopStyleColor();
    }
    bool any = false;
    for (const auto &entry : pcui::mod_view().installed) {
        const auto &pack = entry.second;
        if (pack.category != "clothing") continue;
        any = true;
        ImGui::PushID(entry.first.c_str()); ImGui::Separator();
        ImGui::BeginDisabled(!launcher || busy);
        bool selected = pack.enabled;
        if (ImGui::Checkbox(pack.name.c_str(), &selected)) mod_job(selected ? "clothing-enable" : "clothing-disable", entry.first);
        ui_target(("mods.clothing.enable." + entry.first).c_str());
        ImGui::Text("%u item%s", pack.fighters, pack.fighters == 1 ? "" : "s");
        ImGui::BeginDisabled(pack.enabled);
        if (ImGui::Button("Remove pack")) mod_job("remove", entry.first);
        ui_target(("mods.clothing.remove." + entry.first).c_str());
        ImGui::EndDisabled(); ImGui::EndDisabled();
        if (pack.enabled) ImGui::TextWrapped("Disable this pack before removing it.");
        ImGui::PopID();
    }
    if (!any) ImGui::TextWrapped("No Clothing packs installed. Install a Clothing pack ZIP above.");
}

static void page_campaigns()
{
    const bool locked = g_mode != UI_LAUNCHER || pcui::mod_busy();
    ImGui::SeparatorText("Story campaigns");
    ImGui::TextWrapped("Each campaign keeps separate saves. Disabling or removing a campaign preserves its progress.");
    static char archive[2048] = "", iso[2048] = "";
    std::string arrived;
    if (pcui::archive_take(arrived) && arrived.size() < sizeof archive) {
        auto ext = arrived.size() >= 4 ? arrived.substr(arrived.size() - 4) : std::string();
        for (auto &c : ext) c = (char)tolower((unsigned char)c);
        memcpy(ext == ".iso" ? iso : archive, arrived.c_str(), arrived.size() + 1);
    }
    ImGui::BeginDisabled(locked);
    ImGui::InputText("Campaign ZIP file", archive, sizeof archive);
    ui_target("mods.campaigns.archive");
    if (ImGui::Button("Browse for ZIP...")) pcui::archive_choose();
    ui_target("mods.campaigns.browse");
    ImGui::SameLine();
    ImGui::BeginDisabled(!archive[0]);
    if (ImGui::Button("Install or update from ZIP")) mod_job("install-local", archive);
    ui_target("mods.campaigns.import");
    ImGui::EndDisabled();
    for (const auto &entry : pcui::mod_view().installed) {
        const auto &pack = entry.second;
        if (pack.category != "campaigns") continue;
        ImGui::PushID(entry.first.c_str());
        ImGui::Separator();
        if (entry.first == "djtt" && !pack.enabled) {
            ImGui::TextWrapped("Before enabling The Takeover for the first time, import your USA PSP disc image. Files stay on this computer.");
            ImGui::InputText("Takeover ISO", iso, sizeof iso);
            ui_target("mods.campaigns.iso");
            if (ImGui::Button("Browse for ISO...")) pcui::archive_choose(true);
            ui_target("mods.campaigns.iso.browse");
            ImGui::SameLine();
            ImGui::BeginDisabled(!iso[0]);
            if (ImGui::Button("Import disc image")) mod_job("takeover-import", iso);
            ui_target("mods.campaigns.iso.import");
            ImGui::EndDisabled();
        }
        bool enabled = pack.enabled;
        if (ImGui::Checkbox(pack.name.c_str(), &enabled))
            mod_job(enabled ? "campaign-enable" : "campaign-disable", entry.first);
        ui_target(("mods.campaigns.enable." + entry.first).c_str());
        ImGui::Text("Version %s", pack.version.c_str());
        if (pack.rollback) {
            if (ImGui::Button("Restore previous version")) mod_job("rollback", entry.first);
            ui_target(("mods.campaigns.rollback." + entry.first).c_str());
        }
        ImGui::BeginDisabled(pack.enabled);
        if (ImGui::Button("Remove campaign")) mod_job("remove", entry.first);
        ui_target(("mods.campaigns.remove." + entry.first).c_str());
        ImGui::EndDisabled();
        if (pack.enabled) ImGui::TextDisabled("Disable before removing.");
        ImGui::PopID();
    }
    ImGui::EndDisabled();
    ImGui::SeparatorText("Browse campaigns");
    mod_catalogue(3);
}

static void page_mods()
{
    static bool requested = false;
    if (g_mode == UI_LAUNCHER && !requested) { pcui::mod_start("status"); requested = true; }
    if (ImGui::BeginTabBar("Mod categories")) {
        bool selected = ImGui::BeginTabItem("Textures");
        ui_target("mods.textures.tab");
        if (selected) { page_textures(0); ImGui::EndTabItem(); }
        selected = ImGui::BeginTabItem("Languages");
        ui_target("mods.languages.tab");
        if (selected) { page_textures(1); ImGui::EndTabItem(); }
        selected = ImGui::BeginTabItem("Fighters");
        ui_target("mods.fighters.tab");
        if (selected) { page_fighters(); ImGui::EndTabItem(); }
        selected = ImGui::BeginTabItem("Clothing");
        ui_target("mods.clothing.tab");
        if (selected) { page_clothing(); ImGui::EndTabItem(); }
        selected = ImGui::BeginTabItem("Campaigns");
        ui_target("mods.campaigns.tab");
        if (selected) { page_campaigns(); ImGui::EndTabItem(); }
        ImGui::EndTabBar();
    }
}

void ui_home_fields()
{
    experience_widget();
    ImGui::Spacing();
    bool two = ImGui::GetContentRegionAvail().x >= 480 * ImGui::GetStyle().FontScaleMain;
    if (ImGui::BeginTable("quick graphics", two ? 2 : 1, ImGuiTableFlags_SizingStretchSame)) {
        ImGui::TableNextColumn(); setting_widget(find("display", "fullscreen"), "Display mode", true);
        ImGui::TableNextColumn(); setting_widget(find("display", "render_scale"), "Graphics quality", true);
        ImGui::EndTable();
    }
    refresh_packs();
    bool installed = false;
    for (const auto &p : g_packs) if (p.problem.empty() && !p.language) installed = true;
    ImGui::TextWrapped("Texture mods: %s", !installed ? "Not installed (optional)" :
                       !packs_available() || !recomp_settings_get("textures", "enabled", 0) ? "Installed - off" : "On next launch");
}

void ui_home_devices()
{
    bool any = false;
    for (int i = 0; i < 4; i++)
    {
        char name[64];
        if (xbox_HostInputSlotInfo(i, name, sizeof name))
        {
            ImGui::TextWrapped("Player %d: %s", i + 1, name);
            any = true;
        }
    }
    if (!any)
        ImGui::TextDisabled("No controller connected / keyboard available");
}

static void draw_stick(const char *id, float x, float y, float radius)
{
    ImVec2 c = ImGui::GetCursorScreenPos();
    c.x += radius; c.y += radius;
    ImDrawList *dl = ImGui::GetWindowDrawList();
    dl->AddCircle(c, radius, IM_COL32(150, 150, 150, 255), 24, 2.0f);
    dl->AddCircleFilled(ImVec2(c.x + x * radius * 0.9f, c.y - y * radius * 0.9f), radius * 0.16f, IM_COL32(255, 190, 50, 255));
    ImGui::Dummy(ImVec2(radius * 2, radius * 2));
    (void)id;
}

static void page_controllers()
{
    ImGui::SeparatorText("Players");
    InputPadMap map;
    pc_input_current_padmap(&map);
    for (int slot = 0; slot < 4; slot++) {
        char name[64];
        int what = xbox_HostInputSlotInfo(slot, name, sizeof(name));
        ImGui::PushID(slot);
        ImGui::Text("Player %d:", slot + 1);
        ImGui::SameLine();
        if (!what) { ImGui::TextDisabled("nothing connected"); ImGui::PopID(); continue; }
        ImGui::TextUnformatted(name);
        InputRaw raw;
        if (what & 1) {
            ImGui::SameLine();
            if (ImGui::SmallButton("Test rumble")) xbox_HostInputRumbleTest(slot);
            if (xbox_HostInputRawPad(slot, &raw)) {
                XBOX_GAMEPAD pad;
                xbox_InputMap_PadMap(&map, &raw, &pad);
                ImGui::Indent();
                draw_stick("l", pad.sThumbLX / 32767.0f, pad.sThumbLY / 32767.0f, ImGui::GetFontSize() * 1.6f);
                ImGui::SameLine();
                draw_stick("r", pad.sThumbRX / 32767.0f, pad.sThumbRY / 32767.0f, ImGui::GetFontSize() * 1.6f);
                ImGui::SameLine();
                static const char *btn[8] = { "A", "B", "X", "Y", "Black", "White", "LT", "RT" };
                ImGui::BeginGroup();
                std::string pressed;
                for (int i = 0; i < 8; i++)
                    if (pad.bAnalogButtons[i] > 30) { pressed += btn[i]; pressed += ' '; }
                static const char *dig[8] = { "Up", "Down", "Left", "Right", "Start", "Back", "LS", "RS" };
                for (int i = 0; i < 8; i++)
                    if (pad.wButtons & (1 << i)) { pressed += dig[i]; pressed += ' '; }
                ImGui::TextDisabled("what the game sees:");
                ImGui::TextUnformatted(pressed.empty() ? "-" : pressed.c_str());
                ImGui::EndGroup();
                ImGui::Unindent();
            }
        }
        ImGui::PopID();
    }
    ImGui::TextWrapped("Press buttons and push the sticks to check them. The circles show the sticks after the dead zones below.");

    ImGui::SeparatorText("Who plays");
    settings_group("input", {"keyboard_player", "rumble"});
    if (ImGui::CollapsingHeader("Stick and trigger calibration"))
        settings_group("gamepad", {"left_deadzone", "right_deadzone", "trigger_threshold", "button_threshold"});
    if (ImGui::CollapsingHeader("Advanced controls")) {
        settings_group("input", {"players"});
        ImGui::TextWrapped("0 means Automatic. Reserved slots let controllers join after the game starts.");
#if defined(_WIN32)
        settings_group("input", {"backend"});
#endif
        settings_group("gamepad", {"left_stick", "right_stick"});
        settings_group("input", {"rumble_floor", "rumble_min_ms", "rumble_on_connect", "hide_cursor", "confine_cursor"});
        reset_topic("Reset controls to factory defaults", {"input", "gamepad", "keyboard"});
    }
}

static void page_pad_buttons()
{
    ImGui::TextWrapped("Which physical button acts as each Xbox control. Choose from the list, or press Detect and then the "
                       "button on your pad. Names are positional: south is the bottom face button (Xbox A, PlayStation cross), "
                       "east the right one, west the left, north the top.");
    if (ImGui::Button("Reset controller bindings")) {
        for (int i = 0; i < INPUT_PAD_CONTROL_COUNT; i++) recomp_settings_reset_to_default("gamepad", xbox_InputMap_ControlName(i));
        commit();
    }
    ImGui::Spacing();
    if (ImGui::BeginTable("padmap", 3, ImGuiTableFlags_RowBg | ImGuiTableFlags_SizingStretchProp)) {
        ImGui::TableSetupColumn("Xbox control", ImGuiTableColumnFlags_WidthStretch, 1.0f);
        ImGui::TableSetupColumn("Pad button", ImGuiTableColumnFlags_WidthStretch, 1.6f);
        ImGui::TableSetupColumn("", ImGuiTableColumnFlags_WidthFixed);
        for (int i = 0; i < INPUT_PAD_CONTROL_COUNT; i++) {
            const char *key = xbox_InputMap_ControlName(i);
            RecompSetting *s = find("gamepad", key);
            if (!s) continue;
            ImGui::TableNextRow();
            ImGui::TableNextColumn();
            ImGui::AlignTextToFramePadding();
            ImGui::TextUnformatted(k_control_labels[i]);
            ImGui::TableNextColumn();
            ImGui::PushID(i);
            int cur = xbox_InputMap_SourceFromName(s->stored_text);
            if (cur < 0) cur = 0;
            bool detecting = g_capture.kind == Capture::PAD && g_capture.key == key;
            ImGui::SetNextItemWidth(-1);
            if (detecting) {
                ImGui::TextColored(ImVec4(1, 0.75f, 0.2f, 1), "Press a button on your pad...");
            } else if (ImGui::BeginCombo("##src", xbox_InputMap_SourceName(cur))) {
                for (int n = 0; n < INPUT_SRC_COUNT; n++)
                    if (ImGui::Selectable(xbox_InputMap_SourceName(n), n == cur)) {
                        recomp_settings_set_text("gamepad", key, xbox_InputMap_SourceName(n));
                        commit();
                    }
                ImGui::EndCombo();
            }
            ImGui::TableNextColumn();
            if (detecting) {
                if (ImGui::Button("Cancel")) capture_cancel();
            } else {
                if (ImGui::Button("Detect")) capture_start(Capture::PAD, "gamepad", key, false);
                ImGui::SameLine();
                if (ImGui::Button("Default")) { recomp_settings_reset_to_default("gamepad", key); commit(); }
            }
            ImGui::PopID();
        }
        ImGui::EndTable();
    }
}

static void page_keyboard()
{
    ImGui::TextWrapped("The keys and mouse buttons that press each Xbox control. Each control takes up to four. Press Add, then a key, "
                       "a side or middle mouse button or a wheel notch (Esc cancels); the left and right buttons have buttons of "
                       "their own while you are adding. F11 and Alt+Enter are full screen and cannot be bound.");
    if (ImGui::Button("Reset all to default")) {
        for (int i = 0; i < INPUT_CONTROL_COUNT; i++) recomp_settings_reset_to_default("keyboard", xbox_InputMap_ControlName(i));
        commit();
    }
    ImGui::SameLine();
    RecompSetting *kp = find("input", "keyboard_player");
    if (kp) {
        ImGui::SameLine();
        ImGui::TextDisabled("Keyboard and mouse play as: %s", kp->choices[kp->stored]);
    }
    ImGui::Spacing();
    if (ImGui::BeginTable("keys", 3, ImGuiTableFlags_RowBg | ImGuiTableFlags_SizingStretchProp)) {
        ImGui::TableSetupColumn("Xbox control", ImGuiTableColumnFlags_WidthStretch, 1.0f);
        ImGui::TableSetupColumn("Keys", ImGuiTableColumnFlags_WidthStretch, 1.8f);
        ImGui::TableSetupColumn("", ImGuiTableColumnFlags_WidthFixed);
        for (int i = 0; i < INPUT_CONTROL_COUNT; i++) {
            const char *key = xbox_InputMap_ControlName(i);
            ImGui::TableNextRow();
            ImGui::TableNextColumn();
            ImGui::AlignTextToFramePadding();
            ImGui::TextUnformatted(k_control_labels[i]);
            ImGui::TableNextColumn();
            ImGui::AlignTextToFramePadding();
            bool capturing = g_capture.kind == Capture::KEY && g_capture.key == key;
            if (capturing)
                ImGui::TextColored(ImVec4(1, 0.75f, 0.2f, 1), "Press a key, side button or wheel...");
            else {
                std::string t = get_text("keyboard", key);
                ImGui::TextUnformatted(t.empty() ? "none" : t.c_str());
            }
            ImGui::TableNextColumn();
            ImGui::PushID(i);
            if (capturing) {
                if (ImGui::Button("Left click")) capture_commit_key(VK_LBUTTON);
                ImGui::SameLine();
                if (ImGui::Button("Right click")) capture_commit_key(VK_RBUTTON);
                ImGui::SameLine();
                if (ImGui::Button("Cancel")) capture_cancel();
            } else {
                if (ImGui::Button("Add")) capture_start(Capture::KEY, "keyboard", key, true);
                ImGui::SameLine();
                if (ImGui::Button("Clear")) { recomp_settings_set_text("keyboard", key, "none"); commit(); }
                ImGui::SameLine();
                if (ImGui::Button("Default")) { recomp_settings_reset_to_default("keyboard", key); commit(); }
            }
            ImGui::PopID();
        }
        ImGui::EndTable();
    }
}

static const char *k_show_file_label = "Show settings file";
static void open_folder()
{
    pcui::open_path(pcui::folder_path(pcui::Folder::Settings), true);
}
static void page_general(UiMode mode)
{
    ImGui::SeparatorText("In-game overlay");
    {
        RecompSetting *k = find("ui", "overlay_key");
        if (k) {
            ImGui::AlignTextToFramePadding();
            ImGui::Text("%s:", friendly("ui", "overlay_key"));
            ImGui::SameLine();
            bool capturing = g_capture.kind == Capture::KEY && g_capture.key == "overlay_key";
            if (capturing) {
                ImGui::TextColored(ImVec4(1, 0.75f, 0.2f, 1), "Press a key...");
            } else {
                ImGui::TextUnformatted(k->stored_text);
                ImGui::SameLine();
                if (ImGui::Button("Change##overlaykey")) capture_start(Capture::KEY, "ui", "overlay_key", false);
            }
        }
        RecompSetting *p = find("ui", "overlay_pad");
        if (p) setting_widget(p);
        ImGui::TextWrapped("The overlay opens and closes with the key above or the pad buttons. A combination joined with + (for "
                           "example left_stick_click+right_stick_click) is held for half a second. While it is open the game "
                           "sees no input and keeps running.");
    }
#if defined(_WIN32)
    ImGui::SeparatorText("Sound");
    settings_group("audio", { "output" });
#if !defined(DEFJAM_APP)
    if (g_mode == UI_OVERLAY) {
        const int channels = xa2_output_channels();
        if (channels)
            ImGui::Text("Current output: %s", channels == 6 ? "5.1 PCM" : "Stereo");
    }
#endif
#endif
    ImGui::SeparatorText("Language and subtitles");
    settings_group("language", { "game", "story_subtitles", "voice_subtitles", "subtitle_size" });
    if (!get_text("language", "pack").empty())
        ImGui::TextWrapped("A language mod is on (Mods page), so the game uses its language; the game language "
                           "above applies when no language mod is on.");
    ImGui::TextWrapped("French is built into the game: menus and Story subtitles in French, with the voices and "
                       "menu icons in English. The game has English subtitles for every Story cutscene but shows "
                       "them only in the opening one (in French, in all of them). Choose all cutscenes to see them "
                       "everywhere; a language mod asks for them itself. Both apply on the next launch.");
    ImGui::SeparatorText("Appearance");
    settings_group("ui", { "scale" });

}
#if defined(DEFJAM_APP)
static bool g_app_maintenance = false;   // the app's own Maintenance screen was asked for
float pc_app_beside_play_width();
void pc_app_beside_play(float width, float height);
void pc_app_home_notice();               // src/app/app_update.cpp: a newer app, or a build to update
void pc_app_open_uninstall();            // src/app/app_setup.cpp: the app's Uninstall screen
#endif
static bool g_setup_request = false;
static void save_import_dialog()
{
    static char source[32768] = {};
    static bool options = false, replace = false;
    std::string picked;
    if (pcui::save_import_take(picked)) {
        snprintf(source, sizeof source, "%s", picked.c_str());
        pcui::save_import_clear();
    }
    float scale = ImGui::GetStyle().FontScaleMain;
    ImVec2 screen = ImGui::GetIO().DisplaySize;
    ImGui::SetNextWindowSize(ImVec2(std::min(650.0f * scale, screen.x - 24),
                                  std::min(580.0f * scale, screen.y - 24)), ImGuiCond_Appearing);
    if (!ImGui::BeginPopupModal("Import saves", nullptr)) return;
    const bool busy = pcui::save_import_busy();
    ImGui::BeginChild("import content", ImVec2(0, -ImGui::GetFrameHeightWithSpacing() * 1.4f));
    ImGui::TextWrapped("Import Xbox or PS2 Story profiles. Original exports are kept.");
    ImGui::BeginDisabled(busy);
    ImGui::SetNextItemWidth(-1);
    if (ImGui::InputTextWithHint("##save source", "Save file or folder path", source, sizeof source))
        pcui::save_import_clear();
    ui_target("save_import.source");
    if (ImGui::Button("Choose file...")) pcui::save_import_choose(false);
    ui_target("save_import.file");
    ImGui::SameLine();
    if (ImGui::Button("Choose folder...")) pcui::save_import_choose(true);
    ui_target("save_import.folder");
    if (ImGui::Checkbox("Include shared unlocks (Options)", &options)) pcui::save_import_clear();
    ui_target("save_import.options");
    item_tooltip("Transfers shared fighter, venue and music unlocks, keeping native preferences and leaderboards. "
                 "Start the game once first. Enable replacement too, since Options already exists.");
    if (ImGui::Checkbox("Back up and replace matching profiles", &replace)) pcui::save_import_clear();
    ui_target("save_import.replace");
    item_tooltip("Existing profiles are kept by default. Replacement first backs up the entire old profile folder.");
    ImGui::TextWrapped("Replacements are backed up in save/import-backup-... folders.");
    ImGui::TextWrapped("Destination: %s", pcui::folder_path(pcui::Folder::Saves).c_str());
    ImGui::EndDisabled();
    const auto &view = pcui::save_import_view();
    if (!view.status.empty()) {
        if (view.failed) ImGui::PushStyleColor(ImGuiCol_Text, ImVec4(1, .5f, .45f, 1));
        ImGui::TextWrapped("%s", view.status.c_str());
        if (view.failed) ImGui::PopStyleColor();
    }
    if (!view.rows.empty() && ImGui::BeginTable("save preview", 3,
            ImGuiTableFlags_RowBg | ImGuiTableFlags_BordersInnerH | ImGuiTableFlags_SizingStretchProp)) {
        ImGui::TableSetupColumn("Profile"); ImGui::TableSetupColumn("From"); ImGui::TableSetupColumn("Action", 0, 2);
        ImGui::TableHeadersRow();
        for (const auto &row : view.rows) {
            ImGui::TableNextRow(); ImGui::TableNextColumn(); ImGui::TextWrapped("%s", row.name.c_str());
            ImGui::TableNextColumn(); ImGui::TextUnformatted(row.platform.c_str());
            ImGui::TableNextColumn(); ImGui::TextWrapped("%s", row.action.c_str());
        }
        ImGui::EndTable();
    }
    ImGui::EndChild();
    ImGui::BeginDisabled(busy || !*source);
    if (ImGui::Button("Check saves")) pcui::save_import_start(source, options, replace, false);
    ui_target("save_import.check");
    ImGui::EndDisabled();
    ImGui::SameLine();
    ImGui::BeginDisabled(busy || view.token.empty() || view.count == 0);
    if (ImGui::Button("Import")) pcui::save_import_start(source, options, replace, true);
    ui_target("save_import.apply");
    ImGui::EndDisabled();
    ImGui::SameLine();
    ImGui::BeginDisabled(busy);
    if (ImGui::Button("Close")) ImGui::CloseCurrentPopup();
    ui_target("save_import.close");
    ImGui::EndDisabled();
    ImGui::EndPopup();
}

static void page_maintenance(UiMode mode)
{
    const char *names[] = {"Data", "Saves", "Mods", "Installation", "Settings file", "Play logs", "Game logs"};
    pcui::Folder paths[] = {pcui::Folder::Data,    pcui::Folder::Saves,    pcui::Folder::Mods,
                            pcui::Folder::Install, pcui::Folder::Settings, pcui::Folder::Logs,
                            pcui::Folder::GameLogs};
    // The launcher's own play logs and the game's run logs are two folders in the app on Windows,
    // and one everywhere else: then a single row serves, as it always did.
    const bool logs_apart = pcui::folder_path(pcui::Folder::Logs) != pcui::folder_path(pcui::Folder::GameLogs);
    // Update / Repair first: what the page is most often opened for (owner, 2026-11-02).
    ImGui::SeparatorText("Repair game");
#if defined(DEFJAM_APP)
    (void)mode;
    ImGui::TextWrapped("Repair checks this version's files and rebuilds what is missing; Clean Rebuild builds "
                       "it again from nothing. Your saves and settings are kept.");
    if (ImGui::Button("Repair or rebuild..."))
        g_app_maintenance = true;
    ui_target("Maintenance");
#else
    if (mode == UI_OVERLAY)
        ImGui::TextWrapped("Close the game and open Update / Repair in the launcher to continue in Setup.");
    else
    {
        if (ImGui::Button("Open update / repair")) g_setup_request = true;
        if (ImGui::Button("Choose Setup application")) pcui::setup_choose();
    }
    ImGui::TextWrapped("Setup: %s", pcui::setup_path().empty() ? "not selected" : pcui::setup_path().c_str());
    ImGui::TextWrapped("Use Update / Repair on the launcher's Home screen to open the wizard and close the "
                       "game. Setup verifies releases and builds your dump locally.");
#endif
    for (int i = 0; i < 7; i++)
    {
        if (i == 6 && !logs_apart) continue;
        ImGui::PushID(i);
        auto path = pcui::folder_path(paths[i]);
        ImGui::SeparatorText(names[i]);
        if (i == 1) {
            if (mode == UI_LAUNCHER) {
                ImGui::BeginDisabled(pcui::mod_busy());
                if (ImGui::Button("Import saves...")) ImGui::OpenPopup("Import saves");
                ui_target("save_import.open");
                ImGui::EndDisabled();
                save_import_dialog();
            } else ImGui::TextWrapped("Import Xbox or PS2 saves from Logs + Fix in the launcher, before starting the game.");
        }
        ImGui::TextWrapped("%s", path.empty() ? "Not available for this run" : path.c_str());
        if (ImGui::Button("Open"))
            pcui::open_path(path, i == 4);
        ImGui::SameLine();
        if (ImGui::Button("Copy path"))
            pcui::copy_text(path);
        ui_target((std::string("Copy ") + names[i]).c_str());
        ImGui::PopID();
    }
    ImGui::SeparatorText("Files");
    ImGui::TextWrapped("Settings are saved as you change them in: %s", pc_settings_path());
    if (ImGui::Button(k_show_file_label)) open_folder();
    ImGui::SameLine();
    static bool confirm_reset;
    if (ImGui::Button("Reset every setting to default")) confirm_reset = true;
    if (confirm_reset) ImGui::OpenPopup("Reset every setting?");
    ImGui::SetNextWindowSizeConstraints(ImVec2(0, 0), ImVec2(ImGui::GetIO().DisplaySize.x - 24, ImGui::GetIO().DisplaySize.y - 24));
    if (ImGui::BeginPopupModal("Reset every setting?", &confirm_reset, ImGuiWindowFlags_AlwaysAutoResize)) {
        ImGui::TextWrapped("Resets graphics, bindings, language, texture selections, cheats, diagnostics and app preferences to factory defaults. Does not delete saves or installed mods, and cannot undo permanent Story profile edits.");
        if (ImGui::Button("Reset")) {
            for (size_t i = 0; i < recomp_settings_count(); i++) {
                RecompSetting *s = recomp_settings_at(i);
                recomp_settings_reset_to_default(s->section, s->key);
            }
            commit();
            confirm_reset = false;
            ImGui::CloseCurrentPopup();
        }
        ImGui::SameLine();
        if (ImGui::Button("Cancel")) { confirm_reset = false; ImGui::CloseCurrentPopup(); }
        ImGui::EndPopup();
    }
    ImGui::SeparatorText("About");
    ImGui::Text("Def Jam: Fight for NY - Recompiled, version %s", DEFJAM_VERSION);
    ImGui::TextDisabled("Dear ImGui %s (MIT)  -  SDL3 (zlib)", IMGUI_VERSION);
#if defined(DEFJAM_APP)
    // Last on the page (owner, 2026-11-02): the app's own Uninstall screen (src/app/app_setup.cpp).
    ImGui::SeparatorText("Uninstall");
    ImGui::TextWrapped("Removes the game from this computer, with its Steam shortcut and this app. You choose "
                       "whether its data folder goes too; your saves are copied first.");
    if (ImGui::Button("Uninstall..."))
        pc_app_open_uninstall();
    ui_target("Uninstall");
#endif
}

static void page_performance(UiMode mode)
{
    ImGui::SeparatorText("Performance reporting");
    settings_group("debug", {"performance_report"});
    auto folder = pcui::fs::u8path(pcui::folder_path(pcui::Folder::Data)) / "performance-reports";
    std::error_code ec;
    ImGui::BeginDisabled(!pcui::fs::is_directory(folder, ec));
    if (ImGui::Button("Open report folder"))
        pcui::open_path(pcui::path_utf8(folder), false);
    ui_target("performance.folder");
    ImGui::EndDisabled();
    item_tooltip("Attach marked.json for a moment you marked, stall.json for a detected stall, or latest.json for recent play.");
#if !defined(DEFJAM_APP)
    if (mode == UI_OVERLAY && recorder_performance_on()) {
        char status[160];
        ImGui::SameLine();
        if (ImGui::Button("Save marked report")) recorder_performance_mark();
        ui_target("performance.mark");
        recorder_performance_status(status, sizeof status);
        ImGui::TextWrapped("%s", status);
    }
#else
    (void)mode;
#endif

    ImGui::TextWrapped("Restart the game after changing this setting. After a slowdown, open Logs + Fix in the in-game "
                       "settings and choose Save marked report. Detailed includes up to 30 seconds of frame data.");
    ImGui::TextWrapped("Your reports stay on this device. Review the JSON file before attaching it to an issue.");
}

static void page_debug(UiMode mode)
{
    ImGui::SeparatorText("Developer tools");

    ImGui::SeparatorText("Texture authoring");
    settings_group("textures", {"dump", "dump_limit"});
    ImGui::TextWrapped("Source captures go to hd-work/runtime. Turn capture off when finished.");
    ImGui::SeparatorText("Play-test recorder");
    settings_group("debug", { "record" });
    ImGui::TextWrapped("Keeps logs/sessions/<time>/ for every run: each frame's timing, what the game was doing, the sound, "
                       "and the last seconds of pictures. The mark key, the mark pad buttons (View and the left stick "
                       "click held together, by default) or the button below save a bug bundle of the "
                       "seconds before it; a crash or a hang saves one by itself. Bundles hold the game's own pictures "
                       "and sound: keep them on this computer. Read one with scripts/bug-bundle.py.");
    ImGui::Indent();
    settings_group("debug", { "mark_key", "mark_pad", "record_fps", "record_seconds", "record_audio", "record_game_state",
                              "auto_bundle_hitch_ms", "hang_seconds", "keep_sessions", "record_guest_ram" });
    ImGui::Unindent();
#if !defined(DEFJAM_APP)
    if (mode == UI_OVERLAY) {
        char status[1024];
        recorder_status(status, sizeof status);
        ImGui::SeparatorText("This run");
        ImGui::TextWrapped("%s", status);
        if (recorder_on()) {
            if (ImGui::Button("Mark a bug here")) recorder_mark("overlay");
            item_tooltip("Saves the last seconds of play, from before the overlay was opened, as a bug bundle.");
        } else {
            ImGui::TextDisabled("Turn recording on above and restart the game to record.");
        }

        /* Story scenes through the game's developer module (src/hooks/dev_module.c, scene_launcher.c). */
        ImGui::SeparatorText("Story scenes");
        static int pick = 0;
        int count = scene_launcher_count();
        if (count <= 0) {
            ImGui::TextDisabled("The game's scene list is not readable yet.");
            return;
        }
        if (pick >= count) pick = 0;
        char current[16];
        scene_launcher_name(pick, current, sizeof current);
        ImGui::SetNextItemWidth(ImGui::GetFontSize() * 8);
        if (ImGui::BeginCombo("Scene", current)) {
            for (int i = 0; i < count; i++) {
                char name[16];
                scene_launcher_name(i, name, sizeof name);
                if (ImGui::Selectable(name, i == pick)) pick = i;
                if (i == pick) ImGui::SetItemDefaultFocus();
            }
            ImGui::EndCombo();
        }
        int playing = scene_launcher_playing();
        bool active = dev_module_active() != 0;
        ImGui::BeginDisabled(playing >= 0);
        ImGui::SameLine();
        if (ImGui::Button("Play scene")) {
            scene_launcher_request(pick);
            dev_module_request(active ? 0 : 1);
        }
        item_tooltip("Plays the scene in the game's developer cinema mode, then returns to the main menu. "
                              "Whatever is running now (a fight, the Story) is left. Close the overlay to watch.");
        ImGui::EndDisabled();
        if (!active) {
            if (ImGui::Button("Developer menu")) dev_module_request(0);
            item_tooltip("EA's own debug menu, driven by pad 1 (try the d-pad and A). "
                                  "Leaves what is running now.");
        } else if (ImGui::Button("Back to the main menu")) {
            dev_module_leave();
        }
        if (playing >= 0) {
            char name[16];
            scene_launcher_name(playing, name, sizeof name);
            ImGui::Text("Playing %s.", name);
        } else {
            ImGui::TextDisabled(active ? "The developer module is running." : "The developer module is not running.");
        }
    }
#endif
}


// ---- cheats (src/patches/cheats.c; issue #71) ----------------------------------------------------------

static std::vector<pcui::Fighter> g_roster;
static bool g_roster_read;
static const char *k_styles[CHEAT_STYLE_COUNT] = {"Kickboxing", "Street fighting", "Martial arts", "Wrestling",
                                                  "Submissions"};
static const char *style_name(int style)
{
    return style >= 0 && style < CHEAT_STYLE_COUNT ? k_styles[style] : "none";
}
static void read_roster()
{
    if (g_roster_read)
        return;
    g_roster_read = true;
    std::ifstream in(std::filesystem::u8path("game/fighter.xml"), std::ios::binary);
    std::string text((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    g_roster = pcui::roster(text);
}
static bool style_combo(const char *label, int *style, bool hybrid)
{
    bool changed = false;
    ImGui::SetNextItemWidth(ImGui::GetFontSize() * 11);
    if (ImGui::BeginCombo(label, *style == CHEAT_STYLE_NONE ? "None" : style_name(*style)))
    {
        if (hybrid && ImGui::Selectable("None", *style == CHEAT_STYLE_NONE))
            *style = CHEAT_STYLE_NONE, changed = true;
        for (int i = 0; i < CHEAT_STYLE_COUNT; i++)
            if (ImGui::Selectable(k_styles[i], *style == i))
                *style = i, changed = true;
        ImGui::EndCombo();
    }
    return changed;
}
static void hero_picker()
{
    RecompSetting *hero = find("cheats", "story_hero");
    if (!hero)
        return;
    read_roster();
    bool locked = hero->source == RECOMP_SETTING_FROM_ENV;
    int value = locked ? hero->value : hero->stored;
    const char *off = "Off (your own fighter)";
    std::string current = value < 0 ? off : "Fighter " + std::to_string(value);
    for (const auto &f : g_roster)
        if (f.id == value)
            current = f.name;
    if (locked)
        ImGui::BeginDisabled();
    ImGui::SetNextItemWidth(ImGui::GetFontSize() * 14);
    if (ImGui::BeginCombo(friendly("cheats", "story_hero"), current.c_str()))
    {
        int chosen = value;
        if (ImGui::Selectable(off, value < 0))
            chosen = -1;
        for (const auto &f : g_roster)
        {
            ImGui::PushID(f.id);
            if (ImGui::Selectable(f.name.c_str(), f.id == value))
                chosen = f.id;
            ImGui::PopID();
        }
        ImGui::EndCombo();
        if (chosen != value && recomp_settings_set("cheats", "story_hero", chosen) > 0)
            commit();
    }
    ui_target("cheats.story_hero");
    if (ImGui::IsItemHovered(ImGuiHoveredFlags_AllowWhenDisabled) || ImGui::IsItemFocused())
        g_help = hero->help;
    item_tooltip(hero->help);
    if (locked)
    {
        ImGui::EndDisabled();
        ImGui::TextDisabled("Set for this run by %s", hero->env);
    }
    if (g_roster.empty())
        ImGui::TextDisabled("The fighter list comes from the game's fighter.xml (game/fighter.xml), which was not found.");
}
// ---- Songs: restored songs and the player's own (docs/custom-songs.md) -----------------------------

struct SongRow
{
    SongEntry entry;
    SongTags tags;
};
static std::vector<SongRow> g_song_rows[3];
static std::map<std::string, size_t> g_blazin_index;
static bool g_songs_scanned = false;
static std::string g_songs_status;
static int g_song_scan_overflow[3];
static int g_song_enable_rejected = -1;

static int song_pool_scan_limit(SongPool pool)
{
    return pool == SONG_BLAZIN ? SONG_BLAZIN_MAX : SONG_LIBRARY_MAX;
}

static int song_pool_capacity(SongPool pool)
{
    return song_library_capacity(pool, recomp_settings_get("songs", "restored", 1));
}

static const char *song_pool_name(SongPool pool)
{
    static const char *const names[] = {"Menu and Beatbox", "Stage music", "Blazin’ cues"};
    return names[pool];
}

static void song_limit_warnings(std::vector<std::string> &warnings, SongPool pool, int enabled, int overflow)
{
    const std::string name = song_pool_name(pool);
    int room = song_pool_capacity(pool);
    if (enabled > room)
        warnings.push_back(name + " has " + std::to_string(enabled) + " tracks enabled. The game can load " +
                           std::to_string(room) + " custom tracks. Turn off some tracks in Songs.");
    if (overflow)
        warnings.push_back("The " + name + " library exceeds the " + std::to_string(song_pool_scan_limit(pool)) +
                           "-file scan limit. Move extra files out of its music folders and rescan.");
}

static std::vector<std::string> songs_check_before_play()
{
    std::vector<std::string> warnings;
    if (!recomp_settings_get("songs", "custom", 1)) return warnings;
    std::string data = pcui::folder_path(pcui::Folder::Data);
    std::vector<SongEntry> found(SONG_BLAZIN_MAX);
    for (SongPool pool : {SONG_MENU, SONG_STAGE, SONG_BLAZIN})
    {
        int overflow;
        int n = song_library_scan(data.c_str(), pool, found.data(), song_pool_scan_limit(pool), &overflow);
        int enabled = pool == SONG_BLAZIN ? 0 : (int)std::count_if(found.begin(), found.begin() + n,
                                                [](const SongEntry &entry) { return entry.on != 0; });
        song_limit_warnings(warnings, pool, enabled, overflow);
    }
    return warnings;
}

static void songs_scan()
{
    std::string data = pcui::folder_path(pcui::Folder::Data);
    std::vector<SongEntry> found(SONG_BLAZIN_MAX);
    g_blazin_index.clear();
    for (SongPool pool : {SONG_MENU, SONG_STAGE, SONG_BLAZIN})
    {
        int n = song_library_scan(data.c_str(), pool, found.data(), song_pool_scan_limit(pool), &g_song_scan_overflow[pool]);
        auto &rows = g_song_rows[pool];
        rows.clear();
        for (int i = 0; i < n; i++)
        {
            SongRow row{};
            row.entry = found[i];
            if (!song_read_tags(found[i].path, &row.tags))
                snprintf(row.tags.title, sizeof row.tags.title, "(cannot read)");
            if (pool == SONG_BLAZIN)
                g_blazin_index.emplace(row.entry.id, rows.size());
            rows.push_back(row);
        }
    }
    g_songs_scanned = true;
}

static int songs_enabled(SongPool pool)
{
    const auto &rows = g_song_rows[pool];
    return (int)std::count_if(rows.begin(), rows.end(), [](const SongRow &row) { return row.entry.on != 0; });
}

static void songs_save(SongPool pool)
{
    std::string data = pcui::folder_path(pcui::Folder::Data);
    std::vector<SongEntry> entries;
    for (auto &row : g_song_rows[pool])
        entries.push_back(row.entry);
    g_songs_status = song_library_save(data.c_str(), pool, entries.data(), (int)entries.size())
                         ? "Saved. The game uses it the next time it starts."
                         : "Could not save the song choices.";
}

// The Beatbox of a profile, from the state file the game writes when the profile loads
// (<data>/song-state/<profile>.txt): every song with its packed state (bits 0-1: 0 never arranged,
// 1 or 3 on, 2 off; the remaining bits give its place) and name. Saving adds a "launcher" line; the next load of
// that profile follows the file over the save (src/patches/song_store.c).
struct BeatboxSong
{
    std::string id, label;
    int state;
};
static std::vector<std::string> g_bb_profiles;
static int g_bb_profile = 0;
static std::vector<BeatboxSong> g_bb_songs;
static std::string g_bb_retail, g_bb_status;
static bool g_bb_loaded = false;

static std::string bb_dir() { return pcui::folder_path(pcui::Folder::Data) + "/song-state"; }

static void bb_list_profiles()
{
    g_bb_profiles.clear();
    std::error_code ec;
    for (auto &e : std::filesystem::directory_iterator(std::filesystem::u8path(bb_dir()), ec))
    {
        std::string name = pcui::path_utf8(e.path().filename());
        if (name.size() > 4 && name.compare(name.size() - 4, 4, ".txt") == 0 && name != "library.txt" && name != "stage-library.txt")
            g_bb_profiles.push_back(name.substr(0, name.size() - 4));
    }
    std::sort(g_bb_profiles.begin(), g_bb_profiles.end());
    if (g_bb_profile >= (int)g_bb_profiles.size())
        g_bb_profile = 0;
}

static void bb_load()
{
    g_bb_songs.clear();
    g_bb_retail.clear();
    g_bb_loaded = true;
    if (g_bb_profiles.empty())
        return;
    std::ifstream f(std::filesystem::u8path(bb_dir() + "/" + g_bb_profiles[g_bb_profile] + ".txt"));
    std::string line;
    while (std::getline(f, line))
    {
        if (line.empty() || line[0] == '#' || line.compare(0, 8, "launcher") == 0)
            continue;
        if (line.compare(0, 7, "retail ") == 0)
        {
            g_bb_retail = line;
            continue;
        }
        char id[32] = "";
        unsigned state = 0;
        int used = 0;
        if (sscanf(line.c_str(), "%31s %x %n", id, &state, &used) < 2 || state >= SONG_BEATBOX_MAX * 4u ||
            g_bb_songs.size() >= SONG_BEATBOX_MAX)
            continue;
        BeatboxSong s{id, used > 0 && used < (int)line.size() ? line.substr(used) : std::string(id), (int)state};
        if (s.label.empty() || s.label == " - ")
            s.label = id;
        g_bb_songs.push_back(s);
    }
    // In Beatbox order: arranged songs by place, then the rest.
    std::stable_sort(g_bb_songs.begin(), g_bb_songs.end(), [](const BeatboxSong &a, const BeatboxSong &b) {
        int pa = (a.state & 3) ? a.state >> 2 : 999, pb = (b.state & 3) ? b.state >> 2 : 999;
        return pa < pb;
    });
}

static bool bb_on(const BeatboxSong &s) { return (s.state & 3) != 0 && (s.state & 3) != 2; }

static void bb_save()
{
    auto path = std::filesystem::u8path(bb_dir() + "/" + g_bb_profiles[g_bb_profile] + ".txt");
    auto part = path;
#if defined(_WIN32)
    part += "." + std::to_string(GetCurrentProcessId()) + ".part";
#else
    part += "." + std::to_string(getpid()) + ".part";
#endif
    std::ofstream f(part, std::ios::trunc);
    f << "# The Beatbox of profile " << g_bb_profiles[g_bb_profile]
      << ", changed on the launcher's Songs page: the next load of the profile follows it.\n";
    if (!g_bb_retail.empty())
        f << g_bb_retail << "\n";
    f << "launcher 1\n";
    for (size_t k = 0; k < g_bb_songs.size(); k++)
    {
        unsigned state = (unsigned)(k << 2) | (bb_on(g_bb_songs[k]) ? 3u : 2u);
        g_bb_songs[k].state = state;
        char hex[8];
        snprintf(hex, sizeof hex, "%02X", state);
        f << g_bb_songs[k].id << " " << hex << " " << g_bb_songs[k].label << "\n";
    }
    f.close();
    std::error_code ec;
    if (f.good())
        std::filesystem::rename(part, path, ec);
    bool saved = f.good() && !ec;
    if (!saved)
        std::filesystem::remove(part, ec);
    g_bb_status = saved ? "Saved. The game uses it the next time this profile loads." : "Could not save the Beatbox.";
}

static void page_beatbox()
{
    float scale = ImGui::GetStyle().FontScaleMain;
    ImGui::SeparatorText("Beatbox");
    if (!g_bb_loaded)
    {
        bb_list_profiles();
        bb_load();
    }
    if (g_bb_profiles.empty())
    {
        ImGui::TextWrapped("Load a profile in the game once (start Story or Battle with it) and its Beatbox appears here.");
        return;
    }
    ImGui::SetNextItemWidth(240 * scale);
    if (ImGui::BeginCombo("Profile", g_bb_profiles[g_bb_profile].c_str()))
    {
        for (int i = 0; i < (int)g_bb_profiles.size(); i++)
            if (ImGui::Selectable(g_bb_profiles[i].c_str(), i == g_bb_profile))
            {
                g_bb_profile = i;
                bb_load();
            }
        ImGui::EndCombo();
    }
    ui_target("songs.beatbox.profile");
    int on = 0;
    for (auto &s : g_bb_songs)
        on += bb_on(s);
    ImGui::SameLine();
    ImGui::Text("%d of %d songs on", on, (int)g_bb_songs.size());
    ImGui::TextDisabled("The songs this profile's Beatbox plays, in its order. Changes apply the next time the profile loads.");
    bool changed = false;
    int move_from = -1, move_to = -1;
    if (ImGui::BeginTable("beatbox", 3, ImGuiTableFlags_RowBg | ImGuiTableFlags_BordersInnerH | ImGuiTableFlags_SizingStretchProp))
    {
        ImGui::TableSetupColumn("On", ImGuiTableColumnFlags_WidthFixed, 50 * scale);
        ImGui::TableSetupColumn("Song");
        ImGui::TableSetupColumn("Order", ImGuiTableColumnFlags_WidthFixed, 110 * scale);
        ImGui::TableHeadersRow();
        for (size_t i = 0; i < g_bb_songs.size(); i++)
        {
            BeatboxSong &s = g_bb_songs[i];
            ImGui::PushID((int)i + 10000);
            ImGui::TableNextRow();
            ImGui::TableNextColumn();
            bool v = bb_on(s);
            if (ImGui::Checkbox("##on", &v))
            {
                s.state = (s.state & ~3) | (v ? 3 : 2);
                changed = true;
            }
            ui_target(("songs.beatbox.on." + s.id).c_str());
            ImGui::TableNextColumn();
            ImGui::TextUnformatted(s.label.c_str());
            ImGui::TableNextColumn();
            if (ImGui::ArrowButton("##up", ImGuiDir_Up) && i > 0)
            {
                move_from = (int)i;
                move_to = (int)i - 1;
            }
            ImGui::SameLine();
            if (ImGui::ArrowButton("##down", ImGuiDir_Down) && i + 1 < g_bb_songs.size())
            {
                move_from = (int)i;
                move_to = (int)i + 1;
            }
            ImGui::PopID();
        }
        ImGui::EndTable();
    }
    if (move_from >= 0)
    {
        std::swap(g_bb_songs[move_from], g_bb_songs[move_to]);
        changed = true;
    }
    if (changed)
        bb_save();
    if (!g_bb_status.empty())
        ImGui::TextDisabled("%s", g_bb_status.c_str());
}

static bool choose_blazin_cue(SongEntry &entry)
{
    size_t count = 0;
    const SongRetailCue *retail = song_retail_cues(&count);
    std::string active = entry.cue[0] ? entry.cue : std::string("r:") + retail[0].id;
    const char *selected = entry.cue[0] ? "Unavailable (using retail default)" : retail[0].label;
    for (size_t i = 0; i < count; i++)
        if (active == std::string("r:") + retail[i].id) selected = retail[i].label;
    const auto &cues = g_song_rows[SONG_BLAZIN];
    if (active.compare(0, 2, "c:") == 0)
    {
        auto it = g_blazin_index.find(active.substr(2));
        if (it != g_blazin_index.end()) selected = cues[it->second].tags.title;
    }
    ImGui::SetNextItemWidth(-1);
    bool changed = false;
    if (ImGui::BeginCombo("##blazin", selected))
    {
        ImGui::SeparatorText("Retail cues");
        for (size_t i = 0; i < count; i++)
        {
            std::string key = std::string("r:") + retail[i].id;
            if (ImGui::Selectable(retail[i].label, key == active))
            {
                snprintf(entry.cue, sizeof entry.cue, "%s", key.c_str());
                changed = true;
            }
        }
        if (!cues.empty())
        {
            ImGui::SeparatorText("Your cues");
            static ImGuiTextFilter filter;
            if (ImGui::IsWindowAppearing()) filter.Clear();
            filter.Draw("Filter", -55 * ImGui::GetStyle().FontScaleMain);
            std::vector<size_t> matching;
            if (filter.IsActive())
            {
                for (size_t i = 0; i < cues.size(); i++)
                {
                    std::string label = std::string(cues[i].tags.title) + " - " + cues[i].tags.artist;
                    if (filter.PassFilter(label.c_str())) matching.push_back(i);
                }
            }
            ImGuiListClipper clipper;
            clipper.Begin((int)(filter.IsActive() ? matching.size() : cues.size()));
            while (clipper.Step())
            {
                for (int i = clipper.DisplayStart; i < clipper.DisplayEnd; i++)
                {
                    const auto &row = cues[filter.IsActive() ? matching[i] : (size_t)i];
                    std::string key = std::string("c:") + row.entry.id;
                    std::string label = std::string(row.tags.title) + " - " + row.tags.artist + "##" + key;
                    if (ImGui::Selectable(label.c_str(), key == active))
                    {
                        snprintf(entry.cue, sizeof entry.cue, "%s", key.c_str());
                        changed = true;
                    }
                }
            }
        }
        ImGui::EndCombo();
    }
    ui_target(("songs.blazin." + std::string(entry.id)).c_str());
    return changed;
}

static void song_pool_table(SongPool pool)
{
    auto &rows = g_song_rows[pool];
    if (rows.empty())
    {
        ImGui::TextDisabled("No music files found.");
        return;
    }
    const bool stage = pool == SONG_STAGE;
    float scale = ImGui::GetStyle().FontScaleMain;
    int room = song_pool_capacity(pool), enabled = songs_enabled(pool);
    bool changed = false;
    ImGui::PushID((int)pool);
    if (ImGui::BeginTable("songs", stage ? 4 : 3, ImGuiTableFlags_RowBg | ImGuiTableFlags_BordersInnerH |
                         ImGuiTableFlags_Resizable | ImGuiTableFlags_SizingStretchProp))
    {
        ImGui::TableSetupColumn("In game", ImGuiTableColumnFlags_WidthFixed, 70 * scale);
        ImGui::TableSetupColumn("Song");
        ImGui::TableSetupColumn("Artist");
        if (stage) ImGui::TableSetupColumn("Blazin’ loop");
        ImGui::TableHeadersRow();
        int used = 0;
        for (auto &row : rows)
        {
            ImGui::PushID(row.entry.id);
            ImGui::TableNextRow();
            ImGui::TableNextColumn();
            bool in_game = row.entry.on != 0;
            if (ImGui::Checkbox("##on", &in_game))
            {
                if (in_game && enabled >= room)
                    g_song_enable_rejected = pool;
                else
                {
                    enabled += in_game ? 1 : -1;
                    row.entry.on = in_game;
                    changed = true;
                }
            }
            ui_target(("songs.on." + std::string(row.entry.id)).c_str());
            used += row.entry.on;
            ImGui::TableNextColumn();
            if (row.entry.on && used > room) ImGui::TextDisabled("%s (no room)", row.tags.title);
            else ImGui::TextUnformatted(row.tags.title);
            if (ImGui::IsItemHovered())
                ImGui::SetTooltip("%s\\nAlbum: %s", row.entry.path, row.tags.album);
            ImGui::TableNextColumn();
            ImGui::TextUnformatted(row.tags.artist);
            if (stage)
            {
                ImGui::TableNextColumn();
                changed |= choose_blazin_cue(row.entry);
            }
            ImGui::PopID();
        }
        ImGui::EndTable();
    }
    ImGui::PopID();
    if (changed) songs_save(pool);
}

static void page_songs(UiMode mode)
{
    ImGui::SeparatorText("Songs");
    settings_group("songs", {"restored", "custom"});
    ImGui::TextWrapped("Add MP3, FLAC, Ogg or WAV files. The game converts them the first time it loads them.");
    std::string data = pcui::folder_path(pcui::Folder::Data);
    char folder[SONG_LIBRARY_PATH];
    song_library_folder(data.c_str(), SONG_MENU, folder, sizeof folder);
    if (ImGui::Button("Open songs folder")) pcui::open_path(folder);
    ui_target("songs.open_folder");
    ImGui::SameLine();
    song_library_folder(data.c_str(), SONG_STAGE, folder, sizeof folder);
    if (ImGui::Button("Open stage-songs folder")) pcui::open_path(folder);
    ui_target("songs.open_stage_folder");
    song_library_folder(data.c_str(), SONG_BLAZIN, folder, sizeof folder);
    if (ImGui::Button("Open blazin-loops folder")) pcui::open_path(folder);
    ui_target("songs.open_blazin_folder");
    ImGui::SameLine();
    if (ImGui::Button("Look for songs again") || !g_songs_scanned)
    {
        songs_scan();
        g_bb_loaded = false;
    }
    ui_target("songs.rescan");
    if (mode != UI_LAUNCHER)
        ImGui::TextDisabled("Changes apply the next time the game starts.");

    std::vector<std::string> warnings;
    for (SongPool pool : {SONG_MENU, SONG_STAGE, SONG_BLAZIN})
        song_limit_warnings(warnings, pool, pool == SONG_BLAZIN ? 0 : songs_enabled(pool), g_song_scan_overflow[pool]);
    if (!warnings.empty())
    {
        ImGui::PushStyleColor(ImGuiCol_Text, pcui::gold());
        for (const auto &warning : warnings) ImGui::TextWrapped("%s", warning.c_str());
        ImGui::PopStyleColor();
    }

    ImGui::SeparatorText("Menu and Beatbox");
    settings_group("songs", {"folders"});
    song_pool_table(SONG_MENU);
    ImGui::SeparatorText("Stage music");
    ImGui::TextWrapped("Stage songs play in fights. Choose a retail Blazin’ loop or add your own to blazin-loops. "
                       "With an empty Stage library, fights use the retail soundtrack.");
    song_pool_table(SONG_STAGE);
    if (!g_songs_status.empty())
        ImGui::TextDisabled("%s", g_songs_status.c_str());

    ImGui::SeparatorText("Shortcuts");
    ImGui::TextWrapped("The game also receives the pad buttons you press to skip or restart a song.");
    settings_group("songs", {"skip_pad", "restart_pad", "skip_key", "restart_key"});
    page_beatbox();
}

#if !defined(DEFJAM_APP)
static void battle_cpu_profile_picker(const BattleCpuProfiles &profiles)
{
    if (std::none_of(std::begin(profiles.names), std::end(profiles.names),
                     [](const auto &name) { return name[0] != 0; })) {
        ImGui::TextDisabled("No saved created fighters available.");
        return;
    }
    for (unsigned slot = 1; slot < BATTLE_FIGHTERS; ++slot) {
        int selected = profiles.choice[slot];
        char label[32];
        snprintf(label, sizeof label, "Player %u CPU fighter", slot + 1);
        if (ImGui::BeginCombo(label, selected < 0 ? "Regular roster" : profiles.names[selected])) {
            if (ImGui::Selectable("Regular roster", selected < 0))
                battle_cpu_choose_profile(slot, -1);
            for (int profile = 0; profile < BATTLE_PROFILES; ++profile) {
                if (!profiles.names[profile][0])
                    continue;
                ImGui::PushID(profile);
                if (ImGui::Selectable(profiles.names[profile], selected == profile))
                    battle_cpu_choose_profile(slot, profile);
                ui_target(("battle.cpu." + std::to_string(slot) + ".profile." + std::to_string(profile)).c_str());
                ImGui::PopID();
            }
            ImGui::EndCombo();
        }
        ui_target(("battle.cpu." + std::to_string(slot)).c_str());
    }
}
#endif

static void page_cheats(UiMode mode)
{
    ImGui::SeparatorText("Battle CPU");
    settings_group("cheats", {"battle_cpu_p1"});
    ImGui::TextUnformatted("Created CPU opponents");
    bool can_assign = false;
#if !defined(DEFJAM_APP)
    BattleCpuProfiles profiles;
    can_assign = mode != UI_LAUNCHER && battle_cpu_profiles(&profiles);
#endif
    ImGui::TextWrapped(can_assign
        ? "Assign a saved fighter to P2-P4, then select that slot's created-fighter tile on the character-select screen."
        : "On the Battle ID screen, open Cheats in the overlay to assign a saved fighter to P2-P4. "
          "Then select that slot's created-fighter tile on the character-select screen.");
#if !defined(DEFJAM_APP)
    if (can_assign)
        battle_cpu_profile_picker(profiles);
#endif

    ImGui::SeparatorText("Fights");
    settings_group("cheats", {"infinite_health", "max_blazin", "no_regen", "fighter_size", "instant_ko"});
    ImGui::TextWrapped("Fight cheats apply as you change them. Instant KO wins can advance Story progress. "
                       "Max Blazin' fills the meter five seconds into a fight; start Blazin' as usual. Giant and tiny "
                       "change only the picture: reach and collision stay the same.");
    ImGui::SeparatorText("Story fights");
    hero_picker();
    ImGui::TextWrapped("Story fights are played as that fighter, with their look and moves. Cutscenes, the crib and "
                       "the shops still show your own fighter. Nothing is saved into your profile.");

    if (mode == UI_LAUNCHER)
    {
        ImGui::SeparatorText("Story Randomizer");
        setting_widget(find("cheats", "story_randomizer"));
        ImGui::BeginDisabled(!recomp_settings_get("cheats", "story_randomizer", 0));
        setting_widget(find("cheats", "story_randomizer_all"));
        ImGui::EndDisabled();
        ImGui::TextWrapped("Create a new User ID in Story to use the randomizer. The campaign keeps its seed, "
                           "randomization mode and enabled fighter roster. Randomize Everything includes major Story "
                           "and girlfriend fights.");
        setting_widget(find("cheats", "story_randomizer_native_scaling"));
        ImGui::TextWrapped("Story mode gives early opponents a stat handicap to balance fights against a new fighter. "
                           "Randomized fights can be much harder with this option disabled. Changes apply to the next "
                           "fight in new and existing randomized campaigns.");
    }

    ImGui::SeparatorText("Story profile");
    ImGui::PushStyleColor(ImGuiCol_Text, ImVec4(1, 0.75f, 0.2f, 1));
    ImGui::TextWrapped("These change the Story profile you are playing. Once the game saves, the change is permanent "
                       "and cannot be undone. Copy your save folder first (Logs + Fix, Saves).");
    ImGui::PopStyleColor();
    if (mode == UI_LAUNCHER)
    {
        ImGui::TextWrapped("Open the in-game overlay while you play Story to use these.");
        return;
    }
#if !defined(DEFJAM_APP)
    CheatStory story;
    static int pending, main_style = -1, hybrid1 = CHEAT_STYLE_NONE, hybrid2 = CHEAT_STYLE_NONE;
    if (!cheats_story_info(&story))
    {
        ImGui::TextDisabled("Start Story mode with your profile first.");
        main_style = -1;
    }
    else
    {
        ImGui::Text("Cash: $%u    Development points: %u", story.cash, story.devpts);
        ImGui::Text("Fighting styles: %s%s%s%s%s", style_name(story.style[0]),
                    story.style[1] == CHEAT_STYLE_NONE ? "" : ", ", story.style[1] == CHEAT_STYLE_NONE ? "" : style_name(story.style[1]),
                    story.style[2] == CHEAT_STYLE_NONE ? "" : ", ", story.style[2] == CHEAT_STYLE_NONE ? "" : style_name(story.style[2]));
        if (ImGui::Button("Max cash ($999,999)"))
            pending = CHEAT_STORY_CASH;
        ui_target("Max cash");
        ImGui::SameLine();
        if (ImGui::Button("Max development points (99,999)"))
            pending = CHEAT_STORY_DEVPTS;
        ui_target("Max development points");
        if (main_style < 0)
        {
            main_style = story.style[0] < CHEAT_STYLE_COUNT ? story.style[0] : 0;
            hybrid1 = story.style[1];
            hybrid2 = story.style[2];
        }
        style_combo("Main style", &main_style, false);
        style_combo("First hybrid", &hybrid1, true);
        style_combo("Second hybrid", &hybrid2, true);
        if (ImGui::Button("Change fighting styles"))
            pending = CHEAT_STORY_STYLES;
        ui_target("Change fighting styles");
        item_tooltip("Your fighter's main style and up to two hybrid styles, as if learned at the gym. Each style "
                     "can be chosen once; the second hybrid needs a first.");
        if (pending)
            ImGui::OpenPopup("Change your Story profile?");
    }
    if (ImGui::BeginPopupModal("Change your Story profile?", nullptr, ImGuiWindowFlags_AlwaysAutoResize))
    {
        ImGui::PushTextWrapPos(ImGui::GetFontSize() * 28);
        ImGui::TextWrapped("%s is written into the Story profile you are playing. When the game next saves, the "
                           "change is permanent and cannot be undone. Copy your save folder first if you may want "
                           "to go back.",
                           pending == CHEAT_STORY_CASH     ? "$999,999 cash"
                           : pending == CHEAT_STORY_DEVPTS ? "99,999 development points"
                                                           : "The new fighting styles");
        ImGui::PopTextWrapPos();
        if (ImGui::Button("Apply"))
        {
            cheats_story_request(pending, main_style, hybrid1, hybrid2);
            pending = 0;
            ImGui::CloseCurrentPopup();
        }
        ui_target("Apply");
        ImGui::SameLine();
        if (ImGui::Button("Cancel"))
        {
            pending = 0;
            ImGui::CloseCurrentPopup();
        }
        ImGui::EndPopup();
    }
    if (*cheats_story_status())
        ImGui::TextWrapped("%s", cheats_story_status());
#endif
}

static int g_page = 0;
static bool g_advanced = false, g_select_page = false, g_return_focus = false;
static std::string g_home_return = "Settings";
static const char *page_names[] = {"Graphics", "Controls", "Mods", "Songs", "Language & access", "Cheats", "App preferences", "Logs + Fix"};
static const int k_pages = (int)(sizeof page_names / sizeof page_names[0]);
static void controls_page()
{
    if (ImGui::CollapsingHeader("Controller mapping")) page_pad_buttons();
    if (ImGui::CollapsingHeader("Keyboard and mouse")) page_keyboard();
    page_controllers();
}
UiResult ui_draw(UiMode mode, float x, float y, float width, float height)
{
    UiResult result;
    g_mode = mode;
    capture_poll_pad();
    g_targets.clear();
    g_help.clear();
    pcui::setup_poll();
    pcui::save_import_poll();
    if (pcui::mod_poll()) {
        refresh_packs(true);
        for (auto &entry : g_mod_thumbnails)
            if (!entry.second.ready) entry.second.version.clear();
    }
    static bool recovery_attempted = false;
    if (mode == UI_LAUNCHER && pcui::mod_recovery_needed() && !pcui::mod_busy() && !recovery_attempted) {
        recovery_attempted = true; pcui::mod_start("recover");
    }
    if (!pcui::mod_recovery_needed()) recovery_attempted = false;
    // Once per launcher session, look for newer versions of the installed mods so Home can say so
    // ("Mods (Updates Available)"). The same switch as the app's own update check turns it off.
    static bool update_check_started = false;
    if (mode == UI_LAUNCHER && !update_check_started && !pcui::mod_busy() && !pcui::mod_recovery_needed()) {
        update_check_started = true;
        if (recomp_settings_get("launcher", "check_updates", 1)) pcui::mod_start("check-updates");
    }
    float scale = ImGui::GetStyle().FontScaleMain;
    ImGui::SetNextWindowPos(ImVec2(x, y));
    ImGui::SetNextWindowSize(ImVec2(width, height));
    auto flags = ImGuiWindowFlags_NoTitleBar | ImGuiWindowFlags_NoResize | ImGuiWindowFlags_NoMove |
                 ImGuiWindowFlags_NoCollapse | ImGuiWindowFlags_NoSavedSettings |
                 ImGuiWindowFlags_NoBringToFrontOnFocus | ImGuiWindowFlags_NoScrollbar |
                 ImGuiWindowFlags_NoScrollWithMouse;
    // At maximum text size, keep enough height for the independently scrolling controls.
    bool tight = height < 250 * scale;
    ImVec2 padding = ImGui::GetStyle().WindowPadding;
    if (tight)
        padding.y = std::min(padding.y, 8 * scale);
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, padding);
    ImGui::Begin("##settings", nullptr, flags);
    ImGui::PopStyleVar();
    const char *brand = tight ? "DEF JAM" : "DEF JAM RECOMPILED";
    float header_width = ImGui::CalcTextSize(brand).x +
                         ImGui::CalcTextSize("/ v" DEFJAM_VERSION).x + ImGui::GetStyle().ItemSpacing.x;
    bool version_inline = header_width < ImGui::GetContentRegionAvail().x;
    ImGui::TextUnformatted(brand);
    if (version_inline)
        ImGui::SameLine();
    ImGui::TextDisabled("/ v%s", DEFJAM_VERSION);
    ImGui::Separator();
    bool advanced = mode == UI_OVERLAY || g_advanced;
    bool compact_footer = height < 600 * scale && pcui::action_status().empty();
    float footer = ImGui::GetFrameHeightWithSpacing() * (compact_footer ? 1.0f : 2.1f) +
                   (compact_footer && tight ? 8 : 25) * scale;
#if defined(DEFJAM_APP)
    if (mode == UI_LAUNCHER) pc_app_home_notice();
#else
    if (mode == UI_LAUNCHER) {
        if (ImGui::Button("Check for updates")) pcui::open_path("https://github.com/vyanhursky/DefJamFFNY-recomp/releases/latest");
        ui_target("updates.check");
        ImGui::TextWrapped("Opens the latest release in your browser. Logs + Fix provides setup and repair.");
        ImGui::Separator();
    }
#endif
    ImGui::BeginChild("page", ImVec2(0, -footer), ImGuiChildFlags_None, ImGuiWindowFlags_NoBackground);
    if (!advanced)
    {
        auto home = ui_launcher_home(ImGui::GetContentRegionAvail().x, ImGui::GetContentRegionAvail().y,
                                     g_return_focus ? g_home_return.c_str() : nullptr);
        g_return_focus = false;
        result.play = home.play && !pcui::save_import_busy() && !pcui::mod_busy() && !pcui::mod_recovery_needed();
        if (home.route != UiHomeRoute::None)
        {
            g_advanced = true;
            ImGui::SetScrollY(0);
            g_select_page = true;
            g_home_return = home.target;
            switch (home.route) {
            case UiHomeRoute::Controls: g_page = 1; break;
            case UiHomeRoute::Mods: g_page = 2; break;
            case UiHomeRoute::Songs: g_page = 3; break;
            case UiHomeRoute::Cheats: g_page = 5; break;
            case UiHomeRoute::Logs: g_page = 7; break;
            default: break;
            }
        }
    }
    else
    {
        bool compact_header = height < 500 * scale;
        if (mode == UI_LAUNCHER)
        {
            if (ImGui::Button(compact_header ? "< Back" : "< Back to launcher"))
            {
                g_advanced = false;
                ImGui::SetScrollY(0);
                g_return_focus = true;
            }
            ui_target("Back");
            if (compact_header || width > 650 * scale)
                ImGui::SameLine();
        }
        if (!compact_header)
            pcui::heading("SETTINGS", 24 * scale);
        bool popup = ImGui::IsPopupOpen(nullptr, ImGuiPopupFlags_AnyPopupId | ImGuiPopupFlags_AnyPopupLevel);
        if (!ui_capturing() && !popup)
        {
            if (ImGui::IsKeyPressed(ImGuiKey_GamepadR1, false))
            {
                g_page = (g_page + 1) % k_pages;
                g_select_page = true;
            }
            if (ImGui::IsKeyPressed(ImGuiKey_GamepadL1, false))
            {
                g_page = (g_page + k_pages - 1) % k_pages;
                g_select_page = true;
            }
            if (mode == UI_LAUNCHER && (ImGui::IsKeyPressed(ImGuiKey_Escape, false) ||
                                        ImGui::IsKeyPressed(ImGuiKey_GamepadFaceRight, false)))
            {
                g_advanced = false;
                ImGui::SetScrollY(0);
                g_return_focus = true;
            }
        }
        // At large text sizes a vertical selector keeps every category available.
        bool narrow = ImGui::GetContentRegionAvail().x < 680 * scale;
        if (narrow)
        {
            ImGui::SetNextItemWidth(-1);
            if (ImGui::BeginCombo("##category", page_names[g_page]))
            {
                for (int i = 0; i < k_pages; i++)
                    if (ImGui::Selectable(page_names[i], g_page == i))
                        g_page = i;
                ImGui::EndCombo();
            }
            ui_target("Category");
        }
        else if (ImGui::BeginTabBar("categories", ImGuiTabBarFlags_NoCloseWithMiddleMouseButton))
        {
            int requested = g_page;
            for (int i = 0; i < k_pages; i++)
            {
                bool active =
                    ImGui::BeginTabItem(page_names[i], nullptr,
                                        g_select_page && requested == i ? ImGuiTabItemFlags_SetSelected : 0);
                ui_target(page_names[i]);
                if (i == 7) ui_target("Help");
                if (active)
                {
                    g_page = i;
                    ImGui::EndTabItem();
                }
            }
            ImGui::EndTabBar();
        }
        g_select_page = false;
        bool inspector = ImGui::GetContentRegionAvail().x >= 900 * scale;
        if (!inspector) {
            if (ImGui::Button("About the selected option")) ImGui::OpenPopup("Option help");
            ui_target("settings.help");
            ImGui::SetNextWindowSize(ImVec2(std::min(500 * scale, width - 24), std::min(300 * scale, height - 24)), ImGuiCond_Appearing);
            if (ImGui::BeginPopupModal("Option help", nullptr, ImGuiWindowFlags_NoResize)) {
                ImGui::BeginChild("help text", ImVec2(0, -ImGui::GetFrameHeightWithSpacing()));
                ImGui::TextWrapped("%s", g_help.empty() ? "Focus an option to see its explanation here." : g_help.c_str());
                ImGui::EndChild();
                if (ImGui::Button("Done") || ImGui::IsKeyPressed(ImGuiKey_Escape) || ImGui::IsKeyPressed(ImGuiKey_GamepadFaceRight)) ImGui::CloseCurrentPopup();
                ImGui::EndPopup();
            }
        }
        ImGui::BeginChild("settings content",
                          ImVec2(inspector ? ImGui::GetContentRegionAvail().x - 280 * scale : 0, 0),
                          ImGuiChildFlags_None, ImGuiWindowFlags_NoBackground);
        switch (g_page)
        {
        case 0:
            page_display();
            break;
        case 1:
            controls_page();
            break;
        case 2:
            page_mods();
            break;
        case 3:
            page_songs(mode);
            break;
        case 4:
            page_general(mode);
            break;
        case 5:
            page_cheats(mode);
            ImGui::SeparatorText("Permanent profile changes");
            if (recomp_settings_get("debug", "unlock_all", 0)) {
                ImGui::TextWrapped("Unlock all is enabled. Turning it off does not undo saved unlocks.");
                if (ImGui::Button("Turn off unlock all")) { recomp_settings_set("debug", "unlock_all", 0); commit(); }
            } else {
                if (ImGui::Button("Unlock all fighters and venues...")) ImGui::OpenPopup("Permanent unlocks");
                ui_target("cheats.unlock_all");
            }
            ImGui::SetNextWindowSizeConstraints(ImVec2(0, 0), ImVec2(width - 24, height - 24));
            if (ImGui::BeginPopupModal("Permanent unlocks", nullptr, ImGuiWindowFlags_AlwaysAutoResize)) {
                ImGui::PushTextWrapPos(ImGui::GetCursorPosX() + std::min(420 * scale, width - 80));
                ImGui::TextWrapped("This can permanently save unlocks to your Story profile. Turning it off will not restore your previous progress. Back up your saves in Logs + Fix first.");
                ImGui::PopTextWrapPos();
                if (ImGui::Button("Enable permanent unlocks")) { recomp_settings_set("debug", "unlock_all", 1); commit(); ImGui::CloseCurrentPopup(); }
                ui_target("cheats.unlock_all.confirm");
                if (ImGui::Button("Cancel") || ImGui::IsKeyPressed(ImGuiKey_Escape) || ImGui::IsKeyPressed(ImGuiKey_GamepadFaceRight)) ImGui::CloseCurrentPopup();
                ImGui::EndPopup();
            }
            break;
        case 6:
            settings_group("debug", {"skip_intro"});
            ImGui::TextWrapped("Skip startup movies and the legal screen; Story cutscenes still play.");
            ImGui::Spacing();
            settings_group("launcher", {"skip", "check_updates"});
            ImGui::TextWrapped("To reopen a skipped launcher, hold Shift or both shoulder buttons at startup, or use --launcher. Steam shortcuts open the launcher unless you choose to skip it.");
            break;
        case 7:
            page_performance(mode);
            page_maintenance(mode);
            if (ImGui::CollapsingHeader("Developer diagnostics")) page_debug(mode);
            break;
        }
        ImGui::EndChild();
        if (inspector)
        {
            ImGui::SameLine();
            ImGui::BeginChild("context help", ImVec2(0, 0),
                              ImGuiChildFlags_Borders | ImGuiChildFlags_AlwaysUseWindowPadding);
            pcui::heading("ABOUT THIS OPTION", 18 * scale);
            ImGui::Spacing();
            ImGui::TextWrapped(
                "%s", g_help.empty()
                          ? "Focus or hover a setting to see what it does. Changes save as you make them."
                          : g_help.c_str());
            ImGui::Spacing();
            ImGui::TextColored(pcui::gold(), mode == UI_LAUNCHER ? "Startup changes apply on Play."
                                                                 : "Startup changes apply next launch.");
            ImGui::EndChild();
        }
    }
    ImGui::EndChild();
    ImGui::Separator();
    std::string restart = restart_needed();
    if (g_save_failed) {
        ImGui::TextColored(pcui::gold(), "Could not save settings.");
        ImGui::SameLine();
        if (ImGui::SmallButton("Retry save")) commit();
    }
    else if (!compact_footer && !pcui::action_status().empty())
    {
        ImGui::BeginChild("last action", ImVec2(0, ImGui::GetTextLineHeight() * 2), ImGuiChildFlags_None,
                          ImGuiWindowFlags_NoBackground);
        ImGui::TextWrapped("%s", pcui::action_status().c_str());
        ImGui::EndChild();
    }
    else if (!compact_footer && !restart.empty())
        ImGui::TextWrapped("%s: %s", mode == UI_LAUNCHER ? "Applies on Play" : "Next launch",
                           restart.c_str());
    else if (!compact_footer)
        ImGui::TextDisabled(mode == UI_LAUNCHER ? "Saved as you change / startup options apply on Play"
                                                : "Saved as you change / startup options apply next launch");
    // Keep actions reachable even at 250% text scale; the body scrolls independently.
    if (mode == UI_LAUNCHER)
    {
        if (ImGui::Button("Quit"))
            result.leave = true;
        ui_target("Quit");
        ImGui::SameLine();
        if (true)
        {
            ImGui::BeginDisabled(pcui::save_import_busy() || pcui::mod_busy() || pcui::mod_recovery_needed());
            if (pcui::play_button("PLAY", ImVec2(100 * scale, 0),
                                  tight ? ImGui::GetFontSize() / scale : 30.0f))
                result.play = true;
            ui_target("Play");
            if (!advanced && ImGui::IsWindowAppearing()) ImGui::SetItemDefaultFocus();
            ImGui::EndDisabled();
            ImGui::SameLine();
#if defined(DEFJAM_APP)
            if (float beside = pc_app_beside_play_width(); beside > 0) {
                pc_app_beside_play(beside, 0);
                ImGui::SameLine();
            }
#endif
        }
        if (!compact_footer)
            ImGui::TextDisabled("Navigate with mouse, keyboard, or controller.");
        else
        {
            const char *status = g_save_failed ? "Not saved" : mode == UI_LAUNCHER || restart.empty() ? "Saved" : "Next launch";
            if (ImGui::GetContentRegionAvail().x >= ImGui::CalcTextSize(status).x)
                ImGui::TextDisabled("%s", status);
        }
    }
    else
    {
        if (ImGui::Button("Close"))
            result.leave = true;
        ImGui::SameLine();
        if (!compact_footer)
            ImGui::TextDisabled("Navigate with mouse, keyboard, or controller.");
        else
        {
            const char *status = g_save_failed ? "Not saved" : mode == UI_LAUNCHER || restart.empty() ? "Saved" : "Next launch";
            if (ImGui::GetContentRegionAvail().x >= ImGui::CalcTextSize(status).x)
                ImGui::TextDisabled("%s", status);
        }
    }
    if (mode == UI_LAUNCHER && pcui::save_import_busy()) {
        result.play = result.setup = result.leave = false;
        ImGui::TextWrapped("%s", pcui::save_import_view().status.c_str());
    }
    if (mode == UI_LAUNCHER && pcui::mod_busy()) {
        result.play = false;
        ImGui::TextWrapped("%s", pcui::mod_status().c_str());
    }
    static SongPool rejected_pool = SONG_MENU;
    if (g_song_enable_rejected >= 0)
    {
        rejected_pool = (SongPool)g_song_enable_rejected;
        ImGui::OpenPopup("Song limit reached");
        g_song_enable_rejected = -1;
    }
    if (ImGui::BeginPopupModal("Song limit reached", nullptr, ImGuiWindowFlags_AlwaysAutoResize))
    {
        ImGui::PushTextWrapPos(ImGui::GetFontSize() * 26);
        ImGui::TextWrapped("%s can use up to %d custom tracks. Turn one off before enabling another.",
                           song_pool_name(rejected_pool), song_pool_capacity(rejected_pool));
        ImGui::PopTextWrapPos();
        if (ImGui::Button("OK")) ImGui::CloseCurrentPopup();
        ui_target("songs.limit.ok");
        ImGui::EndPopup();
    }
    if (mode == UI_LAUNCHER)
    {
        static std::vector<std::string> launch_song_warnings;
        if (result.play)
        {
            launch_song_warnings = songs_check_before_play();
            if (!launch_song_warnings.empty())
            {
                result.play = false;
                ImGui::OpenPopup("Song limits exceeded");
            }
        }
        if (ImGui::BeginPopupModal("Song limits exceeded", nullptr, ImGuiWindowFlags_AlwaysAutoResize))
        {
            ImGui::PushTextWrapPos(std::min(ImGui::GetFontSize() * 29, width - 64 * scale));
            for (const auto &warning : launch_song_warnings) ImGui::TextWrapped("%s", warning.c_str());
            ImGui::TextWrapped("If you play now, the game will skip excess files.");
            ImGui::PopTextWrapPos();
            if (ImGui::Button("Manage Songs"))
            {
                g_advanced = true;
                g_page = 3;
                g_select_page = true;
                g_home_return = "Songs";
                g_songs_scanned = false;
                ImGui::CloseCurrentPopup();
            }
            ui_target("songs.limit.manage");
            ImGui::SetItemDefaultFocus();
            ImGui::SameLine();
            if (ImGui::Button("Play anyway"))
            {
                result.play = true;
                ImGui::CloseCurrentPopup();
            }
            ui_target("songs.limit.continue");
            ImGui::EndPopup();
        }
    }
#if defined(DEFJAM_APP)
    // The app runs setup itself (src/app/app_setup.cpp): no wizard to find and open.
    if (g_setup_request || g_app_maintenance)
        result.setup = true;
    g_setup_request = g_app_maintenance = false;
#else
    if (g_setup_request)
    {
        ImGui::OpenPopup("Update / Repair");
        g_setup_request = false;
    }
    ImGui::SetNextWindowSizeConstraints(
        ImVec2(0, 0), ImVec2(std::max(200.0f, width - 32 * scale), std::max(160.0f, height - 32 * scale)));
    if (ImGui::BeginPopupModal("Update / Repair", nullptr, ImGuiWindowFlags_AlwaysAutoResize))
    {
        ImGui::PushTextWrapPos(std::min(ImGui::GetFontSize() * 34, std::max(120.0f, width - 100 * scale)));
        ImGui::TextWrapped("Open Def Jam Setup to choose a release, update or repair. The launcher will "
                           "close. No installation starts until you choose it in the wizard.");
        ImGui::TextWrapped("Setup: %s",
                           pcui::setup_path().empty() ? "not selected" : pcui::setup_path().c_str());
        if (ImGui::Button("Choose Setup..."))
            pcui::setup_choose();
        if (width > 650 * scale)
            ImGui::SameLine();
        if (ImGui::Button("Download Setup"))
            pcui::open_path("https://github.com/vyanhursky/DefJamFFNY-recomp/releases/latest");
        ImGui::BeginDisabled(!pcui::setup_ready());
        if (ImGui::Button("Open Setup"))
        {
            result.setup = true;
            result.leave = true;
            ImGui::CloseCurrentPopup();
        }
        ui_target("SetupOpen");
        ImGui::EndDisabled();
        if (ImGui::Button("Cancel"))
            ImGui::CloseCurrentPopup();
        ImGui::PopTextWrapPos();
        ImGui::EndPopup();
    }
#endif
    ImGui::End();
    return result;
}

#if !defined(DEFJAM_APP)
// ---- the overlay ----------------------------------------------------------------------------------------------------

#if !defined(_WIN32)
extern "C" void host_posix_overlay_changed(int open);      // src/host_posix.c
#endif

namespace {

std::atomic<bool> g_open(false);
std::atomic<bool> g_toggle(false);
bool g_just_opened = false;
bool g_ready = false;               // the context and backends exist (under the lock)
#if defined(_WIN32)
HWND g_window = nullptr;
ID3D11Device *g_device = nullptr;
#else
UiWindow g_window = nullptr;        // unused: the overlay is drawn in the picture's own window
#endif
int g_overlay_vk = VK_F1;

struct Chord { int src[3]; int n; UiTick since; bool fired; };
std::vector<Chord> g_chords;        // read and written on the drawing thread, and by apply_settings under the lock
std::vector<Chord> g_mark_chords;   // [debug] mark_pad: the recorder's mark, from a pad
std::vector<Chord> g_song_chords[2]; // [songs] skip_pad, restart_pad (src/patches/song_cursor.c)
int g_song_vk[2] = {VK_F8, VK_F7};  // [songs] skip_key, restart_key (0: none)

void parse_chord_list(const std::string &text, std::vector<Chord> &chords)
{
    chords.clear();
    size_t pos = 0;
    while (pos <= text.size()) {
        size_t comma = text.find(',', pos);
        std::string alt = text.substr(pos, comma == std::string::npos ? std::string::npos : comma - pos);
        pos = comma == std::string::npos ? text.size() + 1 : comma + 1;
        Chord c = {};
        size_t p = 0;
        while (p <= alt.size() && c.n < 3) {
            size_t plus = alt.find('+', p);
            std::string name = alt.substr(p, plus == std::string::npos ? std::string::npos : plus - p);
            p = plus == std::string::npos ? alt.size() + 1 : plus + 1;
            size_t a = name.find_first_not_of(" \t"), b = name.find_last_not_of(" \t");
            if (a == std::string::npos) continue;
            int src = xbox_InputMap_SourceFromName(name.substr(a, b - a + 1).c_str());
            if (src > INPUT_SRC_NONE) c.src[c.n++] = src;
        }
        if (c.n) chords.push_back(c);
    }
}

void parse_chords()
{
    parse_chord_list(get_text("ui", "overlay_pad"), g_chords);
    parse_chord_list(get_text("debug", "mark_pad"), g_mark_chords);
    parse_chord_list(get_text("songs", "skip_pad"), g_song_chords[0]);
    parse_chord_list(get_text("songs", "restart_pad"), g_song_chords[1]);
}

// A chord of `chords` was just completed, on any pad: one button at once, two or three held half a second.
bool chords_pressed(std::vector<Chord> &chords)
{
    InputRaw all;
    memset(&all, 0, sizeof(all));
    for (int slot = 0; slot < 4; slot++) {
        InputRaw raw;
        if (!xbox_HostInputRawPad(slot, &raw)) continue;
        for (int s = 0; s < INPUT_SRC_COUNT; s++)
            if (raw.src[s] > all.src[s]) all.src[s] = raw.src[s];
    }
    UiTick now = ui_ticks();
    bool fire = false;
    for (Chord &c : chords) {
        bool held = true;
        for (int i = 0; i < c.n; i++) held = held && all.src[c.src[i]] >= 16384;
        if (!held) { c.since = 0; c.fired = false; continue; }
        if (!c.since) c.since = now;
        if (!c.fired && now - c.since >= (c.n > 1 ? 500u : 0u)) { c.fired = true; fire = true; }
    }
    return fire;
}

// Pad buttons that open and close the overlay, from any pad.
bool pad_toggle_pressed() { return chords_pressed(g_chords); }

// The recorder's mark from a pad; checked once a frame wherever the overlay chord is.
void pad_mark_poll()
{
    if (recorder_on() && !g_mark_chords.empty() && !ui_capturing() && chords_pressed(g_mark_chords))
        recorder_mark("pad");
}

// [songs] skip_pad / restart_pad: a chord acts at once, when its last button goes down, on any pad;
// not while the left stick is in as well (L3+R3 is the overlay's chord, unless the chord names it).
void song_pad_poll()
{
    InputRaw all;
    memset(&all, 0, sizeof(all));
    for (int slot = 0; slot < 4; slot++) {
        InputRaw raw;
        if (!xbox_HostInputRawPad(slot, &raw)) continue;
        for (int s = 0; s < INPUT_SRC_COUNT; s++)
            if (raw.src[s] > all.src[s]) all.src[s] = raw.src[s];
    }
    for (int what = 0; what < 2; what++)
        for (Chord &c : g_song_chords[what]) {
            bool held = true, names_l3 = false;
            for (int i = 0; i < c.n; i++) {
                held = held && all.src[c.src[i]] >= 16384;
                names_l3 = names_l3 || c.src[i] == INPUT_SRC_LEFT_STICK_CLICK;
            }
            if (!names_l3 && all.src[INPUT_SRC_LEFT_STICK_CLICK] >= 16384) held = false;
            if (held && !c.fired) song_cursor_request(what == 0 ? SONG_REQUEST_SKIP : SONG_REQUEST_RESTART, "pad");
            c.fired = held;
        }
}

// [songs] skip_key / restart_key: which request a key-down is, if any.
int song_key_request(int vk)
{
    if (photo_mode_active()) return 0;
    if (vk <= 0 || vk == g_overlay_vk) return 0;
    if (vk == g_song_vk[0]) return SONG_REQUEST_SKIP;
    if (vk == g_song_vk[1]) return SONG_REQUEST_RESTART;
    return 0;
}

void set_open(bool open)
{
    if (open && photo_mode_active()) return;
    if (g_open.load() == open) return;
    g_open = open;
    g_just_opened = open;
    bool any=open||g_story_input.load();
    xbox_HostInputSetUiActive(any ? 1 : 0);
#if !defined(_WIN32)
    host_posix_overlay_changed(any ? 1 : 0);       // the pointer shows, and typing is delivered
#endif
    fprintf(stderr, "[UI] overlay %s\n", open ? "opened" : "closed");
    fflush(stderr);
    recorder_event("overlay", open ? "\"open\":true" : "\"open\":false");
}

static void story_input_changed(bool active)
{
    if(g_story_input.exchange(active)==active)return;
    bool any=active||g_open.load();
    xbox_HostInputSetUiActive(any?1:0);
#if !defined(_WIN32)
    host_posix_overlay_changed(any?1:0);
#endif
}

} // namespace

static std::string story_result_names;
static unsigned story_result_count;

extern "C" void pc_ui_story_opponents(const char *names, unsigned count)
{
    ui_lock();
    story_result_names = names ? names : "";
    story_result_count = count;
    ui_unlock();
}

static void draw_story_opponents()
{
    ImGuiIO &io = ImGui::GetIO();
    ImDrawList *draw = ImGui::GetBackgroundDrawList();
    ImFont *font = ImGui::GetFont();
    const float size = ImGui::GetFontSize();
    const float pad = size * 0.65f;
    const float wrap = io.DisplaySize.x * 0.22f - 2 * pad;
    const float label_font = size * 0.85f;
    const float gap = size * 0.2f;
    const char *label = story_result_count == 1 ? "Opponent" : "Opponents";
    ImVec2 label_size = font->CalcTextSizeA(label_font, FLT_MAX, 0, label);
    ImVec2 names_size = font->CalcTextSizeA(size, FLT_MAX, wrap, story_result_names.c_str());
    const float width = std::max(label_size.x, names_size.x) + 2 * pad;
    const float height = label_size.y + gap + names_size.y + 2 * pad;
    // The native player scorecard occupies the center of the screen.
    const ImVec2 origin(io.DisplaySize.x * 0.75f, io.DisplaySize.y * 0.36f);
    const ImVec2 bottom(origin.x + width, origin.y + height);
    draw->AddRectFilled(origin, bottom, IM_COL32(23, 19, 14, 235), size * 0.16f);
    draw->AddRect(origin, bottom, IM_COL32(202, 166, 103, 215), size * 0.16f);
    draw->AddText(font, label_font, ImVec2(origin.x + pad, origin.y + pad),
                  IM_COL32(240, 200, 127, 255), label);
    draw->AddText(font, size, ImVec2(origin.x + pad, origin.y + pad + label_size.y + gap),
                  IM_COL32(253, 244, 222, 255), story_result_names.c_str(), nullptr, wrap);
}

static void draw_speech_subtitle(const char *sub_text)
{
    if (!sub_text || !*sub_text)
        return;
    ImGuiIO &io = ImGui::GetIO();
    ImDrawList *bg = ImGui::GetBackgroundDrawList();
    ImFont *font = ImGui::GetFont();

    // Subtitle size option: 0 = normal (1.0x), 1 = large (1.30x), 2 = extra large (1.65x)
    int size_choice = recomp_settings_get("language", "subtitle_size", 0);
    float size_mult = 1.0f;
    if (size_choice == 1) size_mult = 1.30f;
    else if (size_choice == 2) size_mult = 1.65f;

    float font_size = ImGui::GetFontSize() * 1.35f * size_mult;
    float wrap_w = io.DisplaySize.x * 0.86f;
    ImVec2 sz = font->CalcTextSizeA(font_size, FLT_MAX, wrap_w, sub_text);
    float tx_x = (io.DisplaySize.x - sz.x) * 0.5f;
    float tx_y = io.DisplaySize.y * 0.86f - sz.y;
    if (tx_y < 16.0f) tx_y = 16.0f;

    // Cutscene-style "loose letters": strong solid black outline in 8 directions, no container box
    const float o = (font_size >= 32.0f) ? 2.5f : (font_size >= 24.0f) ? 2.0f : 1.5f;
    const ImU32 outline_col = IM_COL32(0, 0, 0, 255);
    const ImVec2 offsets[] = {
        {-o, -o}, { 0, -o}, { o, -o},
        {-o,  0},           { o,  0},
        {-o,  o}, { 0,  o}, { o,  o},
    };
    for (const auto &d : offsets) {
        bg->AddText(font, font_size, ImVec2(tx_x + d.x, tx_y + d.y), outline_col, sub_text, nullptr, wrap_w);
    }
    // Main text: crisp pure white
    bg->AddText(font, font_size, ImVec2(tx_x, tx_y), IM_COL32(255, 255, 255, 255), sub_text, nullptr, wrap_w);
}

#if defined(_WIN32)
extern "C" void pc_ui_set_window(HWND window) { g_window = window; }
#endif

extern "C" int pc_ui_overlay_open(void) { return g_open.load() || g_story_input.load() ? 1 : 0; }

extern "C" void pc_ui_apply_settings(void)
{
    ui_lock();
    std::string key = get_text("ui", "overlay_key");
    int vk = xbox_InputMap_KeyFromName(key.c_str());
    g_overlay_vk = vk > 0 ? vk : VK_F1;
    std::string song_keys[2] = {get_text("songs", "skip_key"), get_text("songs", "restart_key")};
    for (int i = 0; i < 2; i++)
        g_song_vk[i] = song_keys[i].empty() ? 0 : xbox_InputMap_KeyFromName(song_keys[i].c_str());
    parse_chords();
    if (g_ready) ui_apply_scale(g_window);
    ui_unlock();
}

#if defined(_WIN32)
extern "C" int pc_ui_window_message(HWND window, UINT msg, WPARAM wp, LPARAM lp)
{
    if ((msg == WM_KEYDOWN || msg == WM_SYSKEYDOWN) && !(lp & (1 << 30)) && !g_open.load()) {
        int request = song_key_request((int)wp);
        if (request) {
            ui_lock();
            bool capturing = ui_capturing();
            ui_unlock();
            if (!capturing) {
                song_cursor_request(request, "key");
                return 1;
            }
        }
    }
    if ((msg == WM_KEYDOWN || msg == WM_SYSKEYDOWN) && !(lp & (1 << 30)) && recorder_mark_vk() &&
        (int)wp == recorder_mark_vk() && (int)wp != g_overlay_vk) {
        ui_lock();
        bool capturing = ui_capturing();
        ui_unlock();
        if (!capturing) {
            recorder_mark("key");
            return 1;
        }
    }
    if ((msg == WM_KEYDOWN || msg == WM_SYSKEYDOWN) && !(lp & (1 << 30)) && (int)wp == g_overlay_vk) {
        ui_lock();
        bool capturing = ui_capturing();
        ui_unlock();
        if (!capturing) {
            g_toggle = true;
            return 1;
        }
    }
    if (!g_open.load() && !g_story_input.load()) return 0;
    ui_lock();
    int handled = 0;
    if (g_ready) {
        if (ui_capture_message(window, msg, wp, lp)) handled = 1;
        else {
            ImGui_ImplWin32_WndProcHandler(window,msg,wp,lp);
            if(g_story_input.load()&&((msg>=WM_KEYFIRST&&msg<=WM_KEYLAST)||(msg>=WM_MOUSEFIRST&&msg<=WM_MOUSELAST)))handled=1;
        }
    }
    ui_unlock();
    return handled;
}

extern "C" void pc_ui_overlay(void *device, void *context, void *window_rtv, unsigned width, unsigned height, void *)
{
    static bool configured;
    if (!configured) {
        configured = true;
        pc_ui_apply_settings();
    }
    ui_lock();
    bool toggled = g_toggle.exchange(false);
    pad_mark_poll();
    if (!ui_capturing() && !g_open.load() && !photo_mode_active()) song_pad_poll();
    if (!ui_capturing() && !g_chords.empty() && pad_toggle_pressed()) toggled = true;
    if (toggled) set_open(!g_open.load());
    bool story_preview = story_preview_active();
    bool transition = story_transition_active();
    bool open = g_open.load();
    char sub_text[256] = "";
    bool has_sub = !photo_mode_active() && pc_speech_subs_current(sub_text, sizeof(sub_text)) != 0;
    const bool has_story_result = !open && !story_result_names.empty();
    if (!story_preview && !story_media_live() && !transition && !open && !has_sub && !has_story_result && !photo_mode_active()) { ui_unlock(); return; }

    ID3D11Device *dev = (ID3D11Device *)device;
    ID3D11DeviceContext *ctx = (ID3D11DeviceContext *)context;
    if (!g_ready) {
        if (!g_window) { ui_unlock(); return; }
        ui_context_begin(g_window);
        ImGui_ImplWin32_Init(g_window);
        ImGui_ImplDX11_Init(dev, ctx);
        g_device = dev;
        g_ready = true;
        fprintf(stderr, "[UI] overlay ready (Dear ImGui %s)\n", IMGUI_VERSION);
        fflush(stderr);
    }

    {
        float h = height / 960.0f;
        g_extra_scale = h < 1.0f ? 1.0f : h > 2.4f ? 2.4f : h;
    }
    ui_apply_scale(g_window);
    if (open || story_preview) ui_feed_gamepad();
    story_picture_sync(story_preview);story_typeface_sync(story_preview);story_scene_sync(story_preview);
    story_audio_sync(story_preview,story_preview&&!g_open.load());
    story_scene_pause(story_preview&&!g_open.load());
    story_preview_test_input(story_preview&&!g_open.load());
    ImGui_ImplDX11_NewFrame();
    ImGui_ImplWin32_NewFrame();
    ImGui::NewFrame();

    photo_mode_ui();
    if (has_sub)
        draw_speech_subtitle(sub_text);
    if (has_story_result)
        draw_story_opponents();

    bool close_request = false;
    if (transition && !g_open.load()) story_transition_draw();
    if (story_preview && !g_open.load()) story_preview_draw();
    if (g_open.load()) {
        // Dim the game and put the settings in a panel in the middle.
        ImGuiIO &io = ImGui::GetIO();
        if (g_just_opened) {
            g_just_opened = false;
            ImGui::SetNextWindowFocus();
        }
        ImDrawList *bg = ImGui::GetBackgroundDrawList();
        bg->AddRectFilled(ImVec2(0, 0), io.DisplaySize, IM_COL32(0, 0, 0, 150));
        float pw = io.DisplaySize.x * 0.82f, ph = io.DisplaySize.y * 0.86f;
        if (pw < 560) pw = io.DisplaySize.x;
        if (ph < 420) ph = io.DisplaySize.y;
        {
            ImGui::SetNextWindowBgAlpha(0.96f);
            UiResult r = ui_draw(UI_OVERLAY, (io.DisplaySize.x - pw) / 2, (io.DisplaySize.y - ph) / 2, pw, ph);
            close_request = r.leave;
        }
        // Escape or the pad's cancel button closes the overlay, unless a popup or a capture is open.
        if (!ui_capturing() && !ImGui::IsPopupOpen(nullptr, ImGuiPopupFlags_AnyPopupId | ImGuiPopupFlags_AnyPopupLevel) &&
            (ImGui::IsKeyPressed(ImGuiKey_Escape, false) || ImGui::IsKeyPressed(ImGuiKey_GamepadFaceRight, false)))
            close_request = true;
    }

    ImGui::Render();
    ID3D11RenderTargetView *old_rtv = nullptr;
    ID3D11DepthStencilView *old_dsv = nullptr;
    ctx->OMGetRenderTargets(1, &old_rtv, &old_dsv);
    ID3D11RenderTargetView *rtv = (ID3D11RenderTargetView *)window_rtv;
    ctx->OMSetRenderTargets(1, &rtv, nullptr);
    ImGui_ImplDX11_RenderDrawData(ImGui::GetDrawData());
    ctx->OMSetRenderTargets(1, &old_rtv, old_dsv);       // the title's own target, as it was
    if (old_rtv) old_rtv->Release();
    if (old_dsv) old_dsv->Release();
    (void)width;
    if (close_request) set_open(false);
    ui_unlock();
}
#endif
#endif  // !DEFJAM_APP

#if !defined(PCUI_WIN32)
// ---- an SDL window (off Windows, and the app): SDL events, and the overlay through the Vulkan present --------------------------------------------

static ImGuiKey imgui_key(SDL_Scancode sc)
{
    if (sc >= SDL_SCANCODE_A && sc <= SDL_SCANCODE_Z) return (ImGuiKey)(ImGuiKey_A + (sc - SDL_SCANCODE_A));
    if (sc >= SDL_SCANCODE_1 && sc <= SDL_SCANCODE_9) return (ImGuiKey)(ImGuiKey_1 + (sc - SDL_SCANCODE_1));
    if (sc >= SDL_SCANCODE_F1 && sc <= SDL_SCANCODE_F12) return (ImGuiKey)(ImGuiKey_F1 + (sc - SDL_SCANCODE_F1));
    switch (sc) {
    case SDL_SCANCODE_0: return ImGuiKey_0;
    case SDL_SCANCODE_TAB: return ImGuiKey_Tab;
    case SDL_SCANCODE_LEFT: return ImGuiKey_LeftArrow;
    case SDL_SCANCODE_RIGHT: return ImGuiKey_RightArrow;
    case SDL_SCANCODE_UP: return ImGuiKey_UpArrow;
    case SDL_SCANCODE_DOWN: return ImGuiKey_DownArrow;
    case SDL_SCANCODE_PAGEUP: return ImGuiKey_PageUp;
    case SDL_SCANCODE_PAGEDOWN: return ImGuiKey_PageDown;
    case SDL_SCANCODE_HOME: return ImGuiKey_Home;
    case SDL_SCANCODE_END: return ImGuiKey_End;
    case SDL_SCANCODE_INSERT: return ImGuiKey_Insert;
    case SDL_SCANCODE_DELETE: return ImGuiKey_Delete;
    case SDL_SCANCODE_BACKSPACE: return ImGuiKey_Backspace;
    case SDL_SCANCODE_SPACE: return ImGuiKey_Space;
    case SDL_SCANCODE_RETURN: return ImGuiKey_Enter;
    case SDL_SCANCODE_ESCAPE: return ImGuiKey_Escape;
    case SDL_SCANCODE_KP_ENTER: return ImGuiKey_KeypadEnter;
    case SDL_SCANCODE_MINUS: return ImGuiKey_Minus;
    case SDL_SCANCODE_EQUALS: return ImGuiKey_Equal;
    case SDL_SCANCODE_PERIOD: return ImGuiKey_Period;
    case SDL_SCANCODE_COMMA: return ImGuiKey_Comma;
    case SDL_SCANCODE_SLASH: return ImGuiKey_Slash;
    case SDL_SCANCODE_LSHIFT: return ImGuiKey_LeftShift;
    case SDL_SCANCODE_RSHIFT: return ImGuiKey_RightShift;
    case SDL_SCANCODE_LCTRL: return ImGuiKey_LeftCtrl;
    case SDL_SCANCODE_RCTRL: return ImGuiKey_RightCtrl;
    case SDL_SCANCODE_LALT: return ImGuiKey_LeftAlt;
    case SDL_SCANCODE_RALT: return ImGuiKey_RightAlt;
    case SDL_SCANCODE_LGUI: return ImGuiKey_LeftSuper;
    case SDL_SCANCODE_RGUI: return ImGuiKey_RightSuper;
    default: return ImGuiKey_None;
    }
}

static float g_extra_scale_set = 1.0f;
static unsigned long long g_last_frame_ns;

void ui_set_extra_scale(float scale) { g_extra_scale = scale; (void)g_extra_scale_set; }

bool ui_sdl_event(const SDL_Event *e, float scale_x, float scale_y)
{
    ImGuiIO &io = ImGui::GetIO();
    switch (e->type) {
    case SDL_EVENT_MOUSE_MOTION:
        io.AddMousePosEvent(e->motion.x * scale_x, e->motion.y * scale_y);
        return true;
    case SDL_EVENT_MOUSE_BUTTON_DOWN:
    case SDL_EVENT_MOUSE_BUTTON_UP: {
        int b = e->button.button == SDL_BUTTON_LEFT ? 0 : e->button.button == SDL_BUTTON_RIGHT ? 1 :
                e->button.button == SDL_BUTTON_MIDDLE ? 2 : -1;
        io.AddMousePosEvent(e->button.x * scale_x, e->button.y * scale_y);
        if (b >= 0) io.AddMouseButtonEvent(b, e->type == SDL_EVENT_MOUSE_BUTTON_DOWN);
        return true;
    }
    case SDL_EVENT_MOUSE_WHEEL:
        io.AddMouseWheelEvent(e->wheel.x, e->wheel.y);
        return true;
    case SDL_EVENT_WINDOW_MOUSE_LEAVE:
        io.AddMousePosEvent(-FLT_MAX, -FLT_MAX);
        return true;
    case SDL_EVENT_TEXT_INPUT:
        io.AddInputCharactersUTF8(e->text.text);
        return true;
    case SDL_EVENT_KEY_DOWN:
    case SDL_EVENT_KEY_UP: {
        SDL_Keymod mod = e->key.mod;
        io.AddKeyEvent(ImGuiMod_Ctrl, (mod & SDL_KMOD_CTRL) != 0);
        io.AddKeyEvent(ImGuiMod_Shift, (mod & SDL_KMOD_SHIFT) != 0);
        io.AddKeyEvent(ImGuiMod_Alt, (mod & SDL_KMOD_ALT) != 0);
        io.AddKeyEvent(ImGuiMod_Super, (mod & SDL_KMOD_GUI) != 0);
        ImGuiKey k = imgui_key(e->key.scancode);
        if (k != ImGuiKey_None) io.AddKeyEvent(k, e->type == SDL_EVENT_KEY_DOWN);
        return true;
    }
    default:
        return false;
    }
}

void ui_sdl_frame(float width, float height, float framebuffer_scale)
{
    ImGuiIO &io = ImGui::GetIO();
    unsigned long long now = SDL_GetTicksNS();
    io.DisplaySize = ImVec2(width, height);
    io.DisplayFramebufferScale = ImVec2(framebuffer_scale, framebuffer_scale);
    io.DeltaTime = g_last_frame_ns ? (float)((now - g_last_frame_ns) / 1e9) : 1.0f / 60.0f;
    if (io.DeltaTime < 0.0001f) io.DeltaTime = 0.0001f;
    if (io.DeltaTime > 0.25f) io.DeltaTime = 0.25f;
    g_last_frame_ns = now;
}

#if !defined(DEFJAM_APP)
// ---- the overlay, drawn by the toolkit's Vulkan present --------------------------------------------------------------

#include "d3d8_vk.h"

namespace {

uint32_t g_vk_generation;
std::atomic<unsigned> g_frame_w(0), g_frame_h(0);       // what the overlay was last drawn into, in pixels

// Asked once a frame whether to draw: this is where the hotkey and the pad chord are looked for.
int overlay_active(void *)
{
    static bool configured;
    if (!configured) {
        configured = true;
        pc_ui_apply_settings();
    }
    ui_lock();
    bool toggled = g_toggle.exchange(false);
    pad_mark_poll();
    if (!ui_capturing() && !g_open.load() && !photo_mode_active()) song_pad_poll();
    if (!ui_capturing() && !g_chords.empty() && pad_toggle_pressed()) toggled = true;
    if (toggled) set_open(!g_open.load());
    bool open = g_open.load() || story_preview_active() || story_media_live() || story_transition_active();
    char sub_text[256] = "";
    bool has_sub = !photo_mode_active() && pc_speech_subs_current(sub_text, sizeof(sub_text)) != 0;
    const bool has_story_result = !open && !story_result_names.empty();
    ui_unlock();
    return (open || has_sub || has_story_result || photo_mode_active()) ? 1 : 0;
}

void overlay_init_backend(const D3D8VkOverlayFrame *f)
{
    ImGui_ImplVulkan_InitInfo info = {};
    info.ApiVersion = VK_API_VERSION_1_1;
    info.Instance = (VkInstance)f->instance;
    info.PhysicalDevice = (VkPhysicalDevice)f->physical_device;
    info.Device = (VkDevice)f->device;
    info.QueueFamily = f->queue_family;
    info.Queue = (VkQueue)f->queue;
    // A converted narration owns at most64 textures beside the font atlases.
    info.DescriptorPoolSize = 128;
    info.MinImageCount = 2;
    info.ImageCount = f->image_count < 2 ? 2 : f->image_count;
    info.PipelineInfoMain.RenderPass = (VkRenderPass)f->render_pass;
    ImGui_ImplVulkan_Init(&info);
    g_vk_generation = f->generation;
}

void overlay_draw(const D3D8VkOverlayFrame *f, void *)
{
    ui_lock();
    bool story_preview = story_preview_active();
    bool transition = story_transition_active();
    bool open = g_open.load();
    char sub_text[256] = "";
    bool has_sub = !photo_mode_active() && pc_speech_subs_current(sub_text, sizeof(sub_text)) != 0;
    const bool has_story_result = !open && !story_result_names.empty();
    if (!story_preview && !story_media_live() && !transition && !open && !has_sub && !has_story_result && !photo_mode_active()) { ui_unlock(); return; }
    if (g_ready && f->generation != g_vk_generation) {
        // The window's image has another format: the pipelines were built for the old pass.
        story_picture_retire();story_typeface_retire();story_scene_retire();
        ImGui_ImplVulkan_Shutdown();
        overlay_init_backend(f);
    }
    if (!g_ready) {
        ui_context_begin(nullptr);
        g_last_frame_ns = 0;
        overlay_init_backend(f);
        g_ready = true;
        fprintf(stderr, "[UI] overlay ready (Dear ImGui %s, Vulkan)\n", IMGUI_VERSION);
        fflush(stderr);
    }

    g_frame_w = f->width;
    g_frame_h = f->height;
    {
        float h = f->height / 960.0f;
        ui_set_extra_scale(h < 1.0f ? 1.0f : h > 2.4f ? 2.4f : h);
    }
    ui_apply_scale(nullptr);
    if (open || story_preview) ui_feed_gamepad();
    story_picture_sync(story_preview);story_typeface_sync(story_preview);story_scene_sync(story_preview);
    story_audio_sync(story_preview,story_preview&&!g_open.load());
    story_scene_pause(story_preview&&!g_open.load());
    story_preview_test_input(story_preview&&!g_open.load());
    ImGui_ImplVulkan_NewFrame();
    ui_sdl_frame((float)f->width, (float)f->height, 1.0f);
    ImGui::NewFrame();

    photo_mode_ui();
    if (has_sub)
        draw_speech_subtitle(sub_text);
    if (has_story_result)
        draw_story_opponents();

    bool close_request = false;
    if (transition && !g_open.load()) story_transition_draw();
    if (story_preview && !g_open.load()) story_preview_draw();
    if (g_open.load()) {
        // Dim the game and put the settings in a panel in the middle (as the Direct3D overlay does).
        ImGuiIO &io = ImGui::GetIO();
        if (g_just_opened) {
            g_just_opened = false;
            ImGui::SetNextWindowFocus();
        }
        ImDrawList *bg = ImGui::GetBackgroundDrawList();
        bg->AddRectFilled(ImVec2(0, 0), io.DisplaySize, IM_COL32(0, 0, 0, 150));
        float pw = io.DisplaySize.x * 0.82f, ph = io.DisplaySize.y * 0.86f;
        if (pw < 560) pw = io.DisplaySize.x;
        if (ph < 420) ph = io.DisplaySize.y;
        {
            ImGui::SetNextWindowBgAlpha(0.96f);
            UiResult r = ui_draw(UI_OVERLAY, (io.DisplaySize.x - pw) / 2, (io.DisplaySize.y - ph) / 2, pw, ph);
            close_request = r.leave;
        }
        // Escape or the pad's cancel button closes the overlay, unless a popup or a capture is open.
        if (!ui_capturing() && !ImGui::IsPopupOpen(nullptr, ImGuiPopupFlags_AnyPopupId | ImGuiPopupFlags_AnyPopupLevel) &&
            (ImGui::IsKeyPressed(ImGuiKey_Escape, false) || ImGui::IsKeyPressed(ImGuiKey_GamepadFaceRight, false)))
            close_request = true;
    }

    ImGui::Render();
    ImGui_ImplVulkan_RenderDrawData(ImGui::GetDrawData(), (VkCommandBuffer)f->command_buffer);
    if (close_request) set_open(false);
    ui_unlock();
}

} // namespace

// Offer an SDL event to the overlay, on the thread that reads the window's events. Returns non-zero
// when the overlay used it (its key, a key being captured for a binding) and it should go no further.
extern "C" int pc_ui_sdl_event(const void *event, float window_width, float window_height)
{
    const SDL_Event *e = (const SDL_Event *)event;
    if (e->type == SDL_EVENT_KEY_DOWN && !e->key.repeat && !g_open.load()) {
        int request = song_key_request(host_posix_vk_from_scancode(e->key.scancode));
        if (request) {
            ui_lock();
            bool capturing = ui_capturing();
            ui_unlock();
            if (!capturing) {
                song_cursor_request(request, "key");
                return 1;
            }
        }
    }
    if (e->type == SDL_EVENT_KEY_DOWN && !e->key.repeat && recorder_mark_vk() &&
        host_posix_vk_from_scancode(e->key.scancode) == recorder_mark_vk() &&
        host_posix_vk_from_scancode(e->key.scancode) != g_overlay_vk) {
        ui_lock();
        bool capturing = ui_capturing();
        ui_unlock();
        if (!capturing) {
            recorder_mark("key");
            return 1;
        }
    }
    if (e->type == SDL_EVENT_KEY_DOWN && !e->key.repeat &&
        host_posix_vk_from_scancode(e->key.scancode) == g_overlay_vk) {
        ui_lock();
        bool capturing = ui_capturing();
        ui_unlock();
        if (!capturing) {
            g_toggle = true;
            return 1;
        }
    }
    if (!g_open.load() && !g_story_input.load()) return 0;
    ui_lock();
    int handled = 0;
    if (g_ready) {
        if (ui_capture_sdl_event(e)) {
            handled = 1;
        } else {
            // The pointer is in the window's points; the overlay is drawn in the pixels of the
            // image it was last drawn into, which need not be the window's own pixel size.
            float fw = (float)g_frame_w.load(), fh = (float)g_frame_h.load();
            float sx = window_width > 0 && fw > 0 ? fw / window_width : 1.0f;
            float sy = window_height > 0 && fh > 0 ? fh / window_height : 1.0f;
            bool used=ui_sdl_event(e,sx,sy);
            if(g_story_input.load()&&used)handled=1;
        }
    }
    ui_unlock();
    return handled;
}

// Hand the overlay to the Vulkan present step. Call before the graphics device is made.
extern "C" void pc_ui_register_overlay(void)
{
    D3D8VkOverlay overlay = { overlay_active, overlay_draw, nullptr };
    d3d8_vk_set_overlay(&overlay);
}
#endif  // !DEFJAM_APP
#endif
