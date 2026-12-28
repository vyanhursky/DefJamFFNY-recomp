"""Native result adapter for the explicit provisional campaign policy.

Real result identity, original authored progression and restored publication
remain checked. Native terminal score is intentionally an approximate bonus
input; no per-attack DJTT scoring qualification is required by this policy.
"""
from dataclasses import replace
import itertools
import struct

from djtt_campaign_flow import POLICY, POLICY_HASH, SuppliedOutcome, advance_supplied
from djtt_campaign_plan import identity_maps, prepare_offer, normal_rule_record
from djtt_campaign_walk import choose_offer, QUEUED_MILESTONES
from djtt_story_campaign import digest, json_bytes
from djtt_story_capture import read_capture
from djtt_story_checkpoint import encode
from djtt_story_earnings_probe import EarningsOracle
from djtt_story_match import match_plan
from djtt_story_match_probe import MatchOracle
from djtt_story_native_summary import read_summary
from djtt_story_notification_probe import NotificationOracle
from djtt_story_opening_probe import Verifier
from djtt_story_rewards import read
from djtt_story_selection_probe import SelectionOracle
import djtt_campaign_limb as limb
import djtt_campaign_presentation as presentation
import djtt_campaign_stages as stages
import djtt_campaign_mixed as mixed
import djtt_campaign_either_scene as either
import djtt_campaign_ordinary as ordinary
import djtt_campaign_scene_only as phase
import djtt_campaign_expanded as expanded
import djtt_campaign_recruitment as recruitment
import djtt_campaign_actor as actor


class UnqualifiedResult(ValueError):
    """A valid raw result whose summary/carry adapter is not admitted."""


def prototype_result(data,*,mapped_limbs=False):
    actual=read_capture(data)
    if actual['code'] not in ((9,33) if mapped_limbs else (33,)):
        raise UnqualifiedResult(f"native result code {actual['code']} needs its own summary/carry qualification; result remains uncredited")
    return actual


def mapped_fighter_available(fighter):
    # A matching model/core declaration alone does not qualify a menu slot.
    # Native Santos41 is a --- placeholder and resolved to no core/control.
    return fighter.host_frontend_id is not None and not getattr(fighter,'host_name','').startswith('---')


def mapped_record_available(data,match,fighters):
    if not normal_rule_record(0,data):return False
    pool=read(data,22,'h')
    if pool==-1:
        roster=read(data,24,'b');members=(roster,) if 0<=roster<len(fighters) else ()
    else:members=match.pools[pool] if 0<=pool<len(match.pools) else ()
    return bool(members) and all(mapped_fighter_available(fighters[i]) for i in members)


def prototype_plan(cp, serial, match, fighters, venues,*,host=None):
    cp.validate()
    if (cp.phase != 'awaiting_result' or cp.sources.get('provisional_campaign_policy') != POLICY_HASH
            or type(serial) is not int or not 1 <= serial <= 100):
        raise ValueError('requires an awaiting prototype checkpoint and valid serial')
    if actor.registered(cp):return actor.native_plan(cp,serial,match,fighters,venues,host)
    plan = match_plan(cp.state, cp.profile, match.roster)
    mapped=limb.enabled(cp)
    compound=stages.enabled(cp) and cp.sequence==6
    se11=mixed.enabled(cp) and cp.sequence==11
    se16=either.enabled(cp) and cp.sequence==16
    se26=either.loss_enabled(cp) and cp.sequence==26
    ordinary_fight=ordinary.enabled(cp) and cp.sequence in ordinary.RECORDS
    direct_fight=se16 or se26
    mixed_fight=se11 or direct_fight
    expanded_fight=expanded.registered(cp)
    if expanded_fight and 'expanded_pending_notification' in cp.sources:raise ValueError('terminal result already consumed; no repeated physical fight')
    compound_description=stages.description(cp) if compound else (dict(policy=expanded.POLICY,event="Automatic compound",stage=expanded.validate(cp)[0],stage_count=3) if expanded_fight and cp.sequence==635 else None)
    mixed_description=mixed.description(cp) if se11 else (dict(policy=either.POLICY,
        stage=0,stage_count=2,fight_count=1,event='Fight then story under either outcome') if se16 else (
        dict(policy=either.LOSS_POLICY,stage=0,stage_count=2,fight_count=1,event='Fight then story under a loss') if se26 else None))
    presentation_active=presentation.enabled(cp)
    automatic=bool(cp.state[0x1e8]) or cp.sequence in presentation.EVENTS
    if automatic and not presentation_active:
        raise ValueError('mandatory event requires explicit temporary presentation policy')
    words=limb.limb_words(plan.limb_health,initial=True) if mapped else None
    if ((not expanded_fight and not compound and not mixed_fight and (cp.state[0x219] != 1 or plan.stage != 0)) or plan.mode != 2 or plan.roster_ids[0] != -1
            or plan.core_ids[0] != 86 or not 0 < plan.health_ratio <= 1
            or (not mapped and plan.limb_health != (50.,)*5) or read(cp.profile, 0x90, 'f') != 176
            or (not expanded_fight and not automatic and not compound and not mixed_fight and not ordinary_fight and (plan.field_0d,plan.field_18,plan.field_19) not in ((0,0,-1),(1,12,0)))):
        raise ValueError('prototype requires a supported single-fight CAP, recovered health and explicit setup policy')
    display=expanded.display(cp,plan,match,fighters,venues) if expanded_fight else either.display(cp,plan,fighters,venues) if direct_fight else (
        presentation.presentation(cp,plan,fighters,venues,pools=getattr(match,'pools',None)) if automatic else None)
    if ordinary_fight:display=ordinary.description(cp,plan,match,fighters,venues)
    fighter, arena = fighters[plan.roster_ids[1]], venues[plan.venue_id]
    if (compound or se11 or se16) and arena.host_frontend_id!=8:
        raise ValueError('registered compound arena mapping differs')
    if compound and any(not mapped_fighter_available(fighters[read(cp.state,0x228+60*i,'b')]) for i in range(3)):
        raise ValueError('compound has an unavailable native opponent')
    if se11 and any(not mapped_fighter_available(fighters[read(cp.state,0x228+60*i,'b')]) for i in range(2)):
        raise ValueError('mixed event has an unavailable native opponent')
    if mapped and not mapped_fighter_available(fighter):
        raise ValueError('declared fighter is a placeholder or unavailable native menu entry')
    if fighter.host_frontend_id is None or (not expanded_fight and not automatic and arena.host_frontend_id is None) or fighter.core != plan.core_ids[1]:
        raise ValueError('offered fighter or authored arena has no native mapping')
    if arena.host_frontend_id == 24 and (serial != 1 or cp.sequence != 1):
        raise ValueError('native fire Red Hook is admitted only by the established opening adapter')
    if (plan.field_0d,plan.field_18,plan.field_19) == (1,12,0) and not (
            serial==1 and cp.sequence==1 and plan.roster_ids[1]==40 and arena.host_frontend_id==24):
        raise ValueError('special opening rules are admitted only for the established Meca adapter')
    result=dict(serial=serial, sequence=cp.sequence, opponent=fighter.host_frontend_id,
        opponent_core=display.get('native_opponent_core',fighter.core) if display else fighter.core,
        venue=display['native_arena'] if display else arena.host_frontend_id,
        health_ratio=struct.unpack('<I', struct.pack('<f', plan.health_ratio))[0],
        checkpoint_sha256=digest(encode(cp)))
    if mapped:result.update(limb_words=list(words),limb_policy=limb.POLICY)
    if display:result['presentation']=display
    if compound_description:result['compound']=compound_description
    if mixed_description:
        alias=mixed.opponent_alias(fighter)
        if alias:
            result['opponent_core']=alias['native_core'];mixed_description['opponent_alias']=alias
        result['mixed']=mixed_description
    return result


class PrototypeServices:
    media_binding=True

    policy = POLICY

    def __init__(self, args):
        self.args = args
        a, m = args.assets, args.assets/'maestro'
        self.match = MatchOracle(args.elf, m/'fe_common/FE_COMMON.gz',
                                  (a/'fighter.xml').read_bytes(), (a/'venue.xml').read_bytes())
        self.notifier = NotificationOracle(args.elf, (m/'venue_id.xml').read_bytes())
        self.selector = SelectionOracle(args.elf, (m/'venue_id.xml').read_bytes())
        self.verifier, self.cash = Verifier(args.elf, a), EarningsOracle(args.elf)
        self.fighters, self.venues = identity_maps(a, args.host, self.match)
        self.loader = None
        self.scene_oracle = None
        from djtt_campaign_frontend import picture_service,scene_service
        picture_service(self);scene_service(self)

    def plan(self, cp, serial):
        plan=prototype_plan(cp, serial, self.match, self.fighters, self.venues,host=getattr(getattr(self,'args',None),'host',None))
        if cp.sequence==148:
            # This event draws from a pool. Check its retained identity rather
            # than running the combined resolve/configure oracle a second time.
            setup=self.match.configure_resolved_pages(cp.state,cp.profile)
            if (tuple(setup['roster_ids'])!=(-1,read(cp.state,0x228,'b'))
                    or tuple(setup['core_ids'])!=(86,plan['opponent_core'])):
                raise AssertionError('original retained automatic setup differs')
        return plan

    def result_match_type(self,cp,plan):
        return plan['presentation']['native_match_type'] if expanded.registered(cp) or ordinary.enabled(cp) and cp.sequence in ordinary.RECORDS else (2 if cp.sequence==26 and either.loss_enabled(cp) else (
            21 if plan.get('presentation',{}).get('native_arena')==6 else 5))

    def completion_options(self,cp,plan):
        caller=dict(caller_statistics=True)if 'compound'in plan or 'mixed'in plan else{}
        if expanded.registered(cp)and cp.sequence==635:caller.update(caller_terminal=True,defer_notification=True)
        return caller

    def project_losing_health(self,cp,actual,health_words):
        return (actor.canonical_submission_loss(cp,actual,self.verifier,health_words)
            if actor.registered(cp)else expanded.canonical_submission_loss(cp,actual,self.verifier))

    def critical_win_options(self,cp,actual,plan,player,caller):
        if not(actual['code']==33 and caller.get('full_campaign')is True and cp.sequence==6 and read(cp.state,0x1f4)==2
            and cp.state[0x219]==3 and read(cp.state,0x308)==read(cp.state,0x30c)==1
            and read(cp.state,0x2f4,'h')==-1 and player is None):
            raise UnqualifiedResult('zero-health native win needs a qualified original terminal recovery')
        return dict(terminal_critical_win=True)

    def complete(self, cp, capture, summary, plan):
        """Project a validated ordinary native result, with invariant recovery.

        The caller separately checks actual initialization, runtime faults and
        whole-save restoration. Archived evidence can exercise this adapter
        without claiming that the current native initializer was run.
        """
        if plan != self.plan(cp, plan['serial']):
            raise ValueError('native result plan differs from the prototype checkpoint')
        mapped=limb.enabled(cp)
        match_type=self.result_match_type(cp,plan)
        actual, final = prototype_result(capture,mapped_limbs=mapped), read_summary(summary, capture,allow_result9=mapped,match_type=match_type)
        actors = {v['slot']:v for v in actual['fighters']}
        player=plan.get('native_player')
        player_core=97;player_capacity=176.
        if player is not None:
            from djtt_crew_health import validated_player,initialized_health
            player=validated_player(plan);player_core=player['core']
            player_capacity=initialized_health(player['endurance'],struct.unpack('<f',struct.pack('<I',player['scale_word']))[0],1.)[1]
        if (set(actors) != {0, 1} or actual['match_type'] != match_type
                or actors[0]['character'] != player_core or actors[1]['character'] != plan['opponent_core']
                or actors[0]['cpu'] or not actors[1]['cpu'] or actors[0]['capacity'] != player_capacity
                or actual['winners'] not in (1, 2) or actual['losers'] != (3 ^ actual['winners'])):
            raise ValueError('prototype requires an actual ordinary human-CAP/native-opponent result')
        won = actual['winners'] == 1
        # The native result recorder and finalized summary, not depleted HP,
        # declare the winner. A legal KO can leave positive opponent health.
        # Losing-player nonzero health still needs its own donor carry policy.
        loss_projection=None
        projected_health_words=actors[0]['health_words'];crew_projection=None
        if player is not None:
            from djtt_crew_health import normalize_health,POLICY as HEALTH_POLICY
            donor_max=struct.unpack('<f',struct.pack('<I',player['donor_capacity']))[0]
            current=normalize_health(actors[0]['health'],actors[0]['capacity'],donor_max)
            projected_health_words=(struct.unpack('<I',struct.pack('<f',current))[0],player['donor_capacity'])
            crew_projection=dict(policy=HEALTH_POLICY,native_health_words=actors[0]['health_words'],
                donor_health_words=list(projected_health_words),health_slot=player['health_slot'],
                damage_or_stat_parity=False)
        if not won and actors[0]['health'] != 0:
            projected_health_words,loss_projection=self.project_losing_health(cp,actual,projected_health_words)
        if not 0 <= actors[1]['health'] <= actors[1]['capacity']:
            raise ValueError('native opponent health is outside its captured capacity')
        seconds = actual['clock'][0]*60+actual['clock'][1]
        score = final['fighters'][0]['score_at_summary']
        before = digest(encode(cp))
        health_words = projected_health_words
        limbs = actors[0]['limb_words']
        signatures, representative = set(), None
        caller=self.completion_options(cp,plan)
        critical=won and actors[0]['health']==0
        if critical:
            caller.update(self.critical_win_options(cp,actual,plan,player,caller))

        orders=(tuple(struct.unpack('<5I',struct.pack('<5f',*limb.native_to_donor(limbs)))),) if mapped else itertools.permutations(limbs)
        for order in orders:
            health = struct.unpack('<7f', struct.pack('<7I', *health_words, *order))
            outcome = SuppliedOutcome(before, won, score, seconds, health,actual['code'] if mapped else None)
            model, _ = advance_supplied(cp, outcome, self.verifier.rewards.tables,**caller)
            signatures.add((model.phase, model.state, model.profile, model.unlocks, model.frontend))
            if representative is None:
                representative = outcome
        if len(signatures) != 1:
            raise ValueError('native limb ordering changes persistent health; prototype needs a carry decision')
        finished, receipt = advance_supplied(cp, representative, self.verifier.rewards.tables,
            verifier=self.verifier, cash_oracle=self.cash,**caller)
        receipt.update(schema='djtt-native-prototype-stage-receipt-1',
            evidence_mode='actual native result; provisional performance earnings',
            played_fight=True, supplied_projection_sha256=receipt['input_sha256'],
            input_sha256=digest(capture), native_summary_sha256=digest(summary),
            native_plan=plan, modeled_limb_permutations=120,
            health_persistence='identical original-model output for every native limb permutation',
            native_initializer_qualification='checked separately by the live controller')
        if mapped:
            receipt.update(native_result_code=actual['code'],limb_policy=limb.POLICY,
                modeled_limb_permutations=1,health_persistence='original-verified five-index identity mapping',
                native_limb_words=list(limbs))
        if crew_projection is not None:receipt['crew_health_projection']=crew_projection
        if loss_projection is not None:receipt['loss_health_projection']=loss_projection
        if critical and caller.get('terminal_critical_win'):
            receipt['critical_terminal_win_projection']=dict(policy='djtt-native-critical-terminal6-win-health-1',
                native_health_words=list(actors[0]['health_words']),input_health_unchanged=True,
                original_recovery_health_words=list(struct.unpack_from('<2I',finished.profile,0x8c)),
                original_health_and_rewards_checked='health'in receipt['original_checks']and'rewards'in receipt['original_checks'])
        if critical and caller.get('scene_critical_win'):
            receipt['critical_scene_win_projection']=dict(policy='djtt-native-critical-scene991-win-health-1',
                native_health_words=list(actors[0]['health_words']),input_health_unchanged=True,
                original_scene_health_words=list(struct.unpack_from('<2I',finished.profile,0x8c)),
                recovery_deferred_to_original_notification=11,original_health_checked='health'in receipt['original_checks'])
        if receipt['terminal']:
            finished = replace(finished, receipts=(digest(capture),),
                               earnings_receipt=digest(json_bytes(receipt)))
        if expanded.pending(finished,receipt):finished=expanded.bind_pending(finished,receipt)
        finished.validate()
        return finished, receipt

    def following(self, completed, receipt, serial):
        if receipt.get('ready_fight') and actor.registered(completed):
            actor.validate_ready(completed,receipt)
            return completed,dict(continuation=True,pre_fight_complete=True,native_plan=self.plan(completed,serial))
        if actor.registered(completed) and not receipt.get('terminal',True) and read(completed.state,0x1f4)==1:
            return None,dict(frontend_action=self.frontend_action(completed,receipt),continuation=True)
        if receipt.get('awaiting_crew_selection') and recruitment.enabled(completed):
            return None,dict(frontend_action=self.frontend_action(completed,receipt),continuation=True,crew_selection=True)
        if receipt.get('awaiting_crew_selection'):
            return None,dict(frontier='Original crew recruitment UI is not yet implemented',sequence=completed.sequence,terminal_rewards_applied=False)
        compound=stages.enabled(completed)
        mixed_story=mixed.enabled(completed)
        if expanded.pending(completed,receipt):
            return None,dict(frontend_action=self.frontend_action(completed,receipt),continuation=True,phone_notification_preserved=False)
        if expanded.registered(completed) and completed.sequence==635 and not receipt.get('terminal',True):
            following,context=expanded.prepare(completed,self.match)
            return following,dict(preparation=context,native_plan=self.plan(following,serial),continuation=True,phone_notification_preserved=False)
        if not receipt.get('terminal',True):
            if (either.enabled(completed) and completed.sequence==16 or
                    either.loss_enabled(completed) and completed.sequence==26):
                either.validate(completed,scene=True)
                return None,dict(frontend_action=self.frontend_action(completed,receipt),
                    continuation=True,phone_notification_preserved=False)
            if mixed_story and completed.sequence==11:
                stage=mixed.validate(completed,prepared=False,allow_scene=True)
                if stage==0:raise ValueError('mixed result did not advance its stage')
                if stage==2:
                    return None,dict(frontend_action=self.frontend_action(completed,receipt),
                        continuation=True,phone_notification_preserved=False)
                following,context=mixed.prepare(completed,self.match)
                return following,dict(preparation=context,native_plan=self.plan(following,serial),
                    continuation=True,phone_notification_preserved=False)
            if not compound or completed.sequence!=6:
                return None,dict(frontier='unregistered compound continuation')
            following,context=stages.prepare(completed,self.match)
            return following,dict(preparation=context,native_plan=self.plan(following,serial),
                                  continuation=True,phone_notification_preserved=False)
        milestone = receipt['milestone_dispatch']
        if milestone != -1 and milestone not in QUEUED_MILESTONES:
            return None, dict(frontier='special milestone frontend dispatch', identifier=milestone)
        preferred = (1169,) if completed.sequence == 1 else (1170,) if completed.sequence == 1169 else ()
        def supported(venue):
            native = self.venues[venue].host_frontend_id
            return native is not None and native != 24 or expanded.enabled(completed) and venue==23
        event_supported=(lambda sequence,data:mapped_record_available(data,self.match,self.fighters)) if limb.enabled(completed) else normal_rule_record
        if ordinary.enabled(completed):
            prior=event_supported
            event_supported=lambda sequence,data:(prior(sequence,data) or ordinary.record_available(sequence,data,self.match,self.fighters,self.venues))
        if expanded.enabled(completed):
            previous_supported=event_supported
            event_supported=lambda sequence,data:(previous_supported(sequence,data) or expanded.record_available(sequence,data))
        if compound:
            ordinary_supported=event_supported
            event_supported=lambda sequence,data:(ordinary_supported(sequence,data) or stages.record_available(sequence,data)
                or mixed_story and mixed.record_available(sequence,data)
                or either.loss_enabled(completed) and either.record_available(sequence,data))
        choice, inspection = choose_offer(completed, self.args.assets, self.notifier,
                                          self.selector, preferred, supported, event_supported,**(
                                              dict(allow_compound=True) if compound else {}))
        automatic=inspection.get('selection',{}).get('automatic')
        if choice is None and automatic and presentation.enabled(completed):
            target=inspection['selection']['sequence_id']
            either_target=either.enabled(completed) and target==16
            phase_target=phase.enabled(completed) and target in phase.SE_HASHES
            actor_target=actor.enabled(completed) and target==640
            if target not in presentation.EVENTS and not either_target and not phase_target and not actor_target and not (expanded.enabled(completed) and target==635):
                return None,dict(frontier='unregistered mandatory automatic event',sequence=target,inspection=inspection)
            from djtt_campaign_automatic import prepare_automatic
            from djtt_story_load_probe import SequenceLoadOracle
            if self.loader is None:self.loader=SequenceLoadOracle(self.args.elf)
            if actor_target:
                following,context=actor.prepare(completed,receipt,self.args.assets,self.match,self.notifier,self.selector,self.loader)
                return following,dict(frontend_action=self.frontend_action(following,context),pre_fight=True,preparation=context,inspection=inspection)
            if phase_target:
                following,context=phase.prepare(completed,receipt,self.args.assets,self.notifier,self.selector,self.loader)
                return following,dict(frontend_action=self.frontend_action(following,context),scene_only=True,preparation=context,inspection=inspection)
            following,context=prepare_automatic(completed,self.args.assets,self.match,self.notifier,self.selector,self.loader,**(
                dict(either_scene=True) if either_target else dict(expanded_story=True) if expanded.enabled(completed) and target==635 else {}))
            if either_target:
                following,binding=either.bind(following,self.match)
                context=dict(automatic=context,either_scene=binding)
            elif expanded.enabled(completed) and target==635:following,expanded_context=expanded.prepare(following,self.match);context=dict(automatic=context,expanded=expanded_context)
            else:following=presentation.bind_preparation(following)
        elif choice is None:
            return None, dict(frontier='no ordinary mapped offer', inspection=inspection)
        else:
            following, context = prepare_offer(completed, *choice, self.args.assets,
                self.match, self.notifier, self.selector,**(
                    dict(selection_pages=True) if presentation.enabled(completed) else {}))
            if compound and following.sequence==6:
                following,stage_context=stages.prepare(following,self.match)
                context=dict(offered=context,compound=stage_context)
            if mixed_story and following.sequence==11:
                following,stage_context=mixed.prepare(following,self.match)
                context=dict(offered=context,mixed=stage_context)
            if either.loss_enabled(completed) and following.sequence==26:
                following,binding=either.bind(following,self.match)
                context=dict(offered=context,loss_scene=binding)
        try:
            if expanded.registered(following):following,expanded_context=expanded.prepare(following,self.match);context=dict(preparation=context,expanded=expanded_context)
            plan = self.plan(following, serial)
        except ValueError as error:
            return None, dict(frontier='offered event needs unsupported native setup',
                sequence=following.sequence,reason=str(error),inspection=inspection,preparation=context)
        return following, dict(inspection=inspection, preparation=context, native_plan=plan,
                               phone_notification_preserved=milestone in QUEUED_MILESTONES)

    def phase_services(self):
        if getattr(self,'_phase_services',None) is None:self._phase_services=phase.SceneOnlyServices(self.args)
        return self._phase_services

    def expanded_services(self):
        if getattr(self,'_expanded_oracle',None) is None:
            from djtt_scene_family_probe import CompleteFamilyOracle
            self._expanded_oracle=CompleteFamilyOracle(self.args.elf,(self.args.assets/'maestro/fightername.xml').read_bytes(),(self.args.assets/'main_all.dat').read_bytes())
        return self._expanded_oracle

    def actor_services(self):
        if getattr(self,'_actor_oracle',None) is None:
            from djtt_crew_actor_probe import ActorOracle
            self._actor_oracle=ActorOracle(self.args.elf,(self.args.assets/'maestro/fightername.xml').read_bytes(),(self.args.assets/'main_all.dat').read_bytes())
        return self._actor_oracle

    def recruitment_services(self):
        if getattr(self,'_recruitment_oracle',None) is None:
            from djtt_recruitment_probe import RecruitmentOracle
            self._recruitment_oracle=RecruitmentOracle(self.args.elf,(self.args.assets/'maestro/fightername.xml').read_bytes(),(self.args.assets/'main_all.dat').read_bytes())
        return self._recruitment_oracle

    def frontend_action(self,cp,parent):
        if actor.registered(cp) and read(cp.state,0x1f4)==1:
            return actor.scene_manifest(cp,parent,(self.args.assets/'maestro/eventdata/EV1018.bin').read_bytes())
        if actor.registered(cp) and 'crew_actor_pending_640'in cp.sources:
            return actor.manifest(cp,parent,(self.args.assets/'maestro/eventdata/EV1013.bin').read_bytes(),self.fighters)
        if parent.get('awaiting_crew_selection') and recruitment.enabled(cp):return recruitment.manifest(cp,parent)
        if expanded.pending(cp,parent):return expanded.manifest(cp,parent)
        if cp.sequence in phase.SE_HASHES and cp.sources.get(phase.SOURCE)==phase.POLICY_HASH:
            return self.phase_services().frontend_action(cp,parent)
        if cp.sequence==16 and either.enabled(cp) or cp.sequence==26 and either.loss_enabled(cp):
            event=either.specification(cp)['event']
            ev=(self.args.assets/f'maestro/eventdata/EV{event:04d}.bin').read_bytes()
            return either.manifest(cp,parent,ev,self.verifier.rewards.tables)
        import djtt_campaign_scene as scene
        mixed.validate(cp,allow_scene=True)
        ev=(self.args.assets/'maestro/eventdata/EV0963.bin').read_bytes()
        return scene.manifest(cp,parent,ev,self.verifier.rewards.tables)

    def complete_frontend(self,cp,parent,accepted,*,selected_mask=None,selected_row=None):
        if actor.registered(cp) and read(cp.state,0x1f4)==1:
            return actor.complete_scene(cp,parent,(self.args.assets/'maestro/eventdata/EV1018.bin').read_bytes(),accepted,self.actor_services())
        if actor.registered(cp) and 'crew_actor_pending_640'in cp.sources:
            return actor.complete(cp,parent,(self.args.assets/'maestro/eventdata/EV1013.bin').read_bytes(),accepted,
                selected_row,self.actor_services(),self.match,self.fighters)
        if selected_row is not None:raise ValueError('ordinary scene cannot consume fighter selection')
        if parent.get('awaiting_crew_selection') and recruitment.enabled(cp):
            return recruitment.complete(cp,parent,accepted,selected_mask,self.recruitment_services())
        if selected_mask is not None:raise ValueError('ordinary scene cannot consume crew selection')
        if expanded.pending(cp,parent):return expanded.complete_frontend(cp,parent,accepted,self.expanded_services())
        if cp.sequence in phase.SE_HASHES and cp.sources.get(phase.SOURCE)==phase.POLICY_HASH:
            return self.phase_services().complete_frontend(cp,parent,accepted)
        if cp.sequence==16 and either.enabled(cp) or cp.sequence==26 and either.loss_enabled(cp):
            from djtt_story_direct_scene_probe import DirectSceneOracle
            oracle=getattr(self,'direct_scene_oracle',None)
            if oracle is None:
                oracle=DirectSceneOracle(self.args.elf,(self.args.assets/'maestro/fightername.xml').read_bytes(),
                    (self.args.assets/'main_all.dat').read_bytes())
                self.direct_scene_oracle=oracle
            event=either.specification(cp)['event']
            ev=(self.args.assets/f'maestro/eventdata/EV{event:04d}.bin').read_bytes()
            return either.complete(cp,parent,ev,accepted,self.verifier.rewards.tables,
                verifier=self.verifier,oracle=oracle)
        import djtt_campaign_scene as scene
        from djtt_story_scene_probe import SceneCloseOracle
        mixed.validate(cp,allow_scene=True)
        if self.scene_oracle is None:
            self.scene_oracle=SceneCloseOracle(self.args.elf,(self.args.assets/'maestro/fightername.xml').read_bytes())
        ev=(self.args.assets/'maestro/eventdata/EV0963.bin').read_bytes()
        return scene.complete(cp,parent,ev,accepted,self.verifier.rewards.tables,
            verifier=self.verifier,oracle=self.scene_oracle)
