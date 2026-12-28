"""Original Story Map visibility and authored direction priorities.

Five shop destinations are always visible; fight pins are the union of cached
15x7 offered venues. Directions choose the first visible local ordinal from the
source's five priorities. No browsing operation consumes RNG or selects a fight.
"""
from pathlib import Path
import re
from djtt_assets import inflate,pak_entries
from djtt_frontend_assets import require
from djtt_story_conditions import venue_groups
from djtt_story_campaign import digest,json_bytes
from djtt_story_rewards import read

DIRECTIONS=('UP','DOWN','LEFT','RIGHT')
SCHEMA='djtt-source-story-map-routes-1'


def parse_routes(raw,groups):
    areas=re.findall(rb'<AREA>(.*?)</AREA>',raw,re.S);require(len(areas)==len(groups)==5,'source direction borough count differs')
    result=[]
    for area,group in zip(areas,groups):
        rows=re.findall(rb'<DIR>(.*?)</DIR>',area,re.S);require(len(group.members)<=len(rows)<=7,'source direction venue count differs')
        directions=[]
        for row in rows:
            targets=[]
            for name in DIRECTIONS:
                values=tuple(int(v)for v in re.findall(('<'+name+r'>(-?[0-9]+)</'+name+'>').encode(),row))
                require(len(values)==5 and all(v==-1 or 0<=v<len(group.members)for v in values),'source direction ordinal outside borough')
                targets.append(values)
            directions.append(tuple(targets))
        result.append(tuple(directions))
    return tuple(result)


class MapRoutes:
    def __init__(self,assets):
        root=Path(assets)/'maestro';labels=(root/'venue_id.xml').read_bytes();self.groups=venue_groups(labels)
        packed=(root/'FE_COMMON.gz').read_bytes();container=inflate(packed);chosen=[(o,n)for name,o,n in pak_entries(container)if name=='venue_dir_story.xml']
        require(len(chosen)==1,'source Story Map direction member ambiguous');at,length=chosen[0];raw=container[at:at+length];self.routes=parse_routes(raw,self.groups)
        self.locations={identifier:(area,index)for area,group in enumerate(self.groups)for index,(identifier,_)in enumerate(group.members)}
        require(len(self.locations)==28,'source map venue identities differ')
        self.shops=tuple(group.members[group.shop_index][0]for group in self.groups)
        self.record=dict(schema=SCHEMA,labels_sha256=digest(labels),common_sha256=digest(packed),directions_sha256=digest(raw),
            visibility='all-five-shops-plus-cached-offered-venues',navigation='first-visible-of-five-authored-priorities',
            qualification='Original idle Map visibility and direction closure; shop purchases and camera animation are separate.')
        self.source=digest(json_bytes(self.record))

    def visible(self,state):
        require(len(state)==4096,'source Map requires a full story page')
        offered=[read(state,0x40+4*i)for i in range(105)]
        require(all(v==-1 or v in self.locations for v in offered),'cached Map offer has invalid source venue')
        return frozenset(self.shops)|frozenset(v for v in offered if v!=-1)

    def target(self,venue,direction,visible):
        require(venue in self.locations and direction in DIRECTIONS,'source Map direction origin differs')
        area,index=self.locations[venue];group=self.groups[area]
        for target in self.routes[area][index][DIRECTIONS.index(direction)]:
            if target!=-1 and group.members[target][0]in visible:return group.members[target][0]
        return None
