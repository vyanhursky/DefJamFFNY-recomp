"""Source-bound preview of SE635's three omitted pre-fight conversations.

Cursors1/2 are synthetic presentation contexts, not completed fights. This
service is deliberately separate from the campaign's frontend-action policy.
"""
from dataclasses import dataclass
from pathlib import Path
import struct
from djtt_assets import inflate,pak_entries
from djtt_narration_assets import decode_dictionary
from djtt_story import event_dialogue
from djtt_story_campaign import digest,json_bytes
from djtt_story_portraits import Portraits,OUTER_SHA
from djtt_prefight_source import patch_opponent

POLICY='djtt-se635-prefight-preview-1'
EVENTS={0:(1062,55,22,'e0f672f07321ff3d72679aded4314e9d23f982710886c3a508903bf67f7ece14'),
        1:(1063,13,26,'bc87b23bdb3c4c5107ee5a7ea75920be56209e6c6c0e1e8b57d27ac6fff0ebc0'),2:(1064,21,11,'aa5a870d6147f0fe4091c67fe3e54979ddc574e51c3498c325e98ef97e16c1a8')}


def require(ok,message):
    if not ok:raise ValueError(message)


def right_preview(image):
    from PIL import Image
    require(image.mode=='RGBA'and image.size==(128,128),'right portrait requires measured128x128 RGBA source raster')
    # Original45498, mode6/variant1: U=30/256..1,V=0..1 with no mirror.
    # Source width128 makes that exact crop15..128. Point sampling is a host
    # preview choice; original PSP pixel/sampler parity is not claimed.
    return image.crop((15,0,128,128)).resize((128,135),Image.Resampling.NEAREST)


@dataclass(frozen=True)
class PreviewContext:
    sequence:int
    state:bytes
    profile:bytes
    sources:dict


def view_context(cp,stage):
    require(cp.sequence==635 and len(cp.state)==4096 and cp.state[0x219]==3 and type(stage)is int and stage in EVENTS,'requires one of three compound preview cursors')
    state=bytearray(cp.state);struct.pack_into('<i',state,0x1f4,stage)
    return PreviewContext(cp.sequence,bytes(state),cp.profile,dict(cp.sources))


class CompoundPrefight:
    def __init__(self,root,elf,assets,*,cap_profile=None):
        self.base=Portraits(root,elf,assets,cap_profile=cap_profile);self.assets=assets;self.images={};self.right={};self.events={}
        outer=(assets/'maestro/character/FE_FIGHTER.pak').read_bytes();require(digest(outer)==OUTER_SHA,'pre-fight portrait archive differs')
        entries={name:(at,size)for name,at,size in pak_entries(outer)}
        for stage,(event,actor,key,sha)in EVENTS.items():
            raw=(assets/f'maestro/eventdata/EV{event:04d}.bin').read_bytes();require(digest(raw)==sha,'compound pre-fight event differs')
            parsed=event_dialogue(raw);require(parsed['header_words'][3:7]==[-2,-1,actor,-1]and len(parsed['pages'])==(2 if stage==1 else 3),'compound pre-fight actors/page count differs')
            self.events[stage]=(raw,parsed)
            name=f'FEC_{key}.gz';at,size=entries[name];packed=outer[at:at+size];nested=inflate(packed)
            base=self.base.records[actor];require(digest(packed)==base['archive_sha256']and digest(nested)==base['inflated_sha256'],'pre-fight source archive differs from base pack')
            member,offset,length=list(pak_entries(nested))[3];require(member==f'P_CF_{key:02d}R.txd 'and length==17656,'right portrait member index/name/size differs')
            source=nested[offset:offset+length];values=decode_dictionary(source,required_name=f'P_CF_{key:02d}R');require(len(values)==1,'right portrait count differs')
            meta,image=values[0];require((meta['format'],image.size,image.getextrema()[3])==('0x2500',(128,128),(0,255)),'right portrait raster differs')
            self.images[actor]=right_preview(image)
            self.right[actor]=dict(roster=actor,portrait_key=key,archive_sha256=digest(packed),member=member,member_index=3,
                member_sha256=digest(source),source_texture=meta,source_rgba_sha256=digest(image.tobytes()))
        self.source=digest(json_bytes(dict(policy=POLICY,base_portrait_source=self.base.source,
            events=[dict(stage=s,event=EVENTS[s][0],sha256=EVENTS[s][3])for s in EVENTS],right_portraits=list(self.right.values()))))

    def pages(self,cp):
        from djtt_campaign_expanded import validate
        validate(cp);require(cp.sequence==635,'pre-fight preview requires source-pinned SE635')
        pages=[]
        for stage,(event,actor,key,sha)in EVENTS.items():
            ctx=view_context(cp,stage);require(struct.unpack_from('<b',ctx.state,0x228+60*stage)[0]==actor,'compound resolved opponent differs')
            require(struct.unpack_from('<h',ctx.state,0x22a+60*stage)[0]==event,'compound event binding differs')
            raw,parsed=self.events[stage];working=patch_opponent(raw,ctx.state,0);require(working==raw,'registered compound event unexpectedly needs a placeholder patch')
            for number,page in enumerate(parsed['pages']):
                item=dict(stage=stage,event=event,number=number,speaker=page['speaker_slot'],body='\n'.join(page['lines'][:page['declared_line_count']]),
                    source_event_sha256=sha,working_event_sha256=digest(working),synthetic_cursor=True)
                item['token']=digest(json_bytes(dict(policy=POLICY,source=self.source,context_sha256=digest(ctx.state+ctx.profile),page=item)))
                pages.append((ctx,item))
        return pages

    def image(self,ctx,page):
        stage=page['stage'];event,opponent,key,sha=EVENTS[stage]
        require(ctx.sequence==635 and struct.unpack_from('<i',ctx.state,0x1f4)[0]==stage and page['event']==event,'pre-fight preview event/context differs')
        parsed=self.events[stage][1];number=page['number'];slot=page['speaker']
        require(0<=number<len(parsed['pages'])and parsed['pages'][number]['speaker_slot']==slot,'pre-fight speaker differs')
        actor=parsed['header_words'][3+slot]
        if actor==-2:
            require(struct.unpack_from('<b',ctx.state,0x224+60*stage)[0]==-1,'compound current actor differs from qualified CAP path')
            if self.base.cap is None:return None
            return self.base.cap.image(ctx,source=self.source,event=event,event_sha256=sha,speaker_slot=slot)
        require(actor==opponent and slot==2 and actor in self.images,'pre-fight right speaker differs')
        pixels=self.images[actor].tobytes();record=self.right[actor]
        return dict(width=128,height=135,pixels=pixels,portrait=True,evidence=dict(
            schema='djtt-prefight-right-portrait-1',source_service_sha256=self.source,policy=POLICY,event=event,event_sha256=sha,
            stage=stage,speaker_slot=slot,name=self.base.records[actor]['name'],side=1,right_variant=True,mirrored=False,
            crop=[15,0,128,128],uv_float32_bits=[0x3df00000,0,0x3f800000,0x3f800000],
            rgba_sha256=digest(pixels),width=128,height=135,**record,
            sampling='Original mode6/R UV crop; point-sampled preview, not PSP pixel parity'))
