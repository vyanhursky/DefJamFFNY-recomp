"""Private source phone artwork, reference-based PSP viewport and typed menu cards.

The original phone textures are decoded without repainting. Their arrangement
is an initial reference reconstruction, not a claim of original draw-call replay.
Presentation decorates the existing view; it cannot select offers or award cash.
"""
from pathlib import Path
from djtt_frontend_assets import dictionary,require
from djtt_story_campaign import digest,json_bytes

SCHEMA='djtt-source-phone-presentation-1'
ICON_SCHEMA='djtt-source-phone-presentation-2'
LAYOUT=dict(canvas=[480,272],atlas=[512,512],shell=[0,24,480,248],title=[4,0,192,24],
    screen=[83,64,322,154],button=[208,280,64,32],portrait=[144,280,32,32],check=[0,280,8,8],unread=[16,280,16,16],read=[40,280,16,16],signal=[64,280,64,16])


class PhonePresentation:
    def __init__(self,assets,*,source_typeface=False,elf=None):
        from PIL import Image
        from djtt_typeface import Typeface
        self.font=Typeface(assets)if source_typeface else None
        self.assets=Path(assets)
        self.sender_icons=None
        if elf is not None:
            from djtt_phone_icons import PhoneIcons
            self.sender_icons=PhoneIcons(elf,self.assets)
        raw=(self.assets/'maestro/FE_MSGCT.txd').read_bytes();source,textures=dictionary(raw)
        expected={'title_msgct':(128,16),'mount_msgct01':(256,256),'icon_g7_battery':(64,16),
                  'screen_05':(64,32),'icon_check':(8,8),'icon_e-mail01':(16,16),'icon_e-mail02':(16,16)}
        for name,size in expected.items():require(name in textures and (textures[name]['width'],textures[name]['height'])==size,'source phone texture dimensions differ: '+name)
        def image(name):
            t=textures[name];return Image.frombytes('RGBA',(t['width'],t['height']),t['pixels'])
        atlas=Image.new('RGBA',(512,512),(0,0,0,0));canvas=Image.new('RGBA',(480,272),(0,0,0,255))
        canvas.alpha_composite(image('mount_msgct01').resize((480,248),Image.Resampling.BILINEAR),(0,24))
        canvas.alpha_composite(image('title_msgct').resize((192,24),Image.Resampling.BILINEAR),(4,0));atlas.alpha_composite(canvas)
        for name,key in [('screen_05','button'),('icon_check','check'),('icon_e-mail01','unread'),('icon_e-mail02','read'),('icon_g7_battery','signal')]:
            x,y,w,h=LAYOUT[key];require(image(name).size==(w,h),'source phone atlas extent differs');atlas.alpha_composite(image(name),(x,y))
        self.atlas=atlas;self.faces={};self.face_source=None
        common=self.assets/'maestro/FE_COMMON.gz'
        if common.exists():
            from djtt_assets import inflate,pak_entries
            packed=common.read_bytes();container=inflate(packed)
            members=[container[o:o+n]for name,o,n in pak_entries(container)if name=='faceicon.txd']
            require(len(members)==1,'phone sender icon dictionary missing or duplicated')
            self.face_source,self.faces=dictionary(members[0]);self.face_source={**self.face_source,'archive_sha256':digest(packed)}
        self.pixels=atlas.tobytes();self.pixel_hash=digest(self.pixels);self.cache={None:self.pixels}
        self.record=dict(schema=SCHEMA,source=source,faces=self.face_source,layout=LAYOUT,layout_sha256=digest(json_bytes(LAYOUT)),
            textures=[{k:t[k]for k in('name','width','height','native_sha256','rgba_sha256')}for name in sorted(expected)for t in[textures[name]]],
            atlas_sha256=self.pixel_hash,qualification='Source pixels; reference-reconstructed geometry; native fallback text font.')

        if self.font is not None:self.record['typeface']=self.font.record
        if self.sender_icons is not None:
            self.record.update(schema=ICON_SCHEMA,sender_icons=self.sender_icons.record)

    def typeface(self,value):return self.font.image(value)if self.font is not None else None

    def decorate(self,value,entries,*,message=None,page=0):
        if value['phase']not in('messages','message'):return value
        by_id={r['id']:r for r in entries};rows=[]
        for option in value['options']:
            action=option['action']
            if action['kind']=='message':
                row=by_id[action['id']];left,right,read=row['sender_name'],row['subject'],int(row['read'])
            else:left,right,read=option['label'],'',-1
            require(len(left)<64 and len(right)<64 and '\n'not in left+right,'source phone row exceeds bounds')
            rows.append(dict(left=left,right=right,read=read,required=bool(action['kind']=='message'and by_id[action['id']]['flag']==2)))
        sender=by_id[message]['sender']if value['phase']=='message'else None
        face=(self.sender_icons.face(sender)if self.sender_icons is not None else f'FI_{sender:02d}')if sender is not None else None
        if face not in self.faces:face=None
        if face not in self.cache:
            from PIL import Image
            t=self.faces[face];require(t['width']==t['height']==32,'phone sender icon extent differs')
            atlas=self.atlas.copy();atlas.alpha_composite(Image.frombytes('RGBA',(32,32),t['pixels']),(144,280));self.cache[face]=atlas.tobytes()
        pixels=self.cache[face]
        value={**value,'presentation':dict(schema=SCHEMA,mode=1 if value['phase']=='messages'else 2,source=digest(json_bytes(self.record)),
            atlas_sha256=digest(pixels),width=512,height=512,message_count=len(entries),rows=rows,portrait=bool(face),face=face,
            position=next((i+1 for i,r in enumerate(entries)if r['id']==message),0)if value['phase']=='message'else 0,page=page)}
        return self.font.bind(value)if self.font is not None else value

    def image(self,value):
        p=value.get('presentation')
        if p is None:return None
        pixels=self.cache.get(p['face'])
        require(p['source']==digest(json_bytes(self.record)) and pixels is not None and p['atlas_sha256']==digest(pixels),'phone presentation binding differs')
        return pixels


def card(value):
    from djtt_tutorial_ui import card as legacy
    p=value.get('presentation')
    if p is None:return legacy(value)
    if p.get('schema')=='djtt-source-native-crib-presentation-1':
        from djtt_crib_presentation import crib_card
        return crib_card(value)
    if p.get('schema')in('djtt-source-map-presentation-1','djtt-source-map-presentation-2','djtt-source-map-presentation-3'):
        from djtt_map_presentation import map_card
        return map_card(value)
    require(p['schema']==SCHEMA and p['mode']in(1,2) and p['width']==p['height']==512,'phone card presentation differs')
    rows=value['options'];require(1<=len(rows)<=16 and len(p['rows'])==len(rows) and 0<=p['message_count']<=171,'phone card row/count differs')
    header=f'DJTP1\n{value["token"]}\n{p["mode"]}\n{len(rows)}\n'+''.join(o['label']+'\n'for o in rows)+f'{p["message_count"]} {p["position"]} {int(p["portrait"])}\n'
    for row in p['rows']:
        require(row['read']in(-1,0,1) and len(row['left'])<64 and len(row['right'])<64 and '\n'not in row['left']+row['right'],'phone cell exceeds bound')
        header+=({-1:'n',0:'u',1:'r'}[row['read']])+'\n'+row['left']+'\n'+row['right']+'\n'
    header+=f'512 512\nSHA256 {p["atlas_sha256"]}\n'
    from djtt_typeface import card_header
    raw=(header+card_header(value)+value['title']+'\n'+value['subtitle']+'\n'+value['body']+'\n').encode('ascii')
    require(len(raw)<4600,'phone card exceeds native reader bound');return raw


def accepted_action(value,trace,ack):
    from djtt_tutorial_ui import accepted_action as legacy
    if value.get('presentation')is None:return legacy(value,trace,ack)
    token=value['token'];require(trace.pages and trace.pages[-1]==token and trace.acks and trace.acks[-1]==token,'phone view was not drawn and confirmed')
    rows=[r for t,r in trace.menus if t==token]
    require(len(rows)==1 and 0<=rows[0]<len(value['options']),'phone renderer row differs')
    index=rows[0];require(ack==f'DJTA4\n{token}\n{index}\n'.encode('ascii'),'phone menu acknowledgment differs')
    if value['presentation']['schema']in('djtt-source-map-presentation-2','djtt-source-map-presentation-3'):
        positions=[r for t,r in trace.map_positions if t==token]
        require(positions and positions[0]==value['presentation']['initial']and positions[-1]==index and all(0<=r<len(value['options'])for r in positions),'Map destination was not drawn before its acknowledgment')
        markers=[r for t,r in getattr(trace,'map_markers',[])if t==token]
        expected=[r for r in positions if value['presentation']['rows'][r]['kind']in(0,4)]if value['presentation']['schema']=='djtt-source-map-presentation-3'else[]
        require(markers==expected,'Map selected venue marker was not drawn before acknowledgment')
    return value['options'][index]['action']
