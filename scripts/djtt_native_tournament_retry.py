"""Source-bound pinned635 attempts; DJNA8 is an early-loss restart only.

Original reload, randomness, health and prelude are replayed. No outcome or
native plan is supplied by this proof. Old DJNA7 and phase policies stay frozen.
"""
import re
from djtt_native_automatic import require
from djtt_native_cap_chain import request as forward_request,edge as cap_edge
from djtt_native_phase_cap_chain import scope as phase_scope,edge as phase_edge
from djtt_native_story_next import HASH_KEYS
from djtt_story_campaign import digest
from djtt_story_checkpoint import encode
from djtt_story_rewards import read
POLICY='djtt-native-source-pinned635-attempts-and-retry-1'


def scope(cp,plan):
    if cp.sequence!=635:return phase_scope(cp,plan)
    from djtt_campaign_full import enabled
    import djtt_campaign_expanded as expanded
    stage,count=expanded.validate(cp)
    require(enabled(cp)and count==3 and 0<=stage<3 and plan.get('sequence')==635
        and plan.get('venue')==6 and plan['presentation'].get('native_match_type')==21
        and 'limb_words'in plan and not any(k in plan for k in('native_player','physical_venue','mixed','unreleased_prefight'))
        and plan['compound']['stage']==stage and plan['compound']['stage_count']==count
        and all(read(cp.state,0x21c+60*i)==1 and read(cp.state,0x224+60*i,'b')==-1 for i in range(count)),
        'tournament requires original pinned CAP rounds and measured arena')
    lineup=cp.sources.get('expanded_resolved_635')
    require(lineup==digest(cp.state[0x210:0x324]),'tournament resolved lineup differs')
    return dict(event=635,stage=stage,count=count,lineup=lineup,kinds=[1]*count)


def edge(cp,following,plan,next_plan,completed,receipt,selection):
    if cp.sequence==172:return phase_edge(cp,following,plan,next_plan)
    a,b=scope(cp,plan),scope(following,next_plan)
    require(a['event']==b['event']==635,'tournament next event differs')
    if b['stage']>a['stage']:
        require(receipt.get('won')is True,'forward tournament round requires its actual win')
        return cap_edge(cp,following,plan,next_plan,scope_check=scope)
    from djtt_native_source_admission import automatic_selected
    require(a['stage']in(0,1)and b['stage']==0 and receipt.get('won')is False
        and receipt.get('terminal')is True and receipt.get('stage')==a['stage']
        and completed.phase=='complete'and completed.state[0x219]==1
        and read(completed.state,0x1f4)==0 and automatic_selected(selection)
        and a['lineup']==b['lineup']and cp.state[0x210:0x324]==following.state[0x210:0x324]
        and following.rng_draws>cp.rng_draws,
        'tournament retry requires actual early terminal loss and original automatic reload')
    return dict(parent_event=635,parent_stage=a['stage'],parent_count=3,parent_lineup=a['lineup'],
        next_stage=0,next_count=3,next_lineup=b['lineup'],mandatory_retry=True,
        original_completed_checkpoint_sha256=digest(encode(completed)),
        original_rng_draws=[cp.rng_draws,following.rng_draws],
        next_health_ratio=next_plan['health_ratio'],next_limb_words=next_plan['limb_words'])


def request(*,profile,parent,parent_event,parent_stage,parent_count,parent_lineup,event,stage,count,lineup,winner,**hashes):
    fields=dict(profile=profile,parent=parent,parent_event=parent_event,parent_stage=parent_stage,
        parent_count=parent_count,parent_lineup=parent_lineup,event=event,stage=stage,count=count,lineup=lineup,winner=winner)
    if event!=parent_event or stage>parent_stage:return forward_request(**fields,**hashes)
    require(all(type(v)is int for v in(profile,parent,parent_event,parent_stage,parent_count,event,stage,count,winner))
        and 0<=profile<=3 and 1<=parent<=99 and parent_event==event==635
        and parent_stage in(0,1)and parent_count==count==3 and stage==0 and winner==1,
        'retry typed source/early-loss identity differs')
    require(set(hashes)==set(HASH_KEYS)and all(type(v)is str and re.fullmatch('[0-9a-f]{64}',v)
        for v in(*hashes.values(),parent_lineup,lineup))and parent_lineup==lineup,
        'retry digests or pinned lineup differ')
    return('\n'.join(['DJNA8',hashes['token'],str(profile),str(parent),str(parent+1),str(parent_event),
        str(parent_stage),str(parent_count),parent_lineup,str(event),str(stage),str(count),lineup,str(winner),
        *(hashes[k]for k in HASH_KEYS[1:])])+'\n').encode('ascii')


def admission(root,services,parent,actions,results,events,log,profile):
    from pathlib import Path
    from djtt_story_campaign import read_checkpoint
    cp=read_checkpoint(Path(root)/f'provisional/{parent:04d}-before.json')
    if cp.sequence==172:
        from djtt_native_phase_cap_chain import admission as phase_admission
        return phase_admission(root,services,parent,actions,results,events,log,profile)
    from djtt_native_source_admission import replay
    return replay(root,services,parent,actions,results,events,log,profile,policy=POLICY,
        allowed_events=frozenset(range(1270)),cap_chain=True,tournament=True)
