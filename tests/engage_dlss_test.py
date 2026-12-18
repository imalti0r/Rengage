"""DLSS runtime installation tests, using synthetic SDK archives and no network."""
import hashlib
import io
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engage_setup import dlss

MEMBERS = {
    'bin/x64/sl.interposer.dll': b'interposer dll',
    'bin/x64/sl.common.dll': b'common dll',
    'bin/x64/sl.dlss.dll': b'dlss dll',
    'bin/x64/nvngx_dlss.dll': b'nvngx dlss dll',
    'bin/x64/NvLowLatencyVk.dll': b'low latency dll',
    'bin/x64/nis.license.txt': b'nis license',
    'bin/x64/nvngx_dlss.license.txt': b'nvngx license',
    'bin/x64/reflex.license.txt': b'reflex license',
    'license.txt': b'streamline license',
}


def sdk_archive(omit=None):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        for name, data in MEMBERS.items():
            if name != omit:
                archive.writestr(name, data)
    return stream.getvalue()


class Response(io.BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.headers = {'Content-Length': str(len(data))}


class DlssTest(unittest.TestCase):
    def test_extract_copies_runtime_dlls_and_licenses(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            archive = folder / 'sdk.zip'
            archive.write_bytes(sdk_archive())
            target = dlss.extract_sdk(archive, folder / 'game')
            self.assertEqual(target, (folder / 'game').resolve() / 'upscalers' / 'streamline')
            for name in dlss.FILES:
                self.assertEqual((target / name).read_bytes(), MEMBERS['bin/x64/' + name])
            for name in dlss.LICENSES:
                self.assertEqual((target / name).read_bytes(), MEMBERS['bin/x64/' + name])
            self.assertEqual((target / 'streamline-license.txt').read_bytes(), MEMBERS['license.txt'])
            self.assertTrue(dlss.installed(folder / 'game'))
            self.assertEqual(dlss.missing_files(folder / 'game'), [])

    def test_missing_or_oversized_member_leaves_the_installed_files_untouched(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            dest = folder / 'game'
            existing = dest / 'upscalers' / 'streamline'
            existing.mkdir(parents=True)
            (existing / 'sl.interposer.dll').write_bytes(b'old files')
            archive = folder / 'broken.zip'
            archive.write_bytes(sdk_archive(omit='bin/x64/sl.dlss.dll'))
            with self.assertRaisesRegex(ValueError, 'missing'):
                dlss.extract_sdk(archive, dest)
            self.assertEqual((existing / 'sl.interposer.dll').read_bytes(), b'old files')
            self.assertFalse((existing / 'sl.common.dll').exists())
            archive.write_bytes(sdk_archive())
            with patch.object(dlss, 'MAX_MEMBER', 4):
                with self.assertRaisesRegex(ValueError, 'unexpected size'):
                    dlss.extract_sdk(archive, dest)
            self.assertEqual((existing / 'sl.interposer.dll').read_bytes(), b'old files')

    def test_missing_files_reports_empty_dlls(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp)
            self.assertEqual(dlss.missing_files(dest), list(dlss.FILES))
            target = dlss.target_folder(dest)
            target.mkdir(parents=True)
            for name in dlss.FILES:
                (target / name).write_bytes(b'dll')
            (target / 'sl.dlss.dll').write_bytes(b'')
            self.assertEqual(dlss.missing_files(dest), ['sl.dlss.dll'])

    def test_download_checks_the_checksum_reports_progress_and_installs(self):
        from unittest.mock import patch
        data = sdk_archive()
        digest = hashlib.sha256(data).hexdigest()
        progress = []
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp)
            with patch('engage_setup.dlss.urlopen', return_value=Response(data)) as request:
                target = dlss.download(dest, lambda *args: progress.append(args),
                                       threading.Event(), url='https://example.invalid/sdk.zip', expected=digest)
            self.assertEqual(request.call_args.args[0].full_url, 'https://example.invalid/sdk.zip')
            self.assertEqual(request.call_args.args[0].headers['User-agent'], 'Rengage-DLSS-Downloader')
            self.assertEqual(request.call_args.kwargs['timeout'], 30)
            self.assertTrue(dlss.installed(dest))
            self.assertEqual((target / 'nvngx_dlss.dll').read_bytes(), MEMBERS['bin/x64/nvngx_dlss.dll'])
            self.assertTrue(any(phase == 'Downloading DLSS files…' and total == len(data) and done == len(data)
                                for done, total, phase in progress))
            self.assertTrue(any(phase == 'Extracting DLSS files…' for _, _, phase in progress))
            self.assertEqual(sorted(p.name for p in dest.iterdir()), ['upscalers'])

    def test_bad_checksum_and_cancel_install_nothing(self):
        from unittest.mock import patch
        data = sdk_archive()
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp)
            with patch('engage_setup.dlss.urlopen', return_value=Response(data)):
                with self.assertRaisesRegex(ValueError, 'checksum'):
                    dlss.download(dest, expected='0' * 64)
            self.assertFalse((dest / 'upscalers').exists())
            cancel = threading.Event()
            cancel.set()
            with patch('engage_setup.dlss.urlopen', return_value=Response(data)):
                with self.assertRaises(dlss.Cancelled):
                    dlss.download(dest, cancel=cancel, expected=hashlib.sha256(data).hexdigest())
            self.assertFalse((dest / 'upscalers').exists())
            self.assertEqual(list(dest.iterdir()), [])

    def test_download_requires_an_existing_game_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, 'installed game folder'):
                dlss.download(Path(temp) / 'missing')


if __name__ == '__main__':
    unittest.main()
