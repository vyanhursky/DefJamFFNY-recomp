"""Source-selected phase exits: real scene actions, never synthetic fights.

SE21..25 are single kind-0 stages. Original selection/loading and the complete
notification-6 phase/crew/reward callback check their transition. Native text
cards explicitly stand in for illustrated narration; combat stats are absent.
"""
from dataclasses import replace

from djtt_campaign_automatic import automatic_selection_page
from djtt_story import advance_story_pages,event_dialogue
from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_story_conditions import ConditionRandom,condition_table,select_conditions
from djtt_story_initialization import initialize_crew
from djtt_story_milestones import milestone_notifications
from djtt_story_notifications import update_notifications,profile_conditions
from djtt_story_rewards import apply_rewards,read,write

POLICY='djtt-source-selected-phase-exit-scenes-1'
POLICY_HASH=digest(POLICY.encode('ascii'))
SOURCE='prototype_scene_only_policy'
ENABLE_SOURCE='prototype_scene_only_events'
SE_HASHES={21:'b1ef55191622e3d595910d00bbb65265c822131a585b52636a7818a98d30e7a4',
    22:'f65b0c0d58379961ed2a4771af9684c9b17ee2bd03f9fb84feb62984f7ff1efd',
    23:'a3dd3788a2eca7be5e52a0e617561a47854ec5c95ab1af462ccf265007d2ea70',
    24:'f4d7216356f3447be9b56e9b8c3af225b66ec4d28af1c0122a6675cad64fa1a6',
    25:'5039ae56e4ec89f774836e79fd1462aa3809ffeb7e695fd109a416f3d8fe6c61'}


def enabled(cp):
    value=cp.sources.get(ENABLE_SOURCE)
    if value is not None and value!=POLICY_HASH:raise ValueError('scene-only session policy differs')
    return value is not None


def start(cp,requested=False):
    if enabled(cp) and not requested:raise ValueError('scene-only checkpoint requires its explicit session policy')
    return replace(cp,sources={**cp.sources,ENABLE_SOURCE:POLICY_HASH}) if requested else cp


def inherited(parent):
    value=parent.get('inherited_won') if 'inherited_won' in parent else parent.get('won')
    if type(value) is not bool:raise ValueError('scene requires the preceding inherited result bit')
    return value


def prepare(completed,parent,assets,notifier,selector,loader):
    completed.validate();won=inherited(parent);area=completed.profile[0xd]
    if (completed.phase!='complete' or area>4 or completed.profile[0x46]!=1
            or parent.get('output_pages_sha256')!=digest(completed.state+completed.profile+completed.unlocks+completed.frontend)):
        raise ValueError('scene selection requires its completed parent pages and phase')
    m=assets/'maestro';messages=(m/f'arisedata/msg{area}.bin').read_bytes();table=(m/f'arisedata/evt{area}.bin').read_bytes()
    rng=ConditionRandom(completed.rng_words,completed.rng_front,completed.rng_rear);rng.draws=completed.rng_draws
    notification=notifier.update(completed.state,completed.profile,messages,tuple(rng.words),front=rng.front,rear=rng.rear)
    s,p=update_notifications(completed.state,completed.profile,messages,notifier.groups,rng)
    proof=selector.select(table,profile_conditions(p,selector.groups),tuple(rng.words),completed.sequence,
        exclusions=(-1,-1),front=rng.front,rear=rng.rear,story_page=s)
    choice=select_conditions(condition_table(table),profile_conditions(p,selector.groups),rng,completed.sequence)
    if choice!=proof['selection']:raise AssertionError('scene-only original selection differs')
    target=choice['sequence_id']
    if not choice['automatic'] or target!=21+area:raise ValueError('original selector did not choose the registered scene-only phase exit')
    selected=automatic_selection_page(s,choice)
    from djtt_story_selection_probe import TABLE
    original=bytearray(selected);write(original,0x204,TABLE)
    if digest(original)!=proof['state_sha256']:raise AssertionError('scene-only selector full pages differ')
    raw=(m/f'arisedata/se{target:04d}.bin').read_bytes()
    if (digest(raw)!=SE_HASHES[target] or raw[9]!=1 or read(raw,12)!=0
            or read(raw,26,'h')!=target+957 or read(raw,228,'h')!=6):
        raise ValueError('scene-only record differs from registered original')
    dispatch=loader.dispatch(selected,1);loading=loader.load(selected,raw)
    s=bytearray(selected);s[0x210:0x324]=raw;s=bytes(s)
    if read(s,0x1f4)!=0:raise ValueError('scene-only cursor was not reset by preceding closure')
    context=dict(schema='djtt-scene-only-preparation-1',policy=POLICY,sequence=target,
        parent_checkpoint_sha256=digest(encode(completed)),parent_receipt_sha256=digest(json_bytes(parent)),
        output_pages_sha256=digest(s+p+completed.unlocks+completed.frontend),
        inherited_won=won,notifications=notification,selection=proof,dispatch=dispatch,loading=loading,
        condition_sha256=digest(table),message_sha256=digest(messages),
        preceding_result_evidence='actual-native-result' if parent.get('played_fight') is True else parent.get('parent_evidence','supplied-outcome'),
        new_fight_result=False,match_plan_requested=False)
    sources={**completed.sources,SOURCE:POLICY_HASH,'scene_only_parent':digest(encode(completed)),
        f'automatic_sequence_{target}':digest(raw),f'scene_only_preparation_{target}':digest(json_bytes(context))}
    cp=replace(completed,sequence=target,phase='awaiting_result',state=s,profile=p,
        sources=sources,receipts=(),earnings_receipt=None,rng_words=tuple(rng.words),
        rng_front=rng.front,rng_rear=rng.rear,rng_draws=rng.draws)
    cp.validate();return cp,context


def validate(cp,parent):
    cp.validate()
    if (cp.phase!='awaiting_result' or cp.sequence not in SE_HASHES
            or cp.sources.get(SOURCE)!=POLICY_HASH or cp.sequence!=cp.profile[0xd]+21
            or cp.profile[0x46]!=1 or cp.state[0x1e8]!=1 or read(cp.state,0x1f4)!=0
            or digest(cp.state[0x210:0x324])!=SE_HASHES[cp.sequence]
            or cp.sources.get(f'automatic_sequence_{cp.sequence}')!=SE_HASHES[cp.sequence]
            or cp.sources.get(f'scene_only_preparation_{cp.sequence}')!=digest(json_bytes(parent))
            or parent.get('schema')!='djtt-scene-only-preparation-1' or parent.get('policy')!=POLICY
            or parent.get('sequence')!=cp.sequence or parent.get('new_fight_result') is not False
            or parent.get('match_plan_requested') is not False
            or parent.get('parent_checkpoint_sha256')!=cp.sources.get('scene_only_parent')
            or parent.get('output_pages_sha256')!=digest(cp.state+cp.profile+cp.unlocks+cp.frontend)):
        raise ValueError('scene-only action is not bound to its original-selected preparation')
    return inherited(parent)


def terminal(cp,flags,crew):
    status,s,p=advance_story_pages(cp.state,cp.profile,flags)
    milestone,s,p=milestone_notifications(s,p)
    if status!=3 or milestone!=-1 or s[0x1f8]:raise ValueError('phase exit needs a separate milestone frontend')
    before_notice=(s,p,cp.unlocks,cp.frontend)
    s=bytearray(s);s[0x202]=1
    after_notice=(bytes(s),p,cp.unlocks,cp.frontend)
    p=bytearray(p);p[0x46]=0;p=initialize_crew(p,crew.roster_cores,crew.wpar_stats)
    before_reward=(bytes(s),p,cp.unlocks,cp.frontend)
    return before_notice,after_notice,before_reward,apply_rewards(*before_reward,flags,crew.tables)


def manifest(cp,parent,ev,crew):
    won=validate(cp,parent);parsed=event_dialogue(ev)
    if len(parsed['pages'])!=4:raise ValueError('phase-exit dialogue page count differs')
    identifier=digest(json_bytes(dict(policy=POLICY,before=digest(encode(cp)),parent=digest(json_bytes(parent)),ev=digest(ev))))
    pages=[dict(kind='dialogue',speaker=p['speaker_slot'],body='\n'.join(p['lines'][:p['declared_line_count']]))for p in parsed['pages']]
    pages.append(dict(kind='notification',notification=6,subtitle='Phase transition / temporary narration',
        body='DJTT illustrated narration 6 is not yet reproduced.\nContinue to apply the original phase and crew transition.'))
    for number,page in enumerate(pages):page.update(number=number,token=digest(json_bytes(dict(action=identifier,number=number,page=page))))
    return dict(schema='djtt-scene-confirmation-action-1',policy=POLICY,id=identifier,scene_only=True,
        before_sha256=digest(encode(cp)),parent_receipt_sha256=digest(json_bytes(parent)),event=cp.sequence+957,
        notification=6,dialogue_pages=4,pages=pages,inherited_won=won,new_fight_result=False,
        parent_evidence=parent['preceding_result_evidence'])


def complete(cp,parent,ev,accepted,crew,*,oracle=None):
    action=manifest(cp,parent,ev,crew);flags=int(action['inherited_won'])
    if tuple(accepted)!=tuple(p['token']for p in action['pages']):raise ValueError('phase-exit pages have not all been confirmed')
    before_notice,after_notice,before_reward,after=terminal(cp,flags,crew)
    checks={}
    if oracle:
        checks['dispatch'],_=oracle.dispatch_family((cp.state,cp.profile,cp.unlocks,cp.frontend),flags)
        if checks['dispatch'].get('queue')!=['0xb775c','0xb7824',5]:raise AssertionError('phase-exit notification queue differs')
        checks['notice'],_=oracle.initialize_notification(before_notice,flags,6)
        checks['phase_crew_prefix'],_=oracle.dispatch_family(after_notice,flags,entry=0xb7b7c,expected=before_reward,reset_object=False)
        checks['complete_callback']=oracle.finish_notification(before_reward,flags)
    if any(read(after[1],at,'H')!=read(cp.profile,at,'H')for at in (0x14,0x16)):
        raise AssertionError('scene-only completion changed physical fight statistics')
    confirmation=digest(json_bytes(dict(action=action['id'],accepted=list(accepted))))
    receipt=dict(schema='djtt-frontend-action-receipt-1',policy=POLICY,sequence=cp.sequence,stage=0,
        action_sha256=digest(json_bytes(action)),confirmation_sha256=confirmation,
        before_sha256=digest(encode(cp)),parent_receipt_sha256=digest(json_bytes(parent)),
        confirmed_pages=4,notification=6,inherited_won=bool(flags),new_fight_result=False,
        performance_credit=0,authored_cash_delta=read(after[1],0x18)-read(cp.profile,0x18),
        terminal=True,milestone_dispatch=-1,original_checks=checks,
        parent_evidence=action['parent_evidence'],output_pages_sha256=digest(b''.join(after)))
    done=replace(cp,phase='complete',state=after[0],profile=after[1],unlocks=after[2],frontend=after[3],
        receipts=(confirmation,),earnings_receipt=digest(json_bytes(receipt)))
    done.validate();return done,receipt


class SceneOnlyServices:
    def __init__(self,args):
        from djtt_scene_family_probe import CompleteFamilyOracle
        self.args=args;self.oracle=CompleteFamilyOracle(args.elf,(args.assets/'maestro/fightername.xml').read_bytes(),(args.assets/'main_all.dat').read_bytes())

    def event(self,cp):return (self.args.assets/f'maestro/eventdata/EV{cp.sequence+957:04d}.bin').read_bytes()
    def frontend_action(self,cp,parent):return manifest(cp,parent,self.event(cp),self.oracle)
    def complete_frontend(self,cp,parent,accepted):return complete(cp,parent,self.event(cp),accepted,self.oracle,oracle=self.oracle)
