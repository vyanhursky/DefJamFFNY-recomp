#!/usr/bin/env python3
"""Private source portraits for bounded, already-admitted campaign dialogue.

Optional CAP photos require the full original profile bound by the checkpoint.
Full source members and the exact observed trailer
are checked before base-raster decoding. Output never belongs in Git.
"""
import argparse
import json
from pathlib import Path
import struct
from djtt_animation import private_output
from djtt_assets import inflate,pak_entries
from djtt_narration_assets import decode_dictionary
from djtt_narration_timeline import require
from djtt_story_identity import declarations
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story import event_dialogue

KEYS={13:26,17:37,18:29,21:11,27:72,30:77,46:73,52:13,54:44,55:22,57:74,58:71,59:42,63:16}
OUTER_SHA='b4d3a77ce5b4dd10d725934d2e85c9b20ce2c56e797d1ed216aaa377941d96bc'
NAME_SHA='e3b02866d6a33a3b5b1ccac127cc29fe3cd6ce47d3fa128fb6fb8e097007086b'
EV_SHA={1013:'c0983f968ea94f316fcd569490670cc48c4ea1344b90fbf8bdad86050ac9bb21',1018:'90b692769f008daf3760496951f7d394129ca9e621299c3391dec57381c94520'}
TRAILER=bytes(21976)+struct.pack('<III',3,0,0x1c020064)*2
CAMPAIGN_KEYS={**KEYS,9:36,53:34,64:65}
RIGHT_VARIANTS=(0,5,7,12,13,15,20,21,23,26,34,35,36,42,47,48,51,55,61,63,65,66)
CAMPAIGN_EV_SHA={**EV_SHA,
    891:'5ad180c51948a89f6e1aa9c92dc93121e7c820df3b14017c023be7b2a14aa641',
    963:'cf3524612d1c84f9155f37d69884beacb26b58a317c39890936339780f55653c',
    973:'c7ca226d46252bba10c5bf96fb7bcfecb78227cb49063d7266e06eb6f76294ce',
    **{i:'2c0ecbf0bca6b60a4aa2a00a05db181a81813ebe29739e3ba750e075450538c4'for i in range(978,983)}}
EVENT_STAGE={891:(26,1),963:(11,2),973:(16,1),**{i:(i-957,0)for i in range(978,983)},1013:(640,0),1018:(640,1)}


def event_sources(assets):
    rows=[]
    for event,sha in sorted(CAMPAIGN_EV_SHA.items()):
        require(digest((assets/f'maestro/eventdata/EV{event:04d}.bin').read_bytes())==sha,'campaign portrait event differs')
        rows.append(dict(event=event,sha256=sha,sequence=EVENT_STAGE[event][0],stage=EVENT_STAGE[event][1]))
    return rows



def portrait_dictionary(member,key):
    require(len(member)==88808,'portrait member extent differs')
    kind,size,version=struct.unpack_from('<III',member)
    require((kind,size+12,version)==(22,66808,0x1c020065)and member[66808:]==TRAILER,'portrait dictionary/trailer differs')
    values=decode_dictionary(member[:66808],required_name=f'P_CF_{key:02d}')
    require(len(values)==1,'portrait dictionary count differs');meta,image=values[0]
    require((meta['format'],meta['width'],meta['height'])==('0x2500',256,256)and image.getextrema()[3]==(0,255),'portrait base raster differs')
    return meta,image


def source_records(elf,assets,*,campaign_dialogue=False):
    from djtt_move_probe import BOOT_SHA,PSPMoveOracle,CODE_BASE
    require(digest(elf.read_bytes())==BOOT_SHA,'requires audited donor executable')
    outer=(assets/'maestro/character/FE_FIGHTER.pak').read_bytes();names=(assets/'maestro/fightername.xml').read_bytes()
    require(digest(outer)==OUTER_SHA and digest(names)==NAME_SHA,'portrait archive/name table differs')
    labels=declarations(names,'NAMELIST','FIGHTER',('NAME',));members=list(pak_entries(outer));oracle=PSPMoveOracle(elf);rows=[]
    require(tuple(oracle.word(CODE_BASE+0x2cd6f4+4*i)for i in range(22))==RIGHT_VARIANTS,'original right-variant roster set differs')
    for roster,key in (CAMPAIGN_KEYS if campaign_dialogue else KEYS).items():
        require(oracle.word(CODE_BASE+0x2cd5c8+4*roster)==key,'original roster portrait key differs')
        matches=[(at,size)for name,at,size in members if name==f'FEC_{key:02d}.gz'];require(len(matches)==1,'portrait nested archive differs')
        at,size=matches[0];packed=outer[at:at+size];raw=inflate(packed);entries=list(pak_entries(raw))
        require(len(entries)>2 and entries[2][0]==f'P_CF_{key:02d}.txd ','portrait member index/name differs')
        name,offset,length=entries[2];member=raw[offset:offset+length];meta,image=portrait_dictionary(member,key)
        row=dict(roster=roster,name=labels[roster]['NAME'],portrait_key=key,outer_sha256=OUTER_SHA,names_sha256=NAME_SHA,
            archive=f'FEC_{key:02d}.gz',archive_sha256=digest(packed),inflated_sha256=digest(raw),member=name,member_index=2,
            member_sha256=digest(member),dictionary_bytes=66808,dictionary_sha256=digest(member[:66808]),
            trailer_bytes=22000,trailer_sha256=digest(TRAILER),texture=meta,rgba_bytes=len(image.tobytes()))
        rows.append((row,image))
    return rows


def build(args):
    from djtt_move_probe import BOOT_SHA
    root=private_output(args.work);root.mkdir(parents=True,exist_ok=False);rows=[]
    expanded=getattr(args,'campaign_dialogue',False)
    for row,image in source_records(args.elf,args.assets,campaign_dialogue=expanded):
        write_once(root/f'{row["roster"]:02d}.rgba',image.tobytes());image.save(root/f'{row["roster"]:02d}.png');rows.append(row)
    value=dict(schema='djtt-story-portrait-pack-2'if expanded else 'djtt-story-portrait-pack-1',elf_sha256=BOOT_SHA,records=rows)
    if expanded:value['events']=event_sources(args.assets)
    raw=json_bytes(value)
    write_once(root/'manifest.json',raw);return dict(portraits=len(rows),manifest_sha256=digest(raw),native_launches=0)


class Portraits:
    def __init__(self,root,elf,assets,*,cap_profile=None):
        from djtt_move_probe import BOOT_SHA
        self.root=Path(root);self.assets=assets;self.images={};self.records={}
        with(self.root/'manifest.json').open('rb')as f:raw=f.read(65537)
        require(len(raw)<=65536,'portrait manifest exceeds bound')
        try:manifest=json.loads(raw)
        except (ValueError,UnicodeDecodeError)as e:raise ValueError('invalid portrait manifest')from e
        require(manifest.get('schema')in('djtt-story-portrait-pack-1','djtt-story-portrait-pack-2')and manifest.get('elf_sha256')==BOOT_SHA,'portrait image/schema differs')
        self.campaign_dialogue=manifest['schema']=='djtt-story-portrait-pack-2'
        self.events=CAMPAIGN_EV_SHA if self.campaign_dialogue else EV_SHA
        if self.campaign_dialogue:require(manifest.get('events')==event_sources(assets),'campaign portrait event declarations differ')
        expected=source_records(elf,assets,campaign_dialogue=self.campaign_dialogue)
        require(manifest.get('records')==[r for r,_ in expected],'portrait source/member metadata differs')
        for row,image in expected:
            with(self.root/f'{row["roster"]:02d}.rgba').open('rb')as f:binary=f.read(262145)
            require(binary==image.tobytes(),'portrait pixels differ from original palette/swizzle')
            self.records[row['roster']]=row;self.images[row['roster']]=image
        self.manifest_source=digest(raw);self.source=self.manifest_source;self.cap=None
        if cap_profile is not None:
            from djtt_cap_portrait import CapPortrait,POLICY
            self.cap=CapPortrait(cap_profile)
            self.source=digest(json_bytes(dict(schema='djtt-portrait-service-cap-1',base_manifest_sha256=digest(raw),
                cap_policy=POLICY,cap_profile_sha256=self.cap.profile_sha)))

    def image(self,cp,action,page,row=None):
        event=action.get('event')
        events=getattr(self,'events',EV_SHA)
        if page.get('kind')!='dialogue'or event not in events:return None
        if getattr(self,'campaign_dialogue',False):
            sequence,stage=EVENT_STAGE[event]
            require(cp is not None and cp.sequence==sequence and struct.unpack_from('<i',cp.state,0x1f4)[0]==stage,'portrait event/current stage differs')
        else:require(cp is not None and cp.sequence==640,'portrait requires source Jervis checkpoint')
        data=(self.assets/f'maestro/eventdata/EV{event:04d}.bin').read_bytes()
        require(digest(data)==events[event],'portrait dialogue source differs');ev=event_dialogue(data)
        index=page['number']-(1 if event==1013 else 0)
        require(0<=index<len(ev['pages'])and ev['pages'][index]['speaker_slot']==page['speaker'],'portrait page speaker differs')
        slot=page['speaker'];actor=ev['header_words'][3+slot]
        dynamic=actor==-2
        if dynamic:
            if event==1013:
                require(action.get('actor_selection')is True and type(row)is int,'portrait selected actor not confirmed')
                from djtt_crew_actor import selected_actor
                actor,_=selected_actor(cp.profile,row)
            else:
                require(getattr(self,'campaign_dialogue',False),'portrait current actor outside qualified event')
                stage=EVENT_STAGE[event][1]
                actor=struct.unpack_from('<b',cp.state,0x224+60*stage)[0]
        if actor==-1:
            cap=getattr(self,'cap',None)
            return cap.image(cp,source=self.source,event=event,event_sha256=events[event],speaker_slot=slot)if dynamic and cap is not None else None
        require(actor in self.records,'portrait actor outside qualified source set')
        from PIL import Image
        record=self.records[actor];image=self.images[actor].crop((3,38,131,173))
        side=slot//2
        require(not side or actor not in RIGHT_VARIANTS,'portrait right-variant asset is outside this active-speaker subset')
        if side:image=image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        pixels=image.tobytes()
        return dict(width=128,height=135,pixels=pixels,portrait=True,evidence=dict(
            schema='djtt-story-portrait-presentation-1',source_manifest_sha256=getattr(self,'manifest_source',self.source),event=event,event_sha256=events[event],
            speaker_slot=slot,side=side,crop=[3,38,131,173],mirrored=bool(side),roster=actor,name=record['name'],portrait_key=record['portrait_key'],
            archive_sha256=record['archive_sha256'],member_sha256=record['member_sha256'],rgba_sha256=digest(pixels),
            width=128,height=135,mode='Source EV crop and side mirror; native preview layout, CAP photo omitted'))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--campaign-dialogue',action='store_true',help='Version2 pack: existing SE11/16/26 and SE21..25 dialogue plus Jervis; no new campaign events')
    for name in ('elf','assets','work'):p.add_argument('--'+name,type=Path,required=True)
    print(json.dumps(build(p.parse_args()),indent=2))
