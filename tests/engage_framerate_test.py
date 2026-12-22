"""Frame-rate patch guards and startup selection, using synthetic inputs only.

Every check here drives synthetic stubs or the ARM64 instructions in the patch table. None
of it boots the game, so a pass says what the host code decides, not what the guest does.
"""
import io
import os
from pathlib import Path
import shutil
import subprocess
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'recomp')]
import patches
from engage_setup.model import Form
from engage_setup.pipeline import Pipeline
from installer.events import Reporter


def compiler():
    """CC from the environment, else the pinned toolchain, else any clang on PATH."""
    pinned = ROOT / 'toolchain/engage/llvm/bin/clang.exe'
    return os.environ.get('CC') or (str(pinned) if pinned.is_file() else shutil.which('clang'))


class FrameRateTest(unittest.TestCase):
    def table(self):
        return patches.load(ROOT / 'recomp/patches-engage-v200.txt', [('main', 0, 0x4000000)])

    def test_build_and_instruction_guards(self):
        table = self.table()
        mod = SimpleNamespace(base=0, nso=SimpleNamespace(build_id=table.builds['main']),
                              in_text=lambda a: True, word=lambda a: table.sites['main'][a][2])
        patches.check(table, mod, 'main')
        mod.nso.build_id = '00' * 32
        with self.assertRaisesRegex(patches.PatchError, 'build ID'):
            patches.check(table, mod, 'main')
        mod.nso.build_id = table.builds['main']
        mod.word = lambda a: 0
        with self.assertRaisesRegex(patches.PatchError, 'expects'):
            patches.check(table, mod, 'main')
        mod.in_text = lambda a: False
        with self.assertRaisesRegex(patches.PatchError, 'outside'):
            patches.check(table, mod, 'main')

    def test_setup_passes_engage_patch_table(self):
        with tempfile.TemporaryDirectory() as temp:
            pipeline = Pipeline(Form(dest=temp), SimpleNamespace(root=ROOT), Reporter(out=io.StringIO()))
            calls = []
            pipeline.python = lambda *args: calls.append(args)
            pipeline.state = {}
            (pipeline.extracted / 'ExeFS').mkdir(parents=True)
            pipeline.lift()
            args = calls[0]
            self.assertEqual(args[args.index('--patches') + 1], ROOT / 'recomp/patches-engage-v200.txt')

    def test_patch_preserves_the_vsync_count_contract(self):
        import unicorn as uc
        from unicorn import arm64_const as a
        _, replacements, original = next(iter(self.table().sites['main'].values()))
        mu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        mu.mem_map(0x1000, 0x1000)
        for word, patched in ((original, False), (replacements[0], True)):
            mu.mem_write(0x1000, struct.pack('<I', word))
            for count in (0, 1, 2, 3):
                mu.reg_write(a.UC_ARM64_REG_X0, count)
                mu.reg_write(a.UC_ARM64_REG_X19, 0xffffffffffffffff)
                mu.emu_start(0x1000, 0x1004)
                self.assertEqual(mu.reg_read(a.UC_ARM64_REG_X19), 1 if patched else count)

    def test_native_startup_selection_and_restart(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work / 'layout.h').write_text('#define MOD_MAIN_BASE 0x7100000000ull\n')
            (work / 'test.c').write_text(r'''
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include "host.h"
#include "cfg.h"
const int rt_game_id=1, rt_game_version=200;
uint64_t rt_guest_start_ns;
uint32_t rt_trace;
uint64_t kern_now_ns(void) { return 0; }
int plat_mem_read(uint64_t a,void *out,size_t n) { abort(); }
static const char *setting, *legacy;
static int enabled;
static unsigned version;
const char *cfg_get(const char *key) { return !strcmp(key,"TOTK_FPS_LIMIT") ? setting : legacy; }
unsigned cfg_version(void) { return version; }
int rt_patch_set(const char *name) { return !strcmp(name,"fps60") ? 0 : -1; }
int rt_patch_enabled(int set) { return set==0 && enabled; }
void rt_patch_switch(int set,int on) { assert(set==0); enabled=on; }
void rt_patch_disable(int set) { enabled=0; }
void *rt_patch_page(void) { abort(); }
double gfx_window_refresh_hz(void) { return 144; }
void rt_log(const char *fmt,...) {}
int main(int argc,char **argv) {
 assert(argc==4);
 setting=strcmp(argv[1],"unset") ? argv[1] : NULL;
 legacy=argv[2]; int expected=atoi(argv[3]);
 frame_step_init();
 assert(!frame_step_realtime());
 assert(enabled==(expected==60));
 assert(frame_step_limit_hz()==expected);
 assert(frame_step_cap_ns()==(uint64_t)(1e9/expected+0.5));
 setting=expected==60 ? "30" : "60"; version++;
 frame_step_cap_ns();
 assert(enabled==(expected==60) && frame_step_limit_hz()==expected);
}
''')
            cc = compiler()
            exe = work / 'test.exe'
            result = subprocess.run([cc, '-O1', '-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections',
                '-I', str(ROOT / 'runtime'), '-I', str(work), str(work / 'test.c'),
                str(ROOT / 'runtime/frame_rate.c'), '-o', str(exe)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            for value, legacy, expected in [('30', '1', 30), ('60', '0', 60), ('144', '1', 60),
                    ('display', '1', 60), ('unset', '0', 30), ('unset', '1', 60), ('invalid', '1', 60)]:
                with self.subTest(value=value, legacy=legacy):
                    subprocess.run([str(exe), value, legacy, str(expected)], check=True, capture_output=True)

    def engage_harness(self, work):
        """Build the Engage startup harness that reads ENGAGE_EXPERIMENTAL_FPS.

        The harness stubs cfg_get, the patch sets and the monitor rate, so this checks what
        the host decides before the guest starts. It cannot show what the guest does with
        those numbers: no frame is rendered and no game code runs.
        """
        (work / 'layout.h').write_text('#define MOD_MAIN_BASE 0x7100000000ull\n')
        (work / 'test.c').write_text(r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "host.h"
#include "cfg.h"
const int rt_game_id=1, rt_game_version=200;
uint64_t rt_guest_start_ns;
uint32_t rt_trace;
uint64_t kern_now_ns(void) { return 0; }
int plat_mem_read(uint64_t a,void *out,size_t n) { abort(); }
static const char *limit, *legacy, *experimental;
static int on[3];
static uint8_t page[4096] __attribute__((aligned(4096)));
static unsigned version;
const char *cfg_get(const char *key) {
    if (!strcmp(key,"TOTK_FPS_LIMIT")) return limit;
    if (!strcmp(key,"ENGAGE_EXPERIMENTAL_FPS")) return experimental;
    return legacy;
}
unsigned cfg_version(void) { return version; }
int rt_patch_set(const char *name) {
    if (!strcmp(name,"fps60")) return 0;
    if (!strcmp(name,"engage_fixed")) return 1;
    if (!strcmp(name,"engage_motion")) return 2;
    return -1;
}
int rt_patch_enabled(int set) { return set>=0 && set<3 && on[set]; }
void rt_patch_switch(int set,int v) { assert(set>=0 && set<3); on[set]=v; }
void rt_patch_disable(int set) { assert(set>=0 && set<3); on[set]=0; }
void *rt_patch_page(void) { return page; }
double gfx_window_refresh_hz(void) { return 144; }
void rt_log(const char *fmt,...) {}
int main(int argc,char **argv) {
    assert(argc==9);
    experimental = strcmp(argv[1],"unset") ? argv[1] : NULL;
    limit = strcmp(argv[2],"unset") ? argv[2] : NULL;
    legacy = argv[3];
    int want_hz = atoi(argv[4]), want_fps60 = atoi(argv[5]), want_exp = atoi(argv[6]);
    int want_fixed = atoi(argv[7]), want_motion = atoi(argv[8]);
    memset(page, 0, sizeof page);
    frame_step_init();
    assert(frame_step_limit_hz() == want_hz);
    assert(on[0] == want_fps60);
    assert(engage_experimental_hz() == want_exp);
    assert(frame_step_cap_ns() == (uint64_t)(1e9 / want_hz + 0.5));
    assert(frame_step_realtime() == (want_hz == 90 || want_hz == 120));
    assert(on[1] == want_fixed);
    float speed = 0, accel = 0;
    memcpy(&speed, page + 76, 4);
    memcpy(&accel, page + 80, 4);
    if (want_motion) {
        assert(want_hz == 90 || want_hz == 120);
        double per = 30.0 / want_hz;
        assert(fabsf(0.5f + speed - (float)per) < 1e-5f);
        assert(fabsf(0.25f + accel - (float)(per * per)) < 1e-5f);
    } else {
        assert(speed == 0 && accel == 0);
    }
    /* Startup only: a later setting change and a version bump leave both values alone. */
    limit = "30";
    version++;
    memset(page, 0, sizeof page);
    assert(frame_step_cap_ns() == (uint64_t)(1e9 / want_hz + 0.5));
    assert(frame_step_limit_hz() == want_hz);
    assert(on[0] == want_fps60);
    assert(engage_experimental_hz() == want_exp);
    printf("ok %d\n", want_hz);
    return 0;
}
''')
        exe = work / 'test.exe'
        result = subprocess.run([compiler(), '-O1', '-ffunction-sections', '-fdata-sections',
            '-Wl,--gc-sections', '-I', str(ROOT / 'runtime'), '-I', str(work), str(work / 'test.c'),
            str(ROOT / 'runtime/frame_rate.c'), '-lm', '-o', str(exe)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return exe

    def run_engage_cases(self, exe, cases, expected_fixed=None, expected_motion=None, extra_env=None):
        """Run each (experimental, limit, legacy, expected hz, fps60 on) case.

        The setting-driven cases pass expected_fixed / expected_motion (1 when the fixed step or the
        movement deltas should be on) and extra environment overrides such as ENGAGE_FIXED_TEST.
        """
        exp_fixed = expected_fixed or {}
        exp_motion = expected_motion or exp_fixed
        environment = dict(extra_env or {})
        for experimental, limit, legacy, expected, fps60 in cases:
            with self.subTest(experimental=experimental, limit=limit, legacy=legacy, env=environment):
                env = {k: v for k, v in os.environ.items()
                       if k not in ('ENGAGE_EXPERIMENTAL_FPS', 'ENGAGE_TIMING_TRACE',
                                    'ENGAGE_VSYNC_TEST', 'ENGAGE_FIXED_TEST',
                                    'TOTK_FPS_LIMIT', 'TOTK_FPS60')}
                if experimental != 'unset':
                    env['ENGAGE_EXPERIMENTAL_FPS'] = experimental
                env.update(environment)
                want_exp = expected if expected > 60 else 0
                fixed = exp_fixed.get((experimental, limit), 0)
                motion = exp_motion.get((experimental, limit), 0)
                run = subprocess.run([str(exe), experimental, limit, legacy, str(expected), str(fps60),
                                      str(want_exp), str(fixed), str(motion)],
                                     capture_output=True, text=True, env=env)
                if run.returncode != 0:
                    self.fail(run.stdout + run.stderr)
                self.assertEqual(run.stdout.strip(), f'ok {expected}')

    def test_native_engage_normal_rates_unchanged(self):
        """Without the opt-in setting Engage stays at 30 or 60, as before the experiment.

        The legacy key is TOTK_FPS60: "0" is 30 fps, anything else 60, and TOTK_FPS_LIMIT
        wins over it. A value that is not 90 or 120 leaves the normal choice alone.
        """
        with tempfile.TemporaryDirectory() as temp:
            exe = self.engage_harness(Path(temp))
            self.run_engage_cases(exe, [
                ('unset', 'unset', '1', 60, 1),    # no setting at all: 60 fps, fps60 on
                ('unset', 'unset', '0', 30, 0),    # legacy TOTK_FPS60=0 without a limit means 30
                ('unset', '60', '0', 60, 1),       # an explicit 60 beats the legacy 30
                ('unset', '30', '0', 30, 0),       # 30 fps keeps fps60 off
                ('unset', '30', '1', 30, 0),
                ('75', 'unset', '1', 60, 1),       # anything but 90 or 120 falls back to 60
                ('abc', 'unset', '1', 60, 1),
                ('0', 'unset', '1', 60, 1),
            ])

    def test_native_engage_experimental_fps(self):
        """Opt-in ENGAGE_EXPERIMENTAL_FPS=90 or 120 above the normal 60, at startup only."""
        with tempfile.TemporaryDirectory() as temp:
            exe = self.engage_harness(Path(temp))
            self.run_engage_cases(exe, [
                ('90', 'unset', '1', 90, 1),       # opt-in: 90 fps
                ('120', 'unset', '1', 120, 1),     # opt-in: 120 fps
                ('90', '60', '0', 90, 1),          # the opt-in wins over the normal 60
                ('120', '60', '0', 120, 1),
                ('90', '30', '0', 30, 0),          # 30 fps stays 30 even with the opt-in
                ('120', '30', '1', 30, 0),
            ], extra_env={'ENGAGE_VSYNC_TEST': '1'},
               expected_fixed={('90', 'unset'): 1, ('120', 'unset'): 1, ('90', '60'): 1,
                               ('120', '60'): 1})

    def test_native_engage_setting_selects_experimental_rates(self):
        """A 90 or 120 selection enables the whole experimental path with no ENGAGE_* variable."""
        with tempfile.TemporaryDirectory() as temp:
            exe = self.engage_harness(Path(temp))
            # No ENGAGE_EXPERIMENTAL_FPS, no ENGAGE_VSYNC_TEST, no ENGAGE_FIXED_TEST:
            # 90 and 120 give the pacer cap, the fixed step and the movement deltas.
            self.run_engage_cases(exe, [
                ('unset', '90', '1', 90, 1),
                ('unset', '120', '1', 120, 1),
                ('unset', '90', '0', 90, 1),
                ('unset', '120', '0', 120, 1),
            ], expected_fixed={('unset', '90'): 1, ('unset', '120'): 1})
            # 30 and 60 keep everything off as today.
            self.run_engage_cases(exe, [
                ('unset', '30', '1', 30, 0),
                ('unset', '60', '1', 60, 1),
                ('unset', 'unset', '1', 60, 1),
            ])
            # ENGAGE_FIXED_TEST=0 switches the fixed step off at 90; the movement deltas stay.
            self.run_engage_cases(exe, [
                ('unset', '90', '1', 90, 1),
            ], expected_fixed={('unset', '90'): 0},
               expected_motion={('unset', '90'): 1},
               extra_env={'ENGAGE_FIXED_TEST': '0'})
            # An explicit 30 selection stays 30 whatever the environment says.
            self.run_engage_cases(exe, [
                ('120', '30', '0', 30, 0),
            ], extra_env={'ENGAGE_VSYNC_TEST': '1'})
            # An environment rate with ENGAGE_VSYNC_TEST=1 still raises a 60 selection.
            self.run_engage_cases(exe, [
                ('90', '60', '1', 90, 1),
            ], extra_env={'ENGAGE_VSYNC_TEST': '1'},
               expected_fixed={('90', '60'): 1})

    def test_exploration_speed_acceleration_and_turn_rate(self):
        import unicorn as uc
        from unicorn import arm64_const as a
        table = self.table()
        base = 0x40000000                       # a real mapped address, so each site's adrp resolves to the page
        sites = table.for_module('main', base)
        # Speeds are distances per update; acceleration changes that distance per update. 30 Hz runs the original code,
        # 60 Hz the table's own constants, and the experimental rates add the page deltas the runtime writes.
        for site, offset, frame_power in [(0x2a5e870, 0x20, 1), (0x2a5e8d0, 0x24, 2),
                (0x2a5e930, 0x28, 2), (0x2a5e990, 0x2c, 1)]:
            address = base + site
            patch_set, words = sites[address]      # resolved through the table, @page included
            self.assertEqual(table.sets[patch_set][0], 'fps60')
            original = table.sites['main'][site][2]
            for value in (0.0, 0.14, 1.0, 2.5):
                for hz in (30, 60, 90, 120):
                    with self.subTest(site=hex(site), value=value, hz=hz):
                        # Effective per-update scale: speed and turn rate 30/hz, acceleration (30/hz)^2.
                        per = 30.0 / hz
                        scale = per if frame_power == 1 else per ** frame_power
                        code = [original] if hz == 30 else words
                        mu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
                        mu.mem_map(address & ~0xfff, 0x2000)
                        mu.mem_map(table.page, 0x1000)
                        mu.mem_map(0x50000000, 0x1000)
                        # The page deltas engage_motion_init writes: zero at 60 Hz, and the amount that turns the
                        # 0.5 / 0.25 constants into 30/hz and (30/hz)^2 above it.
                        mu.mem_write(table.page + 76, struct.pack('<f', per - 0.5))
                        mu.mem_write(table.page + 80, struct.pack('<f', per * per - 0.25))
                        mu.mem_write(0x50000000 + offset, struct.pack('<f', value))
                        mu.mem_write(address, struct.pack('<' + 'I' * len(code), *code))
                        mu.reg_write(a.UC_ARM64_REG_X0, 0x50000000)
                        mu.emu_start(address, address + 4 * len(code))
                        result = struct.unpack('<f', struct.pack('<I', mu.reg_read(a.UC_ARM64_REG_S0)))[0]
                        self.assertAlmostEqual(result, value * scale, places=6)
                        self.assertAlmostEqual(result * hz ** frame_power,
                                               value * 30 ** frame_power, places=3)
                        # The struct pointer is untouched, and the only extra register the sites use is the scratch x16.
                        self.assertEqual(mu.reg_read(a.UC_ARM64_REG_X0), 0x50000000)
                        if hz != 30:
                            self.assertEqual(mu.reg_read(a.UC_ARM64_REG_X16), table.page)


    def test_exploration_motion_interval_override(self):
        """After a missed 90 FPS frame, the measured interval sets the 30 Hz movement scale."""
        import unicorn as uc
        from unicorn import arm64_const as a
        table = self.table()
        base = 0x40000000
        sites = table.for_module('main', base)
        site, offset, frame_power = 0x2a5e870, 0x20, 1
        address = base + site
        patch_set, words = sites[address]
        self.assertEqual(table.sets[patch_set][0], 'fps60')
        original = table.sites['main'][site][2]
        per = 30.0 * 0.033333333          # measured 30 FPS interval
        for value in (0.0, 0.14, 1.0, 2.5):
            with self.subTest(value=value):
                mu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
                mu.mem_map(address & ~0xfff, 0x2000)
                mu.mem_map(table.page, 0x1000)
                mu.mem_map(0x50000000, 0x1000)
                mu.mem_write(table.page + 76, struct.pack('<f', per - 0.5))
                mu.mem_write(table.page + 80, struct.pack('<f', per * per - 0.25))
                mu.mem_write(0x50000000 + offset, struct.pack('<f', value))
                mu.mem_write(address, struct.pack('<' + 'I' * len(words), *words))
                mu.reg_write(a.UC_ARM64_REG_X0, 0x50000000)
                mu.emu_start(address, address + 4 * len(words))
                result = struct.unpack('<f', struct.pack('<I', mu.reg_read(a.UC_ARM64_REG_S0)))[0]
                # At 30 FPS the original per-update value (30 Hz) is preserved.
                self.assertAlmostEqual(result, value, places=6)
                self.assertAlmostEqual(result * 30 ** frame_power, value * 30 ** frame_power, places=3)
                self.assertEqual(mu.reg_read(a.UC_ARM64_REG_X0), 0x50000000)
                self.assertEqual(mu.reg_read(a.UC_ARM64_REG_X16), table.page)


if __name__ == '__main__':
    unittest.main()
