"""Source Crib icons/strip over a guarded, actually loaded native3D Crib."""
from pathlib import Path
from djtt_frontend_assets import dictionary,require
from djtt_story_campaign import digest,json_bytes

SCHEMA='djtt-source-native-crib-presentation-1'
LAYOUT=dict(atlas=[512,512],strip=[0,0,256,32],title=[256,0,32,16],icons=[0,64,32,32])
ICONS=('icon_crib_massages','icon_crib_map','icon_crib_options','icon_crib_exit')


class CribPresentation:
    def __init__(self,assets):
        from PIL import Image
        source,textures=dictionary((Path(assets)/'maestro/FE_SCLIB.txd').read_bytes())
        atlas=Image.new('RGBA',(512,512),(0,0,0,0))
        for name,(x,y,w,h)in [('mount_crib01',LAYOUT['strip']),('title_crib',LAYOUT['title']),*[(n,(i*32,64,32,32))for i,n in enumerate(ICONS)]]:
            require(name in textures and(textures[name]['width'],textures[name]['height'])==(w,h),'source Crib sprite extent differs')
            atlas.alpha_composite(Image.frombytes('RGBA',(w,h),textures[name]['pixels']),(x,y))
        self.pixels=atlas.tobytes();self.record=dict(schema=SCHEMA,source=source,layout=LAYOUT,icons=list(ICONS),atlas_sha256=digest(self.pixels),
            qualification='Native DJFFNY3D Crib backdrop; source PSP strip/icons, reconstructed layout. Original UI temporarily masked; camera/services remain incomplete.')

    def decorate(self,value):
        if value['phase']!='crib':return value
        rows=[]
        for option in value['options']:
            action=option['action'];kind=action['kind']
            icon=0 if kind=='messages'else 1 if kind=='map'else 2 if action==dict(kind='save',destination='campaigns')else 3 if action==dict(kind='save',destination='exit')else None
            require(icon is not None,'source Crib action outside hub contract');rows.append(icon)
        return {**value,'presentation':dict(schema=SCHEMA,source=digest(json_bytes(self.record)),atlas_sha256=digest(self.pixels),width=512,height=512,icons=rows)}

    def image(self,value):
        p=value['presentation'];require(p['source']==digest(json_bytes(self.record))and p['atlas_sha256']==digest(self.pixels),'source Crib presentation binding differs');return self.pixels


def crib_card(value):
    p=value['presentation'];rows=value['options']
    require(p['schema']==SCHEMA and 1<=len(rows)<=6 and len(p['icons'])==len(rows)and all(type(v)is int and 0<=v<=3 for v in p['icons']),'source Crib card differs')
    raw=f'DJTU1\n{value["token"]}\n{len(rows)}\n'+''.join(r['label']+'\n'for r in rows)+''.join(str(i)+'\n'for i in p['icons'])
    from djtt_typeface import card_header
    raw+=f'512 512\nSHA256 {p["atlas_sha256"]}\n'+card_header(value)+value['title']+'\n'+value['subtitle']+'\n'+value['body']+'\n'
    result=raw.encode('ascii');require(len(result)<4600,'source Crib card exceeds native reader bound');return result
