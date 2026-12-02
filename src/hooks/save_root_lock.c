/* The save folder's writer lock (macOS and Linux).
 *
 * Disk optimization (setup/engine.py --compact-save-images --apply-compaction) deallocates the
 * all-zero ranges of the Partition*.img files in place. On Windows the maintenance handle denies
 * write sharing, so the OS keeps every game out. POSIX has no such sharing mode, so the game
 * cooperates: from before the runtime first opens or resizes an image until the process ends, it
 * holds a shared flock on <save folder>.lock (data/save.lock, beside save/, so backups and save
 * inventories never see it). Maintenance takes the same lock exclusively and without waiting: it
 * fails while any game using this save folder is up, whichever install or folder spelling started
 * it, and a game started while maintenance runs waits here until it has finished.
 *
 * flock belongs to the file, not the path: two installs sharing one data folder, or one reached
 * through a link, contend on the same lock. It is released when the process ends, crashes included.
 * Games older than 1.3.0 never take it; maintenance also refuses while any such process is running
 * (setup/save_storage.py, running_games). */
#if !defined(_WIN32)
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/file.h>
#include <unistd.h>

void defjam_save_root_lock(const char *save_dir)
{
    char path[1100];
    int fd, n;

    if (!save_dir || !*save_dir)
        return;
    n = snprintf(path, sizeof path, "%s.lock", save_dir);
    if (n <= 0 || n >= (int)sizeof path)
        return;
    /* Kept open (never closed) for the life of the process; not inherited by children. */
    fd = open(path, O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0644);
    if (fd < 0) {
        fprintf(stderr, "[SAVE] lock %s: %s; disk optimization will refuse while this game runs\n",
                path, strerror(errno));
        return;
    }
    if (flock(fd, LOCK_SH | LOCK_NB) == 0)
        return;
    if (errno == EWOULDBLOCK) {
        fprintf(stderr, "[SAVE] disk optimization is working on %s; starting when it has finished\n", save_dir);
        fflush(stderr);
        while (flock(fd, LOCK_SH) != 0 && errno == EINTR) {}
        return;
    }
    fprintf(stderr, "[SAVE] lock %s: %s; disk optimization will refuse while this game runs\n",
            path, strerror(errno));
}
#else
/* Windows: disk optimization's own handle denies write sharing; nothing to hold here. */
void defjam_save_root_lock(const char *save_dir) { (void)save_dir; }
#endif
