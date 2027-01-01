"""Versioned native limb carry for the provisional campaign only.

Original shared-move indices and indexed health accessors establish identity
ordering. Damage magnitudes and faithful combat equivalence are not implied.
Starting limbs below25 need a separate injury/cache initialization contract.
"""
from dataclasses import replace
import math
import struct
from djtt_story_campaign import digest

POLICY='djtt-native-limb-carry-and-result9-1'
POLICY_HASH=digest(POLICY.encode('ascii'))
SOURCE='prototype_mapped_limb_policy'
DONOR_TO_NATIVE=(0,1,2,3,4)


def enabled(cp):
    value=cp.sources.get(SOURCE)
    if value is not None and value!=POLICY_HASH:
        raise ValueError('unrecognized mapped-limb campaign policy')
    return value is not None


def start(cp,requested=False):
    if enabled(cp) and not requested:
        raise ValueError('mapped-limb checkpoint requires its explicit session policy')
    return replace(cp,sources={**cp.sources,SOURCE:POLICY_HASH}) if requested else cp


def limb_words(values,*,initial=False):
    if (len(values)!=5 or any(type(v) not in (int,float) or not math.isfinite(v)
            or not (25 if initial else 0)<=v<=50 for v in values)):
        raise ValueError('limbs outside qualified carry/initialization domain')
    return struct.unpack('<5I',struct.pack('<5f',*values))


def native_to_donor(words):
    if len(words)!=5 or any(type(v) is not int or not 0<=v<=0xffffffff for v in words):
        raise ValueError('requires five native limb words')
    values=struct.unpack('<5f',struct.pack('<5I',*words));limb_words(values)
    return tuple(values[index] for index in DONOR_TO_NATIVE)
