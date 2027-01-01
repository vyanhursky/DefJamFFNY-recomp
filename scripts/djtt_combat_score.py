"""Donor move-score policy; descriptors and history are in PSP domains.

Percentages are read from the audited donor image by the caller. This module
does not infer donor moves, weights or repetitions from a native final score.
"""
import math
from djtt_story_rewards import read,write,f32
from djtt_combat_counters import signed


def repetition_factor(actor,descriptor,percentages):
    if len(actor)!=0x15f0 or len(descriptor)!=0x60 or len(percentages)!=5:
        raise ValueError('requires a donor actor, move descriptor and five percentages')
    if not all(math.isfinite(v) for v in percentages):raise ValueError('nonfinite repetition percentage')
    if not read(descriptor,0x40,'I')&0x20000:return 1.0
    move=read(descriptor,0);key=read(descriptor,0x4a,'h') if move<10000 else read(actor,0x70)
    matches=sum(read(actor,0xd28+4*i)==move or read(actor,0xd50+4*i)==key for i in range(5))
    return 1.0 if not matches else f32(1.0-f32(f32(percentages[matches-1])/100.0))


def add_points(actor,delta,caption=None):
    if len(actor)!=0x15f0 or type(delta) is not int:raise ValueError('requires a donor actor and integer delta')
    out=bytearray(actor)
    write(out,0xd0c,min(9999999,max(0,signed(read(actor,0xd0c,'I')+delta,32))))
    write(out,0xd10,read(actor,0xd10,'I')+delta)
    write(out,0xd08,read(actor,0xd08,'H')|1,'H')
    if caption is not None:write(out,0xd14,caption)
    return bytes(out)



def clear_transient(actor):
    """235FC8: retire the displayed award/status, retaining total and chains."""
    if type(actor)is not bytes or len(actor)!=0x15f0:raise ValueError('requires a complete immutable donor actor')
    out=bytearray(actor);write(out,0xd08,0,'H');write(out,0xd10,0)
    return bytes(out)

def award_move(actor,opponent,descriptor,percentages,default_caption):
    """Complete 235FE4 policy and 236168 adder; no render/string callees.

    History is the pre-award history. A match of move OR key counts once for
    each of its first five entries. The 250 minimum follows rounding to tens,
    including a negative nonzero signed descriptor weight.
    """
    if len(actor)!=0x15f0 or len(opponent)!=0x15f0 or len(descriptor)!=0x60:
        raise ValueError('requires donor actor/opponent and descriptor')
    if read(actor,0x10d2,'H')&0x400 or read(opponent,0x10d2,'H')&0x400:return 0,bytes(actor)
    base=read(descriptor,0x46,'h')*100
    if not base:return 0,bytes(actor)
    move=read(descriptor,0)
    factor=1.0 if 31<=move<=34 or 38<=move<=41 else repetition_factor(actor,descriptor,percentages)
    scaled=math.trunc(f32(f32(base)*factor))
    rounded=math.trunc((scaled+5)/10)*10
    points=max(250,rounded)
    caption=read(descriptor,0x58,'I') or default_caption
    return points,add_points(actor,points,caption)


def native_ordinary_award(actor,opponent_address,descriptor,percentages,scale):
    """Bounded 1BCDD0 contrast, ordinary mode and a negative caption index.

    Uses double intermediates for the probe corpus, not a general x87 model.
    It intentionally does not accept the special mode-19 sign policy.
    """
    if len(actor)!=0x12e8 or len(descriptor)!=0x60:raise ValueError('native actor/descriptor required')
    move=read(descriptor,0);key=read(descriptor,0x56,'h') if move<10000 else read(actor,0x80)
    if read(actor,4,'I')==opponent_address or read(actor,8,'I')==opponent_address:return 0
    if read(actor,0x932,'H')&0x200:return 0
    weight=read(descriptor,0x52,'h')*100
    if not weight:return 0
    matches=0
    if read(descriptor,0x48,'I')&0x10000000 and not (31<=move<=34 or 38<=move<=41):
        matches=sum(read(actor,0x49c+i*4)==move or read(actor,0x4c4+i*4)==key for i in range(5))
    factor=1.0 if not matches else 1.0-percentages[matches-1]*scale
    return max(250,math.trunc((math.trunc(weight*factor)+5)/10)*10)
