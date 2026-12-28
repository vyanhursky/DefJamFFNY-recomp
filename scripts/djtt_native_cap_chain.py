"""Explicit source-selected CAP fight edges across authored scenes, DJNA7.

Only original replay can authorize an edge. CG3, measured arena/rule pairs and
CAP actors remain required. No crew choice, physical venue or outcome setter.
"""
import re
from djtt_native_automatic import require
from djtt_native_story_next import HASH_KEYS
from djtt_story_rewards import read
from djtt_story_campaign import digest
POLICY='djtt-native-source-cap-scene-fight-next-7'


def scope(cp,plan):
    count=cp.state[0x219];stage=read(cp.state,0x1f4)
    require(type(cp.sequence)is int and 0<=cp.sequence<1270 and type(plan.get('sequence'))is int
        and plan['sequence']==cp.sequence and 1<=count<=3 and 0<=stage<count,
        'CAP source stage identity differs')
    kinds=[read(cp.state,0x21c+60*i)for i in range(count)]
    require(kinds[stage]==1 and all(k in(0,1)for k in kinds)
        and all(read(cp.state,0x224+60*i,'b')==-1 for i,k in enumerate(kinds)if k==1)
        and not any(k in plan for k in('native_player','physical_venue','mixed','unreleased_prefight'))
        and 'limb_words'in plan,'CAP source requires released fight and scene-only CAP sequence')
    require(type(plan.get('venue'))is int and plan['venue']in(1,6,8,17)
        and type(plan['presentation'].get('native_match_type'))is int
        and plan['presentation']['native_match_type']=={1:2,6:21,8:5,17:19}[plan['venue']],
        'CAP source native arena/rules differ')
    if count>1:
        c=plan.get('compound')
        require(isinstance(c,dict)and all(type(c.get(k))is int for k in('stage','stage_count','fight_count'))
            and(c['stage'],c['stage_count'],c['fight_count'])==(stage,count,kinds.count(1)),
            'CAP source declared compound differs')
    else:require('compound'not in plan,'CAP ordinary source cannot claim a compound')
    lineup=cp.sources.get(f'full_resolved_{cp.sequence}')
    require(type(lineup)is str and re.fullmatch('[0-9a-f]{64}',lineup)
        and digest(cp.state[0x210:0x324])==lineup,'CAP resolved source lineup differs')
    return dict(event=cp.sequence,stage=stage,count=count,lineup=lineup,kinds=kinds)


def edge(cp,following,plan,next_plan,*,scope_check=scope):
    a,b=scope_check(cp,plan),scope_check(following,next_plan)
    if a['event']==b['event']:
        require(a['count']==b['count']and b['stage']>a['stage']and a['lineup']==b['lineup']
            and cp.state[0x210:0x324]==following.state[0x210:0x324]
            and not any(a['kinds'][i]==1 for i in range(a['stage']+1,b['stage'])),
            'CAP same-event continuation changed lineup or skipped a fight')
    else:
        require(not any(k==1 for k in a['kinds'][a['stage']+1:])
            and not any(k==1 for k in b['kinds'][:b['stage']]),
            'CAP event transition skipped an authored fight')
    return dict(parent_event=a['event'],parent_stage=a['stage'],parent_count=a['count'],parent_lineup=a['lineup'],
        next_stage=b['stage'],next_count=b['count'],next_lineup=b['lineup'])


def request(*,profile,parent,parent_event,parent_stage,parent_count,parent_lineup,
            event,stage,count,lineup,winner,**hashes):
    values=(profile,parent,parent_event,parent_stage,parent_count,event,stage,count,winner)
    require(all(type(v)is int for v in values)and 0<=profile<=3 and 1<=parent<=99
        and 0<=parent_event<1270 and 0<=event<1270 and 1<=parent_count<=3 and 1<=count<=3
        and 0<=parent_stage<parent_count and 0<=stage<count and winner in(0,1),
        'CAP chain typed identity differs')
    require(set(hashes)==set(HASH_KEYS)and all(type(v)is str and re.fullmatch('[0-9a-f]{64}',v)
        for v in(*hashes.values(),parent_lineup,lineup)),'CAP chain digest differs')
    require(event!=parent_event or count==parent_count and stage>parent_stage and lineup==parent_lineup,
        'CAP same-event wire is not forward with one lineup')
    return('\n'.join(['DJNA7',hashes['token'],str(profile),str(parent),str(parent+1),str(parent_event),
        str(parent_stage),str(parent_count),parent_lineup,str(event),str(stage),str(count),lineup,str(winner),
        *(hashes[k]for k in HASH_KEYS[1:])])+'\n').encode('ascii')


def admission(root,services,parent,actions,results,events,log,profile):
    from djtt_native_source_admission import replay
    return replay(root,services,parent,actions,results,events,log,profile,policy=POLICY,
        allowed_events=frozenset(range(1270)),cap_chain=True)
