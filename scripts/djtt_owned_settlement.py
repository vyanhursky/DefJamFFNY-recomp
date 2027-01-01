"""Durable intent before original native Save; recover the matching source pair.

Callers replay source progression and actual original result producers first.
This journal never computes earnings, rewrites a native file, supplies input or
manufactures a result. Current use is the narrowly gated first passive loss.
"""
from pathlib import Path
import json,os,struct
from campaign_slots import exclusive,locked,identifier,binding
from djtt_native_save_journal import (read_operation_receipt, receipt_present, recover_owned_operations,
                                     require_receipt_fields, witness_matches)
from djtt_native_session_data import hexfield
from djtt_native_cap_photo import validate
from djtt_native_shop_wallet import require,native_saved_balances
from djtt_story_campaign import digest,json_bytes
from djtt_owned_wallet import packet,logical_profile

SCHEMA='djtt-owned-native-settlement-1'
CHECKED_SCHEMA='djtt-owned-native-settlement-2'
FIELDS={'schema','bank','slot','fighter','parent','request','source_evidence','checkpoint','native_before','cache_before','cache_after'}


def sync_directory(path):
 if os.name!='nt':
  fd=os.open(path,os.O_RDONLY)
  try:os.fsync(fd)
  finally:os.close(fd)


def completion_witness(operation,p,before,after):
 return dict(schema='djtt-owned-result-native-complete-1',intent=operation,
             request=digest(packet(p)),cache_before=before,cache_after=after,
             native_profile_write_closed=True,native_file_flushed=True,native_queue_idle=True)


class Settlements:
 def __init__(self,journal,*,require_checked=False):
  self.require_checked=require_checked
  self.journal=journal;self.root=journal.root/'settlements'
  require(self.root.resolve()==self.root,'native settlement root traverses a symlink');self.root.mkdir(exist_ok=True)
  for name in('blobs','intents','receipts','witnesses'):
   p=self.root/name;require(p.resolve()==p,'native settlement directory traverses a symlink');p.mkdir(exist_ok=True)

 def _blob(self,key):
  require(hexfield(key,64),'native settlement blob digest differs');p=self.root/'blobs'/key
  require(not p.is_symlink(),'native settlement blob traverses a symlink');raw=p.read_bytes();require(digest(raw)==key,'native settlement blob bytes differ');return raw

 def stage(self,payload,who,*,slot,parent,request,evidence,before,after,checked=False):
  """Persist all recovery bytes BEFORE releasing the native credit authorization."""
  packet(request);who=binding(who);identifier(slot)
  require(isinstance(payload,bytes)and 0<len(payload)<=4*1024*1024 and hexfield(parent,64),'native settlement source fields differ')
  require(request['bank']==self.journal.bank and request['profile']==who['native_profile_index']and digest(payload)==request['next']and digest(json_bytes(evidence))==request['receipt'],'native settlement result/source binding differs')
  require(len(before)==len(after)==0x5910 and before[12:].split(b'\0',1)[0]==who['name'].encode('ascii'),'native settlement cache identity differs')
  proposed=bytearray(before);struct.pack_into('<I',proposed,0x20,request['cash_after']);struct.pack_into('<I',proposed,0x28,request['dp_after'])
  require(bytes(proposed)==after and (checked or before!=after),'native settlement wallet extent or legacy positive credit differs')
  require(dict(cash=struct.unpack_from('<I',before,0x20)[0],dp=struct.unpack_from('<I',before,0x28)[0])==dict(cash=request['cash_before'],dp=request['dp_before']),'native settlement before wallet differs')
  with locked(self.root/'.lock'):
   saved=self.journal.load(who['native_profile_index']);require(saved is not None and saved['registry']['fighter']==who and saved['registry']['slot']==slot and saved['registry']['commit']==parent,'native settlement source parent changed')
   native=self.journal.native_path(who).read_bytes();require(native_saved_balances(native)==dict(cash=request['cash_before'],dp=request['dp_before']),'native settlement signed before wallet differs')
   parts=dict(checkpoint=payload,native_before=native,cache_before=before,cache_after=after,source_evidence=json_bytes(evidence))
   v=dict(schema=CHECKED_SCHEMA if checked else SCHEMA,bank=self.journal.bank,slot=slot,fighter=who,parent=parent,request=dict(request),**{k:digest(raw)for k,raw in parts.items()});operation=digest(json_bytes(v))
   for path in(self.root/'intents').glob('*.json'):
    require(not path.is_symlink(),'native settlement intent traverses a symlink')
    if path.stem != operation:
     if not receipt_present(self.root/'receipts'/path.name):
      raise ValueError('another native settlement is pending')
     self._finish(path.stem,abandon_unchanged=False)
   for key,raw in parts.items():exclusive(self.root/'blobs'/v[key],raw)
   sync_directory(self.root/'blobs');exclusive(self.root/'intents'/(operation+'.json'),json_bytes(v));sync_directory(self.root/'intents')
   return operation

 def finish(self,operation,*,abandon_unchanged=False):
  require(hexfield(operation,64),'native settlement operation differs')
  with locked(self.root/'.lock'):return self._finish(operation,abandon_unchanged=abandon_unchanged)

 def _finish(self,operation,*,abandon_unchanged,deferred_outcomes=None):
  path=self.root/'intents'/(operation+'.json');require(not path.is_symlink(),'native settlement intent traverses a symlink')
  v=json.loads(path.read_bytes());require(type(v)is dict and set(v)==FIELDS and digest(json_bytes(v))==operation and v['schema'] in (SCHEMA,CHECKED_SCHEMA) and v['bank']==self.journal.bank,'native settlement intent identity differs')
  schema=v['schema'];checked=schema==CHECKED_SCHEMA
  who=binding(v['fighter']);identifier(v['slot']);packet(v['request']);require(hexfield(v['parent'],64),'native settlement parent differs')
  receipt_path=self.root/'receipts'/(operation+'.json')
  if receipt_present(receipt_path):
   return self._validated_receipt(receipt_path,v,who,operation,deferred_outcomes)
  require(not self.require_checked or checked,
          'pending legacy settlement requires recovery with its original installation')
  payload=self._blob(v['checkpoint']);before=self._blob(v['native_before']);cache=self._blob(v['cache_before']);after=self._blob(v['cache_after']);evidence=self._blob(v['source_evidence'])
  p=v['request']
  require(len(cache)==len(after)==0x5910 and (checked or cache!=after),'native settlement staged credit shape differs')
  expected=bytearray(cache);struct.pack_into('<I',expected,0x20,p['cash_after']);struct.pack_into('<I',expected,0x28,p['dp_after'])
  require(bytes(expected)==after and struct.unpack_from('<I',cache,0x20)[0]==p['cash_before']and struct.unpack_from('<I',cache,0x28)[0]==p['dp_before'],'native settlement staged credit changes more than its requested wallet')
  require(validate(before)==who['name']and native_saved_balances(before)==dict(cash=p['cash_before'],dp=p['dp_before']),'native settlement staged before-file differs')
  require(digest(payload)==p['next']and digest(evidence)==p['receipt']and p['profile']==who['native_profile_index']and p['bank']==v['bank'],'native settlement staged request differs')
  native=self.journal.native_path(who).read_bytes();require(validate(native)==who['name'],'native settlement signed character differs')
  witness=self.root/'witnesses'/f'{operation}-native-complete.json'
  completed=checked and receipt_present(witness)
  if completed:
   witness_matches(witness,completion_witness(operation,p,v['cache_before'],v['cache_after']))
  if not completed and native==before:
   require(abandon_unchanged,'native settlement has not reached its original signed save')
   saved=self.journal.load(who['native_profile_index']);require(saved['registry']['commit']==v['parent'],'uncredited native settlement source parent changed')
   receipt=dict(schema=schema,operation=operation,status='abandoned-before-native-save',source_save_published=False,source_commit=v['parent'])
  else:
   require(not checked or completed,'native settlement signed file changed without checked write/close evidence')
   require(len(cache)==len(after)==0x5910 and logical_profile(native,signed=True)==logical_profile(after)and native_saved_balances(native)==dict(cash=p['cash_after'],dp=p['dp_after']),'native settlement signed file differs from authorized persistent character/credit')
   proof=digest(json_bytes(dict(policy=schema,operation=operation,native=digest(native))))
   published=self.journal.publish(v['slot'],payload,who,native,expected=v['parent'],evidence=proof)
   receipt=dict(schema=schema,operation=operation,status='published',source_save_published=True,source_commit=published['commit'],publication=published)
  exclusive(receipt_path,json_bytes(receipt));sync_directory(self.root/'receipts');return receipt

 def _validated_receipt(self,path,v,who,operation,deferred_outcomes):
  schema=v['schema']
  row=read_operation_receipt(path,schema,operation)
  status=row.get('status')
  witness=self.root/'witnesses'/f'{operation}-native-complete.json'
  if status=='published':
   if schema==CHECKED_SCHEMA:
    witness_matches(witness,
                    completion_witness(operation,v['request'],v['cache_before'],v['cache_after']))
   publication=row.get('publication')
   self.journal.validate_operation_publication(publication,schema=schema,operation=operation,
          slot=v['slot'],who=who,parent=v['parent'],checkpoint=v['checkpoint'])
   expected=dict(schema=schema,operation=operation,status=status,publication=publication,
                  source_save_published=True,source_commit=publication["commit"])
  else:
   require(schema!=CHECKED_SCHEMA or not receipt_present(witness),
           'abandoned native settlement conflicts with checked completion witness')
   expected=dict(schema=schema,operation=operation,status="abandoned-before-native-save",
                  source_save_published=False,source_commit=v["parent"])
  require_receipt_fields(row,expected)
  if status=='abandoned-before-native-save':
   self.journal.validate_abandoned_operation(who=who,slot=v['slot'],parent=v['parent'],native_before=v['native_before'],
                                             deferred_outcomes=deferred_outcomes)
  return row

 def recover(self,*,deferred_outcomes=None):
  self.journal.recover()
  with locked(self.root/'.lock'):
   return recover_owned_operations(self.root,self._finish,deferred_outcomes=deferred_outcomes)
