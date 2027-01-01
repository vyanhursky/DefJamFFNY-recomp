"""Explicit stock native crew stats and proportional campaign-health conversion.

Host combat stays native. Normalizing HP preserves a fraction of the donor
actor's own capacity; it does not establish equal damage or stat tuning.
"""
import math
from pathlib import Path
import struct
from djtt_story_rewards import f32
from djtt_story_campaign import digest

POLICY='djtt-stock-crew-actor-percent-health-1'
WPAR_SHA='f81f89f25d8a7d39a425dc45aead5858be03590873d360d78b65f53e24aa1ed4'
GAMECORE_SHA='995336a6bed1f3a989e80972018013456475c9ce171416ecb163b143dbc2f2fa'
# Donor roster -> (native frontend, native core, native model, stock endurance).
PINS={27:(0,62,'V2IP_003A',5),46:(76,63,'V2IP_001A',9),57:(71,64,'V2IP_002A',5),
    21:(17,16,'V2IP_106A',8),13:(20,34,'V2IP_121A',5),18:(11,37,'V2IP_127A',5),
    52:(12,19,'V2IP_125A',9),54:(6,70,'V2IP_018A',7),55:(32,28,'V2IP_130A',7),
    58:(9,61,'V2IP_011A',6),63:(7,22,'V2IP_112A',9)}


def initialized_health(endurance,scale,ratio):
    if (type(endurance)is not int or not 0<=endurance<=15 or scale not in (f32(.8),1.)
            or not math.isfinite(ratio)or not 0<ratio<=1):
        raise ValueError('outside qualified crew health initializer inputs')
    # Original1A4F30 stores max but retains its unrounded x87 value for current.
    unrounded=endurance*(scale*16.)+176.
    maximum=f32(unrounded);current=f32(unrounded*ratio)
    return current,maximum,current,f32(current/maximum),maximum


def normalize_health(current,native_maximum,donor_maximum):
    if (any(type(v)not in (int,float)or not math.isfinite(v)for v in (current,native_maximum,donor_maximum))
            or native_maximum<=0 or donor_maximum<=0 or not 0<=current<=native_maximum):
        raise ValueError('health conversion requires finite in-range HP and positive capacities')
    return f32(f32(current/native_maximum)*donor_maximum)


def mounted_source(root):
    root=Path(root).resolve(strict=True)
    paths={'motion/main_all.dat':WPAR_SHA,'assets/gamecore.xml':GAMECORE_SHA}
    rows=[]
    for relative,expected in paths.items():
        path=root/relative;actual=digest(path.read_bytes())
        if actual!=expected:raise ValueError('mounted native crew stock source differs: '+relative)
        rows.append(dict(relative=relative,path=str(path.resolve(strict=True)),sha256=actual))
    return dict(policy=POLICY,root=str(root),files=rows)


def native_source(host,roster,fighter):
    from djtt_assets import chunks
    if roster not in PINS:raise ValueError('crew actor is outside native stock registration')
    front,core,model,endurance=PINS[roster]
    if (fighter.host_frontend_id,fighter.core,fighter.model)!=(front,core,model):raise ValueError('crew actor native declaration differs')
    raw=(Path(host)/'motion/main_all.dat').read_bytes();gamecore=(Path(host)/'assets/gamecore.xml').read_bytes()
    if digest(raw)!=WPAR_SHA or digest(gamecore)!=GAMECORE_SHA:raise ValueError('requires audited stock native actor and health tables')
    wpars=[payload for _,tag,payload in chunks(raw)if tag==b'WPAR']
    if len(wpars)!=141 or any(len(p)!=64 for p in wpars)or wpars[core][11]>>4!=endurance:
        raise ValueError('native WPAR endurance table differs from original decoder')
    return dict(policy=POLICY,frontend=front,core=core,model=model,donor_roster=roster,endurance=endurance,
        native_wpar_sha256=WPAR_SHA,native_gamecore_sha256=GAMECORE_SHA,scale_word=0x3f4ccccd)


def validated_player(plan):
    p=plan.get('native_player')
    if not isinstance(p,dict):raise ValueError('crew packet requires typed player metadata')
    roster=p.get('donor_roster');pin=PINS.get(roster)if type(roster)is int else None
    if (pin is None or any(type(p.get(k))is not int for k in ('frontend','core','endurance','scale_word')) or p.get('policy')!=POLICY or
            tuple(p.get(k)for k in ('frontend','core','model','endurance'))!=pin or
            p.get('native_wpar_sha256')!=WPAR_SHA or p.get('native_gamecore_sha256')!=GAMECORE_SHA or p.get('scale_word')!=0x3f4ccccd or
            type(p.get('health_slot'))is not int or not 1<=p['health_slot']<=15 or
            type(p.get('donor_capacity'))is not int or not 0<=p['donor_capacity']<=0xffffffff or
            (plan.get('sequence'),plan.get('opponent'),plan.get('opponent_core'),plan.get('venue'))!=(640,61,67,6)):
        raise ValueError('crew packet native source, identity or slot differs')
    capacity=struct.unpack('<f',struct.pack('<I',p['donor_capacity']))[0]
    if not math.isfinite(capacity)or not 176<=capacity<=512:raise ValueError('crew donor capacity outside qualified bounds')
    return p
