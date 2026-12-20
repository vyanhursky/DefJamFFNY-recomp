/*
 * The [debug] settings and the play-test recorder's start-up (recorder.c).
 *
 *   [debug] record = true      or RECOMP_RECORD=1 for one run
 *
 * keeps a session folder under logs/sessions/ for every run: frame times,
 * events, the mixed audio and the last seconds of pictures, and F9 (mark_key)
 * writes a bug bundle. docs/playtest-recorder.md is the guide. Off by default,
 * and off in harness runs (RECOMP_SETTINGS=none) unless RECOMP_RECORD is set.
 */

#define _CRT_SECURE_NO_WARNINGS
#include "host.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "recomp_settings.h"
#include "input_map.h"
#include "pc_debug.h"
#include "pc_settings.h"
#include "recorder.h"

#if !defined(_WIN32)
#include <fcntl.h>
#include <limits.h>                     /* PATH_MAX: Darwin defines it only in <sys/syslimits.h> */
#include <sys/stat.h>
#include <unistd.h>
#endif

#ifndef DEFJAM_VERSION
#define DEFJAM_VERSION "unknown"
#endif
#ifndef DEFJAM_REPORT_SOURCE
#define DEFJAM_REPORT_SOURCE ""
#endif
#ifndef DEFJAM_REPORT_TOOLKIT
#define DEFJAM_REPORT_TOOLKIT ""
#endif

static void performance_settings(RecorderPerformanceSettings *settings, char *compiler, size_t size)
{
#if defined(__clang__)
    snprintf(compiler, size, "Clang %d.%d.%d", __clang_major__, __clang_minor__, __clang_patchlevel__);
#elif defined(_MSC_VER)
    snprintf(compiler, size, "MSVC %d.%02d", _MSC_VER / 100, _MSC_VER % 100);
#elif defined(__GNUC__)
    snprintf(compiler, size, "GCC %d.%d.%d", __GNUC__, __GNUC_MINOR__, __GNUC_PATCHLEVEL__);
#else
    snprintf(compiler, size, "unknown");
#endif
    settings->compiler = compiler;
    settings->source_commit = DEFJAM_REPORT_SOURCE;
    settings->toolkit_commit = DEFJAM_REPORT_TOOLKIT;
#if defined(_WIN32)
    {
        SYSTEM_INFO info;
        GetSystemInfo(&info);
        settings->logical_cpus = (int)info.dwNumberOfProcessors;
    }
#else
    {
        long online = sysconf(_SC_NPROCESSORS_ONLN);
        settings->logical_cpus = online > 0 ? (int)online : 0;
    }
#endif
    settings->render_scale = recomp_settings_get("display", "render_scale", 2);
    settings->msaa = 1 << recomp_settings_get("display", "msaa", 0);
    settings->anisotropy = 1 << recomp_settings_get("display", "anisotropy", 0);
    settings->aspect = recomp_settings_get("display", "aspect", 2);
    settings->filter = recomp_settings_get("display", "filter", 0);
    settings->texture_mips = recomp_settings_get("display", "texture_mips", 0);
    settings->vsync = recomp_settings_get("display", "vsync", 1);
    settings->fullscreen = recomp_settings_get("display", "fullscreen", 0);
    settings->replacements = recomp_settings_get("textures", "enabled", 0);
    settings->cache_mb = recomp_settings_get("textures", "cache_mb", 2048);
}

extern ptrdiff_t g_xbox_mem_offset;
#define GUEST_RAM_BYTES 0x04000000u     /* the console's 64 MB, guest addresses 0 up */

static const void *guest_base(void)
{
    return g_xbox_mem_offset ? (const void *)g_xbox_mem_offset : NULL;
}

#if !defined(_WIN32)
/* The runtime's hitch probe (win32_compat.c; Darwin only, 0 elsewhere). */
int guest_turn_probe(char *holder, size_t holder_size, char *all, size_t all_size);
#endif

/* RECOMP_HITCH_PROBE=1 (or a number of milliseconds, 60 for 1): when a frame is that
 * late, sample which thread holds the guest CPU and every thread's stack, into the
 * hitch event and stalls.jsonl. Off by default. */
static int hitch_probe_ms(void)
{
    const char *e = getenv("RECOMP_HITCH_PROBE");
    int ms = e ? atoi(e) : 0;
    if (ms == 1) ms = 60;
    return ms > 0 ? ms : 0;
}

/* The file stderr is going to, when the caller redirected it to one. */
static int stderr_file(char *out, size_t size)
{
#if defined(_WIN32)
    HANDLE h = GetStdHandle(STD_ERROR_HANDLE);
    char buf[MAX_PATH * 2];
    DWORD n;
    if (!h || h == INVALID_HANDLE_VALUE || GetFileType(h) != FILE_TYPE_DISK) return 0;
    n = GetFinalPathNameByHandleA(h, buf, sizeof buf, FILE_NAME_NORMALIZED);
    if (!n || n >= sizeof buf) return 0;
    snprintf(out, size, "%s", strncmp(buf, "\\\\?\\", 4) == 0 ? buf + 4 : buf);
    return 1;
#else
    struct stat st;
    if (fstat(STDERR_FILENO, &st) != 0 || !S_ISREG(st.st_mode)) return 0;
#if defined(__APPLE__)
    {
        char buf[PATH_MAX];
        if (fcntl(STDERR_FILENO, F_GETPATH, buf) == -1) return 0;
        snprintf(out, size, "%s", buf);
        return 1;
    }
#else
    {
        char buf[4096];
        ssize_t n = readlink("/proc/self/fd/2", buf, sizeof buf - 1);
        if (n <= 0) return 0;
        buf[n] = 0;
        snprintf(out, size, "%s", buf);
        return 1;
    }
#endif
#endif
}

/* {"display.aspect":"4:3",...}: every setting as this run started with it. */
static char *settings_json(void)
{
    size_t i, count = recomp_settings_count(), cap = 256, len = 0;
    char *out;
    /* Room for every key and its escaped value; a string can be a long list. */
    for (i = 0; i < count; i++) {
        const RecompSetting *s = recomp_settings_at(i);
        cap += 128 + (s->type == RECOMP_SETTING_STRING ? 2 * strlen(s->value_text) : 0);
    }
    out = (char *)malloc(cap);
    if (!out) return NULL;
    len += (size_t)snprintf(out + len, cap - len, "{");
    for (i = 0; i < count && len + 200 < cap; i++) {
        RecompSetting *s = recomp_settings_at(i);
        char value[RECOMP_SETTING_TEXT_MAX], esc[RECOMP_SETTING_TEXT_MAX * 2];
        size_t j, o = 0;
        recomp_settings_format(s, s->value, value, sizeof value);
        if (s->type == RECOMP_SETTING_STRING)
            snprintf(value, sizeof value, "%s", s->value_text);
        for (j = 0; value[j] && o + 3 < sizeof esc; j++) {
            if (value[j] == '"' || value[j] == '\\') esc[o++] = '\\';
            esc[o++] = value[j];
        }
        esc[o] = 0;
        o = (size_t)snprintf(out + len, cap - len, "%s\"%s.%s\":\"%s\"", i ? "," : "", s->section, s->key, esc);
        if (o >= cap - len - 1) break;      /* never past the end, even if a value grew meanwhile */
        len += o;
    }
    snprintf(out + len, cap - len, "}");
    return out;
}

void pc_debug_start(const char *log_path, int force, const char *data_root)
{
    RecorderConfig cfg;
    char log[1024] = "", key[RECOMP_SETTING_TEXT_MAX], audio[1024] = "", build[160];
    const char *pcm = getenv("RECOMP_APU_PCM");
    int mode = recomp_settings_get("debug", "performance_report", RECORDER_PERFORMANCE_OFF);
    int vk, record_audio;
    char *json;

    if (!mode && !force && !recomp_settings_get("debug", "record", 0))
        return;
    recomp_settings_get_text("debug", "mark_key", key, sizeof key, "F9");
    vk = xbox_InputMap_KeyFromName(key);
#if defined(_WIN32)
    snprintf(build, sizeof build, "%s windows-x64", DEFJAM_VERSION);
#elif defined(__APPLE__)
    snprintf(build, sizeof build, "%s macos", DEFJAM_VERSION);
#else
    snprintf(build, sizeof build, "%s linux", DEFJAM_VERSION);
#endif
    memset(&cfg, 0, sizeof cfg);
    cfg.enabled = 1;
    cfg.build = build;
    cfg.mark_vk = vk > 0 ? vk : 0x78;   /* VK_F9 */
    cfg.mark_key_name = vk > 0 ? key : "F9";
    if (mode) {
        char parent[4096];
        char compiler[64];
        if (!data_root || !*data_root) {
            const char *path = pc_settings_path();
            const char *slash = strrchr(path, '/');
#if defined(_WIN32)
            const char *backslash = strrchr(path, '\\');
            if (backslash && (!slash || backslash > slash)) slash = backslash;
#endif
            if (slash) {
                snprintf(parent, sizeof parent, "%.*s", (int)(slash - path + 1), path);
                data_root = parent;
            }
        }
        cfg.root = data_root && *data_root ? data_root : ".";
        cfg.performance_mode = (RecorderPerformanceMode)mode;
        performance_settings(&cfg.performance_settings, compiler, sizeof compiler);
        if (!recorder_init(&cfg))
            fprintf(stderr, "[PERFORMANCE] Could not start reporting in the data folder\n");
        return;
    }

    if (log_path && *log_path)
        snprintf(log, sizeof log, "%s", log_path);
    else
        stderr_file(log, sizeof log);
    record_audio = recomp_settings_get("debug", "record_audio", 1);
    /* The probes are read-only (docs/09-testing-harness.md); they give bundles the fighters and the match. */
    if (recomp_settings_get("debug", "record_game_state", 1) && !getenv("RECOMP_TEST_OBSERVATIONS"))
        _putenv_s("RECOMP_TEST_OBSERVATIONS", "1");
    json = settings_json();

    cfg.root = "logs";
    cfg.video_fps = recomp_settings_get("debug", "record_fps", 10);
    cfg.ring_seconds = recomp_settings_get("debug", "record_seconds", 30);
    cfg.thumb_height = 240;
    cfg.after_seconds = 3;
    cfg.hitch_ms = 50;
    cfg.auto_bundle_hitch_ms = recomp_settings_get("debug", "auto_bundle_hitch_ms", 0);
    cfg.hang_seconds = recomp_settings_get("debug", "hang_seconds", 15);
    cfg.keep_sessions = recomp_settings_get("debug", "keep_sessions", 20);
    cfg.guest_ram = recomp_settings_get("debug", "record_guest_ram", 0);
    cfg.guest_base = guest_base;
    cfg.guest_size = GUEST_RAM_BYTES;
    cfg.log_path = log[0] ? log : NULL;
    /* A caller that already captures the audio keeps its file; the recorder reads it. */
    cfg.audio_path = pcm && *pcm ? pcm : NULL;
    cfg.settings_json = json;
#if !defined(_WIN32)
    cfg.stall_probe_ms = hitch_probe_ms();
    cfg.stall_probe = guest_turn_probe;
#endif
    if (!recorder_init(&cfg)) {
        free(json);
        return;
    }
    free(json);
    if (record_audio && !(pcm && *pcm)) {
        snprintf(audio, sizeof audio, "%s" HOST_SEP "audio.pcm", recorder_session_dir());
        _putenv_s("RECOMP_APU_PCM", audio);
        recorder_set_audio_path(audio);
    }
    if (!log[0])
        fprintf(stderr, "[RECORD] the log is not a file this program can find; bundles will not hold its end\n");
}
