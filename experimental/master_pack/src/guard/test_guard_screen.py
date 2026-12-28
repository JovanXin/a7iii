#!/usr/bin/env python3
"""Tests for mlv2_guard_screen.c, the guard that does not touch the thread that draws Sony's screen. Needs no camera.

  ~/a7iii-lab/re_venv/bin/python src/guard/test_guard_screen.py

The author's guard and the new one are compiled for this Mac on top of a simulated Linux with a clock of its own. The simulated
im.elf has the drawing thread (376), the thread that feeds the graphics chip (331) and Sony's driver between them, with its fault:
work that is handed over while 331 is interrupted is forgotten. Everything after the pause, the memory writes included, is the same
text in both files; the first test checks that.
"""
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SOURCES = {"author": HERE / "mlv2_guard.c", "screen": HERE / "mlv2_guard_screen.c"}
BINARIES = {"author": HERE / "guard_ilce7m3", "screen": HERE / "guard_ilce7m3_screen"}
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
#define INFRA "THREAD_INFRA0"

/* STOPS: stops `from` ms after the signal. KERNEL: never stops, asleep (D). AWAKE: never stops, never sleeps. */
enum kind { STOPS, KERNEL, AWAKE };
struct thread { int tid; const char *name, *wchan; enum kind kind; double from; unsigned long runs, pc;
                int traced, pending, stopped, gone, attached; double since, busy_until; };
static struct thread th[120];
static int count;
static double clock_ms = 1000, paused, stopped_at;

static struct thread *find(int tid) { for (int i = 0; i < count; i++) if (th[i].tid == tid) return &th[i]; return NULL; }

/* The driver: 376 hands over a drawing every `every` ms while it runs; 331 needs `work` ms for each. */
static struct thread *chip, *drawer;
static double every, next_draw = 1e18, work = 1, ends_at = 1e18;
static int away, forgotten, drawn;      /* away: 331 was interrupted and is not back in the driver */
static void tick(double ms) {
    double to = clock_ms + ms;
    while (every && next_draw <= to) {
        clock_ms = next_draw > clock_ms ? next_draw : clock_ms;
        if (!drawer->stopped) {
            if (away) forgotten++;
            else { drawn++; chip->runs += 2; chip->busy_until = clock_ms + work; }
        }
        next_draw += every;
    }
    clock_ms = to;
    if (clock_ms >= ends_at && !chip->traced) chip->gone = 1;
    if (away && chip && !chip->traced) away = 0;
}
static void end_pause(struct thread *t) { if (t == th && t->stopped) paused += clock_ms - stopped_at; }

static long fake_ptrace(int request, int tid, void *address, void *data) {
    struct thread *t = find(tid);
    (void)address; (void)data;
    tick(0.05);
    if (!t || t->gone) { errno = ESRCH; return -1; }
    if (request == PTRACE_ATTACH) { t->traced = t->pending = 1; t->attached++; t->since = clock_ms; if (t == chip) away = 1; return 0; }
    if (!t->traced || !t->stopped) { errno = ESRCH; return -1; }
    if (request == PTRACE_DETACH) {
        end_pause(t); t->traced = t->stopped = 0;
        if (t == drawer) next_draw = clock_ms + 0.2;          /* it goes on where it was */
        return 0;
    }
    abort();
}
static pid_t fake_waitpid(pid_t tid, int *status, int flags) {
    struct thread *t = find(tid);
    (void)flags;
    if (!t || !t->traced) { errno = ECHILD; return -1; }
    if (t->stopped || !t->pending || clock_ms - t->since < t->from || t->kind != STOPS) return 0;
    t->pending = 0; t->stopped = 1;
    if (t == th) stopped_at = clock_ms;
    *status = SIGSTOP << 8 | 0177;
    return tid;
}
static int fake_kill(pid_t pid, int sig) { if (pid != 158 || sig != SIGCONT) abort(); for (int i = 0; i < count; i++) th[i].pending = 0; return 0; }
static int fake_usleep(unsigned us) { tick(us / 1e3); return 0; }
static int fake_clock(int id, struct timespec *t) { (void)id; t->tv_sec = clock_ms / 1e3; t->tv_nsec = (clock_ms - t->tv_sec * 1e3) * 1e6; return 0; }

static int next_entry;
static struct dirent entry;
static DIR *fake_opendir(const char *path) { if (strcmp(path, "/proc/158/task")) abort(); next_entry = 0; return (DIR *)&next_entry; }
static struct dirent *fake_readdir(DIR *d) {
    (void)d;
    while (next_entry < count && th[next_entry].gone) next_entry++;
    if (next_entry == count) return NULL;
    snprintf(entry.d_name, sizeof(entry.d_name), "%d", th[next_entry++].tid);
    return &entry;
}
static int fake_closedir(DIR *d) { (void)d; return 0; }
static FILE *fake_fopen(const char *path, const char *mode) {
    static char text[8][600];
    static int slot;
    int tid;
    char leaf[16], *b = text[slot = (slot + 1) % 8];
    if (sscanf(path, "/proc/158/task/%d/%15s", &tid, leaf) != 2) abort();
    struct thread *t = find(tid);
    if (!t || t->gone) return NULL;
    int busy = clock_ms < t->busy_until;
    char state = t->stopped ? 't' : t->kind == AWAKE || busy ? 'R' : t->kind == KERNEL && t->traced ? 'D' : 'S';
    if (t->kind == AWAKE) t->runs++;
    if (!strcmp(leaf, "comm")) snprintf(b, 600, "%s\n", t->name);
    else if (!strcmp(leaf, "wchan")) snprintf(b, 600, "%s", busy ? "0" : t->wchan);
    else if (!strcmp(leaf, "status")) snprintf(b, 600, "Name:\t%s\nState:\t%c\nCpus_allowed:\t3\nvoluntary_ctxt_switches:\t%lu\nnonvoluntary_ctxt_switches:\t%d\n",
                                               t->name, state, t->runs, 7);
    else if (!strcmp(leaf, "stat")) snprintf(b, 600, "%d (%s) %c 1 158 1 0 -1 4194368 11 0 0 0 %d 7 0 0 20 0 176 0 9 562151424 14656 4294967295 32768 52672 1587011072 "
                                             "221527332 %lu 0 0 4096 65536 0 0 0 -1 0 0 0", tid, t->name, state, t->kind == KERNEL ? 0 : 3000, t->pc);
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

static struct thread *add(int tid, const char *name, const char *wchan, enum kind kind, double from) {
    th[count] = (struct thread){.tid = tid, .name = name, .wchan = wchan, .kind = kind, .from = from, .runs = 100, .pc = 0x433e17c};
    return &th[count++];
}
#define IS(x) (!strcmp(is, x))
int main(int argc, char **argv) {
    const char *is = argc > 1 ? argv[1] : "";
    double phase = argc > 2 ? atof(argv[2]) : 0;
    add(158, IS("main-in-the-driver") ? INFRA : "im.elf", IS("main-in-the-driver") ? "sugilite_ioctl" : "osal_rcv_msg_tmo", STOPS, 2);
    for (int i = 0; i < 40; i++) add(200 + i, "ui_thread", "futex_wait_queue_me", STOPS, i % 5);
    for (int i = 0; i < 3; i++) add(310 + i, INFRA, "futex_wait_queue_me", STOPS, 1);
    chip = add(331, INFRA, IS("no-wchan") ? "0" : "sugilite_ioctl", STOPS, 1);
    for (int i = 0; i < 40; i++) add(333 + i, "worker", "futex_wait_queue_me", STOPS, i % 3);
    drawer = add(376, "Appframework", IS("drawer-in-the-driver") ? "sugilite_ioctl" : "osal_wai_sem_tmo", STOPS, 1.5);
    add(398, LEVEL, "osal_rcv_msg_tmo", KERNEL, 0);
    if (IS("drawing")) { every = 3; next_draw = 1000 + phase; }
    else if (IS("long-work")) { every = 3; next_draw = 1000; work = 400; }
    else if (IS("never-rests")) { every = 3; next_draw = 1000; work = 1e9; }
    else if (IS("other-stuck")) add(500, "stubborn", "nowhere", AWAKE, 0);
    else if (IS("other-stuck-drawing")) { add(500, "stubborn", "nowhere", AWAKE, 0); every = 3; next_draw = 1000 + phase; }
    else if (IS("two-in-the-driver")) add(332, INFRA, "sugilite_ioctl", STOPS, 1);
    else if (IS("in-the-way")) chip->pc = (0x155e6000u + 0x582a20u + 4u) | 1u;
    else if (IS("in-the-cave")) chip->pc = 0x05662800u + 100u;
    else if (IS("level-in-the-way")) find(398)->pc = 0x155e6000u + 0x582fd0u + 11u;
    else if (IS("it-ends")) ends_at = 1000 + phase;
    else if (!IS("still") && !IS("no-wchan") && !IS("drawer-in-the-driver") && !IS("main-in-the-driver")) return 9;
    strcpy(proc_dir, "/proc/158");
    double begin = clock_ms;
    int result = freeze(), frozen = 0, running = 0, asleep = clock_ms >= chip->busy_until;
    double rested = clock_ms - (chip->busy_until > begin ? chip->busy_until : begin);
    for (int i = 0; i < count; i++) { frozen += th[i].stopped; if (!result && !th[i].stopped && th[i].kind == STOPS && !th[i].gone) running = running * 1000 + th[i].tid; }
    if (!result) tick(0.5);                                   /* the memory is changed here */
    int released = result ? 0 : resume(), left = 0;
    tick(30);
    for (int i = 0; i < count; i++) left += th[i].stopped || th[i].pending;
    printf("END result=%d released=%d frozen=%d running=%d left_stopped=%d paused=%.0f time=%.0f level_touched=%d screen_touched=%d forgotten=%d drawn=%d asleep=%d rested=%.0f\n",
           result, released, frozen, running, left, paused, clock_ms - begin, find(398)->attached, chip->attached, forgotten, drawn, asleep, rested);
    return 0;
}
"""


class Pause(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        (cls.root / "harness.c").write_text(HARNESS)
        for name, source in SOURCES.items():
            subprocess.run(["cc", "-w", "-O1", "-DMLV2_TARGET_ILCE7M3=1", f'-DGUARD_SOURCE="{source}"', str(cls.root / "harness.c"),
                            "-o", str(cls.root / name)], check=True)

    def run_case(self, build, case, phase=0.0):
        done = subprocess.run([str(self.root / build), case, str(phase)], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done)
        self.said = done.stdout
        end = {key: int(value) for key, value in (one.split("=") for one in self.said.splitlines()[-1].split()[1:])}
        self.assertEqual(end["left_stopped"], 0, self.said)          # whatever happens, the camera's program goes on
        return end

    def test_the_writes_are_the_authors(self):
        tails = [source.read_text().split("static int readmem(")[1] for source in SOURCES.values()]
        self.assertEqual(*tails)
        self.assertIn("poke(plan[i].addr", tails[0])

    def test_still_screen(self):
        author, new = self.run_case("author", "still"), self.run_case("screen", "still")
        self.assertEqual((author["result"], author["running"], author["screen_touched"]), (0, 0, 1))
        self.assertEqual({k: new[k] for k in ("result", "released", "running", "screen_touched", "level_touched")},
                         {"result": 0, "released": 0, "running": 331, "screen_touched": 0, "level_touched": 0})
        self.assertGreater(author["paused"], 1990)
        self.assertLess(new["paused"], 100)
        self.assertRegex(self.said, r"^SCREEN tid=331 left out of the pause \(seen 8 of 8 times\)\nSCREEN tid=331 sleeps, pc=0433e17c\n"
                                    r"FREEZE threads=85 attempt=1 skiplevel screen=331\nSCREEN tid=331 ran 0 times during the change, state=S\n"
                                    r"LEVEL tid=398 ran 0 times during the change, state=S\nRESUME count=85 late=0 result=0\n")

    def test_no_drawing_is_forgotten(self):
        """The fault: the author's guard makes the driver forget a drawing at every moment tried, the new one never."""
        for phase in range(40):
            with self.subTest(phase=phase / 13):
                self.assertGreater(self.run_case("author", "drawing", phase / 13)["forgotten"], 0)
                new = self.run_case("screen", "drawing", phase / 13)
                self.assertEqual((new["result"], new["forgotten"], new["screen_touched"]), (0, 0, 0), self.said)
                self.assertGreater(new["drawn"], 5)
                self.assertIn("ran 0 times during the change, state=S", self.said)

    def test_busy_all_the_time(self):
        """Hardly ever seen in the driver, because it always has work: still left out."""
        self.assertEqual(self.run_case("screen", "long-work")["screen_touched"], 0)
        self.assertRegex(self.said, r"left out of the pause \(seen 1 of \d\d\d times\)")

    def test_waits_until_it_sleeps(self):
        end = self.run_case("screen", "long-work")
        self.assertEqual((end["result"], end["asleep"], end["forgotten"]), (0, 1, 0), self.said)
        self.assertGreaterEqual(end["rested"], 49)     # two clocks, each cut to whole milliseconds

    def test_never_rests(self):
        end = self.run_case("screen", "never-rests")
        self.assertEqual((end["result"], end["screen_touched"], end["forgotten"]), (-96, 0, 0), self.said)
        self.assertEqual(self.said.count("does not come to rest"), 8)

    def test_time_out_in_the_middle(self):
        """Another thread does not stop: refused as before, everybody goes on, no drawing forgotten."""
        self.assertEqual(self.run_case("author", "other-stuck")["result"], -92)
        self.assertGreater(self.run_case("author", "other-stuck-drawing")["forgotten"], 0)
        for phase in range(6):
            end = self.run_case("screen", "other-stuck-drawing", phase / 2)
            self.assertEqual((end["result"], end["screen_touched"], end["forgotten"], end["frozen"]), (-92, 0, 0, 0), self.said)

    def test_in_doubt_like_the_author(self):
        """Not sure which thread it is: nothing is left out, the load goes on as with the author's guard."""
        for case, says in ("no-wchan", "SCREEN not found in "), ("two-in-the-driver", "SCREEN two threads in the driver, 331 and 332"):
            with self.subTest(case=case):
                end = self.run_case("screen", case)
                self.assertEqual((end["result"], end["running"], end["screen_touched"]), (0, 0, 1), self.said)
                self.assertIn(says, self.said)
                self.assertIn("screen=0\n", self.said)

    def test_only_the_right_name(self):
        for case in "drawer-in-the-driver", "main-in-the-driver":
            with self.subTest(case=case):
                self.assertEqual((self.run_case("screen", case)["running"], self.said.count("two threads")), (331, 0), self.said)

    def test_program_counter(self):
        for case, who in ("in-the-way", "SCREEN tid=331"), ("in-the-cave", "SCREEN tid=331"), ("level-in-the-way", "LEVEL tid=398"):
            with self.subTest(case=case):
                self.assertEqual(self.run_case("screen", case)["result"], -96)
                self.assertRegex(self.said, who + r" pc=[0-9a-f]{8} is in the way")

    def test_it_ends(self):
        """It ends at any moment of the first 150 ms: the second attempt goes through."""
        for phase in range(0, 150, 7):
            with self.subTest(phase=phase):
                self.assertEqual(self.run_case("screen", "it-ends", phase)["result"], 0, self.said)

    def test_no_word_the_mac_loader_takes_for_trouble(self):
        self.run_case("screen", "still")
        self.assertIsNone(re.search(r"refus|reject|err|fail|bad|stuck", self.said, re.I))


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
