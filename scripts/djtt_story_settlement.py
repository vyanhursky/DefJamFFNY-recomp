"""Verified donor summary settlement with an immutable economic receipt.

The projector must supply a qualified donor payout witness and combat score.
An equivalence-class witness identifies its unknown fields explicitly.
No default/native-score alias exists. Original bonus and cash oracles run
before returning a credited checkpoint. Campaign publication is the atomic
commit point; recomputation from the uncredited checkpoint is a safe retry.
"""
from dataclasses import dataclass,replace
from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_story_earnings import EarningsRow,credit_earnings,stage_purse
from djtt_story_bonuses import summary_bonuses
from djtt_story_rewards import read
from djtt_story_capture import read_capture


@dataclass(frozen=True)
class DonorProjection:
    before_sha256: str
    capture_sha256: str
    summary: bytes
    combat_score: int
    winner: int
    qualification: dict


class EarningsSettler:
    """Inject a qualified semantic projector plus complete original-code checks."""
    policy='djtt-verified-donor-summary-1'
    def __init__(self,project,bonus_oracle,cash_oracle):
        self.project=project;self.bonuses=bonus_oracle;self.cash=cash_oracle
        self.policy='djtt-verified-donor-summary-1/'+getattr(project,'policy','explicit-donor-summary-1')

    def __call__(self,before,completed,capture,run):
        return self._settle(before,completed,capture,run,self.project)

    def provisional(self,before,completed,capture,run):
        """Compute a separate carry witness, without publishing campaign state.

        The continuous controller must replay after complete save restoration
        and compare both checkpoint and economic receipt before publication.
        Historical projectors keep their normal restored-run requirements.
        """
        return self._settle(before,completed,capture,run,self.project.provisional)

    def _settle(self,before,completed,capture,run,project):
        if before.phase!='awaiting_result' or completed.phase!='complete' or completed.earnings_receipt is not None:
            raise ValueError('settlement requires an uncredited completion checkpoint')
        receipt=digest(capture)
        if completed.receipts!=(receipt,) or before.sources!=completed.sources or before.sequence!=completed.sequence:
            raise ValueError('settlement checkpoint/result identity differs')
        projection=project(before,capture,run)
        if (not isinstance(projection,DonorProjection) or projection.before_sha256!=digest(encode(before)) or
                projection.capture_sha256!=receipt or not projection.qualification):
            raise ValueError('complete qualified donor projection required')
        if type(projection.combat_score) is not int or not 0<=projection.combat_score<=9999999:
            raise ValueError('donor combat score outside original clamp')
        if type(projection.winner) is not int or projection.winner not in (0,1):raise ValueError('unsupported donor winner')
        observed=read_capture(capture)
        if (observed['winners']!=1<<projection.winner or observed['losers']!=(3^(1<<projection.winner)) or
                {a['slot'] for a in observed['fighters']}!={0,1}):
            raise ValueError('projected donor outcome differs from actual native result')
        # Broader ordering/saturation cases need separate qualification.
        if read(before.profile,0x18,'I')!=read(completed.profile,0x18,'I'):
            raise ValueError('summary/authored cash ordering is not qualified')
        purse=stage_purse(before.state,projection.winner==0)
        if purse<0:raise ValueError('negative stage purse outside settlement pilot')
        bonuses=summary_bonuses(projection.summary,projection.winner,0)
        bonus_proof=self.bonuses.check(projection.summary,projection.winner,0)
        total=projection.combat_score+sum(value for _,value in bonuses)
        row=EarningsRow(0,purse,total&0xffffffff)
        amount,profile=credit_earnings(completed.profile,0,(row,))
        cash_proof=self.cash.check(completed.profile,0,(row,))
        if cash_proof['amount']!=amount or cash_proof['profile_sha256']!=digest(profile):
            raise AssertionError('original cash settlement differs')
        evidence=dict(schema='djtt-summary-credit-1',status='credited',sequence=before.sequence,
            before_checkpoint_sha256=digest(encode(before)),uncredited_checkpoint_sha256=digest(encode(completed)),
            capture_sha256=receipt,donor_summary_sha256=digest(projection.summary),
            donor_summary_hex=projection.summary.hex(),donor_combat_score=projection.combat_score,
            donor_winner=projection.winner,stage_purse=purse,bonuses=list(bonuses),total_score=total,
            credited_amount=amount,cash_before=read(completed.profile,0x18,'I'),cash_after=read(profile,0x18,'I'),
            credited_profile_sha256=digest(profile),qualification=projection.qualification,
            original_bonus_proof=bonus_proof,original_cash_proof=cash_proof)
        return replace(completed,profile=profile,earnings_receipt=digest(json_bytes(evidence))),evidence
