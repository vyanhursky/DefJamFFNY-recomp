"""Opt-in full-campaign admission using original story data and DJFFNY combat.

The corpus is pinned; original selected opponents, conditions and rewards are
preserved. Unqualified arenas use a labelled Terrordome placeholder. This
policy does not import donor combat, AI, battle intros or victory cinematics.
It never turns supplied outcomes into played-fight evidence.
"""
from dataclasses import asdict,replace
import struct

from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_story_rewards import read,write
from djtt_story_match import match_plan
from djtt_campaign_plan import prepare_offer
from djtt_campaign_walk import choose_offer,QUEUED_MILESTONES
from djtt_campaign_automatic import automatic_selection_page
from djtt_story_conditions import ConditionRandom,condition_table,select_conditions
from djtt_story_notifications import update_notifications,profile_conditions
from djtt_story_opponents import resolve_opponents
from djtt_campaign_prototype_services import PrototypeServices,mapped_fighter_available
import djtt_campaign_limb as limb

from djtt_campaign_full_policy import POLICY,SOURCE,CORPUS_SHA,POLICY_HASH


def authored_ending(cp,receipt):
    cp.validate()
    key=digest(json_bytes(receipt))
    if not (type(receipt) is dict and cp.phase=='complete'and cp.sequence in range(996,1001)
        and cp.sources.get('full_campaign_authored_finale')==cp.earnings_receipt==key
        and receipt.get('authored_finale')is True and receipt.get('notification')==12
        and receipt.get('terminal')is True and receipt.get('inherited_won')is True
        and receipt.get('new_fight_result')is False and receipt.get('parent_evidence')=='actual-native-result'):
        raise ValueError('native ending requires its original won and closed notification 12')
    return key


def enabled(cp):
    value=cp.sources.get(SOURCE)
    if value is not None and (value!=POLICY_HASH or not limb.enabled(cp)):
        raise ValueError('full campaign policy or mapped limbs differ')
    return value is not None


def start(cp):
    if not limb.enabled(cp):raise ValueError('full campaign requires mapped limbs')
    enabled(cp)
    return replace(cp,sources={**cp.sources,SOURCE:POLICY_HASH})


def pending_notification(state,profile,won):
    """Inspected status3 caller/initializer priority, not SE identifiers."""
    if profile[0x46]!=1 and not won:return None
    # Original b7a74 checks the dispatch flag through 130e54 before
    # inspecting the authored notification, then clears it through 130e64.
    if profile[0x46]==1 and state[0x1f8]==1:return 2
    authored=read(state,0x2f4,'h')
    if authored!=-1 and state[0x202]==0:return authored
    phase_end=(profile[0x46]==1 and read(state,0)!=profile[0xd]+21
        and (read(profile,0x14,'H')==40 or profile[0x44]==100 and profile[0x45]!=100))
    return 5 if phase_end else None


class FullCampaignServices(PrototypeServices):
    """Original-checked campaign service; unknown frontend effects still refuse."""
    full_campaign=True

    def __init__(self,args):
        super().__init__(args)
        import xml.etree.ElementTree as ET
        self.display_names=tuple(row.findtext('NAME')for row in ET.fromstring((args.assets/'maestro/fightername.xml').read_bytes()))
        if len(self.display_names)!=68 or any(not n for n in self.display_names):raise ValueError('requires original complete fighter display names')
        self.records={int(p.stem[2:]):p.read_bytes() for p in sorted((args.assets/'maestro/arisedata').glob('se[0-9][0-9][0-9][0-9].bin'))}
        metadata=[dict(file=f'se{i:04d}.bin',sha256=digest(data))for i,data in sorted(self.records.items())]
        if len(self.records)!=1270 or digest(json_bytes(metadata))!=CORPUS_SHA:
            raise ValueError('requires complete audited sequence corpus')

    def fighter_available(self,fighter):
        if mapped_fighter_available(fighter):return True
        # Exact Santos KIC declaration, tested with original ControllerSetup;
        # other unnamed/placeholder records remain unavailable.
        return (getattr(fighter,'donor_roster',None)==50 and fighter.host_frontend_id==41
            and fighter.core==72 and fighter.model=='V2IP_204A'and fighter.host_name=='---49')

    def validate_record(self,cp):
        if not enabled(cp):raise ValueError('full campaign was not requested')
        cp.validate();raw=self.records[cp.sequence];actual=cp.state[0x210:0x324]
        if len(actual)!=276 or actual[9]!=raw[9]:raise ValueError('sequence record shape differs')
        normalized=bytearray(actual)
        for i in range(raw[9]):
            at=12+60*i
            # Only resolved player/opponent/arena destinations can differ.
            for off in (8,12,16):normalized[at+off]=raw[at+off]
            if read(actual,at)!=read(raw,at):raise ValueError('sequence stage kind differs')
            if read(actual,at)==1:
                pool=read(raw,at+10,'h');opponent=read(actual,at+12,'b')
                members=self.match.pools[pool] if pool>=0 else (read(raw,at+12,'b'),)
                if opponent not in members:raise ValueError('resolved opponent is outside original pool')
                if read(actual,at+8,'b')!=read(raw,at+8,'b'):
                    raise ValueError('unqualified crew actor assignment')
                if read(raw,at+16,'b')!=-1 and read(actual,at+16,'b')!=read(raw,at+16,'b'):
                    raise ValueError('authored arena was replaced in story data')
        if bytes(normalized)!=raw:raise ValueError('authored sequence bytes differ')
        if cp.sources.get(f'full_resolved_{cp.sequence}')!=digest(actual):
            raise ValueError('resolved sequence is not bound to preparation')
        return raw

    def bind(self,cp):
        cp=start(cp)
        cp=replace(cp,sources={**cp.sources,f'full_resolved_{cp.sequence}':digest(cp.state[0x210:0x324])})
        self.validate_record(cp)
        return cp

    def configure(self,cp):
        self.validate_record(cp)
        setup=self.match.configure_resolved_pages(cp.state,cp.profile)
        plan=match_plan(cp.state,cp.profile,self.match.roster)
        front=bytearray(cp.frontend);write(front,0x18,plan.core_ids[0]);write(front,0x1c,plan.roster_ids[1]);write(front,0x70,-1)
        context=dict(policy=POLICY,setup=setup,opponents_rerolled=False,health_recovery=False)
        return replace(cp,frontend=bytes(front),sources={**cp.sources,
            f'full_setup_{cp.sequence}_{plan.stage}':digest(json_bytes(context))}),context

    def _plan(self,cp,serial,*,source_only=False):
        if source_only or getattr(self.args,'source_plans',False):
            if not enabled(cp):raise ValueError('source forecast requires full campaign policy')
            p=match_plan(cp.state,cp.profile,self.match.roster)
            result=dict(serial=serial,source_only=True,scope='Donor configuration; not a native packet or admission',**asdict(p))
            if cp.state[0x219]>1:result['compound']=dict(stage=p.stage,stage_count=cp.state[0x219])
            f=self.fighters[p.roster_ids[1]];result['native_opponent_available']=self.fighter_available(f)
            return result
        if not enabled(cp):return super().plan(cp,serial)
        if cp.phase!='awaiting_result' or type(serial)is not int or not 1<=serial<=100:
            raise ValueError('full plan requires an unconsumed fight and bounded serial')
        if f'full_resolved_{cp.sequence}'not in cp.sources:return super().plan(cp,serial)
        self.validate_record(cp);p=match_plan(cp.state,cp.profile,self.match.roster)
        if f'full_setup_{cp.sequence}_{p.stage}'not in cp.sources:raise ValueError('full fight requires checked setup')
        if p.roster_ids[0]!=-1 or p.core_ids[0]!=86 or read(cp.profile,0x90,'f')!=176.:
            raise ValueError('full native CAP contract or selected actor is unsupported')
        fighter=self.fighters[p.roster_ids[1]]
        if not self.fighter_available(fighter)or fighter.core!=p.core_ids[1]:raise ValueError('selected opponent has no playable host identity')
        core=fighter.core
        if p.roster_ids[1]==60 and fighter.host_frontend_id==80 and fighter.model=='V2IP_114B':core=7
        if p.roster_ids[1]==17 and fighter.host_frontend_id==83 and fighter.core==51 and fighter.model=='V2IP_014B':core=50
        # Only independently measured native arena/match-type pairs are admitted.
        # Additional mappings are enabled after their own initialization checks.
        arena=self.venues[p.venue_id];known={1:('The Foundation',2),8:('Dragon House',5),6:('The Terrordome',21),17:('Gun Hill Garage',19)}
        native=arena.host_frontend_id if arena.host_frontend_id in known else 6
        label,mode=known[native];temporary=arena.host_frontend_id not in known
        display=dict(policy=POLICY,event=f"{getattr(self,'display_names',tuple(str(i)for i in range(68)))[p.roster_ids[1]]} / fight {p.stage+1}/{cp.state[0x219]}",
            temporary_arena=temporary,native_arena=native,native_arena_name=label,native_match_type=mode,
            authored_arena=p.venue_id,authored_setup=[p.field_0d,p.field_18,p.field_19],
            donor_intro='omitted',donor_rule_0d='DJFFNY match rules; donor special combat behavior not imported',
            combat='DJFFNY combat and AI; DJTT campaign progression')
        result=dict(serial=serial,sequence=cp.sequence,opponent=fighter.host_frontend_id,opponent_core=core,
            venue=native,health_ratio=struct.unpack('<I',struct.pack('<f',p.health_ratio))[0],
            limb_words=list(limb.limb_words(p.limb_health,initial=True)),limb_policy=limb.POLICY,
            checkpoint_sha256=digest(encode(cp)),presentation=display)
        if cp.state[0x219]>1:result['compound']=dict(policy=POLICY,stage=p.stage,stage_count=cp.state[0x219],fight_count=sum(read(cp.state,0x21c+60*i)==1 for i in range(cp.state[0x219])))
        return result

    def prepare_automatic_full(self,completed):
        from djtt_story_load_probe import SequenceLoadOracle
        from djtt_story_selection_probe import TABLE
        if self.loader is None:self.loader=SequenceLoadOracle(self.args.elf)
        m=self.args.assets/'maestro';area=completed.profile[0xd]
        messages=(m/f'arisedata/msg{area}.bin').read_bytes();table=(m/f'arisedata/evt{area}.bin').read_bytes()
        rng=ConditionRandom(completed.rng_words,completed.rng_front,completed.rng_rear);rng.draws=completed.rng_draws
        notification=self.notifier.update(completed.state,completed.profile,messages,tuple(rng.words),front=rng.front,rear=rng.rear)
        s,p=update_notifications(completed.state,completed.profile,messages,self.notifier.groups,rng)
        proof=self.selector.select(table,profile_conditions(p,self.selector.groups),tuple(rng.words),completed.sequence,exclusions=(-1,-1),front=rng.front,rear=rng.rear,story_page=s)
        choice=select_conditions(condition_table(table),profile_conditions(p,self.selector.groups),rng,completed.sequence)
        if choice!=proof['selection']:raise AssertionError('automatic source selection differs')
        s=automatic_selection_page(s,choice);expected=bytearray(s);write(expected,0x204,TABLE)
        if digest(expected)!=proof['state_sha256']:raise AssertionError('automatic full selector pages differ')
        if read(s,0x1f4)!=0:raise ValueError('automatic cursor was not reset')
        target=choice['sequence_id'];data=self.records[target]
        dispatch=self.loader.dispatch(s,1);loading=self.loader.load(s,data)
        s=bytearray(s);s[0x210:0x324]=data;s=bytes(s)
        resolution=self.match.resolve(s,p,tuple(rng.words),front=rng.front,rear=rng.rear)
        s=resolve_opponents(s,p,self.match.pools,rng,self.match.bases);s=self.match.fill_venue(s,read(s,0x1e4))
        context=dict(notification=notification,selection=proof,dispatch=dispatch,loading=loading,resolution=resolution,scope='Original source preparation; host combat admission separate')
        cp=replace(completed,sequence=target,phase='awaiting_result',state=s,profile=p,receipts=(),earnings_receipt=None,
            rng_words=tuple(rng.words),rng_front=rng.front,rng_rear=rng.rear,rng_draws=rng.draws,
            sources={**completed.sources,'parent_checkpoint':digest(encode(completed)),f'automatic_sequence_{target}':digest(data),f'full_automatic_context_{target}':digest(json_bytes(context))})
        cp=self.bind(cp)
        if read(cp.state,0x21c)==1:cp,setup=self.configure(cp);context['configuration']=setup
        return cp,context

    def record_available(self,sequence,data):
        if read(data,12)!=1:return False
        for i in range(data[9]):
            at=12+60*i
            if read(data,at)!=1:continue
            if read(data,at+8,'b')!=-1:return False
            pool=read(data,at+10,'h')
            members=self.match.pools[pool]if 0<=pool<len(self.match.pools)else(read(data,at+12,'b'),)if pool==-1 else()
            if not members or any(not 0<=n<len(self.fighters)for n in members):return False
            if not getattr(self.args,'source_plans',False)and not any(self.fighter_available(self.fighters[n])for n in members):return False
        return True

    def _continuation_plan(self,cp,serial):
        if getattr(self.args,'owned_compound',False) and cp.state[0x219]>1:
            return self._plan(cp,serial,source_only=True)
        return self.plan(cp,serial)

    def _following(self,completed,receipt,serial):
        if not enabled(completed):return super().following(completed,receipt,serial)
        if (not receipt.get('terminal',True) or receipt.get('ready_fight')) and f'full_resolved_{completed.sequence}'not in completed.sources:
            return super().following(completed,receipt,serial)
        ending=completed.sources.get('full_campaign_authored_finale')
        if ending is not None:
            if completed.phase!='complete' or ending!=digest(json_bytes(receipt))or receipt.get('authored_finale')is not True:raise ValueError('authored finale receipt differs')
            return None,dict(frontier='authored campaign finale complete',campaign_complete=True,parent_evidence=receipt['parent_evidence'],native_combat_parity=False)
        # Keep the previously qualified scene/recruitment/actor families until
        # the generalized frontend transaction has its own source proof.
        if receipt.get('awaiting_full_recruitment') or receipt.get('full_campaign_stage') and receipt.get('pending_notification') is not None:
            return None,dict(frontend_action=self.frontend_action(completed,receipt),continuation=True)
        if receipt.get('pending_notification') or receipt.get('awaiting_crew_selection'):
            return super().following(completed,receipt,serial)
        if not receipt.get('terminal',True):
            stage=read(completed.state,0x1f4)
            if read(completed.state,0x21c+60*stage)!=1:
                return None,dict(frontend_action=self.frontend_action(completed,receipt),continuation=True)
            cp,proof=self.configure(completed)
            return cp,dict(continuation=True,preparation=proof,native_plan=self._continuation_plan(cp,serial))
        milestone=receipt['milestone_dispatch']
        if milestone!=-1 and milestone not in QUEUED_MILESTONES:return None,dict(frontier='full campaign milestone frontend',identifier=milestone)
        return self.select_next_event(completed,receipt,serial)

    def select_next_event(self,completed,receipt,serial):
        preferred=(1169,)if completed.sequence==1 else(1170,)if completed.sequence==1169 else()
        choice,inspection=choose_offer(completed,self.args.assets,self.notifier,self.selector,preferred,
            lambda v:True,self.record_available,allow_compound=True)
        if inspection.get('selection',{}).get('automatic'):
            target=inspection['selection']['sequence_id']
            if target in (21,22,23,24,25,635,640):
                return super().following(completed,receipt,serial)
            cp,context=self.prepare_automatic_full(completed)
        elif choice is None:return None,dict(frontier='full campaign has no offered event',inspection=inspection)
        else:
            cp,context=prepare_offer(completed,*choice,self.args.assets,self.match,self.notifier,self.selector,selection_pages=True)
            cp=self.bind(cp);cp,setup=self.configure(cp);context['configuration']=setup
        return cp,dict(inspection=inspection,preparation=context,native_plan=self.plan(cp,serial))


    def advance(self,cp,outcome,*,native_critical=None):
        from djtt_campaign_flow import advance_supplied
        import djtt_campaign_expanded as expanded
        if f'full_resolved_{cp.sequence}'not in cp.sources:
            if native_critical is not None:raise ValueError('critical win requires the bound full source record')
            plan=self.plan(cp,1);options=dict(caller_statistics=True)if 'compound'in plan or 'mixed'in plan else{}
            if expanded.registered(cp)and cp.sequence==635:options.update(caller_terminal=True,defer_notification=True)
            done,receipt=advance_supplied(cp,outcome,self.verifier.rewards.tables,verifier=self.verifier,cash_oracle=self.cash,**options)
            if expanded.pending(done,receipt):done=expanded.bind_pending(done,receipt)
            return done,receipt
        self.validate_record(cp)
        options=dict(caller_statistics=True,caller_terminal=True,full_campaign=True)
        if native_critical is not None:
            if (not outcome.won or not outcome.health or outcome.health[0]!=0 or
                (native_critical['winners'],native_critical['losers'],native_critical['code'])!=(1,2,outcome.result_code) or
                native_critical['fighters'][0]['health']!=0):
                raise ValueError('critical recovery requires an actual zero-HP winning CAP')
            options.update(self.critical_win_options(cp,native_critical,None,None,options))
        done,receipt=advance_supplied(cp,outcome,self.verifier.rewards.tables,verifier=self.verifier,cash_oracle=self.cash,**options)
        receipt['full_campaign_stage']=True
        if not receipt['terminal']:
            done=replace(done,sources={**done.sources,'full_pending_parent':digest(json_bytes(receipt))})
        elif done.earnings_receipt is not None:done=replace(done,earnings_receipt=digest(json_bytes(receipt)))
        return done,receipt

    def frontend_action(self,cp,parent):
        import djtt_full_prefight as prefight
        if parent.get('policy')==prefight.POLICY:return prefight.manifest(self,cp,parent)
        if not parent.get('full_campaign_stage'):return super().frontend_action(cp,parent)
        from djtt_story import event_dialogue
        self.validate_record(cp)
        if (cp.phase!='awaiting_result' or cp.sources.get('full_pending_parent')!=digest(json_bytes(parent))
            or parent.get('output_pages_sha256')!=digest(cp.state+cp.profile+cp.unlocks+cp.frontend)):
            raise ValueError('full frontend requires its unconsumed stage receipt')
        notification=parent.get('pending_notification');stage=read(cp.state,0x1f4);event=-1;pages=[]
        identifier=digest(json_bytes(dict(policy=POLICY,before=digest(encode(cp)),parent=digest(json_bytes(parent)))))
        if parent.get('awaiting_full_recruitment'):
            from djtt_campaign_recruitment import crew
            offer=self.full_frontend_oracle().offer_full(cp.state,cp.profile,self.selector.groups)
            candidates=[dict(roster=n,label=self.display_names[n])for n in offer['ids']]
            pages=[dict(kind='crew',subtitle='DJTT crew recruitment',body='Choose recruits or keep your current crew.',candidates=candidates,maximum=min(len(candidates),max(0,14-len(crew(cp.profile)))))]
        elif notification is None:
            if read(cp.state,0x21c+60*stage)!=0:raise ValueError('full frontend cursor is not a scene')
            event=read(cp.state,0x22a+60*stage,'h');ev=(self.args.assets/f'maestro/eventdata/EV{event:04d}.bin').read_bytes()
            from djtt_prefight_source import patch_opponent
            working=patch_opponent(ev,cp.state);parsed=event_dialogue(working)
            pages=[dict(kind='dialogue',source_page=i,speaker=p['speaker_slot'],body='\n'.join(p['lines'][:p['declared_line_count']]))for i,p in enumerate(parsed['pages'])]
        else:
            if type(notification)is not int or notification not in(2,3,4,5,7,8,9,10,11,12):raise ValueError('unqualified full notification')
            pages=[dict(kind='notification',notification=notification,subtitle='DJTT campaign transition',body=f'Campaign notification {notification}.\nTemporary story presentation; original completion follows confirmation.')]
        for n,p in enumerate(pages):p.update(number=n,token=digest(json_bytes(dict(action=identifier,number=n,page=p))))
        return dict(schema='djtt-scene-confirmation-action-1',policy=POLICY,id=identifier,transaction_id=identifier,
            before_sha256=digest(encode(cp)),parent_receipt_sha256=digest(json_bytes(parent)),event=event,
            notification=notification if notification is not None else -1,pages=pages,
            **(dict(source_event_sha256=digest(ev),working_event_sha256=digest(working))if event>=0 else{}),
            inherited_won=parent['won'],new_fight_result=False,**(dict(crew_selection=True)if parent.get('awaiting_full_recruitment')else{}),
            parent_evidence='actual-native-result'if parent.get('played_fight')is True else parent.get('parent_evidence','supplied-outcome'))

    def complete_frontend(self,cp,parent,accepted,*,selected_mask=None,selected_row=None):
        import djtt_full_prefight as prefight
        if parent.get('policy')==prefight.POLICY:
            if selected_mask is not None or selected_row is not None:raise ValueError('prefight has no selection')
            return prefight.complete(self,cp,parent,accepted)
        if not parent.get('full_campaign_stage'):return super().complete_frontend(cp,parent,accepted,selected_mask=selected_mask,selected_row=selected_row)
        from djtt_campaign_flow import SuppliedOutcome
        from djtt_story_rewards import apply_rewards
        action=self.frontend_action(cp,parent)
        if parent.get('awaiting_full_recruitment'):
            if selected_row is not None:raise ValueError('recruitment cannot select fighter')
            return self.complete_recruitment(cp,parent,action,accepted,selected_mask)
        if selected_mask is not None or selected_row is not None:raise ValueError('this frontend has no crew choice')
        if tuple(accepted)!=tuple(p['token']for p in action['pages']):raise ValueError('full campaign pages remain unconfirmed')
        if parent.get('pending_notification')is None:
            outcome=SuppliedOutcome(digest(encode(cp)),parent['won'],0,0,None)
            done,receipt=self.advance(cp,outcome)
            receipt.update(parent_evidence=action['parent_evidence'],full_campaign_stage=True)
            if not receipt['terminal']:done=replace(done,sources={**done.sources,'full_pending_parent':digest(json_bytes(receipt))})
            else:done=replace(done,earnings_receipt=digest(json_bytes(receipt)))
            return done,receipt
        oracle=self.full_frontend_oracle();flags=int(parent['won']);before=(cp.state,cp.profile,cp.unlocks,cp.frontend)
        init,notified=oracle.initialize_full_notification(before,flags,parent['pending_notification'])
        dispatch,_=oracle.dispatch_family(notified,flags,entry=0xb7b7c,expected=notified,reset_object=False)
        if parent['pending_notification'] == 2 and dispatch.get('queue') == ['0xb775c', '0xb7824', 5]:
            # The original confirmation queued another notice before rewards.
            following = pending_notification(notified[0], notified[1], parent['won'])
            if following is None or following == 2:
                raise ValueError('original milestone did not resolve its next notification')
            milestone = parent['milestone_dispatch']
            receipt = dict(
                schema='djtt-full-notification-continuation-1', policy=POLICY, sequence=cp.sequence,
                won=parent['won'], full_campaign_stage=True, pending_notification=following, terminal=False,
                milestone_dispatch=-1 if milestone == 2 else milestone,
                new_fight_result=False, rewards_applied=False, parent_evidence=action['parent_evidence'],
                parent_receipt_sha256=digest(json_bytes(parent)), accepted=list(accepted),
                original_checks=dict(initialization=init, dispatch=dispatch),
                output_pages_sha256=digest(b''.join(notified)),
            )
            done = replace(
                cp, state=notified[0], profile=notified[1], unlocks=notified[2], frontend=notified[3],
                sources={**cp.sources, 'full_pending_parent': digest(json_bytes(receipt))},
            )
            return done, receipt
        if dispatch.get('queue')==['0xb1bc0','0xb1ca4',7]:
            receipt=dict(schema='djtt-full-recruitment-preparation-1',policy=POLICY,sequence=cp.sequence,
                won=parent['won'],full_campaign_stage=True,awaiting_full_recruitment=True,terminal=False,milestone_dispatch=-1,
                new_fight_result=False,rewards_applied=False,parent_evidence=action['parent_evidence'],
                parent_receipt_sha256=digest(json_bytes(parent)),accepted=list(accepted),
                original_checks=dict(initialization=init,dispatch=dispatch),output_pages_sha256=digest(b''.join(notified)))
            done=replace(cp,state=notified[0],profile=notified[1],unlocks=notified[2],frontend=notified[3])
            done=replace(done,sources={**done.sources,'full_pending_parent':digest(json_bytes(receipt))})
            return done,receipt
        if dispatch['boundary']!='0x133ff4':raise ValueError('full notification selects an unqualified frontend: '+str(dispatch))
        proof=oracle.finish_notification(notified,flags);after=apply_rewards(*notified,flags,oracle.tables)
        confirmation=digest(json_bytes(dict(action=action['id'],accepted=list(accepted))))
        receipt=dict(schema='djtt-frontend-action-receipt-1',policy=POLICY,sequence=cp.sequence,stage=read(cp.state,0x1f4),
            before_sha256=digest(encode(cp)),parent_receipt_sha256=digest(json_bytes(parent)),confirmation_sha256=confirmation,
            confirmed_pages=len(action['pages']),notification=parent['pending_notification'],terminal=True,
            inherited_won=parent['won'],new_fight_result=False,**(dict(crew_selection=True)if parent.get('awaiting_full_recruitment')else{}),performance_credit=0,milestone_dispatch=-1 if parent['pending_notification']==2 else parent['milestone_dispatch'],
            original_checks=dict(initialization=init,dispatch=dispatch,complete_callback=proof),
            parent_evidence=action['parent_evidence'],output_pages_sha256=digest(b''.join(after)))
        finale=cp.sequence in range(996,1001)and parent['pending_notification']==12 and parent['won']is True
        if finale:receipt['authored_finale']=True
        done=replace(cp,phase='complete',state=after[0],profile=after[1],unlocks=after[2],frontend=after[3],
            receipts=(confirmation,),earnings_receipt=digest(json_bytes(receipt)))
        if finale:done=replace(done,sources={**done.sources,'full_campaign_authored_finale':digest(json_bytes(receipt))})
        done.validate();return done,receipt


    def full_frontend_oracle(self):
        if getattr(self,'_full_frontend_oracle',None)is None:
            from djtt_full_recruitment_probe import FullRecruitmentOracle
            self._full_frontend_oracle=FullRecruitmentOracle(self.args.elf,(self.args.assets/'maestro/fightername.xml').read_bytes(),(self.args.assets/'main_all.dat').read_bytes())
        return self._full_frontend_oracle


    def prepare_initial(self,cp):
        from djtt_full_prefight import start as start_prefight
        cp=start_prefight(start(cp),getattr(self.args,'full_prefights',False))
        if cp.sequence in(635,640)and f'full_resolved_{cp.sequence}'not in cp.sources:return cp
        cp=self.bind(cp)
        if read(cp.state,0x21c+60*read(cp.state,0x1f4))==1:cp,_=self.configure(cp)
        return cp

    def result_match_type(self,cp,plan):
        if f'full_resolved_{cp.sequence}'not in cp.sources:return super().result_match_type(cp,plan)
        return plan['presentation']['native_match_type']

    def completion_options(self,cp,plan):
        if f'full_resolved_{cp.sequence}'not in cp.sources:return super().completion_options(cp,plan)
        return dict(caller_statistics=True,caller_terminal=True,full_campaign=True)

    def complete(self,cp,capture,summary,plan):
        done,receipt=super().complete(cp,capture,summary,plan)
        if f'full_resolved_{cp.sequence}'not in cp.sources:return done,receipt
        receipt['full_campaign_stage']=True
        if not receipt['terminal']:done=replace(done,sources={**done.sources,'full_pending_parent':digest(json_bytes(receipt))})
        else:done=replace(done,earnings_receipt=digest(json_bytes(receipt)))
        return done,receipt


    def complete_recruitment(self,cp,parent,action,accepted,mask):
        from djtt_campaign_recruitment import selected,append,crew
        from djtt_story_rewards import apply_rewards
        if tuple(accepted)!=tuple(p['token']for p in action['pages']):raise ValueError('recruitment remains unconfirmed')
        oracle=self.full_frontend_oracle();offer=oracle.offer_full(cp.state,cp.profile,self.selector.groups)
        indices=selected(mask,len(offer['ids']),action['pages'][0]['maximum']);ids=tuple(offer['ids'][i]for i in indices)
        p=append(cp.profile,ids,oracle.roster_cores,oracle.wpar_stats);before=(cp.state,cp.profile,cp.unlocks,cp.frontend);added=(cp.state,p,cp.unlocks,cp.frontend)
        flags=int(parent['won']);persistence=oracle.persist_full(before,flags,offer['ids'],mask,added)
        dispatch,_=oracle.dispatch_family(added,flags,entry=0xb4974,expected=added)
        if dispatch['boundary']!='0x133ff4':raise ValueError('full recruitment did not reach rewards')
        proof=oracle.finish_notification(added,flags);after=apply_rewards(*added,flags,oracle.tables)
        confirmation=digest(json_bytes(dict(action=action['id'],accepted=list(accepted),selected_mask=mask)))
        receipt=dict(schema='djtt-full-recruitment-receipt-1',policy=POLICY,sequence=cp.sequence,
            before_sha256=digest(encode(cp)),parent_receipt_sha256=digest(json_bytes(parent)),confirmation_sha256=confirmation,
            selected_mask=mask,recruited_ids=list(ids),crew_before=list(crew(cp.profile)),crew_after=list(crew(after[1])),
            inherited_won=parent['won'],terminal=True,rewards_applied=True,milestone_dispatch=-1,new_fight_result=False,
            performance_credit=0,parent_evidence=action['parent_evidence'],
            original_checks=dict(offer=offer,persistence=persistence,dispatch=dispatch,complete_callback=proof),
            output_pages_sha256=digest(b''.join(after)))
        done=replace(cp,phase='complete',state=after[0],profile=after[1],unlocks=after[2],frontend=after[3],receipts=(confirmation,),earnings_receipt=digest(json_bytes(receipt)))
        done.validate();return done,receipt


    def project_losing_health(self,cp,actual,health_words):
        if f'full_resolved_{cp.sequence}'not in cp.sources:return super().project_losing_health(cp,actual,health_words)
        # Legal submission/ring-out losses need not deplete HP. The full policy
        # retains the observed HP; original retain_health and its whole-page
        # oracle apply the actual donor recovery, with no synthetic zeroing.
        if actual['code']not in(9,33)or actual['winners']!=2:raise ValueError('unsupported losing result')
        return health_words,dict(policy=POLICY,kind='observed-positive-health-loss',
            projected_current_word=health_words[0],synthetic_zero_health=False,
            original_health_transfer_checked='advance_supplied full original oracle')


    def plan(self,cp,serial):
        from djtt_full_prefight import ready
        result=self._plan(cp,serial)
        if not ready(cp):
            if not(getattr(self,'_prefight_planning',False)or getattr(self,'_prefight_preview',False)):
                raise ValueError('fight cannot start before its source pre-fight confirmations')
            result={**result,'unreleased_prefight':True}
        return result

    def preview_plan(self,cp,serial):
        self._prefight_preview=True
        try:return self.plan(cp,serial)
        finally:self._prefight_preview=False

    def initial_frontend(self,cp):
        from djtt_full_prefight import prepare
        return prepare(self,cp)

    def following(self,completed,receipt,serial):
        import djtt_full_prefight as prefight
        if receipt.get('policy')==prefight.POLICY and receipt.get('ready_fight'):
            if(not prefight.ready(completed)or receipt.get('confirmation_sha256')!=completed.sources.get(prefight.key(completed,'confirmation'))
                or receipt.get('output_pages_sha256')!=digest(completed.state+completed.profile+completed.unlocks+completed.frontend)):
                raise ValueError('confirmed pre-fight receipt differs')
            return completed,dict(continuation=True,pre_fight_complete=True,native_plan=self._continuation_plan(completed,serial))
        self._prefight_planning=True
        try:following,selection=self._following(completed,receipt,serial)
        finally:self._prefight_planning=False
        if following is not None and 'frontend_action'not in selection:
            pending,context=prefight.prepare(self,following,receipt)
            if context is not None:
                return pending,dict(frontend_action=self.frontend_action(pending,context),pre_fight=True,
                    preparation=context,prior_selection=selection)
        return following,selection

    def prefight_oracle(self):
        if getattr(self,'_prefight_oracle',None)is None:
            from djtt_full_prefight import PrefightOracle
            self._prefight_oracle=PrefightOracle(self.args.elf)
        return self._prefight_oracle
