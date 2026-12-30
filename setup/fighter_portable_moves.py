"""Read portable Workshop moves and reconstruct compatible owned data."""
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

# Exact data-only recipe and rig from the supplied DMX Workshop export.
# Any other recipe can use inspection until its native domains are qualified.
_REVIEWED_RECIPE = 'e31ccc5d5214feba60f81d334016fa2412680bd3b7ae931d7c7918f47809efbb'
_REVIEWED_RIG = '27a6fe4ead4c3474f2879dcef2be649e5a0238ac13ea2207c409eddb6bd31a65'
_REVIEWED_FACE = '4457f2dc54f356747ded2234b2cbb489495a6dac4761bca22cab59424b5007f8'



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

    def reconstruct(self, motion, animations):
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
        return envelope, len(bank_data)

    def inspect(self, motion, animations):
        envelope, donor_banks = self.reconstruct(motion, animations)
        spec = self.source
        animation = AnimationIndex(envelope)
        return {'schema': spec['schema'], 'name': spec['name'], 'moves': len(spec['names']),
                'parameters': len(self.parameters) // 39, 'retail_donor_banks': donor_banks,
                'animation': animation.metadata(), 'native_compilation': False, 'runtime_ready': False}


def reviewed_recipe(raw):
    require(hashlib.sha256(raw).hexdigest() == _REVIEWED_RECIPE,
            'Portable moves recipe is available for inspection only')
    return PortableMoves.read(raw)


def require_reviewed_appearance(rig, face):
    require(rig.pose_sha256 == _REVIEWED_RIG and len(rig.rows) == 94
            and hashlib.sha256(face).hexdigest() == _REVIEWED_FACE,
            'Portable moves require their reviewed DMX appearance rig and face palettes')


def reviewed_bank(recipe, motion, animations):
    from fighter_animation_curves import CurveLayouts

    envelope, _ = recipe.reconstruct(motion, animations)
    index = AnimationIndex(envelope)
    require(all(min(link) >= 0 for link in index.token_links), 'Portable bank has unresolved motion tokens')
    layouts = CurveLayouts(index)
    require(layouts.records.keys() | index.children.keys() == index.record_types.keys(),
            'Portable bank has an unsupported animation record')
    return envelope


def append_rows(index, recipe):
    """Append only primary rows, leaving both retail partitions and cores intact."""
    from fighter_motion_links import MotionLinks

    table = index.tables[0]
    move_count, parameter_count = recipe.source['base']
    require([move_count, parameter_count] == [table['move_count'], table['parameter_count']]
            and move_count == table['name_count'], 'Portable moves need the matching retail tables and names')

    data = index.data
    def chunk(start, tag):
        require(data[start:start+4] == tag, 'Portable motion chunk order changed')
        end = start + 8 + struct.unpack_from('<I', data, start+4)[0]
        return data[start+8:end], end

    moves, at = chunk(0, b'WAZA')
    parameters, at = chunk(at, b'FZUI')
    names, at = chunk(at, b'NAME')
    additions = recipe.source['names']
    names_end = 4 + 2 * move_count
    text = bytearray(names[names_end:])
    require(text and text[-1] == 0, 'Retail motion strings need their canonical terminator')
    offsets = bytearray(names[4:names_end])
    for name in additions:
        require(len(text) < 65536, 'Portable move name offset exceeds its namespace')
        offsets += struct.pack('<H', len(text))
        text += name.encode('ascii') + b'\0'

    move_table = moves[:4] + struct.pack('<I', move_count+len(additions)) + moves[8:] + recipe.moves
    parameter_table = (parameters[:4] + struct.pack('<I', parameter_count+len(recipe.parameters)//39)
                       + parameters[8:8+parameter_count*39] + recipe.parameters)
    parameter_table += bytes(-len(parameter_table) % 4)
    name_table = struct.pack('<I', move_count+len(additions)) + offsets + text
    name_table += bytes(-len(name_table) % 4)
    output = b''.join(tag + struct.pack('<I', len(content)) + content for tag,content in (
        (b'WAZA', move_table), (b'FZUI', parameter_table), (b'NAME', name_table))) + data[at:]
    linked = MotionLinks(MotionIndex(output + recipe.pair))
    population = linked.index.tables[0]['parameter_count']
    for row in linked.actions[-1]:
        if row.primary_move is not None:
            require(row.local_start < 1000 and row.parameter_base < population,
                    'Portable action exceeds its motion or parameter table')
    return output
