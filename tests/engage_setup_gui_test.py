"""The Engage setup window: optional extras, validation, and a simulated run with progress, cancel and finish.

    .venv-py314\\Scripts\\python tests\\engage_setup_gui_test.py

Every window is hidden and its layout is a temporary directory, so no game file, key, firmware, network or install
is touched. The pipeline subprocess is replaced by a fake that hands the window prepared event lines.
"""
import json
import os
from pathlib import Path
import queue
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engage_setup import gui as setup_gui  # noqa: E402
from installer.guilogic import DONE, RUNNING, SKIPPED  # noqa: E402

STEPS = ['check', 'extract', 'lift', 'compile', 'prepare', 'cleanup']


def make_layout(root):
    """A dev layout rooted in a temporary directory: nothing outside it is read or written."""
    runtime = root / 'runtime'
    runtime.mkdir(exist_ok=True)
    return SimpleNamespace(root=root, dev=True, release='0.1.0-test', channel='dev', runtime=runtime,
                           python=root / 'python.exe', llvm=root / 'llvm', deps=root / 'deps',
                           ninja=root / 'ninja.exe', extractor=root / 'nx_extract.exe',
                           xlate=root / 'xlate.exe', hostcheck=root / 'hostcheck.exe')


class FakeProcess:
    """Stands in for installer.guilogic.Process: prepared lines, then an exit code the test sets."""

    script = ()
    instances = []

    def __init__(self, command, cwd=None, helper_python=None, creationflags=None):
        self.command = command
        self.cwd = cwd
        self.lines = queue.Queue()
        for line in self.script:
            self.lines.put(line)
        self.exit_code = None
        self.cancelled = False
        FakeProcess.instances.append(self)

    def poll(self):
        return self.exit_code

    def cancel(self):
        self.cancelled = True
        self.exit_code = 3

    def kill(self):
        self.exit_code = -1


def start_event(dest):
    return {'type': 'start', 'release': 'test', 'mode': 'install', 'dest': str(dest),
            'log': str(dest) + '.log', 'steps': list(STEPS)}


def event_lines(*events):
    return [json.dumps(e) + '\n' for e in events]


@unittest.skipUnless(os.name == 'nt', 'the setup window is a Windows desktop wizard')
class SetupWindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import tkinter as tk
        except ImportError:
            raise unittest.SkipTest('no tkinter')
        try:
            probe = tk.Tk()
        except tk.TclError:
            raise unittest.SkipTest('no display for Tk')
        probe.destroy()

    def setUp(self):
        import tkinter as tk
        FakeProcess.script, FakeProcess.instances = (), []
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.dest = self.dir / 'install'
        self.root = tk.Tk()
        self.root.withdraw()
        self.layout = make_layout(self.dir)
        self.app = self.window('en')

    def tearDown(self):
        try:
            # a poll callback scheduled with after() outlives the destroyed widgets and prints a Tcl error
            for after_id in self.root.tk.call('after', 'info'):
                try:
                    self.root.after_cancel(after_id)
                except Exception:
                    pass
            self.root.destroy()
        finally:
            self.temp.cleanup()

    def window(self, ui_lang):
        return setup_gui.App(self.root, ui_lang, self.layout)

    def inputs(self, **overrides):
        """Synthetic input files; the paths exist but hold no game data.

        The separate route is selected first, because that is the only route those files belong to: the merged route
        submits its XCI alone.
        """
        self.app.set_source_mode('separate')
        names = {'base': 'base.nsp', 'update': 'update.nsp', 'keys': 'prod.keys'}
        for field, name in names.items():
            path = self.dir / name
            path.write_bytes(b'synthetic')
            self.app.vars[field].set(str(path))
        self.app.vars['firmware'].set(str(self.dir))
        self.app.vars['dest'].set(str(self.dest))
        for field, value in overrides.items():
            self.app.vars[field].set(value)

    def widget_texts(self, widget):
        texts = set()
        for child in widget.winfo_children():
            try:
                texts.add(str(child.cget('text')))
            except Exception:
                pass
            texts |= self.widget_texts(child)
        return texts

    # ---- optional extras ---------------------------------------------------------------------------------------

    def test_extras_toggle_keeps_the_values_it_hides(self):
        self.app.vars['dlc1'].set(r'C:\dumps\wave1.nsp')
        self.app.vars['dlc2'].set(r'C:\dumps\heroes.nsp')
        self.app.vars['title_keys'].set(r'C:\dumps\title.keys')
        self.assertEqual(self.app.extras_body.winfo_manager(), '')
        self.app.extras_toggle.invoke()
        self.assertEqual(self.app.extras_body.winfo_manager(), 'pack')
        self.app.extras_toggle.invoke()
        self.assertEqual(self.app.extras_body.winfo_manager(), '')
        self.app.extras_toggle.invoke()
        self.assertEqual(self.app.vars['dlc1'].get(), r'C:\dumps\wave1.nsp')
        self.assertEqual(self.app.vars['dlc2'].get(), r'C:\dumps\heroes.nsp')
        self.assertEqual(self.app.vars['title_keys'].get(), r'C:\dumps\title.keys')

    # ---- validation --------------------------------------------------------------------------------------------

    def test_invalid_inputs_show_the_error_and_start_no_process(self):
        with patch('installer.gui.Process', side_effect=AssertionError('a process was started')):
            self.app.start()
        self.assertEqual(self.app.screen, 'form')
        self.assertIsNone(self.app.process)
        self.assertTrue(self.app.form_error.cget('text').strip())
        self.assertIn(self.app.cat('ui.need_dest'), self.app.form_error.cget('text'))
        self.assertEqual(FakeProcess.instances, [])

    def test_a_missing_file_is_named_in_the_error(self):
        self.inputs()
        self.app.vars['base'].set(str(self.dir / 'absent.nsp'))
        with patch('installer.gui.Process', side_effect=AssertionError('a process was started')):
            self.app.start()
        self.assertIn(self.app.cat('ui.missing_base'), self.app.form_error.cget('text'))
        self.assertIsNone(self.app.process)

    def test_an_empty_merged_route_asks_for_the_xci_only(self):
        self.app.vars['dest'].set(str(self.dest))
        self.app.vars['keys'].set(str(self.dir / 'prod.keys'))
        (self.dir / 'prod.keys').write_bytes(b'synthetic')
        self.app.vars['firmware'].set(str(self.dir))
        self.assertEqual(self.app.source_mode, 'merged')
        with patch('installer.gui.Process', side_effect=AssertionError('a process was started')):
            self.app.start()
        text = self.app.form_error.cget('text')
        self.assertIn(self.app.cat('ui.need_xci'), text)
        self.assertNotIn(self.app.cat('ui.need_base'), text)
        self.assertNotIn(self.app.cat('ui.need_update'), text)
        self.assertIsNone(self.app.process)

    def test_the_route_switch_never_submits_the_hidden_sources(self):
        """Both routes hold paths; only the route on screen reaches the form."""
        self.inputs()   # separate: base, update, keys, firmware, dest
        xci = self.dir / 'combined.xci'
        xci.write_bytes(b'synthetic')
        self.app.vars['xci'].set(str(xci))

        self.app.set_source_mode('merged')
        self.assertEqual(self.app.form().xci, str(xci))
        self.assertEqual(self.app.form().base, '')
        self.assertEqual(self.app.form().update, '')

        self.app.set_source_mode('separate')
        self.assertEqual(self.app.form().xci, '')
        self.assertEqual(self.app.form().base, str(self.dir / 'base.nsp'))
        self.assertEqual(self.app.form().update, str(self.dir / 'update.nsp'))
        # the hidden route keeps its values for when it is shown again
        self.assertEqual(self.app.vars['xci'].get(), str(xci))

    def test_a_run_submits_only_the_selected_route(self):
        self.inputs()
        xci = self.dir / 'combined.xci'
        xci.write_bytes(b'synthetic')
        self.app.vars['xci'].set(str(xci))
        self.app.set_source_mode('separate')
        with patch('installer.gui.Process', FakeProcess):
            self.app.start()
        process, = FakeProcess.instances
        self.assertIn('--base', process.command)
        self.assertNotIn('--xci', process.command)

    def test_a_finished_install_keeps_update_mode_with_an_empty_merged_route(self):
        """A finished installation needs no game files, so the merged route must not ask for an XCI."""
        import json
        self.dest.mkdir(parents=True, exist_ok=True)
        (self.dest / 'engage-install.json').write_text(json.dumps({
            'title_id': '0100A6301214E000', 'format': 1,
            'done': ['extract', 'lift', 'compile', 'prepare', 'cleanup']}), encoding='utf-8')
        self.app.vars['dest'].set(str(self.dest))
        self.app.refresh_form()
        self.assertEqual(self.app.source_mode, 'merged')
        self.assertTrue(self.app.form().finished())
        with patch('installer.gui.Process', FakeProcess):
            self.app.start()
        self.assertEqual(self.app.screen, 'run')
        self.assertNotIn(self.app.cat('ui.need_xci'), self.app.form_error.cget('text'))

    # ---- a simulated run ---------------------------------------------------------------------------------------

    def test_progress_cancel_and_finish_screens(self):
        self.inputs()
        FakeProcess.script = event_lines(
            start_event(self.dest),
            {'type': 'plan', 'run': ['check', 'extract'], 'skip': {'lift': 'current'}},
            {'type': 'step', 'step': 'check', 'state': 'started'},
            {'type': 'step', 'step': 'check', 'state': 'done', 'seconds': 1.0},
            {'type': 'step', 'step': 'extract', 'state': 'started'},
            {'type': 'progress', 'step': 'extract', 'phase': 'copy', 'done': 5, 'total': 10, 'unit': 'bytes'})
        with patch('installer.gui.Process', FakeProcess):
            self.app.start()
        process, = FakeProcess.instances
        self.assertEqual(self.app.screen, 'run')
        self.assertEqual(process.command[:3], [str(self.layout.python), '-X', 'utf8'])

        self.app.poll()   # drains the prepared lines; the fake has not exited yet
        self.assertEqual(self.app.model.states['check'], DONE)
        self.assertEqual(self.app.model.states['lift'], SKIPPED)
        self.assertEqual(self.app.model.states['extract'], RUNNING)
        self.assertAlmostEqual(self.app.model.fraction(), 0.5)
        self.assertAlmostEqual(float(self.app.bar.cget('value')), 500.0, places=0)
        self.assertIn(self.app.cat('phase.extract.copy'), self.app.phase_label.cget('text'))
        self.assertEqual(self.app.step_rows['check'][0].cget('text'), self.app.RUN_GLYPH[DONE])

        # cancel: the button reports it and the process is asked to stop
        self.app.cancel_button.invoke()
        self.assertTrue(process.cancelled)
        self.assertEqual(str(self.app.cancel_button.cget('state')), 'disabled')
        self.assertEqual(self.app.cancel_button.cget('text'), self.app.cat('ui.cancelling'))

        self.app.poll()   # the fake now exits with the cancel code
        self.assertEqual(self.app.screen, 'finish')
        self.assertEqual(self.app.model.result, 'cancelled')
        self.assertEqual(self.app.finish_title.cget('text'), self.app.cat('ui.result_cancelled'))
        self.assertEqual(str(self.app.play_button.cget('state')), 'disabled')

    def test_a_finished_run_offers_play(self):
        self.inputs()
        FakeProcess.script = event_lines(
            start_event(self.dest),
            {'type': 'step', 'step': 'check', 'state': 'started'},
            {'type': 'step', 'step': 'check', 'state': 'done'},
            {'type': 'step', 'step': 'extract', 'state': 'started'},
            {'type': 'step', 'step': 'extract', 'state': 'done'},
            {'type': 'end', 'result': 'ok', 'seconds': 3})
        with patch('installer.gui.Process', FakeProcess):
            self.app.start()
        process, = FakeProcess.instances
        process.exit_code = 0
        self.app.poll()
        self.assertEqual(self.app.screen, 'finish')
        self.assertEqual(self.app.model.result, 'ok')
        self.assertEqual(self.app.finish_title.cget('text'), self.app.cat('ui.result_ok'))
        self.assertEqual(str(self.app.play_button.cget('state')), 'normal')
        self.assertFalse(getattr(self.app, 'handoff_scheduled', False))   # dev layout: never opens a launcher

    # ---- Chinese wording ---------------------------------------------------------------------------------------

    def chinese_window(self):
        self.root.destroy()
        import tkinter as tk
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = self.window('zh-Hans')
        return self.app

    def test_chinese_browse_buttons_and_pick_titles(self):
        self.chinese_window()
        self.assertEqual(self.app.cat('ui.browse'), '浏览…')
        self.assertIn('浏览…', self.widget_texts(self.app.frames['form']))
        self.assertIn(self.app.t('extras'), self.app.extras_toggle.cget('text'))
        with patch('installer.gui.filedialog.askopenfilename', return_value='') as ask:
            self.app.pick_file('base', 'ui.pick_game')
        self.assertEqual(ask.call_args.kwargs['title'], '选择本体游戏文件')
        with patch('installer.gui.filedialog.askdirectory', return_value='') as ask:
            self.app.pick_file('dest', 'ui.pick_dest')
        self.assertEqual(ask.call_args.kwargs['title'], '选择安装文件夹')

    def test_chinese_validation_and_common_messages_are_translated(self):
        """Every message this window can show in Chinese is Chinese, not the inherited English catalog text."""
        self.chinese_window()
        cat = self.app.cat
        for id in ('ui.need_xci', 'ui.need_dest', 'ui.need_keys', 'ui.need_firmware', 'ui.need_lang',
                   'ui.missing_base', 'ui.missing_update', 'ui.missing_keys', 'ui.missing_xci',
                   'ui.missing_firmware', 'ui.missing_dlc1', 'ui.missing_dlc2', 'ui.missing_title_keys',
                   'ui.browse', 'ui.cancel', 'ui.close', 'ui.back', 'ui.start', 'ui.play',
                   'ui.open_folder', 'ui.log_file', 'ui.space_one', 'ui.space_two', 'ui.process_died',
                   'ui.result_ok', 'ui.result_failed', 'ui.cancelled_text', 'ui.done_text',
                   'ui.update_ready', 'ui.update_start', 'ui.xci_note', 'ui.keys_private',
                   'step.check', 'step.extract', 'step.lift', 'step.compile', 'step.prepare', 'step.cleanup',
                   'lang.zh-Hans', 'lang.en-US'):
            text = cat(id)
            self.assertNotEqual(text, id, id)
            self.assertTrue(any('\u4e00' <= character <= '\u9fff' for character in text),
                            f'{id} is not Chinese: {text}')

    def test_chinese_never_shows_totk_wording(self):
        self.chinese_window()
        cat = self.app.cat
        for id in ('ui.intro', 'ui.notice', 'ui.title', 'ui.need_update', 'ui.pick_update', 'ui.update',
                   'ui.base', 'ui.xci', 'ui.pick_xci', 'ui.firmware', 'ui.dlc1', 'ui.dlc2', 'ui.title_keys',
                   'step.check', 'step.extract', 'step.lift', 'step.compile', 'step.prepare', 'step.cleanup'):
            text = cat(id)
            for name in setup_gui.TOTK_WORDING:
                self.assertNotIn(name, text, f'{id} mentions {name}: {text}')

    def test_the_language_name_is_simplified_chinese(self):
        self.chinese_window()
        self.assertEqual(setup_gui.LANGUAGES['zh-Hans'], '简体中文')

    def test_the_rail_stays_left_of_the_main_column_after_a_language_switch(self):
        with patch('engage_setup.gui.save_language'):
            self.app.change_language('zh-Hans')
        self.assertEqual(self.app.ui_lang, 'zh-Hans')
        slaves = [str(widget) for widget in self.root.pack_slaves()]
        self.assertEqual(slaves[0], str(self.app.rail))
        self.assertEqual(self.app.rail.pack_info()['side'], 'left')
        self.assertEqual(self.app.main.pack_info()['side'], 'left')


if __name__ == '__main__':
    unittest.main(verbosity=2)
