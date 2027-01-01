#!/usr/bin/env python3
"""Stage the private V4 runtime using locally supplied, verified inputs.

Only the last atomic selector write activates a completed generation. This
installer never launches the game, supplies input, or operates on stock saves.
"""
import argparse
import json
import mmap
import os
from pathlib import Path
import secrets
import stat
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

from campaign_slots import atomic, exclusive, locked, sync_directory
from djtt_native_runtime import SCHEMA, require
from djtt_native_setup_assets import patch_archive as setup_archive
from djtt_native_shared_phone_assets import patch_archive as phone_archive
from djtt_native_profile_choice_assets import patch_archive as profile_archive
from djtt_native_session_data import hexfield
from djtt_story_campaign import digest, json_bytes
from djtt_story_campaign_native import native_processes
from hd_assets import archive_entries


def stage_style_movies(host, overlay):
    """Expose the five stock previews at the loose paths the guest requests."""
    names = {f'assets/movies/style{style:02d}.mad' for style in range(1, 6)}
    archive = (host/'movies/movies.viv').resolve(strict=True)
    require(archive.is_relative_to(host), 'native preview archive escapes host')
    movies = {}
    with archive.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for name, raw in archive_entries(data):
            if name in names:
                require(name not in movies and raw[:4] == b'MADk', 'native style preview member differs')
                movies[name] = raw
    require(movies.keys() == names, 'missing original style preview')
    directory = overlay/'assets/movies'
    directory.mkdir(exist_ok=True)
    require(not directory.is_symlink(), 'native preview directory follows a symlink')
    for name, raw in sorted(movies.items()):
        exclusive(overlay/name, raw)
    sync_directory(directory)
    return {name: digest(raw) for name, raw in sorted(movies.items())}


def _child(root, relative, *, leaf_file=False):
    """Check existing writable components, including dangling links/reparse points."""
    path = root
    for i, part in enumerate(relative.parts):
        require(part not in ('', '.', '..', relative.anchor), 'invalid native install path component')
        path = path / part
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        expected = stat.S_ISREG if leaf_file and i == len(relative.parts)-1 else stat.S_ISDIR
        require(expected(info.st_mode) and not (
            getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)
        ), 'native runtime install traverses symlink, reparse point or unexpected file')
    return path


def _previous(root, data):
    selector = _child(root, Path('runtime.ini'), leaf_file=True)
    legacy = _child(root, Path('runtime.json'), leaf_file=True)
    if selector.is_file():
        raw = selector.read_text(encoding='utf-8')
        rows = [line.split('=', 1) for line in raw.splitlines()]
        require(all(len(row) == 2 for row in rows), 'native runtime selector differs')
        fields = dict(rows)
        require(len(fields) == len(rows) and fields.get('schema') == SCHEMA
                and hexfield(fields.get('bank'), 16), 'native runtime selector owner differs')
        path = Path(fields.get('config', ''))
        require(path.is_absolute() and path.is_relative_to(root), 'native runtime config is outside campaign root')
        rel = path.relative_to(root)
        require(rel == Path('runtime.json') or (
            len(rel.parts) == 3 and rel.parts[0] == 'versions' and
            hexfield(rel.parts[1], 32) and rel.parts[2] == 'runtime.json'
        ), 'native runtime config generation differs')
        legacy = _child(root, rel, leaf_file=True)
    elif not legacy.is_file():
        return None
    else:
        fields = None
    previous = json.loads(legacy.read_bytes())
    require(type(previous) is dict and previous.get('schema') == SCHEMA
            and previous.get('data_root') == str(data) and hexfield(previous.get('bank'), 16)
            and (fields is None or fields['bank'] == previous['bank']), 'native runtime prior config owner or bank differs')
    return previous['bank']


BANK_OWNER_SCHEMA = 'djtt-bank-owner-1'


def _owned_bank(root, data):
    """Recover an established campaign bank independently of its launch selector."""
    path = _child(root, Path('bank-owner.json'), leaf_file=True)
    configured = _previous(root, data)
    candidates = {configured} if configured else set()
    if path.is_file():
        owner = json.loads(path.read_bytes())
        require(type(owner) is dict and set(owner) == {'schema', 'campaign', 'bank'}
                and owner['schema'] == BANK_OWNER_SCHEMA and owner['campaign'] == 'djtt'
                and hexfield(owner['bank'], 16), 'native runtime bank ownership record differs')
        candidates.add(owner['bank'])

    versions = _child(root, Path('versions'))
    if versions.is_dir():
        for generation in versions.iterdir():
            if not hexfield(generation.name, 32):
                continue
            rel = generation.relative_to(root)
            proof = _child(root, rel/'install.json', leaf_file=True)
            selector = _child(root, rel/'selector.ini', leaf_file=True)
            if not proof.is_file() or not selector.is_file():
                continue
            # A generated but never enabled overlay can outlive the bank it
            # was prepared for. Only activated installations corroborate it.
            installed = json.loads(proof.read_bytes())
            require(type(installed) is dict and installed.get('schema') == SCHEMA
                    and type(installed.get('enabled')) is bool,
                    'native runtime generation install proof differs')
            if not installed['enabled']:
                continue
            config = _child(root, rel/'runtime.json', leaf_file=True)
            previous = json.loads(config.read_bytes())
            require(type(previous) is dict and previous.get('schema') == SCHEMA
                    and previous.get('data_root') == str(data) and hexfield(previous.get('bank'), 16),
                    'native runtime generation bank ownership differs')
            candidates.add(previous['bank'])

    candidates.update(_journal_banks(root, data))
    require(len(candidates) <= 1, 'conflicting native campaign bank ownership requires explicit recovery')
    if candidates:
        return candidates.pop()
    for key in ('characters', 'library', 'transactions', 'initial-saves', 'crib-saves', 'settlements'):
        directory = _child(root, Path(key))
        require(not directory.is_dir() or not any(directory.iterdir()),
                'existing native campaign storage has no verified bank owner')
    return None


def _journal_banks(root, data):
    """Check durable journal identities before creating or activating a bank."""
    from djtt_native_save_journal import SCHEMA as JOURNAL_SCHEMA
    import djtt_owned_crib_save as crib
    import djtt_owned_initial as initial
    import djtt_owned_settlement as settlement

    journals = {
        'characters': (JOURNAL_SCHEMA,),
        'transactions': (JOURNAL_SCHEMA,),
        'initial-saves/intents': (initial.SCHEMA, initial.BOUND_SCHEMA),
        'crib-saves/intents': (crib.SCHEMA, crib.DURABLE_SCHEMA, crib.BOUND_SCHEMA),
        'settlements/intents': (settlement.SCHEMA, settlement.CHECKED_SCHEMA),
    }
    banks = set()
    for name, schemas in journals.items():
        directory = _child(root, Path(name))
        for entry in directory.glob('*.json'):
            record = _child(root, entry.relative_to(root), leaf_file=True)
            row = json.loads(record.read_bytes())
            require(type(row) is dict and row.get('schema') in schemas
                    and row.get('campaign', 'djtt' if name.endswith('/intents') else None) == 'djtt'
                    and hexfield(row.get('bank'), 16),
                    'native campaign journal bank identity differs')
            if name == 'transactions':
                require(row.pop('operation', None) == record.stem,
                        'native campaign transaction filename differs')
            if name != 'characters':
                require(digest(json_bytes(row)) == record.stem, 'native campaign intent bank identity differs')
            banks.add(row['bank'])
    for bank in banks:
        _, _, marker = _bank_paths(data, bank)
        require(marker.is_file(), 'native campaign journal has no established bank marker')
    return banks


def _bank_owner(bank):
    return json_bytes(dict(schema=BANK_OWNER_SCHEMA,campaign='djtt',bank=bank))


def _bank_paths(data, bank):
    bank_rel = Path('save/UserData/CampaignScopes') / bank
    user = _child(data, bank_rel / '45410049')
    title = _child(data, Path('save/TitleData/CampaignScopes') / bank / '45410049')
    marker = _child(data, bank_rel / 'campaign.ready', leaf_file=True)
    if marker.is_file():
        require(marker.read_bytes() == (bank+'\n').encode('ascii'), 'native campaign bank marker differs')
    return user, title, marker


def _local_dir(path):
    p = Path(path).resolve(strict=True)
    require(p.is_dir(), 'native runtime source directory differs')
    return p


def _ini_bytes(values):
    require(all(v and not any(c in v for c in '\r\n\x00') for v in values.values()), 'invalid native runtime selector value')
    return ''.join(k+'='+v+'\n' for k, v in values.items()).encode('utf-8')


def install(*, data_root, host, elf, assets, narration_scenes, narration_voices, python,
            enable=False, named_map=False, iso_manifest=None, physical_venues=False):
    require(named_map and iso_manifest is not None, 'installed native New requires the V4 named Map and verified PSP dump manifest')
    data, host, assets = map(_local_dir, (data_root, host, assets))
    scenes, voices = map(_local_dir, (narration_scenes, narration_voices))
    iso_manifest, elf = (Path(p).resolve(strict=True) for p in (iso_manifest, elf))
    require(elf.is_file() and iso_manifest.is_file(), 'native runtime source file differs')
    interpreter = Path(python).absolute()
    require(interpreter.is_file() and os.access(interpreter, os.X_OK), 'native runtime interpreter is missing or not executable')
    worker = Path(__file__).resolve().with_name('djtt_native_runtime.py')
    require(worker.is_file(), 'native runtime worker is missing')
    require(not native_processes(), 'another native game is running; installation must wait')

    root = _child(data, Path('campaigns/djtt'))
    versions = _child(root, Path('versions'))
    lock = _child(root, Path('.runtime.lock'), leaf_file=True)
    selector = _child(root, Path('runtime.ini' if enable else 'runtime.ini.prepared'), leaf_file=True)
    # Validate the inherited bank and all its existing parents before mkdir.
    previous = _owned_bank(root, data)
    bank = previous or secrets.token_hex(8)
    _bank_paths(data, bank)
    root.mkdir(parents=True, exist_ok=True)
    with locked(lock):
        require(_owned_bank(root, data) == previous, 'active generation changed; retry native install')
        user, title, marker = _bank_paths(data, bank)

        from djtt_native_named_map_assets import patch_archive as named_archive
        from djtt_native_initial_assets import patch_archive as initial_archive
        from djtt_native_results_assets import patch_archive as results_archive
        from djtt_native_gym_assets import patch_archive as gym_archive

        raw = (host/'screens/screens.viv').read_bytes()
        frontend, named = named_archive(raw, (host/'assets/v2bg.viv').read_bytes(), assets.parents[2], iso_manifest)
        blob, setup = setup_archive(frontend, (assets/'maestro/venue_id.xml').read_bytes(), continue_gate=True, profile_first=True)
        blob, profile = profile_archive(blob)
        blob, phone = phone_archive(blob, assets=assets)
        phone['native_named_map'] = named
        blob, initial = initial_archive(blob, final_save=True)
        phone['initial_save_crib'] = initial
        prior_phone = digest(blob)
        blob, results = results_archive(blob)
        blob, gym = gym_archive(blob)
        phone.update(before_owned_results_archive_sha256=prior_phone, patched_archive_sha256=digest(blob),
                     owned_results=results, owned_gym=gym, native_venue_descriptions='ffny-en-1',
                     native_result_awards='saved-wallet-1')
        from djtt_native_named_map_data import IDENTITY, POLICY
        require(named.get('policy') == POLICY and named.get('identity_sha256') == IDENTITY, 'native V4 named Map recipe provenance differs')

        versions.mkdir(exist_ok=True)
        generation = versions/secrets.token_hex(16)
        overlay = generation/'extracted'
        screens = overlay/'screens'
        physical_pack = None
        if physical_venues:
            from djtt_venue_staten_island_pack import INSTALLED_RECEIPT, RUNTIME_FILES, write_venue_overlay
            write_venue_overlay(host, assets.parents[2], iso_manifest, overlay, installed_screens=blob)
            # The shared writer may link unchanged resources. Keep the installed
            # runtime's original restriction on every passthrough target.
            for relative in overlay.rglob('*'):
                if relative.is_symlink():
                    require(relative.resolve(strict=True).is_relative_to(host),
                            'native overlay source escapes host')
            files = {}
            parents = set()
            for name in RUNTIME_FILES:
                payload = _child(overlay, Path(name), leaf_file=True)
                with payload.open('r+b') as stream:
                    files[name] = digest(stream.read())
                    os.fsync(stream.fileno())
                parents.add(payload.parent)
            for parent in sorted(parents - {overlay}):
                sync_directory(parent)
            receipt = (INSTALLED_RECEIPT + ''.join(f'{value}\n' for value in files.values())).encode('ascii')
            exclusive(overlay/'djtt-venue-runtime-5.txt', receipt)
            physical_pack = dict(sha256=digest(receipt), files=files)
        else:
            screens.mkdir(parents=True, exist_ok=False)
            (overlay/'assets').mkdir()
            # Only direct, existing stock entries inside the verified host tree.
            for directory, destination, skip in ((host, overlay, {'assets','screens'}),
                    (host/'screens', screens, {'screens.viv'}), (host/'assets', overlay/'assets', {'movies'})):
                for source in directory.iterdir():
                    if source.name not in skip:
                        resolved = source.resolve(strict=True)
                        require(resolved.is_relative_to(host), 'native overlay source escapes host')
                        (destination/source.name).symlink_to(resolved, target_is_directory=resolved.is_dir())
            exclusive(screens/'screens.viv', blob)
        style_movies = stage_style_movies(host, overlay)
        sync_directory(overlay)

        config = dict(schema=SCHEMA, data_root=str(data), bank=bank, host=str(host),
                      elf=str(elf), assets=str(assets), phone_asset=phone,
                      narration_scenes=str(scenes), narration_voices=str(voices), profile_first=True)
        configfile = generation/'runtime.json'
        values = dict(schema=SCHEMA, python=str(interpreter), worker=str(worker), config=str(configfile),
                      overlay=str(overlay), bank=bank, screens_sha256=digest(blob))
        if 'phone_movie' in phone:
            values['phone_movie'] = phone['phone_movie']
        if physical_pack is not None:
            config['venue_pack_sha256'] = values['venue_pack_sha256'] = physical_pack['sha256']
        ini = _ini_bytes(values)
        proof = dict(schema=SCHEMA, original_archive_sha256=digest(raw), installed_archive_sha256=digest(blob),
                     setup=setup, profile=profile, phone=phone, style_movies=style_movies, enabled=enable, stock_saves_untouched=True,
                     native_map_qualified=False, native_shops_qualified=False, native_fights_qualified=False)
        if physical_pack is not None:
            proof['venue_pack'] = physical_pack
        exclusive(configfile, json_bytes(config))
        exclusive(generation/'install.json', json_bytes(proof))
        exclusive(generation/'selector.ini', ini)
        sync_directory(generation)
        sync_directory(versions)
        if enable:
            # Preparation never creates or edits a bank. The selector is
            # published after the scoped roots and ownership marker exist.
            user, title, marker = _bank_paths(data, bank)
            user.mkdir(parents=True, exist_ok=True)
            title.mkdir(parents=True, exist_ok=True)
            exclusive(marker, (bank+'\n').encode('ascii'))
        exclusive(root/'bank-owner.json', _bank_owner(bank))
        atomic(selector, ini)
        return dict(config=str(configfile), ini=str(selector), bank=bank, generation=generation.name,
                    scope='New/Continue/save integration gate; not a full playable expansion')


def prepare(data, host, source, ffmpeg):
    """Build private media before publishing a new runtime generation."""
    from djtt_narration_scene import build as scenes
    from djtt_narration_voice import build as voices
    import unicorn
    import elftools

    usr = source / 'PSP_GAME/USRDIR'
    elf = source / 'PSP_GAME/SYSDIR/BOOT.BIN'
    media = _child(data, Path('campaigns/djtt/media') / secrets.token_hex(16))
    scenes(SimpleNamespace(elf=elf, assets=usr/'assets', work=media/'scenes'))
    voices(SimpleNamespace(elf=elf, usrdir=usr, ffmpeg=ffmpeg, work=media/'voices'))
    install(data_root=data, host=host, elf=elf, assets=usr/'assets',
            narration_scenes=media/'scenes', narration_voices=media/'voices',
            python=sys.executable, named_map=True, iso_manifest=source/'iso.json',
            physical_venues=True, enable=True)


def main():
    if sys.argv[1:2] == ['prepare']:
        p = argparse.ArgumentParser()
        for name in ('data', 'host', 'source', 'ffmpeg'):
            p.add_argument(name, type=Path)
        prepare(**vars(p.parse_args(sys.argv[2:])))
        return
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('data-root', 'host', 'elf', 'assets', 'narration-scenes', 'narration-voices'):
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--python', type=Path, default=Path(sys.executable))
    p.add_argument('--named-map', action='store_true')
    p.add_argument('--iso-manifest', type=Path)
    p.add_argument('--enable', action='store_true')
    p.add_argument('--physical-venues', action='store_true')
    print(json.dumps(install(**vars(p.parse_args())), indent=2))


if __name__ == '__main__':
    main()
