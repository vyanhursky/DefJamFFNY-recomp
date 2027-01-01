"""Guarded Unicorn RNG object layouts for four-word and retail31-word probes.

This builds isolated probe memory only. It does not migrate campaign checkpoints,
seed the running PSP, or establish the retail frontend's refresh schedule.
"""
import struct
from djtt_story_conditions import ConditionRandom


def context(address,words,front=1,rear=3):
    if type(address)is not int or not 0<=address<=0xfffff000 or address%4:
        raise ValueError('RNG probe address must be aligned and bounded')
    if len(words)not in(4,31)or any(type(x)is not int or not 0<=x<=0xffffffff for x in words):
        raise ValueError('RNG probe requires four or31 unsigned words')
    if type(front)is not int or type(rear)is not int:
        raise ValueError('RNG probe cursors must be integer indices')
    ConditionRandom(words,front,rear)
    raw=bytearray(b'\xa5'*4096)
    struct.pack_into('<4I',raw,0,address+0x100,address+0x100+4*front,address+0x100+4*rear,address+0x100+4*len(words))
    struct.pack_into('<'+'I'*len(words),raw,0x100,*words)
    return raw


def advanced(before,address,random):
    expected=context(address,random.words,random.front,random.rear)
    # Every byte outside the four pointers and complete ring is a guard.
    end=0x100+4*len(random.words)
    if len(before)!=4096:raise ValueError('RNG probe context guards differ')
    begin,front,rear,limit=struct.unpack_from('<4I',before)
    if (begin!=address+0x100 or limit!=address+end or front==rear or
            any(not begin<=v<limit or(v-begin)%4 for v in(front,rear))):
        raise ValueError('RNG probe context header differs')
    if len(before)!=4096 or before[16:0x100]!=expected[16:0x100]or before[end:]!=expected[end:]:
        raise ValueError('RNG probe context guards differ')
    return expected
