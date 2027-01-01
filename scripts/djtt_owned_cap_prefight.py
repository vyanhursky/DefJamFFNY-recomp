"""Owned first-fight source policy and authored prelude, with no result credit.

Native UI supplies all page confirmations. This adapter prepares/replays data
only. The existing complete-save journal still owns final publication.
"""
from dataclasses import replace
from pathlib import Path
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_checkpoint import encode
from djtt_native_shop_wallet import require
from djtt_native_session_data import hexfield
from djtt_owned_cap_plan import prepare,packet
from djtt_campaign_flow import fork_prototype
from djtt_full_campaign_entry import configured_start
from djtt_full_prefight import ready
from djtt_campaign_frontend import PendingScene,replay

POLICY='djtt-owned-native-first-fight-prefight-1'


def same_pages(a,b):
 return (a.sequence,a.phase,a.state,a.profile,a.unlocks,a.frontend,a.rng_words,a.rng_front,a.rng_rear,a.rng_draws)==(b.sequence,b.phase,b.state,b.profile,b.unlocks,b.frontend,b.rng_words,b.rng_front,b.rng_rear,b.rng_draws)


def carry_phone_reads(hub,following,proof):
 """Accept exactly independently replayed reads; never refresh the offer pool."""
 from djtt_hub import read_message,queue
 require(type(proof)is dict and proof.get('schema')=='djtt-native-source-phone-read-replay-2'and proof.get('before_sha256')==digest(hub.encode())and proof.get('after_sha256')==digest(following.encode())and hexfield(proof.get('log_sha256'),64),'owned pre-fight phone proof differs')
 require(all(type(proof.get(k))is int and proof[k]==0 for k in('offer_refreshes','new_fights','new_credits'))and proof.get('native_saved')is False and proof.get('native_exited')is False,'owned pre-fight phone interval changed source scope')
 rows=proof.get('read_callbacks');require(type(rows)is list and len(rows)<=1024,'owned pre-fight read callbacks exceed bound')
 expected=hub;last=0
 for row in rows:
  require(type(row)is dict and set(row)=={'kind','id','previous','log_end'}and row['kind']=='read'and type(row['id'])is int and type(row['previous'])is int and type(row['log_end'])is int and row['log_end']>last,'owned pre-fight read callback differs')
  flags={v['id']:v['flag']for v in queue(expected.checkpoint.profile)}
  require(row['id']in flags and flags[row['id']]==row['previous'],'owned pre-fight received message/flag differs')
  expected=read_message(expected,row['id']);last=row['log_end']
 require(expected.encode()==following.encode(),'owned pre-fight phone projection changed more than observed reads')
 return following


def choose_after_phone(hub,services,context,chosen,plan,proof,projection):
 from djtt_hub import choose_venue
 following,reads=projection;carry_phone_reads(hub,following,reads)
 source=context['metadata']['source']
 if hub.selection['automatic']:
  from djtt_owned_cap_plan import _source_choice
  current,choice,*_=_source_choice(following,services,source,context['metadata']['pin'],installed=True)
 else:current,choice=choose_venue(following,source,services)
 fields=('sequence','phase','state','unlocks','frontend','rng_words','rng_front','rng_rear','rng_draws','receipts','earnings_receipt')
 require(all(getattr(current,k)==getattr(chosen,k)for k in fields)and current.profile==following.checkpoint.profile,'owned phone-aware selection changed event/pages/RNG or profile beyond reads')
 plan={**plan,'checkpoint':digest(encode(current))};packet(plan)
 proof={**proof,'choice':choice,'checkpoint':plan['checkpoint'],'phone_projection':reads}
 return current,plan,proof


def reset_attempt_preludes(cp):
 """A newly selected compound attempt owns fresh confirmations for its event."""
 prelude_keys={f'full_prefight_{kind}_{cp.sequence}_{stage}'
               for stage in range(cp.state[0x219]) for kind in ('pending','ready','confirmation')}
 return replace(cp,sources={key:value for key,value in cp.sources.items() if key not in prelude_keys})


class Prefight:
 def __init__(self,root,capture,services,hub,context,log_start,*,phone_projection=None,serial=1,predecessor=None):
  self.root=Path(root);self.capture=Path(capture);self.services=services;self.done=None;self.released=False
  if predecessor is None:require(hub.parent.sequence==0 and hub.parent.phase=='complete'and all(k in hub.parent.sources for k in('tutorial_seed','tutorial_exit_receipt','tutorial_exit_proof','tutorial_noncombat_hub')),'owned first fight lacks its actual noncombat tutorial parent')
  require(getattr(services.args,'assist',False)is False,'owned first fight cannot borrow assistance')
  chosen,plan,proof=prepare(hub,services,context,serial=serial,predecessor=predecessor)
  if phone_projection is not None:chosen,plan,proof=choose_after_phone(hub,services,context,chosen,plan,proof,phone_projection)
  if predecessor is not None:self.capture.mkdir()
  self.chosen=chosen;self.plan=plan;self.proof=proof
  evidence=dict(policy=POLICY,source_parent=digest(hub.encode()),chosen=digest(encode(chosen)),context=context['context_request_sha256'],metadata=context['metadata'],native_input_supplied=False,new_fight_result=False,new_credits=0)
  if phone_projection is not None:evidence['phone_projection']=proof['phone_projection']
  cp=replace(chosen,sources={**chosen.sources,'native_campaign_menu':digest(json_bytes(evidence))})
  if getattr(services.args,'owned_compound',False) and cp.state[0x219]>1:
   cp=reset_attempt_preludes(cp)
  # Explicit fresh native/tutorial admission for any source hometown. This
  # does not reinterpret the older sequence1-only prototype constructor.
  if 'provisional_campaign_policy' not in cp.sources:
   cp=configured_start(services,fork_prototype(cp),services.args)
  else:
   require(predecessor is not None,'legacy first fight is already a provisional admission')
  require(same_pages(cp,chosen),'owned first-fight policy changed source pages or RNG')
  self.pending,self.parent=services.initial_frontend(cp)
  require(same_pages(self.pending,chosen),'owned source prelude changed source pages or RNG')
  for name,data in(('owned-source-admission.json',json_bytes(evidence)),('owned-selected-checkpoint.json',encode(chosen)),('owned-prefight-before.json',encode(self.pending)),('owned-prefight-parent.json',json_bytes(self.parent))):write_once(self.capture/name,data)
  self.scene=PendingScene(self.root,self.pending,self.parent,services,log_start,serial-1,ack_directory=self.root/'acks')if self.parent is not None else None
  if self.scene is None:self.finish(self.pending,None)
  else:self.scene.show(self.root/'card.txt')
 def finish(self,cp,receipt):
  require(ready(cp)and same_pages(cp,self.chosen),'owned source prelude is not ready or changed source pages/RNG')
  self.done=cp;self.plan={**self.plan,'checkpoint':digest(encode(cp))};packet(self.plan)
  write_once(self.capture/'owned-prefight-complete.json',json_bytes(dict(policy=POLICY,checkpoint=self.plan['checkpoint'],receipt=receipt,source_pages_and_rng_unchanged=True,new_credits=0)))
 def poll(self,log):
  if self.done is not None:return True
  if not self.scene.poll(log,self.root/'card.txt'):return False
  cp,receipt=replay(self.root,self.pending,self.parent,self.services,log,self.scene.record,ack_directory=self.root/'acks')
  require(encode(cp)==encode(self.scene.done)and receipt==self.scene.receipt,'owned prelude differs from independent original replay')
  self.finish(cp,receipt);return True
