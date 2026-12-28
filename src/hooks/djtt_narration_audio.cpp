#include "djtt_native_session_owner.h"
#define _CRT_SECURE_NO_WARNINGS
// Optional research narration. One host worker owns its independent44100Hz stream.
// It never touches guest memory, the emulated APU queue or its timing/pacer.
#include "djtt_narration_audio.h"
#include "djtt_narration_pcm.h"
#include <algorithm>
#include <atomic>
#include <cmath>
#include <condition_variable>
#include <chrono>
#include <exception>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <string>
#include <thread>
#if defined(_WIN32)
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <objbase.h>
#include <xaudio2.h>
#else
#include <SDL3/SDL.h>
#endif
#ifdef DJTT_AUDIO_TESTING
extern "C" void djtt_narration_audio_test_before_open(void);
#endif
namespace {
std::atomic<bool> enabled{false};
std::atomic<float> speech{.85f};std::atomic<int> inhibited{0};
struct Device {
#if defined(_WIN32)
    HMODULE library=nullptr;IXAudio2 *engine=nullptr;IXAudio2MasteringVoice *master=nullptr;IXAudio2SourceVoice *voice=nullptr;
    bool com=false;
    const char *driver() { return "XAudio2"; }
    bool open(DjttNarrationPcm &pcm) {
        HRESULT h=CoInitializeEx(nullptr,COINIT_MULTITHREADED);com=SUCCEEDED(h);if(!com)return false;
        library=LoadLibraryExW(L"xaudio2_9.dll",nullptr,LOAD_LIBRARY_SEARCH_SYSTEM32);if(!library)return false;
        using Create=HRESULT(WINAPI *)(IXAudio2 **,UINT32,XAUDIO2_PROCESSOR);
        auto create=reinterpret_cast<Create>(GetProcAddress(library,"XAudio2Create"));
        if(!create||FAILED(create(&engine,0,XAUDIO2_DEFAULT_PROCESSOR))||FAILED(engine->CreateMasteringVoice(&master)))return false;
        WAVEFORMATEX format{};format.wFormatTag=WAVE_FORMAT_PCM;format.nChannels=2;format.nSamplesPerSec=44100;
        format.wBitsPerSample=16;format.nBlockAlign=4;format.nAvgBytesPerSec=44100*4;
        if(FAILED(engine->CreateSourceVoice(&voice,&format)))return false;
        XAUDIO2_BUFFER buffer{};buffer.Flags=XAUDIO2_END_OF_STREAM;buffer.AudioBytes=(UINT32)pcm.samples.size();buffer.pAudioData=pcm.samples.data();
        return SUCCEEDED(voice->SubmitSourceBuffer(&buffer));
    }
    bool gain(float v) { return voice&&SUCCEEDED(voice->SetVolume(v)); }
    bool play() { return voice&&SUCCEEDED(voice->Start()); }
    bool pause() { return voice&&SUCCEEDED(voice->Stop()); }
    void close() {
        if(voice) { voice->DestroyVoice();voice=nullptr; }
        if(master) { master->DestroyVoice();master=nullptr; }
        if(engine) { engine->Release();engine=nullptr; }
        if(library) { FreeLibrary(library);library=nullptr; }
        if(com) { CoUninitialize();com=false; }
    }
#else
    SDL_AudioStream *stream=nullptr;
    const char *driver() { auto *p=SDL_GetCurrentAudioDriver();return p?p:"unknown"; }
    bool open(DjttNarrationPcm &pcm) {
        SDL_AudioSpec spec{};spec.freq=44100;spec.channels=2;spec.format=SDL_AUDIO_S16LE;
        stream=SDL_OpenAudioDeviceStream(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK,&spec,nullptr,nullptr);
        return stream&&SDL_PutAudioStreamData(stream,pcm.samples.data(),(int)pcm.samples.size())&&SDL_FlushAudioStream(stream);
    }
    bool gain(float v) { return stream&&SDL_SetAudioStreamGain(stream,v); }
    bool play() { return stream&&SDL_ResumeAudioStreamDevice(stream); }
    bool pause() { return stream&&SDL_PauseAudioStreamDevice(stream); }
    void close() { if(stream) { SDL_DestroyAudioStream(stream);stream=nullptr; } }
#endif
    ~Device() { close(); }
};
struct Command { std::string card,token,expected;int state=3;float gain=0; };
struct Owner {
    std::mutex lock;std::condition_variable changed,applied;std::thread thread;
    Command desired;unsigned revision=0,applied_revision=0;bool quit=false;std::string playing_token,paused_token,clock_token;
    bool clock_running=false;double active_ms=0;std::chrono::steady_clock::time_point clock_start;
#if !defined(_WIN32)
    bool sdl=false;
#endif
    void loop() {
        Device device;DjttNarrationPcm pcm;std::string token,bound;
        bool opened=false,started=false,paused=true,ended=false,failed=false;float last_gain=-1;unsigned observed=0;
        auto retire=[&]() {
            { std::lock_guard<std::mutex> l(lock);
              if(clock_running)active_ms+=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-clock_start).count();
              clock_running=false;playing_token.clear();paused_token.clear(); }
            device.close();
            if(opened) { std::fprintf(stderr,"[DJTT-NARRATION-VOICE] token=%s action=stop alive=0; host stream retired\n",token.c_str());std::fflush(stderr); }
            opened=false;pcm=DjttNarrationPcm{};
        };
        auto refuse=[&]() {
            retire();failed=true;
            std::fprintf(stderr,"[DJTT-NARRATION-VOICE] token=%s action=refused alive=0; source hash or host audio refused\n",token.c_str());std::fflush(stderr);
        };
        for(;;) {
            Command next;bool stop;
            { std::unique_lock<std::mutex> l(lock);changed.wait(l,[&]{return quit||revision!=observed;});
              observed=revision;next=desired;stop=quit; }
            if(stop)break;
            if(next.token!=token) {
                retire();token=next.token;bound=next.expected;started=false;paused=true;ended=false;failed=false;last_gain=-1;
            } else if(!token.empty()&&bound!=next.expected) { refuse(); }
            if(token.empty()||next.state==3) {
                retire();ended=true;
                { std::lock_guard<std::mutex> l(lock);applied_revision=observed; }applied.notify_all();continue;
            }
            // A fresh paused/hidden card never opens a device or holds PCM.
            if(!opened&&!failed&&!ended&&next.state==1) {
                if(!djtt_pcm_load(next.card.c_str(),token.c_str(),bound.c_str(),pcm)) { refuse();continue; }
#ifdef DJTT_AUDIO_TESTING
                ::djtt_narration_audio_test_before_open();
#endif
                if(!device.open(pcm)) { refuse();continue; }
                opened=true;
                std::fprintf(stderr,"[DJTT-NARRATION-VOICE] token=%s action=prepare frames=%u rate=44100 channels=2 driver=%s alive=1; host PCM16 queued paused\n",token.c_str(),pcm.frames,device.driver());std::fflush(stderr);
            }
            bool bad=false;
            {
                // Serialize only short SDK state transitions with command publication.
                // File IO and device creation above never hold this mutex. A superseded
                // request cannot start, resume or publish readiness after replacement.
                std::lock_guard<std::mutex> l(lock);
                if(quit||revision!=observed)continue;
                if(opened&&!failed&&!ended) {
                    if(next.gain!=last_gain) {
                        bad=!device.gain(next.gain);last_gain=next.gain;
                        if(!bad) { std::fprintf(stderr,"[DJTT-NARRATION-VOICE] token=%s action=gain value=%.6f; native speech gain times0.8\n",token.c_str(),last_gain);std::fflush(stderr); }
                    }
                    if(!bad&&next.state==2) {
                        if(!paused) {
                            bad=!device.pause();paused=true;playing_token.clear();
                            if(clock_running)active_ms+=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-clock_start).count();
                            clock_running=false;
                            if(!bad) { std::fprintf(stderr,"[DJTT-NARRATION-VOICE] token=%s action=pause; host stream paused\n",token.c_str());std::fflush(stderr); }
                        }
                        if(!bad)paused_token=token;
                    } else if(!bad&&next.state==1&&paused) {
                        bad=!device.play();
                        if(!bad) {
                            paused=false;paused_token.clear();
                            if(!started) { active_ms=0;clock_token=token; }
                            clock_start=std::chrono::steady_clock::now();clock_running=true;
                            if(!started)std::fprintf(stderr,"[DJTT-NARRATION-VOICE] token=%s action=start frames=%u rate=44100 channels=2 gain=%.6f driver=%s; host PCM16 playback\n",token.c_str(),pcm.frames,last_gain,device.driver());
                            else std::fprintf(stderr,"[DJTT-NARRATION-VOICE] token=%s action=resume; host stream resumed\n",token.c_str());
                            std::fflush(stderr);started=true;playing_token=token;
                        }
                    }
                } else if(next.state==2&&!failed&&!ended)paused_token=token;
                applied_revision=observed;
            }
            if(bad)refuse();applied.notify_all();
        }
        retire();applied.notify_all();
    }
};
// Explicit shutdown joins on normal return. Process termination owns abnormal
// teardown; no static destructor calls a stopped platform audio subsystem.
Owner &owner() { static Owner *p=new Owner;return *p; }
}
extern "C" void djtt_narration_audio_init(void)
{
    const char *a=std::getenv("RECOMP_DJTT_NARRATION_AUDIO");
    if(!djtt_native_source_presentation_enabled()||!a||std::strcmp(a,"1")||enabled.load())return;
    auto &s=owner();
#if !defined(_WIN32)
    if(!SDL_InitSubSystem(SDL_INIT_AUDIO)) { std::fprintf(stderr,"[DJTT-NARRATION-AUDIO] initialization refused: %s\n",SDL_GetError());return; }
    s.sdl=true;
#endif
    { std::lock_guard<std::mutex> l(s.lock);s.quit=false;s.desired=Command{};s.playing_token.clear();s.paused_token.clear();s.clock_token.clear();s.clock_running=false;s.active_ms=0;s.revision=s.applied_revision=0; }
    try { s.thread=std::thread([&s]{s.loop();}); }
    catch(const std::exception &e) {
        std::fprintf(stderr,"[DJTT-NARRATION-AUDIO] worker initialization refused: %s\n",e.what());
#if !defined(_WIN32)
        if(s.sdl) { SDL_QuitSubSystem(SDL_INIT_AUDIO);s.sdl=false; }
#endif
        return;
    }
    enabled.store(true);
}
extern "C" int djtt_narration_audio_enabled(void) { return enabled.load()?1:0; }
extern "C" void djtt_narration_audio_shutdown(void)
{
    if(!enabled.exchange(false))return;auto &s=owner();
    { std::lock_guard<std::mutex> l(s.lock);s.quit=true;++s.revision; }s.changed.notify_one();
    if(s.thread.joinable())s.thread.join();
#if !defined(_WIN32)
    if(s.sdl) { SDL_QuitSubSystem(SDL_INIT_AUDIO);s.sdl=false; }
#endif
}
extern "C" void djtt_narration_audio_settings(float gain,int mute)
{
    if(!enabled.load())return;
    speech.store(std::isfinite(gain)?std::max(0.f,std::min(1.f,gain)):0.f);inhibited.store(mute!=0);
}
namespace {
unsigned request(const char *card,const char *token,const char *expected,int state)
{
    if(!enabled.load()||!card||!token||state<1||state>3)return 0;
    if(std::strlen(card)>2000||std::strlen(token)>64)return 0;
    if(*token&&(!expected||std::strlen(expected)!=64))return 0;
    auto &s=owner();float gain=inhibited.load()?0.f:.8f*speech.load();unsigned version;
    { std::lock_guard<std::mutex> l(s.lock);
      if(s.quit)return 0;
      std::string hash=expected?expected:"";
      if(s.desired.card==card&&s.desired.token==token&&s.desired.expected==hash&&s.desired.state==state&&s.desired.gain==gain)return s.revision;
      s.desired={card,token,hash,state,gain};version=++s.revision; }
    s.changed.notify_one();return version;
}
}
extern "C" void djtt_narration_audio_request(const char *card,const char *token,const char *expected,int state) { request(card,token,expected,state); }
extern "C" int djtt_narration_audio_pause(const char *card,const char *token,const char *expected)
{
    unsigned version=request(card,token,expected,2);if(!version)return 0;auto &s=owner();
    std::unique_lock<std::mutex> l(s.lock);
    bool done=s.applied.wait_for(l,std::chrono::milliseconds(100),[&]{return s.quit||s.applied_revision>=version;});
    return done&&!s.quit&&s.paused_token==token&&s.playing_token!=token;
}
extern "C" int djtt_narration_audio_playing(const char *token)
{
    if(!enabled.load()||!token||!*token)return 0;auto &s=owner();std::lock_guard<std::mutex> l(s.lock);return s.playing_token==token;
}

extern "C" double djtt_narration_audio_elapsed(const char *token)
{
    if(!enabled.load()||!token||!*token)return -1;auto &s=owner();std::lock_guard<std::mutex> l(s.lock);
    if(s.clock_token!=token)return -1;
    double ms=s.active_ms;
    if(s.clock_running)ms+=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-s.clock_start).count();
    return ms/1000.;
}
