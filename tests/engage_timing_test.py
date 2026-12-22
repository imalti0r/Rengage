"""Synthetic C harness for the fixed-tick clock behind the high-refresh experiment.

The harness compiles a small C program against the header-only helper in
``runtime/engage_timing.h`` and drives ``engage_clock_advance`` with synthetic elapsed times
only. Nothing here reads game data, touches the guest, or observes a running title: every
number below is a model result and must not be quoted as a guest or gameplay result.

Contract under test (runtime/engage_timing.h):

    typedef struct { ... } EngageClock;                      // zero-initialized is valid
    unsigned engage_clock_advance(EngageClock *clock, uint64_t elapsed_ns, unsigned hz);

* returns the whole ticks of ``hz`` that ``elapsed_ns`` made due, at most 4 per call;
* a single call longer than 250 ms is a gap: it returns no ticks and drops the carried
  remainder, so a pause is never replayed as a burst of catch-up ticks;
* the clock is a pure accumulator, so the render cadence only decides how the same
  elapsed time is chopped up.

The helper is ``static inline`` in the header, so the harness is compiled on its own with
``-I runtime`` and no source file. Missing header, missing declarations, a non-header-only
definition or a missing compiler is a failure, not a skip.
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / 'runtime/engage_timing.h'

HARNESS = r'''
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "engage_timing.h"

static int failures;

static void check(int ok, const char *name) {
    printf("%s %s\n", ok ? "ok" : "FAIL", name);
    if (!ok) failures++;
}

static EngageClock fresh(void) {
    EngageClock clock;
    memset(&clock, 0, sizeof clock);
    return clock;
}

/* Feeds total_ns in chunk_ns pieces and sums the ticks the clock reported. */
static unsigned run(EngageClock *clock, uint64_t total_ns, uint64_t chunk_ns, unsigned hz) {
    unsigned ticks = 0;
    while (total_ns) {
        uint64_t piece = chunk_ns < total_ns ? chunk_ns : total_ns;
        ticks += engage_clock_advance(clock, piece, hz);
        total_ns -= piece;
    }
    return ticks;
}

int main(void) {
    EngageClock c;

    /* A paused or zero-length update owes nothing, however often it is asked, and the
       updates after the pause resume at the normal one tick per period. */
    c = fresh();
    check(engage_clock_advance(&c, 0, 60) == 0, "zero elapsed owes no tick");
    unsigned paused = 0;
    for (int i = 0; i < 1000; i++) paused += engage_clock_advance(&c, 0, 60);
    check(paused == 0, "repeated zero elapsed stays at zero");
    check(engage_clock_advance(&c, 16666667ull, 60) == 1, "the update after a pause owes one tick");
    check(engage_clock_advance(&c, 16666667ull, 60) == 1, "the next update owes one tick too");

    /* One whole period is one tick at each supported rate. */
    c = fresh();
    check(engage_clock_advance(&c, 16666667ull, 60) == 1, "one 60 Hz period is one tick");
    c = fresh();
    check(engage_clock_advance(&c, 33333334ull, 30) == 1, "one 30 Hz period is one tick");
    c = fresh();
    check(engage_clock_advance(&c, 11111112ull, 90) == 1, "one 90 Hz period is one tick");
    c = fresh();
    check(engage_clock_advance(&c, 8333334ull, 120) == 1, "one 120 Hz period is one tick");

    /* A second of 1 ms updates owes exactly one second of ticks at the fixed rate. */
    struct { unsigned hz; const char *name; } rates[] = {
        {30, "1 s of 1 ms updates is 30 ticks at 30 Hz"},
        {60, "1 s of 1 ms updates is 60 ticks at 60 Hz"},
        {90, "1 s of 1 ms updates is 90 ticks at 90 Hz"},
        {120, "1 s of 1 ms updates is 120 ticks at 120 Hz"},
    };
    for (unsigned i = 0; i < sizeof rates / sizeof rates[0]; i++) {
        c = fresh();
        check(run(&c, 1000000000ull, 1000000ull, rates[i].hz) == rates[i].hz, rates[i].name);
    }

    /* At the gap boundary the cap still applies: 250 ms is not a gap, so it is counted and
       capped at 4 ticks. */
    c = fresh();
    check(engage_clock_advance(&c, 250000000ull, 120) == 4, "250 ms at 120 Hz is capped at 4 ticks");
    c = fresh();
    check(engage_clock_advance(&c, 250000000ull, 60) == 4, "250 ms at 60 Hz is capped at 4 ticks");
    c = fresh();
    check(engage_clock_advance(&c, 100000000ull, 30) == 3, "100 ms at 30 Hz is 3 ticks");

    /* The render cadence only chops the same 1.8 s; the 60 Hz tick count does not move. */
    struct { uint64_t chunk_ns; const char *name; } cadences[] = {
        {30000000ull, "60 Hz frames over 1.8 s are 108 ticks"},
        {20000000ull, "90 Hz frames over 1.8 s are 108 ticks"},
        {15000000ull, "120 Hz frames over 1.8 s are 108 ticks"},
        {12500000ull, "144 Hz frames over 1.8 s are 108 ticks"},
    };
    unsigned ticks60[4];
    for (unsigned i = 0; i < 4; i++) {
        c = fresh();
        ticks60[i] = run(&c, 1800000000ull, cadences[i].chunk_ns, 60);
        check(ticks60[i] == 108, cadences[i].name);
    }
    check(ticks60[0] == ticks60[1] && ticks60[1] == ticks60[2] && ticks60[2] == ticks60[3],
          "render cadence does not change the tick total");

    /* Faster than the tick rate, no single update may owe more than one tick. */
    c = fresh();
    unsigned per_call_max = 0, calls = 0;
    for (int i = 0; i < 120; i++) {
        unsigned n = engage_clock_advance(&c, 8333334ull, 60);
        if (n > per_call_max) per_call_max = n;
        calls++;
    }
    check(per_call_max == 1, "a 120 Hz cadence owes at most one 60 Hz tick per update");
    check(calls == 120, "the cadence loop ran every update");

    /* 30 Hz physics over the same 1.8 s: half the ticks, twice the step each. */
    c = fresh();
    unsigned physics30 = run(&c, 1800000000ull, 12500000ull, 30);
    check(physics30 == 54, "30 Hz physics over 1.8 s is 54 ticks");
    double speed = 3.0;   /* synthetic units per second */
    double moved60 = ticks60[2] * speed / 60.0, moved30 = physics30 * speed / 30.0;
    check(moved60 > 5.3999 && moved60 < 5.4001, "60 Hz ticks move the synthetic actor 5.4 units");
    check(moved60 - moved30 < 1e-9 && moved30 - moved60 < 1e-9,
          "30 Hz and 60 Hz ticks move the synthetic actor the same distance");

    /* A gap longer than 250 ms returns no ticks and drops the carried remainder: the small
       update before the gap must not combine with the time after it, and the pause is not
       replayed as catch-up ticks. */
    c = fresh();
    check(engage_clock_advance(&c, 9000000ull, 60) == 0, "9 ms at 60 Hz is below one period");
    check(engage_clock_advance(&c, 300000000ull, 60) == 0, "a 300 ms gap returns no ticks");
    check(c.rem_ns == 0, "a gap leaves no carried remainder");
    check(engage_clock_advance(&c, 8000000ull, 60) == 0,
          "the gap dropped the carried remainder (8 ms after it owes nothing)");
    check(engage_clock_advance(&c, 9000000ull, 60) == 1, "the clock keeps time after a gap");
    c = fresh();
    check(engage_clock_advance(&c, 4000000ull, 120) == 0, "4 ms at 120 Hz is below one period");
    check(engage_clock_advance(&c, 300000000ull, 120) == 0, "a 300 ms gap at 120 Hz returns no ticks");
    check(engage_clock_advance(&c, 8000000ull, 120) == 0,
          "the 120 Hz gap dropped the carried remainder");
    check(run(&c, 1000000000ull, 1000000ull, 120) == 120, "1 s of 1 ms updates is still 120 ticks after a gap");
    c = fresh();
    check(engage_clock_advance(&c, 1000000000ull, 60) == 0, "1 s at 60 Hz is a gap, not 60 ticks");
    c = fresh();
    check(engage_clock_advance(&c, 10000000000ull, 60) == 0, "10 s at 60 Hz is a gap, not a backlog");

    /* Ten minutes of 1 ms updates: no tick is lost or invented. */
    c = fresh();
    check(run(&c, 600000000000ull, 1000000ull, 60) == 36000, "10 minutes of 1 ms updates is 36000 ticks");

    /* Drift: a 120 Hz render cadence over ten minutes still owes exactly 36000 60 Hz ticks. */
    c = fresh();
    check(run(&c, 600000000000ull, 8333333ull, 60) == 36000,
          "10 minutes of 120 Hz updates is 36000 60 Hz ticks");

    /* ---- EngageFixedClock / engage_fixed_advance: elapsed-time fixed step ---- */
    EngageFixedClock fc;
    EngageFixedResult r;

    /* A zero-initialized clock is a valid starting state: the first sample only sets the baseline. */
    memset(&fc, 0, sizeof fc);
    r = engage_fixed_advance(&fc, 123456789ull);
    check(r.baseline == 1 && r.step == 0 && r.due == 0 && r.discarded == 0 && r.elapsed_ns == 0 &&
          r.restarted == 0 && r.gap == 0, "fixed first sample only sets the baseline");
    check(fc.started == 1 && fc.last_ns == 123456789ull && fc.rem_ns == 0,
          "fixed baseline stores the time and starts at zero remainder");
    r = engage_fixed_advance(&fc, 123456789ull + 16666667ull);
    check(r.baseline == 0 && r.step == 1 && r.due == 1 && r.discarded == 0 &&
          r.elapsed_ns == 16666667ull && r.restarted == 0 && r.gap == 0,
          "fixed one 60 Hz period after the baseline is one tick");
    check(fc.rem_ns == 20, "fixed one 60 Hz period carries 20 ns remainder");

    /* A first sample at time zero is a valid baseline, not an unstarted clock. */
    memset(&fc, 0, sizeof fc);
    r = engage_fixed_advance(&fc, 0);
    check(r.baseline == 1 && r.step == 0 && fc.started == 1 && fc.last_ns == 0,
          "fixed first sample at zero is a baseline");
    r = engage_fixed_advance(&fc, 16666667ull);
    check(r.step == 1 && r.elapsed_ns == 16666667ull, "fixed clock runs from a zero baseline");

    /* A null clock is ignored safely. */
    r = engage_fixed_advance(NULL, 1000000ull);
    check(r.step == 0 && r.baseline == 0 && r.due == 0, "fixed null clock returns zeros");

    /* Carried remainder: 10 ms at 60 Hz is 0.6 tick, rounded to 1 with -0.4 carried. */
    memset(&fc, 0, sizeof fc);
    engage_fixed_advance(&fc, 0);
    r = engage_fixed_advance(&fc, 10000000ull);
    check(r.step == 1 && r.due == 1 && r.discarded == 0 && fc.rem_ns == -400000000,
          "fixed 10 ms rounds up to one tick and carries -0.4");
    r = engage_fixed_advance(&fc, 20000000ull);
    check(r.step == 0 && r.due == 0 && fc.rem_ns == 200000000,
          "fixed carried remainder turns the next 10 ms into zero ticks");
    r = engage_fixed_advance(&fc, 30000000ull);
    check(r.step == 1 && fc.rem_ns == -200000000,
          "fixed carried remainder makes the third 10 ms one tick");
    memset(&fc, 0, sizeof fc);
    engage_fixed_advance(&fc, 0);
    unsigned ten_ms = 0;
    for (int i = 1; i <= 100; i++) {
        r = engage_fixed_advance(&fc, (uint64_t)i * 10000000ull);
        ten_ms += r.step;
    }
    check(ten_ms == 60, "fixed 100 x 10 ms is 60 ticks");

    /* Two-tick cap and discarded count. */
    memset(&fc, 0, sizeof fc);
    engage_fixed_advance(&fc, 0);
    r = engage_fixed_advance(&fc, 50000000ull);
    check(r.step == 2 && r.due == 3 && r.discarded == 1 && r.gap == 0,
          "fixed 50 ms at 60 Hz is capped at two ticks and discards one");
    check(fc.rem_ns == 0, "fixed whole ticks leave no remainder");
    r = engage_fixed_advance(&fc, 150000000ull);
    check(r.step == 2 && r.due == 6 && r.discarded == 4,
          "fixed 100 ms is capped at two ticks and discards four");
    r = engage_fixed_advance(&fc, 191666667ull);
    check(r.step == 2 && r.due == 3 && r.discarded == 1 && fc.rem_ns == -499999980,
          "fixed 41.67 ms rounds to three due, capped at two");

    memset(&fc, 0, sizeof fc);
    engage_fixed_advance(&fc, 0);
    r = engage_fixed_advance(&fc, 33333333ull);
    check(r.step == 2 && r.due == 2 && r.discarded == 0 && fc.rem_ns == -20,
          "fixed 30 FPS interval is two ticks with no discard");

    /* Gap boundary: exactly 250 ms is not a gap; 1 ns more is. */
    memset(&fc, 0, sizeof fc);
    engage_fixed_advance(&fc, 0);
    r = engage_fixed_advance(&fc, 250000000ull);
    check(r.gap == 0 && r.step == 2 && r.due == 15 && r.discarded == 13 && r.elapsed_ns == 250000000ull,
          "fixed 250 ms is not a gap: 15 due, two published, 13 discarded");
    check(fc.rem_ns == 0, "fixed 250 ms boundary leaves no remainder");

    memset(&fc, 0, sizeof fc);
    engage_fixed_advance(&fc, 0);
    r = engage_fixed_advance(&fc, 7000000ull);
    check(r.step == 0 && r.due == 0 && fc.rem_ns == 420000000, "fixed 7 ms carries 0.42 tick");
    r = engage_fixed_advance(&fc, 257000001ull);
    check(r.gap == 1 && r.gap_ns == 250000001ull && r.step == 0 && r.due == 0 && r.discarded == 0,
          "fixed 250 ms plus 1 ns is a gap with no ticks");
    check(fc.rem_ns == 0 && r.elapsed_ns == 250000001ull, "fixed gap drops the carried remainder");
    r = engage_fixed_advance(&fc, 265000001ull);
    check(r.step == 0 && r.due == 0 && fc.rem_ns == 480000000,
          "fixed gap dropped the remainder: 8 ms after it owes nothing");
    r = engage_fixed_advance(&fc, 274000001ull);
    check(r.step == 1 && r.due == 1, "fixed clock resumes normally after the gap");

    /* Zero-length and backwards samples restart the baseline without publishing a tick. */
    memset(&fc, 0, sizeof fc);
    engage_fixed_advance(&fc, 100000000ull);
    r = engage_fixed_advance(&fc, 108000000ull);
    check(r.step == 0 && fc.rem_ns == 480000000, "fixed 8 ms carries before restart");
    r = engage_fixed_advance(&fc, 108000000ull);
    check(r.restarted == 1 && r.step == 0 && r.due == 0 && r.elapsed_ns == 0 && r.gap == 0,
          "fixed zero-length sample restarts without a tick");
    check(fc.last_ns == 108000000ull && fc.rem_ns == 0, "fixed restart clears the remainder");
    r = engage_fixed_advance(&fc, 108000000ull + 16666667ull);
    check(r.step == 1 && r.restarted == 0, "fixed clock runs after a zero-length restart");
    uint64_t back = 108000000ull + 16666667ull - 5000000ull;
    r = engage_fixed_advance(&fc, back);
    check(r.restarted == 1 && r.step == 0 && r.due == 0 && r.elapsed_ns == 0 && fc.last_ns == back,
          "fixed backwards sample restarts the baseline");
    r = engage_fixed_advance(&fc, back + 16666667ull);
    check(r.step == 1 && r.restarted == 0 && r.elapsed_ns == 16666667ull,
          "fixed clock measures from the restarted baseline");

    printf("%s\n", failures ? "FAILED" : "PASSED");
    return failures ? 1 : 0;
}
'''

EXPECTED = [
    'zero elapsed owes no tick',
    'repeated zero elapsed stays at zero',
    'the update after a pause owes one tick',
    'the next update owes one tick too',
    'one 60 Hz period is one tick',
    'one 30 Hz period is one tick',
    'one 90 Hz period is one tick',
    'one 120 Hz period is one tick',
    '1 s of 1 ms updates is 30 ticks at 30 Hz',
    '1 s of 1 ms updates is 60 ticks at 60 Hz',
    '1 s of 1 ms updates is 90 ticks at 90 Hz',
    '1 s of 1 ms updates is 120 ticks at 120 Hz',
    '250 ms at 120 Hz is capped at 4 ticks',
    '250 ms at 60 Hz is capped at 4 ticks',
    '100 ms at 30 Hz is 3 ticks',
    '60 Hz frames over 1.8 s are 108 ticks',
    '90 Hz frames over 1.8 s are 108 ticks',
    '120 Hz frames over 1.8 s are 108 ticks',
    '144 Hz frames over 1.8 s are 108 ticks',
    'render cadence does not change the tick total',
    'a 120 Hz cadence owes at most one 60 Hz tick per update',
    'the cadence loop ran every update',
    '30 Hz physics over 1.8 s is 54 ticks',
    '60 Hz ticks move the synthetic actor 5.4 units',
    '30 Hz and 60 Hz ticks move the synthetic actor the same distance',
    '9 ms at 60 Hz is below one period',
    'a 300 ms gap returns no ticks',
    'a gap leaves no carried remainder',
    'the gap dropped the carried remainder (8 ms after it owes nothing)',
    'the clock keeps time after a gap',
    '4 ms at 120 Hz is below one period',
    'a 300 ms gap at 120 Hz returns no ticks',
    'the 120 Hz gap dropped the carried remainder',
    '1 s of 1 ms updates is still 120 ticks after a gap',
    '1 s at 60 Hz is a gap, not 60 ticks',
    '10 s at 60 Hz is a gap, not a backlog',
    '10 minutes of 1 ms updates is 36000 ticks',
    '10 minutes of 120 Hz updates is 36000 60 Hz ticks',
    'fixed first sample only sets the baseline',
    'fixed baseline stores the time and starts at zero remainder',
    'fixed one 60 Hz period after the baseline is one tick',
    'fixed one 60 Hz period carries 20 ns remainder',
    'fixed first sample at zero is a baseline',
    'fixed clock runs from a zero baseline',
    'fixed null clock returns zeros',
    'fixed 10 ms rounds up to one tick and carries -0.4',
    'fixed carried remainder turns the next 10 ms into zero ticks',
    'fixed carried remainder makes the third 10 ms one tick',
    'fixed 100 x 10 ms is 60 ticks',
    'fixed 50 ms at 60 Hz is capped at two ticks and discards one',
    'fixed whole ticks leave no remainder',
    'fixed 100 ms is capped at two ticks and discards four',
    'fixed 41.67 ms rounds to three due, capped at two',
    'fixed 30 FPS interval is two ticks with no discard',
    'fixed 250 ms is not a gap: 15 due, two published, 13 discarded',
    'fixed 250 ms boundary leaves no remainder',
    'fixed 7 ms carries 0.42 tick',
    'fixed 250 ms plus 1 ns is a gap with no ticks',
    'fixed gap drops the carried remainder',
    'fixed gap dropped the remainder: 8 ms after it owes nothing',
    'fixed clock resumes normally after the gap',
    'fixed 8 ms carries before restart',
    'fixed zero-length sample restarts without a tick',
    'fixed restart clears the remainder',
    'fixed clock runs after a zero-length restart',
    'fixed backwards sample restarts the baseline',
    'fixed clock measures from the restarted baseline',
]

DEFINITION = re.compile(r'^\s*(?:static\s+)?(?:inline\s+)?unsigned\s+engage_clock_advance\s*\(', re.MULTILINE)
FIXED_DEFINITION = re.compile(r'^\s*(?:static\s+)?(?:inline\s+)?EngageFixedResult\s+engage_fixed_advance\s*\(',
                              re.MULTILINE)


def compiler():
    """The C compiler to use: CC when set, else the pinned llvm-mingw clang, else PATH."""
    pinned = ROOT / 'toolchain/engage/llvm/bin/clang.exe'
    return os.environ.get('CC') or (str(pinned) if pinned.is_file() else shutil.which('clang'))


class EngageTimingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The helper is header-only, so there is nothing else to compile and nothing to skip:
        # a checkout without it is broken, not untested.
        assert HEADER.is_file(), f'{HEADER} is missing'
        header = HEADER.read_text(encoding='utf-8', errors='replace')
        for token in ('EngageClock', 'engage_clock_advance', 'EngageFixedClock', 'engage_fixed_advance',
                      'static inline'):
            assert token in header, f'runtime/engage_timing.h does not provide {token}'
        assert DEFINITION.search(header), 'engage_clock_advance must be a static inline definition in the header'
        cc = compiler()
        assert cc and Path(cc).is_file(), f'no C compiler found (set CC); tried {cc!r}'
        cls.temp = tempfile.TemporaryDirectory()
        work = Path(cls.temp.name)
        harness = work / 'timing.c'
        harness.write_text(HARNESS, encoding='utf-8')
        cls.binary = work / 'timing.exe'
        command = [cc, '-std=gnu11', '-O1', '-Wall', '-Wextra', '-Werror=implicit-function-declaration',
                   '-I', str(ROOT / 'runtime'), str(harness), '-o', str(cls.binary)]
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(result.stdout + result.stderr)
        cls.result = subprocess.run([str(cls.binary)], capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, 'temp'):
            cls.temp.cleanup()

    def test_every_check_passes(self):
        self.assertEqual(self.result.returncode, 0, self.result.stdout + self.result.stderr)
        passed = [line[3:] for line in self.result.stdout.splitlines() if line.startswith('ok ')]
        failed = [line[5:] for line in self.result.stdout.splitlines() if line.startswith('FAIL ')]
        self.assertEqual(failed, [])
        self.assertEqual(sorted(passed), sorted(EXPECTED))

    def test_header_declares_the_contract(self):
        # The harness obtains every clock through memset(0), so a zero-filled EngageClock must
        # be a valid starting state: the header may not require an initializer call first.
        header = HEADER.read_text(encoding='utf-8', errors='replace')
        self.assertRegex(header, r'typedef\s+struct\s*\{[^}]*\}\s*EngageClock\s*;',
                         'EngageClock must be a typedef of a plain struct')
        self.assertRegex(header, r'unsigned\s+engage_clock_advance\s*\(\s*EngageClock\s*\*\s*clock\s*,'
                                 r'\s*uint64_t\s+elapsed_ns\s*,\s*unsigned\s+hz\s*\)')
        self.assertRegex(header, r'typedef\s+struct\s*\{[^}]*\}\s*EngageFixedClock\s*;',
                         'EngageFixedClock must be a typedef of a plain struct')
        self.assertRegex(header, r'static\s+inline\s+EngageFixedResult\s+engage_fixed_advance\s*\('
                                 r'\s*EngageFixedClock\s*\*\s*clock\s*,\s*uint64_t\s+now_ns\s*\)')

    def test_helper_stays_header_only(self):
        # No runtime source may define the helper again: one definition, in the header.
        for path in sorted((ROOT / 'runtime').glob('*.c')):
            text = path.read_text(encoding='utf-8', errors='replace')
            self.assertIsNone(DEFINITION.search(text),
                              f'{path.name} defines engage_clock_advance; keep it in the header only')
            self.assertIsNone(FIXED_DEFINITION.search(text),
                              f'{path.name} defines engage_fixed_advance; keep it in the header only')


if __name__ == '__main__':
    unittest.main()
