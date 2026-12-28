"""Independent event-writer models; the games' event IDs remain separate.

These describe storage operations, not a complete cross-game semantic mapping.
Actor inputs are native to the named game. Never pass an Xbox actor to the PSP
writer or infer an event correspondence merely from equal integer IDs.
"""
import math
import struct
from djtt_story_rewards import read,write,f32


def signed(value,bits):
    value&=(1<<bits)-1
    return value-(1<<bits) if value&(1<<(bits-1)) else value


def psp_event(actors,counters,slot,event,clock=(0,0)):
    if len(actors)!=2 or any(len(a)!=0x15f0 for a in actors) or len(counters)!=180:
        raise ValueError('requires two PSP actors and two 90-byte counter records')
    if slot not in (0,1) or not 0<=event<45 or read(actors[slot],0x18)!=slot:
        raise ValueError('invalid PSP slot or event')
    a=[bytearray(x) for x in actors];out=bytearray(counters);actor=a[slot]
    at=slot*90+event*2
    get=lambda off:read(actor,off,'f')
    def put(value,target=at):write(out,target,value,'H')
    if event in (1,2,3,4):
        index=read(actor,0xd18)-1
        if not 0<=index<45:raise ValueError('PSP selected flag index outside retained counter record')
        put(1,slot*90+2*index)
    elif event in (8,9,10):
        index=read(actor,0xcb4)+6
        if not 0<=index<45:raise ValueError('PSP selected subcategory index outside retained counter record')
        put(1,slot*90+2*index)
    elif event==18:put(read(actor,0x1460))
    elif event==27:put(read(actor,0x145c))
    elif event==28:put(math.trunc(f32(f32(get(0xb9c)/get(0xba0))*100)))
    elif event==29:
        if read(actor,0x10c8,'H')&0x2000:
            value=signed(math.trunc(f32(get(0xba8)*100)),16)
            if value>read(out,at,'h'):put(value)
    elif event==22:
        move=read(actor,0x1380);index=(-1 if move<=0 else 0 if move<21 else
            1 if 35<=move<38 else 2 if 42<=move<46 else 3 if 46<=move<50 else 4 if move>=54 else -1)
        if index>=0:
            actor[0x15d6+index]=1
            put(sum(signed(x,8)!=0 for x in actor[0x15d6:0x15db]))
    elif event==30:put(math.trunc(get(0x1064)))
    elif event==31:put(clock[0]*60+clock[1])
    elif event==11 or 32<=event<=40:put(1)
    elif 41<=event<=44:
        if all(read(out,i*90+event*2,'h')==0 for i in range(2)):put(1)
    else:
        value=signed(read(out,at,'h')+1,16)
        put(min(value,30000))
    return tuple(map(bytes,a)),bytes(out)


def xbox_event(actor,counters,slot,event,world_value=0.0):
    if len(actor)!=0x12e8 or len(counters)!=4*304 or slot not in range(4) or not 0<=event<76:
        raise ValueError('requires a native actor and four 304-byte counter records')
    if read(actor,0x28)!=slot:raise ValueError('native actor slot differs')
    out=bytearray(counters);at=slot*304+event*4
    get=lambda off:read(actor,off,'f')
    def put(value):write(out,at,value)
    direct={8:0x1028,26:0x102c,56:0x1024,59:0x36c}
    if event in direct:put(read(actor,direct[event]))
    elif event in (57,58):put(math.trunc(get(0x350 if event==57 else 0x360)/get(0x354)*100))
    elif event==61:
        if actor[0x925]&0x10:
            value=math.trunc(get(0x35c)*100)
            if value>read(out,at):put(value)
    elif event==60:
        value=math.trunc(get(0x850)*f32(1/60))
        if value>read(out,at):put(value)
    elif event==45:put(math.trunc(get(0x848)*f32(1/60)))
    elif event==63:put(math.trunc(f32(world_value)))
    elif 47<=event<=51:put(1)
    elif 72<=event<=75:
        if all(read(out,i*304+event*4)==0 for i in range(4)):put(1)
    else:put(min(signed(read(out,at,'I')+1,32),100000000))
    return bytes(out)


def psp_history(actors,counters,slot,params):
    """2363B4: ten move/key entries and the Striking Blow consumer's use count."""
    if (len(params)!=0x60 or len(actors)!=2 or any(len(a)!=0x15f0 for a in actors) or
        len(counters)!=180 or slot not in (0,1) or read(actors[slot],0x18)!=slot):
        raise ValueError('requires PSP actors, counters, slot and move descriptor prefix')
    if not read(params,0x40,'I')&0x20000:return tuple(map(bytes,actors)),bytes(counters)
    a=[bytearray(x) for x in actors];actor=a[slot];out=bytes(counters)
    move=read(params,0);key=read(params,0x4a,'h') if move<10000 else read(actor,0x70)
    actor[0xd2c:0xd50]=actor[0xd28:0xd4c];actor[0xd54:0xd78]=actor[0xd50:0xd74]
    write(actor,0xd28,move);write(actor,0xd50,key)
    if not 55<=move<89:
        count=sum(read(actor,0xd28+4*i)==move and read(actor,0xd50+4*i)==key for i in range(10))
        if count>read(actor,0x145c):
            write(actor,0x145c,count);a,out=psp_event(a,out,slot,27);a=list(map(bytearray,a));actor=a[slot]
    offset=0x1464+move if move<10000 else move-0x1221
    if not 0<=offset<len(actor):raise ValueError('move use byte outside actor')
    actor[offset]=1
    count=sum(actor[0x1464+i]!=0 for i in range(55,121))
    if count>read(actor,0x1460):
        write(actor,0x1460,count);a,out=psp_event(a,out,slot,18)
    return tuple(map(bytes,a)),out


def xbox_history(actor,counters,slot,params):
    """1BCAE0: different move groups despite the shared history structure."""
    if (len(params)!=0x60 or len(actor)!=0x12e8 or len(counters)!=1216 or
        slot not in range(4) or read(actor,0x28)!=slot):
        raise ValueError('requires a native actor, counters, slot and move descriptor prefix')
    if not read(params,0x48,'I')&0x10000000:return bytes(actor),bytes(counters)
    actor=bytearray(actor);out=bytes(counters)
    move=read(params,0);key=read(params,0x56,'h') if move<10000 else read(actor,0x80)
    actor[0x4a0:0x4c4]=actor[0x49c:0x4c0];actor[0x4c8:0x4ec]=actor[0x4c4:0x4e8]
    write(actor,0x49c,move);write(actor,0x4c4,key)
    if not 54<=move<=87:
        count=sum(read(actor,0x49c+4*i)==move and read(actor,0x4c4+4*i)==key for i in range(10))
        if count>read(actor,0x1024):
            write(actor,0x1024,count);out=xbox_event(actor,out,slot,56)
    offset=0x1030+move if move<10000 else move-5731
    if not 0<=offset<len(actor):raise ValueError('move use byte outside native actor')
    actor[offset]=1
    count=sum(actor[0x1030+i]!=0 for i in (*range(54,110),*range(125,130)))
    if count>read(actor,0x102c):write(actor,0x102c,count);out=xbox_event(actor,out,slot,26)
    count=sum(actor[0x1030+i]!=0 for i in (*range(1,21),*range(35,38)))
    if count>read(actor,0x1028):write(actor,0x1028,count);out=xbox_event(actor,out,slot,8)
    return bytes(actor),out
