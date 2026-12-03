"""Verified, zero-skipping save copies. No image contents are assumed disposable."""
import ctypes
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import sys

BLOCK = 1024 * 1024
ZERO = bytes(BLOCK)
# The game's process name on macOS and Linux (CMake target defjam_recomp).
GAME_PROCESS = 'defjam_recomp'
UNAVAILABLE = 'Disk optimization is not available on this operating system yet. No image data was changed.'


def apply_supported():
    """Where apply has a qualified native backend and writer exclusion: Windows (share modes),
    macOS and Linux (save.lock held by every 1.3.0+ game, a running-game check for older ones, and
    F_PUNCHHOLE or fallocate(PUNCH_HOLE | KEEP_SIZE)). Linux was qualified on ext4 on a Steam Deck."""
    return os.name == 'nt' or sys.platform == 'darwin' or sys.platform.startswith('linux')


def ordinary(path):
    path = Path(path)
    if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
        raise ValueError('Save backup cannot follow a link: ' + str(path))
    return path


def sparse_output(stream):
    """POSIX holes need no flag. On unsupported Windows volumes write dense instead."""
    if os.name != 'nt':
        return True
    import msvcrt
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.DeviceIoControl.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p,
                                     ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong,
                                     ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p]
    kernel.DeviceIoControl.restype = ctypes.c_int
    returned = ctypes.c_ulong()
    return bool(kernel.DeviceIoControl(msvcrt.get_osfhandle(stream.fileno()), 0x900C4,
                                      None, 0, None, 0, ctypes.byref(returned), None))


def sha256(path):
    with ordinary(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def set_length(stream, length, sparse):
    # Python's Windows truncate uses the CRT, which can zero-fill an extension
    # even after FSCTL_SET_SPARSE. SetEndOfFile preserves the skipped ranges.
    stream.flush()
    if os.name == 'nt' and sparse:
        import msvcrt
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.SetFilePointerEx.argtypes = [ctypes.c_void_p, ctypes.c_longlong,
                                          ctypes.POINTER(ctypes.c_longlong), ctypes.c_ulong]
        kernel.SetFilePointerEx.restype = ctypes.c_int
        kernel.SetEndOfFile.argtypes = [ctypes.c_void_p]
        kernel.SetEndOfFile.restype = ctypes.c_int
        handle = msvcrt.get_osfhandle(stream.fileno())
        if not kernel.SetFilePointerEx(handle, length, None, 0) or not kernel.SetEndOfFile(handle):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        stream.truncate(length)


def sparse_copy(source, destination):
    """Exclusive destination; preserve logical length, all bytes and basic metadata.

    Returns whether holes were requested (allocation is filesystem-dependent).
    Callers must verify before deleting or replacing any source.
    """
    source, destination = ordinary(source), ordinary(destination)
    if not stat.S_ISREG(source.stat().st_mode):
        raise ValueError('Save backup requires a regular file: ' + str(source))
    with source.open('rb') as original, destination.open('xb') as copy:
        sparse = sparse_output(copy)
        length = 0
        while block := original.read(BLOCK):
            if sparse and block == ZERO[:len(block)]:
                copy.seek(len(block), os.SEEK_CUR)
            else:
                copy.write(block)
            length += len(block)
        set_length(copy, length, sparse)  # trailing holes and entirely zero images too
        copy.flush()
        os.fsync(copy.fileno())
    shutil.copystat(source, destination, follow_symlinks=False)
    return sparse


def entries(data):
    """Inventory only durable backup roots, including all raw images/caches in save/."""
    data = ordinary(data)
    result = {}

    def visit(path):
        ordinary(path)
        info = path.stat()
        name = path.relative_to(data).as_posix()
        if stat.S_ISDIR(info.st_mode):
            result[name] = None
            for child in sorted(path.iterdir()):
                visit(child)
        elif stat.S_ISREG(info.st_mode):
            result[name] = info.st_size
        else:
            raise ValueError('Unsupported save entry: ' + str(path))

    for name in ('save', 'fighter-state', 'settings.ini'):
        path = data / name
        ordinary(path)  # includes dangling links, which exists() would miss
        if path.exists():
            visit(path)
    return result


def backup(data, destination, report=print, forbidden=()):
    """Caller holds setup/data/play locks. Never merge with an existing backup."""
    data = ordinary(Path(data)).resolve()
    destination = Path(destination).resolve()
    for root in (data, *(Path(p).resolve() for p in forbidden)):
        if destination == root or root in destination.parents or destination in root.parents:
            raise ValueError('Save backup must be outside the install and data folders')
    before = entries(data)
    destination.mkdir(parents=True, exist_ok=False)
    hashes = {}
    try:
        for name, length in before.items():
            target = destination / name
            if length is None:
                target.mkdir()
            else:
                report('Backing up ' + name)
                holes = sparse_copy(data / name, target)
                if not holes:
                    report('Sparse files unavailable here; using an ordinary verified copy')
                hashes[name] = sha256(target)
                if target.stat().st_size != length or sha256(data / name) != hashes[name]:
                    raise ValueError('Save backup verification failed: ' + name)
        if entries(data) != before:
            raise ValueError('Saves changed while making the backup; original data kept')
        # Recheck every source at the end, including those copied before another large image.
        for name, digest in hashes.items():
            if sha256(data / name) != digest or sha256(destination / name) != digest:
                raise ValueError('Save backup changed during verification: ' + name)
        manifest = destination / 'backup.json.pending'
        with manifest.open('x', encoding='utf-8') as stream:
            json.dump(dict(schema=1, files=hashes, directories=[n for n, size in before.items() if size is None]), stream, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        if os.name != 'nt':
            for directory in [destination / n for n, size in before.items() if size is None] + [destination]:
                fd = os.open(directory, os.O_RDONLY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
        os.replace(manifest, destination / 'backup.json')
        if os.name != 'nt':
            fd = os.open(destination, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        report('Verified save backup: ' + str(destination))
        return destination
    except BaseException:
        # A partial backup is evidence, not permission to uninstall. Keep it and all sources.
        report('Backup incomplete; game builds and original data were kept. Partial copy: ' + str(destination))
        raise


def allocated_bytes(path):
    """Allocated storage, rather than a sparse image's logical length."""
    if os.name != 'nt':
        return Path(path).stat().st_blocks * 512
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.GetCompressedFileSizeW.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_ulong)]
    kernel.GetCompressedFileSizeW.restype = ctypes.c_ulong
    high = ctypes.c_ulong()
    ctypes.set_last_error(0)
    low = kernel.GetCompressedFileSizeW(str(path), ctypes.byref(high))
    if low == 0xffffffff and ctypes.get_last_error():
        raise ctypes.WinError(ctypes.get_last_error())
    return low + (high.value << 32)


def save_lock_path(save):
    """<data>/save.lock: what src/hooks/save_root_lock.c holds shared while a game runs."""
    save = Path(save)
    return save.parent / (save.name + '.lock')


def running_games():
    """Process IDs of every running game build, whichever install or folder started it, including
    games older than 1.3.0, which never take save.lock. Conservative by design: any running game
    blocks disk optimization."""
    found = []
    if sys.platform == 'darwin':
        libproc = ctypes.CDLL('/usr/lib/libproc.dylib', use_errno=True)
        libproc.proc_listallpids.argtypes = [ctypes.c_void_p, ctypes.c_int]
        libproc.proc_listallpids.restype = ctypes.c_int
        libproc.proc_pidpath.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        libproc.proc_pidpath.restype = ctypes.c_int
        count = libproc.proc_listallpids(None, 0)
        if count <= 0:
            raise OSError(ctypes.get_errno(), 'Could not list running processes')
        pids = (ctypes.c_int * (count + 64))()
        count = libproc.proc_listallpids(pids, ctypes.sizeof(pids))
        if count <= 0:
            raise OSError(ctypes.get_errno(), 'Could not list running processes')
        path = ctypes.create_string_buffer(4096)
        for pid in pids[:count]:
            if pid > 0 and pid != os.getpid() and libproc.proc_pidpath(pid, path, len(path)) > 0:
                if os.path.basename(os.fsdecode(path.value)) == GAME_PROCESS:
                    found.append(pid)
    elif sys.platform.startswith('linux'):
        for entry in Path('/proc').iterdir():
            if not entry.name.isdigit() or int(entry.name) == os.getpid():
                continue
            try:
                name = os.path.basename(os.readlink(entry / 'exe'))
            except OSError:
                try:
                    name = (entry / 'comm').read_text().strip()
                except OSError:
                    continue
            if name in (GAME_PROCESS, GAME_PROCESS + ' (deleted)'):
                found.append(int(entry.name))
    return found


_held = {}


@contextlib.contextmanager
def writers_excluded(save):
    """POSIX writer exclusion for one save folder, for as long as the block runs.

    save.lock exclusively and without waiting: fails while any 1.3.0+ game using these saves runs
    (from any install), and a game started meanwhile waits before it opens an image. Older games
    hold no lock, so any running game process also refuses. Re-entrant per lock file, so the engine
    can hold it across all images while compact_image also asks for it. Windows: the image handle
    itself excludes writers (exclusive_image)."""
    if os.name == 'nt':
        yield
        return
    import fcntl
    save = ordinary(Path(save))
    lock = ordinary(save_lock_path(save))
    key = str(lock.resolve())
    if key in _held:
        _held[key] += 1
        try:
            yield
        finally:
            _held[key] -= 1
        return
    fd = os.open(lock, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW, 0o644)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as ex:
            raise ValueError('Close the game before optimizing disk usage: a game is using these saves. '
                             'No image data was changed.') from ex
        games = running_games()
        if games:
            raise ValueError('Close the game before optimizing disk usage (running: %s). No image data was changed.'
                             % ', '.join('process %d' % pid for pid in games))
        _held[key] = 1
        try:
            yield
        finally:
            del _held[key]
    finally:
        os.close(fd)


@contextlib.contextmanager
def exclusive_image(path):
    """OS-enforced writer/deletion exclusion also covers other installs/older games."""
    if os.name != 'nt':
        if not apply_supported():
            raise ValueError(UNAVAILABLE)
        path = ordinary(Path(path))
        with writers_excluded(path.parent):
            descriptor = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC)
            with os.fdopen(descriptor, 'r+b') as stream:
                yield stream
        return
    import msvcrt
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_void_p,
                                  ctypes.c_ulong, ctypes.c_ulong, ctypes.c_void_p]
    kernel.CreateFileW.restype = ctypes.c_void_p
    # READ|WRITE access, READ sharing only. Existing writers make this fail, and
    # new writers/deleters remain denied until our handle closes.
    handle = kernel.CreateFileW(str(path), 0xC0000000, 1, None, 3, 0x80000000, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        descriptor = msvcrt.open_osfhandle(handle, os.O_RDWR | os.O_BINARY)
    except BaseException:
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel.CloseHandle(handle)
        raise
    with os.fdopen(descriptor, 'r+b') as stream:
        yield stream


def zero_range(stream, start, end):
    """Deallocate only a range already proved zero while writers are excluded.

    FSCTL_SET_ZERO_DATA never changes logical size; holes read as the same zeros.
    https://learn.microsoft.com/windows/win32/api/winioctl/ni-winioctl-fsctl_set_zero_data
    macOS F_PUNCHHOLE and Linux fallocate(PUNCH_HOLE | KEEP_SIZE) keep the size too, but take whole
    filesystem blocks only: a partial block at either edge is kept allocated, never zeroed.
    """
    if os.name != 'nt':
        stream.flush()
        fd = stream.fileno()
        unit = os.fstatvfs(fd).f_frsize or os.fstatvfs(fd).f_bsize or 4096
        first, last = -(-start // unit) * unit, end // unit * unit
        if last <= first:
            return
        if sys.platform == 'darwin':
            import fcntl
            # fpunchhole_t from <sys/fcntl.h>: fp_flags, reserved (both 0), fp_offset, fp_length.
            fcntl.fcntl(fd, 99, struct.pack('=IIqq', 0, 0, first, last - first))  # F_PUNCHHOLE
        else:
            libc = ctypes.CDLL(None, use_errno=True)
            libc.fallocate.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int64, ctypes.c_int64]
            libc.fallocate.restype = ctypes.c_int
            if libc.fallocate(fd, 0x01 | 0x02, first, last - first) != 0:  # KEEP_SIZE | PUNCH_HOLE
                error = ctypes.get_errno()
                raise OSError(error, os.strerror(error))
        return
    import msvcrt
    class Range(ctypes.Structure):
        _fields_ = [('start', ctypes.c_longlong), ('end', ctypes.c_longlong)]
    region = Range(start, end)
    returned = ctypes.c_ulong()
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.DeviceIoControl.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p,
                                     ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong,
                                     ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p]
    kernel.DeviceIoControl.restype = ctypes.c_int
    if not kernel.DeviceIoControl(msvcrt.get_osfhandle(stream.fileno()), 0x980C8,
                                  ctypes.byref(region), ctypes.sizeof(region), None, 0,
                                  ctypes.byref(returned), None):
        raise ctypes.WinError(ctypes.get_last_error())


def restore_times(stream, before):
    """Use our owned handle; do not reopen a path while writes are excluded."""
    if os.name != 'nt':
        os.utime(stream.fileno(), ns=(before.st_atime_ns, before.st_mtime_ns))
        return
    import msvcrt
    class FileTime(ctypes.Structure):
        _fields_ = [('low', ctypes.c_ulong), ('high', ctypes.c_ulong)]
    def encoded(ns):
        ticks = ns // 100 + 116444736000000000
        return FileTime(ticks & 0xffffffff, ticks >> 32)
    access, modified = encoded(before.st_atime_ns), encoded(before.st_mtime_ns)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.SetFileTime.argtypes = [ctypes.c_void_p, ctypes.POINTER(FileTime),
                                   ctypes.POINTER(FileTime), ctypes.POINTER(FileTime)]
    kernel.SetFileTime.restype = ctypes.c_int
    if not kernel.SetFileTime(msvcrt.get_osfhandle(stream.fileno()), None,
                              ctypes.byref(access), ctypes.byref(modified)):
        raise ctypes.WinError(ctypes.get_last_error())


def compact_image(path, report=print, cancelled=None):
    """Preverified zero ranges only; no rename, truncation or discarded image bytes.

    Caller holds setup/data/play locks. The image handle (Windows) or save.lock plus the
    running-game check (POSIX, writers_excluded) excludes every writer, including games using
    another installation. In-place zero-range deallocation
    preserves the inode, ACLs, alternate streams and hardlinks; a crash leaves a
    partially compacted but byte-identical file. Full hashes also verify the result.
    """
    path = ordinary(Path(path))
    if path.stat().st_nlink > 1:
        raise ValueError('Image has multiple hard links; original kept: ' + path.name)
    with exclusive_image(path) as stream:
        if cancelled:
            cancelled()
        before = os.fstat(stream.fileno())
        if before.st_nlink > 1:
            raise ValueError('Image has multiple hard links; original kept: ' + path.name)
        allocated = allocated_bytes(path)
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        stream.seek(0)
        # Discover and verify every range before mutation. Mixed blocks are kept.
        ranges = []
        offset, start = 0, None
        while block := stream.read(BLOCK):
            if cancelled:
                cancelled()
            if block == ZERO[:len(block)]:
                if start is None:
                    start = offset
            elif start is not None:
                ranges.append((start, offset))
                start = None
            offset += len(block)
        if start is not None:
            ranges.append((start, offset))
        if not ranges or not allocated:
            report(path.name + ': no allocated zero range to compact')
            return dict(image=path.name, logical=before.st_size, before=allocated, after=allocated, changed=False)
        if not sparse_output(stream):
            raise ValueError('This volume cannot create sparse images; bytes unchanged')
        try:
            for number, (first, end) in enumerate(ranges):
                if cancelled:
                    cancelled()
                try:
                    zero_range(stream, first, end)
                except OSError as ex:
                    import errno
                    # HFS+ and FAT answer F_PUNCHHOLE with ENOTTY (measured on macOS 26).
                    if number == 0 and ex.errno in (errno.ENOTSUP, errno.EOPNOTSUPP, errno.EINVAL, errno.ENOTTY):
                        raise ValueError('This volume cannot deallocate unused space in save images; '
                                         'bytes unchanged') from ex
                    raise
            os.fsync(stream.fileno())
            stream.seek(0)
            if (os.fstat(stream.fileno()).st_size != before.st_size
                    or hashlib.file_digest(stream, 'sha256').hexdigest() != digest):
                raise ValueError('Compaction byte verification failed: ' + path.name)
        finally:
            # Updating allocation may change timestamps. Restore access/write time;
            # the OS handle remains held so no writer can race this operation.
            restore_times(stream, before)
            os.fsync(stream.fileno())
        after = allocated_bytes(path)
    report(path.name + ': freed ' + str(max(0, allocated - after)) + ' bytes; all bytes verified')
    return dict(image=path.name, logical=before.st_size, before=allocated, after=after, changed=after < allocated)
