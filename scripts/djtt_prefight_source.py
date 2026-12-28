"""Bounded source pre-fight event selection and loaded-header substitution.

These helpers do not start fights, advance stages or credit results. The native
campaign has not yet opted into a general pre-fight frontend transaction.
"""
import struct


def current_stage(state):
    if len(state)!=4096:raise ValueError('pre-fight requires a full story page')
    stage=struct.unpack_from('<i',state,0x1f4)[0];count=state[0x219]
    if not 1<=count<=3 or not 0<=stage<count:raise ValueError('pre-fight stage is outside the loaded record')
    return stage


def event_id(state):
    if len(state)!=4096:raise ValueError('pre-fight requires a full story page')
    # Original7ced8 selects EV0933 outside a story sequence, without consulting
    # its cursor. Preserve that lazy branch rather than inventing stage0.
    if struct.unpack_from('<i',state)[0]==-1:return 933
    return struct.unpack_from('<h',state,0x22a+60*current_stage(state))[0]


def patch_opponent(event,state,object_flag=0):
    if len(event)!=6596 or len(state)!=4096 or type(object_flag)is not int or not 0<=object_flag<=255:
        raise ValueError('invalid pre-fight event/context shape')
    if object_flag:return bytes(event)
    # Original7cddc stops after the first100 on each invocation. Other actor
    # slots, -2/current-actor markers, text and all remaining bytes survive.
    out=bytearray(event)
    for slot in range(4):
        if struct.unpack_from('<i',event,12+4*slot)[0]==100:
            opponent=struct.unpack_from('<b',state,0x228+60*current_stage(state))[0]
            struct.pack_into('<i',out,12+4*slot,opponent);break
    return bytes(out)


def entry_queue(header_word):
    return (0xac040,0xac124,7)if header_word==1 else(0x7ca9c,0x7cc74,6)


def continuation_queue(status):
    if status not in(0,1):raise ValueError('terminal/special continuation is outside this pre-fight boundary')
    return (0x7ca9c,0x7cc74,6)if status==0 else(0x1300fc,0x130194,1)
