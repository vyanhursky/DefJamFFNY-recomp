"""Bind a real native creator's choices to source Rollins UI in the same game.

A fresh source seed remains tutorial-pending until actual UI confirms exit.
No lesson success, fight, wallet credit or existing player slot is manufactured.
"""
from pathlib import Path
import json,re
from djtt_tutorial import TutorialStore,require
from djtt_tutorial_campaign import TutorialServices,seed_bytes
from djtt_tutorial_paper import TutorialPaperRuntime
from djtt_tutorial_hub import opening_hub
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_campaign_continuous import publish
from djtt_story_identity import PSP_MENU_TO_STYLE
from djtt_story import information_message


def read_character(raw,token,serial):
 require(isinstance(raw,bytes)and len(raw)<256,'native character receipt exceeds bound')
 fields=raw.decode('ascii').splitlines()
 require(raw==('\n'.join(fields)+'\n').encode('ascii')and raw.endswith(b'\n')and len(fields)in(9,10)and fields[:3]==[('DJNC2'if len(fields)==10 else'DJNC1'),token,str(serial)],'native character receipt identity differs')
 episode=fields[9]if len(fields)==10 else None
 require(episode is None or bool(re.fullmatch('[0-9a-f]{64}',episode)),'native character episode nonce differs')
 index,name,menu,home,stored,core=fields[3:9]
 require(all(re.fullmatch('[0-9]+',x)for x in(index,menu,home,stored,core)),'native character numeric field differs')
 require(all(str(int(x))==x for x in(index,menu,home,stored,core)),'native character numeric encoding differs')
 index,menu,home,stored,core=map(int,(index,menu,home,stored,core))
 require(0<=index<=3 and 0<=menu<5 and 0<=home<5 and stored==PSP_MENU_TO_STYLE[menu]and 0<core<255,'native character setup fields differ')
 require(1<=len(name)<=8 and all(32<=ord(c)<127 for c in name),'source character label requires1..8 printable ASCII bytes')
 result=dict(bank=token,serial=serial,index=index,name=name,style_menu=menu,area=home,stored_style=stored,native_core=core,receipt_sha256=digest(raw))
 if episode is not None:result['episode']=episode
 return result


def fresh_seed(services,character):
 seed,proof=services.fresh(character['area'],character['style_menu'])
 p=bytearray(seed['pages']['profile']);p[4:13]=character['name'].encode('ascii').ljust(9,b'\0');seed['pages']['profile']=bytes(p)
 seed['profile_origin']=dict(kind='native-ffny-creator',area=character['area'],style_menu=character['style_menu'],character=character)
 services.validate(seed);return seed,proof


class NewCharacterTutorial(TutorialPaperRuntime):
 def __init__(self,args,character,root,shared,*,route=None):
  self.shared=Path(shared);self.character=character;self.args=args
  args.native_profile_index=character['index']
  root=Path(root);root.mkdir(exist_ok=False)
  services=TutorialServices(args.elf,args.assets,args.host);seed,proof=fresh_seed(services,character)
  write_once(root/'seed.json',seed_bytes(seed));write_once(root/'fresh-proof.json',json_bytes(proof));write_once(root/'native-character.json',json_bytes(character))
  bootstrap=services.bootstrap(seed);write_once(root/'bootstrap.json',json_bytes(bootstrap));store=TutorialStore(root/'journal',bootstrap)
  super().__init__(services,seed,store,root,route=route,pictures=True)
 def acknowledgement_directory(self):return self.shared/'acks'
 def show(self,value):
  token=value['token']
  if value['phase']=='exit_message':
   from textwrap import wrap
   from djtt_comic_presentation import card
   number,source=next((i,row) for i,row in enumerate(self.services.intro['pages']) if row['speaker_slot']==2)
   body='\n'.join(source['lines'][:source['declared_line_count']])
   portrait=self.paper.presentation.portraits.image(self.paper.cp,self.paper.action,
       dict(kind='dialogue',number=number,source_page=number,speaker=2,body=body))
   require(portrait is not None,'Rollins training exit portrait is missing')
   picture=self.paper.presentation.compose(1,self.services.intro['header_words'][0],portrait)
   page=dict(token=token,body='\n'.join(wrap(' '.join(value['body'].split()),width=35)))
   raw=card(self.paper.action,page,picture,value['title'],value['subtitle'])
   for filename,data in ((token+'.json',json_bytes(value)),(token+'.card',raw)):
    write_once(self.root/'views'/filename,data)
   write_once(self.root/(token+'.rgba'),picture['pixels'])
   write_once(self.root/(token+'.typeface'),picture['typeface'])
   publish(self.card_path,raw);self.current=value
  else:
   super().show(value)
  for ext in ('.rgba','.typeface'):
   p=self.root/(token+ext)
   if p.exists():write_once(self.shared/p.name,p.read_bytes())
  publish(self.shared/'card.txt',self.card_path.read_bytes())
 def queue_test(self,elapsed):
  if self.route=='skip'and len(self.current['options'])>1:
   value=self.current;token=value['token'];since=self.shown.get(token)
   if since is None or elapsed-since<1:return
   kind='exit'if value['phase']=='menu'else'confirm'
   choices=[i for i,o in enumerate(value['options'])if o['action']['kind']==kind]
   require(len(choices)==1,'new tutorial QA action is not available')
   selected=choices[0];steps=getattr(self,'menu_steps',{});self.menu_steps=steps
   queue=steps.setdefault(token,dict(sent=0,next=elapsed))
   if elapsed>=queue['next']:
    if queue['sent']<selected:
     sequence=queue['sent']+1;name=f'{token}-{sequence:04d}.key'
     write_once(self.root/'input'/name,f'DJTI2\n{token}\n{sequence}\nDown\n'.encode('ascii'));queue['sent']+=1;queue['next']=elapsed+.45
    else:write_once(self.root/'input'/(token+'.press'),f'DJTI1\n{token}\n'.encode('ascii'))
  else:super().queue_test(elapsed)
  for p in(self.root/'input').glob('*'):write_once(self.shared/'input'/p.name,p.read_bytes())
  # Native UI reads one live pad stream for both the crib and source pages.
  data=self.live.read_bytes();offset=getattr(self,'live_offset',0)
  if len(data)>offset:
   with(self.shared/'live-pad.txt').open('ab')as out:out.write(data[offset:])
   self.live_offset=len(data)
 def begin_exit(self):
  receipt,closed,proof=self.services.close_journal(self.seed,self.store)
  from djtt_campaign_full import FullCampaignServices
  self.hub_services=FullCampaignServices(self.args)
  self.hub=opening_hub(self.hub_services,self.seed,closed,proof,receipt)
  for name,value in(('exit-receipt',receipt),('exit-proof',proof)):write_once(self.root/(name+'.json'),json_bytes(value))
  write_once(self.root/'hub.json',self.hub.encode())
  text=information_message((self.services.assets/f'maestro/infomation/DE{proof["message"]:04d}.bin').read_bytes())
  value=dict(schema='djtt-native-new-tutorial-exit-1',revision=self.store.state['revision'],phase='exit_message',title='THE TAKEOVER',subtitle='Rollins / Training',body='\n'.join(text['lines']),picture_actor=26,options=[dict(label='Continue',action=dict(kind='release-first-offer'))],source_message=proof['message'],qualification='native-pending')
  value['token']=digest(json_bytes(dict(binding=self.store.bootstrap['binding'],view=value)));self.message_view=value;self.handoff_views=[value];self.show(value)
 def on_handoff_complete(self,tail,elapsed):
  write_once(self.root/'handoff.json',json_bytes(dict(policy='djtt-native-new-character-to-rollins-1',character=self.character,journal_tip=self.store.parent,hub_sha256=digest(self.hub.encode()),native_log_end=self.prefix_end,confirmed_message=self.message_view['token'],new_fights=0,new_wins=0,new_earnings=0)))
  publish(self.card_path,b'');publish(self.shared/'card.txt',b'');self.finished=elapsed
 def audit(self):
  replay=TutorialStore(self.root/'journal',self.store.bootstrap,resume=True)
  require(replay.state==self.store.state and self.store.state['phase']=='exited'and self.finished is not None,'new character tutorial did not replay/exit')
  receipt,closed,proof=self.services.close_journal(self.seed,replay)
  from djtt_campaign_full import FullCampaignServices
  hub=opening_hub(FullCampaignServices(self.args),self.seed,closed,proof,receipt)
  require(hub.encode()==(self.root/'hub.json').read_bytes(),'new character hub replay differs')
  for path in(self.root/'views').glob('*.paper.json'):
   record=json.loads(path.read_text());token=record['token'];value=json.loads((self.root/'views'/(token+'.json')).read_text())
   require((self.root/'views'/(token+'.confirmed.json')).exists(),'source Rollins page was not confirmed')
   self.paper.verify(self.root,value,record['source_page'],self.trace)
  return dict(hub_sha256=digest(hub.encode()),character=self.character,exit_reason=receipt['reason'],learned=self.store.state['count'],new_fights=0,new_wins=0,new_earnings=0,source_slot_published=False)
