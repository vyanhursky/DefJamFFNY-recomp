"""Typed DJTT opponent-pool reader and bounded stage resolution.

The raw SE opponent byte is a destination, not an authored fighter identity.
Pools come from the player's FE_COMMON archive. Preserve original RNG ordering
and its unusual prior-stage/history rules; do not silently improve them here.
"""
import struct
import xml.etree.ElementTree as ET

POOL_COUNT, POOL_BYTES, POOL_CAPACITY = 150, 52, 12


def opponent_tables(data):
    root=ET.fromstring(data)
    if root.tag!='OPPONENT':raise ValueError('expected OPPONENT root')
    result=[None]*POOL_COUNT
    for row in root:
        if row.tag!='TABLE':raise ValueError('unknown opponent table element')
        identifier=int(row.findtext('TABLE_ID'))
        count=int(row.findtext('COUNT'))
        members=tuple(int(value.text) for value in row.findall('ID'))
        if not 0<=identifier<POOL_COUNT or result[identifier] is not None:
            raise ValueError('duplicate/out-of-range opponent table')
        if not 1<=count<=POOL_CAPACITY or len(members)!=count or any(not 0<=v<68 for v in members):
            raise ValueError('invalid opponent count or roster ID')
        result[identifier]=members
    return tuple(result)


def resolve_opponents(state,profile,pools,random,bases,max_draws=10000):
    """Model 1333c8..13359c, ending before resource release/UI dispatch.

    Inputs are copied; the supplied RNG advances exactly as the original loop.
    A draw bound reports a stalled selection instead of hanging the host tool.
    This is not the game's seed policy or its asynchronous loading state machine.
    """
    if len(state)!=4096 or len(profile)!=8192 or len(pools)!=POOL_COUNT or len(bases)!=4:
        raise ValueError('opponent boundary shape mismatch')
    count=struct.unpack_from('<b',state,0x219)[0]
    if not 1<=count<=3 or max_draws<1:raise ValueError('invalid stage/draw count')
    out=bytearray(state);initial=random.draws
    mode=struct.unpack_from('<b',state,0x218)[0]
    for stage in range(count):
        at=0x21c+60*stage;pool_id=struct.unpack_from('<h',out,at+10)[0]
        if pool_id==-1:continue
        if not 0<=pool_id<POOL_COUNT or not pools[pool_id]:raise ValueError('missing opponent pool')
        members=pools[pool_id]
        if len(members)==1:
            out[at+12]=members[0];continue
        excluded=()
        if mode:
            index=0
            for base in bases:
                difference=pool_id-base
                if difference<5:
                    index=difference;break
            start=0x15af+index*8
            if not 0<=start<=len(profile)-8:raise ValueError('history read outside profile')
            excluded=struct.unpack_from('<8b',profile,start)
        while True:
            if random.draws-initial>=max_draws:raise ValueError('opponent selection stalled at draw bound')
            selected=members[random.next()%len(members)]
            if mode:
                accepted=selected not in excluded
            else:
                # Original accepts after the first differing earlier opponent.
                # At stage2 this is weaker than requiring all earlier IDs differ.
                accepted=stage==0 or any(selected!=struct.unpack_from('<b',out,0x228+60*i)[0]
                                         for i in range(stage))
            if accepted:
                out[at+12]=selected;break
    return bytes(out)
