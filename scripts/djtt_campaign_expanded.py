"""Opt-in source-pinned automatic compound and fight-to-phase research gates.

Native research presentation uses a labelled Terrordome for every stage;
original arenas and rule fields remain in the checkpoint. Donor intros, AI
and field0d behavior are not imported. This is not combat-rule equivalence.
"""
from dataclasses import replace
import djtt_campaign_limb as limb
from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_story_rewards import read,write,apply_rewards
from djtt_story_match import match_plan

POLICY='djtt-expanded-story-temporary-terrordome-1'
SOURCE='prototype_expanded_story_policy'
SE635_SHA='4f82dbe4b759bd2d7e234a895afdbb4a3ec6d29285acb47b10f8ff7cec0bf1e8'
# SE172 is pinned below from the audited local record, never included as bytes.
SE172_SHA='6cc32508431c711a1e1d858332509cb3cd0dcad2f3ea6278f5c0f65b8e5d5b84'
RECORDS={635:SE635_SHA,172:SE172_SHA}
ROSTERS={635:((55,),(13,),(21,)),172:((48,),)}
POLICY_HASH=digest(json_bytes(dict(policy=POLICY,records=RECORDS,rosters=ROSTERS)))


def enabled(cp):
    value=cp.sources.get(SOURCE)
    if value is not None and (value!=POLICY_HASH or not limb.enabled(cp)):
        raise ValueError('expanded-story policy or mapped limbs differ')
    return value is not None


def start(cp,requested=False):
    if enabled(cp) and not requested:raise ValueError('expanded checkpoint requires its explicit policy')
    if requested and not limb.enabled(cp):raise ValueError('expanded story requires mapped limbs')
    return replace(cp,sources={**cp.sources,SOURCE:POLICY_HASH}) if requested else cp


def registered(cp):return enabled(cp) and cp.sequence in RECORDS


def record_available(sequence,data):
    return sequence==172 and digest(data)==RECORDS[172]


def authored(state,count):
    raw=bytearray(state[0x210:0x324])
    for stage in range(count):raw[24+60*stage]=0
    return bytes(raw)


def validate(cp,*,prepared=True):
    cp.validate();count=3 if cp.sequence==635 else 1
    if (not registered(cp) or cp.profile[0xd]!=0 or cp.phase!='awaiting_result' or cp.state[0x219]!=count
            or cp.state[0x1e8]!=int(cp.sequence==635)
            or digest(authored(cp.state,count))!=RECORDS[cp.sequence]
            or cp.sources.get(('automatic' if cp.sequence==635 else 'offered')+f'_sequence_{cp.sequence}')!=RECORDS[cp.sequence]):
        raise ValueError('expanded event source or original dispatch differs')
    stage=read(cp.state,0x1f4)
    if not 0<=stage<count:raise ValueError('expanded stage cursor differs')
    if any(read(cp.state,0x228+60*i,'b') not in ROSTERS[cp.sequence][i] for i in range(count)):
        raise ValueError('expanded resolved opponent is outside qualified research variants')
    if cp.sequence==635 and cp.profile[0x46]!=0:raise ValueError('automatic compound requires the post-phase profile')
    if cp.sequence==172 and cp.profile[0x46]!=1:raise ValueError('phase-boundary fight requires its original pre-phase profile')
    if prepared and (cp.sources.get(f'expanded_resolved_{cp.sequence}')!=digest(cp.state[0x210:0x324])
            or f'expanded_setup_{cp.sequence}_{stage}' not in cp.sources):
        raise ValueError('expanded resolved/setup binding differs')
    return stage,count


def prepare(cp,match):
    if 'expanded_pending_notification' in cp.sources:raise ValueError('terminal result already consumed; notification/recruitment must finish before another fight')
    stage,count=validate(cp,prepared=False)
    for i in range(count):
        pool=read(cp.state,0x226+60*i,'h');opponent=read(cp.state,0x228+60*i,'b')
        if opponent not in match.pools[pool]:raise ValueError('expanded opponent is outside original pool')
    if stage and (cp.sources.get(f'expanded_resolved_{cp.sequence}')!=digest(cp.state[0x210:0x324])
            or f'expanded_setup_{cp.sequence}_{stage-1}' not in cp.sources):
        raise ValueError('expanded continuation rerolled or lacks its preceding stage')
    setup=match.configure_resolved_pages(cp.state,cp.profile);plan=match_plan(cp.state,cp.profile,match.roster)
    context=dict(policy=POLICY,sequence=cp.sequence,stage=stage,setup=setup,
        opponents_rerolled=False,health_recovery=False,native_arena=6,
        omitted='Donor intros, AI and field0d behavior; native one-on-one cage combat is an explicit approximation.')
    key=f'expanded_setup_{cp.sequence}_{stage}'
    if cp.sources.get(key)==digest(json_bytes(context)):
        validate(cp);return cp,context
    front=bytearray(cp.frontend);write(front,0x18,plan.core_ids[0]);write(front,0x1c,plan.roster_ids[1]);write(front,0x70,-1)
    sources={**cp.sources,'parent_checkpoint':digest(encode(cp)),
        f'expanded_resolved_{cp.sequence}':digest(cp.state[0x210:0x324]),key:digest(json_bytes(context))}
    return replace(cp,frontend=bytes(front),sources=sources),context


def display(cp,plan,match,fighters,venues):
    stage,count=validate(cp)
    for i in range(count):
        f=fighters[read(cp.state,0x228+60*i,'b')]
        if f.host_frontend_id is None or f.host_name.startswith('---') or f.core!=match.roster[f.donor_roster]:
            raise ValueError('expanded fighter has no playable native declaration')
    if not any(v.host_frontend_id==6 and v.filename=='V2BG_19A'for v in venues):
        raise ValueError('expanded temporary arena identity differs')
    return dict(policy=POLICY,event=(f'Fight {stage+1}/3: {fighters[plan.roster_ids[1]].donor_name}' if count==3 else f'{fighters[plan.roster_ids[1]].donor_name}: fight leading to phase exit'),
        temporary_arena=True,native_arena=6,native_arena_name='The Terrordome',native_match_type=21,
        authored_arena=plan.venue_id,authored_setup=[plan.field_0d,plan.field_18,plan.field_19],
        donor_intro='omitted',donor_rule_0d='not imported; host one-on-one cage approximation',
        combat='DJFFNY CAP combat and AI; donor tuning omitted')


def pending(cp,parent):
    return registered(cp) and parent.get('pending_notification')==7


def bind_pending(cp,parent):
    return replace(cp,sources={**cp.sources,'expanded_pending_notification':digest(json_bytes(parent))})


def manifest(cp,parent):
    stage,count=validate(cp)
    if (cp.sequence!=635 or stage!=2 or parent.get('sequence')!=635 or parent.get('stage')!=2 or type(parent.get('won')) is not bool or not pending(cp,parent) or parent.get('terminal') is not False
            or parent.get('terminal_status')!=3 or not cp.state[0x201]
            or parent.get('output_pages_sha256')!=digest(cp.state+cp.profile+cp.unlocks+cp.frontend)
            or cp.sources.get('expanded_pending_notification')!=digest(json_bytes(parent))):
        raise ValueError('notification7 requires its consumed actual/supplied terminal result')
    identifier=digest(json_bytes(dict(policy=POLICY,before=digest(encode(cp)),parent=digest(json_bytes(parent)))))
    page=dict(number=0,kind='notification',notification=7,subtitle='Compound completion / temporary narration',
        body='DJTT notification 7 is not yet reproduced.\nContinue to the original completion dispatch.\nCrew recruitment may be the next unsupported frontend; rewards remain pending there.')
    page['token']=digest(json_bytes(dict(action=identifier,number=0,page=page)))
    return dict(schema='djtt-scene-confirmation-action-1',policy=POLICY,id=identifier,before_sha256=digest(encode(cp)),
        parent_receipt_sha256=digest(json_bytes(parent)),event=-1,notification=7,pages=[page],
        inherited_won=parent['won'],new_fight_result=False,
        parent_evidence='actual-native-result' if parent.get('played_fight') is True else 'supplied-outcome')


def complete_frontend(cp,parent,accepted,oracle):
    action=manifest(cp,parent)
    if tuple(accepted)!=tuple(p['token']for p in action['pages']):raise ValueError('notification7 remains unconfirmed')
    flags=int(parent['won']);s=bytearray(cp.state);s[0x202]=1
    before=(bytes(s),cp.profile,cp.unlocks,cp.frontend)
    init,_=oracle.initialize_notification((cp.state,cp.profile,cp.unlocks,cp.frontend),flags,7)
    dispatch,_=oracle.dispatch_family(before,flags,entry=0xb7b7c,expected=before,reset_object=False)
    recruiting=dispatch.get('queue')==['0xb1bc0','0xb1ca4',7]
    if dispatch['boundary']!='0x133ff4' and not recruiting:raise ValueError('notification7 selects an unregistered intervening frontend')
    proof=None if recruiting else oracle.finish_notification(before,flags)
    after=before if recruiting else apply_rewards(*before,flags,oracle.tables)
    confirmation=digest(json_bytes(dict(action=action['id'],accepted=list(accepted))))
    receipt=dict(schema='djtt-frontend-action-receipt-1',policy=POLICY,sequence=635,stage=2,
        action_sha256=digest(json_bytes(action)),confirmation_sha256=confirmation,before_sha256=digest(encode(cp)),
        parent_receipt_sha256=digest(json_bytes(parent)),confirmed_pages=0,notification=7,
        inherited_won=bool(flags),new_fight_result=False,performance_credit=0,
        authored_cash_delta=read(after[1],0x18)-read(cp.profile,0x18),terminal=not recruiting,milestone_dispatch=-1,
        original_checks=dict(initialization=init,dispatch=dispatch,complete_callback=proof),output_pages_sha256=digest(b''.join(after)))
    if 'prototype_crew_recruitment_policy' in cp.sources:
        from djtt_campaign_recruitment import enabled as crew_enabled
        if crew_enabled(cp):receipt['parent_evidence']=action['parent_evidence']
    if recruiting:receipt.update(awaiting_crew_selection=True,rewards_applied=False,frontier='Original crew recruitment queue; no terminal event rewards applied.')
    done=replace(cp,phase='complete',state=after[0],profile=after[1],unlocks=after[2],frontend=after[3],
        receipts=(confirmation,),earnings_receipt=digest(json_bytes(receipt)))
    done.validate();return done,receipt


def canonical_submission_loss(cp,actual,verifier):
    """Use zero-HP legacy input only when original persistent recovery is equal.

    Retain actual capture/summary/result9 and raw limbs. This does not admit a
    high-health submission or any result33/nonregistered nonzero-health loss.
    """
    import struct
    from djtt_story_result import result_dialogue,retain_health
    if not registered(cp) or actual['code']!=9 or actual['winners']!=2:
        raise ValueError('nonzero losing-player health needs a donor carry policy')
    actor=next(v for v in actual['fighters']if v['slot']==0)
    if not 0<actor['health']<=actor['capacity']:raise ValueError('submission health outside captured capacity')
    words=tuple(actor['health_words'])+tuple(actor['limb_words'])
    raw=struct.pack('<7I',*words);canonical=struct.pack('<7I',0,*words[1:])
    _,front=result_dialogue(cp.state,cp.frontend,0)
    carried=retain_health(cp.state,cp.profile,front,raw,0)
    equivalent=retain_health(cp.state,cp.profile,front,canonical,0)
    if carried!=equivalent:raise ValueError('submission health exceeds the original recovery floor; no canonical loss projection')
    proof_raw=verifier.result.transfer_health(cp.state,cp.profile,front,raw,0)
    proof_zero=verifier.result.transfer_health(cp.state,cp.profile,front,canonical,0)
    return (0,words[1]),dict(policy=POLICY,kind='submission-loss-below-original-recovery-floor',
        native_current_word=words[0],projected_current_word=0,raw_health_sha256=digest(raw),
        canonical_health_sha256=digest(canonical),persistent_profile_sha256=digest(carried),
        original_raw=proof_raw,original_canonical=proof_zero,persistent_pages_identical=True)
