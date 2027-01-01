"""Durable join of a campaign CAS commit and a signed native character snapshot.

This is persistence, not a combat/tutorial evidence policy. Its caller must
independently replay native/source events BEFORE publishing a checkpoint.
Immutable intent/blob records let an interrupted final Save/Quit finish after
restart; source pointers never silently rebase, and original Story is excluded.
No controls, native game launching or result/earnings calculation occurs here.
"""
from pathlib import Path
from functools import partial
import json
from campaign_slots import SCHEMA as SLOT_SCHEMA,CampaignSlots,atomic,exclusive,locked,binding,identifier
from djtt_native_cap_photo import validate,_save
from djtt_story_campaign import digest,json_bytes
from djtt_native_session_data import hexfield

SCHEMA='djtt-native-save-journal-1'


def receipt_present(path):
    return path.exists() or path.is_symlink()


def read_operation_receipt(path, schema, operation):
    """Read a terminal receipt without treating a damaged file as absence."""
    require(not path.is_symlink(), 'native operation receipt traverses a symlink')
    try:
        with path.open('rb') as stream:
            raw = stream.read(8193)
        require(len(raw) <= 8192, 'native operation receipt exceeds bound')
        row = json.loads(raw)
        require(raw==json_bytes(row), 'native operation receipt encoding differs')
    except (OSError, ValueError) as error:
        raise ValueError(f'invalid native operation receipt: {path.name}') from error
    require(type(row) is dict and row.get('schema') == schema
            and row.get('operation') == operation, 'native operation receipt identity differs')
    return row


def require_receipt_fields(row, expected):
    require(set(row) == set(expected) and all(type(row[key]) is type(value)
            and row[key] == value for key, value in expected.items()),
            'native operation receipt status or fields differ')


def witness_matches(path, expected):
    require(not path.is_symlink(), 'native save witness traverses a symlink')
    with path.open('rb') as stream:
        raw = stream.read(1024)
    require(len(raw) < 1024, 'native save witness exceeds bound')

    def no_duplicates(pairs):
        row = dict(pairs)
        require(len(row) == len(pairs), 'duplicate fields in native save witness')
        return row

    row = json.loads(raw, object_pairs_hook=no_duplicates)
    require(type(row) is dict and set(row) == set(expected) and
            all(type(row[k]) is type(value) and row[k] == value for k, value in expected.items()),
            'native save dispatch or completion witness differs')


def recover_owned_operations(root, finish, *, deferred_outcomes=None):
    """Validate terminal receipts, complete pending work, then check live outcomes."""
    checks = [] if deferred_outcomes is None else deferred_outcomes
    pending = []
    for path in sorted((root/'intents').glob('*.json')):
        require(hexfield(path.stem,64), 'native operation filename differs')
        if receipt_present(root/'receipts'/path.name):
            finish(path.stem, abandon_unchanged=True, deferred_outcomes=checks)
        else:
            pending.append(path.stem)
    rows = [finish(operation, abandon_unchanged=True) for operation in pending]
    if deferred_outcomes is None:
        for check in checks:
            check()
    return rows


def require(value,message):
 if not value:raise ValueError(message)


class NativeSaveJournal:
 def __init__(self,data_root,bank,*,campaign='djtt',fault=None):
  self.data=Path(data_root).resolve(strict=True);self.bank=bank;self.campaign=identifier(campaign);self.fault=fault
  require(self.campaign!='djffny'and hexfield(bank,16),'native campaign storage ownership differs')
  self.root=self.data/'campaigns'/self.campaign
  require(self.root.resolve()==self.root,'native campaign storage traverses a symlink')
  self.root.mkdir(parents=True,exist_ok=True)
  self.library=CampaignSlots(self.root/'library')
  for key in('native-snapshots','checkpoints','transactions','receipts','characters'):
   target=self.root/key;require(target.resolve()==target,'native campaign journal directory traverses a symlink');target.mkdir(exist_ok=True)

 def _point(self,name):
  if self.fault:self.fault(name)

 def _character(self,who,native):
  who=binding(who);name=validate(native)
  require(who['name']==name and who['native_profile_id']==_save.folder_name(name)and who['native_profile_index']<4,'native saved character binding differs')
  require(1<=len(name)<=8 and name[-1]not in' .'and not any(c in name for c in'\\/:*?"<>|'),'native saved character name is not portable')
  return who

 def native_path(self,who):
  who=binding(who);name=who['name']
  require(1<=len(name)<=8 and name[-1]not in' .'and not any(c in name for c in'\\/:*?"<>|')and who['native_profile_id']==_save.folder_name(name),'native bank path identity differs')
  p=self.data/'save/UserData/CampaignScopes'/self.bank/'45410049'/who['native_profile_id']/name
  require(p.resolve()==p and not p.is_symlink(),'native bank profile path traverses a symlink');return p

 def _registry(self,index):
  require(type(index)is int and 0<=index<4,'native campaign profile index differs');p=self.root/'characters'/f'{index}.json'
  if not p.exists():return None
  raw=p.read_bytes();v=json.loads(raw)
  require(set(v)=={'schema','campaign','bank','index','slot','commit','native_snapshot','fighter','operation'}and v['schema']==SCHEMA and v['campaign']==self.campaign and v['bank']==self.bank and type(v['index'])is int and v['index']==index,'native campaign registry identity differs')
  require(all(hexfield(v[k],64)for k in('commit','native_snapshot','operation')),'native campaign registry digest differs')
  identifier(v['slot']);who=binding(v['fighter']);require(who['native_profile_index']==index,'native campaign registry profile differs')
  snapshot=(self.root/'native-snapshots'/(v['native_snapshot']+'.bin')).read_bytes()
  require(digest(snapshot)==v['native_snapshot'],'native character snapshot hash differs');self._character(who,snapshot)
  return v

 def load(self,index,*,check_native=True):
  v=self._registry(index)
  if v is None:return None
  saved=self.library.load(self.campaign,v['slot'])
  require(saved['commit']==v['commit']and saved['record']['fighter']==v['fighter']and saved['record']['operation']==v['operation'],'native/source campaign pointers differ; recover the pending save first')
  if check_native:
   native=self.native_path(v['fighter']).read_bytes();self._character(v['fighter'],native)
   require(digest(native)==v['native_snapshot'],'native character changed outside its closed campaign save')
  return dict(registry=v,source=saved)

 def publish(self,slot,payload,who,native,*,expected,evidence):
  slot=identifier(slot);who=self._character(who,native)
  require(isinstance(payload,bytes)and 1<=len(payload)<=4*1024*1024 and(expected is None or hexfield(expected,64))and hexfield(evidence,64),'native save publication fields differ')
  require(self.native_path(who).read_bytes()==native,'native snapshot is not the current bank file')
  values=dict(schema=SCHEMA,campaign=self.campaign,bank=self.bank,index=who['native_profile_index'],slot=slot,parent=expected,fighter=who,checkpoint=digest(payload),native_snapshot=digest(native),evidence=evidence)
  operation=digest(json_bytes(values));intent=dict(**values,operation=operation)
  with locked(self.root/'.publication.lock'):
   self._recover_locked()
   old=self._registry(who['native_profile_index'])
   if old is None:require(expected is None,'native save has no registered parent')
   else:require(old['slot']==slot and old['fighter']==who and(old['commit']==expected or old['operation']==operation),'native campaign registry changed; refusing a rebase')
   current=self.library.load(self.campaign,slot)if(self.library.directory(self.campaign,slot)/'current.json').exists()else None
   require((current['commit']if current else None)==expected or current is not None and current['record']['operation']==operation,'native campaign source pointer changed; refusing a rebase')
   exclusive(self.root/'native-snapshots'/(intent['native_snapshot']+'.bin'),native)
   exclusive(self.root/'checkpoints'/(intent['checkpoint']+'.bin'),payload)
   exclusive(self.root/'transactions'/(operation+'.json'),json_bytes(intent));self._point('after-intent')
   return self._finish(intent)

 def _finish(self,intent):
  v=dict(intent);operation=v.pop('operation',None)
  require(hexfield(operation,64)and digest(json_bytes(v))==operation and v.get('schema')==SCHEMA and v.get('campaign')==self.campaign and v.get('bank')==self.bank,'native save intent identity/hash differs')
  require(set(v)=={'schema','campaign','bank','index','slot','parent','fighter','checkpoint','native_snapshot','evidence'},'native save intent fields differ')
  require(v['parent']is None or hexfield(v['parent'],64),'native save intent parent differs')
  require(all(hexfield(v[k],64)for k in('checkpoint','native_snapshot','evidence')),'native save intent digest differs')
  native=(self.root/'native-snapshots'/(v['native_snapshot']+'.bin')).read_bytes();payload=(self.root/'checkpoints'/(v['checkpoint']+'.bin')).read_bytes()
  require(digest(native)==v['native_snapshot']and digest(payload)==v['checkpoint'],'native save staged bytes differ')
  who=self._character(v['fighter'],native);require(who['native_profile_index']==v['index'],'native save intent profile differs')
  require(self.native_path(who).read_bytes()==native,'native saved file changed before source publication')
  old=self._registry(v['index'])
  if old is None:require(v['parent']is None,'native save has no registered parent')
  else:require(old['slot']==v['slot']and old['fighter']==who and(old['commit']==v['parent']or old['operation']==operation),'native campaign registry changed; refusing a rebase')
  saved=self.library.commit(self.campaign,v['slot'],payload,who,operation=operation,evidence=v['evidence'],expected=v['parent']);self._point('after-source-commit')
  registry=dict(schema=SCHEMA,campaign=self.campaign,bank=self.bank,index=v['index'],slot=v['slot'],commit=saved['commit'],native_snapshot=v['native_snapshot'],fighter=who,operation=operation)
  atomic(self.root/'characters'/f'{v["index"]}.json',json_bytes(registry));self._point('after-registry')
  receipt=dict(schema=SCHEMA,campaign=self.campaign,bank=self.bank,index=v['index'],slot=v['slot'],parent=v['parent'],commit=saved['commit'],revision=saved['record']['revision'],checkpoint=v['checkpoint'],native_snapshot=v['native_snapshot'],operation=operation,evidence=v['evidence'])
  exclusive(self.root/'receipts'/(operation+'.json'),json_bytes(receipt));return receipt

 def _check_receipt(self,path,intent):
  require(not path.is_symlink(),'native campaign receipt traverses a symlink')
  row=json.loads(path.read_bytes())
  expected={key:intent[key]for key in ('schema','campaign','bank','index','slot','parent','checkpoint','native_snapshot','operation','evidence')}
  require(type(row)is dict and set(row)==set(expected)|{'commit','revision'} and
          all(type(row[k])is type(value)and row[k]==value for k,value in expected.items())and
          hexfield(row['commit'],64)and type(row['revision'])is int and row['revision']>=1,
          'native campaign completed receipt differs')
  slot=self.library.directory(self.campaign,intent['slot'])
  commit=slot/'commits'/(row['commit']+'.json')
  require(commit.resolve()==commit,'native campaign historical commit traverses a symlink')
  raw=commit.read_bytes()
  expected={key:intent[key]for key in ('campaign','slot','parent','fighter','checkpoint','operation','evidence')}
  expected.update(schema=SLOT_SCHEMA,revision=row['revision'])
  require(digest(raw)==row['commit']and json.loads(raw)==expected,'native campaign receipt commit differs')

 def validate_operation_publication(self, publication, *, schema, operation, slot, who, parent, checkpoint):
  """Match a higher-level receipt to the independently committed journal pair."""
  require(type(publication) is dict and hexfield(publication.get('native_snapshot'),64),
          'native operation publication differs')
  evidence=digest(json_bytes(dict(policy=schema,operation=operation,native=publication['native_snapshot'])))
  values=dict(schema=SCHEMA,campaign=self.campaign,bank=self.bank,index=who['native_profile_index'],
              slot=slot,parent=parent,fighter=who,checkpoint=checkpoint,
              native_snapshot=publication['native_snapshot'],evidence=evidence)
  key=digest(json_bytes(values))
  intent={**values,'operation':key}
  transaction=self.root/'transactions'/(key+'.json')
  require(not transaction.is_symlink() and transaction.read_bytes()==json_bytes(intent),
          'native operation publication has no matching durable transaction')
  path=self.root/'receipts'/(key+'.json')
  self._check_receipt(path,intent)
  require_receipt_fields(publication,json.loads(path.read_bytes()))

 def validate_abandoned_operation(self, *, who, slot, parent, native_before, deferred_outcomes=None):
  """The old bytes or a later committed native/source pair must still exist."""
  if deferred_outcomes is not None:
   deferred_outcomes.append(partial(self.validate_abandoned_operation, who=who,slot=slot,
                                    parent=parent,native_before=native_before))
   return
  current=self.load(who['native_profile_index'],check_native=False)
  native=self.native_path(who).read_bytes()
  if current is None:
   require(parent is None and digest(native)==native_before,
           'abandoned native operation conflicts with the signed character')
   return
  registry=current['registry']
  require(registry['fighter']==who and registry['slot']==slot,
          'abandoned native operation conflicts with the registered character')
  expected=native_before if registry['commit']==parent else registry['native_snapshot']
  require(digest(native)==expected,'abandoned native operation conflicts with the signed character')

 def _recover_locked(self):
  receipts=[]
  for p in sorted((self.root/'transactions').glob('*.json')):
   require(hexfield(p.stem,64)and not p.is_symlink(),'native campaign transaction path differs')
   intent=json.loads(p.read_bytes())
   require(type(intent)is dict and intent.get('operation')==p.stem,'native campaign transaction filename differs')
   values={k:v for k,v in intent.items()if k!='operation'}
   require(set(values)=={'schema','campaign','bank','index','slot','parent','fighter','checkpoint','native_snapshot','evidence'} and
           values['schema']==SCHEMA and values['campaign']==self.campaign and values['bank']==self.bank and
           digest(json_bytes(values))==p.stem,'native save intent identity/hash differs')
   receipt=self.root/'receipts'/p.name
   if receipt.exists()or receipt.is_symlink():
    self._check_receipt(receipt,intent)
   else:
    receipts.append(self._finish(intent))
  return receipts

 def recover(self):
  with locked(self.root/'.publication.lock'):return self._recover_locked()
