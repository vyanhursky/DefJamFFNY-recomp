#!/usr/bin/env python3
"""Convert bounded source-authored qualified narration into a private 2D quad stream.

The source subset is affine2D, textured rectangular fills, zero additive color,
white RGB multipliers, two observed untextured black strokes and sampled
opacity/visibility/depth keys. No guessed
key interpolation, audio trimming or automatic campaign completion is applied.
"""
import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import struct

from djtt_animation import private_output
from djtt_narration_timeline import EXPECTED,parse,require
from djtt_narration_pictures import members
from djtt_narration_assets import decode_dictionary
from djtt_story_campaign import digest,json_bytes,write_once

MAGIC=b'DJTN1\0\0\0'
QUAD=struct.Struct('<II16f')
QUALIFIED=tuple(EXPECTED)
SOLID_WHITE='__solid_white_1x1'


def sort_depth_cache(cache):
    # Original1926b4 sorts the persistent draw cache using immediate pair swaps.
    # A stable sort with source-order ties is not the same general algorithm.
    for i in range(len(cache)-1):
        for j in range(i+1,len(cache)):
            if cache[j]['depth']<cache[i]['depth']:cache[i],cache[j]=cache[j],cache[i]


def track_targets(root,track):
    anchor=track['anchor']
    if tuple(anchor)==(-1,-1):return root['children']
    require(len(anchor)==2 and anchor[0]==0 and 0<=anchor[1]<len(root['children']),'unqualified narration track parent')
    node=root['children'][anchor[1]]
    require(node['kind']==1,'narration track does not target a group')
    return node['children']


def f32(x):return struct.unpack('<f',struct.pack('<f',x))[0]


def affine(m):
    require(len(m)==13 and all(math.isfinite(x)for x in m),'invalid narration matrix')
    require(all(m[i]==v for i,v in ((2,0),(5,0),(6,0),(7,0),(8,1),(11,0))),'narration matrix leaves qualified2D plane')
    return (m[0],m[1],m[3],m[4],m[9],m[10])


def compose(parent,local):
    a,b,c,d,x,y=parent;e,f,g,h,u,v=local
    def madd(a,b,c,d):return f32(f32(a*b)+f32(c*d))
    return (madd(a,e,c,f),madd(b,e,d,f),madd(a,g,c,h),madd(b,g,d,h),
        f32(madd(a,u,c,v)+x),f32(madd(b,u,d,v)+y))


def point(m,x,y):
    a,b,c,d,u,v=m
    return (f32(f32(f32(a*x)+f32(c*y))+u),-f32(f32(f32(b*x)+f32(d*y))+v))


def stroke_vertices(part):
    """Observed two-point black line, original cached CPU path1937a8/18f708.

    The material stores half-width. The CPU expands in local space before the
    node matrix and emits triangles012/132; quad order1320 preserves that diagonal.
    """
    pts=part['vertices'];m=part['material'];groups=[m[1+6*i:7+6*i]for i in range(4)]
    require(part['word']==0 and part['flags']==2 and part['distance']==0 and len(pts)==2 and
        [v[0]for v in pts]==[0,1] and part['texture']is None and m[25]==0 and m[26]==.5 and m[27]==0,
        'narration stroke outside observed two-point subset')
    require(tuple(groups[0][:4])==tuple(groups[2][:4])==(0.,0.,0.,255.) and
        tuple(groups[1][:4])==tuple(groups[3][:4])==(0.,)*4,'narration stroke is not uniform black')
    require(pts[0][1:5]==(0.,-240.,0.,-1.) and pts[1][1]in (13.,35.) and
        pts[1][2:5]==(-240.,0.,-1.),'narration stroke direction/extent differs')
    expanded=[]
    for v in pts:
        x,y,dx,dy=v[1:5]
        expanded.extend(((f32(x-dx*.5),f32(y-dy*.5),.5,.5),(f32(x+dx*.5),f32(y+dy*.5),.5,.5)))
    return [expanded[i]for i in (1,3,2,0)]


def texture_name(part):return part['texture']['name']if part['texture']is not None else SOLID_WHITE


def texture_dictionary(txd):
    from PIL import Image
    values={m['name']:(m,img)for m,img in decode_dictionary(txd)}
    require(SOLID_WHITE not in values,'synthetic stroke texture collides with source')
    values[SOLID_WHITE]=(dict(name=SOLID_WHITE),Image.new('RGBA',(1,1),(255,255,255,255)))
    return values


def part_vertices(part):
    if part['word']==0:return stroke_vertices(part)
    points=part['vertices'];material=part['material']
    require(part['word']==1 and part['distance']==0 and len(points)==5 and
        [v[0]for v in points]==[0,1,1,1,1] and points[0][1:3]==points[-1][1:3],'narration path is outside rectangular fill subset')
    require(material[25]==2 and material[27]==1 and part['texture'] is not None,'narration fill material differs')
    groups=[material[1+6*i:7+6*i]for i in range(4)]
    require(tuple(groups[0][:4])==(255.,)*4,'narration fill color differs')
    require(tuple(groups[2][:4])==(255.,)*4 and tuple(groups[1][:4])==(0.,)*4 and tuple(groups[3][:4])==(0.,)*4,'narration fill is not constant white')
    xs=[v[1]for v in points[:4]];ys=[v[2]for v in points[:4]]
    lo,hi=min(xs),max(xs);bottom,top=min(ys),max(ys)
    require(hi-lo>1e-4 and top-bottom>1e-4,'degenerate narration fill')
    horizontal=[]
    for a,b in zip(points[:4],points[1:]):
        dx,dy=abs(b[1]-a[1]),abs(b[2]-a[2])
        require((dx<=2e-5)!=(dy<=2e-5),'narration fill has an unqualified diagonal or degenerate edge')
        horizontal.append(dy<=2e-5)
    require(all(horizontal[i]!=horizontal[(i+1)%4]for i in range(4)),'narration fill is not a rectangular loop')
    # Keep authored order and small skew. The serialized directions and path
    # distances are not UVs. Material coefficients carry edge-inset UV values.
    output=[]
    for v in points[:4]:
        x,y=v[1:3];nx=f32((x-lo)/(hi-lo));ny=f32((y-bottom)/(top-bottom));uv=[]
        for channel in (4,5):
            lower=f32(groups[2][channel]+f32(groups[3][channel]*nx))
            upper=f32(groups[0][channel]+f32(groups[1][channel]*nx))
            uv.append(f32(lower+f32(f32(upper-lower)*ny)))
        require(all(-.01<=v<=1.01 for v in uv),'narration UV exceeds qualified range')
        output.append((x,y,*uv))
    return output


def bake(timeline):
    root=deepcopy(timeline['root']);parts=timeline['geometries'];nodes=[]
    def walk(node):
        nodes.append(node);node['visible']=True
        affine(node['matrix'])
        require(tuple(node['additive'])==(0.,)*4 and tuple(node['multiplier'][:3])==(1.,)*3,'unsupported narration initial color')
        for c in node.get('children',[]):walk(c)
        if node['kind']==1:
            node['draw_cache']=list(node['children']);sort_depth_cache(node['draw_cache'])
    walk(root)
    targets=[track_targets(root,t)for t in timeline['tracks']]
    prepared=[[part_vertices(p)for p in g]for g in parts]
    names=sorted({texture_name(p)for g in parts for p in g});lookup={n:i for i,n in enumerate(names)}
    require(len(names)<=64,'too many narration textures')
    cursors=[0]*len(targets);frames=[]
    times=sorted({k['time']for t in timeline['tracks']for k in t['keys']})
    for time in times:
        for index,track in enumerate(timeline['tracks']):
            while cursors[index]<len(track['keys']) and track['keys'][cursors[index]]['time']<=time:
                key=track['keys'][cursors[index]]
                for update in key['updates']:
                    require(update['target']<len(targets[index]),'narration target outside direct child table')
                    node=targets[index][update['target']];values=update['values']
                    require('reference'not in values,'narration reference key is not qualified')
                    if'matrix'in values:affine(values['matrix']);node['matrix']=values['matrix']
                    if'additive'in values:require(tuple(values['additive'])==(0.,)*4,'unsupported narration additive color')
                    if'multiplier'in values:
                        require(tuple(values['multiplier'][:3])==(1.,)*3,'unsupported narration RGB multiplier')
                        require(0<=values['multiplier'][3]<=1,'narration opacity outside range');node['multiplier']=values['multiplier']
                    if'visibility_depth'in values:node['visible']=bool(values['visibility_depth'][0]);node['depth']=values['visibility_depth'][1]
                cursors[index]+=1
        quads=[]
        def draw(node,parent=(1.,0.,0.,1.,0.,0.),opacity=1.):
            if not node['visible']:return
            matrix=compose(parent,affine(node['matrix']));alpha=f32(opacity*node['multiplier'][3])
            if node['kind']==1:
                sort_depth_cache(node['draw_cache'])
                for child in node['draw_cache']:draw(child,matrix,alpha)
            else:
                geometry=node['geometry']
                for p,vertices in zip(parts[geometry],prepared[geometry]):
                    tint=(0 if p['texture']is None else 0x00ffffff)|(int(max(0.,min(255.,f32(255.*alpha))))<<24)
                    quad=[]
                    for x,y,u,v in vertices:quad.extend((*point(matrix,x,y),u,v))
                    quads.append((lookup[texture_name(p)],tint,*quad))
        draw(root);require(len(quads)<=64,'narration draw count exceeds bound')
        frames.append(dict(time=time,quads=quads))
    require(times and times[0]==0 and times[-1]<180 and len(frames)<=4096,'narration timeline extent differs')
    return dict(canvas=[480,272],duration=times[-1],textures=names,frames=frames,
        scope='Source-key sample-and-hold affine2D preview. PSP sampler/blend/device pixel parity and automatic completion remain unqualified.')


def encode_scene(scene,textures):
    out=bytearray(struct.pack('<8sIIIIfI',MAGIC,480,272,len(scene['textures']),len(scene['frames']),scene['duration'],0))
    for name in scene['textures']:
        meta,image=textures[name];w,h=image.size;pixels=image.tobytes()
        require(1<=w<=1024 and 1<=h<=1024 and len(pixels)==w*h*4,'narration texture extent differs')
        out.extend(struct.pack('<III',w,h,len(pixels)));out.extend(pixels)
    for frame in scene['frames']:
        out.extend(struct.pack('<fI',frame['time'],len(frame['quads'])))
        for q in frame['quads']:out.extend(QUAD.pack(*q))
    require(len(out)<=16*1024*1024,'narration scene pack exceeds bound');return bytes(out)


def build(args):
    from djtt_move_probe import BOOT_SHA
    require(digest(args.elf.read_bytes())==BOOT_SHA,'requires the audited donor executable')
    root=private_output(args.work);root.mkdir(parents=True,exist_ok=False);rows=[]
    for i in QUALIFIED:
        stem,packed,txd,anm=members(args.assets,i);timeline=parse(anm,i);scene=bake(timeline)
        textures=texture_dictionary(txd)
        raw=encode_scene(scene,textures);write_once(root/f'{i:03d}.scene',raw)
        write_once(root/f'{i:03d}-quads.json',json_bytes(scene))
        rows.append(dict(notification=i,resource=stem,archive_sha256=digest(packed),anm_sha256=digest(anm),txd_sha256=digest(txd),
            scene_sha256=digest(raw),scene_bytes=len(raw),frames=len(scene['frames']),textures=scene['textures'],duration=scene['duration'],scope=scene['scope']))
    manifest=dict(schema='djtt-narration-scene-pack-1',elf_sha256=BOOT_SHA,records=rows)
    write_once(root/'manifest.json',json_bytes(manifest));return dict(records=rows,manifest_sha256=digest(json_bytes(manifest)))


class ScenePacks:
    def __init__(self,root,elf,assets):
        from djtt_move_probe import BOOT_SHA
        self.root=Path(root)
        with (self.root/'manifest.json').open('rb')as f:raw=f.read(65537)
        require(len(raw)<=65536,'narration scene manifest exceeds bound')
        try:value=json.loads(raw)
        except (ValueError,UnicodeDecodeError)as e:raise ValueError('invalid narration scene manifest')from e
        require(value.get('schema')=='djtt-narration-scene-pack-1' and digest(elf.read_bytes())==value.get('elf_sha256')==BOOT_SHA,'narration scene source image differs')
        rows=value.get('records');require(isinstance(rows,list) and 1<=len(rows)<=len(QUALIFIED),'narration scene count differs')
        self.records={};self.data={};self.source=digest(raw)
        for row in rows:
            i=row.get('notification');require(type(i)is int and i in QUALIFIED and i not in self.records,'narration scene identifier differs')
            stem,packed,txd,anm=members(assets,i)
            require(row['resource']==stem and row['archive_sha256']==digest(packed) and row['txd_sha256']==digest(txd) and row['anm_sha256']==digest(anm),'narration scene archive differs')
            timeline=parse(anm,i);scene=bake(timeline);textures=texture_dictionary(txd)
            expected=encode_scene(scene,textures)
            with (self.root/f'{i:03d}.scene').open('rb')as f:binary=f.read(16*1024*1024+1)
            require(binary==expected and digest(binary)==row['scene_sha256'] and len(binary)==row['scene_bytes']
                and len(scene['frames'])==row['frames'] and scene['textures']==row['textures'] and scene['duration']==row['duration'],'narration scene is not the source-bound conversion')
            self.records[i]=row;self.data[i]=binary

    def image(self,page):
        i=page.get('notification')
        if page.get('kind')!='notification' or i not in self.records:return None
        row=self.records[i]
        return dict(width=480,height=272,scene=self.data[i],evidence=dict(
            schema='djtt-narration-animation-presentation-1',source_manifest_sha256=self.source,notification=i,
            archive_sha256=row['archive_sha256'],anm_sha256=row['anm_sha256'],txd_sha256=row['txd_sha256'],
            scene_sha256=row['scene_sha256'],width=480,height=272,frames=row['frames'],textures=len(row['textures']),
            duration_ms=int(row['duration']*1000+.5),mode='source-key sample-and-hold2D preview'))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','assets','work'):p.add_argument('--'+name,type=Path,required=True)
    print(json.dumps(build(p.parse_args()),indent=2))
