"""Shared physical/source replay for explicitly scoped automatic fight edges.

Existing policies retain their exact output; new callers must name their
separate event family and parent/win constraints. No result is supplied, no
campaign slot is written, and this replay alone cannot authorize a native start.
"""
import json
import re
from pathlib import Path
import djtt_campaign_frontend as frontend
import djtt_campaign_prototype_native as native
from djtt_campaign_plan import plan_bytes, read_initial
from djtt_results_presentation import replay as replay_result, service as results_service
from djtt_story_campaign import digest, json_bytes, read_checkpoint
from djtt_story_checkpoint import encode



def require(value,message):
    if not value:raise ValueError(message)


def automatic_selected(value):
    """Read the original source inspection, not a presentation label or guess."""
    if not isinstance(value, dict):
        return False
    checked = value.get('inspection', {}).get('original', {}).get('selection', {})
    return checked.get('automatic') is True or automatic_selected(value.get('prior_selection'))


def replay(root, services, parent, actions, results, events, log, profile, *, policy, allowed_events, parent_event=None, require_win=False,compound_round=False,ordinary_chain=False,source_compound=False,cap_chain=False,expanded_cap=False,tournament=False,crew_transition=False,crew_retry=False,scope_check=None,later_recruitment=False):
    root = Path(root)
    require(isinstance(policy,str) and policy and isinstance(allowed_events,frozenset) and allowed_events
        and all(type(e)is int and 0<=e<1270 for e in allowed_events), 'automatic source replay contract differs')
    require(parent_event is None or type(parent_event)is int and 0<=parent_event<1270,'automatic parent event contract differs')
    require(type(require_win)is bool,'automatic winning contract differs')
    require(type(compound_round)is bool and (not compound_round or parent_event==6 and allowed_events==frozenset({6})and require_win),'compound round replay family differs')
    require(type(ordinary_chain)is bool and not(ordinary_chain and compound_round),'source-next replay modes differ')
    require(type(source_compound)is bool and not(source_compound and(ordinary_chain or compound_round))
        and(not source_compound or require_win and parent_event is None and allowed_events==frozenset(range(1270))),
        'source compound replay contract differs')
    require(type(cap_chain)is bool and not(cap_chain and(ordinary_chain or compound_round or source_compound))
        and(not cap_chain or parent_event is None and allowed_events==frozenset(range(1270))),
        'CAP chain replay contract differs')
    require(type(expanded_cap)is bool and(not expanded_cap or cap_chain),'expanded CAP source contract differs')
    require(type(tournament)is bool and(not tournament or cap_chain and not expanded_cap),'tournament source contract differs')
    require(type(crew_transition)is bool and(not crew_transition or cap_chain and not(tournament or expanded_cap)),'crew transition source contract differs')
    require(type(crew_retry)is bool and(not crew_retry or cap_chain and not(tournament or expanded_cap or crew_transition)),'crew loss retry source contract differs')
    require(scope_check is None or callable(scope_check)and cap_chain and not(tournament or expanded_cap or crew_transition or crew_retry),'custom CAP scope requires a separate general source owner')
    require(type(later_recruitment)is bool and(not later_recruitment or cap_chain and callable(scope_check)and not(tournament or expanded_cap or crew_transition or crew_retry)),'later recruitment source contract differs')
    interactive=crew_transition or crew_retry or later_recruitment
    require(type(parent) is int and 1 <= parent < 100, 'automatic parent bound differs')
    require(len(events) == parent and len(results) == parent, 'automatic parent result/summary is not next')
    cp = read_checkpoint(root / f'provisional/{parent:04d}-before.json')
    require(parent_event is None or cp.sequence==parent_event,'automatic physical parent event differs')
    plan = services.plan(cp, parent)
    packed = (root / f'session/plan-{parent:04d}.txt').read_bytes()
    gate = packed.splitlines()[-2].decode('ascii')
    require(packed == (plan_bytes(plan) if parent == 1 else plan_bytes(plan, gate)),
            'automatic parent typed plan differs')
    initial = read_initial((root / f'session/match-{parent:04d}-initial.bin').read_bytes(), plan)
    raw = (root / f'session/match-{parent:04d}-result.bin').read_bytes()
    summary = (root / f'session/match-{parent:04d}-summary.bin').read_bytes()
    done, receipt = services.complete(cp, raw, summary, plan)
    require(not require_win or receipt.get('won')is True,'automatic source replay requires the actual parent win')
    require(events[-1] == native.event_record(parent, cp, done, receipt, raw, initial),
            'automatic parent physical event differs')
    require((root / f'provisional/{parent:04d}-complete.json').read_bytes() == encode(done)
            and (root / f'provisional/{parent:04d}-receipt.json').read_bytes() == json_bytes(receipt),
            'automatic parent settlement differs')
    try:
        services.complete(done, raw, summary, plan)
    except ValueError:
        pass
    else:
        raise ValueError('automatic parent duplicate settlement accepted')
    result_token = replay_result(root, cp, done, receipt, results_service(services), parent, raw, log, results[-1])
    following, selection = services.following(done, receipt, parent + 1)
    require((root / f'provisional/{parent:04d}-selection.json').read_bytes() == json_bytes(selection),
            'automatic original selection differs')
    if compound_round or source_compound:
        def continued(value):
            return isinstance(value,dict)and(value.get('continuation')is True or continued(value.get('prior_selection')))
        require(continued(selection),'next compound stage was not continued by source')
    elif cap_chain:
        require(isinstance(selection,dict)and not selection.get('hub_ready')and(following is not None or 'frontend_action'in selection),
            'CAP next physical edge requires original continuation or authored scenes')
    else:require(automatic_selected(selection), 'next event was not automatically selected by source')
    source_selection_hash = digest(json_bytes(selection))
    parent_done,parent_receipt,initial_selection=done,receipt,selection
    used = [];choices=[]
    next_gate = digest(raw)
    while 'frontend_action' in selection:
        require(len(used) < 16, 'automatic source scene bound exceeded')
        action = selection['frontend_action']
        if not interactive:
            require(not action.get('crew_selection') and not action.get('actor_selection'),
                'automatic crew/actor choice requires a separate gate')
        records = [r for r in actions if r['after_match'] == parent and r['action'] == action['id']]
        require(len(records) == 1 and records[0]['action'] not in used
                and records[0].get('new_fight_result') is False,
                'automatic source scene lacks its unique actual acknowledgement')
        record = records[0]
        prepared = selection.get('scene_only') or selection.get('pre_fight')
        scene_cp = following if prepared else done
        scene_parent = selection['preparation'] if prepared else receipt
        if interactive:
            if later_recruitment:from djtt_native_later_recruitment import allow_action,choice
            elif crew_retry:from djtt_native_crew_loss_retry import allow_action,choice
            else:from djtt_native_crew_transition import allow_action,choice
            allow_action(scene_cp,scene_parent,action)
        done, receipt = frontend.replay(root, scene_cp, scene_parent, services, log, record)
        if interactive:
            selected=choice(action,record,receipt,scene_cp,done)if later_recruitment else choice(action,record,receipt)
            if selected is not None:choices.append(selected)
        following, selection = native.after_scene(services, done, receipt, parent + 1, False, True)
        folder = frontend.directory(root, record['after_match'], transaction_id=record.get('transaction_id'),
            scene_only=record.get('scene_only', False), crew_selection=record.get('crew_selection',False)if interactive else False, actor_selection=record.get('actor_selection',False)if interactive else False)
        require((folder / 'following.json').read_bytes() == json_bytes(selection),
                'automatic scene following differs')
        used.append(record['action'])
        next_gate = digest(json_bytes(receipt))
    require(following is not None and following.phase == 'awaiting_result' and following.sequence in allowed_events,
            'automatic next event family is not qualified')
    next_plan = services.plan(following, parent + 1)
    round_binding={}
    if compound_round:
        from djtt_story_rewards import read
        stage=read(cp.state,0x1f4);next_stage=read(following.state,0x1f4)
        resolved=cp.sources.get('full_resolved_6')
        require(cp.sequence==following.sequence==6 and cp.state[0x219]==following.state[0x219]==3
            and stage in(0,1)and next_stage==stage+1 and stage+1<=parent<=98+stage
            and isinstance(resolved,str)and re.fullmatch('[0-9a-f]{64}',resolved)
            and following.sources.get('full_resolved_6')==resolved
            and cp.state[0x210:0x324]==following.state[0x210:0x324]
            and all(read(cp.state,0x21c+60*i)==1 for i in range(3))
            and plan['venue']==next_plan['venue']==8
            and plan['presentation']['native_match_type']==next_plan['presentation']['native_match_type']==5,
            'compound stage/lineup/native arena changed or is outside the measured three-round family')
        round_binding=dict(parent_stage=stage,next_stage=next_stage,stage_count=3,lineup_sha256=resolved)

    if source_compound:
        from djtt_native_source_compound import round_binding as bind_round
        round_binding=bind_round(cp,following,plan,next_plan,parent)

    if cap_chain:
        if later_recruitment:
            from djtt_native_later_recruitment import edge
            round_binding=edge(cp,following,plan,next_plan,parent_receipt,choices,scope_check=scope_check)
        elif crew_retry:
            from djtt_native_crew_loss_retry import edge
            round_binding=edge(cp,following,plan,next_plan,parent_receipt,choices)
        elif crew_transition:
            from djtt_native_crew_transition import edge
            round_binding=edge(cp,following,plan,next_plan,parent_receipt,choices)
        elif tournament:
            from djtt_native_tournament_retry import edge
            round_binding=edge(cp,following,plan,next_plan,parent_done,parent_receipt,initial_selection)
        else:
            if expanded_cap:from djtt_native_phase_cap_chain import edge
            else:from djtt_native_cap_chain import edge
            round_binding=edge(cp,following,plan,next_plan,**(dict(scope_check=scope_check)if scope_check is not None else{}))

    if ordinary_chain:
        from djtt_native_source_next import ordinary_plan
        ordinary_plan(cp,plan);ordinary_plan(following,next_plan)
        require(cp.sequence!=following.sequence,'source-next cannot reinterpret a same-event stage')

    next_packed = plan_bytes(next_plan, next_gate)
    require((root / f'provisional/{parent+1:04d}-before.json').read_bytes() == encode(following)
            and (root / f'session/plan-{parent+1:04d}.txt').read_bytes() == next_packed,
            'automatic published next checkpoint/typed plan differs')
    proof = dict(schema=policy, profile=profile, parent=parent, serial=parent + 1,
        parent_checkpoint_sha256=digest(encode(cp)), parent_plan=digest(packed),
        result=digest(raw), summary=digest(summary), result_summary_token=result_token,
        original_selection_sha256=source_selection_hash, scene_actions=used,
        receipt=next_gate, checkpoint=digest(encode(following)), plan=digest(next_packed),
        next_event=following.sequence, supplied_outcomes=False, actual_map_selection=False,
        scope='Original automatic source selection after actual physical result, summary and confirmed scenes. No next outcome, new credit or native launch is claimed by this proof alone.')
    if parent_event is not None:proof['parent_event']=cp.sequence
    if ordinary_chain:
        from djtt_story_capture import read_capture
        physical=read_capture(raw)
        require((physical['winners'],physical['losers'])in((1,2),(2,1)),'source-next physical outcome is not one-on-one')
        proof.update(parent_event=cp.sequence,winner=0 if physical['winners']==1 else 1,
            native_contract='DJCG3 ordinary CAP; existing measured native arena/rules only')
    if cap_chain:
        from djtt_story_capture import read_capture
        physical=read_capture(raw)
        require((physical['winners'],physical['losers'])in((1,2),(2,1)),'CAP physical outcome is not one-on-one')
        proof.update(**round_binding,winner=0 if physical['winners']==1 else 1,
            native_contract='DJCG3 CAP physical stages with original noninteractive scene frontier',
            scope='Original source-following CAP fight edge after actual result/summary and acknowledged scenes; no crew choice, next outcome or permanent credit.')
    if expanded_cap:
        proof.update(native_contract='DJCG3 CAP source graph plus original pinned expanded SE635; DJNA7 wire',
            scope='Original source fight/scene continuation into pinned expanded CAP tournament; no crew choice or next outcome supplied.')
    if later_recruitment:
        proof.update(native_contract='DJCG3 CAP after actual later recruitment; original choice and rewards before DJNA7',
            scope='Actual winning756/807/858, original renderer recruitment and callbacks before its source-selected next CAP fight. No supplied outcome or permanent credit.')
    if crew_transition:
        proof.update(native_contract='DJCG3/4 selected actor after original635 recruitment; DJNA9 wire',
            scope='Actual source recruitment and actor renderer choices after final635 win; original640 plan, selected role and health slot bound. No next outcome or permanent credit.')
    if crew_retry:
        proof.update(native_contract='DJCG3 CAP original losing recruitment before635 reset; DJNB1 wire',
            scope='Actual final635 loss, original notification and recruitment choice before fresh pinned attempt. No next result or permanent credit.')
    if compound_round or source_compound:
        proof.update(**round_binding,scope='Original same-event winning stage continuation after actual native result/summary and confirmed source pages. Resolved lineup, stage count, arena and all source pages preserved; no next result or permanent credit claimed.')
    return following, next_plan, proof
