"""Invented portable recipes exercise copy, relocation and framing checks."""
import base64
import hashlib
import json
import struct
import sys
from pathlib import Path
import zlib

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'setup'))
from fighter_assets import AssetError
from fighter_portable_moves import PortableMoves, inflated
from test_fighter_animation import index_fixture
from test_fighter_archive import fixture as archive
from test_fighter_motion import chunk, stream, table


def encoded(data):
    return base64.b64encode(zlib.compress(data)).decode()


def recipe():
    model = index_fixture()
    split = model.model.sections[2][4]
    data, links = model.model.data[:split], model.model.data[split:]
    names = struct.pack('<2I', 1, 0) + b'A.'
    # Borrow the first pointer word from one verified donor, then relocate it
    # back to its expected value. Everything else stays in the synthetic tail.
    donor = bytearray(data)
    struct.pack_into('<I', donor, 64 + 16, 0)
    donor = bytes(donor)
    pair = b'WPAR' + struct.pack('<I', 64) + bytes(64) + b'WWAZ' + struct.pack('<I', 780) + bytes(780)
    digest = lambda value: hashlib.sha256(value).hexdigest()
    return dict(schema='workshop-moves-1', section=64, name='Invented', pair=encoded(pair),
                moves=encoded(bytes(32)), parameters=encoded(bytes(39)), names=['EXAMPLE'], base=[3, 1],
                blocks=[[3, 0, 20, 0]], size=split - 64, own=20, data=encoded(data[84:]),
                at=encoded(struct.pack('<I', 16)), to=encoded(struct.pack('<I', 24)),
                head=encoded(data[:64]), links=encoded(links), motions=encoded(names),
                sha256=dict(ord=digest(data), orl=digest(links), mnl=digest(names)), sources={'3': digest(donor)}), donor


def read(value):
    return PortableMoves.read(zlib.compress(json.dumps(value).encode()))


def test_portable_moves_reconstruct_donor_bytes_and_prove_name_links():
    source, donor = recipe()
    report = read(source).inspect(stream(), archive({'wres003.ord': donor}))
    assert report['moves'] == report['parameters'] == report['retail_donor_banks'] == 1
    assert report['animation']['motion_tokens'] == 1
    assert report['animation']['missing_t_links'] == report['animation']['missing_s_links'] == 0
    assert not report['runtime_ready'] and not report['native_compilation']


@pytest.mark.parametrize(('edit', 'error'), [
    (lambda spec: spec['blocks'].append([3, 0, 3, 1]), 'Overlapping'),
    (lambda spec: spec.update(size=-1), 'size'),
    (lambda spec: spec.update(at=encoded(struct.pack('<2I', 16, 0)), to=encoded(bytes(8))), 'relocation'),
    (lambda spec: spec.update(data=encoded(b'')), 'tail size'),
    (lambda spec: spec['sha256'].update(ord='a' * 64), 'hash differs'),
    (lambda spec: spec['sources'].update({'3': 'b' * 64}), 'donor bank differs'),
])
def test_portable_moves_rejects_invalid_native_spans_and_hashes(edit, error):
    source, donor = recipe()
    edit(source)
    with pytest.raises(AssetError, match=error):
        read(source).inspect(stream(), archive({'wres003.ord': donor}))


def test_portable_moves_rejects_duplicate_json_and_extra_compressed_streams():
    with pytest.raises(AssetError, match='Duplicate'):
        PortableMoves.read(zlib.compress(b'{"name":"first","name":"second"}'))
    for payload in (zlib.compress(b'A' * 80), zlib.compress(b'A')[:-1], zlib.compress(b'A') + zlib.compress(b'B')):
        with pytest.raises(AssetError, match='budget'):
            inflated(payload, 8)


def test_shared_rows_append_without_touching_retail_rows_or_descriptors():
    from fighter_motion import MotionIndex
    from fighter_portable_moves import append_rows

    source, _ = recipe()
    primary = table()
    primary[2] = chunk(b'NAME', struct.pack('<I3H', 3, 0, 0, 0) + b'EXAMPLE\0')
    baseline = MotionIndex(stream(primary + table(), cores=141))
    extended = MotionIndex(append_rows(baseline, read(source)))
    assert extended.tables[1] == baseline.tables[1]
    assert extended.tables[0]['move_count'] == 4
    assert extended.tables[0]['parameter_count'] == 2
    assert extended.tables[0]['name_count'] == 4
    assert extended.cores == baseline.cores
    for partition in (0, 1):
        for row in range(baseline.tables[partition]['move_count']):
            assert extended.record('move', row, partition) == baseline.record('move', row, partition)
        assert extended.record('parameter', 0, partition) == baseline.record('parameter', 0, partition)


def test_ordinary_registration_does_not_admit_an_unreviewed_portable_payload():
    from fighter_portable_moves import reviewed_recipe

    source, _ = recipe()
    payload = zlib.compress(json.dumps(source).encode())
    assert PortableMoves.read(payload).source == source
    with pytest.raises(AssetError, match='inspection only'):
        reviewed_recipe(payload)
