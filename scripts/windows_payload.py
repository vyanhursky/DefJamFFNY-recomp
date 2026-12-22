"""Stage the qualified x64 Windows tools from checksum-pinned upstream archives.

No compiler runs here. The per-file manifest covers the pruned files, licenses
and CMake toolchain; setup copies them into the immutable version attempt.
"""
import importlib.util
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVES = (
    ('llvm-mingw.zip', 'https://github.com/mstorsjo/llvm-mingw/releases/download/20261117/llvm-mingw-20261117-ucrt-x86_64.zip',
     '4d002e330a0f703625aa5ccbc37e96f8f824413e163bfc7336774aabd2c3a412', 'llvm-mingw-20261117-ucrt-x86_64', 'llvm-mingw'),
    ('cmake.zip', 'https://github.com/Kitware/CMake/releases/download/v3.31.6/cmake-3.31.6-windows-x86_64.zip',
     'd163cd3ab4959b0a53fa8988f2ddbd2e6c501658201e6a154386bad9dbe4f836', 'cmake-3.31.6-windows-x86_64', 'cmake'),
    ('ninja.zip', 'https://github.com/ninja-build/ninja/releases/download/v1.11.1/ninja-win.zip',
     '524b344a1a9a55005eaf868d991e090ab8ce07fa109f1820d40e74642e289abc', '.', 'ninja'),
)
NINJA_NOTICE = ('https://raw.githubusercontent.com/ninja-build/ninja/v1.11.1/COPYING',
                'eb7e9ab9690124c5c9f42bdc81383d886a3dede26345b6ed15bbad7caf81f7ea')
CCACHE_BINARY_SHA = 'e3084bd3660319dd27d561edb95e33a926b11ca1617985ea50ed8a2ec24fe80e'
CCACHE_SOURCE_SHA = '0f07db5da857f9aec867069799f643c8c44f11318521bfcaeb5633159f57310b'


def contract():
    spec = importlib.util.spec_from_file_location('windows_payload_contract', ROOT / 'setup/windows_toolchain.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def stage_ccache(staging, cache, download, unpack, rules):
    version = rules.CCACHE_VERSION
    base = f'https://github.com/ccache/ccache/releases/download/v{version}'
    binary_name = f'ccache-{version}-windows-x86_64.zip'
    source_name = Path(rules.CCACHE_SOURCE).name
    provenance = []
    for name, sha in ((binary_name, CCACHE_BINARY_SHA), (source_name, CCACHE_SOURCE_SHA)):
        url = f'{base}/{name}'
        download(url, cache / name, sha)
        provenance.append({'url': url, 'sha256': sha})
    ccache = (staging / rules.CCACHE_EXE).parent
    ccache.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix='ccache-', dir=cache) as scratch:
        scratch = Path(scratch)
        unpack(cache / binary_name, scratch / 'binary')
        unpack(cache / source_name, scratch / 'source')
        for name in ('ccache.exe', 'LICENSE.md'):
            shutil.copyfile(scratch / 'binary' / Path(binary_name).stem / name, ccache / name)
        shutil.copyfile(scratch / 'source' / f'ccache-{version}' / 'GPL-3.0.txt', ccache / 'GPL-3.0.txt')
    shutil.copyfile(cache / source_name, staging / rules.CCACHE_SOURCE)
    return provenance


def stage(staging, cache, download, unpack):
    rules = contract()
    cache.mkdir(parents=True, exist_ok=True)
    provenance = []
    for filename, url, sha, prefix, destination in ARCHIVES:
        archive = cache / filename
        download(url, archive, sha)
        provenance.append({'url': url, 'sha256': sha})
        with tempfile.TemporaryDirectory(prefix='windows-tools-', dir=cache) as scratch:
            unpack(archive, scratch)
            source = Path(scratch) / prefix
            for path in source.rglob('*'):
                if path.is_file():
                    relative = 'tools/' + destination + '/' + path.relative_to(source).as_posix()
                    if rules.allowed(relative):
                        target = staging / relative
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(path, target)
    notice = cache / 'ninja-COPYING'
    download(NINJA_NOTICE[0], notice, NINJA_NOTICE[1])
    shutil.copyfile(notice, staging / 'tools/ninja/COPYING')
    provenance.append({'url': NINJA_NOTICE[0], 'sha256': NINJA_NOTICE[1]})
    provenance.extend(stage_ccache(staging, cache, download, unpack, rules))
    for name in (*rules.REQUIRED, *rules.CCACHE_FILES):
        if not (staging / name).is_file():
            raise ValueError('Staged Windows toolchain is incomplete: ' + name)
    return provenance
