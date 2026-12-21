"""Inspect Studio draw groups and donor exports without composing a model."""
from collections import defaultdict
import hashlib

import fighter_base
from fighter_archive import Archive, MAX_ARCHIVE
from fighter_assets import MAX_ASSET, unpack
from fighter_build import retail_catalog
from fighter_elf import Model
from fighter_geometry import Geometry
from fighter_skin import Skin
from mods import ordinary_path


def inspect(game, donor_key, body):
    pin = fighter_base.pins()
    catalog = retail_catalog(fighter_base.path(game, 'assets/djv2.sod'))
    if donor_key not in catalog.rows:
        raise ValueError('Choose a verified retail fighter donor')
    donor_name = catalog.rows[donor_key]['fields']['Model']['symbol']
    with fighter_base.path(game, 'assets/v2ip.viv').open('rb') as stream:
        raw_archive = stream.read(MAX_ARCHIVE + 1)
    if len(raw_archive) > MAX_ARCHIVE or hashlib.sha256(raw_archive).hexdigest() != pin['v2ip_sha256']:
        raise ValueError('Studio draw inspection requires the verified retail model archive')
    donor = Model(unpack(Archive(raw_archive).read(donor_name + '.o')))
    retail_geometry, retail_skin = Geometry(donor), Skin(donor)
    with ordinary_path(body).open('rb') as stream:
        source = Model(unpack(stream.read(MAX_ASSET + 1)), packed_source=True)
    geometry = Geometry(source, inspect_unreferenced_draws=True)
    skin = Skin(source)
    if (skin.skeleton.topology_sha256, skin.skeleton.permutation) != (
            retail_skin.skeleton.topology_sha256, retail_skin.skeleton.permutation):
        raise ValueError('Studio body rig differs from its verified retail donor')

    inbound = defaultdict(list)
    for site, pointer in sorted(source.pointers.items()):
        if pointer['target'] is not None:
            inbound[pointer['target']].append(site)
    donor_programs = {mesh['index']: mesh['render_program']['sha256'] for mesh in retail_geometry.meshes}
    programs = {mesh['index']: mesh['render_program']['sha256'] for mesh in geometry.meshes}
    unreferenced = []
    for index in geometry.unreferenced_draws:
        offset = geometry.render_offsets[index]
        unreferenced.append({'index': index, 'program_matches_donor_index': programs[index] == donor_programs.get(index),
                             'render_record_sites': inbound[offset],
                             'material_wrapper_sites': inbound[offset + 0x38]})
    return {
        'model': geometry.name, 'donor': donor_key, 'retail_model': donor_name,
        'sha256': hashlib.sha256(source.data).hexdigest(),
        'exported_draws': len(geometry.meshes), 'retail_exported_draws': len(retail_geometry.meshes),
        'material_groups': geometry.groups, 'unreferenced_draws': unreferenced,
        'unaligned_pointer_sites': [offset for offset in sorted(source.pointers) if offset % 4],
        'texture_shapes': geometry.texture_shapes, 'runtime_ready': False,
    }
