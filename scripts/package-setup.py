#!/usr/bin/env python3
"""Assemble a game-free Windows setup payload from reviewed source and pinned tools.

Requires a recursive checkout, an already built DefJamLauncher, and Python/pip
on the packaging machine only. --development permits a dirty feature checkout;
release workflows must omit it. ZIP/binaries remain ignored local build output.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PYTHON_VERSION = '3.13.5'
PACKAGES = ['pyxbe==1.0.4', 'capstone==5.0.9', 'Pillow==12.3.0', 'numpy==2.5.2', 'cryptography==50.0.2', 'cffi==2.0.0', 'pycparser==2.23',
            'pyelftools==0.33', 'unicorn==2.1.4', 'imageio-ffmpeg==0.8.2']
UNICORN_SOURCE = 'python/vendor-sources/unicorn-2.1.4.tar.gz'
UNICORN_NOTICE = 'python/vendor-sources/Unicorn-GPL-2.0.txt'
UNICORN_SOURCE_URL = ('https://files.pythonhosted.org/packages/b2/1b/'
                      'b4248aa8422e86de690cf8e85cf8feae4c33405a097d1ebe71570bdaa6f5/unicorn-2.1.4.tar.gz')
UNICORN_SOURCE_SHA256 = '00567a70e323f749b419cd86bee4f9115beab7ebba32194581c090cbb7c59cff'
UNICORN_NOTICE_SHA256 = '6f04ae8364d0079a192b14635f4b1da294ce18724c034c39a6a41d1b09df6100'
FFMPEG_DECODERS = {
    'windows-x64': (
        'python/Lib/site-packages/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v9.0.2.exe',
        '3256173f3f8bffd7df12227c68adf68025edb1832273a9530688a7bb1ed8edec',
    ),
    'linux-x64': (
        'python/lib/python3.13/site-packages/imageio_ffmpeg/binaries/ffmpeg-linux-x86_64-v9.0.2',
        '0d709a0bed1a43f24cd2c420878c63afea4580671b6949ad19ed124572f3bc3d',
    ),
    'macos-arm64': (
        'python/lib/python3.13/site-packages/imageio_ffmpeg/binaries/ffmpeg-macos-aarch64-v9.0',
        '591260c945d0eef150e3bf82b0ef988bd36a9cecc18ff05d6679617159f0a95e',
    ),
}
SAVE_IMPORT_SOURCES = ('scripts/save-import.py', 'scripts/save_import.py',
                       'scripts/xbox_save_format.py', 'scripts/ps2_save_format.py',
                       'scripts/ps2_save_containers.py', 'scripts/ps2_lzari.py')
MOD_SOURCES = ('setup/mods.py', 'setup/safe_fs.py', 'setup/mod_catalogue.py', 'setup/clothing_pack.py',
               'setup/campaign_pack.py', 'setup/takeover_source.py',
               'scripts/djtt_native_runtime_install.py', 'scripts/djtt_native_runtime.py',
               'config/mods/catalogue-keys.json')
HD_SOURCES = ('scripts/build-hd-pack.py', 'scripts/hd_assets.py',
              'scripts/hd_corpus.py', 'scripts/hd_corpus.html',
              'config/hd-runtime-aliases.json')


def git(root, *args):
    return subprocess.check_output(['git', '-c', 'safe.directory=' + str(root), *args], cwd=root, text=True).strip()


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def source_allowed(name, toolkit=False):
    """Conservative source inventory; binaries and generated data cannot sneak in."""
    path = PurePosixPath(name)
    if not toolkit and name.startswith('scripts/qualification/'):
        return False  # host-only private VM orchestration is not part of a client payload
    if not toolkit and path.parts[0] == 'branding':
        return True  # the approved icons and Steam artwork; check-source-tree.py pins every file (D98)
    if path.suffix.lower() in {'.xbe', '.iso', '.viv', '.mad', '.xsh', '.exe', '.dll', '.obj', '.pdb',
                              '.lib', '.a', '.so', '.pcm', '.wav', '.wma', '.png', '.gif', '.zip', '.7z', '.bmp', '.log'}:
        return False
    if any(p in {'game_files', 'gen', 'output', 'logs', 'build', 'game', 'assets', 'save', 'third_party'} for p in path.parts):
        return False
    if not toolkit and path.parts[0] in {'docs', 'tests', 'patches', '.github', '.agents', '.codex'}:
        return False
    if toolkit and path.parts[0] in {'tests', 'docs', 'examples', 'templates'}:
        # Runtime templates are required by the lifter.
        # Current toolkit includes its format smoke project unconditionally.
        return name.startswith(('templates/runtime/', 'tests/d3d8_smoke/'))
    return True


# The part of branding/ each platform's setup uses at install time: the Windows game build embeds the
# .ico, the POSIX game build the window icon, and the Linux setup also installs the 256 px icon, shows
# the 128 px one in its wizard and places the Steam artwork, as the Windows app does. The rest (masters, macOS icons, previews)
# is for the repository, and a payload that carried it would be megabytes larger.
BRANDING_FOR = {
    # The Windows app adds itself to Steam (setup/steam_shortcuts.py): the five images it places, not the
    # plain portrait, wide and logo, which the fan set replaces.
    'windows-x64': ('branding/icon/defjam.ico', 'branding/fan/steam/portrait.png', 'branding/fan/steam/wide.png',
                    'branding/fan/steam/logo.png', 'branding/steam/hero.png', 'branding/steam/icon.png'),
    'macos-arm64': ('branding/icon/window/window-128-macos.rgba',),
    'linux-x64': ('branding/icon/window/window-128.rgba', 'branding/icon/png/defjam-128.png',
                  'branding/icon/png/defjam-256.png', 'branding/steam/', 'branding/fan/steam/'),
}


def payload_wants(name, platform):
    """Whether `name` (a tracked path in the parent repository) belongs in `platform`'s payload."""
    if not name.startswith('branding/'):
        return True
    return any(name == want or (want.endswith('/') and name.startswith(want)) for want in BRANDING_FOR[platform])


def copy_sources(root, destination, toolkit=False, platform=None):
    for name in git(root, 'ls-files').splitlines():
        path = root / name
        if platform and not payload_wants(name, platform):
            continue
        if source_allowed(name, toolkit) and path.is_file() and not path.is_symlink():
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)


def download(url, destination, expected=None):
    destination = Path(destination)
    if not destination.is_file() or (expected and digest(destination) != expected):
        pending = destination.with_suffix('.download')
        urllib.request.urlretrieve(url, pending)
        if expected and digest(pending) != expected:
            raise ValueError('Download SHA256 mismatch: ' + url)
        pending.replace(destination)
    return digest(destination)


def stage_unicorn_source(staging, cache):
    # Unicorn's native core is GPLv2. Keep the upstream source distribution
    # alongside the pinned wheels on each platform.
    target = staging / UNICORN_SOURCE
    archive = cache / target.name
    sha = download(UNICORN_SOURCE_URL, archive, UNICORN_SOURCE_SHA256)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(archive, target)
    notice = staging / UNICORN_NOTICE
    with tarfile.open(archive) as source:
        with source.extractfile('unicorn-2.1.4/src/qemu/COPYING') as copying:
            notice.write_bytes(copying.read())
    if digest(notice) != UNICORN_NOTICE_SHA256:
        raise ValueError('Unicorn license notice checksum mismatch')
    return {'url': UNICORN_SOURCE_URL, 'sha256': sha}


def safe_unpack(archive, destination):
    """Reject path traversal and links in build dependency archives."""
    destination = Path(destination)
    if str(archive).endswith(('.zip', '.whl')):
        with zipfile.ZipFile(archive) as package:
            for item in package.infolist():
                path = PurePosixPath(item.filename)
                if path.is_absolute() or '..' in path.parts or '\\' in item.filename or ':' in item.filename:
                    raise ValueError('Unsafe ZIP entry')
                if (item.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError('ZIP symlink is unsupported')
            package.extractall(destination)
            for item in package.infolist():
                mode = (item.external_attr >> 16) & 0o777
                if mode and not item.is_dir():
                    (destination / item.filename).chmod(mode)
    else:
        with tarfile.open(archive) as package:
            package.extractall(destination, filter='data')


def stage_dependency_source(args, source, name, cmake, version_key, sha_key, url_pattern):
    """An upstream source archive, at the version and hash a CMake file pins, unpacked under
    source/setup-deps so the build populates FetchContent from it and needs no network."""
    text = cmake.read_text()
    dependency_version = re.search(r'set\(' + version_key + r' "([^"]+)"', text).group(1)
    dependency_sha = re.search(r'set\(' + sha_key + r' "([^"]+)"', text).group(1)
    archive = args.cache / (name + '-' + dependency_version + '.tar.gz')
    url = url_pattern.format(version=dependency_version)
    download(url, archive, dependency_sha)
    folder = source / 'setup-deps' / name
    safe_unpack(archive, folder)
    children = list(folder.iterdir())
    if len(children) != 1 or not children[0].is_dir():
        raise ValueError('Unexpected dependency archive layout')
    return {'url': url, 'sha256': dependency_sha, 'source_dir': str(children[0].relative_to(source))}


def stage_imgui_source(args, source):
    """Dear ImGui, which the launcher and overlay are drawn with (cmake/imgui.cmake pins it)."""
    return stage_dependency_source(
        args, source, 'imgui', ROOT / 'cmake/imgui.cmake', 'DEFJAM_IMGUI_VERSION', 'DEFJAM_IMGUI_SHA256',
        'https://github.com/ocornut/imgui/archive/refs/tags/v{version}.tar.gz')


def stage_macos(args, staging, source, toolkit):
    """Python, CMake, Ninja, the runtime libraries and the locally-made launcher app."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('macos_payload', ROOT / 'scripts/macos_payload.py')
    macos = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(macos)
    cache = args.cache / 'macos'
    cache.mkdir(parents=True, exist_ok=True)
    (staging / 'engine').mkdir()
    for name in ('engine.py', 'releases.py', 'transaction.py', 'save_storage.py'):
        shutil.copyfile(ROOT / 'setup' / name, staging / 'engine' / name)
    if not (args.launcher / 'Contents/MacOS/DefJamLauncher').is_file():
        raise ValueError('--launcher must be the built Def Jam Recompiled.app')
    shutil.copytree(args.launcher, staging / 'launcher' / args.launcher.name, symlinks=True)
    provenance = macos.stage_python(staging, cache)
    tool_provenance, tools = macos.stage_tools(staging, cache)
    provenance += tool_provenance
    prefix = args.runtime or (cache / 'runtime')
    if not (prefix / 'lib/libMoltenVK.dylib').is_file():
        provenance_runtime = macos.build_runtime_prefix(cache, prefix, tools)
        (prefix / 'provenance.json').write_text(json.dumps(provenance_runtime, indent=2), encoding='utf-8')
    provenance += json.loads((prefix / 'provenance.json').read_text(encoding='utf-8')) if (prefix / 'provenance.json').is_file() else []
    shutil.copytree(prefix, staging / 'deps', ignore=shutil.ignore_patterns('provenance.json', 'licenses'))
    shutil.copytree(prefix / 'licenses', staging / 'licenses')
    # The launcher and overlay are drawn with Dear ImGui, built from this source with the game.
    provenance.append(stage_imgui_source(args, source))
    for old in staging.rglob('.DS_Store'):
        old.unlink()
    return provenance


def stage_linux(args, staging, source, toolkit):
    """Python (with Tk), the wheels, the wizard, the engine and the launcher template; no binaries."""
    spec = importlib.util.spec_from_file_location('linux_payload', ROOT / 'scripts/linux_payload.py')
    linux = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(linux)
    cache = args.cache / 'linux'
    cache.mkdir(parents=True, exist_ok=True)
    provenance = linux.stage(staging, cache)
    # The launcher and overlay are drawn with Dear ImGui, built from this source with the game:
    # the build container has no network.
    provenance.append(stage_imgui_source(args, source))
    (staging / 'licenses').mkdir(exist_ok=True)
    notice = staging / 'python/lib' / next(p.name for p in (staging / 'python/lib').iterdir()
                                          if re.fullmatch(r'python3\.\d+', p.name)) / 'LICENSE.txt'
    if notice.is_file():
        shutil.copyfile(notice, staging / 'licenses/Python-PSF.txt')
    return provenance


def stage_windows(args, staging, source, toolkit):
    """Embedded Python, wheels, offline SDL3/ImGui source and the native launcher."""
    (staging / 'engine').mkdir()
    for name in ('engine.py', 'releases.py', 'transaction.py', 'save_storage.py', 'windows_toolchain.py', 'steam_shortcuts.py',
                 'install-prerequisites.ps1', 'shortcuts.ps1'):
        shutil.copyfile(ROOT / 'setup' / name, staging / 'engine' / name)
    shutil.copyfile(args.launcher, staging / 'DefJamLauncher.exe')
    provenance = []
    python_url = f'https://www.python.org/ftp/python/{PYTHON_VERSION}/python-{PYTHON_VERSION}-embed-amd64.zip'
    python_zip = args.cache / ('python-' + PYTHON_VERSION + '.zip')
    # Official runtime download has a checked-in digest in setup/dependencies.json.
    dependencies = json.loads((ROOT / 'setup/dependencies.json').read_text())
    sha = download(python_url, python_zip, dependencies['python_sha256'])
    safe_unpack(python_zip, staging / 'python')
    provenance.append({'url': python_url, 'sha256': sha})
    wheels = args.cache / 'wheels'
    wheels.mkdir(exist_ok=True)
    subprocess.run([sys.executable, '-m', 'pip', 'download', '--only-binary=:all:', '--no-deps',
                    '--platform', 'win_amd64', '--python-version', '313', '--implementation', 'cp', '--abi', 'cp313',
                    '--dest', str(wheels), *PACKAGES], check=True)
    for wheel_name, wheel_sha in dependencies['wheels'].items():
        wheel = wheels / wheel_name
        if not wheel.is_file() or digest(wheel) != wheel_sha:
            raise ValueError('Python dependency checksum mismatch: ' + wheel_name)
        safe_unpack(wheel, staging / 'python/Lib/site-packages')
        provenance.append({'package': wheel_name, 'sha256': wheel_sha})
    # ._pth isolation requires explicitly adding source roots used by -m tools.
    (staging / 'python/python313._pth').write_text(
        'python313.zip\n.\nLib/site-packages\n../source\n../source/scripts\n../source/tools/xboxrecomp\nimport site\n', encoding='utf-8')
    # Users never download SDL/ImGui at configure time. Keep source archive checksums.
    provenance.append(stage_dependency_source(
        args, source, 'sdl3', toolkit / 'cmake/xbox_sdl3.cmake', 'XBOX_SDL3_VERSION', 'XBOX_SDL3_SHA256',
        'https://github.com/libsdl-org/SDL/releases/download/release-{version}/SDL3-{version}.tar.gz'))
    provenance.append(stage_imgui_source(args, source))
    spec = importlib.util.spec_from_file_location('windows_payload', ROOT / 'scripts/windows_payload.py')
    windows = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(windows)
    provenance += windows.stage(staging, args.cache / 'windows-tools', download, safe_unpack)
    return provenance


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--platform', choices=['windows-x64', 'macos-arm64', 'linux-x64'],
                        default='windows-x64' if sys.platform == 'win32'
                        else 'macos-arm64' if sys.platform == 'darwin' else 'linux-x64')
    parser.add_argument('--launcher', type=Path,
                        help='built DefJamLauncher.exe (Windows) or Def Jam Recompiled.app (macOS); '
                             'Linux uses the script template in setup/linux')
    parser.add_argument('--runtime', type=Path, help='macOS: prebuilt runtime library prefix (see macos_payload.py)')
    parser.add_argument('--output', type=Path, default=ROOT / 'build/setup-payload.zip')
    parser.add_argument('--cache', type=Path, default=ROOT / 'build/setup-downloads')
    parser.add_argument('--development', action='store_true')
    args = parser.parse_args(argv)
    if args.platform != 'linux-x64' and not args.launcher:
        parser.error('--launcher is required for ' + args.platform)
    toolkit = ROOT / 'tools/xboxrecomp'
    commit, pin = git(ROOT, 'rev-parse', 'HEAD'), git(toolkit, 'rev-parse', 'HEAD')
    expected_pin = git(ROOT, 'ls-tree', 'HEAD', 'tools/xboxrecomp').split()[2]
    if (pin != expected_pin and not args.development) or git(toolkit, 'status', '--porcelain', '--untracked-files=no'):
        raise ValueError('Toolkit must match the clean release gitlink')
    if not args.development and git(ROOT, 'status', '--porcelain', '--untracked-files=no'):
        raise ValueError('Production setup must be built from a clean reviewed release checkout')
    version = re.search(r'project\(defjam_recomp VERSION ([\d.]+)', (ROOT / 'CMakeLists.txt').read_text()).group(1)
    args.cache.mkdir(parents=True, exist_ok=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='setup-payload-', dir=args.output.parent) as temporary:
        staging = Path(temporary)
        source = staging / 'source'
        source.mkdir()
        copy_sources(ROOT, source, platform=args.platform)
        copy_sources(toolkit, source / 'tools/xboxrecomp', True)
        for name in HD_SOURCES + MOD_SOURCES + SAVE_IMPORT_SOURCES:
            if not (source / name).is_file():
                raise ValueError('Required setup source is not tracked: ' + name)
        # Source archives contain no Git metadata and never receive the user's bytes.
        (source / 'src/recomp/gen').mkdir(parents=True, exist_ok=True)
        (source / 'src/recomp/gen/.gitkeep').touch()
        stage = {'macos-arm64': stage_macos, 'linux-x64': stage_linux}.get(args.platform, stage_windows)
        provenance = stage(args, staging, source, toolkit)
        provenance.append(stage_unicorn_source(staging, args.cache))
        (staging / 'dependencies.json').write_text(json.dumps(provenance, indent=2), encoding='utf-8')
        inventory = {p.relative_to(staging).as_posix(): digest(p) for p in sorted(staging.rglob('*')) if p.is_file()}
        decoder, decoder_sha = FFMPEG_DECODERS[args.platform]
        if inventory.get(decoder) != decoder_sha:
            raise ValueError('Pinned Takeover decoder missing or changed: ' + decoder)
        manifest = {'schema': 1, 'platform': args.platform, 'version': version,
                    'source_commit': commit, 'toolkit_commit': pin,
                    'development': args.development, 'updater': {'protocol': 1, 'data_schema': 1}, 'files': inventory}
        if args.platform == 'windows-x64':
            spec = importlib.util.spec_from_file_location('windows_contract', ROOT / 'setup/windows_toolchain.py')
            windows = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(windows)
            manifest['windows_toolchain'] = windows.descriptor(inventory)
            windows.validate(manifest)
        (staging / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        with zipfile.ZipFile(args.output, 'w', zipfile.ZIP_DEFLATED) as package:
            for p in sorted(staging.rglob('*')):
                if p.is_file():
                    package.write(p, p.relative_to(staging).as_posix())
        print(f'{args.output}: {len(inventory)} inventoried files, {args.output.stat().st_size} bytes')
    return 0


if __name__ == '__main__':
    sys.exit(main())
