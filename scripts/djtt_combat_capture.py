"""Read complete private DCX1/DCX2 traces without guessing missing boundaries."""
from dataclasses import dataclass
import hashlib
import struct
ACTOR_BYTES=0x12e8
PAYLOAD=ACTOR_BYTES+0x60+1216
RECORD_BYTES=64+PAYLOAD
PAIR_PAYLOAD=PAYLOAD+ACTOR_BYTES

@dataclass(frozen=True)
class Observation:
    header: tuple
    payload: memoryview
    @property
    def kind(self):return self.header[2]
    @property
    def phase(self):return self.header[3]
    @property
    def serial(self):return self.header[4]
    @property
    def actor(self):return bytes(self.payload[:ACTOR_BYTES])
    @property
    def descriptor(self):return bytes(self.payload[ACTOR_BYTES:ACTOR_BYTES+0x60])
    @property
    def counters(self):return bytes(self.payload[ACTOR_BYTES+0x60:PAYLOAD])
    @property
    def other_actor(self):
        """Fixed native participant1; absent in historical DCX1 captures."""
        return bytes(self.payload[PAYLOAD:]) if self.header[1]>=2 else None

def read_combat(data):
    if len(data)<64:raise ValueError('incomplete combat trace header')
    first=struct.unpack_from('<16I',data)
    signature=(first[0],first[1],first[12])
    if signature not in ((0x31584344,1,PAYLOAD),(0x32584344,2,PAIR_PAYLOAD),(0x33584344,3,PAIR_PAYLOAD)):
        raise ValueError('unsupported combat trace format')
    payload=first[12];stride=64+payload;paired=first[1]>=2
    kinds=(0,1,2,3,4,5,6,7,9) if first[1]==3 else (0,1,2,3,4,5,6,9)
    if not 2*stride<=len(data)<=65536*stride or len(data)%stride:
        raise ValueError('incomplete or oversized combat trace')
    records=[];view=memoryview(data)
    for at in range(0,len(data),stride):
        h=struct.unpack_from('<16I',data,at)
        if (h[0],h[1],h[12])!=signature or h[2] not in kinds or h[3] not in (0,1) or h[6]!=0x3b92e0:
            raise ValueError('unsupported combat trace record')
        row=Observation(h,view[at+64:at+stride])
        if h[2]==7 and not h[3] and not 0<h[13]<0x7f800000:
            raise ValueError('meter trace requires finite positive input bits')
        if paired and (struct.unpack_from('<I',row.other_actor,0x28)[0]!=1 or h[7] not in (0,0x3ba5c8)):
            raise ValueError('paired trace participant or target identity differs')
        if paired and not h[3] and h[7] and (struct.unpack_from('<I',row.other_actor,0x30)[0]!=h[14] or
                struct.unpack_from('<H',row.other_actor,0x932)[0]!=h[15]):
            raise ValueError('paired target boundary metadata differs')
        records.append(row)
    if records[0].kind!=0 or records[0].serial!=1 or records[-1].kind!=9 or records[-1].header[13]!=len(records)-1:
        raise ValueError('combat trace lacks complete start/end evidence')
    start,end=records[0].header,records[-1].header
    coverage=(0x1fe,) if first[1]==3 else (0xfe,) if paired else (0,0x3e,0x7e)
    if (start[3]!=0 or start[5] or any(start[7:12]) or start[13] not in coverage or any(start[14:]) or
            end[3]!=1 or end[5] or any(end[7:12]) or end[15]):
        raise ValueError('unsupported combat trace boundary metadata')
    records.sort(key=lambda row:row.serial)
    if len({r.serial for r in records})!=len(records) or records[-1].kind!=9:
        raise ValueError('duplicate or reordered trace boundary')
    if records[-1].serial!=len(records)+records[-1].header[14]:raise ValueError('unexplained trace sequence gaps')
    stack=[];pairs=[]
    for r in records[1:-1]:
        if r.kind not in kinds[1:-1]:raise ValueError('unexpected trace start/end')
        if not r.phase:
            if r.header[5]!=(stack[-1].serial if stack else 0):raise ValueError('broken original call nesting')
            stack.append(r)
        else:
            if not stack or r.header[5]!=stack[-1].serial or r.kind!=stack[-1].kind:
                raise ValueError('unpaired original combat return')
            before=stack.pop()
            if r.header[6:13]!=before.header[6:13] or r.header[14:]!=before.header[14:]:
                raise ValueError('combat return identity differs')
            if r.kind in (1,2,4) and r.descriptor!=before.descriptor:
                raise ValueError('original score/history mutated its descriptor')
            pairs.append((before,r))
    if stack:raise ValueError('original combat call did not return')
    return dict(sha256=hashlib.sha256(data).hexdigest(),records=records,pairs=pairs,
                initial=records[0],final=records[-1],unchanged_setters=records[-1].header[14],
                version=first[1],record_bytes=stride)
