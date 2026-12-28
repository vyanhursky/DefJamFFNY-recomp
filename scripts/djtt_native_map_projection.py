"""Project logical DJTT fight destinations onto distinct original native pins.

Map presentation and the already reviewed fight arena/rules are separate.
Several logical destinations may share a temporary fight arena. This module
never chooses a source event, refreshes offers or advances the campaign.
"""
from djtt_story_campaign import digest,json_bytes

POLICY='djtt-native-logical-destination-projection-1'
# Exact shared resource declarations use their original native Map pin.
# Club357 and The Dead End have explicit spare image/pin placeholders.
PINS=(14,1,7,11,8,18,24,3,4,21,0,13,19,10,26,25,17,20,6,2,12,16,9,15)
DECLARED_PINS=tuple(-11 if i==7 else None if i==23 else p for i,p in enumerate(PINS))
ARENAS={1:('The Foundation',2),8:('Dragon House',5),6:('The Terrordome',21),17:('Gun Hill Garage',19)}
POLICY_HASH=digest(json_bytes(dict(policy=POLICY,pins=PINS,declared_pins=DECLARED_PINS,arenas=ARENAS,map_placeholders=[7,23])))


def require(value,message):
    if not value:raise ValueError(message)


def destination(identifier,services,labels):
    require(type(identifier)is int and 0<=identifier<len(PINS),'source destination has no reviewed native fight pin')
    venue=services.venues[identifier]
    require(venue.donor_id==identifier and venue.host_frontend_id==DECLARED_PINS[identifier],
        'source/native venue declaration changed; review the Map projection')
    arena=venue.host_frontend_id if venue.host_frontend_id in ARENAS else 6
    label=labels.get(identifier)
    require(isinstance(label,str)and label,'source destination has no original display name')
    status='Native'if identifier in(1,4)else'TEMP'
    description=f'DJTT: {label} - {status}: {ARENAS[arena][0]}'
    if identifier in(7,23):description+='; Map image placeholder'
    return dict(source_id=identifier,fe_id=PINS[identifier],description=description)


def projected_venues(hub,services):
    from djtt_hub import destinations,venue_labels
    labels=venue_labels(services.args.assets);rows=[]
    for offer in destinations(hub,services):
        if offer['supported']:rows.append(destination(offer['venue'],services,labels))
    require(len({r['source_id']for r in rows})==len(rows)and len({r['fe_id']for r in rows})==len(rows),
        'logical native Map destinations or pins collide')
    return sorted(rows,key=lambda r:r['source_id'])


def preferred(venues):
    require(bool(venues),'source hub has no projected supported fight destination')
    return next((dict(v)for i in(16,4,1,18)for v in venues if v['source_id']==i),dict(venues[0]))


def verify_plan(venue,plan,services):
    """A Map pin is presentation; the typed source plan owns combat setup."""
    identifier=venue['source_id']
    require(type(identifier)is int and 0<=identifier<len(PINS),'source destination has no reviewed native fight pin')
    native=services.venues[identifier].host_frontend_id
    require(0<=identifier<len(PINS)and venue['fe_id']==PINS[identifier]and native==DECLARED_PINS[identifier],
        'native Map projection identity differs')
    arena=native if native in ARENAS else 6
    require(plan['venue']==arena and plan['presentation']['authored_arena']==identifier and
        plan['presentation']['native_match_type']==ARENAS[arena][1],
        'logical source destination differs from its reviewed physical arena/rules')
    return dict(source_id=identifier,map_pin=venue['fe_id'],fight_arena=arena,
        native_match_type=ARENAS[arena][1],policy=POLICY,policy_sha256=POLICY_HASH)
