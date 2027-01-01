"""Explicit temporary presentation for registered mandatory DJTT encounters.

Keep authored SE bytes, opponent resolution and progression intact. Only the
native presentation uses a labelled temporary arena and omits donor battle intros. Native
CAP combat/AI remain the host's, as in the ordinary campaign prototype.
"""
from dataclasses import replace

import djtt_campaign_limb as limb
from djtt_story_campaign import digest
from djtt_story_checkpoint import encode
from djtt_story_rewards import read

POLICY = 'djtt-automatic-story-temporary-foundation-no-intros-1'
POLICY_HASH = digest(POLICY.encode('ascii'))
SOURCE = 'prototype_automatic_story_presentation'
TEMPORARY_ARENA = 8
ARENAS = {
    'foundation': (POLICY, 8, 'Foundation'),
    'terrordome': ('djtt-automatic-story-temporary-terrordome-no-intros-1', 6, 'The Terrordome'),
}
# Policy tokens and serialized labels above are frozen for archived receipts.
# Native FE8 resolves to V2BG_05A (Dragon House), not Foundation. Use the
# observed identity for presentation without rewriting old plan hashes.
NATIVE_ARENA_LABELS = {1: 'The Foundation', 8: 'Dragon House', 6: 'The Terrordome', 17: 'Gun Hill Garage'}
HASHES = {digest(v[0].encode('ascii')): k for k,v in ARENAS.items()}
# sequence: (roster, core, authored arena, authored setup, display label)
EVENTS = {
    70: (30, 67, 14, (2, 4, 0), 'Jervis police encounter'),
    75: (60, 8, 10, (0, 13, 0), 'Sticky Fingaz'),
    148: (24, 20, 3, (0, 4, 1), 'Ghostface Killah encounter'),
}


def enabled(cp):
    value = cp.sources.get(SOURCE)
    if value is not None and value not in HASHES:
        raise ValueError('unrecognized automatic story presentation policy')
    if value is not None and not limb.enabled(cp):
        raise ValueError('automatic story presentation requires mapped limb carry')
    return value is not None


def arena_key(cp):
    if not enabled(cp):raise ValueError('automatic presentation policy is not enabled')
    return HASHES[cp.sources[SOURCE]]


def policy(cp):
    return ARENAS[arena_key(cp)][0]


def arena_label(native_id):
    return NATIVE_ARENA_LABELS[native_id]


def start(cp, requested=False,*,temporary_arena=None):
    if enabled(cp) and not requested:
        raise ValueError('automatic story checkpoint requires its explicit session policy')
    if temporary_arena is not None and (not requested or temporary_arena not in ARENAS):
        raise ValueError('temporary arena requires an explicit supported automatic presentation')
    if requested and not limb.enabled(cp):
        raise ValueError('automatic story presentation requires --mapped-limbs')
    if not requested:return cp
    chosen=temporary_arena or (arena_key(cp) if enabled(cp) else 'foundation')
    value=digest(ARENAS[chosen][0].encode('ascii'));sources={**cp.sources,SOURCE:value}
    if enabled(cp) and cp.sources[SOURCE]!=value:
        sources['prototype_presentation_parent']=digest(encode(cp))
    return replace(cp,sources=sources)


def bind_preparation(cp):
    if not enabled(cp) or cp.state[0x1e8]!=1 or cp.sequence not in EVENTS:
        raise ValueError('requires original-prepared registered automatic event')
    return replace(cp,sources={**cp.sources,
        f'automatic_resolved_sequence_{cp.sequence}':digest(cp.state[0x210:0x324])})


def presentation(cp, plan, fighters, venues,*,pools=None):
    """Admit only original-prepared, explicitly registered automatic events."""
    if not enabled(cp):
        raise ValueError('mandatory event requires explicit temporary presentation policy')
    expected = EVENTS.get(cp.sequence)
    if expected is None:
        raise ValueError('mandatory event has no temporary presentation registration')
    roster, core, arena, setup, label = expected
    if cp.sequence==148:
        roster,core=plan.roster_ids[1],plan.core_ids[1]
        authored=bytearray(cp.state[0x210:0x324]);authored[24]=0
        if (pools is None or roster not in pools[108] or read(cp.state,0x226,'h')!=108
                or digest(authored)!=cp.sources.get('automatic_sequence_148')):
            raise ValueError('pooled mandatory encounter differs from original resolution')
        if roster!=24:label='Mandatory story encounter'
    if (cp.state[0x1e8] != 1 or plan.roster_ids != (-1, roster)
            or plan.core_ids != (86, core) or plan.venue_id != arena
            or (plan.field_0d, plan.field_18, plan.field_19) != setup
            or f'automatic_sequence_{cp.sequence}' not in cp.sources
            or cp.sources.get(f'automatic_resolved_sequence_{cp.sequence}') != digest(cp.state[0x210:0x324])
            or f'automatic_context_{cp.sequence}' not in cp.sources):
        raise ValueError('mandatory event differs from original automatic preparation')
    fighter = fighters[roster]
    arena_policy=ARENAS[arena_key(cp)]
    _,native_arena,arena_name=arena_policy
    mapping_ok=venues[4].host_frontend_id==8 if native_arena==8 else any(
        v.host_frontend_id==6 and getattr(v,'filename',None)=='V2BG_19A'
        for v in (venues.values() if isinstance(venues,dict) else venues))
    if (fighter.core != core or fighter.host_frontend_id is None
            or fighter.host_name.startswith('---') or not mapping_ok):
        raise ValueError('mandatory fighter or temporary arena mapping differs')
    result=dict(policy=arena_policy[0], event=label, temporary_arena=True,
        native_arena=native_arena, native_arena_name=arena_name, authored_arena=arena,
        authored_setup=list(setup), donor_intro='omitted',
        combat='DJFFNY CAP combat and AI; donor AI tuning is not imported')
    if cp.sequence==75:
        if fighter.host_frontend_id!=80 or fighter.model!='V2IP_114B':
            raise ValueError('Sticky alternate outfit declaration differs')
        # Original native menu selects model114B with base combat core7.
        # Native7/8 WWAZ/WPAR/MNL and donor7/8 profiles are identical in the
        # audited data. C setup also requires the actual model string.
        result.update(donor_core=8,native_opponent_core=7,native_model='V2IP_114B',
            identity='Original native alternate outfit uses base combat core; declared donor core preserved.')
    return result


def notice(plan,*,assisted=False):
    item = plan.get('presentation')
    if 'physical_venue'in plan:
        from djtt_campaign_physical_venue import plan_bytes as physical_packet
        physical_packet(plan) # The new venue namespace cannot borrow legacy labels.
        return (f'SE{plan["sequence"]:04d} / {item.get("event","Fight")}',
            f'Native arena: {item["native_arena_name"]}. DJTT intro omitted.\nDJFFNY combat and AI.\nDJTT campaign progression.')
    if item is None:
        compound=plan.get('compound') or plan.get('mixed')
        if compound:
            total=compound.get('fight_count',compound['stage_count'])
            return (f'SE{plan["sequence"]:04d} / Fight {compound["stage"]+1}/{total}'+
                    (' / ASSISTED PLAYTEST' if assisted else ''),
                f'Native arena: {arena_label(plan["venue"])}. DJTT intro omitted.\nDJFFNY combat and AI; donor tuning omitted.'+
                ('\nStory scene follows the second win.' if 'mixed' in plan else '')+
                ('\nPlayer-only health/Blazin assistance.' if assisted else ''))
        return None
    event_label=item['event']
    # Serialized research tags use XML <name>, which can be a prototype alias.
    # Preserve archived plan hashes; show the verified dispname/HUD label.
    if item.get('policy')=='djtt-expanded-story-temporary-terrordome-1' and plan.get('opponent_core')==28:
        event_label=event_label.replace('KURUPT','Slick Rick')
    return (f'SE{plan["sequence"]:04d} / {event_label}'+(' / ASSISTED PLAYTEST' if assisted else ''),
        f'{"Temporary" if item.get("temporary_arena",True) else "Native"} arena: {arena_label(item["native_arena"])}. DJTT intro omitted.\nDJFFNY combat and AI.'+
        ('\nDJTT campaign progression.'if item.get('policy')=='djtt-full-campaign-host-combat-placeholder-arenas-1'else'\nDJTT combat rules are approximated by native cage combat.'if item.get('donor_rule_0d')else'')+
        ('\nPlayer-only health/Blazin assistance.' if assisted else ''))
