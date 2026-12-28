"""Explicit live-HubV3 ordinary CAP automatic continuation, separate DJNA5.

Original source selection, actual physical outcome/summary and confirmed pages
must replay. Single-fight ordinary events only; compound/crew/physical venues
retain their own policies. Formatting alone never authorizes a native start.
"""
from djtt_native_automatic import HASH_KEYS, require
from djtt_native_story_next import HASH
POLICY='djtt-native-source-ordinary-automatic-next-5'


def request(*,profile,parent,parent_event,event,winner,**hashes):
    require(type(profile)is int and 0<=profile<=3,'source-next profile differs')
    require(type(parent)is int and 1<=parent<=99,'source-next parent differs')
    require(all(type(v)is int and 0<=v<1270 for v in(parent_event,event)) and parent_event!=event,
        'source-next event identity differs')
    require(type(winner)is int and winner in(0,1),'source-next physical winner differs')
    require(set(hashes)==set(HASH_KEYS) and all(isinstance(hashes[k],str) and HASH.fullmatch(hashes[k]) for k in HASH_KEYS),
        'source-next digest fields differ')
    return ('\n'.join(['DJNA5',hashes['token'],str(profile),str(parent),str(parent+1),str(parent_event),str(event),str(winner),
        *(hashes[k] for k in HASH_KEYS[1:])])+'\n').encode('ascii')


def ordinary_plan(cp,plan):
    from djtt_story_rewards import read
    require(cp.state[0x219]==1 and read(cp.state,0x1f4)==0 and not any(k in plan for k in('native_player','physical_venue','compound','mixed'))
        and 'limb_words' in plan and 'unreleased_prefight' not in plan,
        'source-next requires released single-fight ordinary CAP plan')
    require(plan['venue'] in(1,6,8,17) and plan['presentation']['native_match_type']=={1:2,6:21,8:5,17:19}[plan['venue']],
        'source-next native arena/rules differ')


def admission(root,services,parent,actions,results,events,log,profile):
    from djtt_native_source_admission import replay
    return replay(root,services,parent,actions,results,events,log,profile,
        policy=POLICY,allowed_events=frozenset(range(1270)),ordinary_chain=True)
