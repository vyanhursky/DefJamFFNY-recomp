"""Import verified local inputs for the Takeover adapter, without running the title."""
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import tempfile

from safe_fs import ModError, ordinary_files, ordinary_path, selected_path


ISO_SIZE = 1576894464
ISO_SHA = '46b5ad696561da4007d80aca34e3df1d533fe7000ce5ada976368e891f2788a8'
INVENTORY_SHA = '4c6e181888bc902b6d05b1de932cea826fd674879f526ff31e49efda3340a5d5'
BOOT = 'PSP_GAME/SYSDIR/BOOT.BIN'
ASSETS = 'PSP_GAME/USRDIR/assets/'
VOICE = re.compile(r'PSP_GAME/USRDIR/eaj/music/flashsound(?:0[1-9]|1[0-2])\.ast')
SECTOR = 2048
BLOCK = 1024 * 1024


def wanted(name):
    if name == BOOT or VOICE.fullmatch(name):
        return True
    if not name.startswith(ASSETS):
        return False
    return name[len(ASSETS):].split('/')[0] in {
        'maestro', 'venue', 'common', 'AI', 'fighter.xml', 'venue.xml', 'main_all.dat',
    }


def _entries(stream, extent):
    """Single-extent ISO9660. Preserve the original case on all filesystems."""
    def read(offset, length):
        if offset + length > extent:
            raise ModError('Takeover ISO extent out of range')
        stream.seek(offset)
        raw = stream.read(length)
        if len(raw) != length:
            raise ModError('Incomplete Takeover ISO')
        return raw

    pvd = read(16 * SECTOR, SECTOR)
    if pvd[:7] != b'\x01CD001\x01' or struct.unpack_from('<H', pvd, 128)[0] != SECTOR:
        raise ModError('Expected a Takeover ISO with 2048-byte sectors')
    seen, directories = set(), set()

    def walk(record, parent, depth):
        start = struct.unpack_from('<I', record, 2)[0] * SECTOR
        size = struct.unpack_from('<I', record, 10)[0]
        if start in directories or depth > 16 or size > 4 * BLOCK or len(directories) >= 2048:
            raise ModError('Invalid Takeover directory')
        directories.add(start)
        data = read(start, size)
        pos = 0
        while pos < size:
            length = data[pos]
            if not length:
                pos = (pos // SECTOR + 1) * SECTOR
                continue
            row = data[pos:pos + length]
            pos += length
            if length < 34 or len(row) != length or row[25] & 128 or row[32] + 33 > length:
                raise ModError('Invalid Takeover directory entry')
            raw = row[33:33 + row[32]]
            if raw in (b'\0', b'\1'):
                continue
            component = raw.decode('ascii').split(';')[0]
            name = parent + component
            if (not re.fullmatch(r'[a-zA-Z0-9_-][a-zA-Z0-9._-]*', component)
                    or component.endswith('.') or name.lower() in seen or len(seen) >= 16384):
                raise ModError('Unexpected or duplicate Takeover path')
            seen.add(name.lower())
            if row[25] & 2:
                yield from walk(row, name + '/', depth + 1)
            elif wanted(name):
                offset = struct.unpack_from('<I', row, 2)[0] * SECTOR
                amount = struct.unpack_from('<I', row, 10)[0]
                if offset + amount > extent:
                    raise ModError('Takeover file outside ISO')
                yield name, offset, amount

    yield from walk(pvd[156:190], '', 0)


def _files(stream, root, cancel, progress):
    entries = sorted(_entries(stream, ISO_SIZE))
    total = sum(size for _, _, size in entries)
    if total > ISO_SIZE:
        raise ModError('Takeover source size exceeds ISO')
    done = 0
    files = []
    for name, offset, size in entries:
        cancel()
        path = root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        stream.seek(offset)
        digest = hashlib.sha256()
        with path.open('xb') as out:
            for pos in range(0, size, BLOCK):
                cancel()
                chunk = stream.read(min(size - pos, BLOCK))
                if len(chunk) != min(size - pos, BLOCK):
                    raise ModError('Takeover ISO changed during import')
                digest.update(chunk)
                out.write(chunk)
                done += len(chunk)
                if done // (8 * BLOCK) != (done - len(chunk)) // (8 * BLOCK):
                    progress('Preparing Takeover files', done, total)
        files.append(dict(path=name, size=size, sha256=digest.hexdigest()))
    return dict(iso_sha256=ISO_SHA, files=files)


def manifest_bytes(manifest):
    return (json.dumps(manifest, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')


def import_iso(source, parent, cancel, progress):
    """Publish a complete generation. A failed import leaves existing saves and inputs intact."""
    source = selected_path(source)
    if not source.is_file() or source.stat().st_size != ISO_SIZE:
        raise ModError('Choose the supported USA Takeover ISO')
    parent = ordinary_path(parent)
    parent.mkdir(parents=True, exist_ok=True)
    with source.open('rb') as stream:
        digest = hashlib.sha256()
        for offset in range(0, ISO_SIZE, BLOCK):
            cancel()
            digest.update(stream.read(min(ISO_SIZE - offset, BLOCK)))
            if offset % (32 * BLOCK) == 0:
                progress('Verifying Takeover ISO', offset, ISO_SIZE)
        if digest.hexdigest() != ISO_SHA:
            raise ModError('Takeover ISO differs from the supported USA release')
        with tempfile.TemporaryDirectory(prefix='import-', dir=parent) as temporary:
            stage = Path(temporary) / 'source'
            stage.mkdir()
            raw = manifest_bytes(_files(stream, stage, cancel, progress))
            if hashlib.sha256(raw).hexdigest() != INVENTORY_SHA:
                raise ModError('Takeover source inventory differs from the supported release')
            manifest = stage / 'iso.json'
            with manifest.open('xb') as out:
                out.write(raw)
                out.flush()
                os.fsync(out.fileno())
            cancel()
            destination = ordinary_path(parent / INVENTORY_SHA)
            if destination.exists():
                verify(destination, cancel)
            else:
                verify(stage, cancel)
                stage.rename(destination)
            return destination


def verify(root, cancel):
    root = ordinary_path(root)
    path = ordinary_path(root / 'iso.json')
    if not path.is_file() or path.stat().st_size > 2 * BLOCK:
        raise ModError('Missing Takeover source inventory')
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != INVENTORY_SHA:
        raise ModError('Takeover source inventory changed')
    expected = json.loads(raw)['files']
    actual = []
    for path, info in ordinary_files(root):
        cancel()
        name = path.relative_to(root).as_posix()
        if name != 'iso.json':
            with path.open('rb') as stream:
                actual.append(dict(path=name, size=info.st_size, sha256=hashlib.file_digest(stream, 'sha256').hexdigest()))
    if sorted(actual, key=lambda row: row['path']) != expected:
        raise ModError('Imported Takeover files changed')
