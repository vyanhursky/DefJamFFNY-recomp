#!/usr/bin/env python3
"""Independent byte-exact model of the bounded PSP story reward closure.

Offsets remain explicit where their user-facing meaning is not established.
The present boundary requires no equipped accessories. Crew members require
independently decoded roster statistics in RewardTables. It
includes the original health recovery, unlock accounting and story reset.
No game constants or text are embedded: RewardTables comes from the local dump.
"""
from dataclasses import dataclass
import struct
import xml.etree.ElementTree as ET


def read(data, offset, kind='i'):
    return struct.unpack_from('<'+kind, data, offset)[0]


def write(data, offset, value, kind='I'):
    if kind in ('I','H','B'):
        value &= (1 << (8*struct.calcsize(kind)))-1
    struct.pack_into('<'+kind, data, offset, value)


def f32(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


@dataclass(frozen=True)
class RewardTables:
    level_counts: tuple
    fighter_order: tuple
    chain_flags: tuple
    progress_sequences: tuple
    venue_sequence_bases: tuple
    category_links: tuple
    roster_stats: tuple = ()


def chain_flags(data):
    root = ET.fromstring(data)
    if root.tag != 'NAMELIST' or len(root) != 68:
        raise ValueError('requires 68 fighter-name rows')
    return tuple(bool(row.findtext('CHAIN')) for row in root)


def style_bonuses(styles):
    result = [0]*7
    # At each multiplicity, the original switch deliberately falls through.
    rows = ((0,(1,4),(3,2)), (1,(0,2),(3,4)),
            (3,(1,4),(0,5)), (5,(4,0),(4,2)), (2,(1,4),(0,3,5)))
    for style,(primary,second,third) in enumerate(rows):
        count = styles.count(style)
        if count >= 1:
            result[primary] += 20
            if style == 3:
                result[4] += 20
        if count >= 2:
            result[primary] += 20
            for index in second: result[index] += 20
        if count >= 3:
            result[primary] += 40
            for index in third: result[index] += 20
    return result


def crew_ids(profile):
    values=[]
    for value in profile[0x1535:0x1544]:
        if value==255:break
        values.append(value)
    return values


def restore_health(profile, complete=False, roster_stats=()):
    crew=crew_ids(profile)
    if any(identifier>=len(roster_stats) for identifier in crew):
        raise ValueError('crew recovery requires qualified roster statistics')
    for index,identifier in enumerate([None]+crew):
        if identifier is None:
            styles=list(struct.unpack_from('<3i',profile,0x54))
            strength,endurance=read(profile,0x6c),read(profile,0x70)
        else:
            stats=roster_stats[identifier];styles=list(stats[:3])
            # 48d88's switch table reorders fields: selectors 4/5 use
            # output +0x18/+0x1c, not the fourth/fifth sequential stat.
            strength,endurance=stats[6]*10,stats[7]*10
        _restore_one(profile,index,styles,strength,endurance,complete)


def _restore_one(profile,index,styles,strength,endurance,complete):
    base=index*28
    if complete:
        profile[base+0x8c:base+0x90] = profile[base+0x90:base+0x94]
        for limb in range(5): write(profile,base+0x94+4*limb,50.0,'f')
        return
    bonus = style_bonuses(styles)
    endurance = f32(f32(endurance+bonus[4])/10)
    capacity = read(profile,base+0x90,'f')
    amount = f32(capacity*f32(.3))
    multiplier = 1.5 if endurance >= 10 else .5 if endurance == 0 else f32(f32(endurance*f32(.1))+.5)
    current = f32(read(profile,base+0x8c,'f')+f32(amount*multiplier))
    write(profile,base+0x8c,min(current,capacity),'f')
    strength = f32(f32(strength+bonus[3])/10)
    multiplier = 2.5 if strength >= 20 else .5 if strength == 0 else f32(f32(strength*f32(.1))+.5)
    amount = f32(multiplier*30)
    for limb in range(5):
        at=base+0x94+4*limb
        write(profile,at,min(f32(read(profile,at,'f')+amount),50.0),'f')


def reset_story(state):
    for index in range(15): write(state,4+index*4,-1)
    for index in range(105): write(state,0x40+index*4,-1)
    for at in (0x1e4,0x1f4,0x1fc,0x214,0x2d0,0x2d4,0x2d8,0x2dc,0x2e0,
               0x2f8,0x300,0x308,0x30c,0x310,0x314,0x318,0x204,0x208,0x20c):
        write(state,at,0)
    for at in (0x1ec,0x31c,0x320): write(state,at,-1)
    for at in (0x1e8,0x1f8,0x200,0x202,0x218,0x2f6): write(state,at,0,'B')
    for at in (0x210,0x211,0x2fc,0x2fd): write(state,at,-1,'B')
    write(state,0x219,1,'B')
    for slot in range(3):
        at=0x21c+slot*60
        for off in (0,0x20,0x34,0x38): write(state,at+off,0)
        for off in (4,0x14,0x1c,0x24,0x28,0x30): write(state,at+off,1)
        for off in (8,0xc): write(state,at+off,-1,'B')
        for off in (0xd,0x11,0x18,0x19): write(state,at+off,0,'B')
        write(state,at+0x10,1,'B');write(state,at+0xa,-1,'H')
        for off in (0xe,0x2c,0x2e): write(state,at+off,0,'H')
    for at in range(0x2e4,0x2f0): write(state,at,-1,'B')
    for at in (0x2f0,0x2f2,0x2f4,0x304,0x306): write(state,at,0,'H')


def apply_rewards(state_input, profile_input, unlock_input, frontend_input,
                  result_flags, tables):
    state,profile,unlocks,frontend = map(bytearray,(state_input,profile_input,unlock_input,frontend_input))
    if len(state)!=4096 or len(profile)!=8192 or len(unlocks)!=4096 or len(frontend)!=4096:
        raise ValueError('requires complete guarded pages')
    if any(identifier>=len(tables.roster_stats) for identifier in crew_ids(profile)) or any(read(profile,at,'h')!=-1 for at in (0x408,0x42c,0x454,0x478,0x4a0)):
        raise ValueError('requires qualified crew (or empty crew) and unequipped profile')
    stages=read(state,0x219,'b')
    if not 0 <= stages <= 3: raise ValueError('invalid stage count')
    has_fight=any(read(state,0x21c+index*60)==1 for index in range(stages))
    won=bool(result_flags&1)
    if read(state,0x2f8)==1 and profile[0x92a]<15: profile[0x92a]+=1
    if read(state,0x308)==1: restore_health(profile,roster_stats=tables.roster_stats)
    if read(state,0x30c)==1: restore_health(profile,complete=True,roster_stats=tables.roster_stats)

    def mark_events(result=None):
        for index,at in enumerate((0,0x31c,0x320)):
            identifier=read(state,at)
            if index and identifier==-1: continue
            # Four installed sequences use 1390..1393 despite only 1270 SE
            # files. Original setters are unchecked byte stores; these alias
            # result/notification fields. Preserve that observed behavior,
            # while keeping both stores inside the supplied profile page.
            if identifier<0 or 0xe21+identifier>=len(profile):
                raise ValueError('completion write outside profile')
            profile[0x92b+identifier]=1
            if result is not None: profile[0xe21+identifier]=result

    def unlock(category,identifier):
        offsets=(4,0xa,0x4e,0x6b,0x8b)
        profile_at=offsets[category]+identifier
        if not 0<=profile_at<0xc8: raise ValueError('unlock outside object')
        unlocks[profile_at]=1
        if category==2 and 3<=identifier<15:
            linked=tables.category_links[identifier-3]
            if linked is not None: unlock(0,linked)

    if has_fight:
        value=read(state,0x2fc if won else 0x2fd,'b')
        if value!=-1: write(profile,0x24,value,'B')
        identifier=read(state,0x304 if won else 0x306,'h')
        if identifier!=-1:
            if not 0<=identifier<171: raise ValueError('invalid profile flag id')
            if not profile[0x1317+identifier]:
                profile[0x1317+identifier]=1
                for index in range(171):
                    at=0x13c2+2*index
                    if read(profile,at,'h')==-1:
                        write(profile,at,identifier,'H');break
        if read(state,0x310 if won else 0x314)==1: mark_events(int(won))
        if read(state,0x2d0)==1:
            if won:
                amount=read(state,0x2d4)
                difficulty=frontend[0x80]
                if difficulty in (0,2): amount=int(f32(f32(amount)*f32(.8 if difficulty==0 else 1.2)))
                write(profile,0x1c,min((read(profile,0x1c,'I')+amount)&0xffffffff,9999999))
                amount=read(state,0x2d8)
                write(profile,0x18,min((read(profile,0x18,'I')+amount)&0xffffffff,99999999))
                write(profile,0x28,amount)
                for index in range(3):
                    for at,category in ((0x2e4,1),(0x2e7,2),(0x2ed,3)):
                        identifier=read(state,at+index,'b')
                        if identifier!=-1: unlock(category,identifier)
                    identifier=read(state,0x2ea+index,'b')
                    if identifier!=-1 and not profile[0x1544+identifier]: profile[0x1544+identifier]=1
            else:
                # Original subtraction wraps; the redundant ==0 store is not a clamp.
                write(profile,0x18,read(profile,0x18,'I')-read(state,0x2dc))
                write(profile,0x28,0)
                # 132b98 copies the inventory in/out; all five empty slots bypass rendering.
        event_kind=read(state,0x218,'b')
        venue=read(state,0x22c,'b')
        if won and event_kind:
            write(profile,0x1518+venue,1,'B')
            if venue==12: profile[0x1525]=1
            sequence=read(state,0x226,'h')
            if sequence>=69:
                index=next((sequence-base for base in tables.venue_sequence_bases if sequence-base<5),0)
                for slot in range(8):
                    at=0x15af+index*8+slot
                    if not 0<=at<len(profile): raise ValueError('venue history outside profile')
                    if read(profile,at,'b')==-1:
                        write(profile,at,read(state,0x228,'b'),'B');break
        elif not won and event_kind==2: write(profile,0x1518+venue,0,'B')
    elif read(state,0x318)==1: mark_events()

    if profile[0x46]==1:
        profile[0xe]=min(100,max(0,int(max(f32(read(profile,0x14,'H')*1.25),f32(profile[0x44]*.5)))))
    else:
        delta=0
        if read(state,0x218,'b')==1:
            if won: delta=3
        elif read(state,0)==profile[0xd]+0x3e4: delta=2
        elif read(state,0) in (profile[0xd]+value for value in tables.progress_sequences): delta=3
        if delta: profile[0xe]=min(100,(profile[0xe]+delta)&255)
    level=profile[0x92a]
    if not 1<=level<=15: raise ValueError('level table requires 1..15')
    count=sum(row[level-1] for row in tables.level_counts)
    count+=sum(tables.chain_flags[identifier] and unlocks[0xa+identifier]==1 for identifier in tables.fighter_order)
    count+=sum(value!=0 for value in profile[0x1544:0x1596])
    write(profile,0x20,count)
    reset_story(state)
    write(frontend,4,8)
    return bytes(state),bytes(profile),bytes(unlocks),bytes(frontend)
