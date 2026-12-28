#!/usr/bin/env python3
"""Tests for mlv2_guard_skiplevel.c, the variant of the guard that leaves the level sensor's thread alone. Needs no camera.

  ~/a7iii-lab/re_venv/bin/python src/guard/test_guard_skiplevel.py

Both sources, the author's and the variant, are compiled for this Mac on top of a simulated Linux: threads that stop, threads
that stay in the kernel, a clock of its own. Only pausing and releasing the camera's program is tested here; everything after
that, the memory writes included, is the same text in both files, and the first test checks that it is.
"""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SOURCES = {"author": HERE / "mlv2_guard.c", "variant": HERE / "mlv2_guard_skiplevel.c"}
BINARIES = {"author": HERE / "guard_ilce7m3", "variant": HERE / "guard_ilce7m3_skiplevel"}
BUILD = "-target arm-linux-musleabi -mcpu=cortex_a5 -static -O2 -s -Wall -Wextra -Werror -DMLV2_TARGET_ILCE7M3=1".split()

HARNESS = r"""
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ptrace.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

enum { PTRACE_PEEKTEXT = 1, PTRACE_POKETEXT = 4, PTRACE_CONT = 7, PTRACE_GETREGS = 12, PTRACE_ATTACH = 16, PTRACE_DETACH = 17 };
#define __WALL 0x40000000
#define LEVEL "psm_dig_level_m"

/* STOPS: stops `from` ms after the signal. KERNEL: never stops; awake (R) from `from` to `to` ms after it, else asleep (D).
 * LEAVES: ends `from` ms after the signal. COMES: exists from that moment on, then like STOPS. */
enum kind { STOPS, KERNEL, LEAVES, COMES };
struct thread { int tid; const char *name; enum kind kind; double from, to; unsigned long utime;
                int traced, pending, flag, stopped, gone, attached; double since; };
static struct thread th[64];
static int count;
static double clock_ms = 1000, paused, stopped_at;

static struct thread *find(int tid) { for (int i = 0; i < count; i++) if (th[i].tid == tid) return &th[i]; return NULL; }
static int here(struct thread *t) { return t && !t->gone && !(t->kind == COMES && clock_ms < 1000 + t->from); }
static void end_pause(struct thread *t) { if (t == th && t->stopped) paused += clock_ms - stopped_at; }

static long fake_ptrace(int request, int tid, void *address, void *data) {
    struct thread *t = find(tid);
    (void)address; (void)data;
    if (!here(t)) { errno = ESRCH; return -1; }
    if (request == PTRACE_ATTACH) { t->traced = t->pending = t->flag = 1; t->attached++; t->since = clock_ms; return 0; }
    if (!t->traced || !t->stopped) { errno = ESRCH; return -1; }
    if (request == PTRACE_DETACH) { end_pause(t); t->traced = t->stopped = t->flag = 0; return 0; }
    abort();
}
static pid_t fake_waitpid(pid_t tid, int *status, int flags) {
    struct thread *t = find(tid);
    (void)flags;
    if (!t || !t->traced) { errno = ECHILD; return -1; }
    if (t->stopped || !t->pending || clock_ms - t->since < t->from || t->kind == KERNEL) return 0;
    t->pending = 0;
    if (t->kind == LEAVES) { t->gone = 1; t->traced = 0; *status = 0; return tid; }
    t->stopped = 1;
    if (t == th) stopped_at = clock_ms;
    *status = SIGSTOP << 8 | 0177;
    return tid;
}
static int fake_kill(pid_t pid, int sig) { if (pid != 158 || sig != SIGCONT) abort(); for (int i = 0; i < count; i++) th[i].pending = 0; return 0; }
static int fake_usleep(unsigned us) { clock_ms += us / 1e3; return 0; }
static int fake_clock(int id, struct timespec *t) { (void)id; t->tv_sec = clock_ms / 1e3; t->tv_nsec = (clock_ms - t->tv_sec * 1e3) * 1e6; return 0; }

static int next_entry;
static struct dirent entry;
static DIR *fake_opendir(const char *path) { if (strcmp(path, "/proc/158/task")) abort(); next_entry = 0; return (DIR *)&next_entry; }
static struct dirent *fake_readdir(DIR *d) {
    (void)d;
    while (next_entry < count && !here(&th[next_entry])) next_entry++;
    if (next_entry == count) return NULL;
    snprintf(entry.d_name, sizeof(entry.d_name), "%d", th[next_entry++].tid);
    return &entry;
}
static int fake_closedir(DIR *d) { (void)d; return 0; }
static FILE *fake_fopen(const char *path, const char *mode) {
    static char text[8][256];
    static int slot;
    int tid;
    char leaf[16], *b = text[slot = (slot + 1) % 8];
    if (sscanf(path, "/proc/158/task/%d/%15s", &tid, leaf) != 2) abort();
    struct thread *t = find(tid);
    if (!here(t)) return NULL;
    double ms = clock_ms - t->since;
    char state = t->stopped ? 't' : t->kind == KERNEL && t->flag ? (ms >= t->from && ms < t->to ? 'R' : 'D') : 'S';
    if (!strcmp(leaf, "comm")) snprintf(b, 256, "%s\n", t->name);
    else if (!strcmp(leaf, "stat")) snprintf(b, 256, "%d (%s) %c 1 158 1 0 -1 4194368 11 0 0 0 %lu 7 0 0 20 0 176 0 9 0 0", tid, t->name, state, t->utime);
    else abort();
    return fmemopen(b, strlen(b), mode);
}

#define ptrace(r, p, a, d) fake_ptrace(r, p, (void *)(uintptr_t)(a), (void *)(uintptr_t)(d))
#define waitpid fake_waitpid
#define kill fake_kill
#define usleep fake_usleep
#define clock_gettime fake_clock
#define opendir fake_opendir
#define readdir fake_readdir
#define closedir fake_closedir
#define fopen fake_fopen
#define main guard_main
#include GUARD_SOURCE
#undef main

static struct thread *add(int tid, const char *name, enum kind kind, double from, double to) {
    th[count] = (struct thread){.tid = tid, .name = name, .kind = kind, .from = from, .to = to};
    return &th[count++];
}
int main(int argc, char **argv) {
    const char *is = argc > 1 ? argv[1] : "";
    int odd = !strcmp(is, "main-stuck");
    add(158, !strcmp(is, "main-named-level") ? LEVEL : "im.elf", odd ? KERNEL : STOPS, odd ? 0 : 2, 0);
    for (int i = 0; i < 40; i++) add(200 + i, "ui_thread", STOPS, i % 5, 0)->utime = 3000;
    if (!strcmp(is, "normal") || odd) add(398, LEVEL, KERNEL, 0, 0);
    else if (!strcmp(is, "awake-at-the-look")) add(398, LEVEL, KERNEL, 1990, 2100);
    else if (!strcmp(is, "other-thread-awake")) add(398, "another_kernel_", KERNEL, 1990, 2100);
    else if (!strcmp(is, "never-asleep")) add(398, "another_kernel_", KERNEL, 0, 1e9);
    else if (!strcmp(is, "borrowed-name")) add(398, LEVEL, STOPS, 3, 0)->utime = 5000;
    else if (!strcmp(is, "two-of-them")) { add(398, LEVEL, KERNEL, 0, 0); add(399, LEVEL, KERNEL, 0, 0); }
    else if (!strcmp(is, "one-leaves")) { add(398, LEVEL, KERNEL, 0, 0); add(500, "short_lived", LEAVES, 3, 0); }
    else if (!strcmp(is, "one-comes")) { add(398, LEVEL, KERNEL, 0, 0); add(500, "newcomer", COMES, 1, 0); }
    else if (strcmp(is, "main-named-level")) return 9;
    strcpy(proc_dir, "/proc/158");
    double begin = clock_ms;
    int result = freeze(), frozen = 0, wrong = 0;
    for (int i = 0; i < count; i++) if (here(&th[i])) { frozen += th[i].stopped; if (!result && !th[i].stopped && !(th[i].kind == KERNEL)) wrong++; }
    int released = result ? 0 : resume(), left = 0;
    for (int i = 0; i < count; i++) if (here(&th[i])) left += th[i].stopped || th[i].pending;
    printf("END result=%d released=%d frozen=%d not_frozen=%d left_stopped=%d paused=%.0f time=%.0f level_touched=%d\n",
           result, released, frozen, wrong, left, paused, clock_ms - begin, find(398) ? find(398)->attached : -1);
    return 0;
}
"""


class Freeze(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        (cls.root / "harness.c").write_text(HARNESS)
        for name, source in SOURCES.items():
            subprocess.run(["cc", "-w", "-O1", "-DMLV2_TARGET_ILCE7M3=1", f'-DGUARD_SOURCE="{source}"', str(cls.root / "harness.c"),
                            "-o", str(cls.root / name)], check=True)

    def run_case(self, build: str, case: str) -> dict:
        done = subprocess.run([str(self.root / build), case], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done)
        self.said = done.stdout
        end = {key: int(value) for key, value in (one.split("=") for one in self.said.splitlines()[-1].split()[1:])}
        self.assertEqual(end["left_stopped"], 0, self.said)  # whatever happens, the camera's program goes on
        self.assertEqual(end["not_frozen"], 0, self.said)
        return end

    def test_only_the_freeze_differs(self):
        tails = [source.read_text().split("static int readmem(")[1] for source in SOURCES.values()]
        self.assertEqual(*tails)
        self.assertIn("poke(plan[i].addr", tails[0])

    def test_normal(self):
        author, variant = self.run_case("author", "normal"), self.run_case("variant", "normal")
        self.assertEqual((author["result"], variant["result"], variant["released"]), (0, 0, 0))
        self.assertGreater(author["paused"], 1990)
        self.assertLess(variant["paused"], 20)
        self.assertEqual((author["level_touched"], variant["level_touched"]), (1, 0))

    def test_awake_at_the_look(self):
        """The fault: MLV2_RESULT=-92 although nothing is wrong."""
        self.assertEqual(self.run_case("author", "awake-at-the-look")["result"], -92)
        self.assertRegex(self.said, r"FREEZE_STUCK tid=398 state=R\nRESUME_STUCK tid=398\nRESUME_PARKED tid=398 state=D .*\n"
                                    r"RESUME count=41 late=0 result=-92\nFREEZE_RETRY attempt=1 result=-92\n")
        self.assertEqual(self.run_case("variant", "awake-at-the-look")["result"], 0)

    def test_another_thread_like_it(self):
        self.assertEqual(self.run_case("author", "other-thread-awake")["result"], -92)
        self.assertEqual(self.run_case("variant", "other-thread-awake")["result"], 0)
        self.assertRegex(self.said, r"FREEZE_PARKED tid=398 state=D looks=\d\d")

    def test_refusals_stay(self):
        """A thread that never sleeps, and a main thread that does not stop: still refused, nothing left stopped."""
        for case in "never-asleep", "main-stuck":
            for build in SOURCES:
                with self.subTest(case=case, build=build):
                    self.assertEqual(self.run_case(build, case)["result"], -92)

    def test_the_name_alone_is_not_enough(self):
        self.assertEqual(self.run_case("variant", "borrowed-name"), {**self.run_case("variant", "borrowed-name"), "result": 0,
                                                                     "frozen": 42, "level_touched": 1})
        end = self.run_case("variant", "two-of-them")
        self.assertEqual((end["result"], end["level_touched"]), (0, 0))
        self.assertIn("FREEZE_PARKED tid=399 state=D looks=1", self.said)
        self.assertEqual(self.run_case("variant", "main-named-level")["frozen"], 41)

    def test_threads_that_come_and_go(self):
        """Both guards mean to try again when the list of threads changes. The author's cannot if a thread ends: it is unable
        to let go of the level thread cleanly at that point, so this is a second way to a -92 for no reason."""
        for build, case, result in (("author", "one-leaves", -92), ("variant", "one-leaves", 0),
                                    ("author", "one-comes", 0), ("variant", "one-comes", 0)):
            with self.subTest(build=build, case=case):
                self.assertEqual(self.run_case(build, case)["result"], result)
                self.assertIn(f"FREEZE_RETRY attempt=1 result={result or -95}", self.said)


class Build(unittest.TestCase):
    def test_binaries_come_from_the_sources(self):
        """The author's guard comes out byte for byte, so the compiler is the same and only the source differs."""
        if subprocess.run([sys.executable, "-c", "import ziglang"], capture_output=True).returncode:
            self.skipTest("ziglang is not installed in this Python")
        with tempfile.TemporaryDirectory() as folder:
            for name, source in SOURCES.items():
                out = Path(folder) / name
                subprocess.run([sys.executable, "-m", "ziglang", "cc", *BUILD, str(source), "-o", str(out)], check=True)
                self.assertEqual(*(hashlib.sha256(one.read_bytes()).hexdigest() for one in (out, BINARIES[name])))


if __name__ == "__main__":
    unittest.main()
