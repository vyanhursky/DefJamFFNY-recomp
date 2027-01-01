"""Explicit fresh-character initialization gate, independent of old CAP fixtures.

The V6 route admits the exact first fight at The Heights. The installed V7
route binds the selected source setup and the current native CAP's core and
stats. Its plan carries the original battle destination independently from
the authenticated source choice.
"""
from djtt_story_campaign import digest
from djtt_story_checkpoint import encode
from djtt_native_cap_context import POLICY as CONTEXT
from djtt_native_named_map_data import FRONTENDS
from djtt_native_map_identity import IMPORTS
from djtt_native_shop_wallet import require
import struct

POLICY='djtt-owned-cap-native-initialization-1'
INSTALLED_POLICY='djtt-owned-cap-native-initialization-2'
MEASURED_MODES={1:2,2:22,4:9,6:21,7:3,8:5,9:26,10:16,11:4,12:24,13:14,14:0,16:27,17:19,18:6,21:11,26:17}
IMPORTED_MODES={value[1]:5 for value in IMPORTS.values()}


def native_mode(pin,services):
 if pin in MEASURED_MODES:return MEASURED_MODES[pin]
 return IMPORTED_MODES.get(pin) if getattr(services.args,'owned_imports',False) else None


class UnsupportedOwnedChoice(ValueError):
 """A valid source offer whose original battle shape is still being integrated."""


def packet(p):
 require(type(p)is dict and p.get('policy') in (POLICY,INSTALLED_POLICY),'owned CAP init policy differs')
 keys={'policy','serial','event','opponent','venue','opponent_core','profile','player_core','mode','ordinal','source','pin','stats','health_ratio','limbs','receipt','checkpoint','context','nonce'}
 require(set(p)==keys,'owned CAP init fields differ')
 for k in keys-{'policy','stats','limbs','receipt','checkpoint','context','nonce'}:require(type(p[k])is int,'owned CAP init integer differs')
 installed=p['policy']==INSTALLED_POLICY
 if installed:
  offload_choice=p['event']==570 and p['source'] in (20,21)
  subway_choice=p['event']==560 and p['source'] in (12,18,19)
  if offload_choice:
   venue_matches=(p['venue'],p['opponent'],p['opponent_core'],p['mode'])==(38,3,73,5)
  elif subway_choice:
   venue_matches=(p['venue'],p['opponent'],p['opponent_core'],p['mode'])==(11,2,54,4)
  else:
   venue_matches=p['venue']==p['pin']
  require(1<=p['serial']<=100 and 0<p['event']<1270 and 0<=p['opponent']<157 and
          p['opponent']!=99 and 0<=p['opponent_core']<191 and p['pin']==FRONTENDS.get(p['source']) and
          venue_matches and
          MEASURED_MODES.get(p['venue'],IMPORTED_MODES.get(p['venue']))==p['mode'],'installed CAP event/arena domain differs')
 else:
  require((p['serial'],p['event'],p['opponent'],p['venue'],p['opponent_core'],p['mode'],p['source'],p['pin'])==(1,2,27,18,60,6,5,18),'owned CAP init event/arena domain differs')
 require(0<=p['profile']<4 and 0<=p['player_core']<=190 and 1<=p['ordinal']<=4096,'owned CAP init character differs')
 for k in('receipt','checkpoint','context','nonce'):
  require(isinstance(p[k],str)and len(p[k])==64 and all(c in'0123456789abcdef'for c in p[k]),'owned CAP init digest differs')
 require((p['receipt']=='0'*64)==(p['serial']==1),'owned CAP init predecessor differs')
 require(type(p['stats'])is list and len(p['stats'])==7 and all(type(v)is int and 0<=v<=255 for v in p['stats'])and sum(p['stats'])>0,'owned CAP init stat overrides differ')
 def f(v):
  require(type(v)is int and 0<=v<=0xffffffff,'owned CAP init float word differs');return struct.unpack('<f',struct.pack('<I',v))[0]
 require(0<f(p['health_ratio'])<=1,'owned CAP init health ratio differs')
 require(type(p['limbs'])is list and len(p['limbs'])==5 and all(25<=f(v)<=50 for v in p['limbs']),'owned CAP init limb carry differs')
 raw=(f"DJCG{7 if installed else 6}\n{p['serial']}\n{p['event']} {p['opponent']} {p['venue']} {p['opponent_core']}\n"
      f"{p['profile']} {p['player_core']} {p['mode']} {p['ordinal']} {p['source']} {p['pin']}\n"+' '.join(map(str,p['stats']))+'\n'+
      f"{p['health_ratio']:08x}\n"+' '.join(f'{v:08x}'for v in p['limbs'])+'\n'+'\n'.join(p[k]for k in('receipt','checkpoint','context','nonce'))+'\n').encode('ascii')
 require(len(raw)<768,'owned CAP init packet exceeds bound');return raw


def require_match_capacity(checkpoint,serial):
 from djtt_story_rewards import read
 count=checkpoint.state[0x219]
 fights=sum(read(checkpoint.state,0x21c+60*i)==1 for i in range(count)) if 1<=count<=3 else 0
 if not 1<=fights<=3 or not 1<=serial<=101-fights:
  raise UnsupportedOwnedChoice('event exceeds the remaining native match slots')


def required_choice(hub,services,*,serial=1):
 """Replay and qualify the original mandatory selection for native launch."""
 from dataclasses import replace
 from djtt_phone import mark_read
 from djtt_story_match import match_plan
 from djtt_story_rewards import read
 require(hub.selection['automatic'],'required native fight needs its original selection')
 cp,proof=services.prepare_automatic_full(hub.parent)
 require(cp.sequence==hub.selection['sequence_id'] and proof['selection']['selection']==hub.selection,
         'required native fight differs from the persisted original selection')
 for message in hub.reads:
  cp=replace(cp,profile=mark_read(cp.profile,message))
 require(cp.profile==hub.checkpoint.profile,'required native setup changed the retained profile or phone reads')
 if read(cp.state,0x21c)!=1:
  raise UnsupportedOwnedChoice('required scene needs native qualification')
 original=match_plan(cp.state,cp.profile,services.match.roster)
 source=original.venue_id
 pin=FRONTENDS.get(source)
 if native_mode(pin,services) is None:
  raise UnsupportedOwnedChoice('required source arena needs native match qualification')
 require_match_capacity(cp,serial)
 _installed_lineup(cp,original,services)
 return cp,proof,source,pin


def _installed_actor(cp,plan,services):
 from djtt_campaign_prototype_services import mapped_fighter_available
 fighter=services.fighters[plan.roster_ids[1]]
 mapped=mapped_fighter_available(fighter)
 if not mapped and (cp.sequence, plan.stage, plan.venue_id, plan.roster_ids[1]) in ((16,0,4,50), (7,2,4,50)):
  # Santos has no original Battle-menu entry. Match the evaluated opponent,
  # venue and physical stage before using his verified local model.
  mapped=(fighter.host_frontend_id,fighter.core,fighter.model)==(41,72,'V2IP_204A') and services.fighter_available(fighter)
 if (plan.roster_ids[0]!=-1 or not mapped or fighter.core!=plan.core_ids[1]):
  raise UnsupportedOwnedChoice('event needs native round or actor qualification')
 return fighter


def _round_destination(original,services):
 source=original.venue_id
 pin=FRONTENDS.get(source)
 if native_mode(pin,services) is None:
  raise UnsupportedOwnedChoice('compound stage uses an unqualified native venue')
 return source,pin


def _installed_lineup(cp,plan,services):
 """Keep experimental admission to measured created-character physical rounds."""
 from dataclasses import replace
 from djtt_native_source_compound import compound_lineup
 from djtt_story_match import match_plan
 from djtt_story_rewards import read,write
 if cp.state[0x219]==1:
  require(plan.stage==0,'single native bout requires its first stage')
  return _installed_actor(cp,plan,services)
 if not getattr(services.args,'owned_compound',False):
  raise UnsupportedOwnedChoice('event needs native multi-round qualification')
 try:count,stage,_=compound_lineup(cp,trailing_scenes=True)
 except ValueError as exc:raise UnsupportedOwnedChoice(str(exc)) from exc
 require(stage==0,'compound launch must start at the first stage')
 if any(read(cp.state,0x250+60*i) for i in range(count-1)):
  raise UnsupportedOwnedChoice('compound loss continuation needs native qualification')
 for offset in range(count):
  state=bytearray(cp.state);write(state,0x1f4,offset)
  trial=replace(cp,state=bytes(state))
  candidate=match_plan(trial.state,trial.profile,services.match.roster)
  _round_destination(candidate,services)
  _installed_actor(trial,candidate,services)
 return _installed_actor(cp,plan,services)


def _opponent_core(fighter):
 if fighter.host_frontend_id==80 and fighter.model=='V2IP_114B':return 7
 if fighter.host_frontend_id==83 and fighter.core==51 and fighter.model=='V2IP_014B':return 50
 return fighter.core


def prepare_round(checkpoint,previous,transition,services):
 """Use the retained CAP and the original next opponent, arena and health."""
 from djtt_campaign_limb import limb_words
 from djtt_full_prefight import ready
 from djtt_native_source_compound import compound_lineup
 from djtt_story_match import match_plan
 count,stage,lineup=compound_lineup(checkpoint,trailing_scenes=True)
 require(getattr(services.args,'owned_compound',False) and ready(checkpoint)
         and (count,stage,lineup)==(transition['stage_count'],transition['next_stage'],transition['lineup_sha256'])
         and checkpoint.sequence==previous['event']==transition['parent_event']
         and previous['serial']==transition['serial'],'installed next round differs from confirmed source')
 original=match_plan(checkpoint.state,checkpoint.profile,services.match.roster)
 fighter=_installed_actor(checkpoint,original,services)
 source,pin=_round_destination(original,services)
 plan={**previous,'serial':previous['serial']+1,'venue':pin,'pin':pin,'source':source,
       'mode':native_mode(pin,services),'opponent':fighter.host_frontend_id,'opponent_core':_opponent_core(fighter),
       'health_ratio':struct.unpack('<I',struct.pack('<f',original.health_ratio))[0],
       'limbs':list(limb_words(original.limb_health,initial=True)),
       'checkpoint':digest(encode(checkpoint)),'receipt':transition['native_receipt']}
 packet(plan)
 return plan


def _source_choice(hub,services,source,pin,*,installed,serial=1):
 from djtt_hub import choose_venue,select_venue
 from djtt_story_match import match_plan
 required=installed and hub.selection['automatic']
 if required:
  cp,choice,expected_source,expected_pin=required_choice(hub,services,serial=serial)
  require((source,pin)==(expected_source,expected_pin),'required native venue differs from original setup')
 elif installed:
  from djtt_story_rewards import read
  selected=select_venue(hub.checkpoint.state,source)
  record=services.records[read(selected,0)]
  if record[9]!=1 and not getattr(services.args,'owned_compound',False):
   raise UnsupportedOwnedChoice('event needs native multi-round or scene qualification')
 if not required:cp,choice=choose_venue(hub,source,services)
 plan=match_plan(cp.state,cp.profile,services.match.roster)
 if installed:require_match_capacity(cp,serial)
 if installed and native_mode(FRONTENDS.get(plan.venue_id),services) is None:
  raise UnsupportedOwnedChoice('venue needs native match qualification')
 if installed and plan.venue_id!=source:
  authored=(cp.sequence,cp.state[0x219],plan.stage,plan.venue_id,plan.roster_ids)
  dead_end=source in (20,21) and authored==(570,1,0,23,(-1,64))
  subway=source in (12,18,19) and authored==(560,1,0,3,(-1,44))
  if not (dead_end or subway):
   raise UnsupportedOwnedChoice('authored combat arena differs from the selected Map venue')
 fighter=_installed_lineup(cp,plan,services) if installed else services.fighters[plan.roster_ids[1]]
 core=fighter.core
 if installed:
  core=_opponent_core(fighter)
  mode=native_mode(FRONTENDS[plan.venue_id],services)
 else:
  require(source==5 and cp.sequence==2 and plan.stage==0 and cp.state[0x219]==1 and plan.roster_ids==(-1,49),'owned CAP init source event differs')
  mode=6
 return cp,choice,plan,fighter,mode,core


def installed_choices(hub,services,venues,*,first_serial=1):
 """Keep only independently plannable choices available in the development Map."""
 selected=[]
 for row in venues:
  try:_source_choice(hub,services,row['source_id'],row['fe_id'],installed=True,serial=first_serial)
  except UnsupportedOwnedChoice:continue
  selected.append(row)
 return selected


def prepare(hub,services,context,*,serial=1,predecessor=None):
 from djtt_campaign_limb import limb_words
 require(context.get('policy')==CONTEXT and not context.get('battle_admitted'),'owned CAP init requires current read-only character context')
 m=context['metadata'];source=m['source']
 require(source in FRONTENDS and m['pin']==FRONTENDS[source]and m['token']==digest(hub.encode()),'owned CAP init Map context differs')
 cp,choice,plan,fighter,mode,core=_source_choice(hub,services,source,m['pin'],installed=predecessor is not None,serial=serial)
 policy=POLICY if predecessor is None else INSTALLED_POLICY
 venue=m['pin'] if predecessor is None else FRONTENDS[plan.venue_id]
 # A fresh encounter (including a retry from the Crib) starts healed.
 # prepare_round still takes the authored health of a continuing encounter.
 health,limbs=(1.0,(50.,)*5) if policy==INSTALLED_POLICY else (plan.health_ratio,plan.limb_health)
 p=dict(policy=policy,serial=serial,event=cp.sequence,opponent=fighter.host_frontend_id,venue=venue,opponent_core=core,
  profile=m['profile'],player_core=context['original_core_index'],mode=mode,ordinal=m['ordinal'],source=source,pin=m['pin'],stats=context['native_battle_stat_overrides'],
  health_ratio=struct.unpack('<I',struct.pack('<f',health))[0],limbs=list(limb_words(limbs,initial=True)),receipt=predecessor or '0'*64,checkpoint=digest(encode(cp)),context=context['context_request_sha256'],nonce=m['nonce'])
 packet(p)
 return cp,p,dict(policy=policy,choice=choice,context=context['context_request_sha256'],source_parent=digest(hub.encode()),checkpoint=p['checkpoint'],native_venue=p['venue'],native_stats=p['stats'],source_core=plan.core_ids[0],native_core=p['player_core'],native_input_supplied=False,result_supplied=False,new_credits=0)

def read_initial(data,plan):
 """Verify generation6 independently; frozen generation1..5 readers stay strict."""
 packet(plan);stride=0x12e8
 require(isinstance(data,bytes)and len(data)==64+2*stride+1216,'owned CAP initial observation extent differs')
 h=struct.unpack_from('<16I',data)
 require(h==(0x31494a44,1,plan['serial'],plan['event'],h[4],plan['opponent_core'],plan['health_ratio'],0x3b92e0,stride,2,0x3be160,1216,plan['player_core'],7 if plan['policy']==INSTALLED_POLICY else 6,plan['stats'][4],plan['profile'])and 1<=h[4]<=600,'owned CAP initial observation identity differs')
 a=data[64:64+stride];b=data[64+stride:64+2*stride]
 def word(raw,offset):return struct.unpack_from('<I',raw,offset)[0]
 def f32(v):return struct.unpack('<f',struct.pack('<f',v))[0]
 original=plan['stats'][4]*(f32(.8)*16.)+176.
 maximum=f32(original);ratio=struct.unpack('<f',struct.pack('<I',plan['health_ratio']))[0];current=f32(original*ratio)
 expected=struct.unpack('<5I',struct.pack('<5f',current,maximum,current,f32(current/maximum),current))
 require(word(a,0x28)==0 and word(b,0x28)==1 and word(a,0x2c)==plan['player_core']and word(b,0x2c)==plan['opponent_core']and not a[0x937]&1 and b[0x937]&1,'owned CAP initialized fighter/control identity differs')
 require(list(struct.unpack_from('<7I',a,0xb34))==plan['stats'],'owned CAP initialized native stat overrides differ')
 require(struct.unpack_from('<5I',a,0x350)==expected and list(struct.unpack_from('<5I',a,0x820))==plan['limbs'],'owned CAP initialized native health/limbs differ')
 return dict(policy=plan['policy'],serial=plan['serial'],event=plan['event'],profile=plan['profile'],player_core=plan['player_core'],opponent_core=plan['opponent_core'],native_stats=plan['stats'],health_words=list(expected),maximum=maximum,step=h[4],context=plan['context'],checkpoint=plan['checkpoint'],capture_sha256=digest(data),actor_initialized=True,input_binding_requires_separate_callback=True,result_supplied=False,new_credits=0)


def read_summary(data,result_data,initial_data,plan):
 """New-domain passive result/summary check; no financial admission or save."""
 from djtt_story_capture import read_capture
 from djtt_story_native_summary import _read_summary
 initial=read_initial(initial_data,plan);actual=read_capture(result_data)
 actors={v['slot']:v for v in actual['fighters']}
 installed=plan['policy']==INSTALLED_POLICY
 subway=installed and (plan['venue'],plan['mode'])==(11,4)
 dragon=installed and (plan['venue'],plan['mode'])==(8,5)
 codes=(9,33,65) if installed else (9,33)
 if subway:codes+=(257,)
 if dragon:codes+=(2049,)
 require(set(actors)=={0,1}and actual['code']in codes and actual['match_type']==plan['mode']and actual['winners']in(1,2)and actual['losers']==(3^actual['winners']),'owned CAP result match/slots differ')
 a,b=actors[0],actors[1]
 require(a['character']==plan['player_core']and b['character']==plan['opponent_core']and not a['cpu']and b['cpu']and a['capacity']==initial['maximum']and 0<=a['health']<=a['capacity']and 0<=b['health']<=b['capacity'],'owned CAP result identity/health/controls differ')
 require(list(struct.unpack_from('<7I',result_data,64+0x3e0+0xb34))==plan['stats'],'owned CAP result native stats differ from initialization')
 summary=_read_summary(data,result_data,allow_result9=True,match_type=plan['mode'],allow_timeout=installed,allow_subway=subway,allow_ringout=dragon)
 return dict(policy=plan['policy'],initial=initial,result=actual,summary=summary,producer_epoch_validation_required=True,
  financial_admission=False,source_progression=False,source_save_published=False,new_credits=0)
