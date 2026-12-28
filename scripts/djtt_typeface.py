"""Source bitmap typefaces, bounded FM1 metrics and inert native font bundle.

No font bytes live in source. The bundle is rebuilt from the owner's dump and
bound to each displayed card. It contains pixels/spacing only, never commands.
"""
from pathlib import Path
import math
import struct
from djtt_assets import inflate,pak_entries
from djtt_frontend_assets import dictionary,require
from djtt_story_campaign import digest,json_bytes

MAGIC=b'DJTBMF1\0'
WIDTH,HEIGHT=512,256
SCHEMA='djtt-source-typeface-1'


def metrics(blob,textures):
    require(isinstance(blob,bytes)and 48<=len(blob)<=256*1024,'source font extent differs')
    kind,declared,version,stream,outline=struct.unpack_from('<5I',blob)
    require(kind==0x199 and version==0x1c020065 and stream==0x1000001 and outline==0,'source font stream kind/version differs')
    height,baseline,gap=struct.unpack_from('<3f',blob,20)
    flags,wide_start,count,wide_count=struct.unpack_from('<4I',blob,32)
    require(flags==2 and 1<=height<=128 and math.isfinite(baseline)and 0<=baseline<=4 and math.isfinite(gap)and abs(gap)<=4,'source bitmap font scale/flags differ')
    require(1<=count<=512 and wide_start<=65535 and wide_count<=65536-wide_start,'source font mapping bounds differ')
    start=48+2*wide_count+256;end=start+21*count
    require(end+4<=len(blob),'source font glyphs truncated')
    pages=struct.unpack_from('<I',blob,end)[0]
    require(pages==1 and end+4+32*pages==len(blob),'source font texture page count/extent differs')
    raw_name=blob[end+4:end+36];require(b'\0'in raw_name,'source font texture name unterminated')
    try:name=raw_name.split(b'\0')[0].decode('ascii')
    except UnicodeDecodeError as error:raise ValueError('source font texture name is not ASCII')from error
    require(name in textures,'source font texture missing')
    texture=textures[name];glyphs=[]
    for i in range(count):
        u0,v0,u1,v1,advance,page=struct.unpack_from('<5fB',blob,start+21*i)
        require(all(math.isfinite(v)for v in(u0,v0,u1,v1,advance))and 0<=u0<u1<=1 and 0<=v0<v1<=1 and 0<advance<=4 and page==0,'source font glyph rectangle/advance differs')
        glyphs.append(dict(uv=[u0,v0,u1,v1],advance=advance))
    indices=struct.unpack_from('<'+str(wide_count+128)+'H',blob,48)
    require(all(i==65535 or i<count for i in indices),'source font glyph index outside table')
    # Rt2dFontStreamRead reads the optional wide map then all128 ASCII slots.
    # The source header's declared stream size is advisory: the actual reader
    # consumes21 bytes/glyph (four UV floats, advance float, page byte).
    return dict(source_sha256=digest(blob),source_bytes=len(blob),declared_payload_bytes=declared,
        height=height,baseline=baseline,gap=gap,wide_start=wide_start,wide_count=wide_count,
        wide=list(indices[:wide_count]),ascii=list(indices[wide_count:]),glyphs=glyphs,texture=name,
        texture_sha256=texture['rgba_sha256'])


def bundle(faces,textures):
    from PIL import Image
    require(len(faces)==2,'native typeface bundle requires two source faces')
    atlas=Image.new('RGBA',(WIDTH,HEIGHT),(0,0,0,0));raw=bytearray(struct.pack('<8s4I',MAGIC,1,WIDTH,HEIGHT,2))
    for face_index,face in enumerate(faces):
        texture=textures[face['texture']];w,h=texture['width'],texture['height'];x=256*face_index
        require(w==256 and 1<=h<=256,'native typeface texture extent differs')
        atlas.alpha_composite(Image.frombytes('RGBA',(w,h),texture['pixels']),(x,0))
        raw+=struct.pack('<f',face['height'])
        for index in face['ascii']:
            if index==65535:raw+=struct.pack('<5f',0,0,0,0,-1);continue
            glyph=face['glyphs'][index];u0,v0,u1,v1=glyph['uv']
            advance=glyph['advance']+face['gap'];require(0<advance<=4,'native typeface advance/gap outside bounds')
            raw+=struct.pack('<5f',(x+u0*w)/WIDTH,v0*h/HEIGHT,(x+u1*w)/WIDTH,v1*h/HEIGHT,advance)
    raw+=atlas.tobytes();return bytes(raw)


class Typeface:
    def __init__(self,assets):
        packed=(Path(assets)/'common/commondata.gz').read_bytes();container=inflate(packed)
        members={}
        for name,offset,size in pak_entries(container):
            if name in('font.txd','system.fm1','djs1.fm1'):
                require(name not in members,'source font member duplicated');members[name]=container[offset:offset+size]
        require(set(members)=={'font.txd','system.fm1','djs1.fm1'},'source font members missing')
        source,textures=dictionary(members['font.txd']);self.faces=[metrics(members[n+'.fm1'],textures)for n in('system','djs1')]
        self.data=bundle(self.faces,textures);self.sha256=digest(self.data)
        self.record=dict(schema=SCHEMA,archive_sha256=digest(packed),dictionary=source,
            faces=[{k:v for k,v in f.items()if k not in('glyphs','ascii','wide')}for f in self.faces],
            bundle_sha256=self.sha256,bundle_bytes=len(self.data),qualification='Original bitmap pixels and FM1 spacing; reconstructed screen layout.')

    def bind(self,value):
        p=value.get('presentation')
        if p is None:return value
        return {**value,'presentation':{**p,'typeface_sha256':self.sha256}}

    def image(self,value):
        p=value.get('presentation')
        if p is None or not p.get('typeface_sha256'):return None
        require(p['typeface_sha256']==self.sha256,'source typeface binding differs');return self.data


def card_header(value):
    p=value.get('presentation')or{};sha=p.get('typeface_sha256')
    if sha is None:return ''
    require(len(sha)==64 and all(c in'0123456789abcdef'for c in sha),'typeface card hash differs')
    return f'TYPEFACE {sha}\n'
