import hashlib
import json
import os
import struct
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'setup'))
from fighter_studio_import import apply_delta, gameplay_components, write_zip
from fighter_registry import components
from test_fighter_packages import archive, manager
from test_fighter_native import pack


def hash_bytes(data):
    return hashlib.sha256(data).digest()


def test_delta_validates_and_reconstructs_copy_literal_copy():
    source, result = b'abcxyz', b'abc-xyz'
    original_hash, result_hash = hash_bytes(source), hash_bytes(result)
    header = b'FFDL\x01\0\0\0' + original_hash + result_hash + struct.pack('<I', len(result))
    patch = (header + b'\x01' + struct.pack('<II', 0, 3) + b'\x02' + struct.pack('<I', 1) + b'-'
             + b'\x01' + struct.pack('<II', 3, 3))
    declaration = dict(original_sha256=original_hash.hex(), result_sha256=result_hash.hex(), result_size=len(result))
    assert apply_delta(source, patch, declaration) == result
    with pytest.raises(ValueError, match='Retail donor member hash'):
        apply_delta(b'abcdef', patch, declaration)
    with pytest.raises(ValueError, match='out of bounds'):
        apply_delta(source, patch[:-8] + struct.pack('<II', 4, 3), declaration)
    with pytest.raises(ValueError, match='failed its hash'):
        apply_delta(source, patch.replace(b'-', b'+'), declaration)


def test_raw_toughness_and_menu_display_are_separate():
    raw = dict(upper=8, lower=7, speed=9, toughness=15, health=9, grapple=0, charisma=10)
    op = {'gameplay': {'version': 1, 'stats': raw, 'blazins': [39, 4, 39, 39]}}
    mapped, fallback = gameplay_components(op, False)
    components(mapped)
    assert mapped['battle_stats']['values']['toughness'] == 15
    assert mapped['battle_stats']['bars'] == dict(upper=40, lower=35, speed=45, toughness=50, health=45, charisma=50)
    assert not fallback and mapped['combat']['blazins'] == [39, 4, 39, 39]
    assert gameplay_components(op, True) == ({}, ['outfit battle stats', 'retail Blazin choices'])


def test_native_zip_has_one_root_and_never_overwrites(tmp_path):
    folder = tmp_path / 'studio-test'
    folder.mkdir()
    (folder / 'fighters.json').write_text('{}', encoding='utf-8')
    output = tmp_path / 'export.zip'
    write_zip(folder, output)
    with zipfile.ZipFile(output) as archive:
        assert archive.namelist() == ['studio-test/fighters.json']
    before = output.read_bytes()
    with pytest.raises(FileExistsError):
        write_zip(folder, output)
    assert output.read_bytes() == before


@pytest.mark.parametrize('change', [None, 'bytes', 'mode', 'archive', 'receipt', 'roster', 'language', 'unaccepted', 'cancel'])
def test_checked_conversion_is_reused_only_with_valid_matching_inputs(manager, tmp_path, monkeypatch, change):
    import fighter_studio_import as studio

    source = tmp_path / 'studio'
    source.mkdir()
    asset = source / 'model.ffdelta'
    asset.write_bytes(b'first')
    conversions = []

    def convert(selected, work, game, *, donor_fallback, standalone, describe, provenance, **kwargs):
        conversions.append(standalone)
        warnings = ['Taunt limit'] if change == 'unaccepted' else []
        if warnings and not donor_fallback:
            raise ValueError('Accept changes before importing')
        folder = work / 'alpha'
        folder.mkdir()
        raw = json.dumps(pack()).encode()
        (folder / 'fighters.json').write_bytes(raw)
        provenance.update(pack='alpha', manifest_sha256=studio.sha(raw), substitutions=warnings)
        return folder, warnings

    monkeypatch.setattr(studio, 'stage_fighter', convert)
    manager.import_studio(source, preview=True)
    assert conversions == [False]
    assert not manager.state()['installed']
    if change == 'bytes':
        stamp = asset.stat()
        asset.write_bytes(b'other')
        os.utime(asset, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    elif change in ('archive', 'receipt'):
        suffix = 'zip' if change == 'archive' else 'json'
        (manager.staging / ('studio-preview.' + suffix)).write_bytes(b'changed')
    elif change == 'roster':
        manager.install_local(archive(tmp_path, pack('beta')))
        manager.activate_fighter('beta', True)
    elif change == 'language':
        manager.language = tmp_path / 'language'
        manager.language.mkdir()
    if change == 'unaccepted':
        with pytest.raises(ValueError, match='Accept changes'):
            manager.import_studio(source)
        assert not manager.state()['installed']
    elif change == 'cancel':
        manager.cancel_file = tmp_path / 'cancel'
        manager.cancel_file.touch()
        with pytest.raises(ValueError, match='cancelled'):
            manager.import_studio(source)
        assert not manager.state()['installed']
    else:
        manager.import_studio(source, standalone=change == 'mode')
        assert 'alpha' in manager.state()['installed']
    assert len(conversions) == (1 if change in (None, 'cancel') else 2)

@pytest.mark.parametrize('field,value', [
    ('styles', ['B', 'B']), ('styles', ['unknown']), ('styles', [[]]),
    ('blazins', [0, 1, 2, 82]), ('blazins', [0, 1, True, 3])
])
def test_invalid_gameplay_is_never_a_fallback(field, value):
    with pytest.raises(ValueError, match='Invalid Studio'):
        gameplay_components({'gameplay': {'version': 1, field: value}}, False)


def test_expanded_taunt_bank_is_rejected_above_online_limit(tmp_path):
    from fighter_studio_import import voice_source
    voice = dict(mode='own', lines={'taunt': ['voice/a.sch'] * 8})
    with pytest.raises(ValueError, match='taunt'):
        voice_source(tmp_path, tmp_path, tmp_path, {'gameplay': {'voice': voice}}, {}, lambda: None, losses=[])


def test_special_core_uses_the_same_verified_audio_checks(tmp_path, monkeypatch):
    import fighter_studio_import as studio
    op = {'template_fe_id': 58, 'gameplay': {'voice': {'mode': 'own', 'lines': {}}}}
    donor = {'native_binding': {'core_id': 1}, 'fields': {'SpeechId': {'word': 28}}}
    monkeypatch.setattr(studio.fighter_base, 'path', lambda *args: tmp_path / 'speech2.viv')
    monkeypatch.setattr(studio, 'bounded', lambda *args: b'invalid')
    with pytest.raises(ValueError, match='Retail speech archive hash differs'):
        studio.voice_source(tmp_path, tmp_path, tmp_path, op, donor, lambda: None, losses=[])


def test_preview_distinguishes_voice_loss_from_inherited_stats():
    from fighter_studio_import import import_details
    op = dict(name='Diddy', gameplay={'voice': {'mode': 'own'}})
    rows = list(import_details(op, 'retail/crow', False, True, None, {}, 'Reason.'))
    assert rows == ['Diddy - Separate roster entry',
                    'Voice change - No custom clips will play. Uses the original audio settings for Crow. Reason.',
                    'From the mod - model and textures, portrait',
                    'From Crow by default - stats, fighting styles, Blazin moves']


def test_preview_lists_combat_choices_and_retained_voice():
    from fighter_studio_import import import_details
    op = dict(name='Example', gameplay=dict(styles=['B'], blazins=[1, 2, 3, 4], stats={}, bars={}))
    rows = list(import_details(op, 'retail/crow', False, False, True, {'battle_stats': {}}, None))
    assert rows[1].startswith('Fighting styles - ')
    assert rows[2].startswith('Blazin moves - ')
    assert 'custom voice clips, stats and menu bars' in rows[3]
    assert rows[4] == 'From Crow by default - portrait'


def test_voice_overflow_uses_pack_order_and_independent_event_slots():
    from fighter_studio_import import map_voice_group
    losses = []
    assert map_voice_group('taunt', list('abcdef'), [3, 5, 7, 9], losses) == dict(zip([3, 5, 7, 9], 'abcd'))
    assert map_voice_group('weapon', ['a'], [], losses) == {}
    assert map_voice_group('crowd', ['b', 'c'], [1, 5, 8], losses) == {1: 'b', 5: 'c', 8: 'b'}
    assert map_voice_group('special', [], [1], losses) == {}
    assert losses == ['taunt clips kept 4 of 6', 'weapon clips kept 0 of 1']


@pytest.mark.parametrize('selection', [60, 61, 62])
def test_voice_no_verified_bank_keeps_original_settings(tmp_path, selection):
    from fighter_studio_import import voice_source, VoiceNeedsFallback
    op = {'template_fe_id': selection, 'gameplay': {'voice': {'mode': 'own', 'lines': {}}}}
    row = {'native_binding': {'core_id': 68}, 'fields': {'SpeechId': {'word': 999}}}
    with pytest.raises(VoiceNeedsFallback, match='no verified voice bank'):
        voice_source(tmp_path, tmp_path, tmp_path, op, row, lambda: None, losses=[])
    assert not list(tmp_path.iterdir())


def test_partial_voice_preview_explains_loss_without_claiming_full_replacement():
    from fighter_studio_import import import_details
    rows = list(import_details(dict(name='Example'), 'retail/rome', False, False, True, {}, None,
                               ['weapon clips kept 0 of 2', 'taunt clips kept 4 of 6']))
    assert 'weapon clips kept 0 of 2' in rows[1] and 'taunt clips kept 4 of 6' in rows[1]
    assert 'first clips in pack order' in rows[1]
    assert 'custom voice clips' in rows[2]


def test_studio_art_feeds_standard_and_team_templates(tmp_path):
    from fighter_studio_import import portrait_images
    art = tmp_path / 'art'
    art.mkdir()
    target = tmp_path / 'native'
    target.mkdir()
    for name in ['head', 'body', 'name']:
        (art / (name + '.png')).write_bytes(name.encode())
    roles = portrait_images(tmp_path, target)
    assert roles['team_portrait'] == roles['selector']
    assert roles['team_icon'] == roles['icon'] == roles['loading'] == roles['grid_selected']
    assert roles['titlecard']['path'] == 'name.png'
    assert 'team_icon_selected' not in roles  # Renderer derives the muted picked state.
    assert len(list(target.iterdir())) == 3


def test_outfit_keeps_parent_and_independent_keeps_studio_choices():
    game = dict(version=1, styles=['K','B','W'], blazins=[17,9,11,5])
    op = {'gameplay':game}
    assert gameplay_components(op, True) == ({}, ['style combination', 'retail Blazin choices'])
    own, warnings = gameplay_components(op, False)
    assert not warnings
    assert own['combat'] == dict(styles=game['styles'], blazins=game['blazins'])


def test_outfit_does_not_write_unused_custom_audio(tmp_path):
    from fighter_studio_import import voice_source, VoiceNeedsFallback
    op = {'gameplay':{'voice':dict(mode='own', lines={})}}
    with pytest.raises(VoiceNeedsFallback, match='Independent fighter'):
        voice_source(tmp_path, tmp_path, tmp_path, op, {}, lambda: None, losses=[], outfit=True)
    assert not list(tmp_path.iterdir())
