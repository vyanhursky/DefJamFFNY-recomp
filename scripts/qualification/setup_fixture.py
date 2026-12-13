"""Game-free XBE fixture for native setup qualification on Windows and macOS."""
import hashlib
import json
import shutil
import struct


def synthetic_xbe():
    content = bytearray(0x200 + 0xa4)
    content[:4] = b'XBEH'
    struct.pack_into('<I', content, 0x104, 0x10000)
    struct.pack_into('<I', content, 0x118, 0x10200)
    struct.pack_into('<I', content, 0x208, 0x45410049)
    struct.pack_into('<I', content, 0x2a0, 1)
    return bytes(content)


def stage_dump_check(base_source, source):
    xbe = synthetic_xbe()
    (source / 'config/dump-manifest.json').write_text(json.dumps({
        'title_id': '0x45410049', 'required_paths': ['default.xbe'], 'expected_file_count': 1,
        'expected_total_bytes_approx': len(xbe),
        'xbe': {'filename': 'default.xbe', 'size': len(xbe), 'sha256': hashlib.sha256(xbe).hexdigest()},
    }))
    shutil.copyfile(base_source / 'scripts/verify-dump.py', source / 'scripts/verify-dump.py')
    preflight = base_source / 'scripts/dump_preflight.py'
    if preflight.is_file():
        shutil.copyfile(preflight, source / 'scripts/dump_preflight.py')
