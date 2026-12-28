"""Fighter package inventory, composition and whole-pack activation validation."""
import hashlib
from pathlib import Path

from mods import check, ordinary_path, safe_relative, file_lock, sha, ALLOWED, MAX_FILES
from safe_fs import ordinary_files
from fighter_build import document, compile_inputs, retail_catalog, write_preview
from fighter_registry import validate_pack
from fighter_presentation import prepare_portraits, prepare_language_screens
from fighter_caf import FORMAT as CAF_FORMAT

MANIFEST = 'fighters.json'
CAPABILITY = 'fighters-v1'
MAX_FILE = 64 * 1024**2
MAX_PACK = 512 * 1024**2


def descriptors(value):
    if isinstance(value, dict):
        if (set(value) == {'path', 'sha256'} or set(value) == {'path', 'sha256', 'format'}
                and value['format'] in ('wav-pcm16', 'ea-adpcm-r2')):
            yield value
        else:
            for item in value.values():
                yield from descriptors(item)
    elif isinstance(value, list):
        for item in value:
            yield from descriptors(item)


def inventory(folder, *, installed=None):
    """Only declared, hash-checked resource data and bounded README/LICENSE text."""
    folder = ordinary_path(folder)
    manifest, _ = document(ordinary_path(folder / MANIFEST))
    validate_pack(manifest)
    expected = {MANIFEST}
    hashes = {}
    resources = [*manifest['resources'], {'kind': 'hd-textures', 'source': manifest.get('hd_textures', {})}]
    for resource in resources:
        source = resource.get('source', {})
        declared = list(descriptors(source))
        if resource['kind'] == 'caf' and source.get('format') == CAF_FORMAT:
            descriptor = source['selection']
            recipe_path = ordinary_path(folder.joinpath(*safe_relative(descriptor['path'])))
            check(recipe_path.is_relative_to(folder), 'CAF recipe leaves its package')
            recipe, _ = document(recipe_path, 65536)
            with recipe_path.open('rb') as stream:
                recipe_raw = stream.read(65537)
            check(len(recipe_raw) <= 65536 and hashlib.sha256(recipe_raw).hexdigest() == descriptor['sha256'], 'CAF recipe hash differs')
            check(type(recipe) is dict, 'CAF recipe must be an object')
            from fighter_caf_extras import ATLASES
            outfits = recipe.get('outfits', [])
            check(type(outfits) is list and len(outfits) <= 2 and all(type(o) is dict for o in outfits), 'Invalid CAF outfit inventory')
            for outfit in [recipe, *outfits]:
                if 'face' in outfit:
                    check(type(outfit['face']) is dict and set(outfit['face'])=={'path','sha256'},'Invalid CAF face descriptor')
                    declared.append(outfit['face'])
                atlases = outfit.get('atlases', {})
                check(type(atlases) is dict and set(atlases) <= set(ATLASES), 'Invalid declared CAF atlas slots')
                for atlas in atlases.values():
                    check(type(atlas) is dict and set(atlas) == {'path', 'sha256'}, 'Invalid declared CAF atlas descriptor')
                    declared.append(atlas)
        for spec in declared:
            name = '/'.join(safe_relative(spec['path']))
            check(name != MANIFEST, 'Resource cannot alias the fighter manifest')
            check(name not in hashes or hashes[name] == spec['sha256'], 'Resource has conflicting hashes: ' + name)
            hashes[name] = spec['sha256']
            expected.add(name)
    used, actual, folded = 0, set(), set()
    for path, info in ordinary_files(folder):
        name = path.relative_to(folder).as_posix()
        safe_relative(name)
        check(name.casefold() not in folded, 'Case-colliding fighter package file: ' + name)
        folded.add(name.casefold())
        check(len(folded) <= MAX_FILES and path.suffix.lower() in ALLOWED | {'.bin', '.xsh', '.wav', '.elf', '.o'},
              'Unsupported fighter package file name or population: ' + name)
        documentation = '/' not in name and name.lower() in ('readme.md', 'readme.txt', 'license.md', 'license.txt')
        check(name in expected or documentation, 'Undeclared fighter package file: ' + name)
        size = info.st_size
        used += size
        check(0 < size <= (1024**2 if documentation else MAX_FILE) and used <= MAX_PACK, 'Fighter package exceeds byte budget')
        if name in hashes or installed is not None:
            digest = sha(path)
            if installed is not None:
                check(installed['files'].get(name) == digest,
                      'Fighter pack changed or is missing; restore or disable it: ' + folder.name)
            if name in hashes:
                check(digest == hashes[name], 'Fighter resource hash mismatch: ' + name)
        if documentation:
            path.read_text(encoding='utf-8')
        actual.add(name)
    check(expected <= actual, 'Fighter package is missing a declared resource')
    if installed is not None:
        check(actual == installed['files'].keys(), 'Fighter pack changed or is missing; restore or disable it: ' + folder.name)
    return manifest


def receipt(folder):
    manifest = inventory(folder)
    return {'capabilities': [CAPABILITY], 'texture_ids': [], 'wide_ids': [],
            'category': 'fighters', 'fighter_id': manifest['id'], 'fighter_version': manifest['version'],
            'fighter_count': len(manifest['fighters']), 'requires': manifest['requires']}


def enabled(state):
    value = state.get('fighters', [])
    check(isinstance(value, list) and len(value) <= 1024 and len(set(value)) == len(value), 'Invalid enabled fighter pack list')
    from fighter_registry import slug
    for identifier in value:
        slug(identifier)
    return value


def build(manager, state, *, ids=None, replacements=None, language=None, repair=False):
    """Validate all inputs before writing a cache; never change settings/saves."""
    ids = enabled(state) if ids is None else ids
    language = manager.input_path(language) if language else None
    replacements = replacements or {}
    paths, packs, sources = [], [], {}
    manager.progress('Checking Fighter package files')
    for identifier in sorted(ids):
        manager.cancelled()
        folder = replacements.get(identifier, manager.mods / identifier)
        saved = state['installed'].get(identifier)
        check(identifier in replacements or saved and CAPABILITY in saved['capabilities'],
              'Install the fighter pack before enabling it: ' + identifier)
        installed = saved if identifier not in replacements else None
        if installed is not None:
            check((folder / MANIFEST).is_file(), 'Fighter pack changed or is missing; restore or disable it: ' + identifier)
        pack = inventory(folder, installed=installed)
        check(pack['id'] == identifier, 'Fighter manifest identity differs from its installed folder')
        paths.append(folder / MANIFEST); packs.append(pack)
        # Installed hashes were freshly checked above, never trusted by mtime.
        # Replacements have no installed receipt yet and are hashed directly.
        from fighter_cache import inventory as cache_inventory
        sources[identifier] = saved['files'] if identifier not in replacements else cache_inventory(folder)
    import fighter_base
    sod = fighter_base.path(manager.game, 'assets/djv2.sod')
    catalog = retail_catalog(sod)
    from fighter_registry import resolve
    from fighter_bindings import seed, allocate
    snapshot = resolve(catalog.baseline(), packs)
    # Fighter numbers (handle, selection key, symbol) follow the enabled packs alone: the sorted
    # stable keys are numbered from the retail baseline. Two PCs with the same packs get the same
    # numbers, roster order and compiled files whatever their install history (D409).
    ledger = allocate(seed(catalog.db, catalog.source_sha256, catalog.rows), snapshot['fighters'], None)
    screens = fighter_base.path(manager.game, 'screens/screens.viv')
    composed = prepare_language_screens(screens, language) if language else None
    from fighter_cache import VerifiedCache, request
    with file_lock(manager.root / 'fighter-cache.lock'):
        verified = VerifiedCache(manager.root)
        manager.progress('Checking original Fighter inputs')
        key = request(manager.game, sources, packs, ledger, language, composed)
        try:
            cached = verified.read(key, snapshot['sha256'], ledger, progress=manager.progress)
        except (ValueError, FileNotFoundError, KeyError, TypeError):
            if not repair:
                raise
            cached = None
        if cached is not None:
            manager.progress('Reusing verified Fighter cache')
            return (*cached, composed)
        manager.progress('Compiling Fighter resources (cache miss)')
        data, report, resources = compile_inputs(sod, paths, packs, ledger, catalog=catalog, binding_window=True, game=manager.game)
        manager.cancelled()
        repair_options = {'repair': True} if repair else {}
        cache = Path(write_preview(data, report, resources, cache_root=manager.root / 'fighter-cache', **repair_options))
        presentation = prepare_portraits(screens, report, language=composed, resource_cache=cache,
                                         cache_root=manager.root / 'fighter-ui-cache', **repair_options)
        check(key == request(manager.game, sources, packs, ledger, language, composed),
              'Fighter composition inputs changed while compiling')
        verified.write(key, cache, report, presentation)
        return cache, report, presentation, composed


def candidate(manager, state, identifier, stage, new):
    """Validate inactive content with its dependencies; active updates also compose."""
    old = state['installed'].get(identifier, {})
    fighter = new and CAPABILITY in new.get('capabilities', [])
    if identifier in enabled(state):
        check(fighter, 'Disable this fighter pack before removing it or changing its category')
    if not fighter:
        check(CAPABILITY not in old.get('capabilities', []) or new is None,
              'Remove the fighter pack before replacing it with another mod category')
        return
    check(new['fighter_id'] == identifier and new['fighter_version'] == new['version'],
          'Fighter identity/version differs from its package receipt')
    ids, pending = set(), [identifier]
    while pending:
        item = pending.pop()
        if item in ids:
            continue
        ids.add(item)
        row = new if item == identifier else state['installed'].get(item)
        check(row and CAPABILITY in row.get('capabilities', []), 'Install required fighter dependency first: ' + item)
        pending.extend(row.get('requires', {}))
    if identifier in enabled(state):
        build(manager, state, replacements={identifier: stage})
    else:
        build(manager, state, ids=ids, replacements={identifier: stage})


def runtime_environment(cache, report, screens, language=None, *, ui_pack=None):
    environment = {'RECOMP_FIGHTER_NAMES': str(cache / 'fighter-names.bin'),
                   'RECOMP_FIGHTER_BINDINGS': str(cache / 'fighter-bindings.bin'),
                   'RECOMP_FIGHTER_RESEARCH_SOD': str(cache / 'assets/djv2.sod'),
                   'RECOMP_FIGHTER_RESEARCH_SCREENS': str(screens),
                   'RECOMP_FIGHTER_NAMES_PROBE': '1', 'RECOMP_FIGHTER_IMMUTABLE_REUSE': '1'}
    if report.get('binding_mode') == 'participant-window':
        environment['RECOMP_FIGHTER_WINDOW'] = str(cache / 'fighter-window.bin')
    if report.get('caf_fighters'):
        environment['RECOMP_FIGHTER_CAF'] = str(cache / 'fighter-caf.bin')
        environment['RECOMP_FIGHTER_CAF_SHA256'] = report['caf_sha256']
    if report.get('appearance_files'):
        for field, relative in [('MODELS', 'assets/v2ip.viv'), ('ENTITIES', 'assets/entity.xml'), ('CINEMATICS', 'assets/nis.viv')]:
            environment['RECOMP_FIGHTER_RESEARCH_' + field] = str(cache / relative)
            environment['RECOMP_FIGHTER_RESEARCH_' + field + '_SHA256'] = report['appearance_files'][relative]
    if report.get('behavior_files'):
        from fighter_behavior import environment as behavior_environment
        environment.update(behavior_environment(cache, report))
    if language:
        environment['RECOMP_FIGHTER_RESEARCH_LANGUAGE_BASE'] = language[1]['base_sha256']
        environment['RECOMP_FIGHTER_RESEARCH_SCREENS_SHA256'] = hashlib.sha256(screens.read_bytes()).hexdigest()
    if ui_pack is not None:
        environment['RECOMP_FIGHTER_UI_TEXTURE_PACK']=ui_pack.name
    return environment
