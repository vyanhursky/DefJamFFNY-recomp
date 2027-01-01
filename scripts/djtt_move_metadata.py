#!/usr/bin/env python3
"""Read PSP packed move metadata; fields are identified by runtime offset.

These schemas are checked against original PSP routines by djtt_move_probe.py.
Decoded fields are not automatically equivalent to Xbox fields or gameplay rules.
No donor bytes are emitted by the command-line report.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

from djtt_animation import private_output
from djtt_assets import chunks
from djtt_motion_tables import named_record, offset_records


class Bits:
    """Bounded MSB-first reader (the move codec differs from ANM codecs)."""
    def __init__(self, data):
        self.data, self.position = data, 0

    def read(self, width):
        if not 0 <= width <= 32 or self.position + width > len(self.data) * 8:
            raise ValueError('packed field outside record')
        value = 0
        for bit in range(self.position, self.position + width):
            value = value * 2 + ((self.data[bit // 8] >> (7 - bit % 8)) & 1)
        self.position += width
        return value


def waza_records(payload):
    """Two counted tables: record offsets, then auxiliary words, then records."""
    if len(payload) < 8:
        raise ValueError('short WAZA table')
    count = struct.unpack_from('<I', payload)[0]
    if not 0 < count <= 100000 or 8 + count * 4 > len(payload):
        raise ValueError('invalid WAZA count')
    auxiliary_count = struct.unpack_from('<I', payload, 4 + count * 4)[0]
    base = 8 + 4 * (count + auxiliary_count)
    if base >= len(payload):
        raise ValueError('invalid WAZA auxiliary count')
    offsets = list(struct.unpack_from('<' + 'I' * count, payload, 4))
    if offsets[0] or any(a >= b for a, b in zip(offsets, offsets[1:])) or offsets[-1] >= len(payload) - base:
        raise ValueError('invalid WAZA offsets')
    offsets.append(len(payload) - base)
    auxiliary = list(struct.unpack_from('<' + 'I' * auxiliary_count, payload, 8 + count * 4))
    return auxiliary, [(base + a, payload[base + a:base + b]) for a, b in zip(offsets, offsets[1:])]


def decode_waza(record, base=0):
    """Match PSP 0x213500's 0x44-byte result, including two local tail pointers."""
    bits, output = Bits(record), bytearray(68)

    def field(offset, width, fmt='B', scale=None):
        value = bits.read(width)
        if offset == 3 and value & 32:
            value -= 64
        if offset == 0x32 and value == 4095:
            value = -1
        if scale:
            value /= scale
        struct.pack_into('<' + fmt, output, offset, value)

    for offset, width, fmt in ((0,8,'H'), (2,6,'B'), (3,6,'b'), (4,7,'B'),
            (5,4,'B'), (6,3,'B'), (7,3,'B'), (8,5,'B'), (9,5,'B'),
            (10,5,'B'), (11,5,'B'), (12,4,'B')):
        field(offset, width, fmt)
    for offset in range(16, 36, 4):
        field(offset, 9, 'f', 10)
    for offset, width, fmt in ((36,4,'B'), (37,5,'B'), (38,3,'B'), (39,6,'B'),
            (40,32,'I'), (44,8,'H'), (46,10,'H'), (48,7,'H'),
            (50,12,'h'), (52,12,'H'), (54,12,'H')):
        field(offset, width, fmt)
    field(56, 9, 'f', 10)
    position = (bits.position + 7) // 8
    if position >= len(record):
        raise ValueError('missing WAZA tail length')
    end = position + record[position] + 1
    if end + 1 >= len(record) or record[end] != 0:
        raise ValueError('invalid WAZA terminated tail or remaining payload')
    # The second pointer is to the remaining opaque payload, not its first byte+1.
    struct.pack_into('<II', output, 60, base + position + 1, base + end + 1)
    return bytes(output), bits.position


def decode_mapp(record, duration=64, base=0):
    """Match PSP 0x213abc's 0xd4-byte result; preserve unnamed field offsets."""
    _, metadata = named_record(record)
    if len(metadata) < 4 or not 0 <= duration <= 0x7fffffff:
        raise ValueError('invalid MAPP metadata or duration')
    flags = struct.unpack_from('<I', metadata)[0]
    bits, output = Bits(metadata[4:]), bytearray(212)

    def word(offset, value):
        struct.pack_into('<I', output, offset, value & 0xffffffff)

    def frame():
        value = bits.read(11)
        return duration if value == 2047 else value

    word(0, flags)
    word(208, base + 1)
    for flag in range(16):
        count = 2 if flag < 6 else 1
        offset = 4 + 8 * flag if flag < 6 else 52 + 4 * (flag - 6)
        for item in range(count):
            word(offset + 4 * item, frame() if flags & (1 << flag) else 2047)
    word(92, bits.read(3) if flags & (1 << 22) else 0)
    for offset in (96, 100, 104):
        struct.pack_into('<f', output, offset, bits.read(8) / 100)
    if flags & (1 << 23):
        word(108, bits.read(3))
        word(112, bits.read(11))
    for flag in range(5):
        offset = 116 + flag * 12
        if flags & (1 << (16 + flag)):
            word(offset, frame())
            word(offset + 4, frame() or 2047)
            word(offset + 8, bits.read(5))
        else:
            for item in range(3):
                word(offset + item * 4, 2047)
    value = bits.read(5)
    word(176, value - 32 if value & 16 else value)
    for offset, width in ((180,7), (184,4), (188,2), (192,2)):
        word(offset, bits.read(width))
    if flags & (1 << 21):
        word(196, bits.read(12))
        word(200, bits.read(6))
    struct.pack_into('<H', output, 204, bits.read(16))
    trailing = metadata[4 + (bits.position + 7) // 8:]
    if trailing not in (b'', b'\0'):
        raise ValueError('unexpected MAPP trailing bytes')
    return bytes(output), bits.position


def tables(data):
    parts = list(chunks(data))
    if [tag for _, tag, _ in parts[:7]] != [b'WAZA', b'MAPP', b'SE  '] * 2 + [b'CAME']:
        raise ValueError('unexpected PSP main table order')
    groups = []
    for group in range(2):
        auxiliary, moves = waza_records(parts[group * 3][2])
        motions = offset_records(parts[group * 3 + 1][2])
        sounds = offset_records(parts[group * 3 + 2][2])
        if len(motions) != len(sounds):
            raise ValueError('MAPP/SE counts differ')
        groups.append(dict(auxiliary=auxiliary, moves=moves, motions=motions, sounds=sounds))
    profiles = []
    if (len(parts) - 7) % 2:
        raise ValueError('incomplete WPAR/WWAZ pair')
    for i in range(7, len(parts), 2):
        if parts[i][1] != b'WPAR' or parts[i+1][1] != b'WWAZ' or len(parts[i][2]) != 68 or len(parts[i+1][2]) != 1112:
            raise ValueError('unexpected PSP profile extent')
        profiles.append(parts[i+1][2])
    return parts, groups, profiles


def candidate_paths(data, first='N09011A', second='N09011B'):
    parts, groups, profiles = tables(data)
    names = [named_record(record)[0] for _, record in groups[0]['motions']]
    rows = []
    for profile, payload in enumerate(profiles):
        moves = struct.unpack_from('<150H', payload)
        motion_map = struct.unpack_from('<256h', payload, 600)
        for slot, packed in enumerate(moves):
            selector = payload[300 + slot]
            if selector == 255:
                continue
            indices = motion_map[selector:selector + 2]
            if any(index < 0 or index >= len(names) for index in indices):
                continue
            if [names[index] for index in indices] != [first, second]:
                continue
            move = packed & 0xfff
            if move >= len(groups[0]['moves']):
                raise ValueError('candidate references missing WAZA record')
            record_offset, record = groups[0]['moves'][move]
            decoded, _ = decode_waza(record)
            rows.append(dict(profile=profile,slot=slot,waza=move,packed_move=packed,
                primary_selector=selector,secondary_selector=payload[450+slot],
                mapp_ordinals=list(indices),names=[first,second],
                waza_file_offset=8+record_offset,
                waza_sha256=hashlib.sha256(record).hexdigest(),
                waza_fields={hex(o):struct.unpack_from('<H',decoded,o)[0] for o in (0,44,46,48,50,52,54)}))
    return rows


def report(data, first, second):
    _, groups, profiles = tables(data)
    counts = Counter()
    for group in groups:
        for _, record in group['moves']:
            decode_waza(record)
            counts['waza'] += 1
        for _, record in group['motions']:
            decode_mapp(record)
            counts['mapp'] += 1
    return dict(source_sha256=hashlib.sha256(data).hexdigest(),decoded_counts=dict(counts),
        profiles=len(profiles),candidate_paths=candidate_paths(data,first,second),
        limits=['Field offsets and selector paths are not full gameplay semantics.',
                'Profile ordinals are not yet mapped to character identities.',
                'No Xbox move installation or live PSP combat acceptance.'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path)
    parser.add_argument('--first',default='N09011A')
    parser.add_argument('--second',default='N09011B')
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    output = private_output(args.output)
    result = report(args.input.read_bytes(),args.first,args.second)
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({key:value for key,value in result.items() if key!='candidate_paths'},indent=2))
    print('candidate paths:',len(result['candidate_paths']))


if __name__ == '__main__':
    main()
