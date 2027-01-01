"""Read the original FFNY Map descriptions from the installed English locale."""
from functools import lru_cache
from pathlib import Path
import struct

from djtt_native_hub_data import field
from hd_assets import archive_entries, unpack_refpack


# Native FE ID -> localized description key from the corresponding djv2.sod
# venue record. A source ID or an arena resource stem is a different identity.
STOCK_KEYS = {
    0: 0x7C7C57F7, 1: 0xAD48AC49, 2: 0x604E6F88, 4: 0xC659F606,
    6: 0xFF9607A8, 7: 0xFA42E90A, 8: 0xE1319F4D, 9: 0x9437628C,
    10: 0x473D25CB, 11: 0x4C904469, 12: 0x998A812A, 13: 0x337EFAAC,
    14: 0x8079376D, 16: 0x51E36307, 17: 0xB29BCAE7, 18: 0x2E2BDC0E,
    19: 0x65A18E26, 21: 0x9EDD9FC8, 26: 0x85CC560B,
}

IMPORT_DESCRIPTIONS = {
    34: 'An industrial tire warehouse in Red Hook.',
    35: 'A Staten Island freight terminal on the waterfront.',
    36: 'A waterfront fight on the deck of a barge.',
    37: 'A closed-in Staten Island bunker.',
    38: 'A narrow brick alley with a stairwell at the far end.',
}


def locale_descriptions(raw):
    if len(raw) < 52 or raw[:4] != b'LOCH':
        raise ValueError('original venue locale header differs')
    section = struct.unpack_from('<I', raw, 16)[0]
    if (not 36 <= section <= len(raw) - 16 or (section - 36) % 8 or
            raw[20:24] != b'LOCT' or raw[section:section+4] != b'LOCL'):
        raise ValueError('original venue locale sections differ')
    size, _, count = struct.unpack_from('<III', raw, section+4)
    if not 16 + 4 * count <= size <= len(raw) - section:
        raise ValueError('original venue locale text extent differs')
    indices = dict(struct.iter_unpack('<II', raw[36:section]))
    descriptions = {}
    for pin, key in STOCK_KEYS.items():
        index = indices.get(key, count)
        if index >= count:
            raise ValueError(f'original venue description is missing for pin {pin}')
        offset = struct.unpack_from('<I', raw, section + 16 + index * 4)[0]
        if not 16 + 4 * count <= offset < size or offset % 2:
            raise ValueError(f'original venue description offset differs for pin {pin}')
        start = section + offset
        stop = next((end for end in range(start, min(section+size-1, start+514), 2)
                     if raw[end:end+2] == b'\0\0'), None)
        if stop is None or stop == start:
            raise ValueError(f'original venue description length differs for pin {pin}')
        text = raw[start:stop].decode('utf-16le').strip()
        field(text, 257)
        descriptions[pin] = text
    return descriptions


@lru_cache(maxsize=4)
def venue_descriptions(host):
    archive = (Path(host) / 'assets/misc.viv').read_bytes()
    locale = unpack_refpack(dict(archive_entries(archive))['cmusen.loc'])
    return {**locale_descriptions(locale), **IMPORT_DESCRIPTIONS}
