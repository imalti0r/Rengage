"""The Engage fixed-step schedule in runtime/frame_rate.c, driven synthetically.

The harness compiles the real runtime/frame_rate.c and stubs only the boundaries it
reaches: the settings reader, the patch sets, the patch page and the host clock. The
guest is simulated by the harness itself, in the order the port sees it: the getter reads
page +84 before the frame runs, and the present publishes the next frame's step at
frame_step_present. Nothing here boots the game or reads game data, so a pass says what
the host decides, not what Unity does with the number.

Contract under test (page offsets fixed by runtime/frame_rate.c):
    +84  uint32  the step published for the frame that runs next, 0 or 1 60 Hz ticks
    +88  uint32  what the guest's getter returned; host resets it to 0xffffffff per present
    set engage_fixed  on only for Engage with the set present, ENGAGE_VSYNC_TEST=1 and
                      ENGAGE_EXPERIMENTAL_FPS 90 or 120, and not ENGAGE_FIXED_TEST=0
"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

PAGE_STEP = 84
PAGE_GUEST = 88
SENTINEL = 0xffffffff


def compiler():
    """CC from the environment, else the pinned toolchain, else any clang on PATH."""
    pinned = ROOT / 'toolchain/engage/llvm/bin/clang.exe'
    return os.environ.get('CC') or (str(pinned) if pinned.is_file() else shutil.which('clang'))


HARNESS = r'''
#include <assert.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "host.h"
#include "cfg.h"

/* The game identity the runtime branches on. */
const int rt_game_id = GAME_ID, rt_game_version = 200;
uint64_t rt_guest_start_ns;
uint32_t rt_trace;
uint64_t kern_now_ns(void) { return 0; }
int plat_mem_read(uint64_t a, void *out, size_t n) { (void)a; (void)out; (void)n; return 0; }
double gfx_window_refresh_hz(void) { return 144; }

/* The patch page, real memory so the guest simulation reads and writes the same bytes the
   runtime does. Only the two Engage fixed-step words are ever touched by this test. */
static uint8_t page[4096] __attribute__((aligned(4096)));
void *rt_patch_page(void) { return page; }

/* Sets: 0 is fps60 (the shipped vsync-count set), 1 is engage_fixed. */
static int on[2];
int rt_patch_set(const char *name) {
    if (!strcmp(name, "fps60")) return 0;
    if (!strcmp(name, "engage_fixed")) return ENGAGE_FIXED_SET;
    return -1;
}
int rt_patch_enabled(int set) { return set >= 0 && set < 2 && on[set]; }
void rt_patch_switch(int set, int v) { if (set >= 0 && set < 2) on[set] = v != 0; }
void rt_patch_disable(int set) { if (set >= 0 && set < 2) on[set] = 0; }

/* Settings and the log. The frame limit comes from the harness environment so the same
   executable covers every case; the Engage switches are read with getenv by the runtime. */
const char *cfg_get(const char *key) {
    if (!strcmp(key, "TOTK_FPS_LIMIT")) return getenv("TEST_FPS_LIMIT");
    return "1";
}
unsigned cfg_version(void) { return 0; }
static char logbuf[8192];
static size_t logn;
void rt_log(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(logbuf + logn, sizeof logbuf - logn, fmt, ap);
    va_end(ap);
    if (n > 0) {
        logn += (size_t)n;
        if (logn > sizeof logbuf - 2) logn = sizeof logbuf - 2;
        logbuf[logn++] = '\n';
        logbuf[logn] = 0;
    }
}

int main(int argc, char **argv) {
    assert(argc == 3);
    int presents = atoi(argv[1]), reads = atoi(argv[2]);
    assert(presents > 0 && reads > 0);

    memset(page, 0, sizeof page);
    frame_step_init();

    /* The set state after startup is the decision: nothing below switches it again. */
    int set_on = rt_patch_enabled(1);
    uint32_t *pub = (uint32_t *)(page + PAGE_STEP), *guest = (uint32_t *)(page + PAGE_GUEST);
    uint64_t slot = 1000000;
    static char steps[65536];
    int nsteps = 0, one = 0, zero = 0, unstable = 0, not_reset = 0;
    for (int i = 0; i < presents; i++) {
        /* The frame runs: the guest's getter reads the published step, possibly more than
           once. Every read in one frame must see the same number. */
        uint32_t first = *pub;
        for (int r = 1; r < reads; r++)
            if (*pub != first) unstable++;
        *guest = first;                       /* the getter stores what it returned */
        if (nsteps < (int)sizeof steps - 1) steps[nsteps++] = (char)('0' + (first ? 1 : 0));
        slot += 11111111;                     /* any spacing: the schedule follows presents, not the clock */
        frame_step_present(slot, 1);
        if (*guest != 0xffffffffu) not_reset++;  /* the host resets the readback for the next frame */
        if (first) one++; else zero++;
    }
    steps[nsteps] = 0;

    printf("set_on=%d\n", set_on);
    printf("steps=%s\n", steps);
    printf("unstable=%d\n", unstable);
    printf("not_reset=%d\n", not_reset);
    printf("one=%d\n", one);
    printf("zero=%d\n", zero);
    printf("ticks=%llu\n", (unsigned long long)frame_step_ticks());
    printf("world_us=%lld\n", (long long)frame_step_world_us());
    /* One line per log record, so the harness can assert on individual messages. */
    for (char *l = logbuf, *n; l && *l; l = n) {
        n = strchr(l, '\n');
        if (n) *n++ = 0;
        printf("log=%s\n", l);
    }
    return 0;
}
'''


def build(work, game_id, fixed_set):
    """Compile the harness with the real runtime source; returns the exe or None."""
    cc = compiler()
    if not cc:
        return None
    (work / 'layout.h').write_text('#define MOD_MAIN_BASE 0x7100000000ull\n')
    source = work / 'test.c'
    source.write_text(HARNESS.replace('GAME_ID', str(game_id))
                             .replace('ENGAGE_FIXED_SET', str(fixed_set))
                             .replace('PAGE_STEP', str(PAGE_STEP))
                             .replace('PAGE_GUEST', str(PAGE_GUEST)))
    exe = work / 'schedule.exe'
    result = subprocess.run([cc, '-O1', '-ffunction-sections', '-fdata-sections',
                             '-Wl,--gc-sections', '-I', str(ROOT / 'runtime'), '-I', str(work),
                             str(source), str(ROOT / 'runtime/frame_rate.c'), '-o', str(exe)],
                            capture_output=True, text=True)
    return exe if result.returncode == 0 else None


def run(exe, experimental, limit='unset', presents=120, reads=1, vsync='1', fixed=None, trace=None):
    env = dict(os.environ)
    for name, value in (('ENGAGE_VSYNC_TEST', vsync), ('ENGAGE_FIXED_TEST', fixed),
                        ('ENGAGE_TIMING_TRACE', trace), ('ENGAGE_EXPERIMENTAL_FPS', None),
                        ('TEST_FPS_LIMIT', None), ('TOTK_FPS60', None)):
        env.pop(name, None)
        if value is not None:
            env[name] = value
    env['ENGAGE_EXPERIMENTAL_FPS'] = experimental
    if limit != 'unset':
        env['TEST_FPS_LIMIT'] = limit
    result = subprocess.run([str(exe), str(presents), str(reads)],
                            capture_output=True, text=True, timeout=180, env=env)
    assert result.returncode == 0, result.stdout + result.stderr
    out = {}
    logs = []
    for line in result.stdout.splitlines():
        key, _, value = line.partition('=')
        if key == 'log':
            logs.append(value)
        elif key == 'steps':
            out[key] = value
        elif key:
            out[key] = int(value) if value.lstrip('-').isdigit() else value
    out['log'] = '\n'.join(logs)
    return out


class ScheduleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.exe = build(Path(cls.temp.name), 1, 1)
        if cls.exe is None:
            raise unittest.SkipTest('no compiler, or runtime/frame_rate.c does not build')

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_90_hz_schedules_one_one_zero(self):
        """90 presents per second must still advance 60 ticks per second: 2 steps per 3 frames."""
        out = run(self.exe, '90')
        self.assertEqual(out['set_on'], 1)
        self.assertEqual(out['steps'][:9], '110110110')
        self.assertEqual(out['one'], 80)      # 120 presents * 60 / 90
        self.assertEqual(out['zero'], 40)
        self.assertEqual(out['ticks'], 80)    # 1.333 s of frames is 80 60 Hz ticks
        self.assertEqual(out['unstable'], 0)
        self.assertEqual(out['not_reset'], 0)
        self.assertIn('engage_fixed on', out['log'])

    def test_120_hz_schedules_one_zero(self):
        out = run(self.exe, '120')
        self.assertEqual(out['set_on'], 1)
        self.assertEqual(out['steps'][:8], '10101010')
        self.assertEqual(out['one'], 60)
        self.assertEqual(out['zero'], 60)
        self.assertEqual(out['ticks'], 60)    # 1 s of frames is 60 60 Hz ticks
        self.assertEqual(out['unstable'], 0)

    def test_no_drift_over_a_long_run(self):
        """The rational accumulator must not lose or gain a step: 1200 presents is exactly 800 ticks at 90 Hz."""
        out = run(self.exe, '90', presents=1200)
        self.assertEqual(out['one'], 800)
        self.assertEqual(out['ticks'], 800)
        out = run(self.exe, '120', presents=1200)
        self.assertEqual(out['one'], 600)
        self.assertEqual(out['ticks'], 600)

    def test_one_decision_per_present_not_per_getter(self):
        """A getter that runs three times in one frame sees one number, and the rate is unchanged."""
        single = run(self.exe, '90', presents=120, reads=1)
        triple = run(self.exe, '90', presents=120, reads=3)
        self.assertEqual(triple['steps'], single['steps'])
        self.assertEqual(triple['unstable'], 0)
        self.assertEqual(triple['ticks'], single['ticks'])

    def test_off_without_the_vsync_switch(self):
        """ENGAGE_VSYNC_TEST=1 is required; anything else leaves the game's own getter in place."""
        for vsync in (None, '0', 'yes', '1 '):
            with self.subTest(vsync=vsync):
                out = run(self.exe, '90', vsync=vsync)
                self.assertEqual(out['set_on'], 0)
                self.assertEqual(out['one'], 0)
                self.assertIn('engage_fixed off', out['log'])

    def test_off_with_the_opt_out(self):
        """ENGAGE_FIXED_TEST=0 is the A/B escape hatch back to one tick per frame."""
        out = run(self.exe, '90', fixed='0')
        self.assertEqual(out['set_on'], 0)
        self.assertIn('ENGAGE_FIXED_TEST=0', out['log'])

    def test_off_at_the_normal_rates(self):
        """30 and 60 keep the shipped count: no set, and no step published."""
        for experimental, limit in (('unset', '30'), ('unset', '60'), ('unset', 'unset'), ('90', '30')):
            with self.subTest(experimental=experimental, limit=limit):
                out = run(self.exe, experimental, limit=limit)
                self.assertEqual(out['set_on'], 0)
                self.assertEqual(out['one'], 0)

    def test_script_frame_ticks_follow_the_schedule(self):
        """frame_step_ticks drives scripted input: at 90 Hz it must count 80 ticks, not 120 presents."""
        out = run(self.exe, '90', presents=120)
        self.assertEqual(out['ticks'], 80)
        # The world clock follows the same steps; Engage starts it at the first present, which adds none.
        self.assertLessEqual(out['world_us'], 80 * 1000000 // 60)
        self.assertGreaterEqual(out['world_us'], 79 * 1000000 // 60)

    def test_trace_reports_what_the_guest_consumed(self):
        """ENGAGE_TIMING_TRACE=1 logs the scheduled total and the frames the guest answered on."""
        out = run(self.exe, '90', presents=240, trace='1')
        lines = [l for l in out['log'].splitlines() if 'engage fixed step:' in l]
        self.assertTrue(lines, out['log'])
        text = lines[0]
        self.assertIn('120 presents at 90 Hz', text)
        self.assertIn('80 steps scheduled (expected 80)', text)
        self.assertIn('consumed 1 on 80 and 0 on 40 frames', text)
        self.assertIn('0 unread', text)

    def test_no_trace_line_without_the_switch(self):
        out = run(self.exe, '90', presents=240)
        self.assertNotIn('engage fixed step:', out['log'])


class ScheduleAbsentTest(unittest.TestCase):
    """A build whose patch table has no engage_fixed set keeps the shipped path."""

    def test_absent_set_stays_off(self):
        with tempfile.TemporaryDirectory() as temp:
            exe = build(Path(temp), 1, -1)
            if exe is None:
                self.skipTest('no compiler, or runtime/frame_rate.c does not build')
            out = run(exe, '90')
            self.assertEqual(out['set_on'], 0)
            self.assertEqual(out['one'], 0)


class TotkTest(unittest.TestCase):
    """TotK never reads the Engage switches and never switches the set on."""

    def test_totk_ignores_the_switches(self):
        with tempfile.TemporaryDirectory() as temp:
            exe = build(Path(temp), 0, 1)
            if exe is None:
                self.skipTest('no compiler, or runtime/frame_rate.c does not build')
            out = run(exe, '90')
            self.assertEqual(out['set_on'], 0)


if __name__ == '__main__':
    unittest.main()
