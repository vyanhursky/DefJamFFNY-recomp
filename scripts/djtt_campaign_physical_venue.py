"""Versioned physical-venue admission/plan format; not launch authorization.

Source selection, authored event and base plan stay unchanged. The native hub
and venue resolver must separately authenticate/consume these new packets.
Legacy plan and capsule formats are not widened by this module.
"""
import copy,re
from djtt_native_automatic import require
from djtt_story_campaign import digest,json_bytes
POLICY='djtt-native-physical-venue-admission-1'
OPTIONS={'djtt.red_hook':dict(frontend=34,mode=5,scene='V2BG_07R',rule_policy=0),
    'djffny.inferno':dict(frontend=24,mode=7,scene='V2BG_07A',rule_policy=1)}
BACKENDS={'djtt.red_hook':16418,'djffny.inferno':16408}
HASH=re.compile('[0-9a-f]{64}\Z')


def admission_bytes(value):
    expected={'token','capsule','profile','serial','source','authored_arena','pin','frontend','mode','key',
        'selection_kind','rule_policy','manifest','selection','checkpoint','base_plan'}
    require(isinstance(value,dict)and set(value)==expected,'physical admission fields differ')
    integers=('profile','serial','source','authored_arena','pin','frontend','mode','selection_kind','rule_policy')
    require(all(type(value[k])is int for k in integers)and 0<=value['profile']<=3 and 1<=value['serial']<=100
        and(value['source'],value['authored_arena'],value['pin'])==(6,6,24),'physical source/epoch namespace differs')
    require(all(isinstance(value[k],str)and HASH.fullmatch(value[k])for k in('token','capsule','manifest','selection','checkpoint','base_plan')),
        'physical admission digest differs')
    require(isinstance(value['key'],str),'physical key must be text')
    option=OPTIONS.get(value['key']);require(option is not None,'physical key is not qualified')
    require((value['frontend'],value['mode'],value['rule_policy'])==(option['frontend'],option['mode'],option['rule_policy'])
        and value['selection_kind']in(0,1)and(value['key']!='djffny.inferno'or value['selection_kind']==1),
        'physical rules/selection policy differs')
    return ('\n'.join(['DJPA1',value['token'],value['capsule'],f"{value['profile']} {value['serial']}",'6 6 24',
        f"{value['frontend']} {value['mode']}",value['key'],f"{value['selection_kind']} {value['rule_policy']}",
        value['manifest'],value['selection'],value['checkpoint'],value['base_plan']])+'\n').encode('ascii')


def project(base,receipt,claim,capsule,profile,manifest,*,key='djtt.red_hook',option_confirmation=None):
    from djtt_campaign_plan import plan_bytes
    require('native_player'not in base and 'compound'not in base and 'physical_venue'not in base
        and 'limb_words'in base and base['venue']==6
        and base['presentation']['authored_arena']==6 and base['presentation']['native_match_type']==21,
        'physical projection requires the original CAP one-on-one source6 placeholder plan')
    require(claim['venue']['source_id']==6 and claim['venue']['fe_id']==24 and type(claim['selection']['log_end'])is int
        and claim['selection']['log_end']>0 and claim['selection']['text']==f"[DJTT-NATIVE-HUB] SELECT source=6 pin=24 token={claim['hub_sha256']}",
        'physical projection lacks the matching original offered Map selection')
    parts=capsule.split(b'\n',2);require(len(parts)==3 and parts[0]==b'DJNH3'
        and parts[1]==digest(parts[2]).encode(),'physical projection capsule checksum differs')
    header=parts[2].splitlines();require(len(header)>3 and header[0].decode()==claim['hub_sha256']
        and header[1]==str(profile).encode(),'physical projection capsule/profile differs')
    option=OPTIONS.get(key);require(option is not None,'unregistered physical key')
    kind=0 if option_confirmation is None else 1
    if option_confirmation is not None:
        require(option_confirmation==dict(token=claim['hub_sha256'],source=6,pin=24,backend=BACKENDS[key],key=key),
            'physical option confirmation does not bind final backend/source/token')
    selected=dict(source_selection=claim['selection'],option_confirmation=option_confirmation)
    record=dict(token=claim['hub_sha256'],capsule=digest(capsule),profile=profile,serial=base['serial'],source=6,authored_arena=6,
        pin=24,frontend=option['frontend'],mode=option['mode'],key=key,selection_kind=kind,rule_policy=option['rule_policy'],
        manifest=manifest,selection=digest(json_bytes(selected)),checkpoint=base['checkpoint_sha256'],base_plan=digest(plan_bytes(base,receipt)))
    wire=admission_bytes(record);result=copy.deepcopy(base)
    result['venue']=option['frontend'];result['presentation'].update(native_arena=option['frontend'],native_match_type=option['mode'],
        native_arena_name='Red Hook Tire Co.'if key=='djtt.red_hook'else'Inferno (DJFFNY host rule override)',temporary_arena=False)
    result['physical_venue']=dict(policy=POLICY,admission=record,admission_sha256=digest(wire),base_plan=copy.deepcopy(base))
    return result,wire


def plan_bytes(plan,receipt='0'*64):
    from djtt_campaign_plan import plan_bytes as legacy
    binding=plan['physical_venue'];base=binding['base_plan'];a=binding['admission'];wire=admission_bytes(a)
    require(binding['policy']==POLICY and binding['admission_sha256']==digest(wire)
        and a['base_plan']==digest(legacy(base,receipt))and a['checkpoint']==base['checkpoint_sha256']
        and a['serial']==base['serial']and base['venue']==6 and base['presentation']['authored_arena']==6
        and 'native_player'not in base and 'compound'not in base,'physical plan admission/base binding differs')
    expected=copy.deepcopy(base);expected['venue']=a['frontend'];expected['presentation'].update(native_arena=a['frontend'],native_match_type=a['mode'],
        native_arena_name='Red Hook Tire Co.'if a['key']=='djtt.red_hook'else'Inferno (DJFFNY host rule override)',temporary_arena=False)
    require({k:v for k,v in plan.items()if k!='physical_venue'}==expected,'physical projection changed a source event/opponent/setup/health field')
    old=legacy(base,receipt).decode('ascii').splitlines();require(old[0]=='DJCG3','physical plan requires the original mapped CAP packet')
    old[0]='DJCG5';old[2]=f"{base['sequence']} {base['opponent']} {a['frontend']} {base['opponent_core']}"
    return ('\n'.join(old+[str(a['mode']),digest(wire)])+'\n').encode('ascii')
