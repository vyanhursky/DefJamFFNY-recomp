"""Exercise the real fighter database publication code with controlled guest calls."""
from pathlib import Path
import os
import shutil
import subprocess

import pytest

from test_fighter_match_teardown_native import definition

ROOT = Path(__file__).resolve().parents[2]

DRIVER = r'''
#include <assert.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "fighter_bindings.h"
#include "fighter_window.h"

#define RECOMP_TLS _Thread_local
static uint32_t memory[0x6000];
#define MEM32(address) memory[(address) / 4]
#define XBOX_PTR(address) ((uint8_t *)memory + (address))
enum { owner_a = 0x100, owner_b = 0x200, format = 0x4ce5b1b2, native = 0x1000002, stable = 0x1000042 };
static FighterBindings s_bindings;
static FighterWindow s_window;
static volatile int s_lock;
static RECOMP_TLS uint32_t g_esp = 0x17000;
static RECOMP_TLS int park_first;
static int reenter;
static atomic_uint lookups;
static pthread_mutex_t gate = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t changed = PTHREAD_COND_INITIALIZER;
static int parked, resume;
static uint32_t worker_handle;

@STATE@

typedef struct { uint32_t esp; } GuestRegs;
static void guest_regs_save(GuestRegs *saved) { saved->esp = g_esp; }
static void guest_regs_restore(const GuestRegs *saved) { g_esp = saved->esp; }
static void sub_000BE760_gen(void) {}
static _Noreturn void fighter_stop(const char *reason) { fprintf(stderr, "%s\n", reason); abort(); }
void defjam_fighter_handle_produced(uint32_t owner, uint32_t table, uint32_t output);

uint32_t fighter_window_native(const FighterWindow *window, uint32_t handle) {
    assert(window == &s_window); (void)handle; return UINT32_MAX;
}
uint32_t fighter_window_stable(const FighterWindow *window, uint32_t handle) {
    assert(window == &s_window); (void)handle; return UINT32_MAX;
}
int fighter_window_at(const FighterWindow *window, uint32_t index, FighterWindowRow *row) {
    assert(window == &s_window && index == 0);
    *row = (FighterWindowRow){ .record_offset = 0x800, .symbol_hash = 900,
                              .selection_key = 1000, .core_id = 101 };
    return 1;
}
int fighter_bindings_at(const FighterBindings *bindings, uint32_t index, FighterBinding *binding) {
    assert(bindings == &s_bindings && index == 0);
    *binding = (FighterBinding){ .native_handle = native, .stable_handle = stable, .flags = 2,
                                .symbol_hash = 100, .selection_key = 1, .core_id = 2 };
    return 1;
}
int fighter_bindings_find(const FighterBindings *bindings, FighterBindingKey domain,
                          uint32_t handle, FighterBinding *binding) {
    assert(domain == FIGHTER_BINDING_NATIVE && handle == native);
    return fighter_bindings_at(bindings, 0, binding);
}

static uint32_t guest_call(void (*fn)(void), uint32_t owner, int argc, const uint32_t *args) {
    assert(fn == sub_000BE760_gen && argc == 3 && args[2] == 0);
    assert(args[0] == g_esp);
    atomic_fetch_add(&lookups, 1);
    if (reenter) {
        reenter = 0;
        /* The original code deadlocks in this nested call, holding s_lock. */
        MEM32(0xf00) = native;
        defjam_fighter_handle_produced(owner, format, 0xf00);
        assert(MEM32(0xf00) == UINT32_MAX);
        MEM32(0xf00) = native;
        defjam_fighter_handle_produced(owner_b, format, 0xf00);
        assert(MEM32(0xf00) == UINT32_MAX);
    }
    if (park_first) {
        park_first = 0;
        pthread_mutex_lock(&gate);
        parked = 1;
        pthread_cond_signal(&changed);
        while (!resume) pthread_cond_wait(&changed, &gate);
        pthread_mutex_unlock(&gate);
    }
    uint32_t offset = args[1] == native ? 0x200
        : s_window.banks[args[1] - 0x1000010].record_offset;
    MEM32(args[0]) = MEM32(owner) + offset;
    return 0;
}

@FUNCTIONS@

static void row(uint32_t owner, uint32_t offset, uint32_t sid, uint32_t hash,
                uint32_t selection, uint32_t core) {
    uint32_t address = MEM32(owner) + offset;
    MEM32(address) = sid;
    MEM32(address + 32) = selection;
    MEM32(address + 40) = core;
    MEM32(MEM32(owner + 0x48) + 8 * sid) = hash;
}

static void init_owner(uint32_t owner, uint32_t base) {
    MEM32(owner) = base;
    MEM32(owner + 8) = 1;
    MEM32(owner + 0x10) = base + 0x40;
    MEM32(owner + 0x14) = base + 0x80;
    MEM32(owner + 0x44) = 6;
    MEM32(owner + 0x48) = base + 0xc00;
    MEM32(base) = 0x42444f53u;
    MEM32(base + 0x84) = 0x100;
    MEM32(base + 0x100) = format;
    MEM32(base + 0x10c) = 5;
    row(owner, 0x200, 0, 100, 1, 2);
    for (uint32_t i = 0; i < FIGHTER_WINDOW_BANKS; ++i) {
        const FighterWindowBank *bank = &s_window.banks[i];
        row(owner, bank->record_offset, i + 1, bank->symbol_hash, bank->selection_key, bank->core_id);
    }
    row(owner, 0x800, 5, 900, 1000, 101);
}

static uint32_t publish_handle(uint32_t owner, uint32_t output) {
    uint32_t esp = g_esp;
    MEM32(output) = native;
    defjam_fighter_handle_produced(owner, format, output);
    assert(g_esp == esp);
    return MEM32(output);
}

static void *publish_on_worker(void *unused) {
    (void)unused;
    g_esp = 0x15000;
    park_first = 1;
    worker_handle = publish_handle(owner_a, 0xf08);
    return NULL;
}

int main(int argc, char **argv) {
    assert(argc == 2);
    s_bindings.bytes = (const uint8_t *)memory;
    s_bindings.table = 1;
    s_bindings.active_count = s_bindings.count = 1;
    s_window.bytes = (const uint8_t *)memory;
    s_window.count = 1;
    for (uint32_t i = 0; i < FIGHTER_WINDOW_BANKS; ++i) {
        s_window.banks[i] = (FighterWindowBank){ .native_handle = 0x1000010 + i, .symbol_hash = 500 + i,
                                              .selection_key = 100 + i, .record_offset = 0x300 + 0x100 * i,
                                              .core_id = 90 + i };
    }
    init_owner(owner_a, 0x2000);
    init_owner(owner_b, 0x4000);
    if (!strcmp(argv[1], "invalid")) {
        MEM32(MEM32(owner_a) + s_window.banks[0].record_offset + 40) = 999;
        (void)publish_handle(owner_a, 0xf04);
        return 1;
    } else if (!strcmp(argv[1], "reentry")) {
        reenter = 1;
        assert(publish_handle(owner_a, 0xf04) == stable);
        assert(!reenter && fighter_database_ready());
        assert(atomic_load(&lookups) == 5);
    } else {
        pthread_t worker;
        assert(!pthread_create(&worker, NULL, publish_on_worker, NULL));
        pthread_mutex_lock(&gate);
        while (!parked) pthread_cond_wait(&changed, &gate);
        pthread_mutex_unlock(&gate);
        if (!strcmp(argv[1], "concurrent")) {
            assert(publish_handle(owner_a, 0xf04) == stable);
        } else if (!strcmp(argv[1], "cancel")) {
            cancel_database_probe();
        } else if (!strcmp(argv[1], "reset")) {
            /* The native initializer reuses the same address and backing data. */
            defjam_fighter_database_reset();
            init_owner(owner_a, 0x2000);
        } else if (!strcmp(argv[1], "relocated-table")) {
            /* The table directory changed without changing the owner or image base. */
            MEM32(MEM32(owner_a + 0x14) + 4) = 0x120;
            MEM32(0x2120) = format;
            MEM32(0x212c) = 5;
        } else {
            assert(!strcmp(argv[1], "replacement"));
            assert(publish_handle(owner_b, 0xf04) == stable);
        }
        pthread_mutex_lock(&gate);
        resume = 1;
        pthread_cond_signal(&changed);
        pthread_mutex_unlock(&gate);
        assert(!pthread_join(worker, NULL));
        if (!strcmp(argv[1], "concurrent")) {
            assert(worker_handle == stable && fighter_database_ready());
            assert(atomic_load(&lookups) == 10);
        } else if (!strcmp(argv[1], "replacement")) {
            assert(worker_handle == UINT32_MAX && fighter_database_ready());
            assert(s_validated_database.key.owner == owner_b);
            assert(atomic_load(&lookups) == 6);
        } else {
            assert(worker_handle == UINT32_MAX && !fighter_database_ready());
            assert(atomic_load(&lookups) == 1);
            assert(publish_handle(owner_a, 0xf04) == stable && fighter_database_ready());
        }
    }
    assert(s_validated_database.templates);
    validate_immutable_banks();
    cancel_database_probe();
    assert(fighter_database_ready());
    validate_immutable_banks();
    defjam_fighter_database_reset();
    assert(!fighter_database_ready() && !s_validated_database.templates);
    return 0;
}
'''


@pytest.fixture(scope="module")
def database_probe(tmp_path_factory):
    if os.name == "nt":
        pytest.skip("The concurrency probe uses POSIX threads")
    cc = shutil.which("cc")
    if not cc:
        pytest.skip("Native C compiler unavailable")
    runtime = (ROOT / "src/patches/fighter_runtime.c").read_text(encoding="utf-8")
    state = runtime[runtime.index("#define FIGHTER_RECORD_SIZE"):runtime.index("static int s_immutable_reuse;")]
    functions = runtime[runtime.index("static void lock_names("):runtime.index("static int installed_record(")]
    functions += definition(runtime, "defjam_fighter_handle_produced")
    folder = tmp_path_factory.mktemp("fighter-database-native")
    source = folder / "probe.c"
    source.write_text(DRIVER.replace("@STATE@", state).replace("@FUNCTIONS@", functions), encoding="utf-8")
    exe = folder / "probe"
    result = subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-pthread",
                             "-I", str(ROOT / "src/hooks"), str(source), "-o", str(exe)],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    return exe


@pytest.mark.parametrize("mode", ["reentry", "concurrent", "cancel", "reset", "replacement", "relocated-table"])
def test_only_a_current_fighter_database_probe_can_publish(database_probe, mode):
    result = subprocess.run([str(database_probe), mode], capture_output=True, text=True, timeout=8)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stderr.count("native identity bindings verified:") == 1


def test_current_database_with_a_mismatched_bank_is_still_rejected(database_probe):
    result = subprocess.run([str(database_probe), "invalid"], capture_output=True, text=True, timeout=8)
    assert result.returncode != 0
    assert "Native participant bank does not match its generated binding." in result.stderr
    assert "native identity bindings verified:" not in result.stderr
