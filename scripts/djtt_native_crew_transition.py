"""Explicit original635 recruitment and640 actor selection before role transport.

This family is separate from noninteractive CAP7 and mandatory early retry8.
Actual renderer choices and original callbacks, not forecast masks, authorize it.
"""
from djtt_native_automatic import require
from djtt_native_tournament_retry import scope as tournament_scope,request as tournament_request
from djtt_native_cap_chain import request as forward_request
from djtt_story_campaign import digest
from djtt_story_rewards import read
POLICY='djtt-native-source-635-recruitment-640-actor-transition-1'


def scope(cp,plan):
    if cp.sequence!=640:return tournament_scope(cp,plan)
    import djtt_campaign_actor as actor
    chosen=actor.validate_ready(cp)
    require(plan.get('sequence')==640 and plan.get('venue')==6
        and plan['presentation'].get('native_match_type')==21 and 'limb_words'in plan
        and not any(k in plan for k in('physical_venue','unreleased_prefight'))
        and read(cp.state,0x1f4)==0 and cp.state[0x219]==2
        and plan['mixed']['stage']==0 and plan['mixed']['stage_count']==2 and plan['mixed']['fight_count']==1,
        'crew transition requires original ready640 and measured stock arena')
    if chosen==-1:
        require('native_player'not in plan,'CAP choice cannot claim a stock actor');slot=0
    else:
        from djtt_crew_health import validated_player
        player=validated_player(plan);slot=player['health_slot']
        require(player['donor_roster']==chosen and player['donor_capacity']==read(cp.profile,0x90+28*slot,'I'),
            'crew source actor/health slot differs from native plan')
    return dict(event=640,stage=0,count=2,lineup=digest(cp.state[0x210:0x324]),kinds=[1,0],
        selected_roster=chosen,health_slot=slot)


def allow_action(cp,parent,action):
    import djtt_campaign_actor as actor
    import djtt_campaign_expanded as expanded
    import djtt_campaign_recruitment as crew
    require(cp is not None and action.get('parent_evidence')=='actual-native-result',
        'crew native continuation requires actual parent evidence')
    if action.get('crew_selection'):
        require(not action.get('actor_selection')and cp.sequence==635 and action.get('policy')==crew.POLICY
            and parent.get('awaiting_crew_selection')is True and parent.get('inherited_won')is True,
            'crew selection is outside winning635 completion')
    elif action.get('actor_selection'):
        require(cp.sequence==640 and action.get('policy')==actor.POLICY and action.get('event')==1013
            and action.get('pre_fight')is True,'actor selection is outside original640 prelude')
    else:
        require(cp.sequence==635 and action.get('policy')==expanded.POLICY and action.get('notification')==7
            and action.get('event')==-1 and parent.get('won')is True and parent.get('pending_notification')==7,
            'crew transition has an unqualified intervening source action')


def choice(action,record,receipt):
    from djtt_story_campaign import json_bytes
    if action.get('crew_selection'):
        require(record.get('selected_mask')==receipt['selected_mask'],'crew actual mask differs')
        return dict(kind='crew',action=action['id'],mask=receipt['selected_mask'],recruited_ids=receipt['recruited_ids'],
            crew_before=receipt['crew_before'],crew_after=receipt['crew_after'],
            authored_cash_delta=receipt['authored_cash_delta'],authored_dp_delta=receipt['authored_dp_delta'],
            receipt_sha256=digest(json_bytes(receipt)))
    if action.get('actor_selection'):
        require(record.get('selected_row')==receipt['selected_row'],'actor actual row differs')
        return dict(kind='actor',action=action['id'],row=receipt['selected_row'],roster=receipt['selected_roster'],
            health_slot=receipt['health_slot'],receipt_sha256=digest(json_bytes(receipt)))
    return None


def edge(cp,following,plan,next_plan,receipt,choices):
    a,b=scope(cp,plan),scope(following,next_plan)
    require(a['event']==635 and a['stage']==2 and a['count']==3 and b['event']==640
        and receipt.get('won')is True and receipt.get('terminal')is False
        and receipt.get('pending_notification')==7 and receipt.get('stage')==2
        and receipt.get('stage_kind')==1 and len(choices)==2
        and[entry['kind']for entry in choices]==['crew','actor']
        and choices[1]['roster']==b['selected_roster']and choices[1]['health_slot']==b['health_slot'],
        'crew role edge lacks its final win, deferred completion or actual choices')
    return dict(parent_event=635,parent_stage=2,parent_count=3,parent_lineup=a['lineup'],
        next_stage=0,next_count=2,next_lineup=b['lineup'],interactive_choices=choices,
        selected_roster=b['selected_roster'],selected_health_slot=b['health_slot'])


def request(**fields):
    pair=(fields.get('parent_event'),fields.get('event'))
    if pair in((172,635),(635,635)):return tournament_request(**fields)
    require(pair==(635,640)and fields.get('parent_stage')==2 and fields.get('parent_count')==3
        and fields.get('stage')==0 and fields.get('count')==2 and fields.get('winner')==0,
        'crew wire requires terminal635 win into640 first fight')
    raw=forward_request(**fields)
    return b'DJNA9\n'+raw[6:]


def admission(root,services,parent,actions,results,events,log,profile):
    from pathlib import Path
    from djtt_story_campaign import read_checkpoint
    cp=read_checkpoint(Path(root)/f'provisional/{parent:04d}-before.json')
    if cp.sequence!=635 or read(cp.state,0x1f4)!=2:
        from djtt_native_tournament_retry import admission as tournament_admission
        return tournament_admission(root,services,parent,actions,results,events,log,profile)
    from djtt_native_source_admission import replay
    return replay(root,services,parent,actions,results,events,log,profile,policy=POLICY,
        allowed_events=frozenset(range(1270)),cap_chain=True,crew_transition=True)
