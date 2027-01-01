#!/usr/bin/env python3
"""Private source portrait catalog and pre-fight presentation readiness audit.

This does not create a runtime portrait pack, resolve dynamic actors, admit
campaign events or establish PSP/native pixel parity. Source images and reports
must stay outside Git. Unexplained member tails are recorded, never accepted
by the runtime's strict standard portrait decoder.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct
from djtt_animation import private_output
from djtt_assets import inflate,pak_entries
from djtt_narration_assets import decode_dictionary
from djtt_prefight_probe import inventory
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_identity import declarations
from djtt_story_portraits import OUTER_SHA,NAME_SHA,RIGHT_VARIANTS,portrait_dictionary


def require(ok,message):
    if not ok:raise ValueError(message)


def actor_kind(actor):
    if actor==-2:return 'current-actor'
    if actor==100:return 'opponent-placeholder'
    if 0<=actor<68:return 'fixed-roster'
    if actor in(82,83):return 'direct-key-story-character'
    return 'unsupported'


def source_images(elf,assets):
    from djtt_move_probe import PSPMoveOracle,CODE_BASE
    oracle=PSPMoveOracle(elf)
    outer=(assets/'maestro/character/FE_FIGHTER.pak').read_bytes();names=(assets/'maestro/fightername.xml').read_bytes()
    require(digest(outer)==OUTER_SHA and digest(names)==NAME_SHA,'source portrait archive/names differ')
    labels=declarations(names,'NAMELIST','FIGHTER',('NAME',));require(len(labels)==68,'source roster labels differ')
    require(tuple(oracle.word(CODE_BASE+0x2cd6f4+4*i)for i in range(22))==RIGHT_VARIANTS,'source right-variant set differs')
    archives={name:(at,size)for name,at,size in pak_entries(outer)}
    for actor in(*range(68),82,83):
        key=actor if actor in(82,83)else oracle.word(CODE_BASE+0x2cd5c8+4*actor)
        archive=f'FEC_{key:02d}.gz';at,size=archives[archive];packed=outer[at:at+size];nested=inflate(packed);entries=list(pak_entries(nested))
        for variant in(False,True)if actor in RIGHT_VARIANTS else(False,):
            index=(0 if actor in(82,83)else 2)+int(variant);name,offset,length=entries[index]
            texture=f'P_CF_{key:02d}'+('R'if variant else'')
            require(name==texture+'.txd ','source member index/name differs');raw=nested[offset:offset+length]
            kind,size,version=struct.unpack_from('<III',raw);end=size+12
            require((kind,version)==(22,0x1c020065)and end<=len(raw),'source dictionary extent differs')
            values=decode_dictionary(raw[:end],required_name=texture);require(len(values)==1,'source dictionary texture count differs')
            meta,image=values[0];require(meta['format']=='0x2500'and image.getextrema()[3]==(0,255),'source raster format/alpha differs')
            strict=False;explanation=None
            if variant:
                require(len(raw)==17656 and end==len(raw)and image.size==(128,128),'measured R extent/raster differs');strict=True
            elif actor!=83:
                strict_meta,strict_image=portrait_dictionary(raw,key)
                require(strict_meta==meta and strict_image.tobytes()==image.tobytes(),'strict standard decoder differs');strict=True
            else:
                # The source83 member contains an extra108,272 bytes with
                # nonzero content. Decode its declared base dictionary for
                # inspection, retain the complete tail hash, refuse runtime use.
                require(len(raw)==175080 and end==66808 and image.size==(256,256),'story83 member/base extent differs')
                explanation='Nonzero108272-byte member tail remains unexplained; base dictionary preview only.'
            row=dict(actor=actor,name=labels[actor]['NAME']if actor<68 else f'Story character {actor}',
                portrait_key=key,right_variant=variant,archive=archive,archive_sha256=digest(packed),inflated_sha256=digest(nested),
                member=name,member_index=index,member_bytes=len(raw),member_sha256=digest(raw),dictionary_bytes=end,
                dictionary_sha256=digest(raw[:end]),tail_bytes=len(raw)-end,tail_sha256=digest(raw[end:]),
                tail_nonzero_bytes=sum(v!=0 for v in raw[end:]),texture=meta,strict_member_qualified=strict,
                unqualified_reason=explanation)
            yield row,image


def run(args):
    from PIL import Image,ImageDraw
    root=private_output(args.work);root.mkdir(parents=True,exist_ok=False)
    images=list(source_images(args.elf,args.assets));rows=[r for r,_ in images];catalog=inventory(args.assets)
    roles=Counter();actors=Counter();unknown=[]
    for event in catalog['events']:
        for slot in event['speaker_slots']:
            actor=event['actors'][slot];kind=actor_kind(actor);roles[kind]+=1;actors[actor]+=1
            if kind=='unsupported':unknown.append(dict(event=event['event'],speaker_slot=slot,actor=actor))
    # A full-source catalog is not permission to show all of these actors in
    # the bounded runtime service. Existing17-person packs stay unchanged.
    report=dict(schema='djtt-source-portrait-catalog-1',elf_sha256=digest(args.elf.read_bytes()),outer_sha256=OUTER_SHA,
        portraits=rows,portrait_count=len(rows),standard_count=sum(not r['right_variant']for r in rows),
        right_count=sum(r['right_variant']for r in rows),strict_member_count=sum(r['strict_member_qualified']for r in rows),
        source_fight_stages=catalog['fight_stages'],source_events=catalog['unique_events'],source_pages=catalog['total_pages'],
        active_speaker_roles=dict(roles),active_actors=dict(actors),unsupported_active_speakers=unknown,
        unselected_special_asset='FEC_83.gz also stores P_CF_83R at member1, but original right-variant table does not select83.',
        native_launches=0,new_fights=0,new_credit=0,
        scope='Source-reference and pixel-decoding census only. No runtime pack or event admission, dynamic actor/RNG resolution, campaign reachability or presentation parity.')
    write_once(root/'result.json',json_bytes(report))
    if args.contact_sheet:
        width=8*180;height=((len(images)+7)//8)*176+40
        sheet=Image.new('RGBA',(width,height),(22,25,28,255));draw=ImageDraw.Draw(sheet)
        draw.text((12,10),'SOURCE PORTRAIT CATALOG / NOT A NATIVE SCREENSHOT',fill=(255,210,120,255))
        for index,(row,image)in enumerate(images):
            x=index%8*180;y=index//8*176+36
            preview=image.crop((15,0,128,128)).resize((128,135),Image.Resampling.NEAREST)if row['right_variant']else image.crop((3,38,131,173))
            sheet.alpha_composite(preview,(x+20,y));label=f"{row['actor']:02d} {row['name']} {'R'if row['right_variant']else'L'}"
            draw.text((x+7,y+138),label,fill=(240,240,240,255))
            if not row['strict_member_qualified']:draw.text((x+7,y+154),'TAIL UNQUALIFIED',fill=(255,150,100,255))
        sheet.convert('RGB').save(root/'source-catalog.jpg',quality=90)
    return {key:report[key]for key in('portrait_count','standard_count','right_count','strict_member_count','active_speaker_roles','unsupported_active_speakers','native_launches','new_credit')}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in('elf','assets','work'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--contact-sheet',action='store_true',help='Private source-asset overview, explicitly not a native screenshot')
    print(json.dumps(run(parser.parse_args()),indent=2))
