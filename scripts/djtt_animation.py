#!/usr/bin/env python3
"""Decode audited DJTT ANM schemes 8/9 into private, indexed channel tracks.

This is an offline format probe, not an Xbox importer. Tracks have no established
Xbox skeleton mapping. Output contains decoded game data: keep it outside source
control. See docs/research/djtt-animation-decoding.md for the evidence boundary.
"""
import argparse
import collections
import json
import math
from pathlib import Path
import struct

from djtt_assets import chunks, sha, pak_walk


def packed_bits(value):
    """DJTT's sign/4-exponent/11-mantissa format, preserving signed zero."""
    if not 0 <= value <= 0xffff:
        raise ValueError('packed value must be an unsigned 16-bit integer')
    sign = (value & 0x8000) << 16
    return sign if value & 0x7fff == 0 else sign | (0x38000000 + ((value & 0x7fff) << 12))


def unpack_scalar(value):
    return struct.unpack('<f', struct.pack('<I', packed_bits(value)))[0]


def channel(payload):
    if len(payload) < 20:
        raise ValueError('truncated animation header')
    version, scheme, count, flags, duration = struct.unpack_from('<IIIIf', payload)
    if version != 0x100 or scheme not in (8, 9):
        raise ValueError('only audited version 0x100, schemes 8/9 are supported')
    if not count or not math.isfinite(duration) or duration <= 0:
        raise ValueError('invalid animation count or duration')
    width, dimensions, trailer = (16, 4, 0) if scheme == 8 else (14, 3, 24)
    if len(payload) != 20 + count * width + trailer:
        raise ValueError('animation size does not match its scheme/count')
    affine = struct.unpack_from('<6f', payload, len(payload)-24) if trailer else None
    if affine and not all(math.isfinite(x) for x in affine):
        raise ValueError('non-finite translation transform')
    records = []
    for i in range(count):
        at = 20 + i * width
        time, previous = struct.unpack_from('<fI', payload, at)
        # Offsets address the 16-byte runtime records, even for 14-byte disk keys.
        if previous % 16 or previous // 16 >= count:
            raise ValueError('invalid previous-key offset')
        if not math.isfinite(time) or not 0 <= time <= duration:
            raise ValueError('invalid key time')
        packed = struct.unpack_from('<'+'H'*dimensions, payload, at+8)
        values = [unpack_scalar(x) for x in packed]
        if affine:
            values = [affine[k] + affine[k+3]*values[k] for k in range(3)]
        records.append(dict(time=time, previous=previous//16, values=values))
    # Each track is a closed predecessor cycle. Initial zero-time keys name its
    # index; follow backward then reverse to recover increasing key times.
    roots = [i for i, record in enumerate(records) if record['time'] == 0]
    if roots != list(range(len(roots))) or not roots:
        raise ValueError('expected a contiguous initial zero-time key block')
    used, tracks = set(), []
    for root in roots:
        backwards, local = [], {root}
        current = records[root]['previous']
        while current != root:
            if current in local or current in used:
                raise ValueError('overlapping or malformed predecessor cycles')
            local.add(current); backwards.append(current)
            current = records[current]['previous']
        order = [root] + list(reversed(backwards))
        times = [records[i]['time'] for i in order]
        if len(order) < 2 or any(a >= b for a, b in zip(times, times[1:])) or times[-1] != duration:
            raise ValueError('track must increase from zero to the animation duration')
        if local & used:
            raise ValueError('overlapping predecessor cycles')
        used.update(local)
        tracks.append([dict(index=i, **records[i]) for i in order])
    if len(used) != count:
        raise ValueError('unreachable animation keys')
    result = dict(scheme=scheme, flags=flags, duration=duration, key_count=count,
                  track_count=len(tracks), tracks=tracks)
    if affine:
        result['translation_bias'] = affine[:3]; result['translation_scale'] = affine[3:]
    else:
        norms = [math.sqrt(sum(x*x for x in r['values'])) for r in records]
        result['quaternion_norm_range'] = [min(norms), max(norms)]
    return result


def decode(data):
    result = []
    for offset, tag, payload in chunks(data, 12):
        if struct.unpack('<I', tag)[0] != 27:
            raise ValueError('unexpected ANM chunk ID')
        result.append(dict(offset=offset, **channel(payload)))
    if not result:
        raise ValueError('empty animation bank')
    return dict(sha256=sha(data), channels=result,
                limits=['Indexed local tracks only: no verified Xbox joint correspondence.',
                        'No animation interpolation, world pose, combat events or Xbox encoding.'])


def private_output(path):
    path = path.resolve()
    repo = Path(__file__).resolve().parents[1]
    if path == repo or repo in path.parents:
        raise ValueError('decoded donor data must stay outside the repository')
    return path


def census(motion):
    rows, failures = [], []
    for path in sorted(motion.glob('*.gz')):
        for label, data in pak_walk(path.read_bytes(), path.name):
            if not label.endswith('.anm'):
                continue
            try:
                result = decode(data)
            except ValueError as error:
                failures.append(dict(source=label,error=str(error)))
                continue
            channels = result['channels']
            rows.append(dict(source=label,sha256=result['sha256'],channels=len(channels),
                             keys=sum(c['key_count'] for c in channels),
                             track_counts=dict(collections.Counter(c['track_count'] for c in channels))))
    if not rows and not failures:
        raise ValueError('no motion ANM banks found')
    return dict(parsed_banks=len(rows),failed_banks=len(failures),
                channels=sum(r['channels'] for r in rows),keys=sum(r['keys'] for r in rows),
                failures=failures,banks=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('anm', type=Path, nargs='?')
    parser.add_argument('--motion', type=Path, help='instead validate all motion archives; emit metadata only')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if bool(args.anm) == bool(args.motion):
        parser.error('provide either an ANM file or --motion directory')
    output = private_output(args.output)
    result = census(args.motion) if args.motion else decode(args.anm.read_bytes())
    output.write_text(json.dumps(result, indent=2)+'\n')
    summary = ({k:v for k,v in result.items() if k != 'banks'} if args.motion else
               [{key: value for key, value in item.items() if key != 'tracks'}
                for item in result['channels']])
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
