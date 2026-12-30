"""Retiming changes only the owned jaw and lip channels on the dialogue clock."""
from copy import deepcopy
import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'setup'))
from fighter_caf_mouth import JAW_DESTINATION, jaw_leaf
from fighter_cinematic_graphs import AUTHORED
from fighter_film_mouth import retime
from test_fighter_caf_mouth import wav


def source():
    face = {'pose': dict(duration_ticks=106, time_scale=30, children=[
                dict(kind=25, selector=0, times=[0, 106], samples=[2, 3]),
                dict(kind=25, selector=1, times=[0, 106], samples=[0, 0])]),
            'rotation': dict(duration_ticks=106, time_scale=30, children=[
                jaw_leaf([[0, 0.0], [106, 0.0]])])}
    return dict(format=AUTHORED, bone_count=94, layout='single-camera',
                members={'_f.o': face, '_h.o': {'pose': None}})


def performance():
    voice = wav(seconds=1)
    cues = dict(schema='fighter-speech-cues-1', source_sha256=hashlib.sha256(voice).hexdigest(),
                words=[{'phones': [{'phone': 'AA', 'start': .2, 'end': .4}]}])
    return voice, cues


def test_dialogue_time_replaces_dedicated_mouth_tracks_and_preserves_expression():
    graph = source()
    saved = deepcopy(graph)
    voice, cues = performance()
    result = retime(graph, voice, cues, [(2, [14, []]), (12, [60, [0]])])
    before, after = (value['members']['_f.o'] for value in (graph, result['graph']))
    assert graph == saved and result['voice_sha256'] == cues['source_sha256']
    assert result['speech_tick'] == 12 and result['requires_native_compilation']
    assert before['pose']['children'][0] == after['pose']['children'][0]
    lip = after['pose']['children'][1]
    assert lip['times'][:2] == [0, 23] and lip['samples'][:2] == [0, 3]
    assert after['rotation']['children'][0]['destinations'] == [JAW_DESTINATION]
    assert result['graph']['members']['_h.o'] == saved['members']['_h.o']


@pytest.mark.parametrize('events', [[], [(0, [59, [0]])], [(0, [60, [0]]), (1, [60, [0]])]])
def test_no_ambiguous_or_wrong_role_speech_start(events):
    voice, cues = performance()
    with pytest.raises(ValueError, match='one verified speech start'):
        retime(source(), voice, cues, events)


def test_stale_cues_and_shared_jaw_tracks_refuse_retiming():
    voice, cues = performance()
    events = [(12, [60, [0]])]
    with pytest.raises(ValueError, match='belong to another voice'):
        retime(source(), wav(seconds=.7), cues, events)
    graph = source()
    graph['members']['_f.o']['rotation']['children'][0]['destinations'].append(4)
    with pytest.raises(ValueError, match='dedicated jaw'):
        retime(graph, voice, cues, events)
