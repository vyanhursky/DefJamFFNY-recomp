"""Prepare a mandatory automatic event without claiming native presentation.

Keep the automatic selector's authoritative sequence separate from stale map
candidates. Original dispatch/loading/opponent/setup boundaries check this
preparation; native arena, battle intro and combat admission remain separate.
"""
from dataclasses import asdict,replace
import struct

from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_story_conditions import ConditionRandom,condition_table,select_conditions
from djtt_story_notifications import update_notifications,profile_conditions
from djtt_story_match import match_plan
from djtt_story_opponents import resolve_opponents
from djtt_story_rewards import read,write


def selected_story_page(state,selection):
    if (len(state)!=4096 or type(selection.get('automatic')) is not bool
            or type(selection.get('sequence_id')) is not int
            or not 0<=selection['sequence_id']<1270):
        raise ValueError('requires a checked selection and full story page')
    result=bytearray(state);write(result,0,selection['sequence_id']);result[0x1e8]=int(selection['automatic'])
    if selection['reset_candidates']:
        candidates,venues=selection['candidates'],selection['venues']
        if len(candidates)!=15 or len(venues)!=15 or any(len(row)!=7 for row in venues):
            raise ValueError('automatic selector arrays differ')
        struct.pack_into('<15i',result,4,*candidates)
        struct.pack_into('<105i',result,0x40,*[v for row in venues for v in row])
    return bytes(result)


def automatic_selection_page(state,selection):
    if selection.get('automatic') is not True:
        raise ValueError('requires a mandatory automatic selection')
    return selected_story_page(state,selection)


def prepare_automatic(completed,assets,match,notifier,selector,loader,*,either_scene=False,expanded_story=False,crew_actor=False):
    completed.validate()
    area=read(completed.profile,0xd,'B')
    if completed.phase!='complete' or area>4:
        raise ValueError('requires completed supported-area parent')
    m=assets/'maestro';messages=(m/f'arisedata/msg{area}.bin').read_bytes()
    table=(m/f'arisedata/evt{area}.bin').read_bytes()
    rng=ConditionRandom(completed.rng_words,completed.rng_front,completed.rng_rear);rng.draws=completed.rng_draws
    notification=notifier.update(completed.state,completed.profile,messages,tuple(rng.words),front=rng.front,rear=rng.rear)
    s,p=update_notifications(completed.state,completed.profile,messages,notifier.groups,rng)
    proof=selector.select(table,profile_conditions(p,selector.groups),tuple(rng.words),completed.sequence,
        exclusions=(-1,-1),front=rng.front,rear=rng.rear,story_page=s)
    selection=select_conditions(condition_table(table),profile_conditions(p,selector.groups),rng,completed.sequence)
    if selection!=proof['selection']:raise AssertionError('automatic selection differs from original')
    selected=automatic_selection_page(s,selection)
    if read(selected,0x1f4)!=0:
        raise ValueError('automatic first-stage cursor was not reset by prior closure')
    # Selector's ephemeral table pointer is its only additional host fixture.
    from djtt_story_selection_probe import TABLE
    original=bytearray(selected);write(original,0x204,TABLE)
    if digest(original)!=proof['state_sha256']:raise AssertionError('automatic original full story page differs')
    target=selection['sequence_id'];data=(m/f'arisedata/se{target:04d}.bin').read_bytes()
    if len(data)!=276:raise ValueError('automatic sequence must be a complete SE record')
    from djtt_campaign_either_scene import SE16_SHA,enabled
    known_mixed=(either_scene is True and enabled(completed) and target==16
        and digest(data)==SE16_SHA and data[9]==2 and read(data,12)==1 and read(data,72)==0)
    import djtt_campaign_expanded as expanded
    import djtt_campaign_actor as actor
    known_actor=(crew_actor is True and actor.enabled(completed) and target==640 and digest(data)==actor.SE_SHA
        and data[9]==2 and read(data,12)==1 and read(data,72)==0)
    known_compound=(expanded_story is True and expanded.enabled(completed) and target==635 and digest(data)==expanded.SE635_SHA)
    if not known_mixed and not known_compound and not known_actor and (data[9]!=1 or read(data,12)!=1):
        raise ValueError('automatic preparation currently requires a single fight stage')
    dispatch=loader.dispatch(selected,1)
    loading=loader.load(selected,data)
    s=bytearray(selected);s[0x210:0x324]=data;s=bytes(s)
    opponents=match.resolve(s,p,tuple(rng.words),front=rng.front,rear=rng.rear)
    s=resolve_opponents(s,p,match.pools,rng,match.bases)
    # The authored stage arena may differ from the map's selected-venue word.
    # Automatic dispatch does not perform an ordinary map choice/write.
    map_venue=read(s,0x1e4)
    s=match.fill_venue(s,map_venue)
    if known_actor:
        context=dict(notifications=notification,selection=proof,dispatch=dispatch,loading=loading,
            opponents=opponents,selected_map_venue=map_venue,authored_arena=read(s,0x22c,'b'),native_admission=False,
            scope='Original ready loading, retained opponent resolution and venue fill; actor choice/prelude must precede fight configuration.')
        sources={**completed.sources,'parent_checkpoint':digest(encode(completed)),
            'automatic_sequence_640':digest(data),'automatic_context_640':digest(json_bytes(context))}
        cp=replace(completed,sequence=target,phase='awaiting_result',state=s,profile=p,
            rng_words=tuple(rng.words),rng_front=rng.front,rng_rear=rng.rear,rng_draws=rng.draws,
            sources=sources,receipts=(),earnings_receipt=None)
        cp.validate();return cp,context
    setup=(match.configure_resolved_pages(s,p) if known_mixed or known_compound else
        match.configure_pages(s,p,tuple(rng.words),selected_venue=map_venue,front=rng.front,rear=rng.rear))
    plan=match_plan(s,p,match.roster)
    f=bytearray(completed.frontend);write(f,0x18,plan.core_ids[0]);write(f,0x1c,plan.roster_ids[1]);write(f,0x70,-1)
    context=dict(notifications=notification,selection=proof,dispatch=dispatch,loading=loading,
        opponents=opponents,setup=setup,plan=asdict(plan),selected_map_venue=map_venue,
        authored_arena=plan.venue_id,native_admission=False,
        scope='Original checked automatic selection/ready-load/fight setup; no async UI, intro or arena compatibility claim.')
    sources={**completed.sources,'parent_checkpoint':digest(encode(completed)),
        f'automatic_sequence_{target}':digest(data),f'automatic_context_{target}':digest(json_bytes(context))}
    cp=replace(completed,sequence=target,phase='awaiting_result',state=s,profile=p,frontend=bytes(f),
        rng_words=tuple(rng.words),rng_front=rng.front,rng_rear=rng.rear,rng_draws=rng.draws,
        sources=sources,receipts=(),earnings_receipt=None)
    cp.validate();return cp,context
