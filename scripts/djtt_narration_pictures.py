#!/usr/bin/env python3
"""Build/read source-bound private RGBA illustrations for story notifications.

Static illustration delivery only. Paired ANM supplies geometry0's texture;
its timed scene/text/audio are separate. No generated assets belong in Git.
"""
import argparse
import json
from pathlib import Path

from djtt_animation import private_output
from djtt_assets import inflate,pak_entries
from djtt_narration_assets import decode_dictionary
from djtt_narration_timeline import Reader,require
from djtt_story_campaign import json_bytes,digest,write_once

NOTIFICATIONS=(4,6,7)


def members(assets,notification):
    stem=f'FE_NRTON_{notification:03d}';path=assets/'maestro/FE_NRTON'/(stem+'.gz')
    packed=path.read_bytes();raw=inflate(packed)
    files={name:raw[at:at+size]for name,at,size in pak_entries(raw)}
    require(set(files)=={stem+'.txd',stem+'.anm'},'narration paired archive differs')
    return stem,packed,files[stem+'.txd'],files[stem+'.anm']


def first_picture(anm):
    r=Reader(anm);r.chunk(0x1b1);word,*rectangle=r.fields('I4f')
    require(word==0 and rectangle==[0.,0.,480.,272.],'narration viewport differs')
    for _ in range(r.count(16)):
        size=r.fields('i')[0];require(0<=size<=1024,'narration metadata length differs');r.take(size);r.fields('II')
    size=r.fields('i')[0];end=r.chunk(0x1a5);require(size>0 and end-r.at==size,'narration scene prefix differs')
    geometries=[];root=r.node(geometries)
    require(root['kind']==1 and root['children'],'narration scene root differs')
    group=root['children'][0]
    require(group['kind']==1 and len(group['children'])==1 and group['children'][0].get('geometry')==0,'first narration illustration binding differs')
    parts=geometries[0];require(len(parts)==1 and parts[0]['texture'] is not None,'first narration illustration material differs')
    points=[tuple(v[1:3])for v in parts[0]['vertices']]
    require(len(points)==5 and points[0]==points[-1] and set(points[:-1])=={(-240.,-136.),(240.,-136.),(240.,136.),(-240.,136.)},'first narration illustration geometry differs')
    return dict(texture=parts[0]['texture'],canvas=[480,272],geometry=0,
        physical_geometry_end=r.at,scope='Static first full-viewport illustration; animated text/ANM playback/audio not reproduced.')


def build(args):
    from djtt_move_probe import PSPMoveOracle,CODE_BASE
    root=private_output(args.work);root.mkdir(parents=True,exist_ok=False)
    oracle=PSPMoveOracle(args.elf);rows=[]
    for i in NOTIFICATIONS:
        stem,packed,txd,anm=members(args.assets,i)
        pointer=oracle.word(CODE_BASE+0x2cd8a0+4*(i-1))
        require(bytes(oracle.cpu.mem_read(pointer,64)).split(b'\0',1)[0].decode('ascii')==stem,'original narration resource binding differs')
        geometry=first_picture(anm);name=geometry['texture']['name'];textures=decode_dictionary(txd)
        hits=[(meta,image)for meta,image in textures if meta['name']==name]
        require(len(hits)==1,'paired narration texture is absent/duplicated')
        meta,image=hits[0];raw=image.tobytes()
        require(image.size==(512,256) and image.getextrema()[3]==(255,255),'first narration illustration extent/opacity differs')
        write_once(root/f'{i:03d}.rgba',raw);image.save(root/f'{i:03d}.png')
        rows.append(dict(notification=i,resource=stem,archive_sha256=digest(packed),txd_sha256=digest(txd),anm_sha256=digest(anm),
            geometry=geometry,texture=meta,rgba_sha256=digest(raw),rgba_bytes=len(raw)))
    result=dict(schema='djtt-narration-picture-pack-1',elf_sha256=digest(args.elf.read_bytes()),records=rows,
        scope='Original resource table and paired source textures; static first illustration only, no ANM timing/audio claim.')
    write_once(root/'manifest.json',json_bytes(result));return dict(resources=len(rows),rgba_bytes=sum(r['rgba_bytes']for r in rows),manifest_sha256=digest(json_bytes(result)))


class Pictures:
    def __init__(self,root,elf,assets):
        self.root=Path(root);raw=(self.root/'manifest.json').read_bytes()
        require(len(raw)<=65536,'narration manifest exceeds bound')
        try:value=json.loads(raw)
        except (ValueError,UnicodeDecodeError)as e:raise ValueError('invalid narration manifest')from e
        require(value.get('schema')=='djtt-narration-picture-pack-1' and value.get('elf_sha256')==digest(elf.read_bytes()),'narration source image differs')
        records=value.get('records');require(isinstance(records,list) and len(records)==len(NOTIFICATIONS),'narration picture count differs')
        self.records={};self.pixels={};self.source=digest(raw)
        for row in records:
            i=row.get('notification');require(type(i) is int and i in NOTIFICATIONS and i not in self.records,'narration picture identifier differs')
            stem,packed,txd,anm=members(assets,i);geometry=first_picture(anm)
            require(row['resource']==stem and row['archive_sha256']==digest(packed) and row['txd_sha256']==digest(txd) and row['anm_sha256']==digest(anm)
                and row['geometry']==json.loads(json_bytes(geometry)),'narration paired source/geometry differs')
            meta=row['texture'];w,h=meta['width'],meta['height']
            require(type(w)is int and type(h)is int and (w,h)==(512,256) and meta['name']==geometry['texture']['name'],'narration picture declaration differs')
            rawpixels=(self.root/f'{i:03d}.rgba').read_bytes()
            require(len(rawpixels)==w*h*4==row['rgba_bytes'] and digest(rawpixels)==row['rgba_sha256']==meta['rgba_sha256'],'narration RGBA pixels differ')
            # Verify against the paired TXD too; a locally edited manifest cannot
            # relabel an unrelated image as source-bound donor artwork.
            hits=[(m,img)for m,img in decode_dictionary(txd)if m['name']==meta['name']]
            require(len(hits)==1 and hits[0][1].tobytes()==rawpixels and hits[0][0]==meta,'narration pixels/native texture binding differs')
            self.records[i]=row;self.pixels[i]=rawpixels

    def image(self,page):
        i=page.get('notification')
        if page.get('kind')!='notification' or i not in self.records:return None
        row=self.records[i]
        return dict(width=row['texture']['width'],height=row['texture']['height'],pixels=self.pixels[i],
            evidence=dict(schema='djtt-narration-picture-presentation-1',source_manifest_sha256=self.source,notification=i,
                archive_sha256=row['archive_sha256'],anm_sha256=row['anm_sha256'],txd_sha256=row['txd_sha256'],
                texture=row['texture']['name'],rgba_sha256=row['rgba_sha256'],width=row['texture']['width'],height=row['texture']['height'],
                canvas=row['geometry']['canvas'],mode='static first-illustration preview'))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','assets','work'):p.add_argument('--'+name,type=Path,required=True)
    print(json.dumps(build(p.parse_args()),indent=2))
