"""Reusable verified campaign services; UI and native process lifetime excluded."""
from dataclasses import replace
from pathlib import Path
from djtt_campaign_plan import POLICIES,native_plan,identity_maps,prepare_offer,read_initial
from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_story_match_probe import MatchOracle
from djtt_story_notification_probe import NotificationOracle
from djtt_story_selection_probe import SelectionOracle
from djtt_story_opening_probe import Verifier
from djtt_story_opening import opening_loss,offered_bless_loss
from djtt_story_bonus_probe import BonusOracle
from djtt_story_earnings_probe import EarningsOracle
from djtt_story_settlement import EarningsSettler
from djtt_passive_earnings import PassiveLossProjector


class OfferedPassiveLoss(PassiveLossProjector):
    policy='djtt-plan-native-setup-passive-loss-1'
    opponents={1170:38}


class PlanProjector:
    def __init__(self,services,components):
        self.services=services;self.components=components
        self.policy='djtt-versioned-event-plan-loss-1/'+'/'.join(f'{seq}:{p.policy}'for seq,p in sorted(components.items()))

    def __call__(self,before,capture,run):
        if run.get('save_ok')is not True:raise ValueError('plan earnings require complete save restoration')
        return self._project(before,capture,run,False)

    def provisional(self,before,capture,run):
        if run.get('save_ok')is not None or run.get('guard_status')!='pending-complete-session-restoration':
            raise ValueError('plan carry requires explicitly pending restoration')
        return self._project(before,capture,run,True)

    def _project(self,before,capture,run,provisional):
        if run.get('runtime_faults')!=[]:raise ValueError('plan earnings require runtime-failure audit')
        expected=self.services.plan(before,run['plan']['serial'])
        if expected!=run['plan']:raise ValueError('financial event plan differs')
        initial=read_initial(Path(run['initial_path']).read_bytes(),expected)
        if initial!=run['initialization']:raise ValueError('financial native initialization differs')
        component=self.components.get(before.sequence)
        if component is None:raise ValueError('financial event policy is not registered')
        project=component.provisional if provisional and hasattr(component,'provisional')else component
        value=project(before,capture,run)
        return replace(value,qualification={**value.qualification,'component_policy':component.policy,
            'policy':self.policy,'native_initialization':initial})


class PlanCheckedSettlement:
    def __init__(self,settle,staged):self.settle=settle;self.staged=staged;self.policy=settle.policy
    def __call__(self,before,completed,capture,run):
        if run.get('save_ok')is not True:raise ValueError('plan publication requires save restoration')
        number=run['plan']['serial'];done,receipt=self.settle(before,completed,capture,run)
        if (encode(done)!=(self.staged/f'{number:04d}-complete.json').read_bytes()
            or json_bytes(receipt)!=(self.staged/f'{number:04d}-earnings.json').read_bytes()):
            raise ValueError('plan post-restoration receipt/checkpoint differs')
        return done,receipt


class PlanServices:
    def __init__(self,args):
        self.args=args;a=args.assets;m=a/'maestro'
        self.match=MatchOracle(args.elf,m/'fe_common/FE_COMMON.gz',(a/'fighter.xml').read_bytes(),(a/'venue.xml').read_bytes())
        self.notifier=NotificationOracle(args.elf,(m/'venue_id.xml').read_bytes())
        self.selector=SelectionOracle(args.elf,(m/'venue_id.xml').read_bytes())
        self.fighters,self.venues=identity_maps(a,args.host,self.match)
        self.verifier=Verifier(args.elf,a)

    def plan(self,cp,number):return native_plan(cp,number,self.match,self.fighters,self.venues)

    def complete(self,cp,capture):
        key=POLICIES[cp.sequence].completion
        return self.verifier.complete(cp,capture,completion={'opening-loss':opening_loss,'offered-bless-loss':offered_bless_loss}[key])

    def following(self,completed,events):
        index=events.index(completed.sequence)
        if index==len(events)-1:return None,dict(stopped='end of registered event plan')
        target=events[index+1];policy=POLICIES[target]
        return prepare_offer(completed,target,policy.venue,self.args.assets,self.match,self.notifier,self.selector)

    def settlement(self,opening):
        bonuses=BonusOracle(self.args.elf)
        summary=lambda run:Path(run['summary_path']).read_bytes()
        passive=PassiveLossProjector(bonuses,summary)
        components={1:passive,1169:passive,1170:OfferedPassiveLoss(bonuses,summary)}
        if opening=='counter-getup-loss':
            from djtt_counter_combat_probe import CounterGetupCombatOracles
            from djtt_active_earnings import CounterGetupLossProjector
            components[1]=CounterGetupLossProjector(CounterGetupCombatOracles(self.args.elf,self.args.assets,self.args.host),
                bonuses,summary,lambda run:Path(run['combat_path']).read_bytes())
        elif opening!='passive-loss':raise ValueError('unsupported opening economic policy')
        return EarningsSettler(PlanProjector(self,components),bonuses,EarningsOracle(self.args.elf))
