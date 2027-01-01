"""Initial post-tutorial native/source pair, separate from earned result credit.

No award, native profile write, control input or lesson success is manufactured.
The original native Save must persist the actual current creator cache first.
"""
from pathlib import Path
import json
from campaign_slots import binding,identifier,exclusive,locked
from djtt_native_save_journal import (read_operation_receipt, receipt_present, recover_owned_operations,
                                     require_receipt_fields, witness_matches)
from djtt_native_cap_photo import validate
from djtt_native_session_data import hexfield
from djtt_native_shop_wallet import require
from djtt_story_campaign import digest,json_bytes
from djtt_owned_wallet import logical_profile
from djtt_owned_settlement import sync_directory
SCHEMA='djtt-owned-native-initial-save-1'
BOUND_SCHEMA='djtt-owned-native-initial-save-2'
FIELDS={'bank','menu','nonce','profile','token'}


def packet(p):
 require(type(p)is dict and set(p)==FIELDS and hexfield(p['bank'],16)and hexfield(p['nonce'],64)and hexfield(p['token'],64),'initial native save request fields differ')
 require(type(p['menu'])is int and 1<=p['menu']<=0xffffffff and type(p['profile'])is int and 0<=p['profile']<4,'initial native save epoch differs')
 return f"DJIR1\n{p['bank']}\n{p['menu']}\n{p['nonce']}\n{p['profile']}\n{p['token']}\n".encode('ascii')


def authorization(p,cache,operation):
 require(hexfield(operation,64)and isinstance(cache,bytes)and len(cache)==0x5910,'initial native save authorization differs')
 return f'DJIA1\n{digest(packet(p))}\n{digest(cache)}\n{operation}\n'.encode('ascii')


def committed(p,cache,operation,receipt):
 require(receipt['status']=='published'and receipt['operation']==operation,'initial native save publication differs')
 publication=receipt['publication']
 return f'DJIC1\n{digest(packet(p))}\n{digest(cache)}\n{operation}\n{publication["native_snapshot"]}\n{publication["commit"]}\n'.encode('ascii')


def dispatch_receipt(p, cache, operation):
 return dict(schema='djtt-owned-initial-dispatched-1', request=digest(packet(p)), cache=digest(cache),
             intent=operation, original_save_dispatched=True, signed_file_verified=False)


def completion_receipt(p, cache, operation):
 return dict(schema='djtt-owned-initial-native-complete-1', request=digest(packet(p)), cache=digest(cache),
             intent=operation, original_save_dispatched=True, native_profile_write_closed=True,
             native_file_flushed=True, native_queue_idle=True)


def prepared(root,p,*,name,character):
 root=Path(root);stem=f'initial-{p["menu"]}-';row=json.loads((root/(stem+'prepared.json')).read_bytes());cache=(root/(stem+'cache.bin')).read_bytes()
 expected=dict(schema='djtt-owned-initial-native-cache-1',**p,request=digest(packet(p)),cache=digest(cache),guest_writes=False,original_save_dispatched=False)
 require(type(row)is dict and set(row)==set(expected)and all(type(row[k])is type(v)and row[k]==v for k,v in expected.items()),'initial native cache receipt differs')
 require(len(cache)==0x5910 and cache[8]==1 and cache[12:44].split(b'\0',1)[0]==name.encode('ascii'),'initial native cache character differs')
 require(cache[0x140]==character['stored_style']and cache[0x143]==cache[0x4d93]==character['native_core'],'initial native cache lost its actual creator style')
 return cache


class InitialSnapshots:
 def __init__(self,journal,*,require_bound_io=False):
  self.require_bound_io=require_bound_io
  self.journal=journal;self.root=journal.root/'initial-saves';require(self.root.resolve()==self.root,'initial native journal root traverses a symlink');self.root.mkdir(exist_ok=True)
  for name in('blobs','intents','receipts','witnesses'):
   p=self.root/name;require(p.resolve()==p,'initial native journal directory traverses a symlink');p.mkdir(exist_ok=True)

 def blob(self,key):
  require(hexfield(key,64),'initial native blob digest differs');p=self.root/'blobs'/key;require(not p.is_symlink(),'initial native blob traverses a symlink');raw=p.read_bytes();require(digest(raw)==key,'initial native blob bytes differ');return raw

 def stage(self,payload,who,*,slot,request,cache,evidence):
  packet(request);who=binding(who);identifier(slot)
  require(isinstance(payload,bytes)and 0<len(payload)<=4*1024*1024 and digest(payload)==request['token']and request['bank']==self.journal.bank and request['profile']==who['native_profile_index'],'initial native source/bank identity differs')
  require(isinstance(cache,bytes)and len(cache)==0x5910 and cache[8]==1 and cache[12:44].split(b'\0',1)[0]==who['name'].encode('ascii'),'initial native cache identity differs')
  with locked(self.root/'.lock'):
   require(self.journal.load(who['native_profile_index'])is None,'initial native character is already registered')
   before=self.journal.native_path(who).read_bytes();require(validate(before)==who['name'],'initial native before-file character differs')
   parts=dict(checkpoint=payload,native_before=before,cache=cache,evidence=json_bytes(evidence));v=dict(schema=BOUND_SCHEMA if self.require_bound_io else SCHEMA,bank=self.journal.bank,slot=slot,fighter=who,request=dict(request),**{k:digest(raw)for k,raw in parts.items()});operation=digest(json_bytes(v))
   for path in(self.root/'intents').glob('*.json'):
    require(not path.is_symlink(),'initial native intent traverses a symlink')
    if path.stem != operation:
     if not receipt_present(self.root/'receipts'/path.name):
      raise ValueError('another initial native snapshot is pending')
     self._finish(path.stem,abandon_unchanged=False)
   for key,raw in parts.items():exclusive(self.root/'blobs'/v[key],raw)
   sync_directory(self.root/'blobs');exclusive(self.root/'intents'/(operation+'.json'),json_bytes(v));sync_directory(self.root/'intents');return operation

 def finish(self,operation,*,abandon_unchanged=False):
  require(hexfield(operation,64),'initial native operation differs')
  with locked(self.root/'.lock'):return self._finish(operation,abandon_unchanged=abandon_unchanged)

 def _finish(self,operation,*,abandon_unchanged,deferred_outcomes=None):
  path=self.root/'intents'/(operation+'.json');require(not path.is_symlink(),'initial native intent traverses a symlink');v=json.loads(path.read_bytes())
  require(type(v)is dict and set(v)=={'schema','bank','slot','fighter','request','checkpoint','native_before','cache','evidence'}and digest(json_bytes(v))==operation and v['schema']in(SCHEMA,BOUND_SCHEMA) and v['bank']==self.journal.bank,'initial native intent identity differs')
  schema=v['schema']
  p=v['request'];packet(p);who=binding(v['fighter']);identifier(v['slot']);require(p['bank']==self.journal.bank and p['profile']==who['native_profile_index'],'initial native request/fighter differs')
  target=self.root/'receipts'/(operation+'.json')
  if receipt_present(target):
   return self._validated_receipt(target,v,who,operation,deferred_outcomes)
  require(not self.require_bound_io or schema==BOUND_SCHEMA,
          'pending legacy initial save needs recovery with its original installation')
  payload=self.blob(v['checkpoint']);before=self.blob(v['native_before']);cache=self.blob(v['cache']);self.blob(v['evidence'])
  require(digest(payload)==p['token']and validate(before)==who['name']and len(cache)==0x5910 and cache[12:44].split(b'\0',1)[0]==who['name'].encode('ascii'),'initial native staged character/source differs')
  native=self.journal.native_path(who).read_bytes();require(validate(native)==who['name'],'initial native signed character differs')
  dispatched,complete=self._witnesses(operation,p,cache) if schema==BOUND_SCHEMA else (False,True)
  if complete and logical_profile(native,signed=True)==logical_profile(cache):
   proof=digest(json_bytes(dict(policy=schema,operation=operation,native=digest(native))))
   publication=self.journal.publish(v['slot'],payload,who,native,expected=None,evidence=proof)
   receipt=dict(schema=schema,operation=operation,status='published',publication=publication)
  else:
   require(abandon_unchanged and not dispatched and native==before and self.journal.load(who['native_profile_index'])is None,
           'initial native signed file or completion differs from actual post-creator cache')
   receipt=dict(schema=schema,operation=operation,status='abandoned-before-native-save',source_save_published=False,orphan_native_file_preserved=True)
  exclusive(target,json_bytes(receipt));sync_directory(self.root/'receipts');return receipt

 def _witnesses(self, operation, request, cache):
  directory=self.root/'witnesses'
  dispatch=directory/(operation+'-dispatched.json')
  completion=directory/(operation+'-native-complete.json')
  dispatched=receipt_present(dispatch)
  complete=receipt_present(completion)
  if dispatched:
   witness_matches(dispatch,dispatch_receipt(request,cache,operation))
  if complete:
   require(dispatched,'initial native completion has no original dispatch witness')
   witness_matches(completion,completion_receipt(request,cache,operation))
  return dispatched,complete

 def _validated_receipt(self,path,v,who,operation,deferred_outcomes):
  schema=v['schema']
  row=read_operation_receipt(path,schema,operation)
  status=row.get('status')
  if status=='published':
   publication=row.get('publication')
   self.journal.validate_operation_publication(publication,schema=schema,operation=operation,
          slot=v['slot'],who=who,parent=None,checkpoint=v['checkpoint'])
   expected=dict(schema=schema,operation=operation,status=status,publication=publication)
  else:
   expected=dict(schema=schema,operation=operation,status="abandoned-before-native-save",
                  source_save_published=False,orphan_native_file_preserved=True)
   if schema==BOUND_SCHEMA:
    dispatched,_=self._witnesses(operation,v['request'],self.blob(v['cache']))
    require(not dispatched,'abandoned initial save conflicts with original dispatch')
  require_receipt_fields(row,expected)
  if status=='abandoned-before-native-save':
   self.journal.validate_abandoned_operation(who=who,slot=v['slot'],parent=None,native_before=v['native_before'],
                                             deferred_outcomes=deferred_outcomes)
  return row

 def recover(self,*,deferred_outcomes=None):
  self.journal.recover()
  with locked(self.root/'.lock'):
   return recover_owned_operations(self.root,self._finish,deferred_outcomes=deferred_outcomes)
