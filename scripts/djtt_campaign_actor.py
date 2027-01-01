"""Source-pinned SE640 fighter choice and attached EV1013 before combat.

Resolve opponents once before choice. Native presentation is a separate policy;
this action never invents a fight, result, reward, health transfer or RNG draw.
"""
from dataclasses import asdict,replace
import djtt_campaign_recruitment as recruitment
from djtt_crew_actor import offered_rows,selected_actor,commit_actor
from djtt_story import event_dialogue
from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_story_match import match_plan
from djtt_story_rewards import read,write

POLICY='djtt-se640-crew-actor-and-prelude-1'
SOURCE='prototype_crew_actor_policy'
SE_SHA='ce0e0b574e15d7ba224afa89e1eef59123a442903e7393716c27c9e8effb1927'
PRELUDE_SHA='c0983f968ea94f316fcd569490670cc48c4ea1344b90fbf8bdad86050ac9bb21'
SCENE_SHA='90b692769f008daf3760496951f7d394129ca9e621299c3391dec57381c94520'
POLICY_HASH=digest(json_bytes(dict(policy=POLICY,se=SE_SHA,prelude=PRELUDE_SHA,scene=SCENE_SHA)))


def enabled(cp):
    value=cp.sources.get(SOURCE)
    if value is not None and (value!=POLICY_HASH or not recruitment.enabled(cp)):
        raise ValueError('crew actor policy or recruitment prerequisites differ')
    return value is not None


def start(cp,requested=False):
    if enabled(cp) and not requested:raise ValueError('crew actor checkpoint requires its explicit policy')
    if requested and not recruitment.enabled(cp):raise ValueError('crew actors require recruitment and expanded story')
    return replace(cp,sources={**cp.sources,SOURCE:POLICY_HASH})if requested else cp


def authored(state):
    raw=bytearray(state[0x210:0x324])
    for stage in range(2):
        raw[20+60*stage]=255
        # The loaded fight's pool resolution replaces its zero placeholder.
        if stage==0:raw[24]=0
    return bytes(raw)


def registered(cp):return cp.sequence==640 and enabled(cp)


def validate(cp,*,allow_scene=False):
    cp.validate()
    if (not registered(cp) or cp.phase!='awaiting_result' or cp.profile[0xd]!=0 or cp.profile[0x46]!=0
            or cp.state[0x219]!=2 or read(cp.state,0x1f4)not in ((0,1)if allow_scene else (0,)) or not cp.state[0x1e8]
            or digest(authored(cp.state))!=SE_SHA or cp.sources.get('automatic_sequence_640')!=SE_SHA
            or read(cp.state,0x228,'b')!=30 or read(cp.state,0x22c,'b')!=14):
        raise ValueError('requires source-pinned automatic SE640 with retained Jervis/venue14')


def prepare(completed,receipt,assets,match,notifier,selector,loader):
    if (not enabled(completed) or completed.sequence!=635 or completed.phase!='complete'
            or receipt.get('schema')!='djtt-crew-selection-receipt-1' or receipt.get('terminal')is not True
            or receipt.get('inherited_won')is not True or completed.earnings_receipt!=digest(json_bytes(receipt))
            or receipt.get('output_pages_sha256')!=digest(completed.state+completed.profile+completed.unlocks+completed.frontend)):
        raise ValueError('SE640 actor choice requires the verified winning compound recruitment receipt')
    from djtt_campaign_automatic import prepare_automatic
    cp,automatic=prepare_automatic(completed,assets,match,notifier,selector,loader,crew_actor=True)
    context=dict(schema='djtt-se640-pre-fight-preparation-1',policy=POLICY,parent_receipt_sha256=digest(json_bytes(receipt)),
        parent_evidence=receipt['parent_evidence'],automatic=automatic,
        output_pages_sha256=digest(cp.state+cp.profile+cp.unlocks+cp.frontend))
    cp=replace(cp,sources={**cp.sources,'crew_actor_pending_640':digest(json_bytes(context))})
    validate(cp);return cp,context


def validate_pending(cp,parent):
    validate(cp)
    if (cp.sources.get('crew_actor_pending_640')!=digest(json_bytes(parent))
            or parent.get('schema')!='djtt-se640-pre-fight-preparation-1' or parent.get('policy')!=POLICY
            or parent.get('output_pages_sha256')!=digest(cp.state+cp.profile+cp.unlocks+cp.frontend)
            or any(read(cp.state,0x224+60*i,'b')!=-1 for i in range(2))):
        raise ValueError('fighter choice is missing its original unresolved-actor parent')


def manifest(cp,parent,ev,fighters):
    validate_pending(cp,parent)
    if digest(ev)!=PRELUDE_SHA:raise ValueError('SE640 pre-fight event differs')
    parsed=event_dialogue(ev)
    if len(parsed['pages'])!=3:raise ValueError('SE640 pre-fight page count differs')
    identifier=digest(json_bytes(dict(policy=POLICY,before=digest(encode(cp)),parent=digest(json_bytes(parent)),ev=PRELUDE_SHA)))
    aliases={55:'Slick Rick',18:'Elephant Man'}
    candidates=[]
    for row,actor in enumerate(offered_rows(cp.profile)):
        label='Created fighter'if actor==-1 else aliases.get(actor,fighters[actor].donor_name.title())
        _,slot=selected_actor(cp.profile,row)
        candidates.append(dict(roster=actor,label=label,health_slot=slot,
            current_hp=read(cp.profile,0x8c+28*slot,'f'),maximum_hp=read(cp.profile,0x90+28*slot,'f')))
    pages=[dict(kind='fighter',subtitle='Choose your fighter / The Bronx',candidates=candidates,
        body='Choose your created fighter or a crew member for this event.\nThe selected fighter carries their own campaign health.')]
    pages.extend(dict(kind='dialogue',speaker=p['speaker_slot'],dialogue_number=i+1,body='\n'.join(p['lines'][:p['declared_line_count']]))for i,p in enumerate(parsed['pages']))
    for number,page in enumerate(pages):page.update(number=number,token=digest(json_bytes(dict(action=identifier,number=number,page=page))))
    return dict(schema='djtt-crew-actor-selection-action-1',policy=POLICY,id=identifier,
        before_sha256=digest(encode(cp)),parent_receipt_sha256=digest(json_bytes(parent)),
        event=1013,notification=-1,pages=pages,dialogue_pages=3,actor_selection=True,pre_fight=True,
        new_fight_result=False,parent_evidence=parent['parent_evidence'])


def complete(cp,parent,ev,accepted,row,oracle,match,fighters):
    action=manifest(cp,parent,ev,fighters)
    if tuple(accepted)!=tuple(p['token']for p in action['pages']):raise ValueError('fighter choice/prelude remain unconfirmed')
    actor,slot=selected_actor(cp.profile,row);pages=(cp.state,cp.profile,cp.unlocks,cp.frontend)
    offer=oracle.offer_rows(pages);commit=oracle.commit(pages,row)
    state=commit_actor(cp.state,cp.profile,row);plan=match_plan(state,cp.profile,match.roster)
    if plan.health_slot!=slot or plan.roster_ids!=(actor,30):raise AssertionError('selected actor/first crew slot differs')
    setup=match.configure_resolved_pages(state,cp.profile)
    if tuple(setup['roster_ids'])!=plan.roster_ids or setup['health_slot']!=slot:raise AssertionError('original selected-actor setup differs')
    front=bytearray(cp.frontend)
    # 81c28 tests roster<68. A crew core can exceed67 (Skull core70).
    write(front,0x18,plan.core_ids[0]if actor==-1 else actor);write(front,0x1c,30);write(front,0x70,-1)
    confirmation=digest(json_bytes(dict(action=action['id'],accepted=list(accepted),selected_row=row)))
    sources={k:v for k,v in cp.sources.items()if k!='crew_actor_pending_640'}
    sources.update(parent_checkpoint=digest(encode(cp)),crew_actor_ready_640=confirmation,
        crew_actor_setup_640=digest(json_bytes(setup)))
    done=replace(cp,state=state,frontend=bytes(front),sources=sources)
    done.validate()
    receipt=dict(schema='djtt-crew-actor-selection-receipt-1',policy=POLICY,sequence=640,
        before_sha256=digest(encode(cp)),parent_receipt_sha256=digest(json_bytes(parent)),action_sha256=digest(json_bytes(action)),
        confirmation_sha256=confirmation,selected_row=row,selected_roster=actor,health_slot=slot,
        prelude_event=1013,confirmed_pages=3,opponents_rerolled=False,rng_draws=0,
        original_checks=dict(offer=offer,commit=commit,setup=setup),match_plan=asdict(plan),
        ready_fight=True,terminal=False,milestone_dispatch=-1,new_fight_result=False,
        authored_cash_delta=0,authored_dp_delta=0,performance_credit=0,
        parent_evidence=parent['parent_evidence'],output_pages_sha256=digest(done.state+done.profile+done.unlocks+done.frontend))
    return done,receipt


def validate_ready(cp,receipt=None):
    validate(cp)
    if 'crew_actor_pending_640'in cp.sources or 'crew_actor_ready_640'not in cp.sources or 'crew_actor_setup_640'not in cp.sources:
        raise ValueError('SE640 fight must follow acknowledged fighter choice and prelude')
    actor=read(cp.state,0x224,'b')
    if actor not in offered_rows(cp.profile) or read(cp.state,0x260,'b')!=actor:
        raise ValueError('fight and subsequent event actor differ from the crew choice')
    if receipt is not None and (receipt.get('schema')!='djtt-crew-actor-selection-receipt-1' or receipt.get('policy')!=POLICY
            or receipt.get('confirmation_sha256')!=cp.sources['crew_actor_ready_640']
            or receipt.get('before_sha256')!=cp.sources.get('parent_checkpoint')
            or receipt.get('selected_roster')!=actor or receipt.get('ready_fight')is not True
            or receipt.get('output_pages_sha256')!=digest(cp.state+cp.profile+cp.unlocks+cp.frontend)):
        raise ValueError('ready fighter differs from its acknowledged prelude receipt')
    return actor


def scene_manifest(cp,parent,ev):
    validate(cp,allow_scene=True)
    if (read(cp.state,0x1f4)!=1 or digest(ev)!=SCENE_SHA or parent.get('sequence')!=640
            or parent.get('stage')!=0 or parent.get('won')is not True or parent.get('terminal')is not False
            or parent.get('next_stage')!=1 or parent.get('output_pages_sha256')!=digest(cp.state+cp.profile+cp.unlocks+cp.frontend)
            or 'crew_actor_ready_640'not in cp.sources):
        raise ValueError('EV1018 requires the verified SE640 winning result')
    parsed=event_dialogue(ev)
    if len(parsed['pages'])!=4:raise ValueError('SE640 winning event page count differs')
    identifier=digest(json_bytes(dict(policy=POLICY,kind='winning-scene',before=digest(encode(cp)),parent=digest(json_bytes(parent)),ev=SCENE_SHA)))
    pages=[dict(kind='dialogue',speaker=p['speaker_slot'],body='\n'.join(p['lines'][:p['declared_line_count']]))for p in parsed['pages']]
    for number,page in enumerate(pages):page.update(number=number,token=digest(json_bytes(dict(action=identifier,number=number,page=page))))
    return dict(schema='djtt-scene-confirmation-action-1',policy=POLICY,id=identifier,
        before_sha256=digest(encode(cp)),parent_receipt_sha256=digest(json_bytes(parent)),event=1018,notification=-1,
        dialogue_pages=4,pages=pages,inherited_won=True,new_fight_result=False,actor_story_scene=True,
        parent_evidence='actual-native-result'if parent.get('played_fight')is True else 'supplied-outcome')


def complete_scene(cp,parent,ev,accepted,oracle):
    from djtt_story import advance_story_pages
    from djtt_story_rewards import apply_rewards
    action=scene_manifest(cp,parent,ev)
    if tuple(accepted)!=tuple(p['token']for p in action['pages']):raise ValueError('SE640 winning event remains unconfirmed')
    status,s,p=advance_story_pages(cp.state,cp.profile,1)
    if status!=3 or p[0x46]!=0 or read(s,0x2f4,'h')!=-1:raise ValueError('SE640 phase0 direct closure differs')
    before=(s,p,cp.unlocks,cp.frontend)
    dispatch,_=oracle.dispatch_family((cp.state,cp.profile,cp.unlocks,cp.frontend),1,expected=before)
    if dispatch['boundary']!='0x133ff4':raise ValueError('SE640 winning scene selected another frontend')
    closure=oracle.finish_notification(before,1)
    if closure['queue']!=['0x125a64','0x125b4c',0]:raise ValueError('SE640 direct reward queue differs')
    after=apply_rewards(*before,1,oracle.tables)
    confirmation=digest(json_bytes(dict(action=action['id'],accepted=list(accepted))))
    receipt=dict(schema='djtt-frontend-action-receipt-1',policy=POLICY,sequence=640,stage=1,
        before_sha256=digest(encode(cp)),parent_receipt_sha256=digest(json_bytes(parent)),action_sha256=digest(json_bytes(action)),
        confirmation_sha256=confirmation,confirmed_pages=4,notification=-1,inherited_won=True,
        terminal=True,milestone_dispatch=-1,new_fight_result=False,performance_credit=0,
        authored_cash_delta=read(after[1],0x18)-read(cp.profile,0x18),authored_dp_delta=read(after[1],0x1c)-read(cp.profile,0x1c),
        original_checks=dict(dispatch=dispatch,closure=closure),output_pages_sha256=digest(b''.join(after)))
    done=replace(cp,phase='complete',state=after[0],profile=after[1],unlocks=after[2],frontend=after[3],
        receipts=(confirmation,),earnings_receipt=digest(json_bytes(receipt)))
    done.validate();return done,receipt


def native_plan(cp,serial,match,fighters,venues,host):
    import struct
    import djtt_campaign_limb as limb
    from djtt_crew_health import native_source,validated_player
    actor=validate_ready(cp)
    if type(serial)is not int or not 1<=serial<=100:raise ValueError('invalid actor match serial')
    plan=match_plan(cp.state,cp.profile,match.roster);opponent=fighters[30]
    if (plan.mode!=2 or plan.roster_ids!=(actor,30)or not 0<plan.health_ratio<=1 or
            (opponent.host_frontend_id,opponent.core,opponent.model)!=(61,67,'V2IP_202A')or
            not any(v.host_frontend_id==6 and v.filename=='V2BG_19A'for v in venues)):
        raise ValueError('SE640 native actor/opponent/temporary arena differs')
    description=dict(policy=POLICY,event='Jervis / selected crew fighter',temporary_arena=True,
        native_arena=6,native_arena_name='The Terrordome',native_match_type=21,authored_arena=14,
        authored_setup=[plan.field_0d,plan.field_18,plan.field_19],donor_intro='omitted',
        donor_rule_0d='not imported; native one-on-one cage approximation',
        combat='DJFFNY selected-fighter combat and AI; donor tuning omitted')
    result=dict(serial=serial,sequence=640,opponent=61,opponent_core=67,venue=6,
        health_ratio=struct.unpack('<I',struct.pack('<f',plan.health_ratio))[0],checkpoint_sha256=digest(encode(cp)),
        limb_words=list(limb.limb_words(plan.limb_health,initial=True)),limb_policy=limb.POLICY,
        presentation=description,mixed=dict(policy=POLICY,stage=0,stage_count=2,fight_count=1,event='Fighter choice, prelude, fight and winning scene'))
    if actor!=-1:
        p=native_source(host,actor,fighters[actor]);p.update(health_slot=plan.health_slot,
            donor_capacity=struct.unpack_from('<I',cp.profile,0x90+28*plan.health_slot)[0])
        result['native_player']=p;validated_player(result)
    return result


def canonical_submission_loss(cp,actual,verifier,health_words):
    import struct
    from djtt_story_result import result_dialogue,retain_health
    if not registered(cp)or actual['code']!=9 or actual['winners']!=2:raise ValueError('unsupported nonzero-health crew loss')
    native=next(v for v in actual['fighters']if v['slot']==0)
    words=tuple(health_words)+tuple(native['limb_words'])
    raw=struct.pack('<7I',*words);zero=struct.pack('<7I',0,*words[1:])
    _,front=result_dialogue(cp.state,cp.frontend,0)
    retained=retain_health(cp.state,cp.profile,front,raw,0)
    if retained!=retain_health(cp.state,cp.profile,front,zero,0):raise ValueError('crew submission health exceeds original loss recovery floor')
    actual_proof=verifier.result.transfer_health(cp.state,cp.profile,front,raw,0)
    zero_proof=verifier.result.transfer_health(cp.state,cp.profile,front,zero,0)
    return (0,health_words[1]),dict(policy=POLICY,kind='crew-submission-below-original-recovery-floor',
        donor_health_sha256=digest(raw),canonical_health_sha256=digest(zero),persistent_profile_sha256=digest(retained),
        original_checks=dict(actual=actual_proof,zero=zero_proof))
