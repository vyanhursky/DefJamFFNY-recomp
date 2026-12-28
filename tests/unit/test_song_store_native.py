"""Fault injection around the game's song-state writer and reader."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from test_fighter_match_teardown_native import definition

ROOT = Path(__file__).resolve().parents[2]

DRIVER = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#ifdef _WIN32
#include <direct.h>
#include <windows.h>
#define HOST_SEP "\\"
#else
#include <unistd.h>
#define HOST_SEP "/"
#endif
#define FIXED_CAP 36u
#define CAP 127u
static uint32_t memory[512];
#define MEM32(offset) memory[(offset) / 4]
#define MEM8(offset) ((unsigned char *)memory)[offset]
static uint32_t s_store = 16, s_keys = 32, s_states = 48;
static uint32_t s_fixed_keys = 64, s_fixed_states = 256;
static char s_profile[40], s_written[16384];
static uint32_t s_order[CAP];
static int s_launcher_edit, fail;
static const char *root;
typedef struct { char entity[24]; int state; } Saved;
static const char *pc_songs_data_root(void) { return root; }
static const char *pc_songs_id_for_rank(uint32_t rank) { assert(rank == 1); return "custom"; }
static const char *pc_songs_label_for_rank(uint32_t rank) { assert(rank == 1); return "Custom song"; }

static FILE *test_open(const char *path, const char *mode) {
    return fail == 1 && mode[0] == 'w' ? NULL : fopen(path, mode);
}
static int test_write(const char *text, FILE *stream) {
    if (fail == 2) { fputs("partial write", stream); return EOF; }
    return fputs(text, stream);
}
static int test_close(FILE *stream) {
    int result = fclose(stream);
    return fail == 3 ? EOF : result;
}
#ifdef _WIN32
static BOOL test_replace(LPCSTR from, LPCSTR to, DWORD flags) {
    return fail != 4 && MoveFileExA(from, to, flags);
}
#define MoveFileExA test_replace
#else
static int test_rename(const char *from, const char *to) {
    return fail == 4 ? -1 : rename(from, to);
}
#define rename test_rename
#endif
#define fopen test_open
#define fputs test_write
#define fclose test_close
@FUNCTIONS@
#undef fopen
#undef fclose

static size_t read_bytes(char *bytes) {
    char path[1024];
    state_path(path, sizeof path);
    FILE *file = fopen(path, "rb");
    assert(file);
    size_t size = fread(bytes, 1, 2048, file);
    assert(size > 0 && size < 2048 && fclose(file) == 0);
    return size;
}
static void check_state(int state) {
    Saved row;
    uint32_t retail;
    int have_retail;
    assert(read_state_file(&row, 1, &retail, &have_retail) == 1);
    assert(have_retail && retail == fixed_checksum());
    assert(strcmp(row.entity, "custom") == 0 && row.state == state);
}
int main(int argc, char **argv) {
    assert(argc == 3);
    root = argv[1];
    strcpy(s_profile, "primary");
    MEM32(s_store + 8) = 1;
    MEM32(s_keys) = 1;
    MEM8(s_states) = 3;
    write_state_file();
    check_state(3);
    char before[2048], after[2048], last_written[sizeof s_written];
    size_t original_size = read_bytes(before);
    strcpy(last_written, s_written);
    MEM8(s_states) = 2;
    fail = atoi(argv[2]);
    write_state_file();
    fail = 0;
    assert(read_bytes(after) == original_size && memcmp(before, after, original_size) == 0);
    assert(strcmp(s_written, last_written) == 0);
    write_state_file();
    check_state(2);
    assert(strcmp(s_written, last_written) != 0);
    s_order[0] = 126;
    write_state_file();
    check_state((126 << 2) | 2);
    return 0;
}
'''


@pytest.fixture(scope="module")
def writer(tmp_path_factory):
    cc = shutil.which("cl" if os.name == "nt" else "cc")
    if not cc:
        pytest.skip("Native C compiler unavailable")
    folder = tmp_path_factory.mktemp("song-store")
    store = (ROOT / "src/patches/song_store.c").read_text(encoding="utf-8")
    names = ["state_path", "read_state_file", "fixed_checksum", "make_dirs", "write_state_file"]
    source = folder / "probe.c"
    source.write_text(DRIVER.replace("@FUNCTIONS@", "\n".join(definition(store, name) for name in names)),
                      encoding="utf-8")
    exe = folder / ("probe.exe" if os.name == "nt" else "probe")
    command = ([cc, "/nologo", "/W4", "/WX", "/D_CRT_SECURE_NO_WARNINGS", str(source), "/Fe:" + str(exe)]
               if os.name == "nt" else
               [cc, "-std=c11", "-Wall", "-Wextra", "-Werror", str(source), "-o", str(exe)])
    result = subprocess.run(command, cwd=folder, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    return exe


@pytest.mark.parametrize("failure", [1, 2, 3, 4], ids=["open", "write", "close", "replace"])
def test_failed_update_preserves_song_state_and_retries(writer, tmp_path, failure):
    state = tmp_path / "song-state"
    state.mkdir()
    other = state / "other.txt"
    other.write_bytes(b"# Other profile\nretail 00000000\ncustom 03 Other song\n")
    before = other.read_bytes()
    result = subprocess.run([str(writer), str(tmp_path), str(failure)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
    assert other.read_bytes() == before
    assert sorted(path.name for path in state.iterdir()) == ["other.txt", "primary.txt"]
