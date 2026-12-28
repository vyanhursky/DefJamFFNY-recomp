#!/usr/bin/env python3
"""Read-only DJTT compatibility census; emits metadata, never donor payloads.

  python scripts/djtt_assets.py iso /path/to/djtt.iso --output /private/data/iso.json
  python scripts/djtt_assets.py compare --psp /path/to/PSP_GAME/USRDIR/assets \
      --xbox /path/to/extracted --output /private/data/comparison.json

PAKN/chunk layouts were established on ULUS10100 disc version 1.01. Counts
describe declarations and asset names, not active playable moves or characters.
The ISO reader supports ordinary single-extent ISO9660 files, not CSO/UDF.
"""
import argparse
from collections import Counter
import gzip
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import struct

from hd_assets import archive_entries, unpack_refpack

MAX_BLOB = 128 * 1024 * 1024


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inflate(data):
    if data[:2] != b'\x1f\x8b':
        return data
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
        result = stream.read(MAX_BLOB + 1)
    if len(result) > MAX_BLOB:
        raise ValueError('gzip output limit exceeded')
    return result


def pak_entries(data):
    """Return (name, absolute payload offset, payload size); reject bad extents."""
    if len(data) < 12 or data[:4] != b'PAKN':
        raise ValueError('not PAKN')
    count, table = struct.unpack_from('<II', data, 4)
    if count > 100000 or table != count * 64 or 12 + table > len(data):
        raise ValueError('invalid PAKN directory')
    seen = set()
    for i in range(count):
        record = data[12 + i * 64:76 + i * 64]
        raw = record[:56]
        if b'\0' not in raw:
            raise ValueError('unterminated PAKN name')
        name = raw.split(b'\0', 1)[0].decode('ascii').removeprefix('./')
        if not name or '\\' in name or PurePosixPath(name).is_absolute() or '..' in PurePosixPath(name).parts:
            raise ValueError('unsafe PAKN name')
        if name in seen:
            raise ValueError('duplicate PAKN name')
        seen.add(name)
        offset, size = struct.unpack_from('<II', record, 56)
        offset += 12 + table
        if offset + size > len(data):
            raise ValueError('PAKN member outside archive')
        yield name, offset, size


def pak_walk(data, name='', depth=0):
    if depth > 8:
        raise ValueError('PAKN nesting limit')
    data = inflate(data)
    if data[:4] == b'PAKN':
        for child, offset, size in pak_entries(data):
            yield from pak_walk(data[offset:offset + size], name + '::' + child, depth + 1)
    else:
        yield name, data


def chunks(data, header=8):
    """WAZA uses tag,size; PSP ANM uses type,size,version. Size excludes header."""
    if header not in (8, 12):
        raise ValueError('unsupported header size')
    offset = 0
    while offset < len(data):
        if offset + header > len(data):
            raise ValueError('truncated chunk header')
        size = struct.unpack_from('<I', data, offset + 4)[0]
        end = offset + header + size
        if end > len(data):
            raise ValueError('truncated chunk body')
        yield offset, data[offset:offset + 4], data[offset + header:end]
        offset = end


def iso_inventory(path):
    rows = []
    total = path.stat().st_size
    visited = set()
    with path.open('rb') as stream:
        def read(offset, size):
            if offset < 0 or size < 0 or offset + size > total:
                raise ValueError('ISO extent outside image')
            stream.seek(offset)
            data = stream.read(size)
            if len(data) != size:
                raise ValueError('truncated ISO')
            return data

        pvd = read(16 * 2048, 2048)
        if pvd[:7] != b'\x01CD001\x01' or struct.unpack_from('<H', pvd, 128)[0] != 2048:
            raise ValueError('expected ISO9660 PVD with 2048-byte sectors')

        def directory(record, parent='', depth=0):
            sector, length = struct.unpack_from('<I', record, 2)[0], struct.unpack_from('<I', record, 10)[0]
            if depth > 16 or sector in visited or length > MAX_BLOB:
                raise ValueError('invalid ISO directory graph')
            visited.add(sector)
            data = read(sector * 2048, length)
            pos = 0
            while pos < len(data):
                size = data[pos]
                if not size:
                    pos = (pos // 2048 + 1) * 2048
                    continue
                if size < 34 or pos + size > len(data):
                    raise ValueError('bad ISO directory record')
                rec = data[pos:pos + size]
                pos += size
                if rec[32] + 33 > len(rec) or rec[25] & 0x80:
                    raise ValueError('unsupported or truncated ISO record')
                raw = rec[33:33 + rec[32]]
                if raw in (b'\0', b'\1'):
                    continue
                name = raw.decode('ascii').split(';')[0]
                if name in ('', '.', '..') or '/' in name or '\\' in name:
                    raise ValueError('invalid ISO name')
                name = parent + '/' + name if parent else name
                if rec[25] & 2:
                    directory(rec, name, depth + 1)
                    continue
                extent, amount = struct.unpack_from('<I', rec, 2)[0] * 2048, struct.unpack_from('<I', rec, 10)[0]
                digest = hashlib.sha256()
                for at in range(0, amount, 1024 * 1024):
                    digest.update(read(extent + at, min(1024 * 1024, amount - at)))
                rows.append(dict(path=name, size=amount, sha256=digest.hexdigest(),
                                 magic=read(extent, min(16, amount)).hex()))
        directory(pvd[156:190])
        stream.seek(0)
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(iso_sha256=digest, iso_size=total, file_count=len(rows),
                file_bytes=sum(row['size'] for row in rows), files=rows)


def move_table(path):
    data = path.read_bytes()
    rows = []
    for offset, tag, payload in chunks(data):
        rows.append(dict(offset=offset, tag=tag.decode('ascii'), size=len(payload),
                         sha256=sha(payload)))
    return dict(size=len(data), sha256=sha(data), chunk_count=len(rows),
                tags=dict(Counter(row['tag'] for row in rows)), chunks=rows)


def compare(psp, xbox):
    pnames, xnames, banks = {}, set(), []
    for file in sorted((psp / 'motion').glob('*.gz')):
        for label, data in pak_walk(file.read_bytes(), file.name):
            if label.endswith('.fad'):
                name = label.split('::')[-1][:-4]
                pnames.setdefault(name, []).append(dict(source=label, size=len(data), sha256=sha(data)))
            if label.endswith('.anm'):
                parts = list(chunks(data, 12))
                banks.append(dict(source=label, chunks=len(parts), size=len(data),
                                  types=dict(Counter(struct.unpack_from('<I', body, 4)[0]
                                                     for _, _, body in parts if len(body) >= 8))))
    for file in sorted((xbox / 'motion').glob('*.viv')):
        for name, data in archive_entries(file.read_bytes()):
            if not name.endswith('.mnl'):
                continue
            if int.from_bytes(data[:2], 'big') & 0x3eff == 0x10fb:
                data = unpack_refpack(data)
            # The first eight bytes precede the dot-separated clip labels.
            for raw in data[8:].split(b'.'):
                raw = raw.rstrip(b'\0')
                if raw:
                    if not re.fullmatch(rb'[A-Za-z0-9_]+', raw):
                        raise ValueError('unrecognized Xbox MNL name encoding')
                    xnames.add(raw.decode('ascii'))
    allp = set(pnames)
    return dict(psp_fad_unique=len(allp), xbox_mnl_unique=len(xnames), shared=len(allp & xnames),
                psp_only=sorted(allp-xnames), xbox_only=sorted(xnames-allp),
                psp_names=pnames, animation_banks=banks,
                tables=dict(psp=move_table(psp/'main_all.dat'), xbox=move_table(xbox/'motion/main_all.dat')),
                limits=['Name equality is not animation equality or move compatibility.',
                        'PAKN and MNL counts are assets, not playable moves.',
                        'No animation decoder, converter, or game integration is supplied.'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    iso = sub.add_parser('iso'); iso.add_argument('image', type=Path)
    iso.add_argument('--output', required=True, type=Path)
    comp = sub.add_parser('compare')
    comp.add_argument('--psp', required=True, type=Path)
    comp.add_argument('--xbox', required=True, type=Path)
    comp.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    report = iso_inventory(args.image) if args.command == 'iso' else compare(args.psp, args.xbox)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({key: value for key, value in report.items() if isinstance(value, (int, str))}, indent=2))
    print('Metadata:', args.output)


if __name__ == '__main__':
    main()
