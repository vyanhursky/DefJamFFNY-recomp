"""Inspect a portable Workshop moveset without admitting it to the game."""
import base64
import binascii
from dataclasses import dataclass
import hashlib
import json
import re
import struct
import zlib

from fighter_animation import AnimationEnvelope, AnimationIndex
from fighter_archive import Archive
from fighter_assets import AssetError, unpack
from fighter_motion import MotionIndex
from fighter_motion_records import PackedRecord

_LIMIT = 4 * 1024**2
_FIELDS = set('schema section name pair moves parameters names base blocks size own data at to head links motions sha256 sources'.split())
_HASH = re.compile('[0-9a-f]{64}')


def require(condition, message):
    if not condition:
        raise AssetError(message)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), 'Duplicate field in portable moves')
    return result


def inflated(data, limit):
    require(type(data) is bytes and 0 < len(data) <= _LIMIT, 'Portable moves compressed data exceeds budget')
    decoder = zlib.decompressobj()
    try:
        result = decoder.decompress(data, limit + 1)
    except zlib.error as exc:
        raise AssetError('Invalid portable moves compression') from exc
    require(len(result) <= limit and decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail,
            'Portable moves data exceeds budget or is incompletely framed')
    return result


def part(value, limit):
    require(type(value) is str and len(value) <= (_LIMIT * 4 + 2) // 3 + 2, 'Invalid portable moves part')
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise AssetError('Invalid portable moves part encoding') from exc
    return inflated(raw, limit)


def hashes(values, keys):
    require(type(values) is dict and values.keys() == keys
            and all(type(digest) is str and _HASH.fullmatch(digest) for digest in values.values()),
            'Portable moves hashes do not match the required parts')


@dataclass(frozen=True)
class PortableMoves:
    source: dict
    pair: bytes
    moves: bytes
    parameters: bytes

    @classmethod
    def read(cls, raw):
        spec = json.loads(inflated(raw, 12 * 1024**2), object_pairs_hook=unique)
        require(type(spec) is dict and spec.keys() == _FIELDS and spec['schema'] == 'workshop-moves-1',
                'Unsupported portable moves document')
        require(spec['section'] == 64 and type(spec['section']) is int, 'Unsupported animation data offset')
        name = spec['name']
        require(type(name) is str and 1 <= len(name) <= 128 and name.isprintable(), 'Invalid portable moves name')
        base = spec['base']
        require(type(base) is list and len(base) == 2
                and all(type(n) is int and 0 < n < 4096 for n in base), 'Invalid retail move populations')
        size, own = spec['size'], spec['own']
        require(type(size) is int and type(own) is int and 0 <= own <= size <= _LIMIT and size >= 4,
                'Invalid portable animation size')
        pair, moves, parameters = part(spec['pair'], 860), part(spec['moves'], 4096 * 32), part(spec['parameters'], 4096 * 39)
        require(len(pair) == 860 and pair[:8] == b'WPAR\x40\0\0\0' and pair[72:80] == b'WWAZ\x0c\x03\0\0',
                'Invalid portable fighter core')
        names = spec['names']
        require(type(names) is list and len(moves) == 32 * len(names)
                and len(parameters) % 39 == 0 and base[0] + len(names) <= 4096
                and base[1] + len(parameters) // 39 <= 4096
                and all(type(n) is str and 0 < len(n) <= 64 and n.isascii() and n.isprintable() for n in names),
                'Invalid portable move rows, parameters or names')
        for row in range(len(names)):
            record = PackedRecord.decode('move', moves[row * 32:(row + 1) * 32])
            parameter, other_move = record.values[30:32]
            require(parameter < base[1] + len(parameters) // 39 and other_move < base[0] + len(names),
                    'Portable move refers to an unknown row')
        for move, _, parameter in struct.iter_unpack('<3H', pair[80:]):
            require(move == 65535 or ((move & 4095) < base[0] + len(names) and parameter < base[1] + len(parameters) // 39),
                    'Portable core action refers to an unknown row')
        blocks = spec['blocks']
        require(type(blocks) is list and len(blocks) <= 65536, 'Portable animation block population exceeds budget')
        spans, bank_ids = [], set()
        for block in blocks:
            require(type(block) is list and len(block) == 4 and all(type(n) is int for n in block),
                    'Invalid portable animation copy block')
            bank, start, length, destination = block
            require(1 <= bank <= 141 and 0 <= start < _LIMIT and 0 < length <= own and 0 <= destination <= own - length,
                    'Portable animation copy block exceeds its data bounds')
            spans.append((destination, destination + length))
            bank_ids.add(str(bank))
        spans.sort()
        require(all(left[1] <= right[0] for left, right in zip(spans, spans[1:])), 'Overlapping portable animation blocks')
        hashes(spec['sources'], bank_ids)
        hashes(spec['sha256'], {'ord', 'orl', 'mnl'})
        return cls(spec, pair, moves, parameters)

    def inspect(self, motion, animations):
        index = MotionIndex(motion)
        table = index.tables[0]
        spec = self.source
        require(spec['base'] == [table['move_count'], table['parameter_count']], 'Portable moves need the matching retail table')
        archive = Archive(animations)
        bank_data = {}
        body = bytearray(spec['size'])
        section = spec['section']
        for bank, start, length, destination in spec['blocks']:
            if bank not in bank_data:
                data = unpack(archive.read(f'wres{bank:03d}.ord'), maximum=_LIMIT)
                require(hashlib.sha256(data).hexdigest() == spec['sources'][str(bank)], 'Portable moves donor bank differs')
                bank_data[bank] = data
            data = bank_data[bank]
            require(section + start + length <= len(data), 'Portable motion reads past a donor bank')
            body[destination:destination + length] = data[section + start:section + start + length]
        own = spec['own']
        tail = part(spec['data'], len(body) - own)
        require(len(tail) == len(body) - own, 'Portable animation tail size differs')
        body[own:] = tail
        sites, targets = (part(spec[key], _LIMIT) for key in ('at', 'to'))
        require(len(sites) == len(targets) and len(sites) % 4 == 0 and len(sites) <= len(body),
                'Portable animation relocation counts differ')
        site = target = 0
        seen = set()
        for (site_delta,), (target_delta,) in zip(struct.iter_unpack('<I', sites), struct.iter_unpack('<I', targets)):
            site, target = (site + site_delta) & 0xffffffff, (target + target_delta) & 0xffffffff
            require(site not in seen and not site % 4 and site <= len(body) - 4 and target < len(body),
                    'Invalid portable animation relocation')
            struct.pack_into('<I', body, site, target)
            seen.add(site)
        head = part(spec['head'], section)
        require(len(head) == section, 'Portable animation header size differs')
        envelope = AnimationEnvelope(head + bytes(body), part(spec['links'], _LIMIT), part(spec['motions'], _LIMIT))
        require(envelope.hashes == {'data': spec['sha256']['ord'], 'links': spec['sha256']['orl'],
                                    'names': spec['sha256']['mnl']}, 'Reconstructed portable animation hash differs')
        animation = AnimationIndex(envelope)
        return {'schema': spec['schema'], 'name': spec['name'], 'moves': len(spec['names']),
                'parameters': len(self.parameters) // 39, 'retail_donor_banks': len(bank_data),
                'animation': animation.metadata(), 'native_compilation': False, 'runtime_ready': False}
