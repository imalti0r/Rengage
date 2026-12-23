"""Keep the F1 picker, config values, translated printf strings and README paths in sync."""
from pathlib import Path
import re
import unittest

from engage_setup.i18n import LANGUAGES


ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / 'runtime'
CATALOG = (RUNTIME / 'ui_text.c').read_text(encoding='utf-8')
ENTRY = re.compile(r'\[(UI_\w+)\]\s*=\s*((?:"(?:[^"\\]|\\.)*"\s*)+)')
FORMAT = re.compile(r'%(?:%|[-+0#]*\d*(?:\.\d+)?(?:z|ll|l)?[diufgsxX])')


def entries(lang):
    name = lang.lower().replace('-', '_')
    body = CATALOG.split(f'text_{name}[UI_TEXT_COUNT] = {{', 1)[1].split('\n};', 1)[0]
    if '#include' in body:
        include = re.search(r'#include "([^"]+)"', body)[1]
        body = (RUNTIME / include).read_text(encoding='utf-8')
    result = {}
    for key, literal in ENTRY.findall(body):
        if key in result:
            raise ValueError(f'{lang} duplicates {key}')
        result[key] = re.sub(r'"\s*"', '', literal.strip()[1:-1])
    return result


class MenuLanguages(unittest.TestCase):
    def test_picker_order(self):
        cfg = (RUNTIME / 'cfg.c').read_text(encoding='utf-8')
        codes = re.search(r'\{"MENU_LANG", "", "([^"]+)", LIVE\}', cfg)[1].split('|')
        self.assertCountEqual(codes, [*LANGUAGES, 'ru'])
        menu = (RUNTIME / 'ui/menu.cpp').read_text(encoding='utf-8')
        picker = menu.split('static void tab_menu(', 1)[1].split('opt_choice(', 1)[0]
        names = ['UI_MENU_LANGNAME_' + code.upper().replace('-', '_') for code in codes]
        self.assertEqual(re.findall(r'UI_MENU_\w+', picker), ['UI_MENU_MENU_LANG_AUTO', *names])

    def test_coverage_and_formats(self):
        english = entries('en')
        header = (RUNTIME / 'ui_text.h').read_text(encoding='utf-8')
        ids = header.split('UI_MENU_FIRST,', 1)[1].split('UI_MENU_LAST_ID =', 1)[0]
        expected = set(re.findall(r'\bUI_\w+', re.sub(r'//.*', '', ids)))
        expected = {k for k in expected if not k.startswith('UI_MENU_LANGNAME_') and k != 'UI_MENU_FIRST'}
        self.assertEqual(english.keys(), expected)
        for lang in [*LANGUAGES, 'ru']:
            with self.subTest(lang=lang):
                row = entries(lang)
                self.assertEqual(row.keys(), english.keys())
                for key, source in english.items():
                    self.assertTrue(row[key].strip(), key)
                    self.assertEqual(FORMAT.findall(row[key]), FORMAT.findall(source), key)

    def test_readme_paths(self):
        for lang in LANGUAGES:
            with self.subTest(lang=lang):
                readme = ROOT / ('README.md' if lang == 'en' else f'docs/readme/{lang}.md')
                row = entries(lang)
                path = f"F1 → {row['UI_MENU_TAB_MENU']} → {row['UI_MENU_MENU_LANG']}"
                self.assertIn(path, readme.read_text(encoding='utf-8'))
