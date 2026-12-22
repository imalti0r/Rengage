"""The experimental Engage guest vsync rate, compiled from the real helper in runtime/gfx_present.c.

The helper is extracted from the source text rather than copied, so the test exercises the shipped code and fails if
the function moves or changes shape. Stubs stand in for the rest of the runtime; no game content is needed.
"""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'runtime/gfx_present.c'
DEFAULT_CC = ROOT / 'toolchain/engage/llvm/bin/clang.exe'


def extract_function(text, name, source=SOURCE):
    """The definition of `name` (its return type included) with its body, by brace matching."""
    start = re.search(r'^[ \t]*(?:static[ \t]+)?[A-Za-z_][^\n;{}]*\b' + re.escape(name) + r'\s*\([^\n;{}]*\)\s*\{', text, re.M)
    if not start:
        raise AssertionError(f'{name} is not defined in {source}')
    opened = text.index('{', start.start())
    depth = 0
    for index in range(opened, len(text)):
        if text[index] == '{':
            depth += 1
        elif text[index] == '}':
            depth -= 1
            if depth == 0:
                return text[start.start():index + 1]
    raise AssertionError(f'{name} has no closing brace in {source}')


class EngageVsyncTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = SOURCE.read_text(encoding='utf-8')
        helper = extract_function(text, 'vsync_rate_hz')
        rate = re.search(r'^#define VSYNC_HZ (\d+)$', text, re.M)
        if not rate:
            raise AssertionError('VSYNC_HZ is not defined in gfx_present.c')
        cls.source = text
        cls.helper = helper
        # The thread and the pacing query must both use the selected rate, not the constant.
        cls.hz_define = rate.group(1)

        cc = os.environ.get('CC')
        if not cc:
            cc = str(DEFAULT_CC) if DEFAULT_CC.is_file() else None
        if not cc or not Path(cc).is_file():
            raise unittest.SkipTest('Clang is not installed')

        cls.temp = tempfile.TemporaryDirectory()
        work = Path(cls.temp.name)
        cls.cc = cc
        cls.exe = work / 'vsync.exe'
        (work / 'test.c').write_text(
            '#include <stdio.h>\n'
            '#include <stdlib.h>\n'
            '#include <string.h>\n'
            f'#define VSYNC_HZ {cls.hz_define}\n'
            f'{helper}\n'
            '\n'
            'static const char *arg(const char *s) { return s && strcmp(s, "-") ? s : NULL; }\n'
            'int main(int argc, char **argv) {\n'
            '    if (argc != 6) return 2;\n'
            '    printf("%d\\n", vsync_rate_hz(atoi(argv[1]), arg(argv[2]), arg(argv[3]), arg(argv[4]),\n'
            '                                 arg(argv[5])));\n'
            '    return 0;\n'
            '}\n', encoding='utf-8')
        command = [cc, '-std=gnu11', '-O1', '-Wall', '-Wextra', '-Werror', str(work / 'test.c'),
                   '-o', str(cls.exe)]
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(result.stdout + result.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def rate(self, engage, fps=None, test=None, limit=None, fps60=None):
        args = [str(self.exe), '1' if engage else '0'] + [v if v is not None else '-' for v in (fps, test, limit, fps60)]
        return int(subprocess.check_output(args, encoding='utf-8').strip())

    def test_normal_runs_stay_at_60(self):
        for engage in (0, 1):
            for fps in (None, '30', '60', '90', '120', '144', 'display'):
                for test in (None, '0', '1'):
                    with self.subTest(engage=engage, fps=fps, test=test):
                        expected = 60
                        if engage and test == '1' and fps in ('90', '120'):
                            expected = int(fps)
                        self.assertEqual(self.rate(engage, fps, test), expected)

    def test_other_games_never_move_the_event(self):
        for fps in ('90', '120'):
            with self.subTest(fps=fps):
                self.assertEqual(self.rate(0, fps, '1'), 60)
                self.assertEqual(self.rate(0, fps, '1', limit=fps), 60)

    def test_experiment_uses_the_requested_rate(self):
        self.assertEqual(self.rate(1, '90', '1'), 90)
        self.assertEqual(self.rate(1, '120', '1'), 120)

    def test_explicit_30_fps_keeps_60(self):
        for fps in ('90', '120'):
            with self.subTest(fps=fps):
                self.assertEqual(self.rate(1, fps, '1', limit='30'), 60)
                self.assertEqual(self.rate(1, fps, '1', fps60='0'), 60)
                self.assertEqual(self.rate(1, fps, '1', limit='', fps60='0'), 60)
                # A limit other than 30 is not an explicit 30 request.
                self.assertEqual(self.rate(1, fps, '1', limit='60'), int(fps))
                self.assertEqual(self.rate(1, fps, '1', limit='', fps60='1'), int(fps))

    def test_thread_and_query_use_the_selected_rate(self):
        # The thread's schedule, its stall recovery and the pacing query all read the stored rate.
        self.assertIn('uint64_t hz = (uint64_t)g_vs_hz;', self.source)
        self.assertIn('(n + 1) * VSYNC_NS / hz', self.source)
        self.assertEqual(self.source.count('VSYNC_NS / hz'), 2)
        self.assertIn('plat_xchg32(&g_vs_hz, hz)', self.source)
        self.assertIn('g_vs_start_ns + tick * VSYNC_NS / (uint64_t)plat_cas32(&g_vs_hz, 0, 0)', self.source)
        self.assertNotIn('VSYNC_NS / VSYNC_HZ', self.source)

    def test_selection_is_logged(self):
        self.assertIn('experimental guest vsync at %d Hz', self.source)
        self.assertIn('from the frame-rate setting', self.source)

    def test_setting_selects_the_rate_without_environment(self):
        """A 90 or 120 setting moves the guest vsync with no environment variable."""
        for limit in ('90', '120'):
            with self.subTest(limit=limit):
                self.assertEqual(self.rate(1, None, None, limit=limit), int(limit))
                self.assertEqual(self.rate(1, '30', '0', limit=limit), int(limit))
                self.assertEqual(self.rate(1, '120' if limit == '90' else '90', None, limit=limit), int(limit))

    def test_setting_30_stays_at_60_even_with_environment(self):
        for fps in ('90', '120'):
            with self.subTest(fps=fps):
                self.assertEqual(self.rate(1, fps, '1', limit='30'), 60)
                self.assertEqual(self.rate(1, fps, '1', fps60='0'), 60)
                self.assertEqual(self.rate(1, fps, '1', limit='', fps60='0'), 60)

    def test_setting_60_keeps_60_without_environment(self):
        self.assertEqual(self.rate(1, None, None, limit='60'), 60)
        self.assertEqual(self.rate(1, '30', '0', limit='60'), 60)

    def run_c(self, text, name):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            source = work / 'test.c'
            exe = work / name
            source.write_text(text, encoding='utf-8')
            result = subprocess.run([self.cc, '-std=gnu11', '-O1', '-Wall', '-Wextra', '-Werror',
                                     str(source), '-o', str(exe)], capture_output=True, text=True)
            if result.returncode:
                raise RuntimeError(result.stdout + result.stderr)
            return subprocess.check_output([str(exe)], encoding='utf-8').split()

    def test_foreground_query_win32(self):
        """wsys_foreground is true only when the window owns GetForegroundWindow."""
        text = (ROOT / 'runtime/gfx_window_win.c').read_text(encoding='utf-8')
        helper = extract_function(text, 'wsys_foreground', ROOT / 'runtime/gfx_window_win.c')
        self.assertEqual(self.run_c(
            '#include <stdio.h>\n'
            'static long g_hwnd, foreground;\n'
            'static long GetForegroundWindow(void) { return foreground; }\n'
            f'{helper}\n'
            'int main(void) {\n'
            '    g_hwnd = 0; foreground = 0; printf("%d\\n", wsys_foreground());\n'
            '    g_hwnd = 7; foreground = 9; printf("%d\\n", wsys_foreground());\n'
            '    g_hwnd = 7; foreground = 7; printf("%d\\n", wsys_foreground());\n'
            '    return 0;\n'
            '}\n', 'fg_win.exe'), ['0', '0', '1'])

    def test_foreground_query_sdl(self):
        """wsys_foreground is true only when the window has SDL's keyboard focus."""
        text = (ROOT / 'runtime/gfx_window_sdl.c').read_text(encoding='utf-8')
        helper = extract_function(text, 'wsys_foreground', ROOT / 'runtime/gfx_window_sdl.c')
        self.assertEqual(self.run_c(
            '#include <stdio.h>\n'
            'static void *g_win, *focus;\n'
            'static void *SDL_GetKeyboardFocus(void) { return focus; }\n'
            f'{helper}\n'
            'int main(void) {\n'
            '    int a, b;\n'
            '    g_win = 0; focus = 0; printf("%d\\n", wsys_foreground());\n'
            '    g_win = &a; focus = &b; printf("%d\\n", wsys_foreground());\n'
            '    g_win = &a; focus = &a; printf("%d\\n", wsys_foreground());\n'
            '    return 0;\n'
            '}\n', 'fg_sdl.exe'), ['0', '0', '1'])

    def test_foreground_forwarding_and_focus_log(self):
        """gfx_window_foreground forwards to wsys_foreground; the focus log reports the foreground state."""
        helper = extract_function(self.source, 'gfx_window_foreground')
        self.assertEqual(self.run_c(
            '#include <stdio.h>\n'
            'static int fg;\n'
            'static int wsys_foreground(void) { return fg; }\n'
            f'{helper}\n'
            'int main(void) {\n'
            '    fg = 0; printf("%d\\n", gfx_window_foreground());\n'
            '    fg = 1; printf("%d\\n", gfx_window_foreground());\n'
            '    return 0;\n'
            '}\n', 'fg_fwd.exe'), ['0', '1'])
        self.assertIn('the focus (foreground %d)', self.source)
        self.assertIn('wsys_foreground()', self.source)


if __name__ == '__main__':
    unittest.main()
