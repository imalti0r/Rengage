"""The Engage fixed-step schedule in runtime/frame_rate.c, driven synthetically.

The harness compiles the real runtime/frame_rate.c and stubs only the boundaries it
reaches: the settings reader, the patch sets, the patch page and the host clock. The
guest is simulated by the harness itself, in the order the port sees it: the frame reads
page +84 (possibly several times), the tail-branch site stores the value at +88 and the
call site stores it at +120, then the present runs with an explicit host-clock time and
the host resets both readback words to 0xffffffff. Nothing here boots the game or reads
game data, so a pass says what the host decides, not what Unity does with the number.

Contract under test (page offsets fixed by runtime/frame_rate.c):
    +84  uint32  the step published for the frame that runs next, 0, 1 or 2 60 Hz ticks
    +88  uint32  what the tail-branch getter returned; host resets it to 0xffffffff per present
    +120 uint32  what the call-site getter returned; host resets it to 0xffffffff per present
    set engage_fixed  on only for Engage with the set present and a 90 or 120 rate
                      (from TOTK_FPS_LIMIT, or ENGAGE_EXPERIMENTAL_FPS with
                      ENGAGE_VSYNC_TEST=1), and not ENGAGE_FIXED_TEST=0
"""
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

PAGE_STEP = 84
PAGE_GUEST = 88
PAGE_GUEST2 = 120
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
const int rt_game_id = @GAME_ID@, rt_game_version = 200;
uint64_t rt_guest_start_ns;
uint32_t rt_trace;

/* Controllable host clock: the harness sets host_ns before every present. */
static uint64_t host_ns;
uint64_t kern_now_ns(void) { return host_ns; }
int plat_mem_read(uint64_t a, void *out, size_t n) { (void)a; (void)out; (void)n; return 0; }
double gfx_window_refresh_hz(void) { return 144; }

/* The patch page, real memory so the guest simulation reads and writes the same bytes the
   runtime does. Only the Engage fixed-step and movement words are touched by this test. */
static uint8_t page[4096] __attribute__((aligned(4096)));
void *rt_patch_page(void) { return page; }

/* Sets: 0 is fps60 (the shipped vsync-count set), 1 is engage_fixed, 2 is engage_motion. */
static int on[3];
int rt_patch_set(const char *name) {
    if (!strcmp(name, "fps60")) return 0;
    if (!strcmp(name, "engage_fixed")) return @FIXED_SET@;
    if (!strcmp(name, "engage_motion")) return @MOTION_SET@;
    return -1;
}
int rt_patch_enabled(int set) { return set >= 0 && set < 3 && on[set]; }
void rt_patch_switch(int set, int v) { if (set >= 0 && set < 3) on[set] = v != 0; }
void rt_patch_disable(int set) { if (set >= 0 && set < 3) on[set] = 0; }

/* Settings and the log. The frame limit comes from the harness environment so the same
   executable covers every case; the Engage switches are read with getenv by the runtime. */
const char *cfg_get(const char *key) {
    if (!strcmp(key, "TOTK_FPS_LIMIT")) return getenv("TEST_FPS_LIMIT");
    return "1";
}
unsigned cfg_version(void) { return 0; }
static char logbuf[65536];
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
    assert(argc == 2);
    FILE *f = fopen(argv[1], "rb");
    assert(f);
    int32_t n = 0;
    assert(fread(&n, sizeof n, 1, f) == 1 && n >= 0);

    memset(page, 0, sizeof page);
    frame_step_init();

    /* The set state after startup is the decision: nothing below switches it again. */
    int set_on = rt_patch_enabled(1);
    uint32_t *pub = (uint32_t *)(page + @PAGE_STEP@), *guest = (uint32_t *)(page + @PAGE_GUEST@),
             *guest2 = (uint32_t *)(page + @PAGE_GUEST2@);
    static char steps[140000];
    int nsteps = 0, unstable = 0, not_reset = 0, bad = 0;
    int zero = 0, one = 0, two = 0;
    unsigned long long consumed = 0, after_first = 0, published_sum = 0;
    uint32_t last_pub = *pub;
    uint64_t display = 16666667;
    for (int32_t i = 0; i < n; i++) {
        int64_t now;
        uint8_t flags[4];
        assert(fread(&now, sizeof now, 1, f) == 1 && fread(flags, 4, 1, f) == 1);
        int reads = flags[0], tail = flags[1], call = flags[2];
        /* The frame runs: the guest's getter reads the published step, possibly more than
           once. Every read in one frame must see the same number. */
        uint32_t first = *pub;
        for (int r = 1; r < reads; r++)
            if (*pub != first) unstable++;
        if (reads > 0) {
            if (tail) *guest = first;      /* the tail-branch site stores what it returned */
            if (call) *guest2 = first;     /* the call site stores what it returned */
        }
        if (first > 2) bad++;
        if (first == 0) zero++; else if (first == 1) one++; else if (first == 2) two++;
        consumed += first;
        if (i > 0) after_first += first;
        if (nsteps < (int)sizeof steps - 1) steps[nsteps++] = (char)('0' + (first <= 9 ? first : 9));
        host_ns = (uint64_t)now;
        display += 16666667;
        frame_step_present(display, 1);
        if (*guest != 0xffffffffu || *guest2 != 0xffffffffu) not_reset++;
        last_pub = *pub;
        published_sum += *pub;
    }
    steps[nsteps] = 0;
    fclose(f);

    printf("set_on=%d\n", set_on);
    printf("steps=%s\n", steps);
    printf("unstable=%d\n", unstable);
    printf("not_reset=%d\n", not_reset);
    printf("bad=%d\n", bad);
    printf("zero=%d\n", zero);
    printf("one=%d\n", one);
    printf("two=%d\n", two);
    printf("consumed=%llu\n", consumed);
    printf("after_first=%llu\n", after_first);
    printf("published_sum=%llu\n", published_sum);
    printf("last_pub=%u\n", last_pub);
    printf("ticks=%llu\n", (unsigned long long)frame_step_ticks());
    printf("world_us=%lld\n", (long long)frame_step_world_us());
    /* The movement delta words written before the first frame: page +76 speed/turn, +80 accel. */
    float speed_delta = 0, accel_delta = 0;
    memcpy(&speed_delta, page + 76, 4);
    memcpy(&accel_delta, page + 80, 4);
    printf("speed_delta=%.6f\n", (double)speed_delta);
    printf("accel_delta=%.6f\n", (double)accel_delta);
    /* One line per log record, so the harness can assert on individual messages. */
    for (char *l = logbuf, *nxt; l && *l; l = nxt) {
        nxt = strchr(l, '\n');
        if (nxt) *nxt++ = 0;
        printf("log=%s\n", l);
    }
    return 0;
}
'''


def build(work, game_id, fixed_set, motion_set=1):
    """Compile the harness with the real runtime source; returns the exe or None."""
    cc = compiler()
    if not cc:
        return None
    (work / 'layout.h').write_text('#define MOD_MAIN_BASE 0x7100000000ull\n')
    source = work / 'test.c'
    source.write_text(HARNESS.replace('@GAME_ID@', str(game_id))
                             .replace('@FIXED_SET@', str(fixed_set))
                             .replace('@MOTION_SET@', str(motion_set))
                             .replace('@PAGE_STEP@', str(PAGE_STEP))
                             .replace('@PAGE_GUEST@', str(PAGE_GUEST))
                             .replace('@PAGE_GUEST2@', str(PAGE_GUEST2)))
    exe = work / 'schedule.exe'
    result = subprocess.run([cc, '-O1', '-ffunction-sections', '-fdata-sections',
                             '-Wl,--gc-sections', '-I', str(ROOT / 'runtime'), '-I', str(work),
                             str(source), str(ROOT / 'runtime/frame_rate.c'), '-o', str(exe)],
                            capture_output=True, text=True)
    return exe if result.returncode == 0 else None


RECORD = struct.Struct('<qBBBB')


def write_script(path, frames):
    """frames: list of (now_ns, reads, tail_store, call_store)."""
    with open(path, 'wb') as f:
        f.write(struct.pack('<i', len(frames)))
        for now, reads, tail, call in frames:
            f.write(RECORD.pack(now, reads, tail, call, 0))


def run(exe, work, frames, experimental='90', limit='unset', vsync='1', fixed=None, trace=None):
    script = Path(work) / 'script.bin'
    write_script(script, frames)
    env = dict(os.environ)
    for name, value in (('ENGAGE_VSYNC_TEST', vsync), ('ENGAGE_FIXED_TEST', fixed),
                        ('ENGAGE_TIMING_TRACE', trace), ('ENGAGE_EXPERIMENTAL_FPS', None),
                        ('TEST_FPS_LIMIT', None), ('TOTK_FPS60', None)):
        env.pop(name, None)
        if value is not None:
            env[name] = value
    if experimental is not None:
        env['ENGAGE_EXPERIMENTAL_FPS'] = experimental
    if limit != 'unset':
        env['TEST_FPS_LIMIT'] = limit
    result = subprocess.run([str(exe), str(script)],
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
            try:
                out[key] = int(value)
            except ValueError:
                try:
                    out[key] = float(value)
                except ValueError:
                    out[key] = value
    out['log'] = '\n'.join(logs)
    out['logs'] = logs
    return out


def cadence_times(fps, seconds, start=0):
    """Times of frames at a steady fps from start to start + seconds inclusive."""
    n = int(round(fps * seconds))
    return [start + int(round(i * 1_000_000_000 / fps)) for i in range(n + 1)]


def plain(times, reads=1, tail=1, call=1):
    return [(t, reads, tail, call) for t in times]


def trace_lines(out):
    return [l for l in out['logs'] if l.startswith('engage fixed step:')]


TRACE_RE = re.compile(
    r'engage fixed step: measured ([0-9.]+) s wall over (\d+) presents at (\d+) Hz; '
    r'scheduled (\d+) steps published \(60 Hz ticks\), (\d+) ticks due for that measured wall time, '
    r'(\d+) ticks discarded by the 2-tick cap, (\d+) gaps totalling ([0-9.]+) s measured; '
    r'guest-observed \+88 0/1/2/unread (\d+)/(\d+)/(\d+)/(\d+), '
    r'\+120 0/1/2/unread (\d+)/(\d+)/(\d+)/(\d+); movement factor in effect '
    r'\(scheduled, page \+76/\+80\) speed ([0-9.]+) accel ([0-9.]+)')


def parse_trace(text):
    m = TRACE_RE.search(text)
    assert m, text
    keys = ['wall', 'presents', 'hz', 'scheduled', 'due', 'discarded', 'gaps', 'gap_s',
            'g1_0', 'g1_1', 'g1_2', 'g1_unread', 'g2_0', 'g2_1', 'g2_2', 'g2_unread',
            'speed', 'accel']
    vals = {}
    for key, raw in zip(keys, m.groups()):
        vals[key] = float(raw) if key in ('wall', 'gap_s', 'speed', 'accel') else int(raw)
    return vals


class ScheduleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.work = Path(cls.temp.name)
        cls.exe = build(cls.work, 1, 1)
        if cls.exe is None:
            raise unittest.SkipTest('no compiler, or runtime/frame_rate.c does not build')

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_frames(self, frames, **kw):
        out = run(self.exe, self.work, frames, **kw)
        self.assertEqual(out['unstable'], 0)
        self.assertEqual(out['bad'], 0)
        return out

    # ---- steady cadences ----

    def test_steady_cadences_ten_seconds(self):
        """60, 90, 120 and 30 FPS presents over ten wall seconds schedule 600 ticks +-1."""
        for fps in (30, 60, 90, 120):
            with self.subTest(fps=fps):
                out = self.run_frames(plain(cadence_times(fps, 10)))
                self.assertEqual(out['set_on'], 1)
                self.assertEqual(out['not_reset'], 0)
                self.assertLessEqual(abs(out['after_first'] - 600), 1,
                                     f'{fps} FPS: {out["after_first"]} ticks')
                self.assertEqual(out['consumed'], out['after_first'] + 1)
                if fps == 30:
                    # 30 FPS runs at the native two-tick cadence; no frame is capped.
                    self.assertGreater(out['two'], 0)
                    self.assertEqual(out['one'], 2)
                else:
                    self.assertEqual(out['two'], 0)

    def test_four_second_30_fps_segment(self):
        out = self.run_frames(plain(cadence_times(30, 4)))
        self.assertEqual(out['set_on'], 1)
        self.assertLessEqual(abs(out['after_first'] - 240), 1,
                             f'4 s at 30 FPS: {out["after_first"]} ticks')
        self.assertEqual(out['zero'], 0)
        self.assertEqual(out['two'], len(out['steps']) - 2)

    def test_90_to_30_to_90(self):
        t1 = cadence_times(90, 3)
        t2 = cadence_times(30, 4, start=t1[-1])[1:]
        t3 = cadence_times(90, 3, start=t2[-1])[1:]
        times = t1 + t2 + t3
        out = self.run_frames(plain(times))
        self.assertEqual(out['set_on'], 1)
        self.assertLessEqual(abs(out['after_first'] - 600), 1,
                             f'90/30/90: {out["after_first"]} ticks')
        steps = out['steps']
        n1, n2 = len(t1), len(t2)
        seg1 = sum(int(c) for c in steps[:n1])
        seg2 = sum(int(c) for c in steps[n1:n1 + n2])
        seg3 = sum(int(c) for c in steps[n1 + n2:])
        self.assertLessEqual(abs(seg1 - 180), 2, f'first 90 segment: {seg1}')
        self.assertLessEqual(abs(seg2 - 240), 2, f'30 segment: {seg2}')
        self.assertLessEqual(abs(seg3 - 180), 2, f'second 90 segment: {seg3}')

    def test_120_to_30_to_120(self):
        t1 = cadence_times(120, 3)
        t2 = cadence_times(30, 4, start=t1[-1])[1:]
        t3 = cadence_times(120, 3, start=t2[-1])[1:]
        times = t1 + t2 + t3
        out = self.run_frames(plain(times))
        self.assertEqual(out['set_on'], 1)
        self.assertLessEqual(abs(out['after_first'] - 600), 1,
                             f'120/30/120: {out["after_first"]} ticks')
        steps = out['steps']
        n1, n2 = len(t1), len(t2)
        seg1 = sum(int(c) for c in steps[:n1])
        seg2 = sum(int(c) for c in steps[n1:n1 + n2])
        seg3 = sum(int(c) for c in steps[n1 + n2:])
        self.assertLessEqual(abs(seg1 - 180), 2, f'first 120 segment: {seg1}')
        self.assertLessEqual(abs(seg2 - 240), 2, f'30 segment: {seg2}')
        self.assertLessEqual(abs(seg3 - 180), 2, f'second 120 segment: {seg3}')

    def test_sustained_45_fps(self):
        out = self.run_frames(plain(cadence_times(45, 10)))
        self.assertEqual(out['set_on'], 1)
        self.assertLessEqual(abs(out['after_first'] - 600), 1,
                             f'45 FPS: {out["after_first"]} ticks')
        self.assertEqual(out['zero'] + out['one'] + out['two'], len(out['steps']))

    def test_jitter(self):
        """A jittery present cadence averaging 60 Hz still schedules 600 ticks +-1 in ten seconds."""
        pattern = [5_000_000, 28_333_333, 10_000_000, 23_333_333]
        times = [0]
        for i in range(150):
            for dt in pattern:
                times.append(times[-1] + dt)
        out = self.run_frames(plain(times))
        self.assertEqual(out['set_on'], 1)
        self.assertLessEqual(abs(out['after_first'] - 600), 1,
                             f'jitter: {out["after_first"]} ticks')
        self.assertGreater(out['two'], 0)
        self.assertEqual(out['zero'] + out['one'] + out['two'], len(times))

    # ---- clock discontinuities ----

    def test_zero_and_reversed_timestamps(self):
        """Zero and backwards clock samples restart the baseline and publish no tick."""
        times = [0, 8_333_333, 16_666_666,
                 16_666_666,                       # zero-length interval
                 25_000_000, 10_000_000,           # backwards interval
                 18_333_333, 26_666_666, 35_000_000, 43_333_333]
        out = self.run_frames(plain(times))
        self.assertEqual(out['set_on'], 1)
        self.assertEqual(out['not_reset'], 0)
        steps = out['steps']
        # Frame i runs on the step published by present i-1, so the frame after the zero
        # sample (index 4) and the frame after the backwards sample (index 6) see 0.
        self.assertEqual(steps[4], '0', steps)
        self.assertEqual(steps[6], '0', steps)
        self.assertNotIn('2', steps)
        # After the backwards restart the clock runs from the new baseline: 8.33 ms
        # intervals at 120 FPS alternate 1/0 and never produce a negative or burst value.
        self.assertEqual(steps[7:], '011', steps)

    def test_250ms_boundary_is_not_a_gap(self):
        """Exactly 250 ms is counted (15 due, capped at 2, 13 discarded) and is not a gap."""
        times = [0, 250_000_000] + [250_000_000 + k * 16_666_667 for k in range(1, 121)]
        out = self.run_frames(plain(times), trace='1')
        steps = out['steps']
        self.assertEqual(steps[0], '1')       # startup step
        self.assertEqual(steps[1], '1')       # baseline present keeps 1
        self.assertEqual(steps[2], '2')       # 250 ms due 15, capped at 2
        self.assertEqual(steps[3], '1')       # normal 60 FPS interval after it
        line = trace_lines(out)[0]
        t = parse_trace(line)
        self.assertEqual(t['hz'], 90)
        self.assertEqual(t['presents'], 120)
        self.assertEqual(t['gaps'], 0)
        self.assertEqual(t['due'], 133)       # 15 + 118 one-tick intervals
        self.assertEqual(t['discarded'], 13)  # 15 due - 2 published
        self.assertEqual(t['scheduled'], 121) # 1 baseline + 2 + 118
        self.assertAlmostEqual(t['wall'], 2.217, places=3)

    def test_250ms_plus_1ns_is_a_gap(self):
        """One nanosecond past 250 ms publishes 0, drops the remainder and counts as a gap."""
        times = [0, 250_000_001] + [250_000_001 + k * 16_666_667 for k in range(1, 121)]
        out = self.run_frames(plain(times), trace='1')
        steps = out['steps']
        self.assertEqual(steps[1], '1')
        self.assertEqual(steps[2], '0')       # gap: no tick published
        self.assertEqual(steps[3], '1')       # normal cadence resumes
        t = parse_trace(trace_lines(out)[0])
        self.assertEqual(t['gaps'], 1)
        self.assertAlmostEqual(t['gap_s'], 0.250, places=3)
        self.assertEqual(t['due'], 118)
        self.assertEqual(t['discarded'], 0)
        self.assertEqual(t['scheduled'], 119) # 1 baseline + 0 gap + 118 normal

    def test_long_pause_resume_without_catch_up_burst(self):
        """A five-second loading pause publishes 0 once, then resumes at the normal cadence."""
        before = cadence_times(120, 2)
        pause = before[-1] + 5_000_000_000
        after = [pause] + [pause + int(round(i * 1_000_000_000 / 120)) for i in range(1, 241)]
        out = self.run_frames(plain(before + after), trace='1')
        steps = out['steps']
        gap_frame = len(before)                 # frame whose present sees the 5 s gap
        self.assertEqual(steps[gap_frame + 1], '0', 'frame after the pause must not catch up')
        tail = steps[gap_frame + 1:]
        self.assertNotIn('2', tail, 'no catch-up burst after the pause')
        resumed = sum(int(c) for c in steps[gap_frame + 2:])
        self.assertLessEqual(abs(resumed - 120), 1, f'2 s after resume: {resumed} ticks')
        gap_lines = [parse_trace(l) for l in trace_lines(out) if '1 gaps' in l]
        self.assertTrue(gap_lines, out['log'])
        self.assertAlmostEqual(gap_lines[0]['gap_s'], 5.000, places=3)
        self.assertEqual(gap_lines[0]['discarded'], 0)

    def test_ten_minutes_without_drift(self):
        for fps in (90, 120):
            with self.subTest(fps=fps):
                out = self.run_frames(plain(cadence_times(fps, 600)))
                self.assertEqual(out['set_on'], 1)
                self.assertEqual(out['not_reset'], 0)
                self.assertLessEqual(abs(out['after_first'] - 36000), 1,
                                     f'{fps} FPS over 10 minutes: {out["after_first"]} ticks')
                self.assertEqual(out['two'], 0)
                self.assertEqual(out['consumed'], out['after_first'] + 1)

    # ---- per-frame cap and its safety limit ----

    def test_cap_at_20_fps_is_a_40_tick_per_second_safety_limit(self):
        """At 20 FPS, 60 ticks/s are due but the two-tick cap publishes only 40 per wall second."""
        times = cadence_times(20, 10)
        out = self.run_frames(plain(times), trace='1')
        self.assertEqual(out['set_on'], 1)
        # 1 startup tick, 1 baseline tick, then 199 capped frames of 2.
        self.assertEqual(out['after_first'], 399)
        self.assertEqual(out['two'], 199)
        self.assertEqual(out['consumed'], 400)
        t = parse_trace(trace_lines(out)[0])
        self.assertEqual(t['presents'], 120)
        self.assertEqual(t['gaps'], 0)
        self.assertEqual(t['scheduled'], 239)    # 1 baseline + 119 * 2
        self.assertEqual(t['due'], 357)          # 119 * 3
        self.assertEqual(t['discarded'], 119)    # one discarded per capped interval
        self.assertAlmostEqual(t['wall'], 5.950, places=3)
        # Steady-state rate: the cap holds the published schedule to 40 ticks per wall
        # second (2 ticks x 20 presents/s), a safety limit well below the 60 due.
        published_rate = (t['scheduled'] - 1) / t['wall']
        self.assertAlmostEqual(published_rate, 40.0, places=2)
        self.assertAlmostEqual(t['due'] / t['wall'], 60.0, places=1)
        self.assertAlmostEqual(t['discarded'] / t['wall'], 20.0, places=1)

    # ---- getter and readback ----

    def test_repeated_getter_reads_see_one_number(self):
        """A getter that runs several times in one frame sees one number and the rate is unchanged."""
        frames = plain(cadence_times(90, 2))
        single = self.run_frames(frames)
        self.assertEqual(single['set_on'], 1)
        for reads in (2, 3, 5):
            with self.subTest(reads=reads):
                many = self.run_frames([(t, reads, 1, 1) for t in cadence_times(90, 2)])
                self.assertEqual(many['steps'], single['steps'])
                self.assertEqual(many['unstable'], 0)
                self.assertEqual(many['ticks'], single['ticks'])

    def test_readback_classification_value_2_and_unread(self):
        """The trace classifies each site as 0, 1, 2 or unread, and unread is never a zero."""
        times = [int(round(i * 1_000_000_000 / 120)) for i in range(101)]
        times.append(times[-1] + 33_333_334)    # publishes 2 for the following frame
        while len(times) < 120:
            times.append(times[-1] + 8_333_333)
        unread_both = {5, 17, 50}
        tail_only = 30
        call_only = 31
        frames = []
        for i, t in enumerate(times):
            tail = 0 if i in unread_both else 1
            call = 0 if i in unread_both else 1
            if i == tail_only:
                call = 0
            if i == call_only:
                tail = 0
            frames.append((t, 1, tail, call))
        out = self.run_frames(frames, trace='1', experimental='120')
        steps = out['steps']
        self.assertEqual(len(steps), 120)
        self.assertIn('2', steps)
        line = trace_lines(out)[0]
        t = parse_trace(line)
        self.assertEqual(t['hz'], 120)
        self.assertEqual(t['presents'], 120)
        # Expected buckets from the steps the harness saw the guest consume.
        exp1 = [0, 0, 0, 0]
        exp2 = [0, 0, 0, 0]
        for i, c in enumerate(steps):
            if frames[i][2]:
                exp1[int(c)] += 1
            else:
                exp1[3] += 1
            if frames[i][3]:
                exp2[int(c)] += 1
            else:
                exp2[3] += 1
        self.assertEqual([t['g1_0'], t['g1_1'], t['g1_2'], t['g1_unread']], exp1)
        self.assertEqual([t['g2_0'], t['g2_1'], t['g2_2'], t['g2_unread']], exp2)
        self.assertEqual(sum(exp1), 120)
        self.assertEqual(sum(exp2), 120)
        # Value 2 is observed at both sites, and unread frames are counted apart from zeros.
        self.assertGreaterEqual(t['g1_2'], 1)
        self.assertGreaterEqual(t['g2_2'], 1)
        self.assertEqual(t['g1_unread'], len(unread_both) + 1)
        self.assertEqual(t['g2_unread'], len(unread_both) + 1)
        self.assertEqual(t['g1_unread'], exp1[3])
        self.assertEqual(t['g2_unread'], exp2[3])
        self.assertGreater(t['g1_0'], 0)
        self.assertGreater(t['g1_1'], 0)

    def test_script_frame_ticks_and_world_clock_follow_the_schedule(self):
        """frame_step_ticks and the world clock follow the scheduled steps, not the presents."""
        frames = plain(cadence_times(90, 2))
        out = self.run_frames(frames)
        self.assertEqual(out['set_on'], 1)
        steps = [int(c) for c in out['steps']]
        self.assertEqual(out['ticks'], sum(steps))
        expected_world = sum(int(s * 1_000_000 / 60 + 0.5) for s in steps[1:])
        self.assertEqual(out['world_us'], expected_world)
        self.assertLess(out['ticks'], len(frames))

    def test_trace_reports_the_scheduled_window(self):
        out = self.run_frames(plain(cadence_times(90, 4)), trace='1')
        lines = trace_lines(out)
        self.assertTrue(lines, out['log'])
        t = parse_trace(lines[0])
        self.assertEqual(t['hz'], 90)
        self.assertEqual(t['presents'], 120)
        self.assertEqual(t['gaps'], 0)
        self.assertEqual(t['discarded'], 0)
        self.assertEqual(t['scheduled'], 80)   # 1 baseline + 79 due over 119 intervals
        self.assertEqual(t['due'], 79)
        self.assertEqual(t['g1_unread'], 0)
        self.assertEqual(t['g2_unread'], 0)
        # The trace prints the effective movement factor (0.5 + speed delta, 0.25 + accel
        # delta), which follows the measured interval of the last frame. At 90 FPS the
        # interval is 11.1 ms, so per = 30 * (1/90) = 1/3: speed factor 1/3, accel 1/9.
        # A 90 FPS target that missed down to 30 FPS would measure 33.33 ms instead and
        # keep the 30 Hz scale (per = 1.0, factors 1.0 and 1.0).
        self.assertAlmostEqual(t['speed'], 30.0 / 90, places=3)
        self.assertAlmostEqual(t['accel'], (30.0 / 90) ** 2, places=3)

    def test_no_trace_line_without_the_switch(self):
        out = self.run_frames(plain(cadence_times(90, 4)))
        self.assertNotIn('engage fixed step:', out['log'])

    # ---- movement factor from the measured interval ----

    def test_movement_factor_follows_measured_interval(self):
        """The per-update movement factor uses the measured frame interval, not the target."""
        # A 90 FPS target that misses frames and runs at 30 FPS: the interval is 33.33 ms,
        # so per = 30 * 33.33 ms = 1.0 and the 30 Hz movement scale (speed 1.0, accel 1.0)
        # stays in effect.
        frames = plain(cadence_times(30, 4))
        out = self.run_frames(frames, trace='1')
        lines = trace_lines(out)
        self.assertTrue(lines, out['log'])
        t = parse_trace(lines[0])
        self.assertEqual(t['hz'], 90)
        self.assertAlmostEqual(t['speed'], 1.0, places=3)
        self.assertAlmostEqual(t['accel'], 1.0, places=3)
        # A steady 90 FPS run measures 11.11 ms, so per = 1/3 and the factor follows it.
        out = self.run_frames(plain(cadence_times(90, 2)), trace='1')
        # 181 presents at 90 FPS: the first trace window closes at present 120.
        t = parse_trace(trace_lines(out)[0])
        self.assertAlmostEqual(t['speed'], 30.0 / 90, places=3)
        self.assertAlmostEqual(t['accel'], (30.0 / 90) ** 2, places=3)
        # A 120 FPS run measures 8.33 ms, per = 1/4.
        out = self.run_frames(plain(cadence_times(120, 2)), trace='1', experimental='120')
        t = parse_trace(trace_lines(out)[0])
        self.assertEqual(t['hz'], 120)
        self.assertAlmostEqual(t['speed'], 30.0 / 120, places=3)
        self.assertAlmostEqual(t['accel'], (30.0 / 120) ** 2, places=3)

    # ---- off paths ----

    def assert_off(self, out):
        self.assertEqual(out['set_on'], 0)
        self.assertEqual(out['one'], 0)
        self.assertEqual(out['two'], 0)
        self.assertEqual(out['consumed'], 0)

    def test_off_without_the_vsync_switch(self):
        """ENGAGE_VSYNC_TEST=1 is required; anything else leaves the game's own getter in place."""
        frames = plain(cadence_times(120, 2))
        for vsync in (None, '0', 'yes', '1 '):
            with self.subTest(vsync=vsync):
                out = run(self.exe, self.work, frames, vsync=vsync)
                self.assert_off(out)
                self.assertIn('engage_fixed off', out['log'])

    def test_off_with_the_opt_out(self):
        """ENGAGE_FIXED_TEST=0 is the A/B escape hatch back to one tick per frame."""
        out = run(self.exe, self.work, plain(cadence_times(120, 2)), fixed='0')
        self.assert_off(out)
        self.assertIn('ENGAGE_FIXED_TEST=0', out['log'])

    def test_off_at_the_normal_rates(self):
        """30 and 60 keep the shipped count: no set, and no step published."""
        frames = plain(cadence_times(120, 2))
        for experimental, limit in (('unset', '30'), ('unset', '60'), ('unset', 'unset'), ('90', '30')):
            with self.subTest(experimental=experimental, limit=limit):
                out = run(self.exe, self.work, frames, experimental=experimental, limit=limit)
                self.assert_off(out)
                self.assertIn('engage_fixed off', out['log'])

    def test_off_when_experimental_fps_is_not_90_or_120(self):
        frames = plain(cadence_times(120, 2))
        for experimental in ('75', '60', '0', 'abc'):
            with self.subTest(experimental=experimental):
                out = run(self.exe, self.work, frames, experimental=experimental)
                self.assert_off(out)
                self.assertIn('engage_fixed off', out['log'])

    # ---- setting-driven experimental rates (no ENGAGE_* variable) ----

    def test_setting_selects_90_and_120_without_environment(self):
        """TOTK_FPS_LIMIT 90 or 120 alone turns the fixed step and movement deltas on."""
        for hz in (90, 120):
            with self.subTest(hz=hz):
                # experimental None and vsync None: no ENGAGE_EXPERIMENTAL_FPS, no ENGAGE_VSYNC_TEST.
                out = self.run_frames(plain(cadence_times(hz, 10)), experimental=None,
                                      limit=str(hz), vsync=None, trace='1')
                self.assertEqual(out['set_on'], 1)
                self.assertIn('engage_fixed on', out['log'])
                self.assertIn('from the frame-rate setting', out['log'])
                self.assertLessEqual(abs(out['after_first'] - 600), 1,
                                     f'{hz} FPS by setting: {out["after_first"]} ticks')
                self.assertEqual(out['two'], 0)
                per = 30.0 / hz
                self.assertAlmostEqual(out['speed_delta'], per - 0.5, places=4)
                self.assertAlmostEqual(out['accel_delta'], per * per - 0.25, places=4)
                t = parse_trace(trace_lines(out)[0])
                self.assertEqual(t['hz'], hz)

    def test_setting_30_and_60_keep_everything_off(self):
        """30 and 60 with no environment keep the shipped path: no fixed step, no page writes."""
        for limit in ('30', '60', 'unset'):
            with self.subTest(limit=limit):
                out = self.run_frames(plain(cadence_times(60, 2)), experimental=None,
                                      limit=limit, vsync=None)
                self.assert_off(out)
                self.assertIn('engage_fixed off', out['log'])
                self.assertEqual(out['speed_delta'], 0)
                self.assertEqual(out['accel_delta'], 0)

    def test_setting_90_with_fixed_test_0_leaves_fixed_off(self):
        """ENGAGE_FIXED_TEST=0 still switches the fixed step off when 90 came from the setting."""
        out = self.run_frames(plain(cadence_times(90, 2)), experimental=None, limit='90',
                              vsync=None, fixed='0')
        self.assert_off(out)
        self.assertIn('ENGAGE_FIXED_TEST=0', out['log'])
        # The startup movement deltas are still written for the 90 selection.
        self.assertAlmostEqual(out['speed_delta'], 30.0 / 90 - 0.5, places=4)

    def test_setting_30_wins_over_environment(self):
        """An explicit 30 selection stays 30 with ENGAGE_EXPERIMENTAL_FPS=120 and ENGAGE_VSYNC_TEST=1."""
        out = self.run_frames(plain(cadence_times(60, 2)), experimental='120', limit='30', vsync='1')
        self.assert_off(out)
        self.assertIn('engage_fixed off', out['log'])
        self.assertEqual(out['speed_delta'], 0)
        self.assertEqual(out['accel_delta'], 0)


class ScheduleAbsentTest(unittest.TestCase):
    """A build whose patch table has no engage_fixed set keeps the shipped path."""

    def test_absent_set_stays_off(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            exe = build(work, 1, -1)
            if exe is None:
                self.skipTest('no compiler, or runtime/frame_rate.c does not build')
            out = run(exe, work, plain(cadence_times(120, 2)))
            self.assertEqual(out['set_on'], 0)
            self.assertEqual(out['consumed'], 0)
            self.assertNotIn('engage_fixed on', out['log'])


class TotkTest(unittest.TestCase):
    """TotK never reads the Engage switches and never switches the set on."""

    def test_totk_ignores_the_switches(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            exe = build(work, 0, 1)
            if exe is None:
                self.skipTest('no compiler, or runtime/frame_rate.c does not build')
            out = run(exe, work, plain(cadence_times(120, 2)))
            self.assertEqual(out['set_on'], 0)
            self.assertEqual(out['consumed'], 0)
            self.assertNotIn('engage_fixed on', out['log'])


if __name__ == '__main__':
    unittest.main()
