"""Durable user Save/Quit intent; separate from New and earned-credit domains.

The original
native Save persists the selected cache; no wallet/profile bytes are written.
"""
from pathlib import Path
import json
from campaign_slots import binding,identifier,exclusive,locked
from djtt_native_save_journal import read_operation_receipt, receipt_present, require_receipt_fields, witness_matches
from djtt_native_cap_photo import validate
from djtt_native_session_data import hexfield
from djtt_native_shop_wallet import require
from djtt_story_campaign import digest,json_bytes
from djtt_owned_wallet import logical_profile
from djtt_owned_settlement import sync_directory
SCHEMA='djtt-owned-native-crib-save-1'
DURABLE_SCHEMA='djtt-owned-native-crib-save-2'
BOUND_SCHEMA='djtt-owned-native-crib-save-3'
EVENT_FIELDS={'event_sequence','event_digest','event_process'}
FIELDS={'bank','menu','nonce','profile','ordinal','token'}


def packet(p):
 require(type(p)is dict and set(p) in (FIELDS,FIELDS|EVENT_FIELDS) and hexfield(p['bank'],16)and all(hexfield(p[k],64)for k in('nonce','token')),'Crib save request identity differs')
 require(type(p['menu'])is int and 1<=p['menu']<=0xffffffff and type(p['profile'])is int and 0<=p['profile']<4 and type(p['ordinal'])is int and 1<=p['ordinal']<=4096,'Crib save request epoch/profile differs')
 if EVENT_FIELDS <= set(p):
  from djtt_native_session_data import nonce
  require(type(p['event_sequence']) is int and 0 < p['event_sequence'] < 100000
          and hexfield(p['event_digest'],64) and hexfield(p['event_process'],64)
          and nonce(p['event_process'],p['menu']) == p['nonce'], 'Crib Save event boundary differs')
  return (f"DJFR2\n{p['bank']}\n{p['menu']}\n{p['nonce']}\n{p['profile']} {p['ordinal']}\n"
          f"{p['token']}\n{p['event_process']}\n{p['event_sequence']} {p['event_digest']}\n").encode('ascii')
 return f"DJFR1\n{p['bank']}\n{p['menu']}\n{p['nonce']}\n{p['profile']} {p['ordinal']}\n{p['token']}\n".encode('ascii')


def authorization(p,cache,operation,payload):
 require(hexfield(operation,64)and isinstance(cache,bytes)and len(cache)==0x5910,'Crib save authorization differs')
 return f'DJFA1\n{digest(packet(p))}\n{digest(cache)}\n{operation}\n{digest(payload)}\n'.encode('ascii')


def dispatch_receipt(p,cache,operation):
 receipt=dict(schema='djtt-owned-crib-save-dispatched-1',request=digest(packet(p)),cache=digest(cache),intent=operation,original_save_dispatched=True)
 if EVENT_FIELDS <= set(p):
  from djtt_phone_events import executed_boundary
  seq, chain=executed_boundary(p,operation)
  receipt.update(schema='djtt-owned-crib-save-dispatched-2',event_sequence=seq,event_digest=chain)
 return receipt


def completion_receipt(p,cache,operation):
 receipt={**dispatch_receipt(p,cache,operation),'schema':'djtt-owned-crib-save-native-complete-1',
          'native_queue_observed':True,'native_queue_idle':True}
 if EVENT_FIELDS <= set(p):
  receipt.update(schema='djtt-owned-crib-save-native-complete-3',native_profile_write_closed=True,native_file_flushed=True)
 return receipt


class CribSaves:
 def __init__(self,journal,*,require_bound_io=False):
  self.require_bound_io=require_bound_io
  self.journal=journal;self.root=journal.root/'crib-saves';require(self.root.resolve()==self.root,'Crib save root traverses a symlink');self.root.mkdir(exist_ok=True)
  for name in('blobs','intents','receipts','witnesses'):
   p=self.root/name;require(p.resolve()==p,'Crib save directory traverses a symlink');p.mkdir(exist_ok=True)
 def blob(self,key):
  require(hexfield(key,64),'Crib save blob identity differs');p=self.root/'blobs'/key;require(not p.is_symlink(),'Crib save blob traverses a symlink');raw=p.read_bytes();require(digest(raw)==key,'Crib save blob bytes differ');return raw
 def dispatch_path(self,path,p):
  path=Path(path);base=self.journal.root/'runtime';require(path.is_absolute()and path.resolve()==path and path.is_relative_to(base)and path.name==f"crib-save-{p['menu']}-{p['ordinal']}-dispatched.json",'Crib save dispatch witness path differs');return path
 def stage(self,payload,who,*,slot,parent,request,cache,evidence,dispatch=None):
  packet(request);who=binding(who);identifier(slot)
  # dispatch is only for explicit compatibility fixtures. V2 names witnesses
  # by verified operation under the bank's journal, not a machine path.
  version=dict(schema=BOUND_SCHEMA if EVENT_FIELDS <= set(request) else DURABLE_SCHEMA) if dispatch is None else dict(schema=SCHEMA,dispatch=str(self.dispatch_path(dispatch,request)))
  require(hexfield(parent,64)and isinstance(payload,bytes)and 0<len(payload)<=4*1024*1024 and request['bank']==self.journal.bank and request['profile']==who['native_profile_index'],'Crib save source/bank/parent differs')
  require(isinstance(cache,bytes)and len(cache)==0x5910 and cache[8]==1 and cache[12:44].split(b'\0',1)[0]==who['name'].encode('ascii'),'Crib save native cache character differs')
  with locked(self.root/'.lock'):
   current=self.journal.load(who['native_profile_index']);require(current is not None and current['registry']['commit']==parent and current['registry']['slot']==slot and current['registry']['fighter']==who,'Crib save registered parent differs')
   before=self.journal.native_path(who).read_bytes();parts=dict(checkpoint=payload,native_before=before,cache=cache,evidence=json_bytes(evidence));v=dict(**version,bank=self.journal.bank,slot=slot,fighter=who,parent=parent,request=dict(request),**{k:digest(raw)for k,raw in parts.items()});operation=digest(json_bytes(v))
   for p in(self.root/'intents').glob('*.json'):
    require(not p.is_symlink(),'Crib save intent traverses a symlink')
    if p.stem != operation:
     if not receipt_present(self.root/'receipts'/p.name):
      raise ValueError('another Crib save is pending')
     self._finish(p.stem,abandon_unchanged=False)
   for key,raw in parts.items():exclusive(self.root/'blobs'/v[key],raw)
   sync_directory(self.root/'blobs');exclusive(self.root/'intents'/(operation+'.json'),json_bytes(v));sync_directory(self.root/'intents');return operation
 def finish(self,operation,*,abandon_unchanged=False):
  require(hexfield(operation,64),'Crib save operation differs')
  with locked(self.root/'.lock'):return self._finish(operation,abandon_unchanged=abandon_unchanged)
 def _finish(self,operation,*,abandon_unchanged):
  path=self.root/'intents'/(operation+'.json');require(not path.is_symlink(),'Crib save intent traverses a symlink');v=json.loads(path.read_bytes())
  require(type(v)is dict and v.get('schema')in(SCHEMA,DURABLE_SCHEMA,BOUND_SCHEMA),'Crib save intent schema differs')
  legacy=v['schema']==SCHEMA
  fields={'schema','bank','slot','fighter','parent','request','checkpoint','native_before','cache','evidence'}
  require(set(v)==(fields|{'dispatch'}if legacy else fields)and digest(json_bytes(v))==operation and v['bank']==self.journal.bank,'Crib save intent identity differs')
  p=v['request'];packet(p);require((v['schema']==BOUND_SCHEMA)==(EVENT_FIELDS<=set(p)),'Crib save intent event version differs');who=binding(v['fighter']);identifier(v['slot']);require(hexfield(v['parent'],64)and p['bank']==self.journal.bank and p['profile']==who['native_profile_index'],'Crib save intent parent/owner differs')
  target=self.root/'receipts'/(operation+'.json')
  if receipt_present(target):
   return self._validated_receipt(target,v,who,operation)
  require(not self.require_bound_io or v['schema']==BOUND_SCHEMA,
          'pending legacy Crib save needs recovery with its original installation')
  payload=self.blob(v['checkpoint']);before=self.blob(v['native_before']);cache=self.blob(v['cache']);self.blob(v['evidence'])
  dispatch=self.dispatch_path(v['dispatch'],p)if legacy else self.root/'witnesses'/(operation+'-dispatched.json')
  completion=self.root/'witnesses'/(operation+'-native-complete.json')
  require(validate(before)==who['name']and len(cache)==0x5910 and cache[8]==1 and cache[12:44].split(b'\0',1)[0]==who['name'].encode('ascii'),'Crib save staged native character differs')
  dispatched=dispatch.exists()or dispatch.is_symlink()
  if dispatched:witness_matches(dispatch,dispatch_receipt(p,cache,operation))
  complete=not legacy and(completion.exists()or completion.is_symlink())
  if complete:
   require(dispatched,'Crib save queue completion has no dispatch')
   witness_matches(completion,completion_receipt(p,cache,operation))
  native=self.journal.native_path(who).read_bytes();require(validate(native)==who['name'],'Crib save signed character differs')
  if logical_profile(native,signed=True)==logical_profile(cache)and((native!=before or dispatched)if legacy else complete):
   # Stable publication evidence: a later dispatch witness must not change CAS
   # identity when interrupted publication is recovered.
   proof=digest(json_bytes(dict(policy=v['schema'],operation=operation,native=digest(native))));publication=self.journal.publish(v['slot'],payload,who,native,expected=v['parent'],evidence=proof)
   receipt=dict(schema=v['schema'],operation=operation,status='published',publication=publication,dispatch_observed=dispatched,byte_identical_native=native==before)
  else:
   current=self.journal.load(who['native_profile_index'],check_native=False)
   require(abandon_unchanged and (legacy or not dispatched) and native==before and current is not None and current['registry']['commit']==v['parent'],'Crib save original signed file or dispatch has not joined the staged cache')
   receipt=dict(schema=v['schema'],operation=operation,status='abandoned-before-native-save',source_save_published=False,native_file_preserved=True)
  exclusive(target,json_bytes(receipt));sync_directory(self.root/'receipts');return receipt
 def _validated_receipt(self,path,v,who,operation):
  schema=v['schema']
  row=read_operation_receipt(path,schema,operation)
  status=row.get('status')
  if status=='published':
   publication=row.get('publication')
   self.journal.validate_operation_publication(publication,schema=schema,operation=operation,
          slot=v['slot'],who=who,parent=v['parent'],checkpoint=v['checkpoint'])
   require(type(row.get('dispatch_observed')) is bool and
           (schema==SCHEMA or row['dispatch_observed']), 'Crib save receipt dispatch state differs')
   expected=dict(schema=schema,operation=operation,status=status,publication=publication,
                  dispatch_observed=row.get("dispatch_observed"),byte_identical_native=publication["native_snapshot"]==v["native_before"])
  else:
   if schema!=SCHEMA:
    witness=self.root/'witnesses'/(operation+'-dispatched.json')
    require(not receipt_present(witness),'abandoned Crib save receipt conflicts with dispatch witness')
   expected=dict(schema=schema,operation=operation,status="abandoned-before-native-save",
                  source_save_published=False,native_file_preserved=True)
  require_receipt_fields(row,expected)
  return row

 def recover(self):
  self.journal.recover()
  rows=[]
  with locked(self.root/'.lock'):
   for p in sorted((self.root/'intents').glob('*.json')):
    require(hexfield(p.stem,64),'native operation filename differs')
    existing=receipt_present(self.root/'receipts'/p.name)
    receipt=self._finish(p.stem,abandon_unchanged=True)
    if not existing:
     rows.append(receipt)
  return rows



def prepared(root,p,*,name):
 stem=f"crib-save-{p['menu']}-{p['ordinal']}-";root=Path(root);cache=(root/(stem+'cache.bin')).read_bytes();row=json.loads((root/(stem+'prepared.json')).read_bytes())
 expected=dict(schema='djtt-owned-crib-save-native-cache-1',**p,request=digest(packet(p)),cache=digest(cache),guest_writes=False,original_save_dispatched=False)
 require(type(row)is dict and set(row)==set(expected)and all(type(row[k])is type(value)and row[k]==value for k,value in expected.items()),'Crib save native prepare receipt differs')
 require(len(cache)==0x5910 and cache[8]==1 and cache[12:44].split(b'\0',1)[0]==name.encode('ascii'),'Crib save prepared cache character differs');return cache


def committed(p,cache,operation,payload,receipt):
 require(receipt['status']=='published'and receipt['operation']==operation,'Crib save source/native publication differs');publication=receipt['publication']
 return f'DJFC1\n{digest(packet(p))}\n{digest(cache)}\n{operation}\n{digest(payload)}\n{publication["native_snapshot"]}\n{publication["commit"]}\n'.encode('ascii')
