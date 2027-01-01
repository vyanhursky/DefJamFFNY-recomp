#!/usr/bin/env python3
"""Prepare/verify a portable descriptor for existing qualified presentation packs.

The descriptor contains paths and fingerprints, not artwork or audio. Packs are
reused in place after source reconstruction and exact PCM validation. Copy the
common enclosing resource directory when moving the descriptor to another PC.
"""
import argparse
import json
import os
from pathlib import Path,PurePosixPath
from djtt_animation import private_output
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_narration_scene import ScenePacks
from djtt_narration_voice import Voices

SCHEMA='djtt-presentation-resource-descriptor-1'
POLICY='djtt-source-campaign-presentation-1'
FLAGS=('native_crib','source_map_navigation','source_dialogue','source_dialogue_scroll','source_results','retail_hub_offers')
MARKER_POLICY='djtt-source-campaign-presentation-2'
MARKER_FLAGS=FLAGS+('source_map_markers',)
SCOPE='Source artwork/fonts, twelve source-key scenes and reference voices; reconstructed layout/camera and provisional earnings. PSP sampler/audio latency parity remains unqualified.'

MARKER_SCOPE=SCOPE+' Original selected venue logos and compact source-font Map controls.'
PROFILES={POLICY:(FLAGS,SCOPE),MARKER_POLICY:(MARKER_FLAGS,MARKER_SCOPE)}


def require(ok,text):
    if not ok:raise ValueError(text)


def checked_packs(elf,assets,scenes,voices):
    scene=ScenePacks(Path(scenes),Path(elf),Path(assets));voice=Voices(Path(voices),Path(elf),Path(assets).parent)
    require(set(scene.records)==set(voice.records)==set(range(1,13)),'presentation requires all twelve source scene and voice resources')
    for i in sorted(voice.records):voice.voice(dict(kind='notification',notification=i))
    require(digest((Path(scenes)/'manifest.json').read_bytes())==scene.source and digest((Path(voices)/'manifest.json').read_bytes())==voice.source,'presentation manifests changed during verification')
    return scene.source,voice.source


def relative(path,root):
    try:value=Path(os.path.relpath(Path(path).resolve(),Path(root).resolve())).as_posix()
    except ValueError as e:raise ValueError('presentation packs must share a portable enclosing directory/drive')from e
    return value


def pack_path(root,value):
    require(isinstance(value,str)and 0<len(value)<1024 and '\\'not in value and ':'not in value and '\x00'not in value,'presentation pack path is not portable')
    path=PurePosixPath(value);require(not path.is_absolute()and str(path)==value,'presentation pack path must be normalized and relative')
    return(Path(root)/Path(*path.parts)).resolve()


def prepare(args):
    from djtt_move_probe import BOOT_SHA
    elf,assets=Path(args.elf),Path(args.assets)
    require(digest(elf.read_bytes())==BOOT_SHA,'presentation requires the audited source executable')
    root=private_output(args.work);scenes,voices=checked_packs(elf,assets,args.scenes,args.voices)
    markers=getattr(args,'source_map_markers',False);require(type(markers)is bool,'invalid presentation Map marker option')
    policy=MARKER_POLICY if markers else POLICY;flags,scope=PROFILES[policy]
    value=dict(schema=SCHEMA,policy=policy,elf_sha256=BOOT_SHA,flags=list(flags),qualification=scope,
        scenes=dict(path=relative(args.scenes,root),manifest_sha256=scenes,count=12),
        voices=dict(path=relative(args.voices,root),manifest_sha256=voices,count=12))
    pack_path(root,value['scenes']['path']);pack_path(root,value['voices']['path'])
    root.mkdir(parents=True,exist_ok=False);raw=json_bytes(value);write_once(root/'resources.json',raw)
    report=dict(schema=SCHEMA,descriptor=str(root/'resources.json'),descriptor_sha256=digest(raw),scenes=12,voices=12,
        game_data_copies=0,new_native_fights=0,new_credits=0,portable_paths=True)
    write_once(root/'prepared.json',json_bytes(report));return report


def load(path,elf,assets):
    from djtt_move_probe import BOOT_SHA
    path=Path(path)
    with path.open('rb')as f:raw=f.read(16385)
    require(len(raw)<=16384,'presentation descriptor exceeds bound')
    try:value=json.loads(raw)
    except (ValueError,UnicodeDecodeError)as e:raise ValueError('invalid presentation descriptor')from e
    require(isinstance(value,dict)and set(value)=={'schema','policy','elf_sha256','flags','qualification','scenes','voices'}and
        value['schema']==SCHEMA and isinstance(value['policy'],str)and value['policy']in PROFILES and value['flags']==list(PROFILES[value['policy']][0])and value['qualification']==PROFILES[value['policy']][1],'presentation descriptor policy differs')
    require(digest(Path(elf).read_bytes())==value['elf_sha256']==BOOT_SHA,'presentation descriptor executable differs')
    paths={}
    for key in('scenes','voices'):
        row=value[key];require(isinstance(row,dict)and set(row)=={'path','manifest_sha256','count'}and type(row['count'])is int and row['count']==12,'presentation resource record differs')
        target=pack_path(path.parent,row['path']);require(digest((target/'manifest.json').read_bytes())==row['manifest_sha256'],'presentation resource manifest differs: '+key);paths[key]=target
    a,b=checked_packs(elf,assets,paths['scenes'],paths['voices'])
    require((a,b)==(value['scenes']['manifest_sha256'],value['voices']['manifest_sha256']),'presentation packs do not match descriptor')
    return dict(policy=value['policy'],descriptor=str(path.resolve()),descriptor_sha256=digest(raw),flags=list(value['flags']),
        scenes=paths['scenes'],voices=paths['voices'],qualification=value['qualification'])


def activate(args):
    path=getattr(args,'djtt_presentation',None)
    if path is None:return None
    value=load(path,args.elf,args.assets)
    for key,resource in(('narration_scenes','scenes'),('narration_voices','voices')):
        current=getattr(args,key,None)
        require(current is None or Path(current).resolve()==value[resource],'presentation descriptor conflicts with explicit '+key)
    for flag in value['flags']:setattr(args,flag,True)
    args.narration_scenes=value['scenes'];args.narration_voices=value['voices']
    return {**value,'scenes':str(value['scenes']),'voices':str(value['voices'])}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in('elf','assets','scenes','voices','work'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--source-map-markers',action='store_true',help='Prepare explicit presentation policy2 with source venue logos; policy1 stays unchanged')
    print(json.dumps(prepare(p.parse_args()),indent=2))
