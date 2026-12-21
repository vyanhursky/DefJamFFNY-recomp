/* Optional boot checkpoints on the host's monotonic clock, shared by the app and game. */
#ifndef DEFJAM_PC_STARTUP_TRACE_H
#define DEFJAM_PC_STARTUP_TRACE_H

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#if defined(_WIN32)
#include <windows.h>
#else
#include <time.h>
#endif

static inline uint64_t pc_startup_now(void)
{
#if defined(_WIN32)
    LARGE_INTEGER ticks, frequency;
    QueryPerformanceCounter(&ticks);
    QueryPerformanceFrequency(&frequency);
    return (uint64_t)(1000.0 * (double)ticks.QuadPart / (double)frequency.QuadPart);
#else
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (uint64_t)now.tv_sec * 1000 + (uint64_t)now.tv_nsec / 1000000;
#endif
}

static inline int pc_startup_trace_enabled(void)
{
#if defined(_WIN32)
    char value[2];
    return GetEnvironmentVariableA("RECOMP_STARTUP_TRACE", value, sizeof value) == 1 && value[0] == '1';
#else
    const char *value = getenv("RECOMP_STARTUP_TRACE");
    return value && strcmp(value, "1") == 0;
#endif
}

static inline void pc_startup_mark_at(uint64_t at, const char *stage, const char *detail)
{
    if (!pc_startup_trace_enabled()) return;
    fprintf(stderr, "[STARTUP] monotonic_ms=%llu %s%s%s\n", (unsigned long long)at,
            stage, detail ? " " : "", detail ? detail : "");
    fflush(stderr);
}

static inline void pc_startup_mark(const char *stage, const char *detail)
{
    if (pc_startup_trace_enabled()) pc_startup_mark_at(pc_startup_now(), stage, detail);
}

#endif
