"""Current-owned native credit/save probe; source publication stays separate.

The source worker validates the actual epoch and original progression before
constructing a request. A receiver acknowledgment is not proof of a signed save.
"""
import struct,json
from pathlib import Path
from djtt_native_session_data import hexfield
from djtt_native_shop_wallet import require,balances,native_saved_balances
from djtt_native_cap_photo import validate
from djtt_story_campaign import digest,json_bytes,write_once

SCHEMA='djtt-owned-native-wallet-request-1'
FIELDS={'bank','menu','nonce','profile','match','token','plan','initial','result','summary','receipt','next','cash_before','dp_before','cash_after','dp_after'}


def packet(p):
 require(type(p)is dict and set(p) in (FIELDS,FIELDS|{'protocol'}),'owned wallet request fields differ')
 require(hexfield(p['bank'],16)and all(hexfield(p[k],64)for k in('nonce','token','plan','initial','result','summary','receipt','next')),'owned wallet request digests differ')
 version=p.get('protocol',1)
 require(type(version)is int and version==(2 if 'protocol' in p else 1),'owned wallet packet version differs')
 require(type(p['menu'])is int and 1<=p['menu']<=0xffffffff and type(p['profile'])is int and 0<=p['profile']<4 and type(p['match'])is int and (p['match']==1 if version==1 else 2<=p['match']<=100),'owned wallet request epoch/profile differs')
 for k in('cash_before','dp_before','cash_after','dp_after'):require(type(p[k])is int and 0<=p[k]<=0x7fffffff,'owned wallet request balance differs')
 require(p['cash_after']>=p['cash_before']and p['dp_after']>=p['dp_before']and p['token']!=p['next'],'owned wallet request is not a new earned result')
 return (f"DJWC{version}\n{p['bank']}\n{p['menu']}\n{p['nonce']}\n{p['profile']} {p['match']}\n"+'\n'.join(p[k]for k in('token','plan','initial','result','summary','receipt','next'))+'\n'+f"{p['cash_before']} {p['dp_before']} {p['cash_after']} {p['dp_after']}\n").encode('ascii')


def logical_profile(raw,*,signed=False):
 """Stable native body, retaining every byte outside transient prefix/photos.

Original native saves zero the runtime prefix and refresh original CAF photos.
Cash/DP, name, stats/styles, equipment and other persistent fields stay covered.
"""
 if signed:validate(raw);raw=raw[0x80:]
 require(isinstance(raw,bytes)and len(raw)==0x5910,'owned native profile body extent differs')
 return raw[12:0x18a]+raw[0x4d8a:]


def verify_saved(root,p,native,*,name,line):
 root=Path(root);request=digest(packet(p));row=json.loads((root/'owned-wallet-applied.json').read_bytes())
 expected={**{k:p[k]for k in('bank','nonce','menu','profile','match')},'request':request,'plan':p['plan'],'initial':p['initial'],'result':p['result'],'summary':p['summary'],'source_receipt':p['receipt'],'next_hub':p['next'],'cash_before':p['cash_before'],'cash_after':p['cash_after'],'dp_before':p['dp_before'],'dp_after':p['dp_after']}
 require(set(row)==set(expected)|{'schema','native_before','native_proposed_after','original_save_dispatched','signed_save_verified','source_save_published'}and all(type(row.get(k))is type(v)and row.get(k)==v for k,v in expected.items())and row['schema']=='djtt-owned-native-wallet-applied-1'and row['original_save_dispatched']is True and row['signed_save_verified']is False and row['source_save_published']is False,'owned native applied receipt differs')
 before=(root/'owned-wallet-before.bin').read_bytes();after=(root/'owned-wallet-proposed-after.bin').read_bytes()
 require(digest(before)==row['native_before']and digest(after)==row['native_proposed_after']and len(before)==len(after)==0x5910,'owned native wallet snapshots differ')
 allowed=set(range(0x20,0x24))|set(range(0x28,0x2c));require(all(i in allowed for i,(a,b)in enumerate(zip(before,after))if a!=b),'owned native credit changed more than cash/DP')
 def money(raw):return dict(cash=struct.unpack_from('<I',raw,0x20)[0],dp=struct.unpack_from('<I',raw,0x28)[0])
 require(money(before)==dict(cash=p['cash_before'],dp=p['dp_before'])and money(after)==dict(cash=p['cash_after'],dp=p['dp_after']),'owned native before/after wallet differs')
 require(validate(native)==name and native_saved_balances(native)==money(after)and logical_profile(native,signed=True)==logical_profile(after),'actual signed native save differs from proposed persistent character/wallet')
 expected_line=f"[DJTT-OWNED-WALLET] APPLIED match={p['match']} menu={p['menu']} profile={p['profile']} request={request} cash={p['cash_before']}:{p['cash_after']} dp={p['dp_before']}:{p['dp_after']}; original Save queued, signed file/source publication still unverified"
 require(line.rstrip('\r\n')==expected_line,'owned native credit differs from its actual callback')
 return dict(schema='djtt-owned-native-wallet-signed-save-1',request=request,applied_receipt=digest(json_bytes(row)),native_snapshot=digest(native),logical_profile=digest(logical_profile(native,signed=True)),signed_save_verified=True,source_save_published=False,source_commit=None,source_scoring_qualified=False)


def prepare_loss(stage,hub,services,root,scope,lines,*,captures=None,protection_requested=False):
 """Frozen first zero-health passive loss; no publication."""
 return _prepare_result(stage,hub,services,root,scope,lines,won=False,captures=captures,protection_requested=protection_requested)


def require_first_win(actual):
 # The original simulation can regenerate a fraction of HP in the tick after
 # state24. Its result masks and retained KO state are the authority; never
 # rewrite that actual capture to make health look exactly zero.
 require(actual['code']in(9,33)and actual['winners']==1 and actual['losers']==2 and actual['fighters'][1]['state']==24 and actual['fighters'][0]['health']>0,'owned wallet first win requires an actual opponent KO-state result')


def prepare_win(stage,hub,services,root,scope,lines,*,controlled_request=None,captures=None,protection_requested=False):
 """Separate actual first-win projection; controlled tests retain their label."""
 return _prepare_result(stage,hub,services,root,scope,lines,won=True,controlled_request=controlled_request,captures=captures,protection_requested=protection_requested)


def bind_verified_native_result(done,receipt,outcome,*,plan,initial,result,summary,controller,intervention,admission):
 """Carry checked native CAP evidence into the original source-action receipt."""
 from dataclasses import replace
 supplied=digest(json_bytes(outcome.record()))
 require(receipt['played_fight'] is False and receipt['original_progression_checked'] is True and
         receipt['input_sha256']==supplied and receipt['before_checkpoint_sha256']==outcome.before_sha256 and
         receipt['sequence']==done.sequence and receipt['won'] is outcome.won,
         'native result cannot replace a different source projection')
 serial=admission['serial']
 require(type(serial) is int and 1<=serial<=100 and all(hexfield(value,64) for value in (plan,initial,result,summary)) and
         (plan,initial,result,summary)==(admission['plan'],admission['initial'],admission['result'],admission['summary']) and
         isinstance(controller,str) and controller.startswith(f'[DJTT-NATIVE-HUB] INPUT-BOUND serial={serial} port=0 '),
         'native source receipt requires verified capture and controller identities')
 prior=digest(json_bytes(receipt))
 qualified={**receipt,'schema':'djtt-owned-native-stage-receipt-1',
            'evidence_mode':'actual native result; provisional performance earnings',
            'played_fight':True,'supplied_projection_sha256':supplied,'input_sha256':result,
            'native_plan_sha256':plan,'native_initial_sha256':initial,'native_summary_sha256':summary,
            'native_controller_binding':controller,'native_test_intervention':intervention,
            'human_play_qualified':False}
 bound=digest(json_bytes(qualified))
 if done.phase=='complete':
  require(done.earnings_receipt==prior and done.receipts==(supplied,),
          'completed source projection receipt differs')
  done=replace(done,receipts=(result,),earnings_receipt=bound)
 else:
  sources=dict(done.sources)
  for key in ('expanded_pending_notification','full_pending_parent'):
   if sources.get(key)==prior:sources[key]=bound
  if receipt.get('full_campaign_stage'):
   require(sources.get('full_pending_parent')==bound,'native source result lacks its pending parent receipt')
  done=replace(done,sources=sources)
 done.validate()
 return done,qualified


def _prepare_result(stage,hub,services,root,scope,lines,*,won,controlled_request=None,captures=None,protection_requested=False):
 from djtt_owned_cap_plan import packet as plan_packet,read_summary
 from djtt_story_checkpoint import encode
 from djtt_full_prefight import ready
 from djtt_campaign_flow import SuppliedOutcome
 from djtt_campaign_limb import native_to_donor
 from djtt_crew_health import normalize_health
 from djtt_story_rewards import read
 require(stage.released and stage.done is not None and ready(stage.done),'owned wallet requires completed original prelude and released native start')
 cp=stage.done;plan=stage.plan;root=Path(root);capture_dir=Path(captures) if captures is not None else root
 serial=plan['serial'];prefix=f'match-{serial:04d}'
 initial=(capture_dir/(prefix+'-initial.bin')).read_bytes()
 raw=(capture_dir/(prefix+'-result.bin')).read_bytes()
 summary=(capture_dir/(prefix+'-summary.bin')).read_bytes()
 require(digest(encode(cp))==plan['checkpoint'],'owned wallet source checkpoint differs from native launch')
 native=read_summary(summary,raw,initial,plan);actual=native['result']
 from djtt_owned_win_evidence import native_result_line,protection_line,verify_protection
 protection=verify_protection(plan,lines,requested=protection_requested)
 controlled=None
 if won:
  if captures is None:require_first_win(actual)
  else:require(actual['winners']==1,'installed native win does not select the created character')
  if controlled_request is not None:
   from djtt_owned_win_evidence import verify
   controlled=verify(root,plan,initial,actual,lines,Path(controlled_request).read_bytes())
   require(bool(controlled.get('qa_health_protection'))==(protection is not None),
           'installed timed KO protection differs from the bound application')
  else:
   require(not any(v.startswith('[DJTT-TEST-KO')for v in lines),'owned first win has unlabelled controlled intervention');controlled=None
 else:
  require(controlled_request is None and actual['winners']==2,'native loss does not select the opponent')
  require(not any(line.startswith(('[DJTT-TEST-KO] APPLY ','[DJTT-TEST-KO] APPLIED ')) for line in lines),
          'native loss contradicts an applied controlled KO')
  if captures is None:
   require(actual['code']==33 and actual['fighters'][0]['health']==0,'owned wallet first gate requires actual zero-health passive loss')
 expected=[f"[DJTT-CAMPAIGN] start match={serial} opponent={plan['opponent']} venue={plan['venue']}; native menu setup",
           native_result_line(actual),'[DJTT-SUMMARY-CAPTURE] bytes=2640 io_error=0; original native counters/snapshot, read-only']
 require(all(lines.count(v)==1 for v in expected),'owned wallet result lacks its unique actual original producers')
 bound=[v for v in lines if v.startswith(f'[DJTT-NATIVE-HUB] INPUT-BOUND serial={serial} port=0 ')]
 previous=getattr(stage,'previous_round',None)
 if previous is None:
  launches=[v for v in lines if v.startswith('[DJTT-NATIVE-HUB] LAUNCH ')]
  require(len(launches)==1 and f'checkpoint={plan["checkpoint"]} plan={digest(plan_packet(plan))};'in launches[0],
          'owned wallet launch epoch differs')
  require(balances(cp.profile)==balances(hub.checkpoint.profile),'owned wallet source before balance differs')
 else:
  require(lines.count(stage.launch_line)==1 and plan['checkpoint']==previous['ready_checkpoint']
          and balances(cp.profile)==previous['pending_wallet'],'owned wallet lacks its checked round launch or pending wallet')
 require(len(bound)==1,'owned wallet input epoch differs')
 if protection is not None:
  activation=protection_line(serial,protection['plan'],protection['event'])
  require(lines.index(bound[0])<lines.index(activation)<lines.index(expected[1]),
          'protected QA activation must follow controller binding and precede the result')
 a=actual['fighters'][0];maximum=read(cp.profile,0x90,'f');health=(normalize_health(a['health'],a['capacity'],maximum),maximum,*native_to_donor(a['limb_words']))
 outcome=SuppliedOutcome(digest(encode(cp)),won,native['summary']['fighters'][0]['score_at_summary'],actual['clock'][0]*60+actual['clock'][1],health,actual['code'])
 options={}
 if captures is not None and won and controlled is None and protection is None and a['health']==0:
  options['native_critical']=actual
 done,receipt=services.advance(cp,outcome,**options)
 require(receipt['original_progression_checked'],'owned wallet result lacks checked original progression')
 try:services.advance(done,outcome)
 except ValueError:pass
 else:raise ValueError('owned wallet source accepted duplicate result')
 native_hashes=dict(plan=digest(plan_packet(plan)),initial=digest(initial),result=digest(raw),summary=digest(summary))
 if captures is not None:
  admission=dict(serial=native['initial']['serial'],plan=digest(plan_packet(plan)),
                 initial=native['initial']['capture_sha256'],result=native['summary']['result_sha256'],
                 summary=native['summary']['sha256'])
  intervention=dict(health_protection=protection,timed_ko=controlled) if protection is not None else controlled
  done,receipt=bind_verified_native_result(done,receipt,outcome,**native_hashes,admission=admission,
                                          controller=bound[0],intervention=intervention)
 evidence=dict(schema='djtt-owned-native-win-source-credit-1'if won else'djtt-owned-native-loss-source-credit-1',bank=scope['bank'],menu=scope['menu'],nonce=scope['nonce'],profile=scope['profile'],
  before_hub=digest(hub.encode()),source_before=digest(encode(cp)),**native_hashes,
  native_health=list(health),original_source_receipt=receipt,
  actual_original_producers=list(lines),provisional_performance_scoring=True,duplicate_source_result_refused=True,source_save_published=False)
 if previous is not None:evidence['previous_round']=previous
 if protection is not None:evidence['qa_health_protection']=protection
 if won:evidence.update(controlled_outcome=controlled,human_win_qualified=False,source_scoring_qualified=False)
 installed=captures is not None
 if not installed:
  require(done.phase=='complete','owned wallet source completion remains unqualified')
  return _finish_result(root,hub,serial,done,_after_result_hub(hub,services,done,installed=False),evidence)
 require(done.phase=='complete' or receipt.get('terminal') is False,'owned wallet source completion remains unqualified')
 return PendingResultFrontend(root,hub,services,serial,done,receipt,raw,evidence,started=cp)


def _after_result_hub(hub,services,done,*,installed,ending_receipt=None):
 from djtt_hub import snapshot,RETAIL_SCHEMA
 return snapshot(done,services,retail_venues=hub.proof.get('policy')==RETAIL_SCHEMA,
                 retain_required=installed,ending_receipt=ending_receipt)


def _finish_result(root,hub,serial,done,following,evidence):
 from djtt_story_checkpoint import encode
 require(done.phase=='complete','owned wallet result is not source-complete')
 evidence.update(source_after=digest(encode(done)),after_hub=digest(following.encode()))
 if following.selection['automatic']:
  evidence['required_source_event']=following.selection['sequence_id']
 before,after=balances(hub.checkpoint.profile),balances(done.profile)
 p=dict(bank=evidence['bank'],menu=evidence['menu'],nonce=evidence['nonce'],profile=evidence['profile'],match=serial,token=evidence['before_hub'],plan=evidence['plan'],initial=evidence['initial'],result=evidence['result'],summary=evidence['summary'],receipt=digest(json_bytes(evidence)),next=evidence['after_hub'],cash_before=before['cash'],dp_before=before['dp'],cash_after=after['cash'],dp_after=after['dp'])
 if serial>1:p['protocol']=2
 packet(p);raw=json_bytes(evidence)
 require(len(raw)<=131072,'owned wallet source receipt exceeds native bound')
 write_once(root/'owned-wallet-source-receipt.json',raw);write_once(root/'owned-wallet-next-hub.json',following.encode())
 return p,following,evidence


def physical_round_evidence(started, pending, following, receipt, serial, services, selection):
 """Bind one original compound transition to its verified native winning round."""
 from djtt_native_source_compound import compound_lineup,source_round_binding
 from djtt_full_prefight import key as prefight_key,ready as prefight_ready
 from djtt_story_checkpoint import encode
 from djtt_story_rewards import read
 digest_receipt=digest(json_bytes(receipt))
 require(pending.phase==following.phase=='awaiting_result' and pending.earnings_receipt is None and
         not pending.receipts and pending.sources=={**started.sources,'full_pending_parent':digest_receipt} and
         receipt.get('output_pages_sha256')==digest(pending.state+pending.profile+pending.unlocks+pending.frontend),
         'native round continuation lacks its pending result receipt')
 stage=read(started.state,0x1f4);next_stage=read(following.state,0x1f4)
 require(type(serial)is int and 1<=serial<100 and receipt.get('stage')==stage and
         receipt.get('next_stage')==read(pending.state,0x1f4)==next_stage and
         receipt.get('sequence')==started.sequence and receipt.get('stage_kind')==1 and
         receipt.get('schema')=='djtt-owned-native-stage-receipt-1' and
         receipt.get('played_fight')is True and receipt.get('original_progression_checked')is True and
         receipt.get('won')is True and receipt.get('terminal')is False and
         receipt.get('before_checkpoint_sha256')==digest(encode(started)) and
         isinstance(receipt.get('native_controller_binding'),str) and
         receipt['native_controller_binding'].startswith(f'[DJTT-NATIVE-HUB] INPUT-BOUND serial={serial} port=0 ') and
         all(hexfield(receipt.get(k),64) for k in ('native_plan_sha256','native_initial_sha256','input_sha256','native_summary_sha256')),
         'native round continuation lacks the verified win for this event and stage')
 rng=lambda cp:(cp.rng_words,cp.rng_front,cp.rng_rear,cp.rng_draws)
 require(rng(started)==rng(pending)==rng(following),
         'original round transition changed the result or configuration RNG')
 require(all(prefight_key(pending,kind) not in pending.sources for kind in ('pending','ready','confirmation')),
         'next round already contains unverified pre-fight evidence')
 expected,expected_selection=services.following(pending,receipt,serial+1)
 require(expected is not None and encode(expected)==encode(following) and
         expected_selection==selection and following.sources.get('full_pending_parent')==digest_receipt,
         'original next round differs from its checked source configuration and ancestry')
 prelude=selection.get('preparation') if selection.get('pre_fight') is True else None
 if prelude is not None:
  require(type(prelude)is dict and prelude.get('parent_receipt_sha256')==digest_receipt and
          following.sources.get(prefight_key(following,'pending'))==digest(json_bytes(prelude)) and
          not prefight_ready(following), 'next round lacks its pending pre-fight confirmation')
 else:
  require(prefight_ready(following),'next round has no checked pre-fight preparation')
 scenes=getattr(getattr(services,'args',None),'owned_compound',False)
 binding=source_round_binding(started,following,serial,trailing_scenes=scenes)
 require(compound_lineup(pending,trailing_scenes=scenes)==compound_lineup(following,trailing_scenes=scenes),
         'original next round changed the pending lineup')
 return dict(schema='djtt-owned-round-continuation-evidence-1',**binding,serial=serial,
             source_before=digest(encode(started)),source_pending=digest(encode(pending)),
             next_checkpoint=digest(encode(following)),native_receipt=digest_receipt,
             pending_wallet=balances(pending.profile),
             pending_prefight=digest(json_bytes(prelude)) if prelude is not None else None,
             launch_ready=prefight_ready(following),new_publications=0)


class PendingResultFrontend:
 """Complete original post-fight scenes before authorizing a signed wallet save."""
 def __init__(self,epoch,hub,services,serial,checkpoint,receipt,raw,evidence,*,started=None):
  self.epoch,self.hub,self.services,self.serial=epoch,hub,services,serial
  self.checkpoint,self.receipt,self.raw,self.evidence=checkpoint,receipt,raw,evidence
  self.scene=None
  self.actions=[]
  self.started=started
  self.round=None

 def poll(self,root,log,*,continue_requested=False):
  from djtt_campaign_frontend import PendingScene,replay
  from djtt_story_checkpoint import encode
  scene_card=root/'card.txt'
  if self.round is not None:
   return self.round.poll(root,log) if continue_requested else None
  if self.scene is None:
   if self.checkpoint.phase=='complete':
    from djtt_campaign_scene_only import SE_HASHES,enabled,prepare
    ending=self.receipt if 'full_campaign_authored_finale' in self.checkpoint.sources else None
    hub=_after_result_hub(self.hub,self.services,self.checkpoint,installed=True,ending_receipt=ending)
    if not (hub.selection['automatic'] and hub.selection['sequence_id'] in SE_HASHES and enabled(self.checkpoint)):
     if self.actions:self.evidence['postfight_actions']=self.actions
     return _finish_result(self.epoch,self.hub,self.serial,self.checkpoint,hub,self.evidence)
    from djtt_story_load_probe import SequenceLoadOracle
    services=self.services
    if services.loader is None:services.loader=SequenceLoadOracle(services.args.elf)
    pending,parent=prepare(self.checkpoint,self.receipt,services.args.assets,services.notifier,services.selector,services.loader)
    require(parent['selection']['selection']==hub.selection and parent['new_fight_result'] is False,
            'required source scene differs from the checked original selection')
    self.checkpoint,self.receipt=pending,parent
    action=services.frontend_action(pending,parent)
   else:
    following,selection=self.services.following(self.checkpoint,self.receipt,min(self.serial+1,100))
    if following is not None and self.started is not None and not self.actions:
     record=physical_round_evidence(self.started,self.checkpoint,following,self.receipt,self.serial,self.services,selection)
     write_once(self.epoch/'owned-round-continuation-evidence.json',json_bytes(record))
     if getattr(self.services.args,'owned_compound',False):
      self.round=PendingPhysicalRound(following,selection,record,self.services,self.raw,self.evidence)
      return self.round.poll(root,log) if continue_requested else None
    require(following is None and 'frontend_action' in selection,
            'installed result requires another physical round before its story can settle')
    action=selection['frontend_action']
   require(len(self.actions)<32,'owned result exceeds the source frontend action bound')
   start=log.pos-len(log.rest)
   self.scene=PendingScene(root,self.checkpoint,self.receipt,self.services,start,self.serial,
                           parent_capture=self.raw if not self.actions else None,ack_directory=root/'acks')
   require(self.scene.action==action,'owned result frontend selection differs')
   self.scene.show(scene_card)
   return None
  if not self.scene.poll(log.path,scene_card):return None
  checkpoint,receipt=replay(root,self.checkpoint,self.receipt,self.services,log.path,self.scene.record,
                            parent_capture=self.raw if not self.actions else None,ack_directory=root/'acks')
  require(encode(checkpoint)==encode(self.scene.done) and receipt==self.scene.receipt,
          'owned result changed across original source frontend replays')
  self.actions.append(dict(record=self.scene.record,receipt=receipt))
  self.checkpoint,self.receipt,self.scene=checkpoint,receipt,None
  require(checkpoint.phase=='complete' or receipt.get('terminal') is False,
          'owned result frontend produced contradictory progression')
  from djtt_story_campaign_continuous import publish
  publish(scene_card,b'')
  return None


class PendingPhysicalRound:
 """Keep the previous match result provisional while its next prelude runs."""
 def __init__(self,checkpoint,selection,record,services,result,evidence):
  self.checkpoint,self.record,self.services=checkpoint,record,services
  self.result,self.evidence=result,evidence
  self.scene=None;self.confirmation=None;self.selection=selection

 def poll(self,root,log):
  from djtt_campaign_frontend import PendingScene,replay
  from djtt_full_prefight import ready
  from djtt_story_checkpoint import encode
  if self.record['pending_prefight'] is not None and self.scene is None and self.confirmation is None:
   self.scene=PendingScene(root,self.checkpoint,self.selection['preparation'],self.services,
                           log.pos-len(log.rest),self.record['serial'],parent_capture=self.result,
                           ack_directory=root/'acks')
   require(self.scene.action==self.selection['frontend_action'],'owned next round prelude differs')
   self.scene.show(root/'card.txt')
   return None
  if self.scene is not None:
   if not self.scene.poll(log.path,root/'card.txt'):return None
   checkpoint,receipt=replay(root,self.checkpoint,self.selection['preparation'],self.services,log.path,
                             self.scene.record,parent_capture=self.result,ack_directory=root/'acks')
   require(encode(checkpoint)==encode(self.scene.done) and receipt==self.scene.receipt,
           'owned next round confirmation did not reproduce')
   self.checkpoint=checkpoint
   self.confirmation=dict(record=self.scene.record,receipt=receipt)
   self.scene=None
  require(ready(self.checkpoint),'owned next round lacks confirmed source prelude')
  return self

 def proof(self,plan):
  return {**self.record,'launch_ready':True,'ready_checkpoint':plan['checkpoint'],
          'confirmation':self.confirmation,'prior_result':self.evidence}


def verify_prepared(root,p):
 """No source/native write: validate the receiver's exact proposed two fields."""
 root=Path(root);row=json.loads((root/'owned-wallet-prepared.json').read_bytes())
 require(set(row)=={'schema','request','native_before','native_proposed_after','guest_writes','original_save_dispatched'}and row['schema']=='djtt-owned-native-wallet-prepared-1'and row['request']==digest(packet(p))and row['guest_writes']is False and row['original_save_dispatched']is False,'owned wallet prepare receipt differs')
 before=(root/'owned-wallet-before.bin').read_bytes();after=(root/'owned-wallet-proposed-after.bin').read_bytes()
 require(len(before)==len(after)==0x5910 and digest(before)==row['native_before']and digest(after)==row['native_proposed_after'],'owned wallet prepare snapshots differ')
 proposed=bytearray(before);struct.pack_into('<I',proposed,0x20,p['cash_after']);struct.pack_into('<I',proposed,0x28,p['dp_after'])
 require(bytes(proposed)==after and struct.unpack_from('<I',before,0x20)[0]==p['cash_before']and struct.unpack_from('<I',before,0x28)[0]==p['dp_before'],'owned wallet prepare changes more than its requested credit')
 return row,before,after


def authorization(p,before,after,operation=None):
 fields=[digest(packet(p)),digest(before),digest(after)]
 if operation is not None:
  require(hexfield(operation,64),'checked native settlement operation differs')
  fields.append(operation)
 return ('\n'.join(['DJWA2' if operation is not None else 'DJWA1',*fields])+'\n').encode('ascii')
