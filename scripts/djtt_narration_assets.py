#!/usr/bin/env python3
"""Export private diagnostic sheets from audited DJTT narration archives.

This reads the paletted PSP textures in FE_NRTON_001..012.gz. It does not
reproduce ANM placement, animation, audio or native frontend integration.
No donor bytes or generated images belong in the source repository.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from djtt_animation import private_output
from djtt_assets import inflate, pak_entries

VERSION=0x1c020065


def animation_prefix(data):
    """Inspect the prefix reached by original reader1826bc, not its sections."""
    if len(data)<32:raise ValueError('truncated narration animation prefix')
    kind,length,version,word=struct.unpack_from('<4I',data)
    rectangle=struct.unpack_from('<4f',data,16)
    if (kind!=0x1b1 or version!=0x1c02002d or word!=0 or rectangle!=(0.,0.,480.,272.)
            or not 20<=length<=len(data)-12):
        raise ValueError('unsupported narration animation prefix')
    return dict(kind=hex(kind),version=hex(version),first_word=word,
        coordinate_rectangle=rectangle,declared_length=length,member_bytes=len(data),
        bytes_after_declared_extent=len(data)-12-length,
        scope='Serialized prefix only. Preserve the complete member; no section/timeline parse.')


def rw_chunks(data):
    at=0
    while at<len(data):
        if at+12>len(data):raise ValueError('truncated RenderWare header')
        kind,size,version=struct.unpack_from('<3I',data,at)
        end=at+12+size
        if version!=VERSION or end>len(data):raise ValueError('unsupported RenderWare version/extent')
        yield kind,data[at+12:end]
        at=end


def decode_dictionary(data,*,required_name=None):
    if required_name is not None and (type(required_name)is not str or not 1<=len(required_name)<=31):
        raise ValueError('invalid exact texture name constraint')
    from PIL import Image
    top=list(rw_chunks(data))
    if len(top)!=1 or top[0][0]!=22:raise ValueError('expected one texture dictionary')
    chunks=list(rw_chunks(top[0][1]))
    if not chunks or chunks[0][0]!=1 or len(chunks[0][1])!=4:
        raise ValueError('missing dictionary count')
    count,device=struct.unpack('<HH',chunks[0][1])
    if not 1<=count<=128 or device!=9:raise ValueError('unsupported PSP dictionary count/device')
    rows=[];names=set()
    for kind,body in chunks[1:]:
        if kind==3:continue
        if kind!=21:raise ValueError('unexpected dictionary child')
        native=list(rw_chunks(body))
        if not native or native[0][0]!=1 or any(k!=3 for k,_ in native[1:]):
            raise ValueError('unexpected native texture children')
        raw=native[0][1]
        if len(raw)<1196:raise ValueError('truncated palette/header')
        fmt,width,height=struct.unpack_from('<IHH',raw)
        stride=max(16,width)
        if (fmt not in (0x2500,0x2600) or raw[8:12]!=bytes((8,1,4,8))
                or not 8<=width<=1024 or not 8<=height<=1024
                or width&(width-1) or height&(height-1)
                or len(raw)!=172+1024+stride*height):
            raise ValueError('unsupported narration raster layout')
        name_raw=raw[108:140]
        if b'\0'not in name_raw:raise ValueError('unterminated texture name')
        name=name_raw.split(b'\0')[0].decode('ascii')
        allowed_name=name==required_name if required_name is not None else name.startswith('FE_NRTON_')
        if not allowed_name or not all(c.isalnum()or c=='_'for c in name)or name in names:
            raise ValueError('invalid/duplicate narration texture name')
        names.add(name)
        palette=raw[172:1196];pixels=raw[1196:]
        if fmt==0x2600 and any(a!=255 for a in palette[3::4]):
            raise ValueError('RGB narration palette has unexpected alpha')
        # PSP 8-bit raster blocks contain16 bytes across and8 rows down.
        linear=bytes(pixels[(y//8)*stride*8+(x//16)*128+(y%8)*16+x%16]
            for y in range(height)for x in range(width))
        rgba=b''.join(palette[index*4:index*4+4]for index in linear)
        image=Image.frombytes('RGBA',(width,height),rgba)
        rows.append((dict(name=name,format=hex(fmt),width=width,height=height,stride=stride,
            native_sha256=hashlib.sha256(raw).hexdigest(),rgba_sha256=hashlib.sha256(rgba).hexdigest()),image))
    if len(rows)!=count:raise ValueError('dictionary count differs from native textures')
    return rows


def run(args):
    from PIL import Image,ImageDraw
    from djtt_move_probe import PSPMoveOracle,CODE_BASE
    root=private_output(args.work);root.mkdir(parents=True,exist_ok=False)
    # Relocate the audited image to inspect its resource pointer table. No
    # original instruction is executed by this asset inspection utility.
    oracle=PSPMoveOracle(args.elf)
    source=args.assets/'maestro/FE_NRTON';summaries=[]
    for identifier in range(1,13):
        stem=f'FE_NRTON_{identifier:03d}';path=source/(stem+'.gz')
        entry=CODE_BASE+0x2cd8a0+4*(identifier-1)
        pointer=struct.unpack('<I',oracle.cpu.mem_read(entry,4))[0]
        bound=bytes(oracle.cpu.mem_read(pointer,64)).split(b'\0')[0].decode('ascii')
        if bound!=stem:raise ValueError('original narration resource table differs')
        packed=path.read_bytes();container=inflate(packed);entries=list(pak_entries(container))
        if {n for n,_,_ in entries}!={stem+'.txd',stem+'.anm'}:
            raise ValueError('unexpected narration archive members')
        members={n:container[at:at+size]for n,at,size in entries}
        prefix=animation_prefix(members[stem+'.anm'])
        textures=decode_dictionary(members[stem+'.txd']);folder=root/stem;folder.mkdir()
        # Numeric texture suffix is convenient for inspection. It is not a
        # proven timeline: the ANM remains the authority for actual ordering.
        textures.sort(key=lambda item:item[0]['name'])
        sheet=Image.new('RGB',(1080,len(textures)*300),(25,25,25));draw=ImageDraw.Draw(sheet)
        metadata=[]
        for i,(row,image)in enumerate(textures):
            output=folder/(row['name']+'.png');image.save(output)
            row['png_sha256']=hashlib.sha256(output.read_bytes()).hexdigest();metadata.append(row)
            draw.text((12,i*300+8),row['name'],fill='white')
            # Inspection sheet only: source PNGs retain exact native pixels.
            preview=image.copy();preview.thumbnail((1040,260))
            sheet.paste(preview,(12,i*300+32),preview)
        sheet_path=root/(stem+'-sheet.png');sheet.save(sheet_path)
        summaries.append(dict(notification=identifier,resource=stem,
            original_table_entry=hex(entry-CODE_BASE),
            animation_prefix=prefix,
            archive_sha256=hashlib.sha256(packed).hexdigest(),
            txd_sha256=hashlib.sha256(members[stem+'.txd']).hexdigest(),
            anm_sha256=hashlib.sha256(members[stem+'.anm']).hexdigest(),
            loose_txd_identical=(source/(stem+'.txd')).read_bytes()==members[stem+'.txd'],
            loose_anm_identical=(source/(stem+'.anm')).read_bytes()==members[stem+'.anm'],
            sheet_sha256=hashlib.sha256(sheet_path.read_bytes()).hexdigest(),textures=metadata))
    result=dict(schema='djtt-narration-asset-inspection-1',
        scope='Static private source-asset decoding; sheets do not reproduce ANM timing/layout, audio, PSP rendering or native campaign presentation.',
        elf_sha256=hashlib.sha256(args.elf.read_bytes()).hexdigest(),original_code_executed=False,
        resources=len(summaries),textures=sum(len(x['textures'])for x in summaries),native_launches=0,records=summaries)
    (root/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--elf',type=Path,required=True)
    parser.add_argument('--assets',type=Path,required=True)
    parser.add_argument('--work',type=Path,required=True)
    result=run(parser.parse_args())
    print(json.dumps({k:v for k,v in result.items()if k!='records'},indent=2))
