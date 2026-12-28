"""Final635 loss must confirm original recruitment before round0 can restart.

DJNB1 is a separate interactive loss/retry family. Early DJNA8 and winning
DJNA9 policies retain their current meaning and do not accept this edge.
"""
import re
from djtt_native_automatic import require
from djtt_native_tournament_retry import scope,request as prior_request
from djtt_native_crew_transition import choice
from djtt_native_story_next import HASH_KEYS
from djtt_story_campaign import digest
POLICY='djtt-native-source-final635-loss-recruitment-retry-1'


def allow_action(cp,parent,action):
    import djtt_campaign_expanded as expanded
    import djtt_campaign_recruitment as crew
    require(cp is not None and action.get('parent_evidence')=='actual-native-result'
        and cp.sequence==635 and not action.get('actor_selection'),
        'crew loss retry requires its actual635 result and no actor choice')
    if action.get('crew_selection'):
        require(action.get('policy')==crew.POLICY and parent.get('awaiting_crew_selection')is True
            and parent.get('inherited_won')is False,'crew loss retry requires original losing recruitment')
    elif action.get('pre_fight'):
        from djtt_full_prefight import POLICY as PREFIGHT
        require(action.get('policy')==PREFIGHT and action.get('event')==1062,
            'crew loss retry has an unqualified restart prelude')
    else:
        require(action.get('policy')==expanded.POLICY and action.get('notification')==7
            and action.get('event')==-1 and parent.get('won')is False and parent.get('pending_notification')==7,
            'crew loss retry has an unqualified notification')


def edge(cp,following,plan,next_plan,receipt,choices):
    from djtt_campaign_recruitment import crew
    a,b=scope(cp,plan),scope(following,next_plan)
    require((a['event'],a['stage'],a['count'],b['event'],b['stage'],b['count'])==(635,2,3,635,0,3)
        and receipt.get('won')is False and receipt.get('terminal')is False
        and receipt.get('pending_notification')==7 and receipt.get('stage')==2 and receipt.get('stage_kind')==1
        and len(choices)==1 and choices[0]['kind']=='crew'
        and choices[0]['authored_cash_delta']==choices[0]['authored_dp_delta']==0
        and choices[0]['crew_before']==list(crew(cp.profile))and choices[0]['crew_after']==list(crew(following.profile))
        and a['lineup']==b['lineup']and cp.state[0x210:0x324]==following.state[0x210:0x324]
        and following.rng_draws>cp.rng_draws,'final loss retry lacks original recruitment, zero rewards, retained crew or fresh pinned attempt')
    return dict(parent_event=635,parent_stage=2,parent_count=3,parent_lineup=a['lineup'],
        next_stage=0,next_count=3,next_lineup=b['lineup'],interactive_choices=choices,
        mandatory_crew_retry=True,original_rng_draws=[cp.rng_draws,following.rng_draws],
        next_health_ratio=next_plan['health_ratio'],next_limb_words=next_plan['limb_words'])


def request(*,profile,parent,parent_event,parent_stage,parent_count,parent_lineup,event,stage,count,lineup,winner,**hashes):
    fields=dict(profile=profile,parent=parent,parent_event=parent_event,parent_stage=parent_stage,
        parent_count=parent_count,parent_lineup=parent_lineup,event=event,stage=stage,count=count,lineup=lineup,winner=winner)
    if not(parent_event==635 and parent_stage==2):return prior_request(**fields,**hashes)
    require(all(type(v)is int for v in(profile,parent,parent_event,parent_stage,parent_count,event,stage,count,winner))
        and 0<=profile<=3 and 1<=parent<=99 and event==635 and parent_count==count==3 and stage==0 and winner==1,
        'crew retry typed source/final-loss identity differs')
    require(set(hashes)==set(HASH_KEYS)and all(type(v)is str and re.fullmatch('[0-9a-f]{64}',v)
        for v in(*hashes.values(),parent_lineup,lineup))and parent_lineup==lineup,'crew retry digests or lineup differ')
    return('\n'.join(['DJNB1',hashes['token'],str(profile),str(parent),str(parent+1),str(parent_event),
        str(parent_stage),str(parent_count),parent_lineup,str(event),str(stage),str(count),lineup,str(winner),
        *(hashes[k]for k in HASH_KEYS[1:])])+'\n').encode('ascii')


def admission(root,services,parent,actions,results,events,log,profile):
    from pathlib import Path
    from djtt_story_campaign import read_checkpoint
    from djtt_story_rewards import read
    cp=read_checkpoint(Path(root)/f'provisional/{parent:04d}-before.json')
    if cp.sequence!=635 or read(cp.state,0x1f4)!=2:
        from djtt_native_tournament_retry import admission as previous
        return previous(root,services,parent,actions,results,events,log,profile)
    from djtt_native_source_admission import replay
    return replay(root,services,parent,actions,results,events,log,profile,policy=POLICY,
        allowed_events=frozenset(range(1270)),cap_chain=True,crew_retry=True)
