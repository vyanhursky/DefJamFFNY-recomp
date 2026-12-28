#!/usr/bin/env python3
"""Offline-first texture mod helper. Network, verification and mutations stay here.

The launcher consumes only the bounded INI view; settings own the load order.
All commands hold the writer lock; mutations also exclude a running game.
"""
import argparse
import base64
import configparser
from contextlib import contextmanager
import datetime as dt
import hashlib
import io
import json
import os
import platform
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
import zipfile

# Windows' bundled Python uses ._pth isolation and does not add the script's
# directory to sys.path. Resolve the sibling contract from this installation.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mod_catalogue as contract
import campaign_pack
import takeover_source
from safe_fs import ModError, linked, ordinary_path, selected_path, trusted_root

CATALOGUE_URL = 'https://vyanhursky.github.io/DefJamFFNY-mods/index.json'
KEYS = Path(__file__).resolve().parents[1] / 'config/mods/catalogue-keys.json'
MAX_INDEX = 8 * 1024**2
CHECK_INTERVAL = 12 * 3600  # check-updates asks the network at most this often (as the app's own update check does)
CHECK_TIMEOUT = 5           # seconds per request: a start-up check must never keep anyone waiting
MAX_FILE = 512 * 1024**2
MAX_ARCHIVE = 8 * 1024**3
MAX_FILES = 65536
ALLOWED = {'.ini', '.png', '.dds', '.json', '.txt', '.md', '.djd'}  # .djd: language deltas
# Thunderstore packages put storefront files next to the one pack folder. A
# catalogue version opts in by requiring this capability, so helpers older than
# this support never select it. The helper itself provides it on every runtime.
STOREFRONT = 'thunderstore-zip-v1'
STOREFRONT_FILES = {'manifest.json': 64 * 1024, 'README.md': 1024**2, 'CHANGELOG.md': 1024**2, 'icon.png': 1024**2}
STOREFRONT_REQUIRED = ('manifest.json', 'README.md', 'icon.png')
# The Mods page links a mod to its Thunderstore listing. The link is rebuilt from
# a strictly matched download URL, never taken from the catalogue as text.
COMMUNITY = 'https://thunderstore.io/c/def-jam-fight-for-ny-recompiled/'
STORE_FEED = COMMUNITY + 'api/v1/package/'
STORE_ICONS = 'https://ccdn.thunderstore.io/live/repository/icons/'
THUMBNAIL_SIDE = 128  # Fixed RGBA format consumed by pc_mods.cpp.
THUMBNAIL_BYTES = THUMBNAIL_SIDE ** 2 * 4
STORE_DOWNLOAD = re.compile(r'https://thunderstore\.io/package/download/([A-Za-z0-9_]{1,128})/([A-Za-z0-9_]{1,128})/\d+\.\d+\.\d+/')
STORE_VERSION = re.compile(r'[0-9]{1,10}\.[0-9]{1,10}\.[0-9]{1,10}')


def store_page(mod, preferred=None):
    """The mod's Thunderstore page from its newest Thunderstore download, or ''."""
    versions = ([preferred] if preferred else []) + sorted(mod['versions'], key=lambda v: semver(v['version']), reverse=True)
    for version in versions:
        for url in version['archive']['urls']:
            match = STORE_DOWNLOAD.fullmatch(url)
            if match:
                return f'{COMMUNITY}p/{match.group(1)}/{match.group(2)}/'
    return ''


def check(value, message):
    if not value:
        raise ModError(message)


def startup_millis():
    # Match the app/game clock so the helper's own timestamps can be compared directly.
    now = time.perf_counter_ns() if os.name == 'nt' else time.clock_gettime_ns(time.CLOCK_MONOTONIC)
    return now // 1000000


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read_json(path, default=None, maximum=MAX_INDEX):
    path = Path(path)
    if not path.exists() and not linked(path):
        return default
    check(not linked(path) and path.is_file() and path.stat().st_size <= maximum,
          'Unsafe or oversized state file')
    return json.loads(path.read_bytes(), object_pairs_hook=contract.unique_object)


def sync_directory(path):
    if os.name != 'nt':
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def durable_rename(source, target):
    source, target = Path(source), Path(target)
    if os.name == 'nt':
        import ctypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.MoveFileExW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
        kernel.MoveFileExW.restype = ctypes.c_int
        # Launcher polling and Windows file scanners can briefly deny replacing
        # a snapshot. Retry only sharing/access errors, for at most 0.9 seconds;
        # permanent errors still fail and preserve the previous installation.
        for attempt in range(10):
            if kernel.MoveFileExW(str(source), str(target), 0x1 | 0x8):
                break
            error = ctypes.get_last_error()
            if error not in (5, 32, 33) or attempt == 9:
                raise ctypes.WinError(error)
            time.sleep(0.02 * (attempt + 1))
    else:
        os.replace(source, target)
        sync_directory(target.parent)
        if source.parent != target.parent:
            sync_directory(source.parent)


def atomic_bytes(path, data):
    path = Path(path)
    check(not linked(path), 'Refusing state symlink')
    fd, name = tempfile.mkstemp(prefix='.pending-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        durable_rename(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def atomic_json(path, value):
    atomic_bytes(path, json_bytes(value))


def json_bytes(value):
    data = (json.dumps(value, sort_keys=True, ensure_ascii=False) + '\n').encode()
    check(len(data) <= MAX_INDEX, 'Manager metadata exceeds size limit')
    return data


def safe_dir(path):
    path = Path(path)
    check(not linked(path), 'Refusing directory symlink: ' + str(path))
    path.mkdir(parents=True, exist_ok=True)
    check(path.is_dir(), 'Not a directory')
    return path


@contextmanager
def file_lock(path, shared=False):
    check(not linked(path), 'Refusing lock symlink')
    with Path(path).open('a+b') as stream:
        try:
            if os.name == 'nt':
                import msvcrt
                import ctypes
                from ctypes import wintypes
                class Overlapped(ctypes.Structure):
                    _fields_ = [('internal', ctypes.c_size_t), ('internal_high', ctypes.c_size_t),
                                ('offset', wintypes.DWORD), ('offset_high', wintypes.DWORD), ('event', wintypes.HANDLE)]
                kernel = ctypes.WinDLL('kernel32', use_last_error=True)
                kernel.LockFileEx.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
                                             wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(Overlapped)]
                kernel.LockFileEx.restype = wintypes.BOOL
                kernel.UnlockFileEx.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
                                               wintypes.DWORD, ctypes.POINTER(Overlapped)]
                kernel.UnlockFileEx.restype = wintypes.BOOL
                handle = msvcrt.get_osfhandle(stream.fileno())
                overlapped = Overlapped()
                # Byte-range locks may cover EOF. Do not initialize the byte:
                # a running game holds it, and buffered writes can fail again
                # during close, escaping the normal busy-error handler.
                # CRT LK_NBRLCK is exclusive on Windows. Use the same real
                # shared LockFileEx protocol as the native launcher's lock.
                if not kernel.LockFileEx(handle, 1 | (0 if shared else 2), 0, 1, 0, ctypes.byref(overlapped)):
                    raise ctypes.WinError(ctypes.get_last_error())
            else:
                import fcntl
                fcntl.flock(stream, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
        except OSError as error:
            raise ModError('Mods are busy or the game is running; try again after it closes') from error
        try:
            yield
        finally:
            if os.name == 'nt':
                if not kernel.UnlockFileEx(handle, 0, 1, 0, ctypes.byref(overlapped)):
                    raise ctypes.WinError(ctypes.get_last_error())
            # Closing releases the OS-held lock, including on process exit.


def safe_relative(value):
    check(isinstance(value, str) and 0 < len(value) < 900 and '..' not in value,
          'Unsafe relative path')
    check(re.fullmatch(r'[A-Za-z0-9_./-]+', value), 'Unsupported path characters')
    parts = PurePosixPath(value).parts
    check(parts and not value.startswith('/') and all(p not in ('.', '..') and not p.startswith('.') for p in parts),
          'Unsafe relative path')
    # Windows aliases, device names, trailing dots/spaces and case collisions are unsafe on every host.
    reserved = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}
    check(all(not p.endswith('.') and p.split('.')[0].upper() not in reserved for p in parts), 'Reserved path')
    check('/'.join(parts) == value, 'Noncanonical path')
    return parts


def image_shape(path, png_only=False):
    with Path(path).open('rb') as stream:
        head = stream.read(128)
    if Path(path).suffix.lower() == '.png':
        check(head[:8] == b'\x89PNG\r\n\x1a\n' and len(head) >= 33 and head[12:16] == b'IHDR', 'Invalid PNG')
        from PIL import Image
        with Image.open(path) as picture:
            check(picture.format == 'PNG' and not getattr(picture, 'is_animated', False), 'Unsupported PNG')
            w, h = picture.size
            check(0 < w <= 16384 and 0 < h <= 16384 and w * h <= 64 * 1024**2, 'Image dimensions exceed limits')
            picture.verify()
        return w, h
    check(not png_only and Path(path).suffix.lower() == '.dds' and len(head) == 128 and head[:4] == b'DDS ', 'Unsupported image')
    size, flags, h, w = struct.unpack_from('<4I', head, 4)
    check(size == 124 and 0 < w <= 16384 and 0 < h <= 16384 and w * h <= 64 * 1024**2, 'Invalid DDS dimensions')
    check(struct.unpack_from('<I', head, 76)[0] == 32 and head[84:88] in (b'DXT1', b'DXT3', b'DXT5'), 'Unsupported DDS format')
    mips = max(1, struct.unpack_from('<I', head, 28)[0])
    check(mips <= 15 and mips <= max(w, h).bit_length(), 'Invalid DDS mip count')
    check(struct.unpack_from('<I', head, 112)[0] == 0 and struct.unpack_from('<I', head, 24)[0] <= 1 and struct.unpack_from('<I', head, 80)[0] & 4, 'DDS cube/volume unsupported')
    block = 8 if head[84:88] == b'DXT1' else 16
    expected = 128
    for _ in range(mips):
        expected += max(1, (w + 3)//4) * max(1, (h + 3)//4) * block
        w, h = max(1, w//2), max(1, h//2)
    check(Path(path).stat().st_size == expected, 'Invalid DDS payload size')
    return struct.unpack_from('<I', head, 16)[0], struct.unpack_from('<I', head, 12)[0]


LANGUAGE_TARGET = re.compile(r'[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*')
LANGUAGE_DELTA = re.compile(r'[A-Za-z0-9_-]+(/[A-Za-z0-9_.-]+)*\.djd')


def pack_file(folder, relative):
    """Validate every component before opening an installed pack's data file."""
    safe_relative(relative)
    path = Path(folder)
    check(not linked(path), 'Redirected pack folder')
    for part in PurePosixPath(relative).parts:
        path = path / part
        check(not linked(path), 'Redirected pack file path: ' + relative)
    return path


def language_manifest(folder):
    """Read one validated manifest snapshot for installation or composition.

    Native/application adapters verify the deltas against the player's dump.
    This checks the manifest shape, paths and presence of its delta files.
    """
    folder = Path(folder)
    check(not linked(folder), 'Redirected language pack folder')
    ini = folder / 'language.ini'
    check(ini.is_file() and not linked(ini) and ini.stat().st_size <= 1024**2, 'Missing/oversized language.ini')
    raw = ini.read_text(encoding='utf-8-sig')
    check(all(len(line.encode('utf-8')) < 1900 for line in raw.splitlines()), 'language.ini line too long')
    parser = configparser.ConfigParser(interpolation=None, comment_prefixes=(';', '#'),
                                       inline_comment_prefixes=None, strict=True)
    parser.optionxform = str
    parser.read_string(raw)
    check(not parser.defaults() and set(parser.sections()) <= {'language', 'files'}, 'Unsupported language.ini section')
    check(parser.get('language', 'schema', fallback='') == '1', 'Unsupported language.ini schema')
    check(parser.get('language', 'name', fallback='').strip() and parser.get('language', 'language', fallback='').strip(),
          'language.ini needs name and language')
    check(parser.get('language', 'base', fallback='english') in ('english', 'french'),
          'language.ini base must be english or french')
    check(parser.has_section('files') and 0 < len(parser['files']) <= 256, 'Missing language file entries')
    targets = set()
    for target, delta in parser['files'].items():
        parts = [part.strip() for part in target.split('|')]
        check(all(LANGUAGE_TARGET.fullmatch(part) and '..' not in part.split('/') for part in parts),
              'Invalid language target')
        check('|'.join(parts).casefold() not in targets, 'Language target listed twice')
        targets.add('|'.join(parts).casefold())
        delta = delta.strip()
        check(LANGUAGE_DELTA.fullmatch(delta), 'Invalid language delta path')
        path = pack_file(folder, delta)
        check(path.is_file(), 'Missing delta: ' + delta)
        with path.open('rb') as stream:
            check(stream.read(8) == b'DJDELTA1', 'Not a language delta: ' + delta)
    return parser


def validate_language(folder):
    language_manifest(folder)
    return {'capabilities': ['language-v1'], 'texture_ids': [], 'wide_ids': []}


def validate_pack(folder):
    if (folder / 'campaign.json').exists():
        return campaign_pack.receipt(folder)
    if (folder / 'clothing.json').exists():
        check(not any((folder / name).exists() for name in ('fighters.json', 'language.ini', 'manifest.ini')),
              'Clothing packs cannot also be fighter, texture or language packages')
        from clothing_pack import ClothingError, receipt
        try:
            return receipt(folder)
        except ClothingError as error:
            raise ModError(str(error)) from error
    if (folder / 'fighters.json').exists():
        check(not (folder / 'language.ini').exists() and not (folder / 'manifest.ini').exists(),
              'Fighter packages cannot also be texture or language packages')
        from fighter_packages import receipt
        return receipt(folder)
    if (folder / 'language.ini').exists():
        result = validate_language(folder)
        if (folder / 'manifest.ini').exists():
            # The language mod's own images, in the texture-pack format (docs/language-packs.md).
            images = validate_textures(folder)
            result = dict(images, capabilities=result['capabilities'] + images['capabilities'])
        return result
    return validate_textures(folder)


def validate_textures(folder):
    manifest = folder / 'manifest.ini'
    check(manifest.is_file() and not manifest.is_symlink() and manifest.stat().st_size <= 16 * 1024**2,
          'Missing/oversized manifest')
    raw = manifest.read_text(encoding='utf-8-sig')
    check(all(len(line.encode('utf-8')) < 1900 for line in raw.splitlines()), 'Manifest line too long')
    parser = configparser.ConfigParser(interpolation=None, strict=True)
    parser.optionxform = str
    parser.read_string(raw)
    check(not parser.defaults() and set(parser.sections()) <= {'pack', 'textures', 'wide'}, 'Unsupported manifest section')
    check(parser.get('pack', 'schema', fallback='') == '1', 'Unsupported manifest schema')
    check(parser.get('pack', 'png_mips', fallback='opacity') in ('channels', 'opacity'), 'Invalid PNG mip policy')
    compositor = parser.get('pack', 'compositor', fallback='')
    check(compositor in ('', 'story-caf-v1'), 'Unsupported texture compositor')
    check(parser.has_section('textures') and 0 < len(parser['textures']) <= MAX_FILES, 'Missing texture entries')
    refs, dimensions = set(), {}
    def reference(value, png_only=False):
        path = pack_file(folder, value)
        check(path.is_file() and not linked(path), 'Missing image: ' + value)
        dims = image_shape(path, png_only)
        refs.add(value)
        return dims
    for key, value in parser['textures'].items():
        check(re.fullmatch('[0-9a-f]{64}', key), 'Invalid texture ID')
        dimensions[key] = reference(value)
    if parser.has_section('wide'):
        for key, value in parser['wide'].items():
            check(re.fullmatch('[0-9a-f]{64}', key), 'Invalid wide anchor ID')
            if value == 'stretch':
                continue  # Runtime can stretch a live/original overlay without replacing its pixels.
            check(key in dimensions, 'Wide slab anchor has no texture entry')
            slabs = value.split(';')
            check(0 < len(slabs) <= 16, 'Too many wide slabs')
            for slab in slabs:
                shift, separator, relative = slab.partition(':')
                check(separator and (shift == 'inner' or re.fullmatch(r'-?[0-9]+', shift)), 'Invalid wide shift')
                check(shift == 'inner' or -16384 <= int(shift) <= 16384, 'Wide shift exceeds limits')
                check(reference(relative, True) == dimensions[key], 'Wide slab/anchor dimensions differ')
    return {'capabilities': ['textures-v1'] + (['story-caf-v1'] if compositor else []) + (['wide-v1'] if parser.has_section('wide') else []),
            'texture_ids': list(dimensions), 'wide_ids': list(parser['wide']) if parser.has_section('wide') else []}


def check_storefront(bundle, rows, version=None):
    """Validate a Thunderstore package's root files. None of them is installed.

    The catalogue stays the authority for identity, dependencies and order;
    manifest.json only has to be well formed and, for a catalogue install,
    carry the same release number as the catalogue version.
    """
    for name in STOREFRONT_REQUIRED:
        check(name in rows, 'Thunderstore package is missing ' + name)
    for name, row in rows.items():
        check(row.file_size <= STOREFRONT_FILES[name], 'Oversized Thunderstore file: ' + name)
    try:
        manifest = json.loads(bundle.read(rows['manifest.json']).decode('utf-8-sig'),
                              object_pairs_hook=contract.unique_object)
        for name in ('README.md', 'CHANGELOG.md'):
            if name in rows:
                bundle.read(rows[name]).decode('utf-8-sig')
    except (UnicodeDecodeError, ValueError) as error:
        raise ModError('Invalid Thunderstore metadata: ' + str(error)) from error
    check(isinstance(manifest, dict), 'Invalid Thunderstore manifest.json')
    keys = ('name', 'version_number', 'website_url', 'description', 'dependencies')
    check(all(key in manifest for key in keys), 'Thunderstore manifest.json needs ' + ', '.join(keys))
    check(isinstance(manifest['name'], str) and re.fullmatch(r'[A-Za-z0-9_]{1,128}', manifest['name']),
          'Invalid Thunderstore package name')
    number = manifest['version_number']
    check(isinstance(number, str) and re.fullmatch(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)', number),
          'Invalid Thunderstore version_number')
    check(version is None or number == version.split('-')[0].split('+')[0],
          'Thunderstore version_number differs from the catalogue version')
    check(isinstance(manifest['description'], str) and len(manifest['description']) <= 250
          and isinstance(manifest['website_url'], str), 'Invalid Thunderstore description or website_url')
    check(isinstance(manifest['dependencies'], list) and all(isinstance(d, str) for d in manifest['dependencies']),
          'Invalid Thunderstore dependencies')
    head = bundle.read(rows['icon.png'])[:24]
    check(head[:8] == b'\x89PNG\r\n\x1a\n' and head[12:16] == b'IHDR'
          and struct.unpack('>II', head[16:24]) == (256, 256), 'Thunderstore icon.png must be a 256x256 PNG')
    return number


def unpack_archive(archive, descriptor, destination, cancelled=lambda: None, storefront=False, version=None, progress=None):
    check(Path(archive).stat().st_size == descriptor['size'] and sha(archive) == descriptor['sha256'],
          'Package size or SHA-256 mismatch')
    check(descriptor['size'] <= MAX_ARCHIVE and descriptor['unpacked_size'] <= 16 * 1024**3
          and descriptor['file_count'] <= MAX_FILES, 'Package exceeds installer limits')
    root = descriptor['root']
    contract.slug(root)
    files, seen, size, wrapper = [], set(), 0, {}
    with zipfile.ZipFile(archive) as bundle:
        fighter = root + '/fighters.json' in bundle.namelist()
        campaign = root + '/campaign.json' in bundle.namelist()
        allowed = ALLOWED | {'.bin', '.xsh', '.wav', '.elf', '.o'} if fighter else ALLOWED
        check(len(bundle.infolist()) <= MAX_FILES * 2, 'Too many archive entries')
        for row in bundle.infolist():
            cancelled()
            name = row.filename[:-1] if row.is_dir() else row.filename
            parts = safe_relative(name)
            folded = name.casefold()
            check(folded not in seen, 'Duplicate/case-colliding archive path')
            seen.add(folded)
            mode = row.external_attr >> 16
            check(not row.flag_bits & 1 and stat.S_IFMT(mode) in (0, stat.S_IFREG, stat.S_IFDIR), 'Links/encrypted/special entries forbidden')
            if storefront and name in STOREFRONT_FILES and not row.is_dir():
                wrapper[name] = row  # exact names only; checked below, never installed
                continue
            check(parts[0] == root, 'Unexpected archive root')
            if campaign:
                check((row.is_dir() and parts == (root,)) or
                      (not row.is_dir() and parts == (root, 'campaign.json') and
                       row.file_size <= campaign_pack.MAX_MANIFEST), 'Unexpected campaign content')
            else:
                check(name.casefold() != root + '/campaign.json', 'Use exact campaign.json filename')
            if row.is_dir():
                continue
            check(len(parts) > 1 and PurePosixPath(name).suffix.lower() in allowed
                  and row.file_size <= MAX_FILE, 'Unsupported/oversized archive file')
            size += row.file_size
            files.append((row, parts[1:]))
        store_version = check_storefront(bundle, wrapper, version) if storefront else None
        check(len(files) == descriptor['file_count'] and size == descriptor['unpacked_size'], 'Unpacked size/file-count mismatch')
        check(shutil.disk_usage(destination.parent).free >= size + 32 * 1024**2, 'Not enough free space to install')
        destination.mkdir()
        hashes = {}
        written = 0
        for row, parts in files:
            cancelled()
            target = destination.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(row) as source, target.open('xb') as output:
                copied = 0
                while chunk := source.read(1024 * 1024):
                    cancelled()
                    copied += len(chunk)
                    written += len(chunk)
                    check(copied <= row.file_size, 'Archive expansion exceeds declared size')
                    output.write(chunk)
                    if progress:
                        progress(written, size)
                output.flush()
                os.fsync(output.fileno())
            check(copied == row.file_size, 'Truncated archive entry')
            hashes['/'.join(parts)] = sha(target)
        for directory in sorted((p for p in destination.rglob('*') if p.is_dir()),
                                key=lambda p: len(p.parts), reverse=True):
            sync_directory(directory)
        sync_directory(destination)
        pack = validate_pack(destination)
        if campaign:
            check(pack['campaign_id'] == root, 'Campaign ID differs from archive root')
            release = pack['campaign_version']
            check(version is None or release == version, 'Campaign version differs from catalogue')
            check(not store_version or release.split('-')[0] == store_version, 'Campaign version differs from Thunderstore')
    return dict(files=hashes, **pack)


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        contract.https(newurl)
        return super().redirect_request(request, fp, code, msg, headers, newurl)


def open_url(url, headers=None, timeout=20):
    contract.https(url)
    return urllib.request.build_opener(SafeRedirect()).open(
        urllib.request.Request(url, headers={'User-Agent': 'DefJamMods/1', 'Accept-Encoding': 'identity', **(headers or {})}), timeout=timeout)


def fetch_small(url, limit, timeout=20):
    with open_url(url, timeout=timeout) as response:
        check(response.status == 200, 'Unexpected catalogue response')
        data = response.read(limit + 1)
        check(len(data) <= limit, 'Catalogue response too large')
        return data


def fetch_thumbnail(url, timeout):
    from PIL import Image

    raw = fetch_small(url, STOREFRONT_FILES['icon.png'], timeout)
    try:
        with Image.open(io.BytesIO(raw), formats=['PNG']) as image:
            if image.size == (256, 256):
                return image.convert('RGBA').resize((THUMBNAIL_SIDE, THUMBNAIL_SIDE), Image.Resampling.LANCZOS).tobytes()
    except Image.DecompressionBombError:
        pass
    return None


def semver(value):
    match = contract.version(value.removeprefix('v'))
    pre = match[4]
    return (int(match[1]), int(match[2]), int(match[3]), pre is None,
            tuple((0, int(p)) if p.isdigit() else (1, p) for p in pre.split('.')) if pre else ())


def verify_index(raw, signature, keys, highest=0, digest=None, now=None, fresh=False):
    check(len(raw) <= MAX_INDEX and len(signature) == 64, 'Invalid catalogue/signature length')
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    verified = False
    for key in keys:
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(signature, raw)
            verified = True
            break
        except InvalidSignature:
            pass
    check(verified, 'Catalogue signature is invalid or untrusted')
    index = json.loads(raw, object_pairs_hook=contract.unique_object)
    contract.fields(index, 'schema game revision issued expires mods')
    check(index['schema'] == 1 and index['game'] == 'defjam-ffny-recomp', 'Unsupported catalogue')
    # Reuse the exact source contract but do not canonicalize before signature verification.
    contract.build(index['mods'], index['revision'], index['issued'], index['expires'])
    check(index['revision'] >= highest, 'Catalogue rollback rejected')
    check(index['revision'] != highest or not digest or hashlib.sha256(raw).hexdigest() == digest,
          'Catalogue changed without a new revision')
    now = now or dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    check(contract.timestamp(index['issued']) <= now + dt.timedelta(minutes=5), 'Catalogue issued in the future')
    if fresh:
        check(contract.timestamp(index['expires']) > now, 'Catalogue expired; refresh before installing')
    return index


def campaign_decoder(python_root):
    override = os.environ.get('RECOMP_DJTT_FFMPEG')
    if override:
        return Path(override)
    if sys.platform == 'win32':
        return python_root / 'Lib/site-packages/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v9.0.2.exe'
    if sys.platform == 'darwin':
        check(int(platform.mac_ver()[0].split('.')[0]) >= 12,
              'The bundled narration decoder requires macOS 12. Use a compatible local decoder on macOS 11.')
        name = 'ffmpeg-macos-aarch64-v9.0'
    else:
        name = 'ffmpeg-linux-x86_64-v9.0.2'
    return python_root / 'lib/python3.13/site-packages/imageio_ffmpeg/binaries' / name


class Manager:
    def __init__(self, data, runtime='0.0.0', capabilities=('textures-v1',), keys=None, cancel=None, prerelease=False, game=None):
        self.data_path = Path(data).absolute()
        self.data = trusted_root(self.data_path)
        safe_dir(self.data)
        self.root = safe_dir(self.data / 'mod-manager')
        self.mods = safe_dir(self.data / 'mods')
        self.cache = safe_dir(self.root / 'downloads')
        self.staging = safe_dir(self.root / 'staging')
        self.backups = safe_dir(self.root / 'rollback')
        self.runtime, self.capabilities = runtime, set(capabilities) | {STOREFRONT}
        key_config = read_json(KEYS, {}) if keys is None else {'keys': keys}
        self.keys = key_config.get('keys', [])
        self.cancel_file = Path(cancel) if cancel else None
        self.message = ''
        self.startup_migration = {}
        self.prerelease = prerelease
        self.game = trusted_root(game or Path.cwd() / 'game')  # The verified dump may use the normal game junction.
        self.language = None          # Language pack folder the fighter manifest is composed for.
        self.fighters_changed = False  # A command changed what the fighter manifest describes.
        self.clothing_changed = False  # A command changed an installed or enabled clothing pack.

    def input_path(self, path):
        # The launcher and file picker can use the original spelling of the
        # data root. Rebase only that prefix, then check its managed contents.
        path = Path(path).absolute()
        for root in (self.data, self.data_path):
            if path.is_relative_to(root):
                return ordinary_path(self.data / path.relative_to(root), root=self.data)
        return selected_path(path)

    def cancelled(self):
        check(not (self.cancel_file and self.cancel_file.exists()), 'Operation cancelled; previous installation preserved')

    def progress(self, text, done=0, total=0):
        self.message = text
        clean = text.replace('\n', ' ').replace('\r', ' ')[:2000]
        progress = f'[progress]\nmessage={clean}\ndone={done}\ntotal={total}\n'
        if self.startup_migration:
            progress += '[startup]\n' + ''.join(f'{key}={value}\n' for key, value in self.startup_migration.items())
        atomic_bytes(self.root / 'progress.ini', progress.encode())
        print(json.dumps(dict(event='progress', message=text, done=done, total=total)), flush=True)

    def state(self):
        state = read_json(self.root / 'state.json', {'schema': 1, 'installed': {}})
        check(state.get('schema') == 1 and isinstance(state.get('installed'), dict), 'Invalid manager state')
        # Builds up to v1.2.0-beta.3 stored an install-history fighter ledger here. Fighter numbers now
        # follow the enabled packs alone (fighter_bindings.allocate with no history), so an old field
        # is read past and dropped at the next write.
        state.pop('fighter_ledger', None)
        campaigns = state.get('campaigns', [])
        contract.strings(campaigns, contract.slug)
        check(all(state['installed'].get(key, {}).get('category') == 'campaigns' for key in campaigns),
              'Enabled campaign is missing from the manager state')
        return state

    def trusted(self, fresh=False):
        saved = read_json(self.root / 'catalogue.json')
        check(saved, 'No verified catalogue cached; use Refresh catalogue when online')
        return verify_index(base64.b64decode(saved['raw'], validate=True), base64.b64decode(saved['signature'], validate=True),
                            self.keys, saved['revision'], saved['sha256'], fresh=fresh)

    def refresh(self, url=CATALOGUE_URL, timeout=20):
        check(self.keys, 'Catalogue signing key has not been provisioned; local mods still work')
        self.progress('Checking project catalogue')
        try:
            raw = fetch_small(url, MAX_INDEX, timeout)
            signature = fetch_small(url + '.sig', 64, timeout)
        except (urllib.error.URLError, TimeoutError) as error:
            raise ModError('Could not reach the catalogue. Check your connection and try again.') from error
        previous = read_json(self.root / 'catalogue.json', {})
        index = verify_index(raw, signature, self.keys, previous.get('revision', 0), previous.get('sha256'), fresh=True)
        atomic_json(self.root / 'catalogue.json', dict(raw=base64.b64encode(raw).decode(),
                    signature=base64.b64encode(signature).decode(), revision=index['revision'],
                    sha256=hashlib.sha256(raw).hexdigest(), fetched=dt.datetime.now(dt.timezone.utc).isoformat()))
        self.progress('Catalogue verified and refreshed')
        return index

    def cached_storefront(self):
        try:
            saved = read_json(self.root / 'thunderstore.json', {})
            if isinstance(saved, dict):
                return {key: row for key, row in saved.items() if isinstance(row, dict)}
        except (ValueError, OSError):
            pass
        return {}

    def refresh_storefront(self, index):
        """Cache public listing artwork and copy for packages in the verified catalogue."""
        pages = {mod['id']: store_page(mod) for mod in index['mods']}
        pages = {identifier: page for identifier, page in pages.items() if page}
        if not pages:
            return
        try:
            feed = json.loads(fetch_small(STORE_FEED, MAX_INDEX, CHECK_TIMEOUT))
            if not isinstance(feed, list):
                return
            wanted = set(pages.values())
            packages = {row['package_url']: row for row in feed if isinstance(row, dict)
                        and isinstance(row.get('package_url'), str) and row['package_url'] in wanted}
            thumbnails = safe_dir(self.root / 'thunderstore-thumbnails')
            cached = self.cached_storefront()
            current = {}
            deadline = time.monotonic() + 8
            for identifier, page in pages.items():
                self.cancelled()
                versions = packages.get(page, {}).get('versions')
                if not isinstance(versions, list):
                    continue
                versions = [version for version in versions if isinstance(version, dict)
                            and isinstance(version.get('version_number'), str)
                            and STORE_VERSION.fullmatch(version['version_number'])]
                if not versions:
                    continue
                latest = max(versions, key=lambda version: tuple(map(int, version['version_number'].split('.'))))
                description = latest.get('description')
                row = {'page': page, 'description': description[:250] if isinstance(description, str) else ''}
                previous = cached.get(identifier, {})
                target = thumbnails / (identifier + '.rgba')
                if (previous.get('page') == page and isinstance(previous.get('thumbnail'), str)
                        and STORE_VERSION.fullmatch(previous['thumbnail'])
                        and not linked(target) and target.is_file() and target.stat().st_size == THUMBNAIL_BYTES):
                    row['thumbnail'] = previous['thumbnail']
                version = latest['version_number']
                package = page.removeprefix(COMMUNITY + 'p/').rstrip('/').replace('/', '-')
                icon = f'{STORE_ICONS}{package}-{version}.png'
                remaining = deadline - time.monotonic()
                if latest.get('icon') == icon and row.get('thumbnail') != version and remaining > 0:
                    try:
                        pixels = fetch_thumbnail(icon, min(CHECK_TIMEOUT, remaining))
                        if pixels is not None:
                            atomic_bytes(target, pixels)
                            row['thumbnail'] = version
                    except (ValueError, OSError, ImportError, SyntaxError):
                        pass
                current[identifier] = row
            atomic_json(self.root / 'thunderstore.json', current)
        except (ValueError, OSError):
            # A stale or unavailable listing never affects the verified catalogue.
            pass

    def catalogue_age(self):
        """Seconds since the cached catalogue was fetched, or None when that is unknown."""
        fetched = read_json(self.root / 'catalogue.json', {}).get('fetched')
        try:
            when = dt.datetime.fromisoformat(fetched)
        except (TypeError, ValueError):
            return None
        return max(0.0, (dt.datetime.now(dt.timezone.utc) - when).total_seconds()) if when.tzinfo else None

    def check_updates(self, url=CATALOGUE_URL):
        """The launcher's start-up check behind "Mods (Updates Available)".

        Fetches the signed catalogue when the cached one is older than CHECK_INTERVAL, with a short
        timeout, and says nothing when that fails (offline, a bad signature, a rollback): the notice
        then keeps showing what the last verified catalogue said. Installing still needs a fresh
        catalogue and verifies it on its own, so this check only decides whether to mention updates.
        """
        age = self.catalogue_age()
        if not self.keys or (age is not None and age < CHECK_INTERVAL):
            return
        try:
            self.refresh(url, CHECK_TIMEOUT)
        except (ValueError, OSError, ImportError, urllib.error.URLError):
            pass

    def choose(self, mod_id, requested=None, prerelease=None):
        prerelease = self.prerelease if prerelease is None else prerelease
        index = self.trusted(fresh=True)
        mod = next((m for m in index['mods'] if m['id'] == mod_id), None)
        check(mod, 'Mod not found in verified catalogue')
        candidates = [v for v in mod['versions'] if v['version'] not in mod['revoked_versions']
                      and (prerelease or v['channel'] == 'stable')
                      and semver(v['min_recomp']) <= semver(self.runtime)
                      and set(v['capabilities']) <= self.capabilities
                      and (requested is None or v['version'] == requested)]
        check(candidates, 'No compatible, nonrevoked version available for this runtime/channel')
        return mod, max(candidates, key=lambda v: semver(v['version']))

    def download(self, archive):
        check(archive['size'] <= MAX_ARCHIVE, 'Archive exceeds download limit')
        complete = self.cache / (archive['sha256'] + '.zip')
        partial = self.cache / (archive['sha256'] + '.part')
        check(not linked(complete) and not linked(partial), 'Unsafe download cache link')
        if complete.is_file() and complete.stat().st_size == archive['size'] and sha(complete) == archive['sha256']:
            return complete
        last = None
        for url in archive['urls']:
            self.cancelled()
            start = partial.stat().st_size if partial.exists() else 0
            if start >= archive['size']:
                partial.unlink()
                start = 0
            try:
                with open_url(url, {'Range': f'bytes={start}-'} if start else {}) as response:
                    if response.status == 206:
                        expected = f'bytes {start}-{archive["size"]-1}/{archive["size"]}'
                        check(response.headers.get('Content-Range') == expected, 'Invalid range response')
                    elif response.status == 200:
                        start = 0
                    else:
                        raise ModError('Unexpected download status')
                    check(response.headers.get('Content-Encoding', 'identity') == 'identity', 'Encoded download unsupported')
                    length = response.headers.get('Content-Length')
                    check(length is not None and int(length) == archive['size'] - start, 'Invalid download length')
                    check(shutil.disk_usage(self.cache).free >= archive['size'] - start + 32 * 1024**2, 'Not enough free download space')
                    with partial.open('ab' if start else 'wb') as output:
                        count = start
                        while chunk := response.read(1024 * 1024):
                            self.cancelled()
                            count += len(chunk)
                            check(count <= archive['size'], 'Download exceeds signed size')
                            output.write(chunk)
                            self.progress('Downloading package', count, archive['size'])
                check(partial.stat().st_size == archive['size'] and sha(partial) == archive['sha256'], 'Download SHA-256/size mismatch')
                os.replace(partial, complete)
                return complete
            except (OSError, ValueError, urllib.error.URLError) as error:
                last = error
                if isinstance(error, ModError) and 'cancelled' in str(error):
                    raise
                if partial.exists() and partial.stat().st_size >= archive['size']:
                    partial.unlink()
        raise ModError('Download failed: ' + str(last))

    def unchanged(self, folder, receipt):
        if not folder.is_dir() or linked(folder):
            return False
        actual = {}
        for path in folder.rglob('*'):
            if linked(path):
                return False
            if path.is_file():
                actual[path.relative_to(folder).as_posix()] = sha(path)
        return actual == receipt['files']

    def recover(self):
        path = self.root / 'journal.json'
        journal = read_json(path)
        if not journal:
            return
        contract.slug(journal['id'])
        target, backup = self.mods / journal['id'], self.backups / journal['id']
        old, new = journal['old'], journal['new']
        state = self.state()
        if new and self.unchanged(target, new):
            state['installed'][journal['id']] = new
            if journal['id'] in state.get('fighters', []) and 'fighters-v1' in new.get('capabilities', []):
                self.fighters_changed = True
        elif old and self.unchanged(target, old):
            state['installed'][journal['id']] = old
        elif not target.exists() and not linked(target) and old and self.unchanged(backup, old):
            if new is None:  # Removal reached its filesystem commit.
                state['installed'].pop(journal['id'], None)
            else:
                durable_rename(backup, target)
                state['installed'][journal['id']] = old
        elif (not old or (new is None and journal['id'] not in state['installed']
                          and not backup.exists() and not linked(backup))) and not target.exists() and not linked(target):
            state['installed'].pop(journal['id'], None)
        else:
            raise ModError('Interrupted mod install needs recovery; files differ, preserved for inspection')
        if journal['id'] in state.get('campaigns', []) and journal['id'] not in state['installed']:
            state['campaigns'].remove(journal['id'])
        if journal['id'] in state.get('clothing', []):
            self.clothing_changed = True
            if state['installed'].get(journal['id'], {}).get('category') != 'clothing':
                state['clothing'].remove(journal['id'])
        atomic_json(self.root / 'state.json', state)
        if (new is None and old and journal['id'] not in state['installed']
                and self.unchanged(backup, old)):
            self.retire_backup(backup)
        path.unlink()
        sync_directory(self.root)
        self.progress('Recovered interrupted mod transaction')

    def retire_backup(self, backup):
        # Move the complete receipt-owned tree first. A crash during cleanup
        # must never leave a half-deleted rollback blocking a reinstall.
        retired = self.staging / uuid.uuid4().hex
        durable_rename(backup, retired)
        shutil.rmtree(retired)

    def commit(self, mod_id, stage, new):
        contract.slug(mod_id)
        with file_lock(self.root / 'runtime.lock'):
            self.recover()
            state = self.state()
            old = state['installed'].get(mod_id)
            if old and new and 'campaigns' in (old.get('category'), new.get('category')):
                check(old.get('adapter') == new.get('adapter'), 'Cannot change the campaign adapter on update')
            if new and new.get('category') == 'campaigns':
                check(new['campaign_id'] == mod_id, 'Campaign ID differs from mod ID')
                check(set(new['capabilities']) <= self.capabilities, 'Unsupported campaign adapter for this runtime')
            if new is None and mod_id in state.get('campaigns', []):
                state['campaigns'].remove(mod_id)
            if 'fighters-v1' in (new or {}).get('capabilities', []) or 'fighters-v1' in (old or {}).get('capabilities', []):
                from fighter_packages import candidate
                candidate(self, state, mod_id, stage, new)
            if mod_id in state.get('clothing', []):
                self.clothing_changed = True
                if (new or {}).get('category') != 'clothing':
                    state['clothing'].remove(mod_id)
            target, backup = self.mods / mod_id, self.backups / mod_id
            if old:
                check(self.unchanged(target, old), 'Managed mod has local edits/missing files; preserve them before replacing')
            else:
                check(not target.exists() and not linked(target), 'A local folder already uses this mod ID; it will not be overwritten')
            check(not linked(backup), 'Unsafe rollback folder')
            if backup.exists():
                check(old and old.get('previous') and self.unchanged(backup, old['previous']),
                      'Rollback folder has unowned or edited data; preserve it before replacing')
            if new and old:
                new['previous'] = {k: v for k, v in old.items() if k != 'previous'}
            if new:
                state['installed'][mod_id] = new
            else:
                state['installed'].pop(mod_id, None)
            # Refuse a receipt the bounded reader could not reopen, before any
            # pack moves. The journal's own bound is checked by atomic_json.
            self.cancelled()
            json_bytes(state)
            atomic_json(self.root / 'journal.json', dict(id=mod_id, old=old, new=new))
            if backup.exists():
                shutil.rmtree(backup)
                sync_directory(self.backups)
            if old:
                durable_rename(target, backup)
            if new:
                durable_rename(stage, target)
                state['installed'][mod_id] = new
            else:
                state['installed'].pop(mod_id, None)
            atomic_json(self.root / 'state.json', state)
            if new is None and backup.exists():
                self.retire_backup(backup)
            (self.root / 'journal.json').unlink()
            sync_directory(self.root)
            if mod_id in state.get('fighters', []):
                self.fighters_changed = True

    def install(self, mod_id, requested=None, prerelease=None, archive_path=None):
        mod, version = self.choose(mod_id, requested, prerelease)
        state = self.state()
        check(all(dep in state['installed'] for dep in version['depends']), 'Install required dependencies first')
        check(not any(dep in state['installed'] for dep in version['conflicts']), 'Conflicting managed mod installed')
        for other_id, other in state['installed'].items():
            check(other_id == mod_id or mod_id not in other.get('conflicts', []), 'Installed mod declares a conflict')
        package = Path(archive_path) if archive_path else self.download(version['archive'])
        stage = self.staging / uuid.uuid4().hex
        try:
            self.progress('Verifying and staging package')
            receipt = unpack_archive(package, version['archive'], stage, self.cancelled,
                                     storefront=STOREFRONT in version['capabilities'], version=version['version'])
            check(set(receipt['capabilities']) <= self.capabilities, 'Pack requires unsupported runtime features')
            check(set(receipt['capabilities']) <= set(version['capabilities']), 'Catalogue omits a required pack capability')
            check((campaign_pack.CAPABILITY in version['capabilities']) == (receipt.get('category') == 'campaigns'),
                  'Catalogue campaign type differs from payload')
            receipt.update(id=mod_id, folder=mod_id, version=version['version'], name=mod['name'],
                           archive_sha256=version['archive']['sha256'], conflicts=version['conflicts'])
            self.cancelled()
            self.progress('Installing verified package')
            self.commit(mod_id, stage, receipt)
            if receipt.get('category') == 'campaigns':
                self.progress('Campaign installed. Manage it in Campaigns.')
            else:
                self.progress('Installed; enable this pack in the Installed mods table, then set its priority in Load Order')
        finally:
            if stage.exists():
                shutil.rmtree(stage)

    def remove(self, mod_id):
        check(mod_id in self.state()['installed'], 'Only managed mods can be removed here')
        self.commit(mod_id, None, None)
        self.progress('Removed managed mod; local folders were preserved')

    def install_local(self, archive, *, studio_receipt=None):
        """Offline ZIP imports use the same verified install transaction."""
        archive = self.input_path(archive)
        check(archive.is_file() and archive.stat().st_size <= MAX_ARCHIVE, 'Missing or oversized ZIP')
        with zipfile.ZipFile(archive) as bundle:
            entries = bundle.infolist()
            check(0 < len(entries) <= MAX_FILES * 2, 'ZIP entry budget exceeded')
            # A Thunderstore download has storefront files beside the pack folder.
            storefront = any(row.filename in STOREFRONT_FILES for row in entries)
            payload = [row for row in entries if not (storefront and row.filename in STOREFRONT_FILES)]
            roots = {safe_relative(row.filename.rstrip('/'))[0] for row in payload}
            check(len(roots) == 1, 'ZIP needs one pack-id root folder')
            root = roots.pop(); contract.slug(root)
            clothing = root + '/clothing.json' in bundle.namelist()
            campaign = root + '/campaign.json' in bundle.namelist()
            check(campaign or clothing or root + '/fighters.json' in bundle.namelist(),
                  'The ZIP needs campaign.json, fighters.json or clothing.json')
            check(campaign or clothing or 'fighters-v1' in self.capabilities, 'This runtime does not support Fighter packs')
            check(not clothing or 'clothing-v1' in self.capabilities, 'This runtime does not support Clothing packs')
            files = [row for row in payload if not row.is_dir()]
            descriptor = dict(root=root, size=archive.stat().st_size, sha256=sha(archive),
                              file_count=len(files), unpacked_size=sum(row.file_size for row in files))
        stage = self.staging / uuid.uuid4().hex
        try:
            kind = 'Campaign' if campaign else 'Clothing' if clothing else 'Fighter'
            self.progress(f'Checking the {kind} ZIP')
            last = [0.0]

            def copying(done, total):
                # The launcher draws a progress bar from this; one update every tenth of a second is plenty.
                now = time.monotonic()
                if done >= total or now - last[0] >= 0.1:
                    last[0] = now
                    self.progress(f'Unpacking the {kind} ZIP', done, total)
            receipt = unpack_archive(archive, descriptor, stage, self.cancelled, storefront=storefront, progress=copying)
            self.progress('Checking the pack and saving it')
            if campaign:
                check(studio_receipt is None and receipt.get('category') == 'campaigns', 'Expected a Campaign package')
                receipt.update(id=root, folder=root, version=receipt['campaign_version'], name=receipt['campaign_name'],
                               archive_sha256=descriptor['sha256'], conflicts=[], origin='local')
                self.commit(root, stage, receipt)
                self.progress('Campaign installed. Manage it in Campaigns.')
                return
            check(receipt.get('category') == ('clothing' if clothing else 'fighters'), f'Expected a {kind} package')
            version = descriptor['sha256'][:12] if clothing else receipt['fighter_version']
            receipt.update(id=root, folder=root, version=version, name=root,
                           archive_sha256=descriptor['sha256'], conflicts=[], origin='local')
            self.cancelled()
            if studio_receipt is not None:
                check(studio_receipt['pack'] == root and studio_receipt['manifest_sha256'] == sha(stage / 'fighters.json'),
                      'Studio import changed before installation')
                receipt['studio'] = studio_receipt
            self.commit(root, stage, receipt)
            self.progress('Clothing pack installed. Enable it in Clothing; applies on Play.' if clothing else
                          'Fighter package installed. Enable the whole pack in Fighters; applies on Play.')
        finally:
            if stage.exists():
                shutil.rmtree(stage)

    def import_studio(self, source, output=None, *, donor_fallback=False, standalone=False, preview=False):
        from fighter_packages import build, enabled
        from fighter_studio_import import preview_key, staged_preview, stage_fighter, write_zip
        from fighter_cache import VerifiedCache
        check('fighters-v1' in self.capabilities, 'This runtime does not support Fighter packs')
        with tempfile.TemporaryDirectory(prefix='studio-', dir=self.staging) as temporary:
            work = Path(temporary)
            summary, provenance = [], {}
            try:
                state = self.state()
                saved_zip = ordinary_path(self.staging / 'studio-preview.zip')
                saved_receipt = ordinary_path(self.staging / 'studio-preview.json')
                key = None
                if preview or (output is None and saved_zip.is_file() and saved_receipt.is_file()):
                    self.progress('Checking FFNY-Studio source files')
                    key = preview_key(self, source, state, standalone)
                    self.cancelled()
                if key is not None and not preview:
                    provenance = staged_preview(VerifiedCache(self.root), saved_zip, saved_receipt, key, donor_fallback)
                    if provenance is not None:
                        self.progress('Reusing checked FFNY-Studio conversion')
                        self.install_local(saved_zip, studio_receipt=provenance)
                        if provenance['substitutions']:
                            self.progress(self.message + ' Retail donor fallback: ' + ', '.join(provenance['substitutions']) + '.')
                        return
                    provenance = {}
                folder, warnings = stage_fighter(source, work, self.game, donor_fallback=preview or donor_fallback,
                                                 standalone=standalone, describe=summary.append, provenance=provenance,
                                                 progress=self.progress, cancel=self.cancelled)
                if preview:
                    ids = sorted(set(enabled(state)) | {folder.name})
                    _, report, _, _ = build(self, state, ids=ids, replacements={folder.name: folder}, language=self.language)
                    budget = report.get('appearance_budget')
                    if budget:
                        summary.append(f"Appearance set uses {budget['compiled'] / 2**20:.1f} MiB, "
                                       f"{budget['remaining'] / 2**20:.1f} MiB remaining. ")
                    self.cancelled()
                    if key is not None:
                        archive = work / (folder.name + '.zip')
                        write_zip(folder, archive)
                        receipt = {'key': key, 'archive_sha256': sha(archive), 'provenance': provenance}
                        self.cancelled()
                        durable_rename(archive, saved_zip)
                        VerifiedCache(self.root).write_receipt(saved_receipt, receipt)
                    outcome = ('Can install with changes' if warnings else 'Ready to install without changes')
                    # Keep the manager projection on one INI line. The launcher wraps each row separately.
                    self.progress(' | '.join([outcome, *summary, 'Checked against enabled packs.']))
                    return
            except ValueError as error:
                if not preview:
                    raise
                hint = ' Try independent fighter.' if 'three outfits' in str(error) else ''
                raise ModError('Cannot install | ' + str(error) + hint) from error
            note = ' Retail donor fallback: ' + ', '.join(warnings) + '.' if warnings else ''
            archive = work / (folder.name + '.zip')
            if output is None:
                write_zip(folder, archive)
                self.install_local(archive, studio_receipt=provenance)
                if note:
                    self.progress(self.message + note)
                return
            output = ordinary_path(output)
            check(output.is_dir(), 'Choose an existing folder for the exported Fighter ZIP')
            destination = ordinary_path(output / archive.name)
            check(not destination.exists(), f'Export already exists: {destination}')
            build(self, self.state(), ids=[folder.name], replacements={folder.name: folder}, language=self.language)
            self.cancelled()
            with destination.open('xb') as stream:
                try:
                    write_zip(folder, stream)
                except BaseException:
                    stream.close()
                    destination.unlink()
                    raise
            self.progress(f'Exported {destination}.' + note)

    def activate_fighter(self, identifier, selected):
        from fighter_packages import build, enabled
        import fighter_manifest
        contract.slug(identifier)
        with file_lock(self.root / 'runtime.lock'):
            self.recover()
            state = self.state()
            current = enabled(state)
            chosen = sorted(set(current) | {identifier}) if selected else [item for item in current if item != identifier]
            check(not selected or identifier in state['installed'], 'Install this Fighter package before enabling it')
            proposed = {**state, 'fighters': chosen}
            self.progress('Compiling the enabled fighter packs')
            built = build(self, proposed, language=self.language) if chosen else None
            self.cancelled()
            atomic_json(self.root / 'state.json', proposed)
            # The game reads only this manifest at Play; no Python runs then.
            fighter_manifest.write(self, proposed, language=self.language, built=built)
            self.fighters_changed = False
            self.progress('Fighter selection saved. Applies on Play; custom progress is retained when disabled.')

    def prepare_fighters(self):
        """Run before Play only when the manifest is missing or stale, or saves need moving."""
        import fighter_manifest
        from fighter_migrate import migrate
        # The game already holds runtime.lock shared from here until it exits;
        # writer.lock (held by main) keeps other mod commands out meanwhile.
        with file_lock(self.root / 'runtime.lock', shared=True):
            trace = os.environ.get('RECOMP_STARTUP_TRACE') == '1'
            if trace:
                self.startup_migration['migration_begin'] = startup_millis()
            self.progress('Checking fighter-era saves')
            try:
                backup = migrate(self)
            finally:
                if trace:
                    self.startup_migration['migration_end'] = startup_millis()
            self.progress('Preparing the enabled fighter packs')
            fighter_manifest.write(self, self.state(), language=self.language)
            self.fighters_changed = False
            self.progress('Fighter packs ready' + ('; your saves were moved back into the save folder' if backup else ''))

    def clothing_packs(self, state):
        """Folders of the enabled, installed clothing packs."""
        return [self.mods / item for item in state.get('clothing', []) if item in state['installed']]

    def build_clothing(self, state):
        """Compile the enabled clothing packs into <data>/cache/clothing; none enabled, no cache.

        The game reads only that cache (src/patches/clothing.c), so it is rebuilt whenever a
        clothing pack is enabled or disabled, and when an enabled one is updated or removed."""
        from clothing_pack import ClothingError, compile_packs
        cache = self.data / 'cache' / 'clothing'
        packs = self.clothing_packs(state)
        if not packs:
            if cache.exists():
                shutil.rmtree(cache)
            return None
        stage = self.data / 'cache' / ('clothing-' + uuid.uuid4().hex)
        try:
            built = compile_packs(self.game, packs, stage)
            if cache.exists():
                shutil.rmtree(cache)
            durable_rename(stage, cache)
            return built
        except ClothingError as error:
            raise ModError(str(error)) from error
        finally:
            if stage.exists():
                shutil.rmtree(stage)

    def activate_clothing(self, identifier, selected):
        contract.slug(identifier)
        with file_lock(self.root / 'runtime.lock'):
            self.recover()
            state = self.state()
            check(not selected or identifier in state['installed'], 'Install this Clothing pack before enabling it')
            check(not selected or state['installed'][identifier].get('category') == 'clothing',
                  'That pack is not a Clothing pack')
            current = state.get('clothing', [])
            chosen = sorted(set(current) | {identifier}) if selected else [item for item in current if item != identifier]
            proposed = {**state, 'clothing': chosen}
            self.progress('Compiling the enabled clothing packs')
            built = self.build_clothing(proposed)
            atomic_json(self.root / 'state.json', proposed)
            self.clothing_changed = False
            count = len(built['items']) if built else 0
            self.progress(f'Clothing selection saved: {count} custom item(s). Applies on Play.')

    def refresh_clothing(self):
        with file_lock(self.root / 'runtime.lock'):
            self.progress('Updating the enabled clothing packs')
            self.build_clothing(self.state())
            self.clothing_changed = False

    def refresh_fighters(self):
        import fighter_manifest
        from fighter_packages import enabled
        with file_lock(self.root / 'runtime.lock'):
            state = self.state()
            if not enabled(state):
                fighter_manifest.remove(self)
                return
            self.progress('Updating the enabled fighter packs')
            fighter_manifest.write(self, state, language=self.language)

    def import_takeover(self, archive):
        with file_lock(self.root / 'runtime.lock'):
            self.recover()
            receipt = self.state()['installed'].get('djtt', {})
            check(receipt.get('adapter') == 'takeover-v1', 'Install The Takeover first')
            self.campaign_manifest('djtt', receipt)
            takeover_source.import_iso(self.input_path(archive), self.data / 'cache/takeover-source',
                                       self.cancelled, self.progress)
            self.progress('Takeover files verified. Enable The Takeover in Campaigns.')

    def prepare_takeover(self, source):
        # The launcher runs in the installed source tree. Its own update
        # payload can be newer than the currently installed game.
        game_source = Path(__file__).resolve().parents[1]
        if os.environ.get('DEFJAM_INSTALL_DIR'):
            install = Path(os.environ['DEFJAM_INSTALL_DIR']).resolve()
            receipt = read_json(install / 'installed.json', {})
            check(isinstance(receipt, dict) and all(isinstance(receipt.get(k), str) for k in ('source', 'data')),
                  'Missing or invalid game installation receipt.')
            game_source = Path(receipt['source']).resolve(strict=True)
            check(game_source.name == 'source' and game_source.parent.parent == install / 'versions'
                  and Path(receipt['data']).resolve() == self.data,
                  'Campaign runtime does not belong to this installation.')
        scripts = game_source / 'scripts'
        helper = scripts / 'djtt_native_runtime_install.py'
        python = scripts.parent.parent / ('python/python.exe' if os.name == 'nt' else 'python/bin/python3')
        interpreter = os.environ.get('RECOMP_DJTT_TRUSTED_PYTHON') or str(python)
        ffmpeg = campaign_decoder(game_source.parent / 'python')
        check(helper.is_file() and Path(interpreter).is_absolute() and Path(interpreter).is_file(),
              'Campaign runtime missing. Repair the game installation.')
        check(ffmpeg.is_absolute() and ffmpeg.is_file(), 'Campaign audio decoder missing.')
        directory = self.data / 'campaigns/djtt'
        selector = ordinary_path(directory / 'runtime.ini', root=self.data)
        cache = self.root / 'takeover-runtime.json'
        # Only reuse the exact generation published by this runtime. The game
        # repeats ownership, menu and venue validation before mounting it.
        fingerprint = [self.runtime, str(helper), str(interpreter), str(self.game), source.name,
                       hashlib.sha256(helper.read_bytes()).hexdigest()]
        if selector.is_file() and selector.stat().st_size < 65536:
            saved = read_json(cache, {})
            if (isinstance(saved, dict) and saved.get('inputs') == fingerprint and
                    saved.get('selector') == hashlib.sha256(selector.read_bytes()).hexdigest()):
                return
        self.progress('Preparing Takeover scenes, narration and venues')
        result = subprocess.run([interpreter, '-I', '-B', helper, 'prepare', self.data, self.game, source, ffmpeg],
                                capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if result.returncode:
            details = result.stderr.decode('utf-8', errors='replace').strip().splitlines()
            raise ModError('Campaign preparation failed. ' + (details[-1][:300] if details else 'Check the installation.'))

        atomic_json(cache, dict(inputs=fingerprint, selector=hashlib.sha256(selector.read_bytes()).hexdigest()))

    def activate_campaign(self, identifier, selected):
        contract.slug(identifier)
        with file_lock(self.root / 'runtime.lock'):
            self.recover()
            state = self.state()
            receipt = state['installed'].get(identifier, {})
            check(receipt.get('category') == 'campaigns', 'Unknown campaign')
            active = state.setdefault('campaigns', [])
            if selected:
                pack = self.campaign_manifest(identifier, receipt)
                if pack['adapter'] == 'takeover-v1':
                    self.progress('Checking Takeover files')
                    source = self.data / 'cache/takeover-source' / takeover_source.INVENTORY_SHA
                    takeover_source.verify(source, self.cancelled)
                    self.prepare_takeover(source)
                if identifier not in active:
                    active.append(identifier)
            elif identifier in active:
                active.remove(identifier)
            self.cancelled()
            atomic_json(self.root / 'state.json', state)
            self.progress('Campaign enabled for next Play.' if selected else 'Campaign disabled. Saves retained.')
            self.view()  # Publish while the game is still excluded by runtime.lock.

    def campaign_manifest(self, identifier, receipt):
        contract.slug(identifier)
        folder = self.mods / identifier
        check(self.unchanged(folder, receipt), 'Campaign files changed. Repair the installed campaign.')
        pack = campaign_pack.receipt(folder)
        check(pack['campaign_id'] == identifier and pack['campaign_version'] == receipt['version']
              and pack['adapter'] == receipt['adapter'], 'Campaign receipt mismatch')
        check(set(pack['capabilities']) <= self.capabilities, 'Unsupported campaign adapter for this runtime')
        return pack

    def rollback(self, mod_id):
        contract.slug(mod_id)
        receipt = self.state()['installed'].get(mod_id, {}).get('previous')
        check(receipt and self.unchanged(self.backups / mod_id, receipt), 'No intact prior version available')
        stage = self.staging / uuid.uuid4().hex
        try:
            shutil.copytree(self.backups / mod_id, stage)
            self.cancelled()
            self.commit(mod_id, stage, receipt)
            self.progress('Previous version restored')
        finally:
            if stage.exists():
                shutil.rmtree(stage)

    def view(self):
        state = self.state()
        storefront = self.cached_storefront()
        rows, info = [], 'Catalogue has not been published yet; local mods remain available'
        try:
            index = self.trusted()
            stale = contract.timestamp(index['expires']) <= dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
            info = ('Cached catalogue expired; refresh before installing' if stale else
                    f'Verified catalogue revision {index["revision"]}; updates are your choice')
            for mod in index['mods']:
                installed = state['installed'].get(mod['id'], {})
                choices = [v for v in mod['versions'] if (self.prerelease or v['channel'] == 'stable') and v['version'] not in mod['revoked_versions']
                           and semver(v['min_recomp']) <= semver(self.runtime) and set(v['capabilities']) <= self.capabilities]
                latest = max(choices, key=lambda v: semver(v['version'])) if choices else None
                revoked = installed.get('version') in mod['revoked_versions']
                page = store_page(mod, latest)
                listing = storefront.get(mod['id'], {})
                if listing.get('page') != page:
                    listing = {}
                description = listing.get('description')
                thumbnail = listing.get('thumbnail')
                rows.append(dict(id=mod['id'], name=mod['name'], authors=', '.join(mod['authors']),
                    description=(description if isinstance(description, str) and description.strip() else mod['description']),
                    thumbnail=(thumbnail if isinstance(thumbnail, str) and STORE_VERSION.fullmatch(thumbnail) else ''),
                    category='campaigns' if campaign_pack.CAPABILITY in (latest or mod['versions'][-1])['capabilities'] else
                             'fighters' if 'fighters-v1' in (latest or mod['versions'][-1])['capabilities'] else
                             'clothing' if 'clothing-v1' in (latest or mod['versions'][-1])['capabilities'] else
                             'language' if 'language-v1' in (latest or mod['versions'][-1])['capabilities'] else 'textures',
                    installed=installed.get('version', ''), latest=latest['version'] if latest else '',
                    bytes=latest['archive']['size'] if latest else 0,
                    channel=latest['channel'] if latest else '', compatible=int(bool(latest) and not stale),
                    revoked=int(revoked), update=int(bool(latest) and bool(installed) and
                        semver(latest['version']) > semver(installed['version'])),
                    load_after=','.join(latest['load_after']) if latest else '', page=page))
        except (ValueError, OSError, ImportError) as error:
            info = str(error)
        lines = ['[manager]', 'message=' + self.message, 'catalogue=' + info]
        def section(name, values):
            lines.append('[' + name + ']')
            for key, value in values.items():
                lines.append(key + '=' + str(value).replace('\n', ' ').replace('\r', ' ')[:4000])
        for row in rows:
            section('catalogue.' + row['id'], row)
        for mod_id, receipt in state['installed'].items():
            contract.slug(mod_id)
            section('installed.' + mod_id, dict(id=mod_id, folder=receipt['folder'], name=receipt['name'],
                    version=receipt['version'], rollback=int(bool(receipt.get('previous'))),
                    category=receipt.get('category', 'language' if 'language-v1' in receipt['capabilities'] else 'textures'),
                    enabled=int(any(mod_id in state.get(group, []) for group in ('fighters', 'clothing', 'campaigns'))),
                    fighters=receipt.get('fighter_count', receipt.get('clothing_count', 0))))
        atomic_bytes(self.root / 'view.ini', ('\n'.join(lines) + '\n').encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('status', 'refresh', 'check-updates', 'install', 'remove', 'rollback', 'recover', 'install-local', 'fighter-enable', 'fighter-disable', 'fighter-prepare', 'fighter-digest',
                                                'install-studio', 'convert-studio', 'preview-studio',
                                                'campaign-enable', 'campaign-disable', 'takeover-import',
                                                'clothing-enable', 'clothing-disable', 'clothing-prepare', 'clothing-digest'))
    parser.add_argument('--data-dir', type=Path, required=True)
    parser.add_argument('--runtime', default='0.0.0')
    parser.add_argument('--capability', action='append', default=['textures-v1'])
    parser.add_argument('--id')
    parser.add_argument('--version')
    parser.add_argument('--prerelease', action='store_true')
    parser.add_argument('--cancel-file')
    parser.add_argument('--archive', type=Path)
    parser.add_argument('--game-dir', type=Path)
    parser.add_argument('--studio-standalone', action='store_true')
    parser.add_argument('--studio-folder', type=Path)
    parser.add_argument('--zip-output-folder', type=Path)
    parser.add_argument('--studio-donor-fallback', action='store_true')
    parser.add_argument('--language-pack', type=Path)
    args = parser.parse_args()
    manager = None
    def failure(error):
        print(json.dumps(dict(event='error', message=str(error))), flush=True)
        return 1
    try:
        manager = Manager(args.data_dir, args.runtime, args.capability, cancel=args.cancel_file, prerelease=args.prerelease, game=args.game_dir)
        manager.language = args.language_pack
        if args.command == 'fighter-digest':
            # Changes no state: no lock, no compile, safe while the game or another mod command runs.
            # (Manager() creates the empty mod-manager folders in a new data folder, as for any command.)
            from fighter_manifest import DIGEST_SCHEMA, set_digest
            from fighter_packages import enabled
            digest, packs = set_digest(manager, enabled(manager.state()))
            print(json.dumps(dict(event='digest', schema=DIGEST_SCHEMA, digest=digest, packs=packs)), flush=True)
            return 0
        if args.command == 'clothing-digest':
            # The clothing-set-1 digest of the enabled packs; changes nothing (like fighter-digest).
            from clothing_pack import DIGEST_SCHEMA, set_digest
            state = manager.state()
            packs = manager.clothing_packs(state)
            print(json.dumps(dict(event='digest', schema=DIGEST_SCHEMA, digest=set_digest(packs) if packs else '',
                                  packs=[p.name for p in packs])), flush=True)
            return 0
        with file_lock(manager.root / 'writer.lock'):
            if args.command == 'check-updates':
                # The start-up check is only a notice. It never recovers an interrupted install (the launcher
                # offers that on Mods), and it ends silently: the launcher shows no message for it.
                if not (manager.root / 'journal.json').exists():
                    manager.check_updates()
                    manager.view()
                return 0
            try:
                if (manager.root / 'journal.json').exists():
                    with file_lock(manager.root / 'runtime.lock'):
                        manager.recover()
                if args.command == 'refresh':
                    manager.refresh_storefront(manager.refresh())
                    manager.cancelled()
                elif args.command == 'install':
                    manager.install(args.id, args.version, args.prerelease)
                elif args.command == 'remove':
                    manager.remove(args.id)
                elif args.command == 'rollback':
                    manager.rollback(args.id)
                elif args.command == 'install-local':
                    check(args.archive is not None, 'Choose a mod ZIP file')
                    manager.install_local(args.archive)
                elif args.command in ('install-studio', 'convert-studio', 'preview-studio'):
                    check(args.studio_folder is not None, 'Choose a FFNY-Studio fighter folder')
                    exporting = args.command == 'convert-studio'
                    check(not exporting or args.zip_output_folder is not None, 'Choose a ZIP output folder')
                    manager.import_studio(args.studio_folder, args.zip_output_folder if exporting else None,
                                          donor_fallback=args.studio_donor_fallback,
                                          standalone=args.studio_standalone, preview=args.command == 'preview-studio')
                elif args.command == 'takeover-import':
                    check(args.archive is not None, 'Choose your Takeover ISO')
                    manager.import_takeover(args.archive)
                elif args.command in ('campaign-enable', 'campaign-disable'):
                    manager.activate_campaign(args.id, args.command == 'campaign-enable')
                elif args.command in ('fighter-enable', 'fighter-disable'):
                    manager.activate_fighter(args.id, args.command == 'fighter-enable')
                elif args.command == 'fighter-prepare':
                    manager.prepare_fighters()
                elif args.command in ('clothing-enable', 'clothing-disable'):
                    manager.activate_clothing(args.id, args.command == 'clothing-enable')
                elif args.command == 'clothing-prepare':
                    manager.clothing_changed = True
                if manager.fighters_changed:
                    manager.refresh_fighters()
                if manager.clothing_changed:
                    manager.refresh_clothing()
                manager.view()
            except (ValueError, OSError, ImportError, KeyError, TypeError, configparser.Error, zipfile.BadZipFile) as error:
                manager.progress(str(error))
                manager.view()
                return failure(error)
        print(json.dumps(dict(event='complete', message=manager.message)), flush=True)
        return 0
    except (ValueError, OSError, ImportError, KeyError, TypeError, configparser.Error, zipfile.BadZipFile) as error:
        # A failed writer lock must not overwrite the active writer's progress/view.
        return failure(error)


if __name__ == '__main__':
    sys.exit(main())
