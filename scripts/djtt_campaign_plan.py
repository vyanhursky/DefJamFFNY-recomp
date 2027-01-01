"""Typed offered-event preparation and native configuration, independent of UI.

Version 2 uses explicit donor/host identity maps and bounded policy registration.
An event being offered is not evidence that its native combat is supported.
"""
from dataclasses import asdict,dataclass,replace
import math
import struct
from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_story_conditions import ConditionRandom,condition_table,select_conditions
from djtt_story_notifications import update_notifications,profile_conditions
from djtt_story_match import match_plan
from djtt_story_opponents import resolve_opponents
from djtt_story_rewards import read,write,f32
from djtt_story_identity import declarations,fighter_identities,venue_identities
import djtt_campaign_limb as limb


@dataclass(frozen=True)
class EventPolicy:
    sequence:int
    roster:int
    venue:int
    fights:int
    health:float
    completion:str


POLICIES={p.sequence:p for p in (
    EventPolicy(1,40,6,0,1.,'opening-loss'),
    EventPolicy(1169,38,4,1,1.,'opening-loss'),
    EventPolicy(1170,2,4,2,f32(f32(114.4)/176.),'offered-bless-loss'))}


def identity_maps(assets,host,match):
    fighters=fighter_identities(declarations((assets/'fighter.xml').read_bytes(),'fighterlist','fighter',('name','coreID','model')),
        declarations((host/'fighter.xml').read_bytes(),'fighterlist','fighter',('name','coreID','model','ID')),match.roster)
    venues=venue_identities(declarations((assets/'venue.xml').read_bytes(),'venuelist','venue',('filename',)),
        declarations((host/'venue.xml').read_bytes(),'venuelist','venue',('filename','ID','feID')),match.venue_map)
    return fighters,venues


def normal_rule_record(sequence,data):
    """Conservative native setup tuple; field18 also selects battle intros.

    The historical rule-filter name does not identify all fields as combat
    rules. Nonzero intros/other setup values require separate admission.
    """
    return (len(data)==276 and data[9]==1 and read(data,12)==1
            and (read(data,25,'b'),read(data,36,'b'),read(data,37,'b'))==(0,0,-1))


def prepare_offer(completed,target,venue,assets,match,notifier,selector,refresh_limit=8,*,selection_pages=False):
    completed.validate()
    if completed.phase!='complete' or not 0<=target<1270 or not 1<=refresh_limit<=8:
        raise ValueError('requires completed parent and bounded offer request')
    area=read(completed.profile,0xd,'B')
    if area>4:raise ValueError('unsupported campaign area')
    m=assets/'maestro';messages=(m/f'arisedata/msg{area}.bin').read_bytes()
    table=(m/f'arisedata/evt{area}.bin').read_bytes()
    rng=ConditionRandom(completed.rng_words,completed.rng_front,completed.rng_rear);rng.draws=completed.rng_draws
    s,p=completed.state,completed.profile
    notification=notifier.update(s,p,messages,tuple(rng.words),front=rng.front,rear=rng.rear)
    s,p=update_notifications(s,p,messages,notifier.groups,rng)
    condition=profile_conditions(p,selector.groups);refreshes=[]
    for _ in range(refresh_limit):
        extra=dict(story_page=s) if selection_pages else {}
        proof=selector.select(table,condition,tuple(rng.words),completed.sequence,exclusions=(-1,-1),front=rng.front,rear=rng.rear,**extra)
        selection=select_conditions(condition_table(table),condition,rng,completed.sequence)
        if selection!=proof['selection']:raise AssertionError('offered selection differs from original')
        if selection_pages:
            from djtt_campaign_automatic import selected_story_page
            from djtt_story_selection_probe import TABLE
            s=selected_story_page(s,selection)
            original=bytearray(s);write(original,0x204,TABLE)
            if digest(original)!=proof['state_sha256']:raise AssertionError('ordinary original full story page differs')
        refreshes.append(proof)
        if selection['automatic']:raise ValueError('automatic event dispatch needs its own frontend policy')
        if target in selection['candidates']:break
    else:raise ValueError('requested event not offered within bounded refresh policy')
    index=selection['candidates'].index(target)
    if venue not in selection['venues'][index]:raise ValueError('requested venue is not offered')
    sequence=(m/f'arisedata/se{target:04d}.bin').read_bytes()
    s=bytearray(s);write(s,0,target);write(s,0x1f4,0);s[0x210:0x324]=sequence;s=bytes(s)
    opponents=match.resolve(s,p,tuple(rng.words),front=rng.front,rear=rng.rear)
    s=resolve_opponents(s,p,match.pools,rng,match.bases);s=match.fill_venue(s,venue)
    setup=match.configure_pages(s,p,tuple(rng.words),selected_venue=venue,front=rng.front,rear=rng.rear)
    plan=match_plan(s,p,match.roster)
    f=bytearray(completed.frontend);write(f,0x18,plan.core_ids[0]);write(f,0x1c,plan.roster_ids[1]);write(f,0x70,-1)
    context=dict(notifications=notification,refreshes=refreshes,opponents=opponents,setup=setup,plan=asdict(plan),
        scheduler='At most eight explicit research refreshes; no original asynchronous map UI claim.')
    if selection_pages:context['full_selector_pages_checked']=True
    sources={**completed.sources,'parent_checkpoint':digest(encode(completed)),
        f'offered_sequence_{target}':digest(sequence),f'offered_context_{target}':digest(json_bytes(context))}
    if target==1170:
        # Preserve the established Bless policy's named source bindings.
        sources.update(third_sequence=digest(sequence),third_preparation=digest(json_bytes(context)))
    cp=replace(completed,sequence=target,phase='awaiting_result',state=s,profile=p,frontend=bytes(f),
        rng_words=tuple(rng.words),rng_front=rng.front,rng_rear=rng.rear,rng_draws=rng.draws,
        sources=sources,receipts=(),earnings_receipt=None)
    cp.validate();return cp,context


def native_plan(cp,serial,match,fighters,venues):
    cp.validate();policy=POLICIES.get(cp.sequence)
    if policy is None or cp.phase!='awaiting_result' or not 1<=serial<=100:
        raise ValueError('native event policy is not registered')
    plan=match_plan(cp.state,cp.profile,match.roster)
    if (plan.roster_ids!=(-1,policy.roster) or plan.core_ids[0]!=86 or plan.venue_id!=policy.venue
        or plan.mode!=2 or cp.state[0x219]!=1 or read(cp.profile,0x14,'H')!=policy.fights
        or read(cp.profile,0x16,'H')!=0 or plan.health_ratio!=policy.health
        or plan.limb_health!=(50.,)*5 or read(cp.profile,0x90,'f')!=176):
        raise ValueError('native event differs from its qualified CAP/health/match policy')
    fighter,arena=fighters[policy.roster],venues[policy.venue]
    if fighter.host_frontend_id is None or arena.host_frontend_id is None or fighter.core!=plan.core_ids[1]:
        raise ValueError('native fighter or venue is missing')
    ratio=struct.unpack('<I',struct.pack('<f',plan.health_ratio))[0]
    return dict(serial=serial,sequence=cp.sequence,opponent=fighter.host_frontend_id,
        opponent_core=fighter.core,venue=arena.host_frontend_id,health_ratio=ratio,
        checkpoint_sha256=digest(encode(cp)))


def plan_bytes(plan,receipt='0'*64):
    if 'physical_venue'in plan:raise ValueError('physical venue requires the explicit DJCG5 producer')
    if plan.get('unreleased_prefight'):raise ValueError('unconfirmed pre-fight cannot publish a physical match packet')
    if any(len(v)!=64 or any(c not in '0123456789abcdef'for c in v)for v in (receipt,plan['checkpoint_sha256'])):
        raise ValueError('plan requires canonical source/checkpoint digests')
    n,event,opponent,venue,core,ratio=(plan[k]for k in ('serial','sequence','opponent','venue','opponent_core','health_ratio'))
    value=struct.unpack('<f',struct.pack('<I',ratio))[0]
    if (not 1<=n<=100 or not 0<=event<1270 or not 0<=opponent<157 or opponent==99
        or not 0<=venue<=31 or not 0<=core<191 or not math.isfinite(value) or not 0<value<=1
        or (receipt=='0'*64)!=(n==1)):
        raise ValueError('plan identity, ratio or prior receipt is outside protocol')
    if 'limb_words' in plan:
        words=plan['limb_words']
        if plan.get('limb_policy')!=limb.POLICY or len(words)!=5 or any(type(v) is not int or not 0<=v<=0xffffffff for v in words):
            raise ValueError('unqualified limb plan policy/words')
        limb.limb_words(struct.unpack('<5f',struct.pack('<5I',*words)),initial=True)
        row=' '.join(f'{v:08x}' for v in words)
        if 'native_player'in plan:
            from djtt_crew_health import validated_player
            p=validated_player(plan)
            actor=f'{p["frontend"]} {p["core"]} {p["donor_roster"]} {p["health_slot"]} {p["donor_capacity"]:08x} {p["endurance"]} {p["model"]}'
            return f'DJCG4\n{n}\n{event} {opponent} {venue} {core}\n{actor}\n{ratio:08x}\n{row}\n{receipt}\n{plan["checkpoint_sha256"]}\n'.encode('ascii')
        return f'DJCG3\n{n}\n{event} {opponent} {venue} {core}\n{ratio:08x}\n{row}\n{receipt}\n{plan["checkpoint_sha256"]}\n'.encode('ascii')
    if 'native_player'in plan:raise ValueError('crew player requires mapped limb packet')
    return f'DJCG2\n{n}\n{event} {opponent} {venue} {core}\n{ratio:08x}\n{receipt}\n{plan["checkpoint_sha256"]}\n'.encode('ascii')


def read_initial(data,plan):
    if 'native_player'in plan:return read_crew_initial(data,plan)
    stride=0x12e8
    if len(data)!=64+2*stride+1216:raise ValueError('incomplete native initial observation')
    h=struct.unpack_from('<16I',data)
    mapped='limb_words' in plan
    physical=plan.get('physical_venue')
    if physical is not None:
        from djtt_campaign_physical_venue import plan_bytes as physical_packet
        if plan['serial']!=1 or plan['sequence']!=801 or plan['venue']!=34 or plan['presentation']['native_match_type']!=5:
            raise ValueError('physical initial observation requires its explicit first Red Hook gate')
        physical_packet(plan) # exact original base/admission/source field check
    if h!=(0x31494a44,1,plan['serial'],plan['sequence'],h[4],plan['opponent_core'],plan['health_ratio'],0x3b92e0,stride,2,0x3be160,1216,0,5 if physical is not None else 3 if mapped else 0,5 if physical is not None else 0,34 if physical is not None else 0) or not 1<=h[4]<=600:
        raise ValueError('native initial observation identity differs')
    actor=data[64:64+stride];npc=data[64+stride:64+2*stride]
    ratio=struct.unpack('<f',struct.pack('<I',plan['health_ratio']))[0]
    current=struct.unpack('<I',struct.pack('<f',176*ratio))[0]
    if (struct.unpack_from('<5I',actor,0x350)!=(current,0x43300000,current,plan['health_ratio'],current)
        or read(actor,0x28)!=0 or read(npc,0x28)!=1
        or read(actor,0x2c)!=97 or read(npc,0x2c)!=plan['opponent_core']
        or actor[0x937]&1 or not npc[0x937]&1
        or list(struct.unpack_from('<5I',actor,0x820))!=plan.get('limb_words',[0x42480000]*5)):
        raise ValueError('native initialization health/controls/limbs differ')
    result=dict(scheme='native-match-setup-1',serial=h[2],sequence=h[3],step=h[4],
        current_word=current,recoverable_word=current,ratio_word=plan['health_ratio'],
        maximum_word=0x43300000,minimum_word=current,
        checkpoint_sha256=plan['checkpoint_sha256'],capture_sha256=digest(data),
        native_summary_sha256=digest(data[64+2*stride:]))
    if mapped:result.update(scheme='native-match-setup-limbs-1',limb_words=plan['limb_words'],limb_policy=limb.POLICY)
    if physical is not None:
        result.update(scheme='native-match-setup-physical-red-hook-1',native_match_type=h[14],typed_native_venue=h[15],
            physical_admission_sha256=physical['admission_sha256'],loaded_resource_evidence_required=True)
    return result


def read_crew_initial(data,plan):
    from djtt_crew_health import validated_player,initialized_health
    p=validated_player(plan);stride=0x12e8
    if len(data)!=64+2*stride+1216:raise ValueError('incomplete crew native observation')
    h=struct.unpack_from('<16I',data)
    expected=(0x31494a44,1,plan['serial'],640,h[4],67,plan['health_ratio'],0x3b92e0,stride,2,0x3be160,1216,
        p['core'],4,p['scale_word'],p['donor_capacity'])
    if h!=expected or not 1<=h[4]<=600:raise ValueError('crew native header differs')
    actor=data[64:64+stride];npc=data[64+stride:64+2*stride]
    ratio=struct.unpack('<f',struct.pack('<I',plan['health_ratio']))[0]
    scale=struct.unpack('<f',struct.pack('<I',p['scale_word']))[0]
    values=list(initialized_health(p['endurance'],scale,ratio));values[4]=values[0]
    words=struct.unpack('<5I',struct.pack('<5f',*values))
    if (struct.unpack_from('<5I',actor,0x350)!=words or read(actor,0xb44)!=p['endurance']
            or read(actor,0x28)!=0 or read(npc,0x28)!=1 or read(actor,0x2c)!=p['core']or read(npc,0x2c)!=67
            or actor[0x937]&1 or not npc[0x937]&1 or list(struct.unpack_from('<5I',actor,0x820))!=plan['limb_words']):
        raise ValueError('crew native stats/identity/health/controls/limbs differ')
    return dict(scheme='native-match-setup-crew-1',serial=h[2],sequence=640,step=h[4],
        current_word=words[0],recoverable_word=words[2],ratio_word=words[3],setup_ratio_word=plan['health_ratio'],
        maximum_word=words[1],minimum_word=words[4],native_player=p,
        checkpoint_sha256=plan['checkpoint_sha256'],capture_sha256=digest(data),native_summary_sha256=digest(data[64+2*stride:]),
        limb_words=plan['limb_words'],limb_policy=limb.POLICY)
