"""Explicit SE16 either-outcome and SE26 loss-only fight/scene policies.

SE11's published policy stays unchanged. This additional registration requires
its own opt-in and a direct, original-checked reward caller with no notice4.
"""
from dataclasses import replace

import djtt_campaign_mixed as mixed
import djtt_campaign_presentation as presentation
from djtt_story import event_dialogue,advance_story_pages
from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_story_milestones import milestone_notifications
from djtt_story_rewards import apply_rewards,read

POLICY='djtt-se16-either-outcome-scene-1'
HASH=digest(POLICY.encode('ascii'))
SOURCE='prototype_either_scene_policy'
SE16_SHA='b5f150da2bc99b487dc3fa650a51cbb8136a028cded397db2707a2a6e4b4878f'
LOSS_POLICY='djtt-se26-loss-only-scene-1'
LOSS_HASH=digest(LOSS_POLICY.encode('ascii'))
LOSS_SOURCE='prototype_loss_scene_policy'
SE26_SHA='4d456a60780def6d1e491bef668b45ec76e5f74a5db4da5744cb6af0cfbb04f4'


def enabled(cp):
    value=cp.sources.get(SOURCE)
    if value is not None and (value!=HASH or not mixed.enabled(cp) or not presentation.enabled(cp)):
        raise ValueError('either-outcome scene policy or prerequisites differ')
    return value is not None


def start(cp,requested=False):
    if enabled(cp) and not requested:raise ValueError('either-outcome checkpoint requires explicit policy')
    if not requested:return cp
    if not mixed.enabled(cp) or not presentation.enabled(cp):
        raise ValueError('either-outcome scene requires mixed and automatic story policies')
    return replace(cp,sources={**cp.sources,SOURCE:HASH})


def loss_enabled(cp):
    value=cp.sources.get(LOSS_SOURCE)
    if value is not None and (value!=LOSS_HASH or not enabled(cp)):
        raise ValueError('loss-only scene policy or either-outcome prerequisite differs')
    return value is not None


def start_loss(cp,requested=False):
    if loss_enabled(cp) and not requested:raise ValueError('loss-scene checkpoint requires explicit policy')
    if not requested:return cp
    if not enabled(cp):raise ValueError('loss-only scene requires the either-outcome policy')
    return replace(cp,sources={**cp.sources,LOSS_SOURCE:LOSS_HASH})


def record_available(sequence,data):
    return sequence==26 and digest(data)==SE26_SHA


def specification(cp):
    if cp.sequence==16 and enabled(cp):
        return dict(sequence=16,policy=POLICY,sha=SE16_SHA,pool=84,venue=4,native=8,
            arena='Dragon House',setup=(2,0,-1),event=973,pages=2,automatic=1,
            source='automatic_sequence_16',context='automatic_context_16',
            resolved='automatic_resolved_sequence_16',required_won=None,
            label='Mandatory encounter / story follows either outcome')
    if cp.sequence==26 and loss_enabled(cp):
        return dict(sequence=26,policy=LOSS_POLICY,sha=SE26_SHA,pool=64,venue=1,native=1,
            arena='The Foundation',setup=(2,9,1),event=891,pages=8,automatic=0,
            source='offered_sequence_26',context='offered_context_26',
            resolved='loss_scene_resolved_sequence_26',required_won=False,
            label='Trick / story follows a loss')
    raise ValueError('unregistered direct story-scene event')


def authored(state):
    raw=bytearray(state[0x210:0x324]);raw[24]=0
    return bytes(raw)


def validate(cp,*,scene=False):
    cp.validate()
    spec=specification(cp)
    stage=1 if scene else 0
    if (cp.phase!='awaiting_result' or cp.state[0x1e8]!=spec['automatic']
            or cp.state[0x219]!=2 or read(cp.state,0x1f4)!=stage
            or cp.sources.get(spec['source'])!=spec['sha'] or digest(authored(cp.state))!=spec['sha']
            or cp.sources.get(spec['resolved'])!=digest(cp.state[0x210:0x324])
            or spec['context'] not in cp.sources or cp.profile[0x46]!=1
            or read(cp.state,0x21c+60*stage)!=(0 if scene else 1)):
        raise ValueError('requires a source-bound registered direct-scene fight or scene')


def bind(cp,match):
    spec=specification(cp)
    if (cp.sources.get(spec['source'])!=spec['sha'] or digest(authored(cp.state))!=spec['sha']):
        raise ValueError('direct-scene preparation source differs')
    cp=replace(cp,sources={**cp.sources,spec['resolved']:digest(cp.state[0x210:0x324])})
    validate(cp)
    roster=read(cp.state,0x228,'b')
    if roster not in match.pools[spec['pool']]:raise ValueError('resolved opponent is outside its original story pool')
    setup=match.configure_resolved_pages(cp.state,cp.profile)
    return cp,dict(policy=spec['policy'],setup=setup,opponents_rerolled=False,health_recovery=False)


def display(cp,plan,fighters,venues):
    validate(cp)
    spec=specification(cp)
    fighter=fighters[plan.roster_ids[1]]
    if (plan.venue_id!=spec['venue'] or (plan.field_0d,plan.field_18,plan.field_19)!=spec['setup']
            or venues[spec['venue']].host_frontend_id!=spec['native'] or fighter.host_frontend_id is None
            or fighter.host_name.startswith('---') or fighter.core!=plan.core_ids[1]):
        raise ValueError('direct-scene event requires its declared opponent and matched arena')
    result=dict(policy=spec['policy'],event=spec['label'],
        temporary_arena=False,native_arena=spec['native'],native_arena_name=spec['arena'],authored_arena=spec['venue'],
        authored_setup=list(spec['setup']),donor_intro='omitted',combat='DJFFNY combat and AI; donor tuning omitted')
    if cp.sequence==26:result['native_match_type']=2
    return result


def validate_parent(cp,parent):
    validate(cp,scene=True)
    spec=specification(cp)
    if (read(cp.state,0x266,'h')!=spec['event'] or read(cp.state,0x2f4,'h')!=-1
            or parent.get('schema') not in ('djtt-native-prototype-stage-receipt-1','djtt-prototype-stage-receipt-1')
            or parent.get('sequence')!=cp.sequence or parent.get('stage')!=0 or parent.get('stage_kind')!=1
            or type(parent.get('won')) is not bool or parent.get('terminal') is not False
            or spec['required_won'] is not None and parent.get('won') is not spec['required_won']
            or parent.get('next_stage')!=1 or parent.get('status')!=0
            or parent.get('original_progression_checked') is not True
            or parent.get('output_pages_sha256')!=digest(cp.state+cp.profile+cp.unlocks+cp.frontend)):
        raise ValueError('direct scene requires its original-checked preceding outcome')
    return int(parent['won'])


def terminal_pages(cp,flags,tables):
    status,s,p=advance_story_pages(cp.state,cp.profile,flags)
    milestone,s,p=milestone_notifications(s,p)
    # The count24/tier61..80 path sets this flag yet returns -1, including
    # the original unchecked adjacent history-byte write. SE26 reaches it;
    # its complete direct caller is separately qualified with that flag set.
    flag_ok=(not s[0x1f8] or cp.sequence==26 and s[0x1f8]==1
        and read(p,0x14,'H')==24 and 61<=p[0x44]<81 and 61<=p[0x45]<81)
    if status!=3 or milestone!=-1 or not flag_ok:
        raise ValueError('direct story-scene terminal dispatch differs')
    before=(s,p,cp.unlocks,cp.frontend)
    return before,apply_rewards(*before,flags,tables)


def manifest(cp,parent,ev,tables):
    flags=validate_parent(cp,parent);parsed=event_dialogue(ev)
    spec=specification(cp)
    if len(parsed['pages'])!=spec['pages']:raise ValueError('direct story-scene page count differs')
    identifier=digest(json_bytes(dict(policy=spec['policy'],before=digest(encode(cp)),
        parent_receipt=digest(json_bytes(parent)),ev_sha256=digest(ev))))
    pages=[dict(kind='dialogue',speaker=p['speaker_slot'],body='\n'.join(p['lines'][:p['declared_line_count']])) for p in parsed['pages']]
    for number,page in enumerate(pages):
        page.update(number=number,token=digest(json_bytes(dict(action=identifier,number=number,page=page))))
    terminal_pages(cp,flags,tables)
    return dict(schema='djtt-scene-confirmation-action-1',policy=spec['policy'],id=identifier,
        before_sha256=digest(encode(cp)),parent_receipt_sha256=digest(json_bytes(parent)),
        event=spec['event'],notification=-1,dialogue_pages=spec['pages'],pages=pages,inherited_won=bool(flags),new_fight_result=False,
        parent_evidence='actual-native-result' if parent.get('played_fight') is True else 'supplied-outcome')


def complete(cp,parent,ev,accepted,tables,*,verifier=None,oracle=None):
    action=manifest(cp,parent,ev,tables);flags=int(action['inherited_won'])
    if tuple(accepted)!=tuple(p['token'] for p in action['pages']):raise ValueError('direct scene has unconfirmed pages')
    before,after=terminal_pages(cp,flags,tables);proof={}
    if oracle:proof['direct_scene_caller']=oracle.close((cp.state,cp.profile,cp.unlocks,cp.frontend),flags,**(
        dict(sequence=cp.sequence) if cp.sequence!=16 else {}))
    if verifier:proof['rewards']=verifier.rewards.compare(before,flags,expected=after)
    confirmations=digest(json_bytes(dict(action=action['id'],accepted=list(accepted))))
    receipt=dict(schema='djtt-frontend-action-receipt-1',policy=action['policy'],sequence=cp.sequence,stage=1,
        action_sha256=digest(json_bytes(action)),confirmation_sha256=confirmations,
        before_sha256=action['before_sha256'],parent_receipt_sha256=action['parent_receipt_sha256'],
        confirmed_pages=action['dialogue_pages'],notification=-1,inherited_won=bool(flags),new_fight_result=False,
        authored_cash_delta=read(after[1],0x18)-read(cp.profile,0x18),performance_credit=0,
        milestone_dispatch=-1,terminal=True,original_checks=proof,output_pages_sha256=digest(b''.join(after)))
    done=replace(cp,phase='complete',state=after[0],profile=after[1],unlocks=after[2],frontend=after[3],
        receipts=(confirmations,),earnings_receipt=digest(json_bytes(receipt)))
    done.validate();return done,receipt
