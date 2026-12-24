"""Local FFNY-Studio fighter conversion from a verified retail dump."""
import hashlib
import json
import re
import struct
import zipfile

import fighter_base
from fighter_archive import Archive, MAX_ARCHIVE
from fighter_assets import unpack, MAX_ASSET
from fighter_build import document, retail_catalog
from fighter_appearance import Appearance, verified_catalog
from fighter_elf import Model, ModelError
from fighter_registry import BATTLE_BARS as BARS, BATTLE_STATS as STATS, fingerprint, slug
from fighter_xsh import Textures
from fighter_voice import presentation_stream
from fighter_voice_bank import VoiceBankTemplate
from fighter_voice_r2 import canonical_r2
from mods import MAX_ARCHIVE as MAX_ZIP, check, ordinary_path, safe_relative, sha as file_sha

PARTS = {'model': '.o', 'textures': '.xsh', 'face': '_F.o'}
VOICE_EVENTS = {
    'Character': ('blazin', 'weapon', 'environment', 'special'),
    'Taunts': ('taunt',),
    'Enviro': ('crowd',),
}


class VoiceNeedsFallback(ValueError):
    """Valid Studio voice layout that the native Fighter voice schema cannot express."""


def preview_key(manager, source, state, standalone):
    from fighter_cache import compiler_identity, inventory, original_hashes
    from fighter_packages import enabled

    try:
        files = inventory(source)
    except (OSError, ValueError):
        # Extra folders can make a source unsuitable for retention while the
        # normal converter can still accept its declared inputs.
        return None
    selection = {name: state['installed'][name]['files'] for name in sorted(enabled(state))}
    language = manager.input_path(manager.language) if manager.language else None
    return fingerprint({'schema': 'studio-preview-1', 'standalone': standalone, 'runtime': manager.runtime,
                        'source': files, 'roster': selection, 'language': inventory(language) if language else None,
                        'compiler': compiler_identity(), 'originals': original_hashes(manager.game)})


def staged_preview(cache, archive, receipt, key, donor_fallback):
    try:
        saved = cache.read_receipt(receipt)
        if saved['key'] != key or (saved['provenance']['substitutions'] and not donor_fallback):
            return None
        if archive.stat().st_size <= MAX_ZIP and file_sha(archive) == saved['archive_sha256']:
            return saved['provenance']
    except (OSError, ValueError, KeyError, TypeError):
        # An unavailable or changed preview is recreated by the normal path.
        pass
    return None


def sha(data):
    return hashlib.sha256(data).hexdigest()


def bounded(path, limit):
    with ordinary_path(path).open('rb') as stream:
        data = stream.read(limit + 1)
    check(len(data) <= limit, f'{path.name} exceeds its size limit')
    return data


def apply_delta(source, patch, entry):
    size = entry.get('result_size')
    check(type(size) is int and 0 < size <= MAX_ASSET, 'Invalid FFDL result size')
    check(sha(source) == entry.get('original_sha256'), 'Retail donor member hash differs from install.json')
    check(len(patch) >= 76 and patch[:8] == b'FFDL\x01\0\0\0'
          and patch[8:40].hex() == entry['original_sha256'] and patch[40:72].hex() == entry.get('result_sha256')
          and struct.unpack_from('<I', patch, 72)[0] == size, 'FFDL header disagrees with install.json')
    output = bytearray()
    at = 76
    while at < len(patch):
        op = patch[at]
        at += 1
        if op == 1:
            check(at + 8 <= len(patch), 'Truncated FFDL copy')
            offset, length = struct.unpack_from('<II', patch, at)
            at += 8
            buffer = source
        else:
            check(op == 2 and at + 4 <= len(patch), 'Invalid FFDL operation')
            length, = struct.unpack_from('<I', patch, at)
            at += 4
            offset, buffer = at, patch
            at += length
        check(0 < length <= size - len(output) and offset + length <= len(buffer), 'FFDL operation is out of bounds')
        output.extend(memoryview(buffer)[offset:offset + length])
    check(len(output) == size and sha(output) == entry['result_sha256'], 'Reconstructed member failed its hash or size check')
    return bytes(output)


def read_recipe(folder):
    install, _ = document(ordinary_path(folder / 'install.json'), 256 * 1024)
    local, _ = document(ordinary_path(folder / 'local.json'), 64 * 1024)
    check(type(install) is dict and install.get('schema') == 1 and install.get('type') == 'new-fighter',
          'Expected an installed FFNY-Studio new-fighter recipe')
    check(type(local) is dict and local.get('schema') == 1 and local.get('type') == 'new-fighter',
          'Expected FFNY-Studio local.json metadata')
    slug(local.get('pack_id'))
    ops = install.get('ops')
    check(type(ops) is list and len(ops) == 1 and type(ops[0]) is dict, 'Expected one fighter operation')
    op = ops[0]
    check(op.get('op') == 'new-fighter' and type(op.get('name')) is str and type(op.get('template_fe_id')) is int
          and all(type(op.get(key)) is str and re.fullmatch('V2IP_[A-Z0-9]{4}', op[key])
                  for key in ('model', 'template_model')), 'Invalid FFNY-Studio fighter operation')
    check(not op.keys() - {'op', 'name', 'template_model', 'model', 'template_fe_id', 'fe_id', 'gameplay'},
          'Unknown Studio operation fields. Update the importer before converting this pack.')
    return local, op, install.get('entries')


def read_appearance(folder, op, entries, archive, cancel):
    expected = {op['model'] + ext: (part, op['template_model'] + ext) for part, ext in PARTS.items()}
    check(type(entries) is list and len(entries) == len(expected), 'Expected one body, texture and face delta')
    assets = {}
    for entry in entries:
        cancel()
        check(type(entry) is dict and type(entry.get('entry')) is str and entry['entry'] in expected,
              'Unexpected or duplicate fighter entry')
        part, base = expected.pop(entry['entry'])
        check(entry.get('mode') == 'add' and entry.get('archive') == entry.get('base_archive') == 'assets/v2ip.viv'
              and entry.get('base_entry') == base, f'{entry["entry"]}: unexpected archive or donor member')
        path = safe_relative(entry.get('delta'))
        check(len(path) == 2 and path[0] == 'deltas' and path[1].endswith('.ffdelta'), 'Invalid FFDL payload path')
        try:
            assets[part] = apply_delta(unpack(archive.read(base)), bounded(folder.joinpath(*path), MAX_ASSET), entry)
        except (ValueError, OSError) as error:
            raise ValueError(f'{entry["entry"]} (retail donor {base}): {error}') from error
    return assets


def descriptor(folder, name, data):
    (folder / name).write_bytes(data)
    return {'path': name, 'sha256': sha(data)}


def retail_assets(game, archive):
    paths = {'shared': 'blingfx.viv', 'entities': 'entity.xml', 'cinematics': 'nis.viv', 'banks': 'v2ta.viv'}
    originals = {key: bounded(fighter_base.path(game, 'assets/' + name), MAX_ARCHIVE) for key, name in paths.items()}
    originals['models'] = archive.data
    return verified_catalog(originals, fighter_base.pins())


def normalize_model(identifier, donor, model, assets, archive, game):
    try:
        Model(assets['model'])
        return assets['model'], False
    except ModelError as error:
        if 'pointer relocation' not in str(error):
            raise
    # The permissive read is only used here. Appearance rebuilds typed mesh
    # data in a verified retail model, then its output is parsed strictly.
    baseline = retail_assets(game, archive)
    manifest = dict(format='eagl-appearance-1', donor=donor)
    manifest.update({key: dict(path='appearance' + PARTS[key], sha256=sha(data)) for key, data in assets.items()})
    rebuilt = Appearance(identifier + '/body', manifest, assets, baseline, model, packed_source=True)
    result = unpack(rebuilt.files[rebuilt.name + '.o'])
    Model(result)
    return result, rebuilt.studio_cloth


def portrait_images(source, target):
    files = {name: ordinary_path(source / 'art' / (name + '.png')) for name in ('body', 'head', 'name')}
    if not any(path.exists() for path in files.values()):
        return {}
    check(all(path.is_file() for path in files.values()), 'Expected body.png, head.png and name.png in art/')
    # The Team renderer derives the muted picked state from team_icon.
    roles = {'body': ('selector', 'team_portrait'),
             'head': ('icon', 'loading', 'grid_normal', 'grid_selected', 'team_icon'),
             'name': ('titlecard',)}
    result = {}
    for name, path in files.items():
        art = descriptor(target, path.name, bounded(path, 4 * 1024**2))
        result.update(dict.fromkeys(roles[name], art))
    return result


def texture_mapping(identifier, textures, archive, game):
    used = set(retail_assets(game, archive).reserved_names)
    names = sorted(Textures(textures).name_sites)
    used.update(names)
    alphabet = '0123456789abcdefghijklmnopqrstuvwxyz'
    result = {}
    for name in names:
        for attempt in range(256):
            value = int(sha(f'{identifier}/{name}/{attempt}'.encode())[:8], 16)
            candidate = ''.join(alphabet[value // 36**power % 36] for power in (3, 2, 1, 0))
            if candidate not in used:
                result[name] = candidate
                used.add(candidate)
                break
        else:
            raise ValueError(f'Could not allocate a texture shape for {name}')
    return result


def gameplay_components(op, skin):
    gameplay = op.get('gameplay', {})
    check(type(gameplay) is dict and (not gameplay or gameplay.get('version') == 1)
          and not gameplay.keys() - {'version', 'stats', 'bars', 'styles', 'blazins', 'voice'},
          'Unsupported FFNY-Studio gameplay declaration')
    values, bars = gameplay.get('stats'), gameplay.get('bars')
    components, unsupported = {}, []
    if values is not None:
        check(type(values) is dict and values.keys() == set(STATS)
              and all(type(values[key]) is int and (0 if key == 'grapple' else 1) <= values[key] <= 15 for key in STATS)
              and sum(values.values()) <= 60, 'Invalid FFNY-Studio battle stats or 60-point budget')
        if bars is None:
            bars = {key: min(50, values[key] * 5) for key in BARS}
        check(type(bars) is dict and bars.keys() == set(BARS)
              and all(type(value) is int and 0 <= value <= 50 for value in bars.values()), 'Invalid FFNY-Studio menu bars')
        if skin:
            unsupported.append('outfit battle stats')
        else:
            components['battle_stats'] = dict(values=values, bars=bars)
    else:
        check(bars is None, 'FFNY-Studio bars require a battle stat block')
    if 'styles' in gameplay:
        styles = gameplay['styles']
        check(type(styles) is list and 1 <= len(styles) <= 3
              and all(type(x) is str and x in ('B', 'K', 'S', 'W', 'M') for x in styles)
              and len(set(styles)) == len(styles), 'Invalid Studio style combination')
    if 'blazins' in gameplay:
        ids = gameplay['blazins']
        check(type(ids) is list and len(ids) == 4 and all(type(x) is int and 0 <= x <= 81 for x in ids),
              'Invalid Studio Blazin choices')
    for key, label in [('styles', 'style combination'), ('blazins', 'retail Blazin choices')]:
        if key in gameplay:
            if skin:
                unsupported.append(label)
            else:
                components.setdefault('combat', {})[key] = gameplay[key]
    return components, unsupported


def map_voice_group(group, clips, slots, losses):
    """Keep Studio order, cycle short groups and never change retail event metadata."""
    if len(clips) > len(slots):
        losses.append(f'{group} clips kept {len(slots)} of {len(clips)}')
    return {slot: clips[i % len(clips)] for i, slot in enumerate(slots)} if clips else {}


def voice_source(folder, target, game, op, donor_row, cancel, *, losses, outfit=False):
    voice = op.get('gameplay', {}).get('voice', {'mode': 'template'})
    if voice == {'mode': 'template'}:
        return None
    check(type(voice) is dict and set(voice) == {'mode', 'lines'} and voice['mode'] == 'own'
          and type(voice['lines']) is dict, 'Invalid FFNY-Studio voice declaration')
    lines = voice['lines']
    groups = {name for values in VOICE_EVENTS.values() for name in values} | {'intro', 'win'}
    check(lines.keys() <= groups, 'Unknown FFNY-Studio voice event group')
    clips = {}
    for group, paths in lines.items():
        limit = 1 if group in ('intro', 'win', 'blazin') else 7 if group == 'taunt' else 8
        check(type(paths) is list and len(paths) <= limit, f'Invalid FFNY-Studio voice group {group}')
        clips[group] = []
        for name in paths:
            cancel()
            parts = safe_relative(name)
            suffix = '.asf' if group in ('intro', 'win') else '.sch'
            check(len(parts) == 2 and parts[0] == 'voice' and parts[-1].endswith(suffix),
                  f'Invalid FFNY-Studio voice path for {group}')
            data = bounded(folder.joinpath(*parts), 4 * 1024**2)
            clips[group].append(canonical_r2(data))
    if outfit:
        raise VoiceNeedsFallback('Outfits share their parent voice. Choose Independent fighter for custom clips.')
    voice_id = {14: 506, 60: None, 61: None, 62: None}.get(
        op['template_fe_id'], donor_row['fields']['SpeechId']['word'])
    if voice_id is None:
        raise VoiceNeedsFallback('The original game has no verified voice bank for this fighter. Some lines may be silent.')
    original = bounded(fighter_base.path(game, 'audio/speech2.viv'), MAX_ARCHIVE)
    check(sha(original) == fighter_base.pins()['speech_sha256'], 'Retail speech archive hash differs')
    archive = Archive(original, native_separators=True)
    group_dir = 'Def_Jam_IP_Characters' if voice_id >= 500 else 'Def_Jam_Characters'

    def member(name):
        if archive.name_key(name) not in archive.by_name:
            raise VoiceNeedsFallback('custom voice donor is missing retail member ' + name)
        return archive.read(name)

    compiled, omitted = {}, []
    for category, events in VOICE_EVENTS.items():
        stem = f'speech/{category}/{group_dir}/{voice_id:03d}'
        # A verified retail archive can omit a whole category. Only an absent
        # pair is representable by fighter-voice-4. Never infer a missing half.
        if all(archive.name_key(stem + ext) not in archive.by_name for ext in ('.hdr', '.dat')):
            for group in events:
                map_voice_group(group, clips.get(group, []), [], omitted)
            continue
        header, audio = member(stem + '.hdr'), member(stem + '.dat')
        bank = VoiceBankTemplate(header, audio, sha(header), sha(audio))
        by_event = {event: [] for event in events}
        for index in range(bank.count):
            if category == 'Character':
                if not bank.criteria:
                    continue
                event = header[14 + bank.stride * index]
                if event >= len(events):
                    continue
            else:
                event = 0
            by_event[events[event]].append(index)
        samples = {}
        for group, ordinals in by_event.items():
            samples.update(map_voice_group(group, clips.get(group, []), ordinals, omitted))
        compiled[category] = (bank.first_key, samples)
    if not compiled:
        raise VoiceNeedsFallback('The original fighter has no verified speech banks.')
    if not any(samples for _, samples in compiled.values()) and not (clips.get('intro') or clips.get('win')):
        raise VoiceNeedsFallback('None of the supplied clips have matching slots in the original voice bank.')
    streams = {}
    for purpose, group in [('intro', 'intro'), ('extro', 'win')]:
        if clips.get(group):
            raw = clips[group][0]
        else:
            stem = f'speech/streams/{purpose}/{voice_id:03d}'
            raw = next((archive.read(name) for name in (stem + '.asf', stem + purpose[0] + '1.asf')
                        if archive.name_key(name) in archive.by_name), None)
            if raw is None:
                raise VoiceNeedsFallback(f'custom voice lacks a {purpose} stream and its donor has none')
        try:
            raw = canonical_r2(raw)
            presentation_stream(raw, purpose)
        except ValueError as error:
            raise VoiceNeedsFallback(f'custom voice {purpose} stream: {error}') from error
        streams[purpose] = raw

    def sample(name, data):
        return dict(descriptor(target, name + '.bin', data), format='ea-adpcm-r2')

    losses.extend(omitted)
    banks = {category: dict(template_voice=voice_id, family=family,
             samples={str(i): sample(f'{category}-{i}', data) for i, data in samples.items()})
             for category, (family, samples) in compiled.items()}
    partial = len(banks) != len(VOICE_EVENTS)
    if partial:
        for category in VOICE_EVENTS:
            if category in banks:
                banks[category]['state'] = 'present'
            else:
                banks[category] = {'state': 'absent'}
    return dict(format='fighter-voice-4' if partial else 'fighter-voice-3', banks=banks,
                **{purpose: sample(purpose, data) for purpose, data in streams.items()})


def import_details(op, donor, as_skin, images, speech, components, voice_error, voice_losses=()):
    """Describe the proposed result. Only the enabled-set build can confirm it."""
    base = donor.removeprefix('retail/').replace('-', ' ').title()
    kind = f'Outfit for {base}' if as_skin else 'Separate roster entry'
    name = ' '.join(str(op['name']).split()).replace('|', '/')
    yield f'{name} - {kind}'
    gameplay = op.get('gameplay', {})
    if voice_error:
        yield f'Voice change - No custom clips will play. Uses the original audio settings for {base}. {voice_error}'
    elif voice_losses:
        yield 'Voice limit - ' + ', '.join(voice_losses) + '. Keeps the first clips in pack order. Other categories keep all supplied clips.'
    if 'styles' in gameplay:
        names = dict(B='Street Fighting', K='Kickboxing', S='Submissions', W='Wrestling', M='Martial Arts')
        yield ('Fighting styles - ' + (f"Shares {base}'s styles. Choose Independent fighter to keep " if as_skin else '')
               + ' + '.join(names[x] for x in gameplay['styles']))
    if 'blazins' in gameplay:
        yield ('Blazin moves - ' + (f"Shares {base}'s moves. Choose Independent fighter to keep " if as_skin else '')
               + 'four retail choices (' + ', '.join(map(str, gameplay['blazins'])) + ')')
    if as_skin and 'stats' in gameplay:
        yield f'Stats change - Outfits share {base}\'s stats. Import as a separate fighter to keep custom stats.'
    kept = ['model and textures']
    inherited = []
    (kept if images else inherited).append('portrait')
    if speech:
        kept.append('custom voice clips')
    elif not voice_error:
        inherited.append('voice')
    if 'battle_stats' in components:
        kept.append('stats and menu bars' if 'bars' in gameplay else 'stats (menu bars calculated)')
    elif 'stats' not in gameplay:
        inherited.append('stats')
    if 'styles' not in gameplay:
        inherited.append('fighting styles')
    if 'blazins' not in gameplay:
        inherited.append('Blazin moves')
    yield 'From the mod - ' + ', '.join(kept)
    if inherited:
        yield f'From {base} by default - ' + ', '.join(inherited)


def stage_fighter(source, work, game, *, donor_fallback=False, progress, cancel, standalone=False,
                  describe=None, provenance=None):
    source = ordinary_path(source)
    check(source.is_dir(), 'Choose one installed FFNY-Studio fighter folder')
    local, op, entries = read_recipe(source)
    identifier = local['pack_id']
    skin = local.get('fighter_mode') == 'skin'
    check(local.get('fighter_mode', 'fighter') in ('fighter', 'skin'), 'Unknown FFNY-Studio fighter mode')
    check(not skin or local.get('skin_of') == op['template_fe_id'], 'Outfit target differs from its retail template')
    as_skin = skin and not standalone
    components, unsupported = gameplay_components(op, as_skin)
    progress('Reading the verified retail fighter template')
    catalog = retail_catalog(fighter_base.path(game, 'assets/djv2.sod'))
    donor = next((key for key, row in catalog.rows.items()
                  if row['fields']['Model']['symbol'] == op['template_model']
                  and row['native_binding']['selection_key'] == op['template_fe_id']), None)
    check(donor is not None, 'FFNY-Studio template FE ID and model do not match the verified retail roster')
    rig = next(row['compatibility'] for row in catalog.baseline()['resources']
               if 'retail/' + row['id'] == donor + '-appearance')
    row = catalog.rows[donor]
    core = row['native_binding']['core_id']
    # Studio can emit the retail defaults. Keep the source recipe intact
    # and report only real substitutions in the compatibility preview.
    preview_op = op
    if as_skin and 'blazins' in op.get('gameplay', {}):
        from fighter_build import retail_blazins
        if op['gameplay']['blazins'] == retail_blazins(game).get(core):
            unsupported.remove('retail Blazin choices')
            preview_op = dict(op, gameplay={k: v for k, v in op['gameplay'].items() if k != 'blazins'})
    slots = 3 - sum(r['native_binding']['core_id'] == core for r in catalog.rows.values())
    check(not as_skin or slots > 0, f'{donor} has no free retail costumes. Choose independent fighter.')
    check(type(entries) is list and len(entries) == len(PARTS)
          and all(type(e) is dict and type(e.get('result_size')) is int and 0 < e['result_size'] <= MAX_ASSET
                  for e in entries), 'Invalid Studio appearance sizes')
    if unsupported and not donor_fallback:
        raise ValueError('Cannot preserve ' + ', '.join(unsupported)
                         + '. Preview all substitutions before accepting donor fallback.')
    target = work / identifier
    target.mkdir()
    voice_error, voice_losses = None, []
    try:
        speech = voice_source(source, target, game, op, row, cancel, losses=voice_losses, outfit=as_skin)
    except VoiceNeedsFallback as error:
        voice_error = str(error)
        unsupported.append('entire custom voice (' + str(error) + ')')
        speech = None
    unsupported.extend(voice_losses)
    images = portrait_images(source, target)
    if describe:
        for line in import_details(preview_op, donor, as_skin, images, speech, components, voice_error, voice_losses):
            describe(line)
    check(not unsupported or donor_fallback, 'Cannot preserve ' + ', '.join(unsupported)
          + '. Check compatibility and accept the changes before installing.')
    progress('Reconstructing FFNY-Studio model, texture and face deltas')
    archive = Archive(bounded(fighter_base.path(game, 'assets/v2ip.viv'), MAX_ARCHIVE))
    assets = read_appearance(source, op, entries, archive, cancel)
    try:
        assets['model'], studio_cloth = normalize_model(identifier, donor, op['template_model'], assets, archive, game)
    except ValueError as error:
        raise ValueError(f'{op["model"]}.o: {error}') from error
    appearance = dict(format='studio-cloth-1' if studio_cloth else 'eagl-appearance-2', donor=donor,
                      shape_names=texture_mapping(identifier, assets['textures'], archive, game))
    appearance.update({key: descriptor(target, 'appearance' + PARTS[key], value) for key, value in assets.items()})
    resources = [dict(id='body', kind='appearance', compatibility=rig, source=appearance)]
    components['appearance'] = identifier + '/body'
    if images:
        resources.append(dict(id='art', kind='portrait', compatibility={},
                              source=dict(format='eagl-portrait-png-1', donor=donor, hd_scale=1, images=images)))
        components['portrait'] = identifier + '/art'
    if speech is not None:
        resources.append(dict(id='speech', kind='voice', compatibility={'events': rig['skeleton']}, source=speech))
        components['voice'] = identifier + '/speech'
    row = dict(id='fighter', name=op['name'], inherits=donor, components=components)
    if as_skin:
        row['outfit_of'] = donor
    pack = dict(schema='fighter-registry-draft-1', id=identifier, version=local.get('version'),
                requires={}, resources=resources, fighters=[row], overrides=[])
    (target / 'fighters.json').write_text(json.dumps(pack, indent=2) + '\n', encoding='utf-8')
    if provenance is not None:
        recipe = json.dumps([local, op, entries], sort_keys=True, separators=(',', ':')).encode()
        provenance.update(schema=1, source='ffny-studio', pack=identifier, version=pack['version'],
                          author=str(local.get('author', ''))[:128], recipe_sha256=sha(recipe),
                          manifest_sha256=sha((target / 'fighters.json').read_bytes()),
                          donor=donor, source_mode='skin' if skin else 'fighter',
                          imported_as='outfit' if as_skin else 'fighter', substitutions=unsupported,
                          source_bytes=sum(e['result_size'] for e in entries))
    return target, unsupported


def write_zip(folder, output):
    with zipfile.ZipFile(output, 'x') as bundle:
        for file in sorted(folder.iterdir()):
            info = zipfile.ZipInfo(folder.name + '/' + file.name)
            with file.open('rb') as incoming, bundle.open(info, 'w') as entry:
                while block := incoming.read(1024**2):
                    entry.write(block)
