"""Bounded PSP frontend texture decoding; generated pixels remain private.

Decode the first declared RenderWare dictionary and fingerprint any unconsumed
trailing bytes. No trailing resource is silently promoted into the dictionary.
The selected PSP8/PSP4 palette layouts are separate from narration qualification.
"""
import hashlib
import re
import struct
from djtt_narration_assets import rw_chunks,VERSION


def require(value,message):
    if not value:raise ValueError(message)


def dictionary(blob, *, allow_opaque_pal4=False):
    # Venue TXDs add opaque four-bit rasters with the same block layout.
    # Keep existing frontend admission narrow by default.
    require(isinstance(blob,bytes) and 28<=len(blob)<=16*1024*1024,'frontend dictionary extent differs')
    kind,size,version=struct.unpack_from('<3I',blob)
    end=12+size
    require(kind==22 and version==VERSION and 28<=end<=len(blob),'frontend dictionary header differs')
    children=list(rw_chunks(blob[12:end]))
    require(children and children[0][0]==1 and len(children[0][1])==4,'frontend dictionary count missing')
    count,device=struct.unpack('<HH',children[0][1]);require(1<=count<=128 and device==9,'frontend dictionary count/device differs')
    formats = (0x2500, 0x2600, 0x4500, 0x4600) if allow_opaque_pal4 else (0x2500, 0x2600, 0x4500)
    textures={}
    for kind,body in children[1:]:
        if kind==3:continue
        require(kind==21,'unexpected frontend dictionary child')
        parts=list(rw_chunks(body));require(parts and parts[0][0]==1 and all(k==3 for k,_ in parts[1:]),'frontend native child differs')
        raw=parts[0][1];require(len(raw)>=172,'frontend raster header truncated')
        fmt,width,height=struct.unpack_from('<IHH',raw)
        require(fmt in formats,'PSP palette format outside selected subset')
        depth=4 if fmt in (0x4500, 0x4600) else 8
        require(raw[8:12]==bytes((depth,1,4,8)) and 8<=width<=1024 and 8<=height<=1024 and
                width&(width-1)==0 and height&(height-1)==0,'frontend raster dimensions/depth differ')
        name_bytes=raw[108:140];require(b'\0' in name_bytes,'frontend texture name unterminated')
        try:name=name_bytes.split(b'\0')[0].decode('ascii')
        except UnicodeDecodeError as e:raise ValueError('frontend texture name is not ASCII')from e
        require(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_-]{0,31}',name) is not None and name not in textures,'unsafe or duplicate frontend texture name')
        colors=16 if depth==4 else 256;stride=max(16,(width*depth+7)//8);offset=172+colors*4
        require(len(raw)==offset+stride*height,'frontend raster physical size differs')
        palette=raw[172:offset];pixels=raw[offset:]
        require(fmt not in (0x2600, 0x4600) or all(a==255 for a in palette[3::4]),'RGB PSP palette has unexpected alpha')
        rgba=bytearray(width*height*4)
        for y in range(height):
            for x in range(width):
                column=x//2 if depth==4 else x
                index=pixels[(y//8)*stride*8+(column//16)*128+(y%8)*16+column%16]
                if depth==4:index=(index>>(4*(x&1)))&15
                rgba[4*(y*width+x):4*(y*width+x+1)]=palette[4*index:4*index+4]
        rgba=bytes(rgba)
        textures[name]=dict(name=name,width=width,height=height,depth=depth,format=fmt,stride=stride,
            native_sha256=hashlib.sha256(raw).hexdigest(),rgba_sha256=hashlib.sha256(rgba).hexdigest(),pixels=rgba)
    require(len(textures)==count,'frontend texture count differs')
    source=dict(source_sha256=hashlib.sha256(blob).hexdigest(),source_bytes=len(blob),dictionary_end=end,
        trailing_bytes=len(blob)-end,trailing_sha256=hashlib.sha256(blob[end:]).hexdigest(),count=count)
    return source,textures


PI_VERSION=0x1c02002d


def frontend_members(blob):
    """PACK directory, deliberately separate from the PSP PAKN reader."""
    from pathlib import PurePosixPath
    require(isinstance(blob,bytes)and 12<=len(blob)<=128*1024*1024 and blob[:4]==b'PACK','frontend PACK header differs')
    count,table=struct.unpack_from('<2I',blob,4);base=12+table
    require(1<=count<=4096 and table==count*64 and base<=len(blob),'frontend PACK directory differs')
    result={};extents=[]
    for i in range(count):
        raw=blob[12+64*i:76+64*i];name=raw[:56]
        require(b'\0'in name,'frontend PACK name unterminated')
        try:name=name.split(b'\0')[0].decode('ascii').removeprefix('./')
        except UnicodeDecodeError as e:raise ValueError('frontend PACK name is not ASCII')from e
        require(name and '\\'not in name and not PurePosixPath(name).is_absolute()and '..'not in PurePosixPath(name).parts,'unsafe frontend PACK name')
        offset,size=struct.unpack_from('<2I',raw,56);offset+=base
        require(size>0 and offset+size<=len(blob),'frontend PACK member outside archive')
        extents.append((offset,offset+size));result.setdefault(name,[]).append((offset,size))
    extents.sort();require(all(a[1]<=b[0]for a,b in zip(extents,extents[1:])),'frontend PACK member extents overlap')
    return result


def pi_dictionary(blob):
    """Selected single-mip, indexed8/RGBA32 PiTexture dictionary (linear rows)."""
    require(isinstance(blob,bytes)and 20<=len(blob)<=16*1024*1024,'PiTexture extent differs')
    def chunk(at,kind,limit):
        require(at+12<=limit,'PiTexture chunk header truncated')
        k,size,version=struct.unpack_from('<3I',blob,at);end=at+12+size
        require(k==kind and version==PI_VERSION and end<=limit,'PiTexture chunk kind/version/extent differs')
        return at+12,end
    start,end=chunk(0,0x23,len(blob));require(end==len(blob)and start+4<=end,'PiTexture dictionary extent differs')
    count,device=struct.unpack_from('<HH',blob,start);at=start+4
    require(1<=count<=128 and device==1,'PiTexture count/device differs');textures={}
    for _ in range(count):
        require(at+4<=end,'PiTexture mip header truncated');mips=struct.unpack_from('<I',blob,at)[0];at+=4
        require(mips==1,'PiTexture mip chain outside selected subset')
        native_start=at;image_start,image_end=chunk(at,0x18,end);s,e=chunk(image_start,1,image_end)
        require(e-s==16,'PiTexture raster header differs');width,height,depth,stride=struct.unpack_from('<4I',blob,s)
        require(1<=width<=1024 and 1<=height<=1024 and depth in(8,32)and width*(depth//8)<=stride<=8192,'PiTexture raster dimensions/depth/stride differ')
        palette_size=1024 if depth==8 else 0
        require(e+stride*height+palette_size==image_end,'PiTexture raster physical size differs')
        pixels=blob[e:e+stride*height]
        if depth==8:
            palette=blob[e+stride*height:image_end]
            rgba=b''.join(palette[4*pixels[y*stride+x]:4*pixels[y*stride+x]+4]for y in range(height)for x in range(width))
        else:rgba=b''.join(pixels[y*stride:y*stride+4*width]for y in range(height))
        ts,te=chunk(image_end,6,end);s,e=chunk(ts,1,te);require(e-s==4,'PiTexture sampler header differs')
        ns,ne=chunk(e,2,te);name=blob[ns:ne];require(b'\0'in name and len(name)<=36,'PiTexture name unterminated or oversized')
        try:name=name.split(b'\0')[0].decode('ascii')
        except UnicodeDecodeError as error:raise ValueError('PiTexture name is not ASCII')from error
        require(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_-]{0,31}',name)is not None and name not in textures,'unsafe or duplicate PiTexture name')
        ms,me=chunk(ne,2,te);require(1<=me-ms<=36 and b'\0'in blob[ms:me],'PiTexture mask string differs')
        xs,xe=chunk(me,3,te);require(xe==te,'PiTexture texture children differ');at=te
        textures[name]=dict(name=name,width=width,height=height,depth=depth,stride=stride,native_sha256=hashlib.sha256(blob[native_start:at]).hexdigest(),rgba_sha256=hashlib.sha256(rgba).hexdigest(),pixels=rgba)
    require(at==end,'PiTexture declared count differs')
    return dict(source_sha256=hashlib.sha256(blob).hexdigest(),source_bytes=len(blob),count=count,format='PiTexture-single-mip-linear'),textures


def frontend_dictionary(archive,member):
    """Return one exact Pi dictionary plus the complete archive fingerprint."""
    members=frontend_members(archive);require(member in members,'frontend PACK dictionary missing')
    require(len(members[member])==1,'frontend PACK dictionary is ambiguous')
    offset,size=members[member][0];record,textures=pi_dictionary(archive[offset:offset+size])
    return {**record,'archive_sha256':hashlib.sha256(archive).hexdigest(),'member':member,'offset':offset,'duplicate_names':sorted(n for n,v in members.items()if len(v)>1)},textures
