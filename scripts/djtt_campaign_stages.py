"""Opt-in, original-checked continuation for the first three-fight event.

Native combat/AI remain DJFFNY's. The original EV dispatcher is represented by
a labelled notice; supplied-outcome controls are separate from played fights.
"""
from dataclasses import replace

import djtt_campaign_limb as limb
from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_story_match import match_plan
from djtt_story_rewards import read,write

POLICY='djtt-three-fight-se6-caller-statistics-1'
SOURCE='prototype_compound_story_policy'
POLICY_HASH=digest(POLICY.encode('ascii'))
SE6_SHA='cb58d996dac0c90cc2cd050e02438645d8eb8d7161457c16107f4fe17ab715ca'


def enabled(cp):
    value=cp.sources.get(SOURCE)
    if value is not None and (value!=POLICY_HASH or not limb.enabled(cp)):
        raise ValueError('compound policy or mapped-limb prerequisite differs')
    return value is not None


def start(cp,requested=False):
    if enabled(cp) and not requested:raise ValueError('compound checkpoint requires its explicit session policy')
    if requested and not limb.enabled(cp):raise ValueError('compound story requires mapped limbs')
    return replace(cp,sources={**cp.sources,SOURCE:POLICY_HASH}) if requested else cp


def record_available(sequence,data):
    return sequence==6 and digest(data)==SE6_SHA


def authored_sequence(state):
    """Only the three destination opponent bytes change during resolution."""
    data=bytearray(state[0x210:0x324])
    for i in range(3):data[24+60*i]=0
    return bytes(data)


def validate(cp,*,prepared=True):
    if not enabled(cp) or cp.sequence!=6 or cp.state[0x1e8] or cp.state[0x219]!=3:
        raise ValueError('requires the registered ordinary three-fight event')
    if cp.sources.get('offered_sequence_6')!=SE6_SHA or digest(authored_sequence(cp.state))!=SE6_SHA:
        raise ValueError('compound authored source differs')
    stage=read(cp.state,0x1f4)
    if not 0<=stage<3:raise ValueError('compound stage cursor differs')
    for i in range(3):
        at=0x21c+60*i
        if (read(cp.state,at)!=1 or read(cp.state,at+8,'b')!=-1
                or not 0<=read(cp.state,at+12,'b')<68
                or read(cp.state,at+10,'h')!=(109,110,111)[i]
                or read(cp.state,at+16,'b')!=4
                or read(cp.state,at+48)!=(1 if i<2 else 0) or read(cp.state,at+52)!=0
                or read(cp.state,at+56)!=(0 if i<2 else 1)
                or tuple(read(cp.state,at+q,'b') for q in (13,24,25))!=(2 if i<2 else 0,0,-1)):
            raise ValueError('compound stage identities or setup differ')
    if prepared and (cp.sources.get('compound_resolved_sequence_6')!=digest(cp.state[0x210:0x324])
                     or f'compound_setup_6_{stage}' not in cp.sources):
        raise ValueError('compound resolved stage or setup binding differs')
    return stage


def prepare(cp,match):
    """Preserve original resolved IDs, RNG and carried health; configure once."""
    stage=validate(cp,prepared=False)
    if cp.phase!='awaiting_result':raise ValueError('compound stage requires an unconsumed result boundary')
    if stage and cp.sources.get('compound_resolved_sequence_6')!=digest(cp.state[0x210:0x324]):
        raise ValueError('compound continuation changed its resolved sequence')
    if stage and f'compound_setup_6_{stage-1}' not in cp.sources:
        raise ValueError('compound continuation has no preceding prepared stage')
    if any(read(cp.state,0x228+60*i,'b') not in match.pools[109+i] for i in range(3)):
        raise ValueError('compound resolved opponent is outside its original pool')
    setup=match.configure_resolved_pages(cp.state,cp.profile)
    plan=match_plan(cp.state,cp.profile,match.roster)
    if tuple(setup['roster_ids'])!=plan.roster_ids or tuple(setup['core_ids'])!=plan.core_ids:
        raise AssertionError('original resolved stage setup differs')
    front=bytearray(cp.frontend)
    write(front,0x18,plan.core_ids[0]);write(front,0x1c,plan.roster_ids[1]);write(front,0x70,-1)
    context=dict(policy=POLICY,sequence=6,stage=stage,setup=setup,
        health_recovery=False,opponents_rerolled=False,donor_ev='omitted in native research presentation')
    sources={k:v for k,v in cp.sources.items() if stage or not k.startswith('compound_setup_6_')}
    sources.update({'parent_checkpoint':digest(encode(cp)),
        'compound_resolved_sequence_6':digest(cp.state[0x210:0x324]),
        f'compound_setup_6_{stage}':digest(json_bytes(context))})
    return replace(cp,frontend=bytes(front),sources=sources),context


def description(cp):
    stage=validate(cp)
    return dict(policy=POLICY,event='Three-fight event',stage=stage,stage_count=3,
                donor_intro='omitted',combat='DJFFNY combat and AI; donor tuning omitted')
