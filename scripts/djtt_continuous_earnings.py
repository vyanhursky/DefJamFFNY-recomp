"""Explicit active-opening / passive-Manny policy for the guarded native pilot.

Provisional evaluation produces only a carry witness. The normal entry point
requires completed save restoration. Both use the same economic policy so the
controller can require byte-identical reexecution before committing state.
"""
from dataclasses import replace
from djtt_story_campaign import json_bytes
from djtt_story_checkpoint import encode


def make_settler(mode,elf,assets,host):
    """Construct only an explicitly selected, separately pinned pilot policy."""
    if mode=='pending':return None
    if mode=='counter-role-loss':
        raise ValueError('counter-role policy retired: native72 is dash; new credit requires requalification')
    if mode not in ('passive-loss','active-loss','paired-getup-loss','front-getup-loss','counter-getup-loss'):
        raise ValueError('unsupported continuous earnings policy')
    from pathlib import Path
    from djtt_story_bonus_probe import BonusOracle
    from djtt_story_earnings_probe import EarningsOracle
    from djtt_story_settlement import EarningsSettler
    from djtt_passive_earnings import PassiveLossProjector
    bonuses=BonusOracle(elf)
    project=PassiveLossProjector(bonuses,lambda run:Path(run['summary_path']).read_bytes())
    if mode!='passive-loss':
        from djtt_active_combat_probe import ActiveCombatOracles
        from djtt_active_earnings import RepeatedLossProjector,GetupLossProjector,FrontGetupLossProjector,CounterGetupLossProjector
        cls=CounterGetupLossProjector if mode=='counter-getup-loss' else FrontGetupLossProjector if mode=='front-getup-loss' else GetupLossProjector if mode=='paired-getup-loss' else RepeatedLossProjector
        if mode=='counter-getup-loss':
            from djtt_counter_combat_probe import CounterGetupCombatOracles
            oracles=CounterGetupCombatOracles(elf,assets,host)
        elif mode=='front-getup-loss':
            from djtt_front_getup_combat_probe import FrontGetupCombatOracles
            oracles=FrontGetupCombatOracles(elf,assets,host)
        elif mode=='paired-getup-loss':
            from djtt_getup_combat_probe import GetupCombatOracles
            oracles=GetupCombatOracles(elf,assets,host)
        else:oracles=ActiveCombatOracles(elf,assets,host)
        opening=cls(oracles,bonuses,
            lambda run:Path(run['summary_path']).read_bytes(),lambda run:Path(run['combat_path']).read_bytes())
        project=ContinuousLossProjector(opening,project)
    return EarningsSettler(project,bonuses,EarningsOracle(elf))


class CheckedSessionSettlement:
    """Compare restored replay before the journal can publish each credit."""
    def __init__(self,settle,staged):
        self.settle=settle;self.staged=staged;self.policy=settle.policy

    def __call__(self,before,completed,capture,run):
        if run.get('save_ok') is not True:
            raise ValueError('session settlement requires completed save restoration')
        if before.sequence not in (1,1169):raise ValueError('unsupported continuous settlement event')
        number=1 if before.sequence==1 else 2
        done,receipt=self.settle(before,completed,capture,run)
        if (encode(done)!=(self.staged/f'{number:04d}-complete.json').read_bytes() or
                json_bytes(receipt)!=(self.staged/f'{number:04d}-earnings.json').read_bytes()):
            raise ValueError('post-restoration economics differ before campaign publication')
        return done,receipt


class ContinuousLossProjector:
    def __init__(self,opening,passive):
        self.opening=opening;self.passive=passive
        self.policy='djtt-continuous-active-opening-passive-manny-1/'+opening.policy+'/'+passive.policy

    def __call__(self,before,capture,run):
        if run.get('save_ok') is not True:
            raise ValueError('continuous earnings require completed session save restoration')
        return self._project(before,capture,run,False)

    def provisional(self,before,capture,run):
        if run.get('save_ok') is not None or run.get('guard_status')!='pending-complete-session-restoration':
            raise ValueError('continuous carry requires explicitly pending session restoration')
        return self._project(before,capture,run,True)

    def _project(self,before,capture,run,provisional):
        if before.sequence==1:
            component=self.opening
            project=component.provisional if provisional else component
        elif before.sequence==1169:
            component=project=self.passive
        else:raise ValueError('continuous earnings support only opening and Manny losses')
        result=project(before,capture,run)
        return replace(result,qualification={**result.qualification,
            'component_policy':component.policy,'policy':self.policy})
