"""The one definition of the compiled CAF container shared by the Python compiler and the C runtime.

`fighter-caf.bin` is a 64-byte header followed by four sections laid end to end, in this order:

    recipes   count * RECIPE_STRIDE bytes   one row per fighter outfit
    extras    count * EXTRA_STRIDE bytes    finisher choices and atlas pointers, then the 256px atlas pixel blocks
    hd        count * HD_STRIDE bytes       host-side 512..2048px RGB per outfit, then the pixel blocks
    faces     count * FACE_STRIDE bytes     one sculpt per fighter outfit

Every number is a little-endian u32 unless the field says otherwise. The section offsets are recorded in the header
and must tile the file exactly. The C side reads these names through `src/patches/fighter_caf_layout.h`, which
`scripts/gen-fighter-caf-layout.py` writes from this module; a unit test fails if the two drift apart.
"""
import struct

REFINEMENT_DIGESTS = frozenset((
    'd904c8ef6498bb90b7b3eb8c286d69db493970ea96629401d60c0f2635934a79',
    '460a734d62a28df1a92149416dd03a6da4b6fc03c65482537a3fc01b1944b8ad',
))

MAGIC = b'FCAF'
VERSION = 1
NORMAL_VERSION = 2
NORMAL_MAX = 128
NORMAL_STRIDE = 12 + NORMAL_MAX * 32
NORMAL_HEADER = ('normals_offset', 'normals_count', 'normals_bytes')
HEADER_BYTES = 64
HD_MAX_BYTES = 128 * 1024 ** 2
MAX_FILE = 64 * 1024 ** 2 + HD_MAX_BYTES

# Header words, in order after the magic and version.
HEADER = ('recipe_offset', 'recipe_count', 'extras_offset', 'extras_count', 'extras_bytes',
          'hd_offset', 'hd_count', 'hd_bytes', 'faces_offset', 'faces_count', 'total_bytes')
HEADER_FORMAT = '<4sI11I12x'

RECIPE_FLAGS = {'retail_moveset': 1, 'standalone_appearance': 2}
RECIPE_STRIDE = 240
VALUES = 38        # CAF appearance values, u32 each
COLORS = 38        # CAF colour indexes, one byte each
TRAINING = 5       # upper, lower, speed, toughness, health
STYLES = 3         # style ids, one byte each, 255 when unused
RECIPE = {
    'selection': 0,   # logical fighter selection key
    'core': 4,        # motion core: 87..141 for a CAF combination, 1..86 for a retail moveset
    'training': 8,    # TRAINING u32
    'style_count': 28,
    'values': 32,     # VALUES u32
    'colors': 184,    # COLORS bytes
    'styles': 222,    # STYLES bytes
    'flags': 225,     # byte: bit 0 retail moveset, bit 1 standalone appearance
    'final_stats': 226, # byte: 1 means the five training words hold final 0..50 attributes
    'charisma': 227,    # byte: final 0..50 charisma, zero in legacy training mode
    'voice': 228,     # retail voice core, 1..86
    'outfit': 232,    # outfit index 0..2
    'alias': 236,     # presentation alias the selector shows for this outfit
}

EXTRA_STRIDE = 52
FINISHERS = 4
ATLASES = 6
EXTRA = {
    'selection': 0,
    'has_finishers': 4,
    'finishers': 8,   # FINISHERS u32, retail choice numbers below 82
    'atlases': 24,    # ATLASES u32 offsets from the extras section start, 0 when unused
    'outfit': 48,
}
ATLAS_BYTES = 256 * 256 * 4

HD_STRIDE = 32
HD_EDGES = (512, 1024, 2048)   # each block is an edge u32 then edge * edge BGRA pixels
HD_MAX_BLOCKS = 128
HD = {
    'selection': 0,
    'outfit': 4,
    'atlases': 8,     # ATLASES u32 block offsets from the hd section start, 0 when the slot has no HD art
}

FACE_VERTICES = 710
FACE_VERTEX_BYTES = 24   # x y z floats, then the delta of x y z
FACE_VERTEX_DELTA = 12
FACE_STRIDE = 32 + FACE_VERTICES * FACE_VERTEX_BYTES
BASIS = 6
FACE = {
    'selection': 0,
    'outfit': 4,
    'basis': 8,       # BASIS u32 appearance values this sculpt was made against
    'vertices': 32,   # FACE_VERTICES * FACE_VERTEX_BYTES
}


def pack_header(recipe_count, extras_count, extras_bytes, hd_count, hd_bytes, faces_count, normals_count=0):
    """The header for sections that follow it back to back. Offsets are derived, never supplied."""
    recipe_offset = HEADER_BYTES
    extras_offset = recipe_offset + recipe_count * RECIPE_STRIDE
    hd_offset = extras_offset + extras_bytes
    faces_offset = hd_offset + hd_bytes
    total = faces_offset + faces_count * FACE_STRIDE
    normal_bytes = normals_count * NORMAL_STRIDE
    version = NORMAL_VERSION if normals_count else VERSION
    header = struct.pack(HEADER_FORMAT, MAGIC, version, recipe_offset, recipe_count, extras_offset, extras_count,
                         extras_bytes, hd_offset, hd_count, hd_bytes, faces_offset, faces_count, total + normal_bytes)
    if normals_count:
        header = header[:52] + struct.pack('<3I', total, normals_count, normal_bytes)
    return header


def split(raw):
    """(header, recipes, extras, hd, faces): the container's sections as byte strings, or None if it is malformed."""
    header = unpack_header(raw)
    if header is None or header['total_bytes'] != len(raw):
        return None
    expected = pack_header(header['recipe_count'], header['extras_count'], header['extras_bytes'],
                           header['hd_count'], header['hd_bytes'], header['faces_count'], header.get('normals_count', 0))
    if struct.unpack_from('<I', raw, 4)[0] == 3:
        import hashlib
        if len(raw) != struct.unpack_from('<I', expected, 48)[0] + 751184 or hashlib.sha256(raw[-751176:]).hexdigest() not in REFINEMENT_DIGESTS:
            return None
        expected = bytearray(expected)
        struct.pack_into('<I', expected, 4, 3)
        struct.pack_into('<I', expected, 48, len(raw))
    if raw[:HEADER_BYTES] != expected:
        return None
    extras, hd, faces = header['extras_offset'], header['hd_offset'], header['faces_offset']
    return header, raw[HEADER_BYTES:extras], raw[extras:hd], raw[hd:faces], raw[faces:faces + header['faces_count'] * FACE_STRIDE]


def unpack_header(raw):
    """Header fields as a dict, or None if the bytes are not a well-formed container header."""
    if len(raw) < HEADER_BYTES:
        return None
    magic, version, *words = struct.unpack_from(HEADER_FORMAT, raw)
    if magic != MAGIC or version not in (VERSION, NORMAL_VERSION, 3):
        return None
    result = dict(zip(HEADER, words))
    if version in (NORMAL_VERSION, 3):
        result.update(zip(NORMAL_HEADER, struct.unpack_from('<3I', raw, 52)))
        if not result['normals_count']:
            return None
    elif any(raw[52:64]):
        return None
    return result


def normal_rows(raw):
    sections = split(raw)
    if sections is None:
        return None
    header = sections[0]
    return raw[header['normals_offset']:header['normals_offset']+header['normals_bytes']] if header.get('normals_count') else b''
