"""Frozen ordinary-event registrations; donor intros are explicitly omitted.

Matching declarations do not qualify arbitrary opponents or venues. Each
registration pins original record bytes, retained identities and the native
session contract. Older checkpoints keep the same policy hash and plans.
"""
from dataclasses import replace

import djtt_campaign_limb as limb
from djtt_story_campaign import digest,json_bytes
from djtt_story_rewards import read

POLICY='djtt-ordinary-records-no-intros-1'
SOURCE='prototype_ordinary_event_policy'
RECORDS={1044:dict(sequence_sha256='feb43f580a2e09f234f44e29fca29cb43843c954a1da043fa2f32be91eee1ffd',
    roster=15,pool=15,core=56,model='V2IP_004A',frontend=19,donor_venue=16,
    native_venue=17,filename='V2BG_17A',setup=(0,10,0),native_match_type=19,
    opponent_name='Dan G',arena_name='Gun Hill Garage')}
POLICY_HASH=digest(json_bytes(dict(policy=POLICY,records=RECORDS)))


def enabled(cp):
    value=cp.sources.get(SOURCE)
    if value is not None and (value!=POLICY_HASH or not limb.enabled(cp)):
        raise ValueError('ordinary-event policy or mapped-limb prerequisite differs')
    return value is not None


def start(cp,requested=False):
    if enabled(cp) and not requested:raise ValueError('ordinary checkpoint requires its explicit session policy')
    if requested and not limb.enabled(cp):raise ValueError('ordinary events require mapped limbs')
    return replace(cp,sources={**cp.sources,SOURCE:POLICY_HASH}) if requested else cp


def record_available(sequence,data,match,fighters,venues):
    item=RECORDS.get(sequence)
    if item is None or digest(data)!=item['sequence_sha256']:return False
    fighter,arena=fighters[item['roster']],venues[item['donor_venue']]
    return (tuple(match.pools[item['pool']])==(item['roster'],)
        and fighter.host_frontend_id==item['frontend'] and fighter.core==item['core']
        and fighter.model==item['model'] and not fighter.host_name.startswith('---')
        and arena.host_frontend_id==item['native_venue'] and arena.filename==item['filename'])


def description(cp,plan,match,fighters,venues):
    if not enabled(cp) or cp.sequence not in RECORDS:
        raise ValueError('ordinary event is not explicitly registered')
    item=RECORDS[cp.sequence];raw=bytearray(cp.state[0x210:0x324]);raw[24]=0
    if (cp.phase!='awaiting_result' or cp.state[0x1e8]!=0 or cp.state[0x219]!=1
            or plan.stage!=0 or read(cp.state,0x226,'h')!=item['pool']
            or cp.sources.get(f'offered_sequence_{cp.sequence}')!=item['sequence_sha256']
            or f'offered_context_{cp.sequence}' not in cp.sources
            or not record_available(cp.sequence,raw,match,fighters,venues)
            or plan.roster_ids!=(-1,item['roster']) or plan.core_ids!=(86,item['core'])
            or plan.venue_id!=item['donor_venue']
            or (plan.field_0d,plan.field_18,plan.field_19)!=item['setup']):
        raise ValueError('ordinary event differs from original prepared record or native identity')
    return dict(policy=POLICY,event=item['opponent_name'],temporary_arena=False,
        native_arena=item['native_venue'],native_arena_name=item['arena_name'],
        native_match_type=item['native_match_type'],authored_arena=item['donor_venue'],
        authored_setup=list(item['setup']),donor_intro='omitted',
        combat='DJFFNY CAP combat and AI; donor tuning omitted')
