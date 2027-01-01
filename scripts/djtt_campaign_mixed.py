"""Source-bound SE11 fight/fight/scene admission for the research controller.

This preserves original setup fields and uses explicitly labelled host combat
and AI. The terminal scene is a separate action, never a supplied fight result.
"""
from dataclasses import replace

import djtt_campaign_scene as scene
import djtt_campaign_stages as stages
from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_story_match import match_plan
from djtt_story_rewards import read,write

POLICY='djtt-se11-mixed-fight-scene-1'
POLICY_HASH=digest(POLICY.encode('ascii'))
SOURCE='prototype_mixed_story_policy'


def enabled(cp):
    value=cp.sources.get(SOURCE)
    if value is not None and (value!=POLICY_HASH or not stages.enabled(cp) or not scene.enabled(cp)):
        raise ValueError('mixed story policy or frontend prerequisite differs')
    return value is not None


def start(cp,requested=False):
    if enabled(cp) and not requested:raise ValueError('mixed checkpoint requires its explicit session policy')
    if not requested:return cp
    if not stages.enabled(cp):raise ValueError('mixed story requires compound story and mapped limbs')
    cp=scene.start(cp,True)
    return replace(cp,sources={**cp.sources,SOURCE:POLICY_HASH})


def record_available(sequence,data):
    return sequence==11 and digest(data)==scene.SE11_SHA


def authored_sequence(state):
    raw=bytearray(state[0x210:0x324])
    for offset in (24,84):raw[offset]=0
    return bytes(raw)


def validate(cp,*,prepared=True,allow_scene=False):
    cp.validate()
    if (not enabled(cp) or cp.sequence!=11 or cp.state[0x1e8] or cp.state[0x219]!=3
            or cp.sources.get('offered_sequence_11')!=scene.SE11_SHA
            or digest(authored_sequence(cp.state))!=scene.SE11_SHA):
        raise ValueError('requires the pinned ordinary SE11 mixed event')
    stage=read(cp.state,0x1f4)
    if stage not in ((0,1,2) if allow_scene else (0,1)):
        raise ValueError('mixed cursor does not identify an admitted fight')
    if prepared and (cp.sources.get('mixed_resolved_sequence_11')!=digest(cp.state[0x210:0x324])
            or f'mixed_setup_11_{min(stage,1)}' not in cp.sources):
        raise ValueError('mixed resolved record or stage setup binding differs')
    return stage


def prepare(cp,match):
    stage=validate(cp,prepared=False)
    if cp.phase!='awaiting_result':raise ValueError('mixed fight requires an unconsumed checkpoint')
    if stage and (cp.sources.get('mixed_resolved_sequence_11')!=digest(cp.state[0x210:0x324])
            or 'mixed_setup_11_0' not in cp.sources):
        raise ValueError('mixed continuation changed its retained lineup or skipped a prepared fight')
    if any(read(cp.state,0x228+60*i,'b') not in match.pools[112+i] for i in range(2)):
        raise ValueError('mixed opponent is outside its original resolved pool')
    setup=match.configure_resolved_pages(cp.state,cp.profile)
    plan=match_plan(cp.state,cp.profile,match.roster)
    if tuple(setup['roster_ids'])!=plan.roster_ids or tuple(setup['core_ids'])!=plan.core_ids:
        raise AssertionError('original mixed resolved setup differs')
    front=bytearray(cp.frontend)
    write(front,0x18,plan.core_ids[0]);write(front,0x1c,plan.roster_ids[1]);write(front,0x70,-1)
    context=dict(policy=POLICY,sequence=11,stage=stage,setup=setup,
        health_recovery=False,opponents_rerolled=False,
        authored_setup=[plan.field_0d,plan.field_18,plan.field_19],
        combat='DJFFNY combat and AI; donor tuning omitted',donor_intro='omitted')
    sources={k:v for k,v in cp.sources.items() if stage or not k.startswith('mixed_setup_11_')}
    sources.update(parent_checkpoint=digest(encode(cp)),
        mixed_resolved_sequence_11=digest(cp.state[0x210:0x324]))
    sources[f'mixed_setup_11_{stage}']=digest(json_bytes(context))
    return replace(cp,frontend=bytes(front),sources=sources),context


def description(cp):
    stage=validate(cp)
    return dict(policy=POLICY,event='Two fights and a story scene',stage=stage,
        stage_count=3,fight_count=2,donor_intro='omitted',
        combat='DJFFNY combat and AI; donor tuning omitted')


def opponent_alias(fighter):
    if fighter.donor_roster!=60:return None
    if fighter.core!=8 or fighter.host_frontend_id!=80 or fighter.model!='V2IP_114B':
        raise ValueError('mixed Sticky alternate declaration differs')
    return dict(donor_core=8,native_core=7,model='V2IP_114B',
        identity='Original native alternate outfit uses base combat core; donor core preserved.')
