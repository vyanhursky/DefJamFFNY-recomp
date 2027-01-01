"""Exercise the installed profile-save observer through real speech wrappers."""

import os
from pathlib import Path
import re
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]

DRIVER = r"""
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include "recomp/gen/recomp_types.h"
#include "djtt_crib_save_io.h"

unsigned char guest[0x300000];
uint32_t g_esp = 0x10000, g_eax;
static const uint32_t CREATE = 0xfe000068u, WRITE = 0xfe000060u, CLOSE = 0xfe00006cu;
enum { ATTRS = 0x10100, ANSI = 0x10200, PATH = 0x10300, OUT = 0x10400, IOS = 0x10500 };
#define ARG(index) MEM32(g_esp + 4 + 4 * (index))

static unsigned creates, writes, closes, checked_closes, notification_path, notification_open, notification_close;
static unsigned close_failure;

static void kernel_create(void)
{
    ++creates;
    MEM32(ARG(0)) = strstr((char *)XBOX_PTR(PATH), "AAA") ? 42 : 43;
    g_eax = 0;
}

static void kernel_write(void)
{
    ++writes;
    MEM32(ARG(4)) = 0;
    MEM32(ARG(4) + 4) = ARG(6);
    g_eax = 0;
}

static void kernel_close(void) { ++closes; g_eax = 0; }

recomp_func_t recomp_lookup_kernel(uint32_t thunk)
{
    if (thunk == CREATE) return kernel_create;
    if (thunk == WRITE) return kernel_write;
    if (thunk == CLOSE) return kernel_close;
    return NULL;
}

int xbox_kernel_close_current_file_checked(uint32_t thunk)
{
    assert(thunk == CLOSE && ARG(0) == 42);
    ++checked_closes;
    kernel_close();
    if (close_failure) g_eax = 0xc0000001u;
    return 1;
}

int djtt_session_folder(const char *name, char folder[13])
{
    if (strcmp(name, "AAA")) return 0;
    strcpy(folder, "004100410041");
    return 1;
}

static void xbox_speech_notify_path(const char *path)
{
    assert(!strcmp(path, (char *)XBOX_PTR(PATH)));
    ++notification_path;
}

static void xbox_speech_notify_open(const char *path, void *token)
{
    assert(!strcmp(path, (char *)XBOX_PTR(PATH)));
    assert((uintptr_t)token == MEM32(OUT));
    ++notification_open;
}

static void xbox_speech_notify_close(void *token)
{
    assert((uintptr_t)token == ARG(0));
    ++notification_close;
}

@WRAPPERS@

static void transact(const char *path)
{
    size_t length = strlen(path);
    strcpy((char *)XBOX_PTR(PATH), path);
    MEM32(ATTRS) = 0xfffffffdu;
    MEM32(ATTRS + 4) = ANSI;
    MEM16(ANSI) = (uint16_t)length;
    MEM16(ANSI + 2) = (uint16_t)(length + 1);
    MEM32(ANSI + 4) = PATH;
    ARG(0) = OUT;
    ARG(2) = ATTRS;
    ARG(7) = 5;
    ARG(8) = 0x60;
    speech_wrap_NtCreateFile();

    ARG(0) = MEM32(OUT);
    ARG(4) = IOS;
    ARG(6) = 0x5990;
    ARG(7) = 0;
    recomp_func_t observed = djtt_crib_save_io_bridge(WRITE);
    (observed ? observed : recomp_lookup_kernel(WRITE))();
    speech_wrap_NtClose();
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    int stock = !strcmp(argv[1], "stock");
    int wrong_profile = !strcmp(argv[1], "wrong-profile");
    close_failure = !strcmp(argv[1], "close-error");
    MEM32(0x2852A8) = CREATE;
    MEM32(0x2852A0) = WRITE;
    MEM32(0x2852AC) = CLOSE;
    if (!stock) assert(djtt_crib_save_io_begin("AAA"));

    transact("\\??\\D:\\sound\\dialog.xsh");
    assert(checked_closes == 0);
    transact(wrong_profile ? "\\??\\U:\\004100410041\\BBB" : "\\??\\U:\\004100410041\\AAA");
    assert(creates == 2 && writes == 2 && closes == 2);
    assert(notification_path == 2 && notification_open == 2 && notification_close == 2);
    assert(djtt_crib_save_io_completed() == (!stock && !wrong_profile && !close_failure));
    assert(checked_closes == (unsigned)(!stock && !wrong_profile));
    djtt_crib_save_io_end();
    return 0;
}
"""


def definition(source, name, *, optional=False):
    start = re.search(r"(?:static )?(?:recomp_func_t|void) " + name + r"\([^)]*\)\s*\{", source)
    if start is None and optional:
        return ""
    assert start is not None, name
    end, depth = start.end(), 1
    while depth:
        depth += (source[end] == "{") - (source[end] == "}")
        end += 1
    return source[start.start() : end]


@pytest.fixture(scope="module")
def observer(tmp_path_factory):
    compiler = shutil.which("cl" if os.name == "nt" else "cc")
    if not compiler:
        pytest.skip("C compiler unavailable")
    folder = tmp_path_factory.mktemp("profile-save-observer")
    (folder / "recomp/gen").mkdir(parents=True)
    (folder / "host.h").write_text("#ifdef _WIN32\n#include <windows.h>\n#endif\n")
    (folder / "recomp/gen/recomp_types.h").write_text(r"""
#ifndef SYNTHETIC_RECOMP_TYPES_H
#define SYNTHETIC_RECOMP_TYPES_H
#include <stdint.h>
extern unsigned char guest[];
extern uint32_t g_esp, g_eax;
typedef void (*recomp_func_t)(void);
recomp_func_t recomp_lookup_kernel(uint32_t);
#define XBOX_PTR(p) (guest + (uint32_t)(p))
#define MEM8(p) (*XBOX_PTR(p))
#define MEM16(p) (*(uint16_t *)XBOX_PTR(p))
#define MEM32(p) (*(uint32_t *)XBOX_PTR(p))
#endif
""")
    manual = (ROOT / "src/recomp_manual.c").read_text(encoding="utf-8")
    names = (
        "extract_guest_oa_path",
        "observed_file_call",
        "speech_wrap_open",
        "speech_wrap_NtCreateFile",
        "speech_wrap_NtClose",
    )
    wrappers = "\n\n".join(
        definition(manual, name, optional=name == "observed_file_call") for name in names
    )
    driver = folder / "driver.c"
    driver.write_text(DRIVER.replace("@WRAPPERS@", wrappers), encoding="ascii")
    hooks = ROOT / "src/hooks"
    sources = [str(driver), str(hooks / "djtt_crib_save_io.c")]
    includes = [str(folder), str(hooks)]
    if os.name == "nt":
        exe = folder / "observer.exe"
        command = [
            compiler,
            "/nologo",
            "/W4",
            "/TC",
            "/D_CRT_SECURE_NO_WARNINGS",
            "/DXBOXRECOMP_CHECKED_FILE_CLOSE=1",
            *["/I" + path for path in includes],
            *sources,
            "/Fe:" + str(exe),
        ]
    else:
        exe = folder / "observer"
        command = [
            compiler,
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-pedantic",
            "-DXBOXRECOMP_CHECKED_FILE_CLOSE=1",
            *["-I" + path for path in includes],
            *sources,
            "-o",
            str(exe),
        ]
    result = subprocess.run(command, cwd=folder, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    return exe


@pytest.mark.parametrize("mode", ("checked-save", "stock", "wrong-profile", "close-error"))
def test_speech_wrappers_keep_checked_profile_save_observable(observer, mode):
    result = subprocess.run([str(observer), mode], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
