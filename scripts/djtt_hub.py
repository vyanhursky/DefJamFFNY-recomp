"""One source-checked offer snapshot for a player-driven campaign hub.

Rendering, hovering and inspecting a snapshot do not advance RNG. Materializing
it evaluates original MSG then EVT once. A selected offer uses that resulting
state, never another hidden refresh. Retail asynchronous refresh timing and
shop/territory UI visibility remain separate qualification boundaries.
"""
from dataclasses import dataclass,replace
import json
from djtt_story_checkpoint import encode,decode
from djtt_story_campaign import digest,json_bytes
from djtt_story_conditions import ConditionRandom,condition_table,select_conditions
from djtt_story_notifications import update_notifications,profile_conditions
from djtt_campaign_automatic import selected_story_page
from djtt_story_selection_probe import TABLE
from djtt_story_opponents import resolve_opponents
from djtt_story_match import match_plan
from djtt_story_rewards import read,write
from djtt_phone import records,queue,mark_read,sender_name
from djtt_map_choice import select_venue

SCHEMA='djtt-source-hub-snapshot-1'
RETAIL_SCHEMA='djtt-source-hub-snapshot-2'


class MandatoryEventRequired(ValueError):
    # A checked source selection must dispatch before an ordinary hub exists.
    def __init__(self,proof):
        self.proof=proof
        super().__init__('mandatory source event must dispatch before the ordinary hub')


@dataclass(frozen=True)
class Hub:
    parent:object
    checkpoint:object
    selection:dict
    proof:dict
    reads:tuple=()
    wallet:tuple=()

    def encode(self):
        value=dict(schema=self.proof.get('policy',SCHEMA),parent=json.loads(encode(self.parent)),checkpoint=json.loads(encode(self.checkpoint)),selection=self.selection,proof=self.proof,reads=list(self.reads))
        if self.wallet:
            from djtt_native_shop_wallet import HUB_SCHEMA
            value.update(schema=HUB_SCHEMA,base_schema=value['schema'],wallet=list(self.wallet))
        return json_bytes(dict(sha256=digest(json_bytes(value)),hub=value))


def snapshot(parent,services,*,retail_venues=False,retain_required=False,ending_receipt=None):
    """Build a checked Hub or retain its required next event for owned recovery."""
    parent.validate()
    from djtt_hub_venue_policy import source_exclusions,SOURCE_MARKER,POLICY_HASH
    if type(retail_venues)is not bool or type(retain_required)is not bool:
        raise ValueError('invalid original hub venue or required-event policy')
    if SOURCE_MARKER in parent.sources and(parent.sources[SOURCE_MARKER]!=POLICY_HASH or not retail_venues):raise ValueError('original-venue campaign requires its saved hub policy; refusing downgrade')
    if parent.phase!='complete':raise ValueError('hub offers require a completed source boundary')
    if parent.sources.get('full_campaign_authored_finale'):
        if ending_receipt is None:raise ValueError('authored ending has no next ordinary hub offer')
        from djtt_campaign_full import authored_ending
        authored_ending(parent,ending_receipt)
        selection=dict(sequence_id=parent.sequence,automatic=False,candidates=[],venues=[])
        proof=dict(policy=RETAIL_SCHEMA if retail_venues else SCHEMA,
                   parent_sha256=digest(encode(parent)),authored_ending=ending_receipt)
        return Hub(parent,parent,selection,proof)
    if ending_receipt is not None:raise ValueError('ending receipt has no completed campaign')
    excluded,venue_policy=source_exclusions(services.args.elf)if retail_venues else((-1,-1),None)
    area=read(parent.profile,0xd,'B')
    if not 0<=area<5:raise ValueError('invalid campaign starting area')
    m=services.args.assets/'maestro';messages=(m/f'arisedata/msg{area}.bin').read_bytes();events=(m/f'arisedata/evt{area}.bin').read_bytes()
    random=ConditionRandom(parent.rng_words,parent.rng_front,parent.rng_rear);random.draws=parent.rng_draws
    notification=services.notifier.update(parent.state,parent.profile,messages,tuple(random.words),front=random.front,rear=random.rear)
    state,profile=update_notifications(parent.state,parent.profile,messages,services.notifier.groups,random)
    condition=profile_conditions(profile,services.selector.groups)
    original=services.selector.select(events,condition,tuple(random.words),parent.sequence,exclusions=excluded,front=random.front,rear=random.rear,story_page=state)
    selection=select_conditions(condition_table(events),condition,random,parent.sequence,excluded_venues=excluded)
    if original['selection']!=selection:raise AssertionError('hub offer selection differs from original')
    state=selected_story_page(state,selection);checked=bytearray(state);write(checked,0x204,TABLE)
    if digest(bytes(checked))!=original['state_sha256']:raise AssertionError('hub selector state page differs from original')
    proof=dict(policy=RETAIL_SCHEMA if retail_venues else SCHEMA,parent_sha256=digest(encode(parent)),message_table_sha256=digest(messages),event_table_sha256=digest(events),notifications=notification,selection=original,
        refreshes=1,retail_refresh_timing_qualified=False,phone_ui_qualified=False)
    if retail_venues:proof['venue_policy']=venue_policy
    if selection['automatic']:
        if not retain_required:raise MandatoryEventRequired(proof)
        # Keep the completed event's record and receipt together until the
        # required event's own original load/configuration has been replayed.
        retained=bytearray(state);write(retained,0,parent.sequence);state=bytes(retained)
    cp=replace(parent,state=state,profile=profile,rng_words=tuple(random.words),rng_front=random.front,rng_rear=random.rear,rng_draws=random.draws,
        sources={**parent.sources,'hub_snapshot':digest(json_bytes(proof)),**({SOURCE_MARKER:POLICY_HASH}if retail_venues else {})})
    cp.validate();return Hub(parent,cp,selection,proof)


def read_message(hub,identifier):
    profile=mark_read(hub.checkpoint.profile,identifier)
    if identifier in hub.reads or profile==hub.checkpoint.profile:return hub
    reads=(*hub.reads,identifier)
    cp=replace(hub.checkpoint,profile=profile,sources={**hub.checkpoint.sources,'hub_phone_reads':digest(json_bytes(list(reads)))})
    cp.validate();return replace(hub,checkpoint=cp,reads=reads)


def decode_hub(raw,services):
    if not isinstance(raw,bytes)or len(raw)>4*1024*1024:raise ValueError('hub snapshot exceeds byte bound')
    value=json.loads(raw)
    if set(value)!={'sha256','hub'}or value['sha256']!=digest(json_bytes(value['hub'])):raise ValueError('hub snapshot hash differs')
    h=value['hub']
    from djtt_native_shop_wallet import HUB_SCHEMA,apply
    extended=h.get('schema')==HUB_SCHEMA
    fields={'schema','parent','checkpoint','selection','proof','reads'}|({'base_schema','wallet'}if extended else set())
    base=h.get('base_schema')if extended else h.get('schema')
    if set(h)!=fields or base not in(SCHEMA,RETAIL_SCHEMA) or not isinstance(h['reads'],list)or len(h['reads'])>171 or any(type(i)is not int for i in h['reads'])or len(set(h['reads']))!=len(h['reads']):raise ValueError('invalid hub snapshot schema')
    if extended and(type(h['wallet'])is not list or not 1<=len(h['wallet'])<=1024):raise ValueError('invalid hub native wallet schema')
    p=h['parent'];parent=decode(json_bytes(p),p['checkpoint']['sources'])
    selection=h['selection']
    if type(selection)is not dict or type(selection.get('automatic'))is not bool:
        raise ValueError('invalid source selection kind')
    proof=h['proof']
    if type(proof) is not dict:raise ValueError('invalid source Hub proof')
    expected=snapshot(parent,services,retail_venues=base==RETAIL_SCHEMA,retain_required=selection['automatic'],
                      ending_receipt=proof.get('authored_ending'))
    for identifier in h['reads']:expected=read_message(expected,identifier)
    if extended:
        for row in h['wallet']:expected=apply(expected,row)
    if expected.encode()!=raw:raise ValueError('hub snapshot does not reproduce original selection/read state')
    return expected


def venue_labels(assets):
    import re
    raw=(assets/'maestro/venue_id.xml').read_bytes();text=raw.decode('ascii');result={}
    for area in re.findall(r'<AREA>(.*?)</AREA>',text,re.S):
        ids=re.findall(r'<ID>([0-9]+)</ID>',area);names=re.findall(r'<NAME>(.*?)</NAME>',area,re.S)
        if len(ids)!=len(names):raise ValueError('venue labels differ from source IDs')
        for identifier,name in zip(ids,names):
            identifier=int(identifier)
            if identifier in result and result[identifier]!=name.strip():raise ValueError('duplicate venue display identity differs')
            result[identifier]=name.strip()
    return result


def messages(hub,services):
    area=read(hub.checkpoint.profile,0xd,'B');path=services.args.assets/f'maestro/arisedata/msgdata_{area}.bin';rows=records(path.read_bytes());result=[]
    for item in queue(hub.checkpoint.profile):
        row=rows[item['id']];result.append({**item,**row,'sender_name':sender_name(row['sender'],services.display_names)})
    return result


def offers(hub,services):
    if hub.selection['automatic'] or 'authored_ending' in hub.proof:return []
    labels=venue_labels(services.args.assets);result=[]
    for sequence,venues in zip(hub.selection['candidates'],hub.selection['venues']):
        if sequence<0:continue
        record=services.records[sequence];available=services.record_available(sequence,record)
        for venue in dict.fromkeys(v for v in venues if v>=0):
            result.append(dict(sequence=sequence,venue=venue,venue_name=labels[venue],supported=available,stage_count=record[9]))
    return result


def choose(hub,sequence,venue,services):
    if hub.selection['automatic']:raise ValueError('mandatory event must precede ordinary map choices')
    rows=offers(hub,services)
    if not any(r['sequence']==sequence and r['venue']==venue and r['supported']for r in rows):raise ValueError('destination is not a supported offer in this snapshot')
    state=select_venue(hub.checkpoint.state,venue)
    if state[0x1e8]!=1 or read(state,0)!=sequence:raise ValueError('venue click must retain original first-candidate priority')
    from djtt_map_choice_probe import VenueChoiceOracle
    oracle=getattr(services,'hub_choice_oracle',None)
    if oracle is None:oracle=VenueChoiceOracle(services.args.elf);services.hub_choice_oracle=oracle
    map_proof=oracle.select(hub.checkpoint.state,venue)
    cp=hub.checkpoint;random=ConditionRandom(cp.rng_words,cp.rng_front,cp.rng_rear);random.draws=cp.rng_draws
    record=services.records[sequence];s=bytearray(state);write(s,0,sequence);write(s,0x1f4,0);s[0x210:0x324]=record;s=bytes(s)
    opponents=services.match.resolve(s,cp.profile,tuple(random.words),front=random.front,rear=random.rear)
    s=resolve_opponents(s,cp.profile,services.match.pools,random,services.match.bases);s=services.match.fill_venue(s,venue)
    setup=services.match.configure_pages(s,cp.profile,tuple(random.words),selected_venue=venue,front=random.front,rear=random.rear)
    plan=match_plan(s,cp.profile,services.match.roster);front=bytearray(cp.frontend);write(front,0x18,plan.core_ids[0]);write(front,0x1c,plan.roster_ids[1]);write(front,0x28,1);write(front,0x70,-1)
    proof=dict(policy=SCHEMA,map_choice=map_proof,hub_sha256=digest(hub.encode()),sequence=sequence,venue=venue,opponents=opponents,setup=setup,phone_reads=list(hub.reads),new_refreshes=0,new_credits=0)
    following=replace(cp,sequence=sequence,phase='awaiting_result',state=s,frontend=bytes(front),rng_words=tuple(random.words),rng_front=random.front,rng_rear=random.rear,rng_draws=random.draws,
        sources={**cp.sources,'parent_checkpoint':digest(encode(hub.parent)),f'offered_sequence_{sequence}':digest(record),f'offered_context_{sequence}':digest(json_bytes(proof))},receipts=(),earnings_receipt=None)
    following=services.bind(following);following,configuration=services.configure(following)
    following.validate();return following,{**proof,'configuration':configuration}


def destinations(hub,services):
    """One row per venue, retaining original candidate order and priority."""
    result=[];seen=set()
    for row in offers(hub,services):
        if row['venue']not in seen:
            seen.add(row['venue']);result.append(row)
    return result


def choose_venue(hub,venue,services):
    state=select_venue(hub.checkpoint.state,venue)
    if state[0x1e8]!=1:raise ValueError('venue has no offered event')
    return choose(hub,read(state,0),venue,services)


def migrate_original_venues(hub,services):
    """Explicit no-credit migration; rebuild from the checked parent, not live UI."""
    if hub.wallet:raise ValueError('native shop wallet requires explicit economic migration')
    if hub.proof.get('policy')==RETAIL_SCHEMA:return hub,dict(policy=RETAIL_SCHEMA,unchanged=True,new_credits=0)
    if hub.proof.get('policy')!=SCHEMA:raise ValueError('hub migration requires a checked legacy snapshot')
    result=snapshot(hub.parent,services,retail_venues=True)
    for identifier in hub.reads:result=read_message(result,identifier)
    a,b=hub.checkpoint,result.checkpoint
    changed=[i for i,(x,y)in enumerate(zip(a.state,b.state))if x!=y]
    if(a.profile!=b.profile or a.unlocks!=b.unlocks or a.frontend!=b.frontend or a.sequence!=b.sequence or a.phase!=b.phase or a.receipts!=b.receipts or a.earnings_receipt!=b.earnings_receipt or
       (a.rng_words,a.rng_front,a.rng_rear,a.rng_draws)!=(b.rng_words,b.rng_front,b.rng_rear,b.rng_draws)or any(not 0x40<=i<0x1e4 for i in changed)):
        raise ValueError('original-venue migration changed more than cached venue arrays')
    return result,dict(policy=RETAIL_SCHEMA,unchanged=False,before_sha256=digest(hub.encode()),after_sha256=digest(result.encode()),
        venue_policy=result.proof['venue_policy'],state_changed_offsets=changed,profile_and_rng_unchanged=True,phone_reads=list(hub.reads),new_credits=0)
