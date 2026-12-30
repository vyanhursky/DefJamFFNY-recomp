"""Retiming for an existing authored intro or victory mouth."""
from copy import deepcopy
import hashlib
import json

from fighter_animation import require
from fighter_behavior_files import unique_object
from fighter_caf_mouth import JAW_DESTINATION, jaw_leaf, phoneme_guide
from fighter_cinematic_graphs import AUTHORED
from mods import ordinary_path


def retime(graph, voice, cues, events):
    require(graph['format'] == AUTHORED and graph['layout'] in ('intro', 'single-camera')
            and graph['bone_count'] == 94, 'Mouth retiming requires an authored intro or victory on the reviewed 94-bone rig')
    role = 'intro' if graph['layout'] == 'intro' else 'extro'
    speech = [tick for tick, payload in events if payload == [59 if role == 'intro' else 60, [0]]]
    require(len(speech) == 1, 'Mouth retiming needs exactly one verified speech start')
    result = deepcopy(graph)
    face = result['members']['_f.o']
    pose = face['pose']
    require(pose['time_scale'] in (29, 30) and len(pose['children']) == 2
            and [leaf.get('selector') for leaf in pose['children']] == [0, 1]
            and all(leaf.get('kind') == 25 for leaf in pose['children']),
            'Mouth retiming requires the existing expression and lip palettes')
    rotation = face['rotation']
    require(rotation['duration_ticks'] == pose['duration_ticks'] and rotation['time_scale'] == pose['time_scale'],
            'Mouth palettes and jaw must share a clock')
    jaw = [i for i, leaf in enumerate(rotation['children'])
           if leaf.get('kind') == 13 and leaf.get('destinations') == [JAW_DESTINATION]]
    require(len(jaw) == 1, 'Mouth retiming requires one dedicated jaw channel')
    mouth = phoneme_guide(cues, voice, speech[0], pose['duration_ticks'], purpose=role)
    pose['children'][1].update(times=[tick for tick, _ in mouth['lips']],
                               samples=[sample for _, sample in mouth['lips']])
    rotation['children'][jaw[0]] = jaw_leaf(mouth['jaw'])
    return {'graph': result, 'voice_sha256': hashlib.sha256(voice).hexdigest(),
            'speech_tick': speech[0], 'duration_ticks': pose['duration_ticks'],
            'requires_native_compilation': True, 'native_playtest': False}


def retime_request(path, request, timelines):
    def read(file, limit):
        with ordinary_path(file).open('rb') as stream:
            raw = stream.read(limit + 1)
        require(0 < len(raw) <= limit, 'Mouth retiming input exceeds budget')
        return raw

    path = ordinary_path(path)
    require(type(request) is dict and request.keys() == {'format', 'graph', 'tags', 'voice', 'cues'}
            and request['format'] == 'fighter-cinematic-mouth-retiming-1', 'Unsupported mouth retiming request')

    def asset(name, limit):
        from fighter_behavior_files import file_spec
        from mods import safe_relative
        spec = request[name]
        file_spec(spec)
        raw = read(path.parent.joinpath(*safe_relative(spec['path'])), limit)
        require(hashlib.sha256(raw).hexdigest() == spec['sha256'], 'Mouth retiming input changed: ' + name)
        return raw

    graph = json.loads(asset('graph', 32 * 1024**2), object_pairs_hook=unique_object)
    tags = json.loads(asset('tags', 1024**2), object_pairs_hook=unique_object)
    voice = asset('voice', 8 * 1024**2)
    cues = json.loads(asset('cues', 1024**2), object_pairs_hook=unique_object)
    return retime(graph, voice, cues, timelines.library.compile(tags))
