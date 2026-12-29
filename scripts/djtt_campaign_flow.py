"""Campaign-stage kernel with explicit supplied outcomes and prototype economics.

This does not produce native fight results or qualify DJTT combat scoring.
The separate checkpoint policy prevents reuse as a verified earnings receipt.
"""
from dataclasses import dataclass, replace
import math
import struct

from djtt_story import advance_story_pages
from djtt_story_campaign import digest, json_bytes
from djtt_story_checkpoint import encode
from djtt_story_earnings import EarningsRow, credit_earnings, stage_purse
from djtt_story_milestones import milestone_notifications
from djtt_story_result import result_dialogue, result_statistics, retain_health
from djtt_story_rewards import apply_rewards, read, write

POLICY = 'djtt-campaign-provisional-native-score-1'
POLICY_HASH = digest(POLICY.encode('ascii'))


def fork_prototype(checkpoint):
    checkpoint.validate()
    if checkpoint.phase != 'awaiting_result' or checkpoint.earnings_receipt is not None:
        raise ValueError('prototype fork requires an unconsumed event checkpoint')
    if 'provisional_campaign_policy' in checkpoint.sources:
        raise ValueError('checkpoint is already a prototype fork')
    return replace(checkpoint, sources={**checkpoint.sources,
        'provisional_campaign_policy': POLICY_HASH,
        'prototype_parent': digest(encode(checkpoint))})


def campaign_start(initial):
    """Fork the opening or retain a linked unconsumed prototype continuation."""
    initial.validate()
    if initial.phase!='awaiting_result':
        raise ValueError('campaign start requires an unconsumed checkpoint')
    policy=initial.sources.get('provisional_campaign_policy')
    if policy is None:
        if initial.sequence!=1:
            raise ValueError('non-opening start requires a linked prototype checkpoint')
        return fork_prototype(initial)
    if (policy!=POLICY_HASH or 'prototype_parent' not in initial.sources
            or initial.sequence!=1 and 'parent_checkpoint' not in initial.sources):
        raise ValueError('prototype checkpoint policy or parent binding differs')
    return initial


@dataclass(frozen=True)
class SuppliedOutcome:
    before_sha256: str
    won: bool
    score: int
    seconds: int
    health: tuple | None
    result_code: int | None = None

    def record(self):
        value=dict(schema='djtt-supplied-stage-outcome-1', before_sha256=self.before_sha256,
            won=self.won, score=self.score, seconds=self.seconds,
            health=list(self.health) if self.health is not None else None,
            provenance='supplied-test-input; not a played fight')
        if self.result_code is not None:value['result_code']=self.result_code
        return value


def provisional_credit(profile, state, won, native_score):
    """Exact stage purse plus intentionally approximate score/100 bonus.

    Apply after authored event rewards. Preserve last-authored-reward field28,
    DP, unlocks and every other profile byte. This is a new prototype policy.
    """
    if type(won) is not bool or type(native_score) is not int or not 0 <= native_score <= 9999999:
        raise ValueError('prototype credit requires a bounded score and explicit outcome')
    purse = stage_purse(state, won)
    if purse < 0:
        raise ValueError('negative purse requires a separate prototype rule')
    row = EarningsRow(0, purse, native_score)
    amount, changed = credit_earnings(profile, 0, (row,))
    return changed, dict(policy=POLICY, accuracy='provisional', stage_purse=purse,
        performance_bonus=native_score//100 if native_score >= 100 else 0,
        score_input=native_score, credited_amount=amount,
        cash_before=read(profile, 0x18, 'I'), cash_after=read(changed, 0x18, 'I'),
        ordering='authored rewards, then prototype summary credit',
        donor_score_conversion_qualified=False), row


def advance_supplied(checkpoint, outcome, reward_tables, *, verifier=None, cash_oracle=None,caller_statistics=False,caller_terminal=False,defer_notification=False,full_campaign=False,terminal_critical_win=False,scene_critical_win=False):
    """Advance one original authored stage, with optional original-code checks.

    Intermediate stages retain the event and next stage cursor. Terminal stages
    apply original milestones/rewards. Input checkpoint binding rejects stale
    results, including applying a stage credit twice to its returned checkpoint.
    Runtime callers still need an independently validated result adapter.
    """
    checkpoint.validate()
    if full_campaign:
        from djtt_campaign_full import enabled
        if not enabled(checkpoint):raise ValueError('full terminal policy requires its explicit checkpoint')
    if (checkpoint.phase != 'awaiting_result' or checkpoint.earnings_receipt is not None
            or checkpoint.sources.get('provisional_campaign_policy') != POLICY_HASH):
        raise ValueError('requires an unconsumed prototype checkpoint')
    if (not isinstance(outcome, SuppliedOutcome)
            or outcome.before_sha256 != digest(encode(checkpoint))):
        raise ValueError('supplied result is stale or belongs to a different checkpoint')
    s, p, u, f = checkpoint.state, checkpoint.profile, checkpoint.unlocks, checkpoint.frontend
    stage, count = read(s, 0x1f4), read(s, 0x219, 'b')
    if not 1 <= count <= 3 or not 0 <= stage < count:
        raise ValueError('invalid authored stage cursor')
    stage_at = 0x21c + 60 * stage
    kind = read(s, stage_at)
    subway = full_campaign and kind == 1 and read(s, stage_at + 16, 'b') == 3
    dragon = full_campaign and kind == 1 and read(s, stage_at + 16, 'b') == 4
    codes = (9, 33, 65)
    if subway: codes += (257,)
    if dragon: codes += (2049,)
    if (type(outcome.won) is not bool or type(outcome.score) is not int
            or not 0 <= outcome.score <= 9999999 or type(outcome.seconds) is not int
            or not 0 <= outcome.seconds <= 32767
            or outcome.result_code is not None and (type(outcome.result_code) is not int or outcome.result_code not in codes)):
        raise ValueError('unsupported prototype result values')
    if kind not in (0, 1):
        raise ValueError('unsupported authored stage kind')
    if type(terminal_critical_win)is not bool or terminal_critical_win and not(
            full_campaign and checkpoint.sequence==6 and kind==1 and stage==2 and count==3 and outcome.won
            and read(s,0x308)==1 and read(s,0x30c)==1 and read(s,0x2f4,'h')==-1):
        raise ValueError('zero-health winning input needs the measured SE6 terminal recovery')

    if type(scene_critical_win)is not bool or scene_critical_win and not(
            full_campaign and not terminal_critical_win and checkpoint.sequence==991 and kind==1 and stage==1 and count==3
            and outcome.won and outcome.result_code==33 and read(s,0x294)==0 and read(s,0x2f4,'h')==11):
        raise ValueError('zero-health scene win requires the measured SE991 callback')

    if kind == 1:
        h = outcome.health
        if (not isinstance(h, tuple) or len(h) != 7
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in h)
                or h[1] <= 0 or not 0 <= h[0] <= h[1]
                or any(not 0 <= v <= 50 for v in h[2:])
                or outcome.won and h[0] <= 0 and not(terminal_critical_win or scene_critical_win) or not full_campaign and not outcome.won and h[0] != 0):
            raise ValueError('requires explicit donor-domain health for the supplied fight')
    elif outcome.health is not None or outcome.score or outcome.seconds or outcome.result_code is not None:
        raise ValueError('non-fight acknowledgement cannot carry fight statistics or earnings')
    flags = int(outcome.won)
    proof = {}
    if verifier:
        proof['dialogue'] = verifier.dialogue.select(s, f, flags)
    dialogue, f = result_dialogue(s, f, flags)
    if kind == 1:
        health = struct.pack('<7f', *outcome.health)
        summary = bytearray(90)
        write(summary, 0x3e, outcome.seconds, 'H')
        # Original233220 sets winner summary42 for code&8. 15B0A4 consumes
        # that method flag; omitting it would lose the submission win count.
        if outcome.result_code==9 and outcome.won:write(summary,0x42,1,'H')
        summary = bytes(summary)
        if verifier:
            proof['health'] = verifier.result.transfer_health(s, p, f, health, flags)
        p = retain_health(s, p, f, health, flags)
        apply_statistics=not caller_statistics or read(s,0x254+60*stage)!=0
        if caller_statistics and verifier:
            proof['statistics_gate']=verifier.result.statistics_gate(s)
            if proof['statistics_gate']['applied']!=apply_statistics:
                raise AssertionError('statistics caller predicate differs')
        if apply_statistics:
            if verifier:
                proof['statistics'] = verifier.result.transfer(s, p, summary, flags)
            p = result_statistics(s, p, summary, flags)
    if verifier:
        proof['advance'] = verifier.advance.advance(s, p, flags)
    status, s, p = advance_story_pages(s, p, flags)
    terminal = status in (2, 3)
    milestone = -1
    authored_before = read(p, 0x18, 'I')
    notification=read(s,0x2f4,'h')
    deferred=terminal and status==3 and (defer_notification or full_campaign and notification>=0 and (p[0x46]==1 or outcome.won))
    if defer_notification and (checkpoint.sequence!=635 or read(s,0x2f4,'h')!=7 or not caller_terminal):
        raise ValueError('notification deferral requires the registered compound caller')
    if terminal and (not deferred or full_campaign):
        if verifier and (not caller_terminal or status==3 and p[0x46]==1):
            proof['milestone'] = verifier.milestone.check(s, p)
        if not caller_terminal or status==3 and p[0x46]==1:
            milestone, s, p = milestone_notifications(s, p)
        if full_campaign and status==3:
            from djtt_campaign_full import pending_notification
            notification=pending_notification(s,p,outcome.won)
            deferred=notification is not None
        if not deferred:
            pages = apply_rewards(s, p, u, f, flags, reward_tables)
            if verifier:
                proof['rewards'] = verifier.rewards.compare((s, p, u, f), flags, expected=pages)
            s, p, u, f = pages
    if terminal_critical_win and (outcome.health[0]!=0 or not terminal or deferred or read(p,0x8c,'f')<=0):
        raise ValueError('critical terminal win did not reach original positive health recovery')
    if scene_critical_win and (outcome.health[0]!=0 or terminal or deferred or status!=0
            or read(s,0x1f4)!=2 or read(p,0x8c,'f')!=0):
        raise ValueError('critical scene win did not preserve zero health at the original scene boundary')
    authored_delta = read(p, 0x18, 'I')-authored_before
    economics = dict(policy=POLICY, accuracy='provisional', credited_amount=0,
        score_input=0, cash_before=read(p, 0x18, 'I'), cash_after=read(p, 0x18, 'I'),
        donor_score_conversion_qualified=False)
    if kind == 1:
        before_credit = p
        p, economics, row = provisional_credit(p, checkpoint.state, outcome.won, outcome.score)
        if cash_oracle:
            proof['cash_arithmetic'] = cash_oracle.check(before_credit, 0, (row,))
            if proof['cash_arithmetic']['profile_sha256'] != digest(p):
                raise AssertionError('prototype cash arithmetic differs from original')
    result_id = digest(json_bytes(outcome.record()))
    receipt = dict(schema='djtt-prototype-stage-receipt-1', policy=POLICY,
        evidence_mode='supplied outcomes; no native fight launched', sequence=checkpoint.sequence,
        stage=stage, stage_kind=kind, input_sha256=result_id,
        before_checkpoint_sha256=outcome.before_sha256, won=outcome.won,
        terminal=terminal, status=status, next_stage=read(s, 0x1f4),
        result_dialogue=dialogue, milestone_dispatch=milestone,
        authored_cash_delta=authored_delta, earnings=economics,
        original_checks=proof, original_progression_checked=verifier is not None,
        played_fight=False, donor_scoring_qualified=False,
        output_pages_sha256=digest(s+p+u+f))
    if terminal_critical_win:receipt['terminal_critical_win']='Unchanged zero health input; original SE6 terminal full recovery.'
    if scene_critical_win:receipt['scene_critical_win']='Unchanged zero health input; original SE991 scene then notification11 recovery.'
    if caller_terminal:receipt['terminal_caller']='Status2 direct rewards; status3 phase-dependent notification/milestone dispatch.'
    if deferred:
        receipt.update(terminal=False,terminal_status=status,pending_notification=notification)
    if caller_statistics:receipt['statistics_dispatch']='Original caller: stage+38 must be nonzero.'
    finished = replace(checkpoint, phase='complete' if terminal and not deferred else 'awaiting_result',
        state=s, profile=p, unlocks=u, frontend=f,
        receipts=(result_id,) if terminal and not deferred else (),
        earnings_receipt=digest(json_bytes(receipt)) if terminal and not deferred else None)
    finished.validate()
    return finished, receipt
