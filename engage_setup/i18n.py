"""Shared interface language for the launcher and setup, independent of engage.ini."""
from functools import lru_cache
import json
import os
from pathlib import Path

LANGUAGES = {
    'en': 'English', 'zh-Hans': '简体中文', 'zh-Hant': '繁體中文',
    'ja': '日本語', 'ko': '한국어', 'fr': 'Français', 'de': 'Deutsch',
    'es': 'Español', 'it': 'Italiano', 'pt': 'Português',
}
DEFAULT = 'en'
_current = DEFAULT


@lru_cache(maxsize=len(LANGUAGES))
def catalog(lang):
    if lang not in LANGUAGES:
        return catalog(DEFAULT)
    path = Path(__file__).with_name('locales') / (lang + '.json')
    return json.loads(path.read_text(encoding='utf-8'))


def language_for_locale(name):
    parts = name.split('.')[0].replace('_', '-').lower().split('-')
    if parts[0] == 'zh':
        return 'zh-Hant' if set(parts) & {'hant', 'tw', 'hk', 'mo', 'cht'} else 'zh-Hans'
    return parts[0] if parts[0] in LANGUAGES else DEFAULT


def system_language():
    if os.name == 'nt':
        import ctypes
        import locale
        try:
            code = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            if code in locale.windows_locale:
                return language_for_locale(locale.windows_locale[code])
        except (AttributeError, OSError):
            pass
    return language_for_locale(os.getenv('LC_ALL') or os.getenv('LC_MESSAGES') or os.getenv('LANG', ''))


def state_path():
    return Path(os.environ.get('APPDATA', Path.home())) / 'Rengage/launcher.json'


def read_state():
    try:
        saved = json.loads(state_path().read_text(encoding='utf-8'))
        if isinstance(saved, dict):
            return saved
    except (OSError, ValueError):
        pass
    return {}


def save_state(**changes):
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({**read_state(), **changes}), encoding='utf-8')


def load_language():
    lang = read_state().get('ui_language')
    return lang if isinstance(lang, str) and lang in LANGUAGES else system_language()


def save_language(lang):
    try:
        save_state(ui_language=lang if lang in LANGUAGES else DEFAULT)
    except OSError:
        pass


def set_language(lang):
    global _current
    _current = lang if lang in LANGUAGES else DEFAULT
    return _current


def language():
    return _current


def tr(text):
    return catalog(_current)['launcher'].get(text, text)
