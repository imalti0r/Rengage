"""Download and install the NVIDIA Streamline DLSS runtime files for an installed game.

Rengage does not distribute NVIDIA's DLLs. The launcher fetches the official Streamline SDK
release ZIP from NVIDIA's GitHub repository, checks its SHA-256, and extracts only the five
runtime files the game loads at run time (plus their licence texts) into upscalers/streamline
next to engage.exe.
"""
from pathlib import Path
import hashlib
import os
import shutil
import tempfile
import zipfile
from urllib.request import Request, urlopen

SDK_VERSION = '2.14.16'
SDK_ASSET = f'streamline-sdk-v{SDK_VERSION}.zip'
SDK_URL = f'https://github.com/NVIDIA-RTX/Streamline/releases/download/v{SDK_VERSION}/{SDK_ASSET}'
SDK_SHA256 = '32041e51db0cab709a271b72a352281b690c2abbd669a827809401a5dd23956b'
SDK_SIZE_MIB = 263
# Files the runtime loads (runtime/vk_dlss.cpp) and the licence texts shipped beside them in the SDK.
FILES = ('sl.interposer.dll', 'sl.common.dll', 'sl.dlss.dll', 'nvngx_dlss.dll', 'NvLowLatencyVk.dll')
LICENSES = ('nis.license.txt', 'nvngx_dlss.license.txt', 'reflex.license.txt')
FOLDER = Path('upscalers') / 'streamline'
MAX_DOWNLOAD = 320 * 1024 * 1024   # the 2.14.16 SDK ZIP is 276 MB; refuse anything far larger
MAX_MEMBER = 128 * 1024 * 1024     # the largest needed DLL (nvngx_dlss.dll) is 59 MB


class Cancelled(Exception):
    pass


def target_folder(dest):
    return Path(dest) / FOLDER


def missing_files(dest):
    """The runtime DLL names absent (or empty) in dest/upscalers/streamline."""
    folder = target_folder(dest)
    return [name for name in FILES if not (folder / name).is_file() or (folder / name).stat().st_size == 0]


def installed(dest):
    return not missing_files(dest)


def _members():
    """Every (zip path, target name) pair copied out of the SDK archive."""
    pairs = [(f'bin/x64/{name}', name) for name in FILES + LICENSES]
    pairs.append(('license.txt', 'streamline-license.txt'))
    return pairs


def extract_sdk(archive_path, dest, progress=None):
    """Extract the runtime files and licences from a Streamline SDK ZIP into dest/upscalers/streamline.

    Everything is staged first and only moved into place once every member has been read whole,
    so a broken archive never leaves a half-installed DLL next to the game.
    """
    dest = Path(dest).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    pairs = _members()
    with tempfile.TemporaryDirectory(prefix='.dlss-', dir=dest) as temp:
        stage = Path(temp)
        with zipfile.ZipFile(archive_path) as archive:
            names = set(archive.namelist())
            for index, (member, name) in enumerate(pairs):
                if member not in names:
                    raise ValueError(f'The Streamline SDK is missing {member}.')
                info = archive.getinfo(member)
                if info.file_size <= 0 or info.file_size > MAX_MEMBER:
                    raise ValueError(f'The Streamline SDK file {member} has an unexpected size.')
                with archive.open(info) as source, open(stage / name, 'wb') as output:
                    shutil.copyfileobj(source, output, 1 << 20)
                if (stage / name).stat().st_size != info.file_size:
                    raise ValueError(f'The Streamline SDK file {name} is incomplete.')
                if progress:
                    progress(index + 1, len(pairs), 'Extracting DLSS files…')
        target = target_folder(dest)
        target.mkdir(parents=True, exist_ok=True)
        for _, name in pairs:
            os.replace(stage / name, target / name)
    return target


def download(dest, progress=None, cancel=None, *, url=SDK_URL, expected=SDK_SHA256):
    """Download the pinned Streamline SDK release, verify it and install the runtime files."""
    dest = Path(dest).resolve()
    if not dest.is_dir():
        raise ValueError('Choose an installed game folder first.')
    with tempfile.TemporaryDirectory(prefix='.dlss-download-', dir=dest) as temp:
        archive_path = Path(temp) / SDK_ASSET
        request = Request(url, headers={'User-Agent': 'Rengage-DLSS-Downloader', 'Accept': '*/*'})
        digest = hashlib.sha256()
        done = 0
        with urlopen(request, timeout=30) as response, open(archive_path, 'wb') as output:
            total = int(response.headers.get('Content-Length') or 0)
            if total > MAX_DOWNLOAD:
                raise ValueError('The Streamline SDK download is larger than expected.')
            while True:
                if cancel is not None and cancel.is_set():
                    raise Cancelled('DLSS download cancelled.')
                block = response.read(1 << 20)
                if not block:
                    break
                done += len(block)
                if done > MAX_DOWNLOAD:
                    raise ValueError('The Streamline SDK download is larger than expected.')
                output.write(block)
                digest.update(block)
                if progress:
                    progress(done, total, 'Downloading DLSS files…')
        if cancel is not None and cancel.is_set():
            raise Cancelled('DLSS download cancelled.')
        if digest.hexdigest() != expected.lower():
            raise ValueError('The Streamline SDK checksum does not match the expected release.')
        if progress:
            progress(0, 0, 'Extracting DLSS files…')
        return extract_sdk(archive_path, dest, progress)
