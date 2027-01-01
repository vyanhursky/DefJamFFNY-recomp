"""Opt-in source portraits for current full-campaign dialogue.

Read the player's archive, strict member decoders and original portrait-key/R
variant table. Bind every EV file to the service hash and every displayed page
to the actual current-stage event/speaker. Character83's unexplained member
tail remains a text-only fallback; no guessed pixels or packaged EA data.
"""
from pathlib import Path
from PIL import Image
from djtt_story_campaign import digest,json_bytes
from djtt_story_rewards import read
from djtt_story import event_dialogue
from djtt_prefight_source import event_id,patch_opponent
from djtt_dialogue_binding import speaker_bindings
from djtt_portrait_catalog import source_images
from djtt_prefight_portraits import right_preview

POLICY='djtt-full-campaign-source-portraits-1'


class FullPortraits:
    def __init__(self,elf,assets,*,cap_profile=None,native_cap=None,native_cap_cache=None):
        self.assets=Path(assets);self.images={};self.records={};self.events={};self.cap=None;self.native_cap=native_cap
        self.native_cap_cache=native_cap_cache
        rows=[]
        for row,image in source_images(elf,self.assets):
            key=(row['actor'],row['right_variant']);self.records[key]=row;rows.append(row)
            if row['strict_member_qualified']:self.images[key]=image
        for path in sorted((self.assets/'maestro/eventdata').glob('EV[0-9][0-9][0-9][0-9].bin')):
            raw=path.read_bytes();event_dialogue(raw);self.events[int(path.stem[2:])]=digest(raw)
        if not self.events:raise ValueError('full portraits require original event records')
        if cap_profile is not None:
            from djtt_cap_portrait import CapPortrait
            self.cap=CapPortrait(cap_profile)
        self.source=digest(json_bytes(dict(policy=POLICY,portraits=rows,events=self.events,
            cap_profile_sha256=self.cap.profile_sha if self.cap else None,
            fallback='Unqualified character83 member remains text only')))
        self.manifest_source=self.source

    def image(self,cp,action,page,row=None):
        if page.get('kind')!='dialogue':return None
        if cp is None or action.get('event')!=event_id(cp.state):raise ValueError('portrait event differs from actual stage')
        event=action['event'];raw=(self.assets/f'maestro/eventdata/EV{event:04d}.bin').read_bytes()
        if digest(raw)!=self.events.get(event):raise ValueError('portrait event source changed')
        working=patch_opponent(raw,cp.state)
        if action.get('source_event_sha256')not in(None,digest(raw))or action.get('working_event_sha256')not in(None,digest(working)):
            raise ValueError('portrait source/working header differs from action')
        index=page.get('source_page',page.get('dialogue_number',page['number']+1)-1)
        parsed=event_dialogue(working)
        if not 0<=index<len(parsed['pages'])or parsed['pages'][index]['speaker_slot']!=page['speaker']:
            raise ValueError('portrait page/speaker differs')
        state=cp.state
        if action.get('actor_selection'):
            if type(row)is not int:raise ValueError('selected-actor portrait requires confirmed row')
            from djtt_crew_actor import commit_actor
            state=commit_actor(cp.state,cp.profile,row)
        binding=next((v for v in speaker_bindings(working,state)if v['slot']==page['speaker']),None)
        if binding is None:return None
        actor=binding['actor'];side=binding['side']
        if binding['photo']:
            if self.native_cap is not None:
                photo=self.native_cap()
                if photo is not None:
                    from djtt_native_cap_photo import dialogue_portrait
                    portrait=dialogue_portrait(photo,side,cache=self.native_cap_cache)
                    if portrait is not None:return portrait
            return self.cap.image(cp,source=self.source,event=event,event_sha256=digest(raw),speaker_slot=page['speaker'])if self.cap else None
        key=(actor,bool(side)and(actor,True)in self.images)
        record=self.records.get(key)
        if record is None:raise ValueError('portrait actor has no source declaration')
        if key not in self.images:return None
        image=self.images[key]
        if key[1]:image=right_preview(image);crop=[15,0,128,128];mirrored=False
        else:
            image=image.crop((3,38,131,173));crop=[3,38,131,173];mirrored=bool(side)
            if mirrored:image=image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        pixels=image.tobytes()
        return dict(width=128,height=135,pixels=pixels,portrait=True,evidence=dict(
            schema='djtt-full-source-portrait-1',policy=POLICY,source_manifest_sha256=self.source,
            event=event,event_sha256=digest(raw),working_event_sha256=digest(working),source_page=index,
            speaker_slot=page['speaker'],roster=actor,name=record['name'],side=side,
            right_variant=key[1],crop=crop,mirrored=mirrored,
            archive_sha256=record['archive_sha256'],member_sha256=record['member_sha256'],
            rgba_sha256=digest(pixels),width=128,height=135,
            mode='Original source crop/side binding; host preview sampling, not PSP pixel parity'))
