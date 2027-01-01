"""Typed model of original 15a528 cash credit from the summary ledger.

Ledger fields retain offsets: entry[0] is an identity domain, +8 a base amount,
+0xc a signed score. Modes are original context values, not host match enums.
This boundary neither generates combat score nor applies authored SE rewards.
"""
from dataclasses import dataclass
from djtt_story_rewards import read,write


def stage_purse(state,won):
    """130DF0/15A4F4: current stage's signed purse for player zero.

    Use the awaiting-result story page, before terminal advancement changes its
    stage cursor. This value alone is not a complete summary cash entitlement.
    """
    if len(state)!=4096 or type(won) is not bool:raise ValueError('requires a story page and explicit player outcome')
    stage=read(state,0x1f4)
    if not 0<=stage<4:raise ValueError('stage cursor outside qualified sequence slots')
    return read(state,0x248+60*stage+(0 if won else 2),'h')


@dataclass(frozen=True)
class EarningsRow:
    identity: int
    base_amount: int
    score: int


def credit_earnings(profile, mode, rows, selected_slot=0):
    if len(profile)!=8192 or not 1<=len(rows)<=4:
        raise ValueError('requires an 8 KiB profile and one to four typed ledger rows')
    if type(mode) is not int or not 0<=mode<=0xffffffff:
        raise ValueError('context mode must be an original unsigned word')
    if mode==3 and (type(selected_slot) is not int or not 0<=selected_slot<len(rows)):
        raise ValueError('selected summary slot outside supplied ledger')
    if any(not isinstance(r,EarningsRow) or any(type(v) is not int or not 0<=v<=0xffffffff
        for v in (r.identity,r.base_amount,r.score)) for r in rows):
        raise ValueError('ledger fields must be unsigned words')
    signed=lambda v:v if v<0x80000000 else v-0x100000000
    row=rows[selected_slot if mode==3 else 0]
    score=signed(row.score)
    amount=0
    if mode==0:
        amount=(row.base_amount+(score//100 if score>=100 else 0))&0xffffffff
    elif mode in (1,3) and signed(row.identity)>=68 and score>=100:
        amount=score//100
    out=bytearray(profile)
    write(out,0x18,min((read(profile,0x18,'I')+amount)&0xffffffff,99999999))
    return amount,bytes(out)
