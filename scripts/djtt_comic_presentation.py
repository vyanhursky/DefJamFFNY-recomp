"""Explicit source paper panels, current/previous speakers and venue backdrop.

This decorates already-authenticated EV dialogue. Every page reconstructs both
panels, including after resume; no renderer history selects a speaker or image.
"""
from pathlib import Path
import struct
from PIL import Image
from djtt_frontend_assets import dictionary,frontend_members,pi_dictionary,require
from djtt_story import event_dialogue
from djtt_prefight_source import event_id,patch_opponent,current_stage
from djtt_story_campaign import digest,json_bytes
from djtt_typeface import Typeface

SCHEMA='djtt-source-paper-dialogue-1'
LAYOUT=dict(canvas=[480,272],atlas=[512,512],background=[0,0,256,256],paper=[256,0,256,64],
    active_portrait=[0,256,128,135],previous_portrait=[128,256,128,135],
    left_panel=[0,152,390,120],right_panel=[90,0,390,120],qualification='Source art, fonts and authored lines; reference-reconstructed geometry.')

SCROLL_SCHEMA='djtt-source-paper-dialogue-scroll-1'
SCROLL_LAYOUT={**LAYOUT,'visible_lines':5,'font_size':14,'line_advance':19,
    'left_text':[108,172],'right_text':[119,18],'inactive_tint':127,
    'scroll_step':1,'continue':'final-window-only',
    'qualification':'Source art/fonts/lines and original five-line input policy; reference-reconstructed paper/photo geometry.'}


def equivalent_dictionary(archive,members,name):
    require(name in members,'source dialogue background missing')
    entries=members[name];blobs=[archive[o:o+n]for o,n in entries]
    require(all(b==blobs[0]for b in blobs),'source dialogue background aliases differ')
    source,textures=pi_dictionary(blobs[0])
    return {**source,'member':name,'occurrences':[list(v)for v in entries],
        'identical_aliases':len(entries),'archive_sha256':digest(archive)},textures


class ComicPresentation:
    def __init__(self,assets,portraits,*,scroll=False):
        self.scroll=scroll
        self.assets=Path(assets);self.portraits=portraits;self.font=Typeface(assets)
        self.archive=(self.assets/'maestro/frontend.pak').read_bytes();self.members=frontend_members(self.archive)
        self.paper_source,paper=dictionary((self.assets/'maestro/FE_EVENT.txd').read_bytes())
        require(set(paper)=={'mount_story00'},'source dialogue paper dictionary differs');self.paper=paper['mount_story00']
        require((self.paper['width'],self.paper['height'])==(256,64),'source dialogue paper extent differs')
        self.backgrounds={}
        self.layout=SCROLL_LAYOUT if scroll else LAYOUT
        self.schema=SCROLL_SCHEMA if scroll else SCHEMA
        self.source=digest(json_bytes(dict(schema=self.schema,paper=self.paper_source,archive_sha256=digest(self.archive),
            portraits=portraits.source,typeface=self.font.record,layout=self.layout)))

    def background(self,index):
        require(type(index)is int and 0<=index<=30,'source dialogue backdrop index outside archive')
        if index not in self.backgrounds:
            name=f'EV_V_{index+1:02d}';source,textures=equivalent_dictionary(self.archive,self.members,name+'.pitd')
            require(set(textures)=={name}and(textures[name]['width'],textures[name]['height'])==(256,256),'source dialogue background extent differs')
            self.backgrounds[index]=(source,textures[name])
        return self.backgrounds[index]

    def image(self,cp,action,page,row=None):
        if page.get('kind')!='dialogue':return None
        require(cp is not None and action.get('event')==event_id(cp.state),'paper dialogue event differs from actual stage')
        event=action['event'];raw=(self.assets/f'maestro/eventdata/EV{event:04d}.bin').read_bytes();working=patch_opponent(raw,cp.state)
        require(action.get('source_event_sha256')in(None,digest(raw))and action.get('working_event_sha256')in(None,digest(working)),'paper dialogue source header differs')
        parsed=event_dialogue(working);index=page.get('source_page',page.get('dialogue_number',page['number']+1)-1)
        require(type(index)is int and 0<=index<len(parsed['pages']),'paper dialogue page outside source event')
        source_page=parsed['pages'][index];body='\n'.join(source_page['lines'][:source_page['declared_line_count']])
        require(page['speaker']==source_page['speaker_slot']and page['body']==body,'paper dialogue text/speaker differs from source')
        side=page['speaker']//2
        previous=next((i for i in range(index-1,-1,-1)if parsed['pages'][i]['speaker_slot']//2!=side),None)
        earlier=None;other=''
        if previous is not None:
            p=parsed['pages'][previous];other='\n'.join(p['lines'][:p['declared_line_count']])
            prior={**page,'source_page':previous,'speaker':p['speaker_slot'],'body':other}
            earlier=self.portraits.image(cp,action,prior,row)
        current=self.portraits.image(cp,action,page,row)
        background_index=parsed['header_words'][0]
        if background_index==-1:background_index=struct.unpack_from('<b',cp.state,0x22c+60*current_stage(cp.state))[0]
        picture=self.compose(side,background_index,current,earlier,previous,other)
        picture['evidence'].update(schema=SCROLL_SCHEMA if self.scroll else SCHEMA,source=self.source,event=event,source_page=index,
            source_event_sha256=digest(raw),working_event_sha256=digest(working),speaker_slot=page['speaker'],
            body_sha256=digest(body.encode('ascii')),previous_body_sha256=digest(picture['comic']['previous_body'].encode('ascii')))
        return picture

    def compose(self,side,background_index,current,earlier=None,previous=None,other=''):
        background_source,background=self.background(background_index)
        atlas=Image.new('RGBA',(512,512),(0,0,0,0))
        atlas.alpha_composite(Image.frombytes('RGBA',(256,256),background['pixels']))
        atlas.alpha_composite(Image.frombytes('RGBA',(256,64),self.paper['pixels']),(256,0))
        for picture,xy in((current,(0,256)),(earlier,(128,256))):
            if picture is not None:
                require(picture.get('portrait')is True and(picture['width'],picture['height'])==(128,135),'paper dialogue portrait extent differs')
                atlas.alpha_composite(Image.frombytes('RGBA',(128,135),picture['pixels']),xy)
        scroll=self.scroll;layout=SCROLL_LAYOUT if scroll else LAYOUT
        if scroll and previous is not None:other='\n'.join(other.split('\n')[-5:])
        pixels=atlas.tobytes();comic=dict(side=side,active_portrait=bool(current),previous_portrait=bool(earlier),previous_body=other,
            previous_source_page=previous,background=True,typeface_sha256=self.font.sha256,**(dict(scroll=True)if scroll else {}))
        return dict(width=512,height=512,pixels=pixels,typeface=self.font.data,comic=comic,evidence=dict(
            background_index=background_index,background=background_source,paper=self.paper_source,typeface=self.font.record,
            active_portrait=current['evidence']if current else None,previous_portrait=earlier['evidence']if earlier else None,
            previous_source_page=previous,layout=layout,rgba_sha256=digest(pixels),qualification=layout['qualification']))


def card(action,page,picture,label,subtitle):
    p=picture['comic'];other=p['previous_body'].split('\n')if p['previous_source_page']is not None else[]
    require(p['side']in(0,1)and len(other)<=8 and all(len(line)<=39 for line in other),'paper previous panel exceeds source bounds')
    version='DJTD3'if p.get('scroll')else'DJTD2'
    raw=f'{version}\n{page["token"]}\n{p["side"]} {int(p["active_portrait"])} {int(p["previous_portrait"])} {int(p["background"])}\n{action["id"]}\n{len(other)}\n'
    raw+=''.join(line+'\n'for line in other)
    raw+=f'512 512\nSHA256 {digest(picture["pixels"])}\nTYPEFACE {digest(picture["typeface"])}\n{label}\n{subtitle}\n{page["body"]}\n'
    data=raw.encode('ascii');require(len(data)<4600,'paper dialogue card exceeds native reader bound');return data


def scroll_requests(page):
    """Research-only Down keys; the renderer still owns every ACK."""
    if page.get('kind')!='dialogue':return {}
    count=len(page['body'].split('\n'));require(1<=count<=8,'source speech line count outside EV bounds')
    token=page['token']
    return {f'{token}-{i:04d}.key':f'DJTI2\n{token}\n{i}\nDown\n'.encode('ascii')for i in range(1,max(0,count-5)+1)}
