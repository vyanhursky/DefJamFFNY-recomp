"""Explicit SE6 three-round winning continuation; old automatic families stay closed."""
import re
from djtt_native_story_next import HASH_KEYS
from djtt_native_automatic import require
POLICY='djtt-native-compound6-winning-round-next-4'

def request(*,profile,parent,stage,next_stage,stage_count,lineup,**hashes):
    require(all(type(v)is int for v in(profile,parent,stage,next_stage,stage_count))
        and 0<=profile<=3 and stage in(0,1)and stage+1<=parent<=98+stage and next_stage==stage+1 and stage_count==3,
        'compound next round identity differs')
    require(set(hashes)==set(HASH_KEYS)and all(isinstance(v,str)and re.fullmatch('[0-9a-f]{64}',v)for v in(*hashes.values(),lineup)),
        'compound next round digest differs')
    return ('\n'.join(['DJNA4',hashes['token'],str(profile),str(parent),str(parent+1),'6',str(stage),str(next_stage),'3',lineup,
        *(hashes[k]for k in HASH_KEYS[1:])])+'\n').encode('ascii')

def admission(root,services,parent,actions,results,events,log,profile):
    from djtt_native_source_admission import replay
    return replay(root,services,parent,actions,results,events,log,profile,policy=POLICY,allowed_events=frozenset({6}),
        parent_event=6,require_win=True,compound_round=True)
