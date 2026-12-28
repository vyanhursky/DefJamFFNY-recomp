"""Bounded starting-health record for the offered SE1170 CAP/Bless experiment.

Consumes the original donor configuration's health ratio only when capacity
and all five limbs already match the native fixture. It uses the native
initializer's current/recoverable/cached-ratio rules; this is not a general
stat/limb conversion or proof of the PSP combat initializer's later rounding.
"""
import hashlib
import re
import struct
from djtt_story_checkpoint import encode
from djtt_story_rewards import read,f32


def initialization_record(checkpoint):
    checkpoint.validate()
    s,p,f=checkpoint.state,checkpoint.profile,checkpoint.frontend
    if (checkpoint.phase!='awaiting_result' or checkpoint.sequence!=1170
        or read(s,0)!=1170 or read(s,0x1f4)!=0 or s[0x219]!=1
        or read(s,0x21c)!=1 or read(s,0x224,'b')!=-1 or s[0x228]!=2 or s[0x22c]!=4
        or s[0x234]!=0 or read(s,0x254)!=1 or read(s,0x308)!=1 or read(s,0x30c)!=0
        or read(p,0x14,'H')!=2 or read(p,0x16,'H')!=0
        or struct.unpack_from('<3i',p,0x54)!=(0,-1,-1)
        or read(f,0x18)!=86 or read(f,0x1c)!=2
        or not all(key in checkpoint.sources for key in ('parent_checkpoint','third_preparation','third_sequence'))):
        raise ValueError('requires the offered, linked SE1170 CAP/Bless fixture')
    current,capacity,*limbs=struct.unpack_from('<7I',p,0x8c)
    # Only the actual post-Manny partial-recovery state is admitted. Matching
    # limbs avoid claiming a general cross-game limb-index correspondence.
    if current!=0x42e4cccd or capacity!=0x43300000 or limbs!=[0x42480000]*5:
        raise ValueError('unsupported donor capacity, recovery or limb health')
    sha=hashlib.sha256(encode(checkpoint)).hexdigest()
    # Original donor configuration rounds profile current/maximum to float32.
    # Original native initializer consumes that ratio, rather than copying the
    # stored profile word; the current fixture's product is one ULP higher.
    health,maximum=struct.unpack_from('<2f',p,0x8c)
    native=struct.unpack('<I',struct.pack('<f',f32(health/maximum)*maximum))[0]
    return f'DJHC2\n1170 1 97 38\n{capacity:08x} {native:08x} 42480000\n{sha}\n'.encode('ascii')


def verify_initialization(checkpoint,line):
    """Check the one emitted write against the unconsumed donor checkpoint."""
    record=initialization_record(checkpoint)
    pattern=(r'\[DJTT-HEALTH-CARRY2\] sequence=1170 match=1 step=([0-9]+) actor=003B92E0 '
        r'before=43300000 after=42E4CCCE capacity=43300000 recoverable=42E4CCCE ratio=3F266667 '
        r'limbs=42480000 checkpoint=([0-9a-f]{64})')
    match=re.fullmatch(pattern,line.strip())
    if not match or not 1<=int(match[1])<=600 or match[2]!=hashlib.sha256(encode(checkpoint)).hexdigest():
        raise ValueError('native starting-health write differs from the donor prescription')
    return dict(sequence=1170,match=1,step=int(match[1]),actor=0x3b92e0,
        before_word=0x43300000,after_word=0x42e4ccce,capacity_word=0x43300000,
        recoverable_word=0x42e4ccce,ratio_word=0x3f266667,
        limb_word=0x42480000,checkpoint_sha256=match[2],record_sha256=hashlib.sha256(record).hexdigest())
