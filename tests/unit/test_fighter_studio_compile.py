"""Studio import must rebuild active draws and reject uncontrolled layouts."""
import os
from pathlib import Path
import struct

import pytest

from test_fighter_geometry import geometry_fixture
from fighter_archive import Archive
from fighter_assets import unpack
from fighter_elf import Model, ModelError
from fighter_geometry import Geometry
from fighter_render import RenderProgram
from fighter_studio_compile import compile_studio
from fighter_studio_import import read_appearance, read_recipe


def test_unreferenced_draw_inspection_does_not_relax_normal_geometry():
    image, start, sites = geometry_fixture(with_skin=True)
    donor = Model(bytes(image))
    struct.pack_into('<I', image, start + sites['group'] + 12, 1)
    model = Model(bytes(image))
    with pytest.raises(ModelError, match='omit render resources'):
        Geometry(model)
    inspected = Geometry(model, inspect_unreferenced_draws=True)
    assert inspected.unreferenced_draws == (2,)
    with pytest.raises(ModelError, match='material sequence'):
        compile_studio(model, inspected, donor, 'TEST_alpha')


def draw_bytes(model, rm):
    program = RenderProgram(model, rm)
    for cmd in program.commands:
        if cmd.opcode in (9, 14, 31):
            count, = model.data_words(cmd.parameter, 1)
            stride = cmd.arguments[2] if cmd.opcode == 9 else 2 if cmd.opcode == 14 else 16
            length = count * stride
            at = model.data_range(model.local_pointer(cmd.parameter + 4, length), length)
            yield cmd.opcode, model.data[at:at + length]
        elif cmd.opcode == 15:
            yield cmd.opcode, model.pointers[cmd.parameter + 4]['symbol']


@pytest.mark.skipif(not os.getenv('DEFJAM_TEST_STUDIO_CLOTH'), reason='optional installed Studio fixture')
def test_local_cloth_rebuild_preserves_every_active_stream_and_palette():
    folder = Path(os.environ['DEFJAM_TEST_STUDIO_CLOTH'])
    _, op, entries = read_recipe(folder)
    archive = Archive((Path(os.environ['DEFJAM_TEST_GAME']) / 'assets/v2ip.viv').read_bytes())
    donor = Model(unpack(archive.read(op['template_model'] + '.o')))
    raw = read_appearance(folder, op, entries, archive, lambda: None)['model']
    source = Model(raw, packed_source=True)
    geometry = Geometry(source, inspect_unreferenced_draws=True)
    assert geometry.unreferenced_draws
    rebuilt = compile_studio(source, geometry, donor, 'TEST_alpha')
    result = Geometry(Model(rebuilt.data))
    assert all(site % 4 == 0 for site in rebuilt.pointers)
    assert not result.unreferenced_draws
    for before, after in zip(geometry.groups, result.groups, strict=True):
        assert before['name'] == after['name']
        for i, j in zip(before['render_resources'], after['render_resources'], strict=True):
            assert list(draw_bytes(source, geometry.render_offsets[i])) == list(
                draw_bytes(rebuilt, result.render_offsets[j]))
    root = source.export_offset('__Model:::' + geometry.name)
    lookup = source.local_pointer(root + 0xc4, 4)
    changed = bytearray(raw)
    changed[source.data_range(lookup, 1)] ^= 1
    invalid = Model(bytes(changed), packed_source=True)
    with pytest.raises(ModelError, match='material lookup'):
        compile_studio(invalid, Geometry(invalid, inspect_unreferenced_draws=True), donor, 'TEST_alpha')


@pytest.mark.skipif(not os.getenv('DEFJAM_TEST_GAME'), reason='optional verified retail donor')
def test_inherited_tape_is_bound_to_the_retail_material():
    from fighter_appearance import inherited_tape, AssetError
    archive = Archive((Path(os.environ['DEFJAM_TEST_GAME']) / 'assets/v2ip.viv').read_bytes())
    donor = Model(unpack(archive.read('V2IP_401A.o')))
    model = Model(donor.data)
    graph = Geometry(model)
    assert inherited_tape(model, graph, donor, 'V2IP_401A') == {'tape'}
    assert not inherited_tape(model, graph, donor, 'V2IP_009A')
    with pytest.raises(AssetError, match='tape'):
        inherited_tape(model, graph, Model(unpack(archive.read('V2IP_403A.o'))), 'V2IP_403A')
    site = next(k for k, v in model.pointers.items() if 'SHAPENAME=tape,' in v['symbol'])
    model.pointers[site + 1] = model.pointers[site]
    with pytest.raises(AssetError, match='tape'):
        inherited_tape(model, graph, donor, 'V2IP_401A')
    del model.pointers[site + 1]
    group = next(g for g in graph.groups if g['name'] == 'tape')
    draw, = group['render_resources']
    stream = RenderProgram(model, graph.render_offsets[draw]).matching(9)[0]
    offset = model.data_range(model.local_pointer(stream.parameter + 4, 1), 1)
    changed = bytearray(model.data)
    changed[offset] ^= 1
    altered = Model(bytes(changed))
    with pytest.raises(AssetError, match='Modified retail tape draw'):
        inherited_tape(altered, Geometry(altered), donor, 'V2IP_401A')
    group['name'] = 'face'
    with pytest.raises(AssetError, match='tape'):
        inherited_tape(model, graph, donor, 'V2IP_401A')
