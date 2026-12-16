#ifndef DEFJAM_PC_STARTUP_PROGRESS_H
#define DEFJAM_PC_STARTUP_PROGRESS_H

#ifdef __cplusplus
extern "C" {
#endif

/* A null message closes the window and reports a deferred quit request. */
typedef int (*PcStartupProgress)(const char *message);
int pc_startup_progress_tick(const char *message);
int pc_startup_progress_had_focus(void);

enum {
    PC_FIGHTER_PREPARE_FAILED = 0,
    PC_FIGHTER_PREPARE_OK = 1,
    PC_FIGHTER_PREPARE_QUIT = -1,
    PC_FIGHTER_PREPARE_TIMEOUT = -2
};
/* Load the fighter manifest before boot, rebuilding it when stale. */
int pc_fighters_prepare(const char *language, PcStartupProgress progress);
int pc_fighters_saves_pending(void);

#ifdef __cplusplus
}
#endif
#endif
