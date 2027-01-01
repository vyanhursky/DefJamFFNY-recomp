"""Explicit source-selected CAP compound2/3 round transport, DJNA6 only.

The original resolved lineup, all stages and actual winning result must replay.
Old SE6-only DJNA4 and ordinary DJNA5 retain their separate contracts.
"""
import re
from djtt_native_automatic import require
from djtt_native_story_next import HASH_KEYS
from djtt_story_rewards import read
from djtt_story_campaign import digest
POLICY='djtt-native-source-compound-cap-winning-next-6'


def request(*,profile,parent,event,stage,next_stage,stage_count,lineup,**hashes):
    require(all(type(v)is int for v in(profile,parent,event,stage,next_stage,stage_count))
        and 0<=profile<=3 and 0<=event<1270 and stage_count in(2,3) and stage in(0,1)
        and next_stage==stage+1<stage_count and stage+1<=parent<=101-stage_count+stage,
        'source compound round identity differs')
    require(set(hashes)==set(HASH_KEYS)and all(type(v)is str and re.fullmatch('[0-9a-f]{64}',v)for v in(*hashes.values(),lineup)),
        'source compound round digests differ')
    return('\n'.join(['DJNA6',hashes['token'],str(profile),str(parent),str(parent+1),str(event),str(stage),str(next_stage),str(stage_count),lineup,
        *(hashes[k]for k in HASH_KEYS[1:])])+'\n').encode('ascii')


def compound_lineup(cp,*,trailing_scenes=False):
    count=cp.state[0x219];stage=read(cp.state,0x1f4)
    kinds=[read(cp.state,0x21c+60*i) for i in range(count)] if 1<=count<=3 else []
    fights=kinds.count(1)
    valid_shape=(kinds==[1]*fights+[0]*(count-fights) and count<=3 and fights>=1
                 if trailing_scenes else count in(2,3) and kinds==[1]*count)
    require(valid_shape and 0<=stage<fights and all(read(cp.state,0x224+60*i,'b')==-1 for i in range(fights)),
        'source compound requires a created-fighter lineup and only trailing scenes')
    resolved=cp.sources.get(f'full_resolved_{cp.sequence}')
    require(type(resolved)is str and re.fullmatch('[0-9a-f]{64}',resolved)and digest(cp.state[0x210:0x324])==resolved,
        'source compound original resolved lineup differs')
    return fights,stage,resolved


def compound_plan(cp,plan):
    count,stage,resolved=compound_lineup(cp)
    require(not any(k in plan for k in('native_player','physical_venue','mixed')) and 'limb_words'in plan and 'unreleased_prefight'not in plan,
        'source compound requires released native limb plan')
    record=plan.get('compound')
    require(isinstance(record,dict)and all(type(record.get(k))is int for k in('stage','stage_count','fight_count'))and record.get('stage')==stage and record.get('stage_count')==record.get('fight_count')==count,
        'source compound declared stage/count differs')
    require(type(plan['venue'])is int and type(plan['presentation']['native_match_type'])is int and plan['venue']in(1,6,8,17)and plan['presentation']['native_match_type']=={1:2,6:21,8:5,17:19}[plan['venue']],
        'source compound native arena/rules differ')
    require(type(plan['sequence'])is int and cp.sequence==plan['sequence']and type(cp.sequence)is int and 0<=cp.sequence<1270,'source compound event differs')
    return count,stage,resolved


def source_round_binding(cp,following,parent,*,trailing_scenes=False):
    count,stage,resolved=compound_lineup(cp,trailing_scenes=trailing_scenes)
    next_count,next_stage,next_resolved=compound_lineup(following,trailing_scenes=trailing_scenes)
    require(type(parent)is int and stage+1<=parent<=101-count+stage and cp.sequence==following.sequence
        and next_count==count and next_stage==stage+1 and next_resolved==resolved
        and cp.state[0x210:0x324]==following.state[0x210:0x324],
        'source compound stage/event/lineup changed before continuation')
    return dict(parent_event=cp.sequence,parent_stage=stage,next_stage=next_stage,stage_count=count,lineup_sha256=resolved)


def round_binding(cp,following,plan,next_plan,parent):
    compound_plan(cp,plan)
    compound_plan(following,next_plan)
    return source_round_binding(cp,following,parent)


def admission(root,services,parent,actions,results,events,log,profile):
    from djtt_native_source_admission import replay
    return replay(root,services,parent,actions,results,events,log,profile,policy=POLICY,
        allowed_events=frozenset(range(1270)),require_win=True,source_compound=True)
