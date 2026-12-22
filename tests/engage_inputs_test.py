"""Synthetic headers test input rejection without any game data."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from engage_inputs import BUILDS, DLC_SPECS, inspect_dlcs, inspect_inputs
from check_content import problems_for

ROOT = Path(__file__).resolve().parents[1]


class EngageInputsTest(unittest.TestCase):
    def test_optional_dlc_still_rejects_incomplete_package(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.assertEqual(inspect_dlcs(root, require_all=False), [])
            (root / '2').mkdir()
            with self.assertRaisesRegex(ValueError, 'DLC 2'):
                inspect_dlcs(root, require_all=False)
            (root / '2/h0').touch()
            self.assertEqual([r['index'] for r in inspect_dlcs(root, require_all=False)], [2])

    def test_both_dlc_markers_are_required(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with self.assertRaisesRegex(ValueError, 'DLC 1'):
                inspect_dlcs(root)
            for index, marker in DLC_SPECS.values():
                folder = root / str(index)
                folder.mkdir()
                (folder / marker).touch()
            self.assertEqual(len(inspect_dlcs(root)), 2)
            (root / '2' / 'h0').write_bytes(b'bad')
            with self.assertRaisesRegex(ValueError, 'DLC 2'):
                inspect_dlcs(root)

    def test_content_boundary(self):
        for name in ('scene.bundle', 'data.unity3d', 'shared.assets', 'shared.resS',
                     'audio.wem', 'audio.bnk', 'global-metadata.dat',
                     'unity default resources', 'unity_builtin_extra', 'control.nacp', 'icon.jpg', 'engage.ico'):
            with self.subTest(name=name):
                self.assertTrue(problems_for(Path(name)))
        self.assertEqual(problems_for(Path('engage_inputs.py')), [])

    def test_inputs_and_rejections(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name, build in BUILDS.items():
                header = bytearray(0x100)
                header[:4] = b'NSO0'
                header[0x40:0x40 + len(bytes.fromhex(build))] = bytes.fromhex(build)
                (root / name).write_bytes(header)
            report = inspect_inputs(root)
            self.assertEqual(set(report['exefs_sha256']), set(BUILDS))
            self.assertFalse(report['romfs_marker_present'])
            with self.assertRaisesRegex(ValueError, 'RomFS'):
                inspect_inputs(root, root)
            (root / 'Data').mkdir()
            (root / 'Data' / 'data.unity3d').touch()
            self.assertTrue(inspect_inputs(root, root)['romfs_marker_present'])
            header[0x40] ^= 0xFF
            (root / 'sdk').write_bytes(header)
            with self.assertRaisesRegex(ValueError, 'build ID'):
                inspect_inputs(root)
            (root / 'sdk').write_bytes(b'NSO0')
            with self.assertRaisesRegex(ValueError, 'complete header'):
                inspect_inputs(root)
            (root / 'sdk').unlink()
            with self.assertRaises(FileNotFoundError):
                inspect_inputs(root)


def compiler():
    """CC from the environment, else the pinned toolchain, else any clang on PATH."""
    pinned = ROOT / 'toolchain/engage/llvm/bin/clang.exe'
    return os.environ.get('CC') or (str(pinned) if pinned.is_file() else shutil.which('clang'))


def extract_function(text, name):
    """The definition of `name` (its return type included) with its body, by brace matching."""
    start = re.search(r'^[ \t]*(?:static[ \t]+)?[A-Za-z_][^\n;{}]*\b' + re.escape(name) + r'\s*\([^\n;{}]*\)\s*\{',
                      text, re.M)
    if not start:
        raise AssertionError(f'{name} is not defined in runtime/input.c')
    opened = text.index('{', start.start())
    depth = 0
    for index in range(opened, len(text)):
        if text[index] == '{':
            depth += 1
        elif text[index] == '}':
            depth -= 1
            if depth == 0:
                return text[start.start():index + 1]
    raise AssertionError(f'{name} has no closing brace in runtime/input.c')


SCRIPT_HARNESS = r'''
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static uint64_t host_ns, tick;
static int64_t world_us = -1;
uint64_t kern_now_ns(void) { return host_ns; }
uint64_t frame_step_ticks(void) { return tick; }
int64_t frame_step_world_us(void) { return world_us; }
struct { uint64_t frames; } gfx_counters;

static char logbuf[8192];
static size_t logn;
static int log_lines;
void rt_log(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(logbuf + logn, sizeof logbuf - logn, fmt, ap);
    va_end(ap);
    if (n > 0) logn += (size_t)n;
    if (logn > sizeof logbuf - 2) logn = sizeof logbuf - 2;
    logbuf[logn++] = '\n';
    logbuf[logn] = 0;
    log_lines++;
}

@SCRIPT_EV@
static ScriptEv *script_ev;
static int script_n, script_state, script_mixed;
static void script_load(void) {}
@SCRIPT_APPLY@

static void reset_log(void) {
    memset(logbuf, 0, sizeof logbuf);
    logn = 0;
    log_lines = 0;
}

static void show(const char *name, uint64_t b) {
    printf("state %s bit %llu logs %d\n", name, (unsigned long long)b, log_lines);
}

static void dump_log(const char *tag) {
    char *line = logbuf;
    while (line && *line) {
        char *nl = strchr(line, '\n');
        if (nl) *nl = 0;
        printf("log %s %s\n", tag, line);
        if (!nl) break;
        line = nl + 1;
    }
}

int main(void) {
    int32_t sl[2] = {0, 0}, sr[2] = {0, 0};
    uint64_t b;

    script_mixed = 1;
    script_n = 1;
    script_state = 1;
    script_ev = (ScriptEv[1]){{.at = 100000, .hold = 800000, .bit = 0, .timed = 1, .text = "A"}};
    gfx_counters.frames = 7;

    host_ns = 5000123000ull; world_us = 100000; b = 0;
    script_apply(&b, sl, sr); show("timed_start", b);
    host_ns = 5300000000ull; world_us = 400000; b = 0;
    script_apply(&b, sl, sr); show("timed_hold", b);
    host_ns = 5649999000ull; world_us = 899999; b = 0;
    script_apply(&b, sl, sr); show("timed_before_end", b);
    host_ns = 5650623400ull; world_us = 900000; b = 0;
    script_apply(&b, sl, sr); show("timed_end", b);
    host_ns = 6500000000ull; world_us = 1500000; b = 0;
    script_apply(&b, sl, sr); show("timed_after", b);
    dump_log("timed");

    reset_log();
    script_mixed = 0;
    script_ev = (ScriptEv[1]){{.at = 10, .hold = 4, .bit = 1, .timed = 0, .text = "B"}};
    tick = 10; world_us = -1; gfx_counters.frames = 3;
    b = 0; script_apply(&b, sl, sr); show("tick_start", b);
    b = 0; script_apply(&b, sl, sr); show("tick_hold", b);
    tick = 14; b = 0; script_apply(&b, sl, sr); show("tick_end", b);
    tick = 20; b = 0; script_apply(&b, sl, sr); show("tick_after", b);
    dump_log("tick");

    reset_log();
    script_mixed = 1;
    script_ev = (ScriptEv[1]){{.at = 100000, .hold = 800000, .bit = 0, .timed = 1, .text = "A"}};
    host_ns = 1000000000ull; world_us = -1; gfx_counters.frames = 2;
    b = 0; script_apply(&b, sl, sr); show("timed_unstarted", b);
    world_us = 99999; b = 0; script_apply(&b, sl, sr); show("timed_early", b);
    dump_log("none");
    return 0;
}
'''


class ScriptTimingTest(unittest.TestCase):
    def test_timed_events_log_host_time_and_wall_hold(self):
        cc = compiler()
        if not cc or not Path(cc).is_file():
            raise unittest.SkipTest('Clang is not installed')
        source = (ROOT / 'runtime/input.c').read_text(encoding='utf-8')
        struct = re.search(r'typedef struct \{[^}]*\} ScriptEv;', source, re.S)
        self.assertIsNotNone(struct, 'ScriptEv is not defined in runtime/input.c')
        harness = (SCRIPT_HARNESS.replace('@SCRIPT_EV@', struct.group(0))
                                 .replace('@SCRIPT_APPLY@', extract_function(source, 'script_apply')))
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            (work / 'test.c').write_text(harness, encoding='utf-8')
            exe = work / 'script.exe'
            result = subprocess.run([cc, '-std=gnu11', '-O1', '-Wall', '-Wextra', '-Werror',
                                     str(work / 'test.c'), '-o', str(exe)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            output = subprocess.check_output([str(exe)], encoding='utf-8')
        states = [line for line in output.splitlines() if line.startswith('state ')]
        logs = [line for line in output.splitlines() if line.startswith('log ')]
        self.assertEqual(states, [
            'state timed_start bit 1 logs 1',
            'state timed_hold bit 1 logs 1',
            'state timed_before_end bit 1 logs 1',
            'state timed_end bit 0 logs 2',
            'state timed_after bit 0 logs 2',
            'state tick_start bit 2 logs 1',
            'state tick_hold bit 2 logs 1',
            'state tick_end bit 0 logs 1',
            'state tick_after bit 0 logs 1',
            'state timed_unstarted bit 0 logs 0',
            'state timed_early bit 0 logs 0',
        ])
        self.assertEqual(logs, [
            'log timed input: script frame 7 at 100.0 ms host 5000.123 ms: A',
            'log timed input: script frame 7 at 900.0 ms host 5650.623 ms: A hold end, 650.500 ms wall',
            'log tick input: script frame 3 tick 10: B',
        ])


if __name__ == '__main__':
    unittest.main()
