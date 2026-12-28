"""Source city map/venue artwork over the existing state-bound offer actions.

Camera/layout are reconstructed. Only current fight offers are selectable;
retail shop visibility and services are deliberately not inferred from offers.
"""
from pathlib import Path
import re
from djtt_assets import inflate,pak_entries
from djtt_frontend_assets import dictionary,require
from djtt_story_campaign import digest,json_bytes
from djtt_phone_presentation import PhonePresentation

SCHEMA='djtt-source-map-presentation-1'
ROUTE_SCHEMA='djtt-source-map-presentation-2'
MARKER_SCHEMA='djtt-source-map-presentation-3'
HUB_SCHEMA='djtt-source-hub-presentation-1'
LAYOUT=dict(canvas=[480,272],atlas=[1024,1024],city=[0,0,512,512],city_coordinates=1024,
    pin_red=[0,512,16,16],pin_green=[16,512,16,16],frame=[0,544,128,128],tape=[128,544,128,32],title=[128,576,128,16],
    photos=dict(origin=[512,0],cell=128,columns=4,rows=4))


def map_metadata(labels_raw,position_raw):
    """Source ID order indexes the coordinate table; preserve borough grouping."""
    xs=re.findall(rb'<X>([0-9]+)</X>',position_raw);ys=re.findall(rb'<Y>([0-9]+)</Y>',position_raw)
    require(len(xs)==len(ys)==29,'source map coordinate table differs')
    positions=[(int(x),int(y))for x,y in zip(xs,ys)]
    require(all(0<=x<=1024 and 0<=y<=1024 for x,y in positions),'source map coordinate outside city')
    result={};areas=re.findall(rb'<AREA>(.*?)</AREA>',labels_raw,re.S);require(len(areas)==5,'source map borough table differs')
    for index,area in enumerate(areas):
        names=re.findall(rb'<AREANAME>(.*?)</AREANAME>',area);counts=re.findall(rb'<COUNT>([0-9]+)</COUNT>',area)
        identifiers=[int(v)for v in re.findall(rb'<ID>([0-9]+)</ID>',area)]
        require(len(names)==len(counts)==1 and int(counts[0])==len(identifiers),'source map borough count differs')
        borough=names[0].decode('ascii').strip();require(0<len(borough)<64 and '\n'not in borough,'source map borough label differs')
        for identifier in identifiers:
            require(0<=identifier<29 and identifier not in result,'source map venue identity differs')
            result[identifier]=dict(venue=identifier,x=positions[identifier][0],y=positions[identifier][1],borough=borough,area=index)
    require(len(result)==28 and 26 not in result,'source map venue set differs')
    return result


class MapPresentation:
    def __init__(self,assets,*,navigation=False,markers=False):
        from PIL import Image
        require(type(markers)is bool and(not markers or navigation),'source Map markers require source navigation')
        self.markers=markers;self.navigation=navigation;self.routes=None
        if navigation:
            from djtt_map_routes import MapRoutes
            self.routes=MapRoutes(assets)
        self.assets=Path(assets);maestro=self.assets/'maestro'
        packed=(maestro/'FE_COMMON.gz').read_bytes();container=inflate(packed)
        members={name:container[o:o+n]for name,o,n in pak_entries(container)}
        require('venue_pos.xml'in members,'source map coordinates missing')
        labels=(maestro/'venue_id.xml').read_bytes();self.locations=map_metadata(labels,members['venue_pos.xml'])
        packed_venues=(maestro/'FE_VENUEPACK.gz').read_bytes();container=inflate(packed_venues)
        self.members={name:container[o:o+n]for name,o,n in pak_entries(container)}
        city_source,city=dictionary(self.members['venuemap.txd']);shell_source,shell=dictionary(self.members['FE_VENUE.txd'])
        def image(t):return Image.frombytes('RGBA',(t['width'],t['height']),t['pixels'])
        require('venuemap'in city and(city['venuemap']['width'],city['venuemap']['height'])==(512,512),'source city map extent differs')
        self.atlas=Image.new('RGBA',(1024,1024),(0,0,0,0));self.atlas.alpha_composite(image(city['venuemap']))
        selected=[('pin_red','pin_red'),('pin_green','pin_green'),('mount_portrait01','frame'),('mount_tape01','tape'),('title_CV','title')]
        for name,key in selected:
            require(name in shell,'source map shell texture missing');x,y,w,h=LAYOUT[key];require(image(shell[name]).size==(w,h),'source map shell extent differs');self.atlas.alpha_composite(image(shell[name]),(x,y))
        self.marker_images={}
        if markers:
            require('venue_icon.txd'in members,'source venue marker dictionary missing')
            marker_source,icons=dictionary(members['venue_icon.txd'])
            for venue in self.locations:
                name=f'{venue+1:02d}A_ON';require(name in icons and(icons[name]['width'],icons[name]['height'])==(32,32),'source selected venue marker differs')
                self.marker_images[venue]=icons[name]['pixels']
            require('button_move_area'in shell and image(shell['button_move_area']).size==(128,16),'source borough prompt differs')
            self.atlas.alpha_composite(image(shell['button_move_area']),(128,608))
        self.photo_cache={};self.cache={}
        self.record=dict(schema=SCHEMA,layout=LAYOUT,layout_sha256=digest(json_bytes(LAYOUT)),source=dict(common_archive_sha256=digest(packed),
            positions_sha256=digest(members['venue_pos.xml']),labels_sha256=digest(labels),venue_archive_sha256=digest(packed_venues),city=city_source,shell=shell_source),
            qualification='Source city/venue pixels and coordinate table; reconstructed camera/layout; current fight offers only, shops not implemented.')
        if navigation:self.record.update(schema=ROUTE_SCHEMA,routes=self.routes.record,layout={**LAYOUT,'photos':{**LAYOUT['photos'],'rows':8}},qualification='Source visibility/directional priorities; reconstructed static camera. Shop destinations are read-only previews.')
        if markers:
            self.record.update(schema=MARKER_SCHEMA,marker_dictionary=marker_source,
                selected_marker_textures=[dict(venue=v,name=f'{v+1:02d}A_ON',rgba_sha256=digest(self.marker_images[v]))for v in sorted(self.marker_images)],
                layout={**self.record['layout'],'selected_markers':dict(origin=[256,512],cell=32,columns=8,rows=4),'move_area':[128,608,128,16],'display':dict(focus_anchor=[137,115],selected_marker=[-24,2,48,48],photo_frame=[274,34,224,224],photo=[282,44,200,200],borough_tape=[274,232,224,32],select_control=[393,251,78,18],back_control=[379,23,92,18])},
                qualification='Source selected-destination paper logos, borough prompt and bitmap control text; reconstructed geometry/static camera. No ownership/lock-state inference; shops read-only.')
            self.record['layout_sha256']=digest(json_bytes(self.record['layout']))

    def photo(self,venue):
        if venue not in self.photo_cache:
            source,textures=dictionary(self.members[f'P_V_{venue+1:02d}A.txd']);name=f'P_V_{venue+1:02d}A'
            require(name in textures and(textures[name]['width'],textures[name]['height'])==(128,128),'source venue photo extent differs')
            self.photo_cache[venue]=textures[name]['pixels']
        return self.photo_cache[venue]

    def atlas_for(self,rows):
        from PIL import Image
        key=tuple(r['venue']for r in rows)
        if key not in self.cache:
            atlas=self.atlas.copy()
            for i,row in enumerate(rows):
                if row['kind']in(0,4):atlas.alpha_composite(Image.frombytes('RGBA',(128,128),self.photo(row['venue'])),(512+128*(i%4),128*(i//4)))
                if getattr(self,'markers',False)and row['kind']in(0,4):atlas.alpha_composite(Image.frombytes('RGBA',(32,32),self.marker_images[row['venue']]),(256+32*(i%8),512+32*(i//8)))
            self.cache[key]=atlas.tobytes()
        return self.cache[key]

    def decorate(self,value,*,area=None):
        if value['phase']!='map':return value
        rows=[]
        for option in value['options']:
            action=option['action'];kind=action['kind']
            require(kind in('venue','crib','page','automatic','shop')and(kind!='shop'or self.navigation),'source map action outside hub contract')
            row=dict(kind={'venue':0,'crib':1,'page':2,'automatic':3,'shop':4}[kind],venue=-1,x=0,y=0,borough=' ')
            if kind in('venue','shop'):
                require(action['venue']in self.locations,'source map destination lacks coordinates');row.update(self.locations[action['venue']])
            rows.append(row)
        pixels=self.atlas_for(rows)
        p=dict(schema=MARKER_SCHEMA if getattr(self,'markers',False)else ROUTE_SCHEMA if self.navigation else SCHEMA,source=digest(json_bytes(self.record)),atlas_sha256=digest(pixels),width=1024,height=1024,rows=rows)
        if self.navigation:
            require(type(area)is int and 0<=area<5,'source Map initial borough differs')
            offered={r['venue']:i for i,r in enumerate(rows)if r['kind']in(0,4)}
            require(len(offered)==sum(r['kind']in(0,4)for r in rows),'source Map duplicates a destination')
            if any(r['kind']==3 for r in rows):
                p.update(initial=0,area_shops=[0]*5)
            else:
                require(set(self.routes.shops)<=set(offered),'source Map must retain every shop destination')
                p.update(initial=offered[self.routes.shops[area]],area_shops=[offered[v]for v in self.routes.shops])
            for row in rows:
                row['area']=row.get('area',5)
                row['neighbors']=[offered.get(self.routes.target(row['venue'],d,offered))for d in ('UP','DOWN','LEFT','RIGHT')]if row['kind']in(0,4)else[None]*4
        return {**value,'presentation':p}

    def image(self,value):
        p=value['presentation'];pixels=self.atlas_for(p['rows'])
        require(p['source']==digest(json_bytes(self.record))and p['atlas_sha256']==digest(pixels),'source map presentation binding differs');return pixels


class HubPresentation:
    def __init__(self,assets,*,native_crib=False,source_typeface=False,map_navigation=False,map_markers=False,elf=None):
        require(not map_markers or source_typeface,'source Map markers require source typefaces')
        self.phone=PhonePresentation(assets,source_typeface=source_typeface,elf=elf);self.map=MapPresentation(assets,navigation=map_navigation,markers=map_markers);self.crib=None
        if native_crib:
            from djtt_crib_presentation import CribPresentation
            self.crib=CribPresentation(assets)
        self.record=dict(schema=HUB_SCHEMA,phone=self.phone.record,map=self.map.record,native_crib=self.crib.record if self.crib else None)
    def decorate(self,value,entries,**kwargs):
        area=kwargs.pop('area',None)
        if value['phase']=='map':value=self.map.decorate(value,area=area)
        elif self.crib is not None and value['phase']=='crib':value=self.crib.decorate(value)
        else:return self.phone.decorate(value,entries,**kwargs)
        return self.phone.font.bind(value)if self.phone.font is not None else value
    def typeface(self,value):return self.phone.typeface(value)
    def image(self,value):
        p=value.get('presentation')
        if p is None:return None
        if p['schema']in(SCHEMA,ROUTE_SCHEMA,MARKER_SCHEMA):return self.map.image(value)
        if self.crib is not None and p['schema']=='djtt-source-native-crib-presentation-1':return self.crib.image(value)
        return self.phone.image(value)


def map_card(value):
    p=value['presentation'];rows=value['options']
    navigation=p['schema']in(ROUTE_SCHEMA,MARKER_SCHEMA)
    require(p['schema']in(SCHEMA,ROUTE_SCHEMA,MARKER_SCHEMA)and p['width']==p['height']==1024 and 1<=len(rows)<=(32 if navigation else 16) and len(p['rows'])==len(rows),'source map card differs')
    version='DJTW3'if p['schema']==MARKER_SCHEMA else'DJTW2'if navigation else'DJTW1'
    if p['schema']==MARKER_SCHEMA:require(bool(p.get('typeface_sha256')),'source Map marker controls require the source typeface')
    raw=f'{version}\n{value["token"]}\n{len(rows)}\n'+''.join(r['label']+'\n'for r in rows)
    if navigation:raw+=str(p['initial'])+' '+ ' '.join(str(v)for v in p['area_shops'])+'\n'
    for row in p['rows']:
        require(row['kind']in range(5 if navigation else 4)and 0<=row['x']<=1024 and 0<=row['y']<=1024 and 0<len(row['borough'])<64 and '\n'not in row['borough'],'source map row differs')
        raw+=f'{row["kind"]} {row["x"]} {row["y"]}\n{row["borough"]}\n'
        if navigation:
            require(row['area']in range(6)and len(row['neighbors'])==4 and all(v is None or type(v)is int and 0<=v<len(rows)for v in row['neighbors']),'source Map neighbor row outside card')
            raw+=str(row['area'])+' '+ ' '.join(str(0 if v is None else v+1)for v in row['neighbors'])+'\n'
    from djtt_typeface import card_header
    raw+=f'1024 1024\nSHA256 {p["atlas_sha256"]}\n'+card_header(value)+value['title']+'\n'+value['subtitle']+'\n'+value['body']+'\n'
    result=raw.encode('ascii');require(len(result)<4600,'source map card exceeds native reader bound');return result


def navigation_steps(presentation,selected):
    """A shortest source-neighbor route for QA; never an ACK or game result."""
    from collections import deque
    require(presentation['schema']in(ROUTE_SCHEMA,MARKER_SCHEMA) and 0<=selected<len(presentation['rows']),'source Map QA destination differs')
    rows=presentation['rows'];start=presentation['initial']
    if rows[selected]['kind']==1:return ['Back']
    pending=deque([(start,[])]);seen={start}
    while pending:
        current,path=pending.popleft()
        if current==selected:return path
        row=rows[current]
        if row['kind']not in(0,4):continue
        options=list(zip(('Up','Down','Left','Right'),row['neighbors']))
        options.extend((('PreviousArea',presentation['area_shops'][(row['area']-1)%5]),('NextArea',presentation['area_shops'][(row['area']+1)%5])))
        for key,target in options:
            if target is not None and target not in seen:seen.add(target);pending.append((target,path+[key]))
    raise ValueError('displayed Map destination is unreachable through its source direction priorities')
