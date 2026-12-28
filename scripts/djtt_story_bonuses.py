"""Independent summary-bonus rules for nonnegative donor counters.

Returns localization-table indices and signed point values, in display order.
The 90-byte input is a donor summary; native actor bytes are never accepted.
Only the signed performance delta at summary+0x3c may be negative.
"""
import math
import struct
from djtt_story_rewards import f32


def summary_bonuses(summary, winner, slot):
    if len(summary)!=90 or winner not in (0,1) or slot not in (0,1):
        raise ValueError('requires a two-player donor summary and winner/slot')
    fields=struct.unpack('<45h',summary)
    if any(v<0 for i,v in enumerate(fields) if i!=0x3c//2):
        raise ValueError('negative summary counter outside qualified domain')
    get=lambda context_offset:fields[(context_offset-0x14)//2]
    out=[]
    def add(label,value):
        if value:out.append((label,value))
    def tier(label,offset,start,values):
        n=get(offset)
        if n>=start:add(label,values[min(n-start,len(values)-1)])
    n=get(0x14)
    if n:add(0,500 if n<3 else 1000 if n<5 else 2000)
    for label,offsets,values in ((1,(0x16,0x18,0x1a),(500,1500,3000)),
                                  (3,(0x24,0x26,0x28,0x2a),(300,750,1500,2000))):
        amount=0
        for offset,value in zip(offsets,values):
            if get(offset)==1:amount=value
        add(label,amount)
    for args in ((2,0x1e,2,(150,300,750,1500,2000)),
                 (4,0x30,2,(500,750,1000,1500)),
                 (5,0x20,1,(1500,2000,3500,5000,8000)),
                 (6,0x44,2,(750,1000,1500,2000,3500)),
                 (7,0x22,2,(500,750,1500,2000,3000)),
                 (8,0x42,2,(200,500,1000,1500,2000)),
                 (9,0x2e,2,(500,1000,2000,3000)),
                 (10,0x46,2,(1000,1500,2000,3500,5000)),
                 (11,0x3e,2,(200,500,750,1500,2000)),
                 (12,0x48,2,(400,600,800,1500,2000)),
                 (13,0x38,2,(100,150,200,500,1000)),
                 (14,0x40,2,(300,1000,2000)),
                 (33,0x36,2,(500,750,1500,2000)),
                 (34,0x2c,2,(1000,2000,5000,6500,8000)),
                 (37,0x4a,3,(-200,-500,-1000))):tier(*args)
    if get(0x32):
        # Original divides first, then multiplies the integer quotient by 100.
        ratio=(get(0x34)//get(0x32))*100
        if ratio>=60:add(18,1500 if ratio<70 else 2000 if ratio<80 else 5000 if ratio<90 else 6500 if ratio<100 else 8000)
    if get(0x3a):
        ratio=math.trunc(f32(f32(f32(get(0x3a))/f32(get(0x3a)+get(0x3c)))*f32(100)))
        if ratio>=80:add(36,-600 if ratio<90 else -800 if ratio<100 else -1000)
    for label,offset,value in ((17,0x66,2000),(32,0x68,1000),(35,0x6a,2000),(38,0x6c,-1000)):
        if get(offset)==1:add(label,value)
    if winner==slot:
        n=get(0x4c)
        if n>=60:add(15 if n<100 else 16,(1000,1500,3500,6500,8000)[min((n-60)//10,4)])
        delta=get(0x50)
        if delta>=70:add(19,500 if delta<90 else 1000)
        if delta<-69:add(39,-500 if delta>=-89 else -1000)
        seconds=get(0x52)
        if seconds<181:add(20,1000 if seconds>=61 else 5000 if seconds>=31 else 8000)
        # Finish flags share one entry; a later higher value replaces it.
        chosen=None
        for index,value in enumerate((2500,5000,3500,3500,3500,5000,5000,5000,5000)):
            if get(0x54+index*2)==1 and (chosen is None or value>chosen[1]):chosen=(21+index,value)
        if n<21 and (chosen is None or chosen[1]<5000):chosen=(30,5000)
        if chosen:out.append(chosen)
    n=get(0x4e)
    if n>=40:add(31,2000 if n<50 else 3000)
    return tuple(sorted(out))
