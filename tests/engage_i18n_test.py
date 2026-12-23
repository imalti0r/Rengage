"""Language coverage and round trips through both Windows interfaces."""
import ast
import os
from pathlib import Path
from string import Formatter
import tempfile
import unittest
from unittest.mock import patch

from engage_setup import i18n, launcher, model
from installer import ini


class LanguageTest(unittest.TestCase):
    def test_display_locales(self):
        self.assertEqual(set(i18n.LANGUAGES), {
            'en', 'zh-Hans', 'zh-Hant', 'ja', 'ko', 'fr', 'de', 'es', 'it', 'pt'})
        for name, code in [('zh_TW', 'zh-Hant'), ('zh-Hant-HK', 'zh-Hant'), ('zh_MO', 'zh-Hant'),
                           ('zh_CN', 'zh-Hans'), ('zh-SG', 'zh-Hans'), ('pt_BR.UTF-8', 'pt'),
                           ('fr_CA', 'fr'), ('es-MX', 'es'), ('unknown', 'en')]:
            self.assertEqual(i18n.language_for_locale(name), code)

    def test_preferences_preserve_each_other(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, APPDATA=folder):
            i18n.save_state(install='first')
            for code in i18n.LANGUAGES:
                i18n.save_language(code)
                self.assertIn('install', i18n.read_state())
                i18n.save_state(install='second')
                self.assertEqual(i18n.load_language(), code)
            i18n.state_path().write_text('{"ui_language":[]}')
            with patch.object(i18n, 'system_language', return_value='ja'):
                self.assertEqual(i18n.load_language(), 'ja')

    def test_catalog_parity_and_format_fields(self):
        def fields(text):
            return sorted(name for _, name, _, _ in Formatter().parse(text) if name is not None)

        source = i18n.catalog('en')
        for code in i18n.LANGUAGES:
            with self.subTest(code=code):
                translated = i18n.catalog(code)
                for section, entries in source.items():
                    self.assertEqual(set(entries), set(translated[section]))
                    for key, text in entries.items():
                        value = translated[section][key]
                        self.assertTrue(value.strip(), key)
                        self.assertEqual(fields(text), fields(value), key)
                cat = model.Catalog(code)
                self.assertEqual(cat.lang, code)
                self.assertIn('2.0.0', cat('ui.pick_update'))
                self.assertEqual(len({cat('lang.' + c) for c in ini.LANGUAGES}), len(ini.LANGUAGES))
                self.assertIn('test-path', cat('ui.done_text', dest='test-path'))
                for key in ('Setup/Update', 'Settings', 'Language changed.'):
                    if code != 'en':
                        self.assertNotEqual(translated['launcher'][key], key)

    def test_launcher_strings_are_in_catalog(self):
        known = i18n.catalog('en')['launcher']
        for file in Path(i18n.__file__).parent.glob('*.py'):
            for call in ast.walk(ast.parse(file.read_text(encoding='utf-8'))):
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == 'tr':
                    if isinstance(call.args[0], ast.Constant):
                        self.assertIn(call.args[0].value, known)
        for _, label, _, choices in launcher.SETTINGS.values():
            self.assertIn(label, known)
            for name in (choices or {}).values():
                if name[0].isalpha():
                    self.assertIn(name, known)

    @unittest.skipUnless(os.name == 'nt', 'Windows desktop launcher')
    def test_switch_both_windows_with_selected_game_language(self):
        import tkinter as tk
        from engage_setup.launcher_gui import Launcher
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, APPDATA=folder):
            dest = Path(folder)
            (dest / 'engage.exe').touch()
            mod = dest / 'mods/Test/romfs/file'
            mod.parent.mkdir(parents=True)
            mod.touch()
            root = tk.Tk()
            root.withdraw()
            self.addCleanup(i18n.set_language, i18n.language())
            try:
                i18n.save_language('en')
                app = Launcher(root, model.layout(), dest, remember=False)
                app.setting_vars['lang'].set(i18n.tr('Japanese'))
                app.setup()
                wizard = app.wizard_app
                wizard.root.withdraw()
                wizard.lang_box.current(ini.LANGUAGES.index('it'))
                wizard.start()
                for index, code in enumerate(i18n.LANGUAGES):
                    with self.subTest(code=code):
                        (app if index % 2 else wizard).change_language(code)
                        self.assertEqual(wizard.ui_lang, code)
                        self.assertEqual(app.ui_language, code)
                        self.assertEqual(wizard.form().lang, 'it')
                        self.assertEqual(i18n.load_language(), code)
                        self.assertEqual(wizard.start_button.cget('text'), wizard.cat('ui.start'))
                        self.assertIn(wizard.cat('ui.need_xci'), wizard.form_error.cget('text'))
                        self.assertEqual(app.current_settings()['lang'], 'ja')
                        app.mod_filter.set(i18n.tr('Disabled'))
                        self.assertFalse(app.mods.get_children())
                        app.mod_filter.set(i18n.tr('Enabled'))
                        self.assertEqual(len(app.mods.get_children()), 1)
                        for page in app.pages:
                            app.show(page)
                            root.update_idletasks()
            finally:
                root.destroy()
