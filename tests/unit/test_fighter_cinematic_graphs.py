"""Invented full cinematic graphs: fresh storage and bounded role semantics."""
from copy import deepcopy
import hashlib
import pytest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"setup"))
from fighter_cinematic_graphs import CinematicGraphs,FORMAT,member_roles,read_cinematic
from fighter_animation_numeric import FORMAT as NUMERIC
from fighter_assets import AssetError
from fighter_face import FacePalettes
from fighter_elf import ModelError
from test_fighter_animation_graphs import graph_template,motion,RIG


def fixture():
    template=graph_template().template.index.model
    compiler=object.__new__(CinematicGraphs)
    compiler.attributes={0x3030301D,0x3030301E};compiler.controls={};compiler.headers={};compiler.envelopes={}
    for suffix,roles in member_roles('CE_0000').items():
        compiler.envelopes[suffix]=template
        for role in roles:
            kind=25 if suffix in ('_f.o','_h.o') else 18 if role=='rotation' else 20
            compiler.controls[suffix,role]={'parent':{0x3F23},'leaf':{kind:{0x3F23}},'padding':{0xEA}}
            if kind==20:compiler.headers[suffix,role,kind]={(0,0)}
    source=motion();members={}
    for suffix,roles in member_roles('CE_0000').items():
        members[suffix]={}
        for role in roles:
            if role=='pose':children=[]
            else:
                leaf=deepcopy(source['graphs']['body' if role=='rotation' else 'root']['children'][0])
                children=[{'format':NUMERIC,'kind':leaf['kind'],'keys':2,'block_shift':0,
                    'destinations':leaf['destinations'],'constant_destinations':[],
                    'coefficients':leaf['coefficients'],'blocks':[{'seeds':row,'deltas':[]} for row in leaf['samples']],
                    'static':[],'times':leaf['times'],'unused_header':[] if role=='rotation' else [0,0]}]
                if suffix not in ('.o','_f.o','_h.o') and role=='rotation':
                    children[0]['destinations']=[0];children[0]['coefficients']=children[0]['coefficients'][:1]
                    for block in children[0]['blocks']:block['seeds']=block['seeds'][:1]
            members[suffix][role]={'duration_ticks':91,'time_scale':29,'children':children}
    value={'format':FORMAT,'rig_sha256':RIG,'bone_count':2,'layout':'single-camera','members':members}
    hands=object.__new__(FacePalettes);hands.frame_counts=(32,32)
    return compiler,value,hands


def test_fresh_cinematic_rebuild_preserves_all_roles_and_explicit_empty_parents():
    compiler,value,hands=fixture()
    data,report=compiler.compose(value,'FV00000',RIG,2,hands)
    assert read_cinematic(data,'FV00000',RIG,2)==value
    assert report['members']==5 and report['hand_frames']==[0,0] and report['decoded_key_checks']>0
    assert data==compiler.compose(value,'FV00000',RIG,2,hands)[0]


@pytest.mark.parametrize('change',[
    lambda v:v.update(bone_count=True),
    lambda v:v.update(layout='arbitrary'),
    lambda v:v['members']['.o']['rotation']['children'][0]['destinations'].__setitem__(1,2),
    lambda v:v['members']['_EYE.o']['position']['children'][0]['destinations'].__setitem__(0,63),
    lambda v:v['members']['_TARGET.o']['position']['children'][0].update(unused_header=[255,255]),
    lambda v:v['members']['.o']['position'].update(time_scale=60),
    lambda v:v['members']['.o']['rotation']['children'][0]['blocks'][0]['seeds'][0].__setitem__(3,8192),
    lambda v:v['members']['_EYE.o']['position']['children'].append(deepcopy(v['members']['_EYE.o']['position']['children'][0])),
])
def test_full_cinematic_rejects_unproved_controls_and_output_escapes(change):
    compiler,value,hands=fixture();change(value)
    with pytest.raises(AssetError):compiler.compose(value,'FV00000',RIG,2,hands)


def authored_fixture():
    from fighter_cinematic_graphs import AUTHORED
    from test_fighter_animation_graphs import palettes

    compiler,value,hands=fixture()
    value['format']=AUTHORED
    compiler.controls['.o','rotation']['leaf'][13]={0x3F23}
    body=value['members']['.o']
    helper=motion()['graphs']['helper']['children'][0]
    helper['destinations']=[4,16]
    helper['coefficients']*=2
    helper['deltas'][0]*=2
    body['rotation']['children']=[helper]
    body['position']['children'][0]['destinations']=[20]
    face=value['members']['_f.o']
    face['pose']['children']=[motion()['graphs']['face']['children'][1]]
    face['rotation']=deepcopy(body['rotation'])
    hand=value['members']['_h.o']
    hand['pose']['children']=[motion()['graphs']['hands']['children'][0]]
    hand['rotation']=deepcopy(body['rotation'])
    face_context=palettes()
    hands.palettes=face_context.palettes
    actors=((RIG,face_context),)
    return compiler,value,hands,actors


def test_authored_body_face_hands_and_non_root_translation_round_trip():
    compiler,value,hands,actors=authored_fixture()
    data,report=compiler.compose(value,'FV00000',RIG,2,hands,actors=actors)
    assert read_cinematic(data,'FV00000',RIG,2,authored=True)==value
    assert report['face_frames']==[0,2] and report['hand_frames']==[2,0]
    assert report['caf_profile']==3 and report['rig_sha256s']==[RIG]


def test_authored_created_fighter_seals_both_verified_rig_contexts():
    compiler,value,hands,actors=authored_fixture()
    other='1'*64
    actors=(*actors,(other,actors[0][1]))
    _,report=compiler.compose(value,'FV00000',RIG,2,hands,actors=actors,created=True)
    assert report['caf_profile']==4 and report['rig_sha256s']==[other,RIG]
    assert report['rig_sha256']==other


@pytest.mark.parametrize('mutate,match',[
    (lambda m:m['.o']['rotation']['children'][0].update(destinations=[4,28]),'integer'),
    (lambda m:m['.o']['rotation']['children'][0].update(bits=4),'delta width'),
    (lambda m:m['.o']['rotation']['children'][0]['coefficients'][3].__setitem__(2,0),'invalid norm'),
    (lambda m:m['.o']['position']['children'][0].update(destinations=[16]),'semantic output'),
    (lambda m:m['_f.o']['pose']['children'][0].update(samples=[0,2,0]),'capacity'),
])
def test_authored_channels_are_checked_against_the_actual_actor(mutate,match):
    compiler,value,hands,actors=authored_fixture()
    mutate(value['members'])
    with pytest.raises((AssetError,ModelError),match=match):
        compiler.compose(value,'FV00000',RIG,2,hands,actors=actors)


def test_original_float_samples_compile_to_native_transforms():
    from fighter_animation_quaternions import SEED_SCALE
    from fighter_animation_scalars import f32

    compiler,value,hands,actors=authored_fixture()
    body=value['members']['.o']
    body['rotation']['children']=[{'kind':'quaternion-samples','destinations':[0,1],
                                  'times':[0,20],'samples':[
                                      [[0,0,0,1],[0,0,0,1]],[[0,0,1,0],[0,0,0,-1]]]}]
    body['position']['children']=[{'kind':'translation-samples','destinations':[1],
                                  'times':[0,20],'samples':[[[0,3,-4]],[[1,3,-2]]]}]
    data,_=compiler.compose(value,'FV00000',RIG,2,hands,actors=actors)
    result=read_cinematic(data,'FV00000',RIG,2,authored=True)['members']['.o']
    rotation=result['rotation']['children'][0]
    assert rotation['kind']==18 and rotation['times']==[20]
    seed=rotation['blocks'][1]['seeds']
    assert [f32(f32(SEED_SCALE*v)-1) for v in seed[0]]==pytest.approx([0,0,1,0],abs=.00025)
    assert seed[1]==rotation['blocks'][0]['seeds'][1]
    position=result['position']['children'][0]
    assert position['kind']==20 and position['times']==[20] and position['destinations']==[20]
    assert position['coefficients'][0]['base']==[0,3,-4]
    assert position['blocks'][1]['seeds']==[[65535,0,65535]]


@pytest.mark.parametrize(('member', 'record'), [
    ('FI000001_EYE', 'CAM_EYEp1'),
    ('FI000002_TARGET', 'CAM_TARGETp2'),
    ('CI_123A1_EYE', 'CAM_EYEp1'),
    ('CE_0001_TARGET', 'CAM_TARGET'),
    ('FV00002_EYE', 'CAM_EYE'),
    ('B00001_TARGET', 'CAM_TARGET'),
    ('FV00002', 'FV00002'),
])
def test_camera_role_is_independent_of_the_cinematic_id(member, record):
    from fighter_cinematic_graphs import record_token
    assert record_token(member) == record


@pytest.mark.parametrize('assigned', ['FV00001', 'FV00002', 'B00001', 'B00002'])
def test_single_camera_records_are_emitted_without_player_indices(assigned):
    from fighter_animation import AnimationEnvelope, AnimationIndex
    from fighter_archive import Archive
    from fighter_assets import unpack

    compiler, value, hands = fixture()
    data, _ = compiler.compose(value, assigned, RIG, 2, hands)
    assert read_cinematic(data, assigned, RIG, 2) == value
    bank = Archive(data)
    for role in ('EYE', 'TARGET'):
        envelope = AnimationEnvelope.from_model(unpack(bank.read(f'{assigned}_{role}.o')))
        assert AnimationIndex(envelope).names == [f'CAM_{role}_s', f'CAM_{role}_t']
