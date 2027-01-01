"""Typed plan for the bounded DJTT story fight-configuration boundary.

All fighter/venue identity tables are supplied from the local donor. The plan
uses donor identifiers and explicit names; it never treats them as host IDs.
Rendering descriptors, live combat, equipment and persistent saves are outside
this adapter. Unknown rule fields retain their offsets.
"""
from dataclasses import dataclass
import struct
import math

from djtt_story_rewards import read,f32,style_bonuses


@dataclass(frozen=True)
class MatchPlan:
    sequence_id: int
    stage: int
    mode: int
    roster_ids: tuple
    core_ids: tuple
    venue_id: int
    field_0d: int
    field_18: int
    field_19: int
    cap_stats: tuple
    cap_moves: tuple
    cap_appearance_00: int
    cap_appearance_09: int
    health_slot: int
    health_ratio: float
    limb_health: tuple
    win_ratio: float
    progress_ratio: float


def cap_core(styles):
    if len(styles)!=3 or any(not -1<=value<=4 for value in styles):
        raise ValueError('unsupported CAP style')
    first,second,third=styles
    base=(86,107,128,149,170)[first] if first>=0 else 170
    if second!=-1:base+=(1,7,12,16,19)[second]
    if third!=-1:base+=third-second+1
    return base


def match_plan(state,profile,roster_cores):
    if len(state)!=4096 or len(profile)!=8192 or len(roster_cores)!=68:
        raise ValueError('match boundary shape mismatch')
    count=read(state,0x219,'b');stage=read(state,0x1f4,'i')
    if not 1<=count<=3 or not 0<=stage<count:raise ValueError('invalid current stage')
    at=0x21c+60*stage
    if read(state,at)!=1:raise ValueError('current stage is not a fight')
    a,b=read(state,at+8,'b'),read(state,at+12,'b')
    venue=read(state,at+16,'b')
    if not -1<=a<68 or not 0<=b<68 or not 0<=venue<29:
        raise ValueError('fight identities/venue must already be resolved')
    styles=list(struct.unpack_from('<3i',profile,0x54))
    source_core=cap_core(styles) if a==-1 else roster_cores[a]
    stats=()
    if a==-1:
        raw=struct.unpack_from('<7i',profile,0x60);bonus=style_bonuses(styles)
        # Original 4037c adds the first six style bonuses and divides signed
        # integers toward zero. Its seventh stat receives no style addition.
        def divided(value):
            value &= 0xffffffff
            if value>=0x80000000:value-=0x100000000
            return (abs(value)//10)*(-1 if value<0 else 1)
        stats=tuple(divided(value+(bonus[i] if i<6 else 0)) for i,value in enumerate(raw))
    health_slot=0
    if a!=-1:
        # Original 30d5c returns zero if no crew slot matches. The caller tests
        # -1, so that case still reads CAP health instead of disabling carryover.
        for index,value in enumerate(struct.unpack_from('<15b',profile,0x1535)):
            if value==a:health_slot=index+1;break
    health=0x8c+health_slot*28;capacity=read(profile,health+4,'f')
    current=read(profile,health,'f');limbs=tuple(struct.unpack_from('<5f',profile,health+8))
    if capacity<=0 or not all(math.isfinite(value) for value in (capacity,current,*limbs)):
        raise ValueError('finite health and positive capacity required')
    ratio=f32(current/capacity)
    wins,total=read(profile,0x16,'H'),read(profile,0x14,'H')
    return MatchPlan(read(state,0),stage,5 if read(state,0)==0 else 2,(a,b),
                     (source_core,roster_cores[b]),venue,read(state,at+13,'b'),read(state,at+24,'b'),read(state,at+25,'b'),
                     stats,tuple(struct.unpack_from('<4i',profile,0x7c)) if a==-1 else (),
                     read(profile,0x250,'b'),read(profile,0x259,'b'),health_slot,ratio,
                     limbs,
                     f32(f32(wins)/f32(total)) if total else 0.,f32(f32(read(profile,0xe,'B'))*f32(.01)))
