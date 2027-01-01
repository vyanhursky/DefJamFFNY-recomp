#!/usr/bin/env python3
"""Game-owned Takeover data service; native UI owns all player input.

Current acceptance is New/Continue, original Crib/phone and final Save/Quit.
Combat/shops are separate integration gates. This service never launches the
native game, writes pad input, chooses a menu row, or fabricates an outcome.
"""
import argparse,json,os,re,time,sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parent))
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_campaign_continuous import publish
from djtt_native_save_journal import NativeSaveJournal
from djtt_native_session_data import character,manifest,nonce,save_ack,hexfield
from djtt_native_new_tutorial import read_character
from djtt_native_cap_photo import validate,_save
from djtt_native_shop_wallet import require_saved_wallet
from djtt_scene_ui import UiTrace
from campaign_slots import fighter,locked

SCHEMA='djtt-owned-native-runtime-1'


def require(ok,message):
 if not ok:raise ValueError(message)


class NativeLog:
 """Bounded incremental reader; positions refer only to complete log lines."""
 def __init__(self,path,start=0):self.path=Path(path);self.pos=start;self.rest=b'';self.calls=[]
 def poll(self):
  rows=[]
  with self.path.open('rb')as f:
   require(f.seek(0,2)>=self.pos,'native log was truncated');f.seek(self.pos)
   block=f.read(4*1024*1024)
  start=self.pos-len(self.rest);self.pos+=len(block)
  parts=(self.rest+block).split(b'\n');self.rest=parts.pop()
  require(len(self.rest)<=1048576,'native log line exceeds bound')
  for raw in parts:
   require(len(raw)<=1048576,'native log line exceeds bound');end=start+len(raw)+1
   line=raw.removesuffix(b'\r').decode('ascii','replace');rows.append((start,end,line));start=end
   if line.startswith('[FUNCCALL] '):self.calls.append(line[11:].strip().lower())
  # TutorialRuntime needs only these current UI callbacks, not an unbounded
  # accumulated history. Its evidence parser has its own incremental cursor.
  self.calls=self.calls[-512:];return rows
 def interval(self,start,end,target):
  require(type(start)is int and type(end)is int and 0<=start<end<=self.pos-len(self.rest)and end-start<=256*1024*1024,'native save interval exceeds bound')
  with self.path.open('rb')as src,target.open('xb')as out:
   src.seek(start);remaining=end-start
   while remaining:
    block=src.read(min(remaining,65536));require(bool(block),'native save interval truncated');out.write(block);remaining-=len(block)


def runtime_args(config,root,index=0):
 from djtt_full_campaign_entry import parser,options
 values=[]
 for key in('elf','assets','host','data_root'):
  values+=['--'+key.replace('_','-'),str(config[key])]
 values+=['--work',str(root),'--initialization-only','--source-tutorial-dialogue','--source-dialogue','--source-dialogue-scroll','--takeover-ui','--return-to-hub']
 for key in('narration_scenes','narration_voices'):
  if config.get(key):values+=['--'+key.replace('_','-'),str(config[key])]
 args=options(parser().parse_args(values));args.native_profile_index=index;return args


def new_character_args(config,root,index,*,compound=False,owned_imports=False):
 # New characters use the audited original area exclusions. Saved campaigns
 # instead inherit their own checked Hub policy; old QA saves never migrate.
 args=runtime_args(config,root,index);args.retail_hub_offers=True;args.owned_compound=compound;args.owned_imports=owned_imports;return args


class Runtime:
 def __init__(self,config,root,process,log,*,log_start=0):
  require(config.get('schema')==SCHEMA and hexfield(config.get('bank'),16)and hexfield(process,64),'native runtime configuration differs')
  self.combat=os.environ.get('RECOMP_DJTT_SESSION_COMBAT')==process
  self.compound=self.combat and os.environ.get('RECOMP_DJTT_SESSION_COMPOUND')==process
  venue_pack=config.get('venue_pack_sha256')
  self.owned_imports=self.combat and hexfield(venue_pack,64) and os.environ.get('RECOMP_DJTT_OWNED_VENUE_PACK')==venue_pack
  self.gym=None
  if self.combat and all(os.environ.get(key)=='1' for key in (
      'RECOMP_DJTT_DEVELOPMENT_GYM', 'RECOMP_DJTT_NATIVE_SHOP_PROBE', 'RECOMP_TEST_OBSERVATIONS')):
   self.gym=Path(os.environ['RECOMP_DJTT_NATIVE_SHOP_TRACE'])
   require(self.gym.is_absolute() and self.gym.resolve()==self.gym and self.gym.is_dir()
           and not any(self.gym.iterdir()), 'installed Gym QA requires an empty private trace directory')
  self.match_serial=1
  self.previous_settlement='0'*64
  self.config=config;self.root=Path(root);self.process=process;self.log=NativeLog(log,log_start);self.scope=None;self.services=None;self.service_cache={};self.opening=None
  self.root.mkdir(parents=True,exist_ok=True)
  for name in('acks','input','contexts'): (self.root/name).mkdir(exist_ok=True)
  self.journal=NativeSaveJournal(config['data_root'],config['bank'])
  from djtt_owned_settlement import Settlements
  from djtt_owned_initial import InitialSnapshots
  from djtt_owned_crib_save import CribSaves
  modern=os.environ.get('RECOMP_DJTT_PHONE_EVENTS')=='1'
  self.initial_snapshots=InitialSnapshots(self.journal,require_bound_io=modern)
  self.settlements=Settlements(self.journal,require_checked=modern)
  self.crib_saves=CribSaves(self.journal,require_bound_io=modern)
  # The signed file may belong to a newer operation in another journal.
  # Validate old abandonment against the final pair before exposing profiles.
  deferred_outcomes=[]
  self.initial_snapshots.recover(deferred_outcomes=deferred_outcomes)
  self.settlements.recover(deferred_outcomes=deferred_outcomes)
  self.crib_saves.recover()
  for check in deferred_outcomes:check()
  profiles,damaged=self.prepare_menus(1)
  publish(self.root/'ready.json',json_bytes(dict(schema=SCHEMA,bank=config['bank'],process=process,new_game=not damaged,continue_profiles=profiles,combat=self.combat,shops=False)))
  publish(self.root/'ready.txt',f'DJRD1\n{config["bank"]}\n{process}\n'.encode('ascii'))
 def dialogue_profile(self,index):
  s=self.scope
  if s is None or s.get('who',{}).get('native_profile_index')!=index or s.get('parent') is None:
   return None
  return self.signed_profile(s)

 def signed_profile(self,s):
  index=s['who']['native_profile_index']
  saved=self.journal.load(index,check_native=False)
  require(saved is not None and saved['registry']['commit']==s['parent']
          and saved['registry']['fighter']==s['who'], 'signed profile owner differs')
  return (self.journal.root/'native-snapshots'/(saved['registry']['native_snapshot']+'.bin')).read_bytes()

 def service(self,index=0,*,hub=None):
  require(type(index)is int and 0<=index<4,'native service profile index differs')
  if index not in self.service_cache:
   from djtt_campaign_full import FullCampaignServices
   args=runtime_args(self.config,self.root/f'source-{index}',index)
   args.native_cap_photo=lambda: self.dialogue_profile(index)
   args.native_cap_photo_cache=Path(self.config['data_root'])/'cache'/'fighter-portraits-v1'
   args.owned_compound=self.compound
   args.owned_imports=getattr(self,'owned_imports',False)
   self.service_cache[index]=FullCampaignServices(args)
  self.services=self.service_cache[index]
  if hub is None and self.scope is not None and self.scope.get('who',{}).get('native_profile_index')==index:hub=self.scope.get('hub')
  if hub is not None:
   from djtt_hub import SCHEMA,RETAIL_SCHEMA
   from djtt_hub_venue_policy import SOURCE_MARKER,POLICY_HASH,require_saved_policy
   policy=hub.proof.get('policy');require(policy in(SCHEMA,RETAIL_SCHEMA),'saved Hub venue policy differs')
   retail=policy==RETAIL_SCHEMA
   require(not retail or hub.checkpoint.sources.get(SOURCE_MARKER)==POLICY_HASH,'original Hub venue policy lacks its source marker')
   require_saved_policy(hub.checkpoint,retail);self.services.args.retail_hub_offers=retail
  return self.services
 def catalog_path(self,serial,index=None):
  # In the installed transport, the catalogue is a stable snapshot. Native
  # admission binds each use to the actual picker serial and derived nonce.
  stem='profiles'if os.environ.get('RECOMP_DJTT_PHONE_EVENTS')=='1'else f'menu-{serial}'
  return self.root/(stem+('.txt'if index is None else f'-capsule-{index}.txt'))
 def prepare_menus(self,first):
  from djtt_native_named_map_data import current_source_capsule
  from djtt_hub import decode_hub
  rows=[];capsules={};damaged=[]
  modern=os.environ.get('RECOMP_DJTT_PHONE_EVENTS')=='1'
  for index in range(4):
   try:
    saved=self.journal.load(index)
    if saved is None:continue
    registry=saved['registry'];who=registry['fighter'];hub=decode_hub(saved['source']['checkpoint'],self.service(index))
    capsule,_=current_source_capsule(hub,self.service(index,hub=hub),index,self.config['phone_asset'],battle_ready=self.combat,first_serial=self.match_serial)
    native=self.journal.native_path(who).read_bytes();require_saved_wallet(hub,native)
    row=character(index,native,registry['commit'],hub.encode(),capsule)
   except (ValueError,OSError,KeyError,TypeError) as error:
    if not modern:raise
    damaged.append(dict(index=index,reason=str(error)))
    continue
   capsules[index]=capsule;rows.append(row)
  if modern:
   report=self.root/'profile-repair.json'
   if damaged:publish(report,json_bytes(dict(schema='djtt-native-profile-repair-1',profiles=damaged)))
   else:report.unlink(missing_ok=True)
   for index in range(4):
    file=self.catalog_path(1,index)
    if index in capsules:publish(file,capsules[index])
    else:file.unlink(missing_ok=True)
   file=self.catalog_path(1)
   if rows:publish(file,manifest(self.config['bank'],1,nonce(self.process,1),rows))
   else:file.unlink(missing_ok=True)
  else:
   for serial in range(first,min(first+64,0xffffffff)+1):
    if rows:
     for index,raw in capsules.items():publish(self.catalog_path(serial,index),raw)
     publish(self.catalog_path(serial),manifest(self.config['bank'],serial,nonce(self.process,serial),rows))
    else:self.catalog_path(serial).unlink(missing_ok=True)
  return len(rows),bool(damaged)
 def begin_new(self,serial,current_nonce,start):
  require(self.scope is None and current_nonce==nonce(self.process,serial),'new native episode overlaps or has a stale nonce')
  require(not(self.root/'profile-repair.json').exists(),'repair the damaged native campaign profile before creating another')
  native=self.root/f'episode-{serial}';native.mkdir(exist_ok=False)
  if self.opening is None:
   from djtt_narration_scene import ScenePacks
   from djtt_narration_voice import Voices
   c=self.config;packs=ScenePacks(Path(c['narration_scenes']),Path(c['elf']),Path(c['assets']));voices=Voices(Path(c['narration_voices']),Path(c['elf']),Path(c['assets']).parent)
   self.opening=(packs.image(dict(kind='notification',notification=1)),voices.voice(dict(kind='notification',notification=1)))
  opening,voice=self.opening;token=digest(json_bytes(dict(policy=SCHEMA,scene=opening['evidence'],voice=voice['evidence'],bank=self.config['bank'],nonce=current_nonce)))
  for ext,data in(('.scene',opening['scene']),('.voice',voice['voice'])):write_once(self.root/(token+ext),data)
  card=(f'DJTS4\n{token}\n480 272\nSHA256 '+digest(opening['scene'])+' '+digest(voice['voice'])+'\nTHE TAKEOVER\nOpening story\n\n').encode('ascii')
  self.scope=dict(kind='new',serial=serial,nonce=current_nonce,start=start,native=native,opening_token=token,trace=UiTrace(start),phase='opening',tutorial=None)
  publish(self.root/'card.txt',card)
 def begin_continue(self,serial,current_nonce,request,start):
  require(self.scope is None and current_nonce==nonce(self.process,serial),'Continue native episode overlaps or has a stale nonce')
  packet=self.catalog_path(serial).read_bytes();require(digest(packet)==request,'Continue request differs from current prepared manifest')
  self.scope=dict(kind='continue',serial=serial,nonce=current_nonce,start=start,request=request,phase='profile',tutorial=None)
 def bind_continue(self,serial,index,commit,token):
  s=self.scope;require(s is not None and s['kind']=='continue'and s['phase']=='profile'and s['serial']==serial,'Continue profile is outside its native episode')
  saved=self.journal.load(index);require(saved is not None and saved['registry']['commit']==commit,'Continue source parent differs')
  from djtt_hub import decode_hub
  from djtt_native_named_map_data import current_source_capsule
  hub=decode_hub(saved['source']['checkpoint'],self.service(index));raw,source=current_source_capsule(hub,self.service(index,hub=hub),index,self.config['phone_asset'],battle_ready=self.combat,first_serial=self.match_serial)
  require(token==digest(hub.encode())and raw==self.catalog_path(serial,index).read_bytes(),'Continue admitted source capsule differs')
  s.update(hub=hub,source=source,who=saved['registry']['fighter'],slot=saved['registry']['slot'],parent=commit,phase='active')
  self.prepare_required_match(s)
 def poll_opening(self):
  s=self.scope
  if s is None or s['kind']!='new':return
  if s['phase']=='opening':
   trace=s['trace'];trace.poll(self.log.path,limit=self.log.pos-len(self.log.rest));token=s['opening_token']
   if token not in trace.scene_ends and token not in trace.acks:return
   require(token in trace.pages and token not in trace.voice_failures,'opening ended without its real native renderer')
   opening,voice=self.opening
   expected={(token,'scene',digest(opening['scene']),len(opening['scene'])),(token,'voice',digest(voice['voice']),len(voice['voice']))}
   require(expected.issubset(set(trace.blobs)),'native opening media bytes differ')
   route='natural'if token in trace.scene_ends else'skip'
   write_once(s['native']/'opening-confirmed.json',json_bytes(dict(token=token,route=route,log_end=self.log.pos-len(self.log.rest))))
   s['opening_route']=route
   if self.config.get('profile_first') is True:
    from djtt_native_opening_dialogue import OpeningDialogue
    s['opening_dialogue']=OpeningDialogue(self.config['elf'],self.config['assets'],self.root,s['nonce'])
    s['phase']='opening-dialogue'
   else:self.complete_opening(s)
  if s['phase']=='opening-dialogue':
   trace=s['trace'];trace.poll(self.log.path,limit=self.log.pos-len(self.log.rest))
   if not s['opening_dialogue'].advance(trace):return
   scene=s['opening_dialogue']
   write_once(s['native']/'opening-dialogue-confirmed.json',json_bytes(dict(event=933,pages=scene.index,source=scene.event['sha256'])))
   self.complete_opening(s)
  receipt=s['native']/'native-character.txt'
  if s['phase']=='tutorial-pending'and receipt.exists():
   from djtt_native_new_hub import AttachedNewCharacterTutorial
   who=read_character(receipt.read_bytes(),self.config['bank'],s['serial']);require(who['episode']==s['nonce'],'new native character episode differs')
   s['tutorial']=AttachedNewCharacterTutorial(new_character_args(self.config,self.root/'source',who['index'],compound=self.compound,owned_imports=getattr(self,'owned_imports',False)),who,s['native']/'source',self.root,native_directory=s['native'],asset=self.config['phone_asset'],battle_ready=self.combat,first_serial=self.match_serial)
   s['phase']='tutorial'
  if s['phase']=='tutorial':
   tutorial=s['tutorial'];tutorial.advance(self.log,time.monotonic())
   require(not tutorial.error,'source tutorial failed: '+str(tutorial.error))
   # Production must never emit the QA input protocol or pad pulses.
   require(not any((tutorial.root/'input').iterdir())and not tutorial.live.read_bytes(),'production source tutorial generated control input')
   if tutorial.finished is not None:
    c=tutorial.character;who=fighter(c['name'],_save.folder_name(c['name']),c['index'])
    require(self.journal.load(c['index'])is None,'New attempted to replace a registered campaign character')
    s.update(hub=tutorial.hub,source=tutorial.hub_source,who=who,slot='native-'+who['native_profile_id'].lower(),parent=None,request=digest((s['native']/'new-hub-attach.txt').read_bytes()),phase='active')
 def complete_opening(self,s):
  publish(self.root/'card.txt',b'')
  publish(s['native']/'intro-complete.txt',f'DJNI1\n{self.config["bank"]}\n{s["serial"]}\n{s["opening_route"]}\n'.encode('ascii'))
  s['phase']='creator'
 def phone_projection(self,s,end,target,*,require_save,operation=None,boundary=None):
  if os.environ.get('RECOMP_DJTT_PHONE_EVENTS')=='1':
   from djtt_phone_events import replay
   return replay(s['hub'],self.service(s['who']['native_profile_index']),s['source'],self.root/'phone.events',
                 bank=self.config['bank'],process=self.process,serial=s['serial'],operation=operation,
                 boundary=boundary,require_exit=require_save)
  from djtt_native_phone_reads import replay
  self.log.interval(s.get('read_start',s['start']),end,target)
  return replay(s['hub'],self.service(s['who']['native_profile_index']),s['source'],target,require_save=require_save,require_reads=False)
 def close(self,serial,current_nonce,request,end,is_new):
  s=self.scope;require(s is not None and s['phase']=='active'and s['serial']==serial and s['nonce']==current_nonce and s['request']==request and(s['kind']=='new')==is_new,'native Save/Quit closure differs from active source episode')
  final=s.get('final_save')
  operation=None
  boundary=None
  if os.environ.get('RECOMP_DJTT_PHONE_EVENTS')=='1':
   require(final is not None and final['done'],'owned Save/Quit has no staged publication; legacy fallback refused')
   operation=(final['request']['ordinal'],final['operation'])
   from djtt_phone_events import executed_boundary
   boundary=executed_boundary(final['request'],final['operation'])
  following,proof=self.phone_projection(s,end,self.root/f'closed-{serial}-phone.log',require_save=True,operation=operation,boundary=boundary)
  following,_=self.project_gym(s,following)
  audit=s['tutorial'].audit()if is_new else None
  native=self.journal.native_path(s['who']).read_bytes();validate(native);require_saved_wallet(following,native)
  evidence=digest(json_bytes(dict(schema=SCHEMA,bank=self.config['bank'],serial=serial,nonce=current_nonce,request=request,reads=proof,tutorial=audit,native=digest(native))))
  if final is not None:
   require(final['done']and final['payload']==following.encode()and final['receipt']['publication']['commit']==s['parent']and final['receipt']['publication']['native_snapshot']==digest(native),'final native Save/Quit differs from its already published pair')
   receipt=final['receipt']['publication']
  else:receipt=self.journal.publish(s['slot'],following.encode(),s['who'],native,expected=s['parent'],evidence=evidence)
  write_once(self.root/f'save-{serial}.json',json_bytes(dict(receipt=receipt,replay=proof,tutorial=audit)))
  self.prepare_menus(serial+1)
  publish(self.root/f'save-{serial}.txt',save_ack(self.config['bank'],serial,current_nonce,request,receipt['commit'],digest(native),digest(following.encode())))
  if 'frontier' in s:publish(self.root/'card.txt',b'')
  s['phase']='await-save-ack'

 def prepare_required_match(self,s):
  if not self.combat:return
  self.root.joinpath('required-frontier.json').unlink(missing_ok=True)
  if s.pop('frontier',None):publish(self.root/'card.txt',b'')
  hub=s['hub'];who=s['who'];profile=who['native_profile_index'];token=digest(hub.encode())
  if 'authored_ending' in hub.proof:
   self.show_hub_status(s,token,'complete','Story complete','Use Save/Quit in the Crib when you are ready.')
   return
  if not hub.selection['automatic']:
   if not s['source']['native_venues']:
    self.show_hub_status(s,token,'unavailable','No playable fights on this build',
                         'Use Save/Quit in the Crib to keep your campaign progress.')
   return
  from djtt_owned_cap_plan import required_choice,UnsupportedOwnedChoice
  try:
   cp,_,venue,pin=required_choice(hub,self.service(profile),serial=self.match_serial)
  except UnsupportedOwnedChoice as reason:
   self.show_hub_status(s,token,'unavailable','Required story event unavailable',
                        f'{reason}. Use Save/Quit in the Crib to keep your progress.')
   return
  s['required_match']=dict(event=cp.sequence,source=venue,pin=pin,token=token)
  from djtt_native_hub_data import required_match_request
  publish(self.root/'required-match.txt',required_match_request(self.config['bank'],s['serial'],profile,s['nonce'],token,venue,pin,cp.sequence))

 def show_hub_status(self,s,token,status,title,body):
  state=dict(bank=self.config['bank'],menu=s['serial'],nonce=s['nonce'],profile=s['who']['native_profile_index'],
             hub=token,status=status,event=s['hub'].selection['sequence_id'],detail=body)
  s['frontier']=state
  publish(self.root/'required-frontier.json',json_bytes(state))
  publish(self.root/'card.txt',f'DJTB1\nTHE TAKEOVER\n{title}\n{body}\n'.encode('ascii'))

 def capture_character_context(self,line,*,end=None):
  from djtt_native_cap_context import load,derive
  from djtt_native_shop_wallet import balances
  m=re.fullmatch(r'\[DJTT-NATIVE-CAP\] CONTEXT menu=(\d+) ordinal=(\d+) profile=([0-3]) source=(\d+) pin=(\d+) nonce=([0-9a-f]{64}) token=([0-9a-f]{64}) request=([0-9a-f]{64}); read-only native (Map confirmation|required Crib entry)',line)
  s=self.scope;require(m is not None and s is not None and s['phase']=='active','native CAP context is outside current owned episode')
  menu,ordinal,index,source,pin=map(int,m.groups()[:5]);expected=dict(bank=self.config['bank'],menu=s['serial'],nonce=s['nonce'],profile=s['who']['native_profile_index'],name=s['who']['name'],token=digest(s['hub'].encode()),source=source,pin=pin)
  required=s.get('required_match')
  valid_choice=(source,pin,expected['token'])==(required['source'],required['pin'],required['token']) if required else any(
      v['source_id']==source and v['fe_id']==pin for v in s['source']['native_venues'])
  origin='required Crib entry' if required else 'Map confirmation'
  require(m[9]==origin and menu==s['serial'] and index==expected['profile'] and valid_choice,'native CAP context is not a current owned choice')
  context=load(self.root,ordinal,expected=expected,line=line,required=required is not None);proof=derive(context,Path(self.config['host'])/'default.xbe')
  require(proof['native_wallet']==balances(s['hub'].checkpoint.profile),'native CAP context wallet is not source owned')
  records=s.setdefault('cap_contexts',[]);require(not any(p['metadata']['ordinal']==ordinal for p in records),'native CAP context repeated')
  write_once(self.root/f'cap-context-{ordinal:04d}.json',json_bytes(proof));records.append(proof)
  if os.environ.get('RECOMP_DJTT_OWNED_CAP_INIT')=='1':
   require(self.combat or os.environ.get('RECOMP_TEST_OBSERVATIONS')=='1','owned CAP initialization requires installed battle transport or QA observations')
   from djtt_owned_cap_plan import prepare
   directory=Path(os.environ['RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR']);require(directory.resolve()==directory,'owned CAP initialization output root differs')
   if os.environ.get('RECOMP_DJTT_OWNED_CAP_PREFIGHT')=='1':
    from djtt_owned_cap_prefight import Prefight
    require(type(end)is int and end>0 and 'initialization'not in s,'owned source prelude overlaps another fight or lacks its log boundary')
    phone_hub,phone_proof=self.phone_projection(s,end,self.root/f'phone-before-cap-{ordinal:04d}.log',require_save=False)
    write_once(self.root/f'phone-before-cap-{ordinal:04d}.json',json_bytes(phone_proof))
    capture=directory/f'epoch-{self.match_serial:04d}' if self.combat else directory
    s['initialization']=Prefight(self.root,capture,self.service(index),s['hub'],proof,end,
        phone_projection=(phone_hub,phone_proof),serial=self.match_serial,
        predecessor=self.previous_settlement if self.combat else None)
   else:
    cp,plan,selection=prepare(s['hub'],self.service(index),proof)
    self.publish_initialization(cp,plan,selection,directory)

 def publish_initialization(self,cp,plan,selection,directory):
  from djtt_owned_cap_plan import packet
  from djtt_native_hub_data import launch_epoch_request
  from djtt_story_checkpoint import encode
  raw=packet(plan);write_once(directory/'owned-selection.json',json_bytes(selection));write_once(directory/'owned-checkpoint.json',encode(cp));write_once(directory/'owned-plan.json',json_bytes(plan));write_once(Path(os.environ['RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR'])/f"plan-{plan['serial']:04d}.txt",raw)
  publish(Path(os.environ['RECOMP_DJTT_NATIVE_LAUNCH']),launch_epoch_request(digest(self.scope['hub'].encode()),plan['source'],plan['serial'],plan['checkpoint'],digest(raw)))
 def poll_initialization(self):
  s=self.scope
  if s is None or s['phase']!='active':return
  stage=s.get('initialization')
  if stage is None or stage.released or(s['kind']=='new'and os.environ.get('RECOMP_DJTT_OWNED_INITIAL_SAVE')=='1'and s['parent']is None)or not stage.poll(self.log.path):return
  publish(self.root/'card.txt',b'')
  self.publish_initialization(stage.done,stage.plan,stage.proof,stage.capture);stage.released=True


 def gym_purchase_context(self,s):
  require(s.get('gym_entered') and s['parent'] is not None
          and 'initialization' not in s and 'final_save' not in s,
          'Gym callback is outside its current checked Crib Save scope')
  who=s['who'];current=self.journal.load(who['native_profile_index'])
  require(current is not None and current['registry']['commit']==s['parent'],
          'native Gym callback signed parent differs')
  purchases=s.get('gym_purchases',[])
  return who,self.journal.native_path(who).read_bytes(),purchases[-1] if purchases else None

 def capture_gym_confirmation(self,s,line):
  import struct
  from djtt_native_shop_observation import training_cost
  from djtt_native_shop_wallet import balances
  who,native,previous=self.gym_purchase_context(s)
  match=re.fullmatch(r'\[DJTT-NATIVE-GYM\] CONFIRM batch=([1-9][0-9]{0,3}) profile=([0-3]) '
      r'levels=([0-9]{1,2}(?:,[0-9]{1,2}){4}) dp=([0-9]{1,10}) cost=([1-9][0-9]{0,9}); '
      r'bank=([0-9a-f]{16}) menu=([0-9]{1,10}) nonce=([0-9a-f]{64})',line)
  require(match is not None and match[2]==str(who['native_profile_index']) and match[6]==self.config['bank']
          and match[7]==str(s['serial']) and match[8]==s['nonce'] and 'gym_confirmation' not in s,
          'original Gym confirmation owner or order differs')
  serial=int(match[1]); confirmed=s.setdefault('gym_confirmations',[])
  require(serial<=4096 and (not confirmed or serial==confirmed[-1]['batch']+1),
          'original Gym confirmation sequence differs')
  amounts=list(map(int,match[3].split(',')))
  require(match[3]==','.join(map(str,amounts)), 'original Gym confirmation has noncanonical amounts')
  profile=previous['after'] if previous is not None else native
  offset=0xfc if previous is not None else 0x17c
  levels=struct.unpack_from('<5I',profile,offset)
  rows=[(attribute,amount,training_cost(levels[attribute],amount))
        for attribute,amount in enumerate(amounts) if amount]
  dp=(previous['row']['after'] if previous is not None else balances(s['hub'].checkpoint.profile))['dp']
  cost=sum(row[2] for row in rows)
  require(rows and match[4]==str(dp) and cost==int(match[5])<=dp,
          'original Gym confirmation cost or available points differ')
  s['gym_confirmation']=dict(batch=serial,marker=line,rows=rows,received=0)

 def capture_gym_expiry(self,s,line):
  who,_,_=self.gym_purchase_context(s)
  batch=s.get('gym_confirmation')
  match=re.fullmatch(r'\[DJTT-NATIVE-GYM\] EXPIRED batch=([1-9][0-9]{0,3}) profile=([0-3]) '
      r'received=([0-4]) reason=(movie|travel); bank=([0-9a-f]{16}) menu=([0-9]{1,10}) nonce=([0-9a-f]{64})',line)
  require(match is not None and batch is not None
          and match[1]==str(batch['batch']) and match[2]==str(who['native_profile_index'])
          and match[3]==str(batch['received']) and match[5]==self.config['bank']
          and match[6]==str(s['serial']) and match[7]==s['nonce'],
          'original Gym expiry owner, batch or received row count differs')
  batch['expiry']=line
  s['gym_confirmations'].append(s.pop('gym_confirmation'))

 def capture_expired_gym_dispatch(self,s,line):
  who,_,_=self.gym_purchase_context(s)
  match=re.fullmatch(r'\[DJTT-NATIVE-GYM\] HELD batch=([1-9][0-9]{0,3}) serial=([1-9][0-9]{0,3}) '
      r'profile=([0-3]) row=([0-4]) levels=([1-9][0-9]?); '
      r'bank=([0-9a-f]{16}) menu=([0-9]{1,10}) nonce=([0-9a-f]{64})',line)
  require(match is not None and match[3]==str(who['native_profile_index'])
          and match[6]==self.config['bank'] and match[7]==str(s['serial']) and match[8]==s['nonce'],
          'expired Gym dispatch owner differs')
  batch=next((entry for entry in reversed(s.get('gym_confirmations',[])) if str(entry['batch'])==match[1]),None)
  require(batch is not None and 'expiry' in batch, 'expired Gym dispatch has no original expiry')
  ordinal,row,quantity=int(match[2]),int(match[4]),int(match[5])
  require(s.get('gym_callback_ordinal',0)<ordinal<=4096 and any((row,quantity)==(attribute,amount)
         for attribute,amount,_ in batch['rows'][batch['received']:]),
         'expired Gym dispatch differs from its unspent row')
  held=batch.setdefault('held',[])
  require(all(prior['row']!=row for prior in held),'expired Gym dispatch duplicated')
  held.append(dict(row=row,serial=ordinal,marker=line))
  s['gym_callback_ordinal']=ordinal

 def capture_gym_purchase(self,s,line):
  from djtt_native_shop_observation import gym_attribute_purchase
  who,native,previous=self.gym_purchase_context(s)
  marker=re.match(r'^\[DJTT-NATIVE-GYM\] OWNED serial=(\d+) ',line)
  require(marker is not None, 'native Gym callback ordinal differs')
  ordinal=int(marker[1]);batch=s.get('gym_confirmation')
  require(batch is not None, 'native Gym callback has no original confirmation')
  purchases=s.setdefault('gym_purchases',[])
  # Six attributes of at most 50 stored levels, with a positive increment
  # for every purchase, bound the complete pending set.
  require(len(purchases)<300 and s.get('gym_callback_ordinal',0)<ordinal<=4096,
          'native Gym purchase count or order differs')
  activity=s.setdefault('shop_activity',[])
  last=activity[-1] if activity else previous
  row,after,levels,entry_bit_set=gym_attribute_purchase(self.gym,ordinal,index=who['native_profile_index'],
      name=who['name'],line=line,native=native,
      prior=last['after'] if last is not None else None,owner=(self.config['bank'],s['serial'],s['nonce']),
      visited_shops=s.get('visited_shops',0),outfit_refresh=bool(last and last.get('outfit_refresh')))
  from djtt_native_shop_wallet import balances
  upfront=activity[-1]['row']['after'] if activity else balances(s['hub'].checkpoint.profile)
  require(upfront==row['before'], 'native Gym opening wallet differs')
  attribute,amount,cost=batch['rows'][batch['received']]
  require(row['arguments']==[attribute,amount] and row['before']['dp']-row['after']['dp']==cost,
          'native Gym callback differs from the next confirmed row')
  training=({'strength':levels} if attribute==0 else
            {'attribute':dict(index=attribute,**levels)})
  purchased=dict(row=row,after=after,entry_bit_set=entry_bit_set,**training)
  purchases.append(purchased);activity.append(purchased)
  s['gym_callback_ordinal']=ordinal
  batch['received']+=1
  if batch['received']==len(batch['rows']):
   s['gym_confirmations'].append(s.pop('gym_confirmation'))

 def capture_store_purchase(self,s,line):
  from djtt_native_shop_observation import store_purchase
  from djtt_native_shop_wallet import balances
  marker=re.match(r'^\[DJTT-NATIVE-STORE\] OWNED serial=(\d+) ',line)
  require(marker is not None and s.get('parent') and 'initialization' not in s and 'final_save' not in s,
          'original shop callback is outside its active signed profile')
  who=s['who'];ordinal=int(marker[1])
  activity=s.setdefault('shop_activity',[])
  signed=self.journal.load(who['native_profile_index'])
  require(signed is not None and signed['registry']['commit']==s['parent'] and signed['registry']['fighter']==who,
          'original store parent differs from the active signed fighter')
  place=s.get('retail_movie')
  require(place in (1,2,3,4) and f' place={place} ' in line,'original store callback differs from the active storefront')
  row,after=store_purchase(self.gym,ordinal,index=who['native_profile_index'],name=who['name'],line=line,
        native=self.journal.native_path(who).read_bytes(),prior=activity[-1]['after'] if activity else None,
        owner=(self.config['bank'],s['serial'],s['nonce']),visited_shops=s.get('visited_shops',0),
        preview=s.pop('retail_preview',None),checkout=s.get('retail_checkout'),
        outfit_refresh=bool(activity and activity[-1].get('outfit_refresh')))
  before=activity[-1]['row']['after'] if activity else balances(s['hub'].checkpoint.profile)
  require(1<=row['shop']<=4 and ordinal>s.get('gym_callback_ordinal',0) and row['before']==before
          and row['after']['dp']==before['dp'] and row['after']['cash']!=before['cash'],
          'original store wallet transition differs')
  activity.append(dict(row=row,after=after));s['gym_callback_ordinal']=ordinal

 def note_store_preview(self,s,line):
  if line.startswith('[FUNCCALL] Crib.Go2Place('):
   for key in ('retail_place','retail_movie','retail_preview','retail_checkout'):s.pop(key,None)
   return
  if line.startswith('[FUNCCALL] Control.GetScreenInfo('):
   s.pop('retail_preview',None)
   s.pop('retail_checkout',None)
   place=s.get('retail_place')
   movies={1:'clothing',2:'tattoo',3:'barber',4:'jeweller'}
   if place in movies and line==f'[FUNCCALL] Control.GetScreenInfo(story/{movies[place]}.swf)':
    s['retail_movie']=place
   else:s.pop('retail_movie',None)
  if 'retail_movie' not in s:return
  if line=='[FUNCCALL] CreatePlayer.ForceUpdate()' and (activity:=s.get('shop_activity')):
   last=activity[-1]
   if last['row']['shop']==s['retail_movie'] and last['row']['action']=='purchase':
    last['outfit_refresh']=True
  if s['retail_movie']==2 and (part_list:=re.fullmatch(r'\[FUNCCALL\] Shops.ResetItemList\((\d{1,2})\)',line)):
   s['retail_checkout']=(int(part_list[1]),None)
  if s['retail_movie']==3 and (part:=re.fullmatch(r'\[FUNCCALL\] CreatePlayer.AllowItem\((\d{1,2}),(\d{1,10})\)',line)):
   s['retail_checkout']=tuple(map(int,part.groups()))
  if line=='[FUNCCALL] CreatePlayer.Record(0)':
   s.pop('retail_preview',None)
  if part:=re.fullmatch(r'\[FUNCCALL\] CreatePlayer.SelectPart\((\d{1,2}),(-?\d{1,10}),(\d{1,3})\)',line):
   s['retail_preview']=tuple(map(int,part.groups()))
  if (preview:=s.get('retail_preview')) and (option:=re.fullmatch(r'\[FUNCCALL\] CreatePlayer.SetPartOption\((\d{1,2}),(\d{1,3})\)',line)):
   slot,value=map(int,option.groups())
   if slot==preview[0]:s['retail_preview']=(*preview[:3],value)

 def project_gym(self,s,following,cache=None):
  require('gym_confirmation' not in s, 'Crib Save-Yes precedes the complete original Gym confirmation')
  purchases=s.get('shop_activity',s.get('gym_purchases'))
  if not purchases:
   if cache is not None and s.get('parent') is not None:
    from djtt_native_cap_photo import FILE_DELTA
    from djtt_native_shop_observation import SHOP_VISITS,checked_shop_visits
    parent=self.signed_profile(s)
    require(checked_shop_visits(parent[FILE_DELTA+SHOP_VISITS],cache[SHOP_VISITS],s.get('visited_shops',0)),
            'original Crib Save changed unwitnessed shop visit flags')
   return following,None
  from djtt_native_shop_wallet import operation,apply
  from djtt_native_shop_observation import same_shop_profile
  if cache is not None:
   require(same_shop_profile(purchases[-1]['after'],cache,visited_shops=s.get('visited_shops',0),
                            outfit_refresh=purchases[-1].get('outfit_refresh',False)),
           'Crib Save-Yes cache differs from the last original shop transaction')
  evidence=[]
  for purchase in purchases:
   row=purchase['row']
   refund_of=None
   if row['action']=='refund':
    refunded={item['refund_of'] for item in following.wallet if item['refund_of']}
    sold=next((item for item in reversed(following.wallet)
           if item['episode']==s['nonce'] and item['action']=='purchase' and item['shop']==row['shop']
           and item['arguments']==row['arguments'] and item['operation'] not in refunded),None)
    require(sold is not None,'original store refund has no current matching purchase')
    refund_of=sold['operation']
   debit=operation(following,bank=self.config['bank'],episode=s['nonce'],
       index=row['index'],ordinal=row['ordinal'],shop=row['shop'],action=row['action'],
       arguments=row['arguments'],before=row['before'],after=row['after'],
       native_before=row['native_before'],native_after=row['native_after'],refund_of=refund_of)
   following=apply(following,debit)
   if row['shop']==5:
    key='strength' if row['arguments'][0]==0 else 'attribute'
    evidence.append(dict(operation=debit,entry_bit_set=purchase['entry_bit_set'],**{key:purchase[key]}))
   else:
    evidence.append(dict(operation=debit))
  return following,evidence


 def capture_crib_save(self,line,end):
  from djtt_owned_crib_save import packet,prepared,authorization
  from djtt_owned_cap_prefight import carry_phone_reads
  from djtt_native_shop_wallet import balances
  import struct
  m=re.fullmatch(r'\[DJTT-CRIB-SAVE\] CAPTURED menu=(\d+) ordinal=(\d+) profile=([0-3]) token=([0-9a-f]{64}) request=([0-9a-f]{64}) cache=([0-9a-f]{64}); (original Save-Yes|Map purchase autosave), no guest writes or Save',line)
  s=self.scope;require(m is not None and s is not None and s['phase']=='active'and 'final_save'not in s and os.environ.get('RECOMP_DJTT_OWNED_CRIB_SAVE')=='1','Crib Save-Yes is outside its active owned episode')
  menu,ordinal,index=map(int,m.groups()[:3]);p=dict(bank=self.config['bank'],menu=menu,nonce=s['nonce'],profile=index,ordinal=ordinal,token=m[4])
  stem=f'crib-save-{menu}-{ordinal}-'
  modern=os.environ.get('RECOMP_DJTT_PHONE_EVENTS')=='1'
  autosave=m[7]=='Map purchase autosave'
  if autosave:
   require(modern and self.combat and s.get('shop_activity') and 'initialization' not in s,
           'Map autosave requires current original purchases and a settled episode')
  boundary=None
  if modern:
   from djtt_owned_crib_save import EVENT_FIELDS
   observed=json.loads((self.root/(stem+'prepared.json')).read_bytes())
   require(type(observed) is dict and EVENT_FIELDS<=set(observed),'Crib Save event boundary is missing')
   p.update({key:observed[key] for key in EVENT_FIELDS})
   require(p['event_process']==self.process,'Crib Save event process differs')
   boundary=(p['event_sequence'],p['event_digest'])
  request=packet(p)
  require(menu==s['serial']and index==s['who']['native_profile_index']and p['token']==digest(s['hub'].encode())and digest(request)==m[5],'Crib Save-Yes owner/transport differs')
  require((self.root/(stem+'request.txt')).read_bytes()==request,'Crib Save-Yes request file differs')
  cache=prepared(self.root,p,name=s['who']['name']);require(digest(cache)==m[6],'Crib Save-Yes cache producer differs')
  following,proof=self.phone_projection(s,end,self.root/(stem+'phone.log'),require_save=False,boundary=boundary)
  carry_phone_reads(s['hub'],following,proof)
  following,gym=self.project_gym(s,following,cache)
  require(dict(cash=struct.unpack_from('<I',cache,0x20)[0],dp=struct.unpack_from('<I',cache,0x28)[0])==balances(following.checkpoint.profile),'Crib Save-Yes native/source wallet differs')
  evidence=dict(schema='djtt-crib-save-source-native-audit-1',request=digest(packet(p)),cache=digest(cache),phone=proof,new_fights=0,new_credits=0)
  if gym is not None:
   evidence['gym']=gym
   evidence['gym_confirmations']=s.get('gym_confirmations',[])
  payload=following.encode();operation=self.crib_saves.stage(payload,s['who'],slot=s['slot'],parent=s['parent'],request=p,cache=cache,evidence=evidence,dispatch=None if os.environ.get('RECOMP_DJTT_PHONE_EVENTS')=='1'else self.root/(stem+'dispatched.json'))
  s['final_save']=dict(request=p,cache=cache,payload=payload,following=following,proof=proof,operation=operation,since=time.monotonic(),done=False,autosave=autosave)
  publish(self.root/(stem+'authorize.txt'),authorization(p,cache,operation,payload))
  if s.pop('gym_map_notice',False):publish(self.root/'card.txt',b'')

 def poll_crib_save(self):
  s=self.scope
  if s is None or s.get('phase')!='active'or 'final_save'not in s:return
  from djtt_owned_crib_save import dispatch_receipt,completion_receipt,committed,witness_matches
  state=s['final_save'];p=state['request'];stem=f"crib-save-{p['menu']}-{p['ordinal']}-"
  if state['done']:return
  if(self.root/(stem+'native-complete.json')).exists():
   witness_matches(self.root/(stem+'dispatched.json'),dispatch_receipt(p,state['cache'],state['operation']))
   witness_matches(self.root/(stem+'native-complete.json'),completion_receipt(p,state['cache'],state['operation']))
   if 'event_sequence' in p:
    from djtt_phone_events import executed_boundary
    following,_=self.phone_projection(s,None,None,require_save=False,
        operation=(p['ordinal'],state['operation']),boundary=executed_boundary(p,state['operation']))
    following,_=self.project_gym(s,following,state['cache'])
    require(following.encode()==state['payload'],'Executed native Save projected different phone reads or Gym debit')
   try:receipt=self.crib_saves.finish(state['operation'])
   except(ValueError,OSError)as error:state['pending_reason']=str(error)
   else:
    require(receipt['status']=='published','Crib signed/source pair did not publish');state['receipt']=receipt;state['done']=True;s['parent']=receipt['publication']['commit']
    if state['autosave']:
     from djtt_native_named_map_data import current_source_capsule
     capsule,source=current_source_capsule(state['following'],self.service(p['profile']),p['profile'],
          self.config['phone_asset'],battle_ready=True,first_serial=self.match_serial)
     require(source['native_venues']==s['source']['native_venues'] and
             source['phone_asset']==s['source']['phone_asset'],'Map autosave changed the current Map or Phone assets')
     publish(self.root/(stem+'capsule.txt'),capsule)
     s.update(hub=state['following'],source=source)
     for key in ('shop_activity','gym_purchases','gym_confirmations','final_save'):
      s.pop(key,None)
    write_once(self.root/(stem+'source-native-pair.json'),json_bytes(receipt));publish(self.root/(stem+'committed.txt'),committed(p,state['cache'],state['operation'],state['payload'],receipt))
  require(state['done']or time.monotonic()-state['since']<45,'Crib native signed save did not join its source: '+state.get('pending_reason','original Save completion not observed'))

 def poll_initial_new(self):
  if os.environ.get('RECOMP_DJTT_OWNED_INITIAL_SAVE')!='1':return
  from djtt_owned_initial import packet,prepared,authorization,committed,dispatch_receipt,completion_receipt
  from djtt_native_save_journal import witness_matches
  from djtt_owned_wallet import logical_profile
  from djtt_native_shop_wallet import balances,native_saved_balances
  import struct
  s=self.scope
  if s is None or s['kind']!='new'or s['phase']!='active':return
  if 'initial_save'not in s:
   p=dict(bank=self.config['bank'],menu=s['serial'],nonce=s['nonce'],profile=s['who']['native_profile_index'],token=digest(s['hub'].encode()))
   s['initial_save']=dict(request=p,audit=s['tutorial'].audit(),since=time.monotonic(),done=False)
   publish(self.root/f'initial-{s["serial"]}-request.txt',packet(p))
  state=s['initial_save'];p=state['request'];stem=f'initial-{s["serial"]}-'
  if state['done']:return
  if 'operation'not in state and(self.root/(stem+'prepared.json')).exists():
   cache=prepared(self.root,p,name=s['who']['name'],character=s['tutorial'].character)
   require(dict(cash=struct.unpack_from('<I',cache,0x20)[0],dp=struct.unpack_from('<I',cache,0x28)[0])==balances(s['hub'].checkpoint.profile),'initial native/source wallet differs')
   evidence=dict(schema='djtt-initial-source-native-save-audit-1',tutorial=state['audit'],request=digest(packet(p)),cache=digest(cache))
   operation=self.initial_snapshots.stage(s['hub'].encode(),s['who'],slot=s['slot'],request=p,cache=cache,evidence=evidence);state.update(operation=operation,cache=cache)
   publish(self.root/(stem+'authorize.txt'),authorization(p,cache,operation))
  modern=self.initial_snapshots.require_bound_io
  if 'operation'in state and(self.root/(stem+('native-complete.json' if modern else 'dispatched.json'))).exists():
   witness_matches(self.root/(stem+'dispatched.json'),dispatch_receipt(p,state['cache'],state['operation']))
   if modern:
    witness_matches(self.root/(stem+'native-complete.json'),completion_receipt(p,state['cache'],state['operation']))
   try:
    native=self.journal.native_path(s['who']).read_bytes();require(validate(native)==s['who']['name']and logical_profile(native,signed=True)==logical_profile(state['cache'])and native_saved_balances(native)==balances(s['hub'].checkpoint.profile),'initial signed file has not joined its actual creator/cache yet')
   except(ValueError,OSError)as error:state['pending_reason']=str(error)
   else:
    receipt=self.initial_snapshots.finish(state['operation']);require(receipt['status']=='published','initial source/native pair did not publish')
    write_once(self.root/(stem+'source-native-pair.json'),json_bytes(receipt));s['parent']=receipt['publication']['commit']
    publish(self.root/(stem+'committed.txt'),committed(p,state['cache'],state['operation'],receipt));state['done']=True
    self.prepare_required_match(s)
  require(state['done']or time.monotonic()-state['since']<45,'initial native signed save did not join its source: '+state.get('pending_reason','no original Save completion'))

 def poll_wallet(self):
  if os.environ.get('RECOMP_DJTT_OWNED_WALLET')!='1':return
  from djtt_owned_wallet import prepare_loss,prepare_win,packet,verify_saved,verify_prepared,authorization,PendingResultFrontend,PendingPhysicalRound
  s=self.scope
  if s is None or s['phase']!='active':return
  stage=s.get('initialization')
  if stage is None or not stage.released:return
  outstanding=s.get('round_launch')
  if outstanding is not None:
   require(time.monotonic()-outstanding.since<90,'confirmed compound round did not launch natively')
   return
  directory=stage.capture
  native=Path(os.environ['RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR'])
  match_prefix=f"match-{stage.plan['serial']:04d}"
  if 'wallet'not in s:
   pending=s.get('result_frontend')
   if pending is None:
    require(time.monotonic()-s.get('summary_called',time.monotonic())<10,
            'original Results opened without verifiable native result and summary evidence')
    lines=s.get('epoch_lines',[])
    results=sum(line.startswith('[DJTT-STORY-CAPTURE] result=') for line in lines)
    summaries=sum(line.startswith('[DJTT-SUMMARY-CAPTURE] bytes=') for line in lines)
    require(results<=1 and summaries<=1,'duplicate original native result or summary producer')
    if results!=1 or summaries!=1:return
    if not all((native/(match_prefix+suffix)).is_file() for suffix in ('-result.bin','-summary.bin')):return
    prepare=prepare_loss;extra={}
    if self.combat or os.environ.get('RECOMP_DJTT_OWNED_WIN')=='1':
     from djtt_story_capture import read_capture
     actual=read_capture((native/(match_prefix+'-result.bin')).read_bytes())
     if actual['winners']==1:
      prepare=prepare_win
      if os.environ.get('RECOMP_DJTT_TEST_KO_OWNED')=='1' and any(
          line.startswith('[DJTT-TEST-KO] APPLY ') for line in lines):
       extra['controlled_request']=os.environ['RECOMP_DJTT_TEST_KO_REQUEST']
    if self.combat:
     extra['captures']=native
     from djtt_owned_win_evidence import protection_requested
     if protection_requested(stage.plan,os.environ):extra['protection_requested']=True
    prepared_result=prepare(stage,s['hub'],self.service(s['who']['native_profile_index']),directory,dict(bank=self.config['bank'],menu=s['serial'],nonce=s['nonce'],profile=s['who']['native_profile_index']),s['epoch_lines'],**extra)
    if isinstance(prepared_result,PendingResultFrontend):
     s['result_frontend']=pending=prepared_result
   if pending is not None:
    continue_requested=any(v.startswith('[DJTT-OWNED-RESULT] CONTINUE ') for v in s.get('epoch_lines',[]))
    prepared_result=pending.poll(self.root,self.log,continue_requested=continue_requested)
    if prepared_result is None:return
   if isinstance(prepared_result,PendingPhysicalRound):
    if continue_requested:
     self.publish_round(s,stage,prepared_result,native)
    return
   p,following,evidence=prepared_result
   s['wallet']=dict(request=p,following=following,evidence=evidence,since=time.monotonic(),verified=False)
   publish(directory/'request.txt' if self.combat else Path(os.environ['RECOMP_DJTT_OWNED_WALLET_REQUEST']),packet(p))
  wallet=s['wallet']
  if wallet['verified']:return
  if 'settlement'not in wallet and(directory/'owned-wallet-prepared.json').exists():
   row,before,after=verify_prepared(directory,wallet['request'])
   wallet['settlement']=self.settlements.stage(wallet['following'].encode(),s['who'],slot=s['slot'],parent=s['parent'],request=wallet['request'],evidence=wallet['evidence'],before=before,after=after,checked=self.combat)
   publish(directory/'authorize.txt' if self.combat else Path(os.environ['RECOMP_DJTT_OWNED_WALLET_AUTH']),authorization(wallet['request'],before,after,wallet['settlement'] if self.combat else None))
  if(directory/'owned-wallet-applied.json').exists():
   callbacks=[v for v in s.get('epoch_lines',[])if v.startswith('[DJTT-OWNED-WALLET] APPLIED ')]
   if callbacks and (not self.combat or
      (self.settlements.root/'witnesses'/f"{wallet.get('settlement')}-native-complete.json").is_file()):
    require(len(callbacks)==1,'owned native wallet applied more than once')
    try:
     native=self.journal.native_path(s['who']).read_bytes()
     proof=verify_saved(directory,wallet['request'],native,name=s['who']['name'],line=callbacks[0])
    except(ValueError,OSError)as error:wallet['last_pending_reason']=str(error)
    else:
     require('settlement'in wallet,'native saved credit has no pre-dispatch durable settlement')
     publication=self.settlements.finish(wallet['settlement']);require(publication['status']=='published','native credit/source settlement did not publish')
     proof.update(source_save_published=True,source_commit=publication['source_commit'],settlement=wallet['settlement'])
     write_once(directory/'owned-wallet-signed-save.json',json_bytes(proof));wallet['verified']=True
     s['parent']=publication['source_commit']
  require(wallet['verified']or time.monotonic()-wallet['since']<30,'owned native signed save did not join its credit: '+str(wallet.get('last_pending_reason','no native applied callback')))

 def publish_round(self,s,previous,round_frontend,native):
  from djtt_native_source_compound import request
  from djtt_owned_cap_plan import packet,prepare_round
  from djtt_story_checkpoint import encode
  require(self.compound and not s.get('wallet') and not s.get('final_save'),'owned next round crossed a save boundary')
  saved=self.journal.load(s['who']['native_profile_index'])
  require(saved is not None and saved['registry']['commit']==s['parent'],
          'owned next round changed the paired save before final settlement')
  cp=round_frontend.checkpoint
  plan=prepare_round(cp,previous.plan,round_frontend.record,round_frontend.services)
  proof=round_frontend.proof(plan)
  evidence=round_frontend.evidence
  capture=native/f"epoch-{plan['serial']:04d}"
  capture.mkdir()
  raw=packet(plan)
  proof_bytes=json_bytes(proof);proof_hash=digest(proof_bytes)
  token=digest(s['hub'].encode())
  wire=request(profile=plan['profile'],parent=previous.plan['serial'],event=plan['event'],
      stage=proof['parent_stage'],next_stage=proof['next_stage'],stage_count=proof['stage_count'],lineup=proof['lineup_sha256'],
      token=token,parent_plan=evidence['plan'],result=evidence['result'],summary=evidence['summary'],proof=proof_hash,
      receipt=plan['receipt'],checkpoint=plan['checkpoint'],plan=digest(raw))
  require(len(proof_bytes)<=65536,'owned next round evidence exceeds native bound')
  write_once(previous.capture/'round-proof.json',proof_bytes)
  write_once(capture/'owned-selection.json',proof_bytes)
  write_once(capture/'owned-checkpoint.json',encode(cp))
  write_once(capture/'owned-plan.json',json_bytes(plan))
  write_once(native/f"plan-{plan['serial']:04d}.txt",raw)
  launch_line=(f"[DJTT-NATIVE-HUB] AUTOMATIC parent={previous.plan['serial']} serial={plan['serial']} "
               f"event={plan['event']} token={token} profile={plan['profile']} request={digest(wire)} "
               f"proof={proof_hash} checkpoint={plan['checkpoint']} plan={digest(raw)}")
  s['round_launch']=SimpleNamespace(done=cp,plan=plan,capture=capture,released=True,
                                    previous_round=proof,launch_line=launch_line,since=time.monotonic())
  publish(self.root/'card.txt',b'')
  publish(Path(os.environ['RECOMP_DJTT_NATIVE_AUTOMATIC']),wire)

 def poll_result_return(self):
  if os.environ.get('RECOMP_DJTT_OWNED_RETURN')!='1':return
  s=self.scope
  if s is None or s['phase']!='active':return
  wallet=s.get('wallet')
  if wallet is None or not wallet['verified']or wallet.get('return_released'):return
  if not any(v.startswith('[DJTT-OWNED-RESULT] CONTINUE ')for v in s.get('epoch_lines',[])):return
  from djtt_owned_return import packet
  from djtt_native_named_map_data import current_source_capsule
  from djtt_native_hub_data import return_epoch_request
  directory=s['initialization'].capture;proof=(directory/'owned-wallet-signed-save.json').read_bytes();saved=json.loads(proof)
  require(saved['source_save_published']is True and saved['source_commit']==s['parent'],'native return has no current paired source/native publication')
  if self.combat and self.config['phone_asset'].get('native_result_awards')=='saved-wallet-1':
   from djtt_results_presentation import PendingSavedAwards,ResultsPresentation
   if 'awards' not in wallet:
    if not hasattr(self,'results_presentation'):
     self.results_presentation=ResultsPresentation(Path(self.config['assets']))
    wallet['awards']=PendingSavedAwards(self.root,directory,self.results_presentation,wallet['request'],saved,
                                       self.log.pos-len(self.log.rest))
    return
   if not wallet['awards'].poll(self.log.path):return
  following=wallet['following'];capsule,source=current_source_capsule(following,self.service(s['who']['native_profile_index']),s['who']['native_profile_index'],self.config['phone_asset'],battle_ready=self.combat,first_serial=self.match_serial+1);p=wallet['request']
  auth=dict(bank=p['bank'],menu=p['menu'],nonce=p['nonce'],profile=p['profile'],match=p['match'],request=saved['request'],next=digest(following.encode()),capsule=digest(capsule),proof=digest(proof),native=saved['native_snapshot'],commit=saved['source_commit'],settlement=saved['settlement'])
  if p['match']>1:auth['protocol']=2
  publish(Path(os.environ['RECOMP_DJTT_NATIVE_HUB_NEXT']),capsule)
  publish(directory/'return-authorize.txt' if self.combat else Path(os.environ['RECOMP_DJTT_OWNED_RETURN_AUTH']),packet(auth))
  publish(Path(os.environ['RECOMP_DJTT_NATIVE_RETURN']),return_epoch_request(p['token'],p['match'],p['plan'],p['result'],p['summary'],digest(capsule)))
  wallet['return_released']=True;wallet['return_binding']=auth;s.update(hub=following,source=source)

 def line(self,start,end,line):
  s=getattr(self,'scope',None)
  if s is not None and s.get('phase')=='active' and line.startswith('[DJTT-NATIVE-HUB] AUTOMATIC ') and self.combat:
   next_round=s.pop('round_launch',None)
   require(next_round is not None and line==next_round.launch_line,'native next round differs from its confirmed plan')
   self.match_serial=next_round.plan['serial']
   s.update(initialization=next_round,epoch_lines=[line])
   for key in ('summary_called','result_frontend'):s.pop(key,None)
  if s is not None and s.get('phase')=='active'and s.get('wallet',{}).get('return_released'):
   wallet=s['wallet'];p=wallet['request'];auth=wallet['return_binding']
   if line.startswith('[DJTT-NATIVE-HUB] RETURN serial='):
    expected=f"[DJTT-NATIVE-HUB] RETURN serial={p['match']} from={p['token']} to={auth['next']} capsule={auth['capsule']} result={p['result']} summary={p['summary']}"
    require(line==expected and not wallet.get('return_observed'),'native return differs from its source-published result/next capsule')
    wallet['return_observed']=True
   if line.startswith('[DJTT-NATIVE-HUB] loaded '):
    require(wallet.get('return_observed') and (self.combat or 'read_start'not in s) and line==f"[DJTT-NATIVE-HUB] loaded token={auth['next']} profile={s['who']['native_profile_index']} messages={s['source']['original_queued_messages']} read-only=1",'native returned phone source lacks its actual admitted boundary')
    s['read_start']=start
    if self.combat:
     self.previous_settlement=wallet['settlement']
     self.match_serial+=1
     for key in ('wallet','initialization','epoch_lines','summary_called','required_match','result_frontend'):s.pop(key,None)
     self.prepare_required_match(s)
  if s is not None and s.get('phase')=='active' and self.combat and (stage:=s.get('initialization')) and stage.released:
   if line.startswith('[FUNCCALL] Game.GetMatchSummary('):
    s.setdefault('summary_called',time.monotonic())
   if line.startswith(('[DJTT-STORY-CAPTURE]','[DJTT-SUMMARY-CAPTURE]')):
    require('refused' not in line and 'io_error=1' not in line,'native match evidence failed: '+line)
  if getattr(self,'scope',None) is not None and line.startswith(('[DJTT-CAMPAIGN] start ','[DJTT-STORY-CAPTURE]','[DJTT-SUMMARY-CAPTURE]','[DJTT-NATIVE-HUB] LAUNCH ','[DJTT-NATIVE-HUB] INPUT-BOUND ','[DJTT-OWNED-WALLET]','[DJTT-OWNED-RESULT]','[DJTT-TEST-KO]','[DJTT-TEST-PROTECTION]')):
   rows=self.scope.setdefault('epoch_lines',[]);require(len(rows)<64,'owned native epoch producer bound exceeded');rows.append(line)
  require(not line.startswith(('[DJTT-NATIVE-HUB-REFUSE]','[DJTT-NATIVE-SESSION] REFUSED','[DJTT-NEW-GAME] REFUSED','[DJTT-NEW-SETUP] REFUSED','[DJTT-OWNED-WALLET] REFUSED','[DJTT-CRIB-SAVE] REFUSED','[DJTT-TEST-KO-REFUSE] ','[DJTT-NATIVE-GYM] REFUSED ','[DJTT-NATIVE-STORE] REFUSED ')),'native source scope refused: '+line)
  if getattr(self,'gym',None) is not None and s is not None and s.get('phase')=='active':
   if line.startswith('[DJTT-NATIVE-HUB] SHOP-PROBE '):
    travel=re.fullmatch(r'\[DJTT-NATIVE-HUB\] SHOP-PROBE place=([1-5]) '+
        f"profile={s['who']['native_profile_index']} token={digest(s['hub'].encode())}; original travel, no production purchase admission; "
        f"bank={self.config['bank']} menu={s['serial']} nonce={s['nonce']}",line)
    require(travel is not None and 'initialization' not in s,'shop travel differs from checked scope')
    s['retail_place']=int(travel[1]);s['visited_shops']=s.get('visited_shops',0)|(1<<s['retail_place'])
    if travel[1]=='5':s['gym_entered']=True
   if line.startswith(('[FUNCCALL] Control.GetScreenInfo(','[FUNCCALL] Crib.Go2Place(','[FUNCCALL] CreatePlayer.','[FUNCCALL] Shops.ResetItemList(')):
    self.note_store_preview(s,line)
   if line.startswith('[DJTT-NATIVE-STORE] OWNED '):
    self.capture_store_purchase(s,line);return
   if line.startswith('[DJTT-NATIVE-HUB] SHOP-SAVE-REQUIRED '):
    require((s.get('shop_activity') or s.get('gym_confirmation')) and line==f"[DJTT-NATIVE-HUB] SHOP-SAVE-REQUIRED profile={s['who']['native_profile_index']} token={digest(s['hub'].encode())}; use Crib Save/Quit",
            'Gym Save/Quit notice differs from the current debit')
    publish(self.root/'card.txt',b'DJTB1\nTHE TAKEOVER\nSave your purchases\nAt the Crib, choose Exit, then Yes to Save/Quit. Reopen your User ID to continue with your purchases.\n')
    s['gym_map_notice']=True
   if line.startswith('[DJTT-NATIVE-GYM] CONFIRM '):
    self.capture_gym_confirmation(s,line);return
   if line.startswith('[DJTT-NATIVE-GYM] EXPIRED '):
    self.capture_gym_expiry(s,line);return
   if line.startswith('[DJTT-NATIVE-GYM] HELD '):
    self.capture_expired_gym_dispatch(s,line);return
   if line.startswith('[DJTT-NATIVE-GYM] OWNED '):
    self.capture_gym_purchase(s,line);return
  if line.startswith('[DJTT-CRIB-SAVE] CAPTURED '):self.capture_crib_save(line,end);return
  if line=='[DJTT-NATIVE-CAP] CONTEXT' or line.startswith('[DJTT-NATIVE-CAP] CONTEXT '):self.capture_character_context(line,end=end);return
  patterns=(('NEW',r'NEW serial=(\d+) nonce=([0-9a-f]{64}); source opening then original native creator'),('CONTINUE',r'CONTINUE serial=(\d+) nonce=([0-9a-f]{64}) bank=([0-9a-f]{16}) characters=([1-4]) request=([0-9a-f]{64}); native user choice required'),('BOUND',r'BOUND serial=(\d+) profile=([0-3]) commit=([0-9a-f]{64}) token=([0-9a-f]{64}); actual original native profile choice'),('MENU',r'(NEW-MENU|MENU) serial=(\d+) nonce=([0-9a-f]{64}) request=([0-9a-f]{64}); original Save/Quit completed, source commit required'),('SAVED',r'SAVED serial=(\d+) profile=([0-3]) commit=([0-9a-f]{64}) token=([0-9a-f]{64}) profile-sha=([0-9a-f]{64}); source CAS acknowledged'))
  prefix='[DJTT-NATIVE-SESSION] '
  if line.startswith(prefix):
   value=line[len(prefix):]
   for kind,pattern in patterns:
    m=re.fullmatch(pattern,value)
    if not m:continue
    if kind=='NEW':self.begin_new(int(m[1]),m[2],start)
    elif kind=='CONTINUE':
     require(m[3]==self.config['bank'],'Continue bank differs');self.begin_continue(int(m[1]),m[2],m[5],start)
    elif kind=='BOUND':self.bind_continue(int(m[1]),int(m[2]),m[3],m[4])
    elif kind=='MENU':self.close(int(m[2]),m[3],m[4],end,m[1]=='NEW-MENU')
    else:
     s=self.scope;require(s is not None and s['phase']=='await-save-ack'and s['serial']==int(m[1])and s['who']['native_profile_index']==int(m[2]),'native save acknowledgement is outside its current source episode')
     ack=(self.root/f'save-{s["serial"]}.txt').read_text().splitlines();require(ack[5:]==[m[3],m[5],m[4]],'native saved acknowledgement differs from committed source');self.scope=None
    return
   if value.startswith('CANCELLED '):
    require(self.scope is not None and self.scope['phase']=='profile','native cancellation crossed an admitted source');self.scope=None
  if '[DJTT-NEW-SETUP] TUTORIAL-READY'in line:
   require(self.scope is not None and self.scope['kind']=='new'and self.scope['phase']=='creator','source tutorial callback is outside current native creator');self.scope['phase']='tutorial-pending'
 def tick(self):
  for start,end,line in self.log.poll():self.line(start,end,line)
  self.poll_opening();self.poll_initial_new();self.poll_initialization();self.poll_wallet();self.poll_result_return();self.poll_crib_save()


@contextmanager
def parent_process(pid):
 require(pid>0,'invalid native parent process')
 if os.name!='nt':
  def alive():
   try:os.kill(pid,0);return True
   except ProcessLookupError:return False
  yield alive
  return

 # On Windows os.kill(pid, 0) terminates the process. Keep a wait-only handle
 # to the actual parent so repeated checks cannot mistake a reused PID for it.
 import ctypes
 from ctypes import wintypes
 kernel32=ctypes.WinDLL('kernel32',use_last_error=True)
 open_process=kernel32.OpenProcess
 open_process.argtypes=(wintypes.DWORD,wintypes.BOOL,wintypes.DWORD)
 open_process.restype=wintypes.HANDLE
 wait=kernel32.WaitForSingleObject
 wait.argtypes=(wintypes.HANDLE,wintypes.DWORD)
 wait.restype=wintypes.DWORD
 close=kernel32.CloseHandle
 close.argtypes=(wintypes.HANDLE,)
 close.restype=wintypes.BOOL
 synchronize=0x00100000
 wait_object_0,wait_timeout=0,258
 handle=open_process(synchronize,False,pid)
 if not handle:
  error=ctypes.get_last_error()
  if error!=87:raise ctypes.WinError(error)
  yield lambda:False
  return
 def alive():
  status=wait(handle,0)
  if status==wait_timeout:return True
  if status==wait_object_0:return False
  raise ctypes.WinError(ctypes.get_last_error())
 try:yield alive
 finally:close(handle)


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--config',type=Path,required=True);p.add_argument('--root',type=Path,required=True);p.add_argument('--nonce',required=True);p.add_argument('--log',type=Path,required=True);p.add_argument('--parent',type=int,required=True);p.add_argument('--log-start',type=int,default=0);a=p.parse_args()
 a.root.mkdir(parents=True,exist_ok=True)
 try:
  c=json.loads(a.config.read_bytes())
  require(os.environ.get('DEFJAM_DATA')and Path(c['data_root']).resolve(strict=True)==Path(os.environ['DEFJAM_DATA']).resolve(strict=True),'native runtime data owner differs')
  if os.environ.get('RECOMP_DJTT_PHONE_EVENTS')=='1':
   from djtt_native_named_map_data import IDENTITY,POLICY
   phone=c['phone_asset'];named=phone['native_named_map']
   require(named.get('policy')==POLICY and named.get('identity_sha256')==IDENTITY and
           phone['initial_save_crib'].get('schema')=='djtt-native-initial-save-Crib-2' and
           c['bank']==os.environ.get('RECOMP_DJTT_SESSION_BANK') and
           hexfield(phone.get('patched_archive_sha256'),64) and
           phone['patched_archive_sha256']==os.environ.get('RECOMP_DJTT_RUNTIME_SCREEN_HASH'),
           'installed native New/Save requires validated V4 capability set')
  journal=NativeSaveJournal(c['data_root'],c['bank'])
  with parent_process(a.parent) as alive:
   if not alive():return
   with locked(journal.root/'.runtime.lock'):
    runtime=Runtime(c,a.root,a.nonce,a.log,log_start=a.log_start)
    while alive():runtime.tick();time.sleep(.05)
 except BaseException as error:
  publish(a.root/'failed.json',json_bytes(dict(schema=SCHEMA,error=str(error))));raise

if __name__=='__main__':main()
