"""Engage-specific inputs; the upstream installer supplies the window and progress model."""
from dataclasses import dataclass
import json
from pathlib import Path
from types import SimpleNamespace

from installer.guilogic import Catalog as BaseCatalog, Form as BaseForm, STEP_ORDER
from installer import ini
from .i18n import DEFAULT, LANGUAGES, catalog

TITLE = '0100A6301214E000'
FIELDS = ('base', 'update', 'keys', 'firmware', 'dlc1', 'dlc2', 'title_keys', 'xci')


class Catalog(BaseCatalog):
    """Keep English as a fallback for shared installer events."""

    def set_language(self, lang):
        self.lang = lang if lang in LANGUAGES else DEFAULT
        self.texts = {**self.english, **catalog(DEFAULT)['setup'], **catalog(self.lang)['setup']}

    def __call__(self, id, **params):
        if id == 'setup.failure' and 'message' in params:
            message = params['message']
            params['message'] = catalog(self.lang)['errors'].get(message, message)
        return super().__call__(id, **params)


def installed_state(dest):
    try:
        data = json.loads((Path(dest) / 'engage-install.json').read_text(encoding='utf-8'))
        return data if data.get('title_id') == TITLE and data.get('format') == 1 else None
    except (OSError, ValueError, TypeError, AttributeError):
        return None


@dataclass
class Form(BaseForm):
    firmware: str = ''
    dlc1: str = ''
    dlc2: str = ''
    title_keys: str = ''
    xci: str = ''

    def installed_state(self):
        return installed_state(self.dest) if self.dest.strip() else None

    def finished(self):
        state = self.installed_state()
        return state is not None and state.get('done') == list(STEP_ORDER[1:])

    def problems(self):
        # Inputs remain required on resume: this prevents silently changing the DLC set. A finished install
        # is updated from its own files, so it needs none.
        finished = self.finished()
        found = []
        if not self.dest.strip():
            found.append('ui.need_dest')
        combined = self.xci.strip()
        # The combined XCI covers the base game, the update and any DLC it holds: base, update and the
        # two DLC fields may stay empty. Each individually given file still must exist.
        need = ('xci', 'keys', 'firmware') if combined else ('base', 'update', 'keys', 'firmware')
        if not finished:
            for name in need:
                if not getattr(self, name).strip():
                    found.append('ui.need_' + name)
        for name in FIELDS:
            value = getattr(self, name).strip()
            if value and not (Path(value).is_dir() if name == 'firmware' else Path(value).is_file()):
                found.append('ui.missing_' + name)
        if self.lang not in ini.LANGUAGES:
            found.append('ui.need_lang')
        return found

    def command(self, python, root=None, temp=None, verify=False):
        command = [str(python), '-X', 'utf8', '-m', 'engage_setup']
        for name in (*FIELDS, 'lang', 'dest'):
            value = getattr(self, name).strip()
            if value:
                command += ['--' + name.replace('_', '-'), value]
        if root:
            command += ['--root', str(root)]
        return command


def layout(root=None):
    root = Path(root or Path(__file__).resolve().parents[1]).resolve()
    dev = not (root / 'python/python.exe').is_file()
    channel_path = root / 'BUILD_CHANNEL'
    channel = channel_path.read_text().strip() if channel_path.is_file() else 'dev' if dev else 'release'
    return SimpleNamespace(root=root, dev=dev, release=(root / 'VERSION').read_text().strip(),
        channel=channel,
        python=root / '.venv-py314/Scripts/python.exe' if dev else root / 'python/python.exe',
        runtime=root / 'runtime', llvm=root / 'toolchain/engage/llvm' if dev else root / 'llvm',
        deps=root / 'toolchain/engage/runtime/deps' if dev else root / 'runtime/deps',
        ninja=root / 'toolchain/engage/ninja.exe' if dev else root / 'bin/ninja.exe',
        extractor=root / 'toolchain/nx_extract/nx_extract.exe' if dev else root / 'bin/nx_extract/nx_extract.exe',
        xlate=root / 'build/xlate/totk_xlate.exe' if dev else root / 'bin/totk_xlate.exe',
        hostcheck=root / 'build/release/engage-hostcheck.exe' if dev else root / 'bin/hostcheck.exe')
