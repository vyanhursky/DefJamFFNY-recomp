#!/usr/bin/env python3
"""Build a local, additive DJTT Red Hook venue from the owner’s verified dumps."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import tempfile
from xml.etree import ElementTree as ET

from djtt_animation import private_output
from djtt_venue_crowd import native_crowd
from djtt_venue_inventory import ISO_SHA, package, verified
from djtt_venue_red_hook_geometry import NATIVE_STEM, build_geometry, load_donor, read_clump
from djtt_venue_red_hook_map import (
    CAMPAIGN_DEFAULT, CAMPAIGN_PAIR, NEW_FE, ORIGINAL_SCREENS_SHA, PRIMARY_FE,
    compose_campaign_screens, patch_screens,
)
from djtt_venue_registry import verify_host
from hd_assets import archive_entries, unpack_refpack
from langpack import big_entries, refpack_store
from test_evidence import digest

from djtt_venue_contract import RED_HOOK_KEY as VENUE_KEY,RUNTIME_FILES
STOCK_INFERNO_KEY = 'djffny.inferno'
NATIVE_ID = 48
HOST_HASHES = {
    'assets/entity.xml': 'd366e9f7ad6a651affb2776c924ec43ccf8f1191b72ab4771b9edfb2ec9d615b',
    'assets/nis.viv': 'ed71a28561c8dde6f357ee02d9602274329cfe7bdc861a4e3034596ac382309d',
    'assets/v2ta.viv': '7385473c185e40525c2b821888b1e29da3a4d21e6fb69fcdc73725fb6d5da6c7',
    'assets/v2wp.viv': '373f922fa1110d6595fa8c4b888ca969c8f61dccde63e64efacfd356cdf798f0',
    'screens/screens.viv': ORIGINAL_SCREENS_SHA,
}
# Order is part of the runtime manifest format. Paths are fixed by the runtime.



def align(n):
    return (n + 127) & ~127


def archive_with_new_members(stock, extra):
    original = dict(archive_entries(stock))
    if len(stock) >= 256 * 1024 * 1024 or not extra or original.keys() & extra.keys():
        raise ValueError('new archive names overlap stock')
    count, end = struct.unpack_from('>II', stock, 8)
    directory = bytearray(stock[:end])
    p = 16
    for _ in range(count):
        p = directory.index(0, p + 8) + 1
    directory = directory[:p]
    sizes = [(name.encode('ascii'), value) for name, value in extra.items()]
    end2 = p + sum(len(name) + 9 for name, _ in sizes)
    old_start, = struct.unpack_from('>I', stock, 16)
    added_dir = align(end2) - old_start
    p = 16
    for name in original:
        offset, = struct.unpack_from('>I', directory, p)
        struct.pack_into('>I', directory, p, offset + added_dir)
        p += 9 + len(name)
    data = bytearray(stock[old_start:])
    root = align(end2)
    for name, raw in sizes:
        data.extend(bytes((-len(data)) % 128))
        directory.extend(struct.pack('>II', root + len(data), len(raw)))
        directory.extend(name + b'\0')
        data.extend(raw)
    directory.extend(bytes(root - len(directory)))
    struct.pack_into('<I', directory, 4, root + len(data))
    struct.pack_into('>II', directory, 8, count + len(sizes), end2)
    output = bytes(directory + data)
    if dict(archive_entries(output)) != original | extra:
        raise ValueError('stock or additive member readback differs')
    return output


def descriptor(xml, source_stem='V2BG_05A', *, scene=NATIVE_STEM, native_id=NATIVE_ID,
               frontend=NEW_FE, title='Red Hook Tire Co.'):
    root = ET.fromstring(xml)
    used = [r for r in root.findall('venue')
            if r.findtext('ID') == str(native_id) or r.findtext('feID') == str(frontend)
            or r.findtext('filename') == scene]
    if used:
        raise ValueError('new venue identifiers overlap stock')
    venue, = [m.group() for m in re.finditer(rb'<venue>.*?</venue>', xml, re.S)
              if b'<filename>' + source_stem.encode('ascii') + b'</filename>' in m.group()]
    for tag, value in {'name': 'ARENA_BG' + scene[-3:], 'filename': scene, 'dispname': title,
                       'ID': str(native_id), 'coreID': '5', 'feID': str(frontend)}.items():
        t = tag.encode('ascii')
        venue = re.sub(rb'<' + t + rb'>[^<]*</' + t + rb'>', b'<' + t + b'>' +
                       value.encode('ascii') + b'</' + t + b'>', venue)
    result = xml.replace(b'</venuelist>', b'\t' + venue + b'\r\n</venuelist>')
    destinations = ET.fromstring(result).findall('venue')
    before = root.findall('venue')
    if [ET.tostring(v).strip() for v in destinations[:-1]] != [ET.tostring(v).strip() for v in before]:
        raise ValueError('stock venue descriptors differ')
    return result


def append_entity(stock, scene_archive, scene=NATIVE_STEM):
    tail = b'</entitylist>'
    if stock.count(tail) != 1 or scene.encode() in stock:
        raise ValueError('unqualified native entity index')
    # The stock document uses game-specific tag syntax outside this stanza.
    block, = re.findall(rb'<entity>\s*<name>V2BG_05A</name>.*?</entity>', stock, re.S)
    original = ET.fromstring(block)
    entity = ET.Element('entity')
    ET.SubElement(entity, 'name').text = scene
    # Reuse the audited neutral host light services while the geometry,
    # texture dictionary and camera rule load as Red Hook's own resources.
    for service in original:
        if service.tag in ('lighting', 'venueenvmap', 'characterenvmap'):
            entity.append(service)
    ET.SubElement(entity, 'xml').text = scene
    for asset, _ in archive_entries(scene_archive):
        if asset.startswith(scene) and asset.endswith('.o'):
            name = asset.removesuffix('.o')
            model = ET.SubElement(entity, 'model')
            ET.SubElement(model, 'name').text = name
            if name == scene:
                ET.SubElement(ET.SubElement(model, 'texture'), 'name').text = name
    ET.indent(entity)
    addition = ET.tostring(entity) + b'\r\n'
    return stock.replace(tail, addition + tail)


def patch_intro(stock, psp, manifest_path):
    rows = dict(archive_entries(stock))
    audit = json.loads(manifest_path.read_text(encoding='utf-8'))
    if audit['iso_sha256'] != ISO_SHA:
        raise ValueError('unverified PSP source')
    venue = psp / 'PSP_GAME/USRDIR/assets/venue/venue07.gz'
    donor = package(verified(venue, psp, {record['path']: record for record in audit['files']}))
    source_intro = package(donor['NIS_VI_07A.pak'])['FlyIn_07A.xml']
    source = ET.fromstring(b'<scene>' + source_intro.split(b'?>', 1)[1] + b'</scene>')
    native = ET.fromstring(unpack_refpack(rows['assets/FlyIn_07A.xml']))

    def shots(xml):
        return [(row.findtext('name'), row.findtext('fadein')) for row in xml.findall('./animation/shot')]

    if not shots(native) or shots(native) != shots(source.find('fly_in')):
        raise ValueError('intro camera and timing differ from audited donor')
    native.find('venue').text = NATIVE_STEM
    blazin = ET.fromstring(unpack_refpack(rows['assets/BlazinKO_05A.xml']))
    blazin.find('shot/venue').text = NATIVE_STEM
    return archive_with_new_members(stock, {
        'assets/FlyIn_07R.xml': refpack_store(ET.tostring(native)),
        'assets/BlazinKO_07R.xml': refpack_store(ET.tostring(blazin)),
    })


def patch_cameras(stock, source='07A', target='07R'):
    cameras = {}
    for name, packed in archive_entries(stock):
        if not re.fullmatch(r'(?:BT4V|C[EI]_\d)' + re.escape(source) + r'\.viv', name):
            continue
        compressed = packed[:4] not in (b'BIGF', b'BIG4')
        inner = unpack_refpack(packed) if compressed else packed
        original = name.removesuffix('.viv')
        alias = original.removesuffix(source) + target
        members = big_entries(inner)
        if not members:
            raise ValueError('original camera archive has no members')
        converted = bytearray(inner)
        expected = []
        for member, offset, size, directory in members:
            if not member.startswith(original) or offset % 128:
                raise ValueError('stock camera member name or alignment differs')
            renamed = alias + member[len(original):]
            start = directory + 8
            converted[start:start + len(renamed)] = renamed.encode('ascii')
            end = offset + size
            converted[offset:end] = inner[offset:end].replace(original.encode('ascii'), alias.encode('ascii'))
            expected.append((renamed, offset, size, directory))
        # These original archives are read in memory. Equal-length aliases can
        # preserve the original directory, padding, and aligned data offsets.
        if big_entries(converted) != expected:
            raise ValueError('renamed camera archive layout differs')
        cameras[alias + '.viv'] = refpack_store(converted) if compressed else bytes(converted)
    if 'BT4V' + target + '.viv' not in cameras:
        raise ValueError('round-start camera missing')
    return archive_with_new_members(stock, cameras)


def attach_stage_placements(resources, stock, detail, psp, manifest):
    objects = NATIVE_STEM + '_O.xml'
    root = ET.fromstring(b'<root>' + unpack_refpack(resources[objects]) + b'</root>')
    stock = dict(archive_entries(stock))
    original_xml = unpack_refpack(stock['V2BG_07A_O.xml'])
    original_alpha = original_xml[original_xml.index(b'<alphaposition>'):original_xml.index(b'</alphaposition>')+16]
    original = ET.fromstring(original_alpha)
    verified_locations = {row.findtext('name')[-1]: row.findtext('translate') for row in original.findall('alpha')}
    stem, donor = load_donor(psp, manifest)
    donor_xml = ET.fromstring(b'<root>' + donor[stem + '.xml'] + b'</root>')
    walls = {node.findtext('name') for node in donor_xml.findall('./stageobjects/object') if node.findtext('wall') == 'on'}
    visible = {(stem + '_E', 'RH_01'), (stem + '_D', 'RH_03'), (stem + '_F', 'RH_02')}
    translations = {}
    for spec in detail['render']:
        source, native = spec['source'], spec['native']
        # Keep the reported bottle support and the fighting-side tires visible.
        # The foreground crate stack retains the native camera fade.
        if spec['keep_visible'] or (source, spec['texture']) in visible:
            continue
        if source in walls or source == stem + '_C':
            placements, _ = read_clump(donor[source + '.ppd'])
            translations[native] = (source[-1], placements['frames'][0]['translation'])
    for suffix in 'AB':
        placements, _ = read_clump(donor[stem + '_' + suffix + '.ppd'])
        translations[NATIVE_STEM + '_' + suffix] = (suffix, placements['frames'][0]['translation'])
    alpha = ET.SubElement(root, 'alphaposition')
    ET.SubElement(alpha, 'counts').text = str(len(translations))
    for entry in root.findall('./stageobjects/object'):
        native = entry.findtext('name')
        if native not in translations:
            continue
        suffix, location = translations[native]
        if suffix in verified_locations and tuple(map(float, verified_locations[suffix].split(','))) != tuple(location):
            raise ValueError('original alpha placement differs from PSP root')
        ET.SubElement(entry, 'alpha').text = 'on'
        row = ET.SubElement(alpha, 'alpha')
        ET.SubElement(row, 'name').text = 'alpha_' + native.removeprefix('V2BG_')
        ET.SubElement(row, 'translate').text = ','.join(f'{value:.3f}' for value in location)
        ET.SubElement(row, 'rotate').text = '0.00,0.00,0.00'
    positions, setup = native_crowd(donor, stem, stock)
    root.extend(positions)
    scene = NATIVE_STEM + '.xml'
    config = unpack_refpack(resources[scene])
    detail['spectators'] = len(positions[0]) - 1 if positions else 0
    return resources | {objects: refpack_store(b'\r\n'.join(ET.tostring(node) for node in root)),
                        scene: refpack_store(config + b'\r\n' + b'\r\n'.join(map(ET.tostring, setup)))}


def write_overlay(host, psp, manifest, game, frontend='battle'):
    verify_host(host)
    for name, sha in HOST_HASHES.items():
        if digest(host / name) != sha:
            raise ValueError(f'incompatible original host resource: {name}')

    # Copy only changed files. The launcher gives the child a distinct cwd.
    (game / 'assets').mkdir(parents=True)
    (game / 'screens').mkdir()
    for subdir in ('', 'assets', 'screens'):
        for source in (host / subdir).iterdir():
            relative = source.relative_to(host).as_posix()
            if relative not in (*RUNTIME_FILES, 'assets', 'screens'):
                if source.is_dir():
                    shutil.copytree(source, game / relative)
                else:
                    shutil.copyfile(source, game / relative)

    stock_scene = (host / 'assets/v2bg.viv').read_bytes()
    meshes, detail = build_geometry(host, psp, manifest)
    meshes = attach_stage_placements(meshes, stock_scene, detail, psp, manifest)
    scene = archive_with_new_members(stock_scene, meshes)
    original_screens = (host / 'screens/screens.viv').read_bytes()
    if frontend == 'battle':
        screens, map_detail = patch_screens(original_screens, stock_scene, psp, manifest,
                                            archive_with_new_members)
    else:
        screens, map_detail = compose_campaign_screens(original_screens, stock_scene, psp, manifest,
                                                       archive_with_new_members, frontend)
    resources = {
        'venue.xml': descriptor((host / 'venue.xml').read_bytes()),
        'assets/entity.xml': append_entity((host / 'assets/entity.xml').read_bytes(), scene),
        'assets/v2bg.viv': scene,
        'assets/nis.viv': patch_intro((host / 'assets/nis.viv').read_bytes(), psp, manifest),
        'assets/v2ta.viv': patch_cameras((host / 'assets/v2ta.viv').read_bytes()),
        'screens/screens.viv': screens,
    }
    for name, value in resources.items():
        (game / name).write_bytes(value)

    hashes = {name: digest(game / name) for name in RUNTIME_FILES}
    options = [dict(key=VENUE_KEY, physical_fe=NEW_FE, scene=NATIVE_STEM, mode=5,
                    rules='normal-1v1', capabilities=['normal-1v1'])]
    if frontend != CAMPAIGN_DEFAULT:
        options.insert(0, dict(key=STOCK_INFERNO_KEY, physical_fe=PRIMARY_FE, scene='V2BG_07A',
                               mode=7, rules='inferno', capabilities=['inferno']))
    return dict(schema='djtt-local-venue-composition-1', frontend=frontend, key=VENUE_KEY,
                scene=NATIVE_STEM, fe=NEW_FE, rules='normal-1v1', map_pin=PRIMARY_FE,
                options=options, files=hashes, geometry=detail, map=map_detail)
