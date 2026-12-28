"""Runtime-owned four-participant binding window, never a package format.

Logical fighters retain historical identities. Only four indexed native rows
are resident; typed, unindexed records supply their values at match setup.
FWR1/2/3 contain offsets into the separately hash-verified generated SODB, not
guest pointers, instructions, or author-selected native IDs.
FWR2 uses the last row word for retail selection+1; zero remains independent.
FWR3 also permits a same-pack independent logical parent, checked before use.
FWR4 adds one packed raw combat stat word per logical fighter. Bank rows stay
unchanged. A zero word retains the existing retail or CAF stat path.
FWR5 adds an optional CAF motion core and four one-based Blazin input IDs.
"""
import struct

from fighter_keys import BANK_FIRST
from fighter_registry import BATTLE_STATS, components

from fighter_bindings import MAX_RANK, native_rows
from fighter_sod import Database, name_hash

BANKS = 4
FIRST_SELECTION = BANK_FIRST  # the four native bank rows (fighter_keys)
MAX_FIGHTERS = 16380
MAX_FILE = 24 + BANKS * 24 + MAX_FIGHTERS * 36


def bank_key(index):
    if type(index) is not int or not 0 <= index < BANKS:
        raise ValueError('Invalid fighter bank')
    return f'runtime-bank/slot-{index}'


def build_window(data, native, additions, ledger):
    db = Database(data)
    rows = native_rows(db)
    table = next(iter(rows.values()))['handle'] >> 24
    banks = []
    for index in range(BANKS):
        key = bank_key(index)
        binding = native['bindings'][key]
        row = rows[binding['native_name']]
        banks.append({'native_handle': row['handle'], 'private_handle': table << 24 | (MAX_RANK - BANKS + 1 + index),
                      'symbol_hash': name_hash(row['name']), 'selection_key': FIRST_SELECTION + index,
                      'record_offset': row['record_offset'], 'core_id': row['native_binding']['core_id']})
    fighters = []
    for addition in additions:
        key = addition['key']
        binding, identity = native['bindings'][key], ledger['fighters'][key]
        fighters.append({'stable_handle': identity['handle'], 'selection_key': identity['selection'],
                         'symbol_hash': name_hash(addition['native_name']), 'record_offset': binding['record_offset'],
                         'core_id': binding['inherited_core_id'], 'reserved': 0})
    return {'banks': banks, 'fighters': sorted(fighters, key=lambda row: row['selection_key']),
            'table': table, 'sod_size': len(data)}


def encode_window(window):
    banks, fighters = window['banks'], window['fighters']
    if len(banks) != BANKS or not 0 < len(fighters) <= MAX_FIGHTERS:
        raise ValueError('Invalid fighter window population')
    if any(type(row['reserved']) is not int or not (0<=row['reserved']<=99 or 101<=row['reserved']<=0x7fffffff) for row in fighters):
        raise ValueError('Invalid retail outfit canonical selection')
    version=3 if any(row['reserved']>99 for row in fighters) else 2 if any(row['reserved'] for row in fighters) else 1
    if any('battle_stats' in row for row in fighters):
        version = 4
    if any('combat' in row for row in fighters):
        version = 5
    by_selection={row['selection_key']:row for row in fighters}
    children={}
    for row in fighters:
        if row['reserved']>99:
            parent=by_selection.get(row['reserved']-1)
            if parent is None or parent is row or parent['reserved'] or parent['core_id'] != row['core_id'] or parent.get('combat') != row.get('combat'):
                raise ValueError('Invalid standalone outfit parent')
            children[row['reserved']]=children.get(row['reserved'],0)+1
            if children[row['reserved']]>2:
                raise ValueError('Standalone fighters support at most three outfits')
    output = bytearray(f'FWR{version}'.encode('ascii') + struct.pack('<5I', version, len(fighters), BANKS, window['table'], window['sod_size']))
    for rows, fields in ((banks, ('native_handle', 'private_handle', 'symbol_hash', 'selection_key', 'record_offset', 'core_id')),
                         (fighters, ('stable_handle', 'selection_key', 'symbol_hash', 'record_offset', 'core_id', 'reserved'))):
        for row in rows:
            values = [row[field] for field in fields]
            if any(type(value) is not int or not 0 <= value <= 0xffffffff for value in values):
                raise ValueError('Invalid fighter window word')
            output += struct.pack('<6I', *values)
            if version >= 4 and rows is fighters:
                stats = row.get('battle_stats')
                packed = sum(stats[key] << (4 * i) for i, key in enumerate(BATTLE_STATS)) if stats else 0
                output += struct.pack('<I', packed)
                if version == 5:
                    archetype = choices = 0
                    if 'combat' in row:
                        from fighter_caf import combination
                        combat = row['combat']
                        components({'combat': combat})
                        if not 1 <= row['core_id'] <= 86 or 0 < row['reserved'] <= 99 or 'blazins' not in combat:
                            raise ValueError('Combat choices require a retail motion donor and four verified moves')
                        if 'styles' in combat:
                            archetype = combination(['BKSWM'.index(x) for x in combat['styles']])
                        choices = sum((move + 1) << (8 * i) for i, move in enumerate(combat['blazins']))
                    output += struct.pack('<II', archetype, choices)
    return bytes(output)
