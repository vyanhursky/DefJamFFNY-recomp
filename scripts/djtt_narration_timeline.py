"""Bounded physical-cursor ANM reading for qualified paired narration resources.

Reconstructed from original readers1826bc/1932e0/17fa14. Declared chunk ends
are evidence, not seek positions: these archives serialize beyond some ends.
This is a static parser. Runtime interpolation/end-event behavior is separate.
"""
import math
import re
import struct

VERSION=0x1c02002d
# Physical cursors measured independently against the source reader. Resource1
# uses64 textures; resource5 adds two statically qualified black strokes.
EXPECTED={
    1:(30197,30313,30893,71457,(152501,152697,152893,153089),153285),
    2:(5569,5673,6061,12305,(25233,),25429),
    3:(7541,7645,8033,18405,(38753,),38949),
    4:(7173,7277,7665,17557,(37065,),37261),
    5:(7825,7929,8317,18209,(37561,),37757),
    6:(6673,6777,7165,16897,(36009,),36205),
    7:(7173,7277,7665,17013,(35529,),35725),
    8:(4937,5041,5429,10889,(22093,),22289),
    9:(5805,5909,6297,15245,(32749,),32945),
    10:(6305,6409,6797,16289,(34901,),35097),
    11:(8429,8537,8989,19953,(42445,42641),42837),
    12:(7173,7277,7665,19925,(43217,),43413),
}


def require(condition,message):
    if not condition:raise ValueError(message)


class Reader:
    def __init__(self,data):
        require(isinstance(data,bytes) and 32<=len(data)<=4*1024*1024,'ANM member size/type differs')
        self.data,self.at=data,0

    def take(self,size):
        require(type(size) is int and 0<=size<=len(self.data)-self.at,f'ANM truncated at {self.at:#x}')
        start=self.at;self.at+=size;return self.data[start:self.at]

    def fields(self,fmt):
        return struct.unpack('<'+fmt,self.take(struct.calcsize('<'+fmt)))

    def u32(self):return self.fields('I')[0]

    def chunk(self,kind):
        start=self.at;actual,size,version=self.fields('III')
        require((actual,version)==(kind,VERSION),f'ANM unexpected typed header at {start:#x}')
        require(size<=len(self.data)-self.at,f'ANM declared extent outside member at {start:#x}')
        return self.at+size

    def count(self,limit=1024):
        value=self.u32();require(value<=limit,f'ANM count exceeds bound at {self.at-4:#x}');return value

    def matrix(self):
        end=self.chunk(0xd);nested=self.chunk(1)
        require(end==nested==self.at+52,'ANM matrix extent differs')
        values=self.fields('12fI');require(all(math.isfinite(v) for v in values),'nonfinite ANM matrix')
        return values

    def texture(self):
        end=self.chunk(6);settings=self.chunk(1);self.take(settings-self.at)
        named=self.chunk(2);name_at=self.at;raw=self.take(named-self.at)
        require(b'\0' in raw,'unterminated ANM texture name')
        try:name=raw.split(b'\0',1)[0].decode('ascii')
        except UnicodeDecodeError as e:raise ValueError('ANM texture name is not ASCII') from e
        require(re.fullmatch(r'FE_NRTON_[0-9]{3}_[0-9]{3}',name) is not None,'unsupported ANM texture name')
        masked=self.chunk(2);self.take(masked-self.at);extension=self.chunk(3);self.take(extension-self.at)
        require(self.at==end,'ANM texture physical extent differs')
        return dict(offset=name_at,name=name)

    def geometry(self):
        require(self.u32()==1,'ANM geometry version differs');parts=[]
        for _ in range(self.count(128)):
            require(self.u32()==4,'ANM geometry flags differ');word=self.u32()
            end=self.chunk(0x1a1);version,count,flags,distance=self.fields('IIIf')
            require(version==1 and count<=1024 and flags in (2,3),'unsupported ANM path')
            vertices=[self.fields('I5f')for _ in range(count)]
            require(all(math.isfinite(x)for v in vertices for x in v),'nonfinite ANM path')
            require(self.at+12==end,'ANM path physical extent differs')
            end=self.chunk(0x1a2);material=self.fields('I24fIfI')
            require(material[0]==1 and material[-1] in (0,1),'unsupported ANM material')
            require(all(math.isfinite(v)for v in material),'nonfinite ANM material')
            texture=self.texture() if material[-1] else None
            require(self.at+(0 if texture else 12)==end,'ANM material physical extent differs')
            parts.append(dict(word=word,flags=flags,distance=distance,vertices=vertices,material=material,texture=texture))
        return parts

    def node(self,geometries,depth=0):
        require(depth<20,'ANM scene nesting exceeds bound');start=self.at
        version,kind,depth_value,*colors=self.fields('III8f')
        require(version==1 and kind in (1,2),'unsupported ANM node type')
        require(all(math.isfinite(v)for v in colors),'nonfinite ANM node color')
        node=dict(offset=start,kind=kind,depth=depth_value,multiplier=colors[:4],additive=colors[4:],matrix=self.matrix())
        if kind==1:
            count=self.count()
            if depth==0:geometries.extend(self.geometry()for _ in range(self.count(128)))
            node['children']=[self.node(geometries,depth+1)for _ in range(count)]
        else:
            index=self.u32();require(index<len(geometries),'ANM geometry index outside table');node['geometry']=index
        return node

    def key(self):
        timestamp=self.fields('f')[0];offset=self.at;end=self.chunk(0x1b0)
        version,auxiliary,count=self.fields('III')
        require(math.isfinite(timestamp) and timestamp>=0 and version==1 and count<=1024,f'unsupported ANM key prefix at {offset:#x}: time={timestamp}, version={version}, auxiliary={auxiliary}, count={count}')
        updates=[]
        for _ in range(count):
            flags,target=self.fields('Ii');require(flags<32 and 0<=target<1024,'unsupported ANM key flags/target')
            values={}
            if flags&1:values['matrix']=self.matrix()
            if flags&2:values['additive']=self.fields('4f')
            if flags&4:values['multiplier']=self.fields('4f')
            if flags&8:values['visibility_depth']=self.fields('ii')
            if flags&16:values['reference']=self.fields('iifi')
            require(all(math.isfinite(v)for vs in values.values()for v in vs),'nonfinite ANM key value')
            updates.append(dict(target=target,flags=flags,values=values))
        return dict(offset=offset,time=timestamp,auxiliary_word=auxiliary,updates=updates,declared_end=end,physical_end=self.at)

    def track(self):
        start=self.at;commands=[]
        for _ in range(self.count(4096)):
            a,b,count=self.fields('iiI');require(count<500,'ANM command argument count exceeds bound')
            commands.append(dict(first=a,second=b,args=self.fields('i'*count),event_list=self.fields('i')[0]))
        anchor=self.fields('ii');end=self.chunk(0x1a9);keys=[self.key()for _ in range(self.count(4096))]
        require(all(a['time']<=b['time']for a,b in zip(keys,keys[1:])),'ANM keys are not chronological')
        return dict(offset=start,commands=commands,anchor=anchor,keys=keys,declared_end=end,physical_end=self.at)


def parse(data,notification):
    require(type(notification) is int and notification in EXPECTED,'timeline reader is outside the qualified resource set')
    scene_at,messages_at,tracks_at,first_key,secondary_tracks,eof=EXPECTED[notification]
    r=Reader(data);outer=r.chunk(0x1b1);word,*rect=r.fields('I4f')
    require(word==0 and rect==[0.,0.,480.,272.],'ANM viewport differs')
    labels=[]
    for _ in range(r.count(16)):
        size=r.fields('i')[0];require(0<=size<=1024,'ANM metadata string exceeds bound')
        labels.append(dict(payload_hex=r.take(size).hex(),words=r.fields('II')))
    size=r.fields('i')[0];require(r.at==69 and size>0,'ANM scene prefix differs')
    scene_end=r.chunk(0x1a5);require(scene_end-r.at==size,'ANM scene length word differs')
    geometries=[];root=r.node(geometries);require(r.at==scene_at,'ANM geometry cursor differs')
    require(r.fields('III')==(0,4,32),'unsupported ANM third section')
    indexes=[r.u32()for _ in range(r.count())];require(r.at==messages_at,'ANM event-index cursor differs')
    messages=[r.fields('4i')for _ in range(r.count())];require(r.at==tracks_at,'ANM message cursor differs')
    count=r.count();require(count==1+len(secondary_tracks),'ANM track count differs');tracks=[r.track()for _ in range(count)]
    require(tracks[0]['keys'][0]['offset']==first_key and tuple(t['offset']for t in tracks[1:])==secondary_tracks,'ANM key/track cursor differs')
    require(r.at==eof==len(data),'ANM did not consume exact member EOF')
    expected_anchors=([(-1,-1),(0,0),(0,14),(0,25),(0,36)]if notification==1 else
        [(-1,-1),(0,0)]+([(0,8)]if notification==11 else []))
    require([t['anchor']for t in tracks]==expected_anchors,'ANM track anchors differ')
    return dict(notification=notification,viewport=rect,outer_declared_end=outer,scene_declared_end=scene_end,
        geometry_end=scene_at,messages_at=messages_at,tracks_at=tracks_at,member_bytes=len(data),
        labels=labels,geometries=geometries,root=root,event_indexes=indexes,messages=messages,tracks=tracks,
        scope='Static physical-cursor parse. Per-track runtime interpolation flag and terminal draw/event ordering are not measured.')


def read_archive(path,notification):
    from djtt_assets import inflate,pak_entries
    container=inflate(path.read_bytes());wanted=f'FE_NRTON_{notification:03d}.anm'
    members=[container[at:at+size]for name,at,size in pak_entries(container)if name==wanted]
    require(len(members)==1,'ANM paired archive member differs');return parse(members[0],notification)
