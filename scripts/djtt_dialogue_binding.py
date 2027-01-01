"""Bounded source dialogue speaker descriptors, without renderer/resource work.

The original caller's CAP override applies only to -2/current-actor slots in
sequences31..50. Fixed story IDs82/83 bypass the normal roster-key table. This
model does not load an image or admit another campaign action.
"""
import struct
from djtt_prefight_source import current_stage


def speaker_bindings(event,state):
    if len(event)!=6596 or len(state)!=4096:raise ValueError('dialogue binding requires complete source buffers')
    sequence=struct.unpack_from('<i',state)[0];forced=31<=sequence<=50;rows=[]
    for slot,raw in enumerate(struct.unpack_from('<4i',event,12)):
        if raw==-1:continue
        dynamic=raw==-2
        if dynamic and sequence==-1:continue  # The opening precedes the player character.
        actor=(-1 if forced else struct.unpack_from('<b',state,0x224+60*current_stage(state))[0])if dynamic else raw
        photo=dynamic and actor==-1
        rows.append(dict(slot=slot,raw_actor=raw,actor=actor,side=slot//2,mode=7 if photo else 6,
            factory='cap'if photo else'fixed',dynamic=dynamic,photo=photo,
            forced_cap=dynamic and forced,source_key_kind='cap-photo'if photo else'direct'if actor in(82,83)else'roster'if 0<=actor<68 else'unsupported'))
    return rows
