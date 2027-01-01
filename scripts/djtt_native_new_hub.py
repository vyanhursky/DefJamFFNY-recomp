"""Data-only source Hub request for a current native New Game episode.

This packet cannot start a fight or credit an outcome. The native director
must independently validate its current character/context before admission.
Legacy receipts and packet versions retain their original interpretation.
"""
import re
from djtt_native_new_tutorial import read_character
from djtt_story_campaign import digest
from djtt_tutorial import require


def request(character,receipt,hub_raw,capsule):
 require(isinstance(character,dict)and isinstance(character.get('episode'),str)and bool(re.fullmatch('[0-9a-f]{64}',character['episode'])),'new hub requires a current character episode')
 require(read_character(receipt,character['bank'],character['serial'])==character,'new hub native character receipt differs')
 require(isinstance(hub_raw,bytes)and isinstance(capsule,bytes)and 74<=len(capsule)<=262144,'new hub source data extent differs')
 require(bool(re.fullmatch('[0-9a-f]{16}',character['bank']))and type(character['serial'])is int and 1<=character['serial']<=0xffffffff,'new hub bank/menu epoch differs')
 lines=capsule.split(b'\n',2)
 require(len(lines)==3 and lines[0]in(b'DJNH3',b'DJNH4')and lines[1]==digest(lines[2]).encode('ascii')and capsule.endswith(b'\n'),'new hub requires a valid source phone capsule')
 fields=lines[2].split(b'\n');token=digest(hub_raw)
 require(len(fields)>=4 and fields[0]==token.encode('ascii')and fields[1]==str(character['index']).encode('ascii'),'new hub capsule source/profile differs')
 return ('\n'.join(['DJNA1',character['bank'],str(character['serial']),str(character['index']),character['episode'],digest(receipt),token,digest(capsule)])+'\n').encode('ascii')


from djtt_native_new_tutorial import NewCharacterTutorial


class AttachedNewCharacterTutorial(NewCharacterTutorial):
 """Actual source tutorial exit admits data before the first native Crib."""
 def __init__(self,*args,asset,native_directory=None,battle_ready=False,first_serial=1,**kwargs):
  self.native_asset=asset;self.battle_ready=battle_ready;self.first_serial=first_serial;super().__init__(*args,**kwargs)
  from pathlib import Path
  self.native_directory=Path(native_directory)if native_directory is not None else self.shared
 def on_handoff_complete(self,tail,elapsed):
  from djtt_native_named_map_data import current_source_capsule
  from djtt_story_campaign import write_once,json_bytes
  from djtt_story_campaign_continuous import publish
  raw,self.hub_source=current_source_capsule(self.hub,self.hub_services,self.character['index'],self.native_asset,battle_ready=self.battle_ready,first_serial=self.first_serial)
  receipt=(self.native_directory/'native-character.txt').read_bytes()
  admission=request(self.character,receipt,self.hub.encode(),raw)
  write_once(self.root/'native-capsule.txt',raw);write_once(self.root/'native-source.json',json_bytes(self.hub_source));write_once(self.root/'native-admission.txt',admission)
  # Publish complete immutable data first; the atomic request is the release.
  publish(self.native_directory/'new-hub-capsule.txt',raw);publish(self.native_directory/'new-hub-attach.txt',admission)
  super().on_handoff_complete(tail,elapsed)
 def audit_attached(self,report):
  from djtt_native_phone_reads import replay
  from djtt_story_campaign import write_once,json_bytes
  require(report.get('source_hub_attached')is True and report.get('source_hub_retired')is True,'new native source hub did not attach/retire')
  following,proof=replay(self.hub,self.hub_services,self.hub_source,report['log'])
  write_once(self.root/'native-read-replay.json',json_bytes(proof));write_once(self.root/'hub-after-native.json',following.encode())
  return following,proof
