"""Actual late-campaign crew confirmations, original rewards and native Hub return.

This return family is deliberately separate from the frozen noninteractive
CAP frontier and the635/640 selected-actor automatic transition.
"""
import json
from pathlib import Path
import djtt_campaign_frontend as frontend
from djtt_native_automatic import require
from djtt_story_campaign import digest,json_bytes,read_checkpoint
from djtt_story_checkpoint import encode
POLICY='djtt-native-late-recruitment-hub-return-1'
EVENTS=frozenset({756,807,858})


def allow_action(cp,parent,action):
    from djtt_campaign_full import POLICY as FULL
    from djtt_full_prefight import POLICY as PREFIGHT
    if action.get('policy')==PREFIGHT:
        require(parent.get('policy')==PREFIGHT and action.get('pre_fight')is True
            and action.get('parent_evidence')=='actual-native-result'
            and not action.get('crew_selection')and not action.get('actor_selection'),
            'later recruitment next prelude is outside original actual source selection')
        return
    require(cp.sequence in EVENTS and action.get('policy')==FULL
        and action.get('parent_evidence')=='actual-native-result'
        and action.get('inherited_won')is True and parent.get('won')is True
        and not action.get('actor_selection') and action.get('new_fight_result')is False,
        'late recruitment action is outside its actual winning source event')
    if action.get('crew_selection'):
        require(parent.get('awaiting_full_recruitment')is True and len(action['pages'])==1
            and action['pages'][0]['kind']=='crew','late recruitment has no original crew offer')
    else:
        require(not parent.get('awaiting_full_recruitment')and all(p['kind']in('dialogue','notification','narration')for p in action['pages']),
            'late recruitment has an undeclared intervening choice')


def complete(root,services,done,receipt,number,actions,log,*,scene_only_events):
    from djtt_campaign_prototype_native import after_scene
    from djtt_native_cap_chain import scope
    from djtt_story_rewards import read
    root=Path(root);before_path=root/f'provisional/{number:04d}-before.json';before=read_checkpoint(before_path)
    require(digest(before_path.read_bytes())==receipt.get('before_checkpoint_sha256')
        and before.sequence==done.sequence==receipt.get('sequence')and before.sequence in EVENTS
        and receipt.get('played_fight')is True and receipt.get('won')is True
        and receipt.get('full_campaign_stage')is True and receipt.get('native_plan')==services.plan(before,number),
        'late recruitment return lacks its actual winning native result')
    original=scope(before,receipt['native_plan'])
    require(original['stage']==receipt.get('stage')and receipt.get('stage_kind')==1
        and not any(k==1 for k in original['kinds'][original['stage']+1:]),
        'late recruitment return would skip an authored fight')
    physical=digest(encode(done));following,selection=services.following(done,receipt,number+1)
    require((root/f'provisional/{number:04d}-selection.json').read_bytes()==json_bytes(selection),
        'late recruitment initial source selection differs')
    used=[];choices=[]
    while 'frontend_action'in selection:
        require(len(used)<8,'late recruitment source action bound exceeded')
        action=selection['frontend_action'];prepared=selection.get('scene_only')or selection.get('pre_fight')
        cp=following if prepared else done;parent=selection['preparation']if prepared else receipt
        require(cp is not None and cp.sequence==before.sequence,'late recruitment crossed a different event before Hub')
        allow_action(cp,parent,action)
        matches=[a for a in actions if a['after_match']==number and a['action']==action['id']]
        require(len(matches)==1 and matches[0].get('new_fight_result')is False
            and action['id']not in [a['action']for a in used],'late recruitment lacks a unique actual renderer acknowledgement')
        record=matches[0];prior=cp
        done,receipt=frontend.replay(root,cp,parent,services,log,record)
        if action.get('crew_selection'):
            require(receipt.get('schema')=='djtt-full-recruitment-receipt-1'
                and receipt.get('parent_evidence')=='actual-native-result'
                and receipt.get('selected_mask')==record.get('selected_mask')
                and receipt.get('terminal')is True and receipt.get('rewards_applied')is True,
                'late recruitment actual choice/reward receipt differs')
            choices.append(dict(action=action['id'],mask=receipt['selected_mask'],
                recruited_ids=receipt['recruited_ids'],crew_before=receipt['crew_before'],crew_after=receipt['crew_after'],
                authored_cash_delta=read(done.profile,0x18)-read(prior.profile,0x18),
                authored_dp_delta=read(done.profile,0x1c)-read(prior.profile,0x1c),receipt_sha256=digest(json_bytes(receipt))))
        following,selection=after_scene(services,done,receipt,number+1,False,scene_only_events)
        folder=frontend.directory(root,number,transaction_id=record.get('transaction_id'),scene_only=record.get('scene_only',False),
            crew_selection=record.get('crew_selection',False),actor_selection=False)
        require((folder/'following.json').read_bytes()==json_bytes(selection),'late recruitment acknowledged following state differs')
        used.append(record)
    require(len(choices)==1 and following is None and selection.get('hub_ready')is True
        and done.phase=='complete'and [a['action']for a in actions if a['after_match']==number and a['log_end']<=used[-1]['log_end']]==[a['action']for a in used],
        'late recruitment has an unfinished/extra choice or has not returned to Hub')
    proof=dict(schema=POLICY,physical_checkpoint_sha256=physical,completed_checkpoint_sha256=digest(encode(done)),
        stop_sha256=digest(json_bytes(selection)),scene_actions=[a['action']for a in used],crew_choices=choices)
    return done,selection,proof,used



def choice(action,record,receipt,before,after):
    if not action.get('crew_selection'):return None
    from djtt_story_rewards import read
    require(receipt.get('schema')=='djtt-full-recruitment-receipt-1'
        and receipt.get('selected_mask')==record.get('selected_mask')
        and receipt.get('parent_evidence')=='actual-native-result'
        and receipt.get('terminal')is True and receipt.get('rewards_applied')is True,
        'later recruitment lacks its actual original choice/reward receipt')
    return dict(kind='crew',sequence=before.sequence,action=action['id'],mask=receipt['selected_mask'],
        recruited_ids=receipt['recruited_ids'],crew_before=receipt['crew_before'],crew_after=receipt['crew_after'],
        authored_cash_delta=read(after.profile,0x18)-read(before.profile,0x18),
        authored_dp_delta=read(after.profile,0x1c)-read(before.profile,0x1c),receipt_sha256=digest(json_bytes(receipt)))


def edge(cp,following,plan,next_plan,receipt,choices,*,scope_check):
    from djtt_native_cap_chain import edge as cap_edge
    require(cp.sequence in EVENTS and receipt.get('sequence')==cp.sequence and receipt.get('won')is True
        and receipt.get('played_fight')is True and len(choices)==1 and choices[0]['kind']=='crew'
        and choices[0]['sequence']==cp.sequence,'later recruitment edge lacks one actual winning choice')
    record=cap_edge(cp,following,plan,next_plan,scope_check=scope_check)
    record['interactive_choices']=choices;return record
