import os
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engage_setup import dpi, launcher


class DpiTest(unittest.TestCase):
    def test_scaling_follows_the_primary_monitor(self):
        class Root:
            tk = type('Tk', (), {'call': lambda self, *a: None})()

        for reported, expected in ((96, 1.0), (120, 1.25), (144, 1.5), (192, 2.0)):
            root = Root()   # a fresh root: scaled() caches the factor on it
            with self.subTest(dpi=reported), patch.object(dpi, 'dpi', return_value=reported), \
                    patch.object(dpi.os, 'name', 'posix'):
                self.assertAlmostEqual(dpi.apply(root), expected, places=3)
                self.assertEqual(dpi.scaled(root, (1120, 710)), (round(1120 * expected), round(710 * expected)))

    def test_enable_is_harmless_off_windows(self):
        with patch.object(dpi.os, 'name', 'posix'):
            self.assertFalse(dpi.enable())


class LauncherResolutionTest(unittest.TestCase):
    def test_the_launcher_offers_the_4k_sizes(self):
        # Engage: the window size is the game resolution, so that row carries the 4K sizes
        values = launcher.SETTINGS['window_size'][3]
        self.assertIn('3200x1800', values)
        self.assertIn('3840x2160', values)

    def test_the_launcher_settings_match_the_in_game_screen_tab(self):
        from engage_setup import launcher as ops
        # the rows the in-game Screen tab has that the launcher had none of
        for key in ('upscaler', 'dlss_mode', 'sharpness', 'aspect', 'render_scale', 'vk_present'):
            self.assertIn(key, ops.SETTINGS)
        self.assertEqual(ops.SETTINGS['upscaler'][3]['dlss'], 'NVIDIA DLSS')
        self.assertEqual(list(ops.SETTINGS['dlss_mode'][3]), ['dlaa', 'quality', 'balanced', 'performance', 'ultra'])
        # Engage takes its game resolution from the window, so the stale separate row is gone
        self.assertNotIn('output_res', ops.SETTINGS)

    def test_dlss_rows_follow_the_upscaler(self):
        from engage_setup import launcher as ops
        # sharpness now applies to both upscalers (FSR's RCAS and DLSS's output mask), so only the DLSS mode row follows
        self.assertEqual([ops.row_visible(k, {'upscaler': 'dlss'}) for k in ('dlss_mode', 'sharpness')], [True, True])
        self.assertEqual([ops.row_visible(k, {'upscaler': 'fsr'}) for k in ('dlss_mode', 'sharpness')], [False, True])
        self.assertEqual([ops.row_visible(k, {'upscaler': 'bilinear'}) for k in ('dlss_mode', 'sharpness')],
                         [False, True])
        self.assertTrue(ops.row_visible('window_size', {'upscaler': 'dlss'}))

    def test_the_ultrawide_sizes_match_both_menus(self):
        # The launcher's Window size row and the in-game Screen tab's row offer the same sizes, in the same order:
        # the 16:9 ones, then the 21:9 and 32:9 monitor sizes. Engage skips 1366x768 (resolution.c engage_window_size
        # replaces it with 1280x720), so the menu's table drops it for this game and the launcher never had it.
        menu = (Path(__file__).resolve().parents[1] / 'runtime/ui/menu.cpp').read_text(encoding='utf-8')
        block = menu.split('static const int kSizes[][2] = {', 1)[1].split('};', 1)[0]
        sizes = [f'{w}x{h}' for w, h in re.findall(r'\{(\d+),\s*(\d+)\}', block)]
        sizes = [s for s in sizes if s != '1366x768']
        self.assertEqual(list(launcher.SETTINGS['window_size'][3]), sizes)
        for wide in ('2560x1080', '3440x1440', '3840x1600', '5120x2160', '3840x1080', '5120x1440'):
            self.assertIn(wide, sizes)


if __name__ == '__main__':
    unittest.main()
