"""Opt-in native first-style/background setup using original FFNY popup art.

Append callbacks after original Choose Style initialization. The original
enterTutorial callback is forwarded unchanged when native setup refuses it.
No creator art or original style controls are replaced. Outputs stay private.
"""
import importlib.util,struct,re
from pathlib import Path
from hd_assets import archive_entries,unpack_refpack
from djtt_native_phone_assets import big,refpack_literals
from djtt_native_entry_assets import Code,patch_archive as entry_archive
from djtt_story_campaign import digest
MOVIE='screens/story/chooseStyle.big'
APT_SHA='75d008e603167901dc1b6f20fabc837f4e84426e7c2a068d1aafbf18e694a81b'
CONST_SHA='49bd4a7192969c53c1a8ed409c80f0730d3ff86339c4785fb3237981cebd96a0'

def patch_movie(raw,const,names):
 if digest(raw)!=APT_SHA or digest(const)!=CONST_SHA:raise ValueError('original Choose Style input changed')
 if len(names)!=5 or any(not re.fullmatch('[A-Z ]{3,24}',x)for x in names):raise ValueError('source background labels differ')
 popup='name=djttNewHometown&title=THE TAKEOVER&message=CHOOSE YOUR STARTING BACKGROUND&options='+','.join(names)+'&default=0&note=&help=&callback=djttNewHometownChoice&static=&cancelindex=5&canceltext=~CMN_BACK'
 spec=importlib.util.spec_from_file_location('djtt_setup_apt',Path(__file__).with_name('apt-dump.py'));apt=importlib.util.module_from_spec(spec);spec.loader.exec_module(apt)
 entry,_=apt.parse_const(const);movie=apt.parse_character(raw,entry);out=bytearray(raw)
 def append(data):out.extend(bytes((-len(out))%4));offset=len(out);out.extend(data);return offset
 texts=['_root','choice','FuncCall','openPopup','closePopup','doExit','djttNewHometownChoice','1','Campaign.NewSetup()','Game.EnterTutorialMode()',popup]+['Campaign.NewHometown('+str(i)+')'for i in range(5)]
 strings={x:append(x.encode('ascii')+b'\0')for x in texts};params=append(struct.pack('<I',strings['choice']))
 action_at=append(b'');action=bytearray()
 def define(name,argc,fn):
  origin=action_at+len(action);head=bytearray([0x9b]);head.extend(bytes((-(origin+1))%4));body=Code(origin+len(head)+24,strings)
  fn(body);code=body.finish();head+=struct.pack('<6I',strings[name],argc,params if argc else 0,len(code),0x98765432,0x12345678);action.extend(head+code)
 def enter(c):
  c.string('Campaign.NewSetup()');c.method('FuncCall',1,result=True);c.string('1');c.emit(0x49);c.jump(0x9d,'hometown')
  c.string('Game.EnterTutorialMode()');c.method('FuncCall',1);c.ret();c.label('hometown');c.show(popup);c.ret()
 def home(c):
  for i in range(5):c.when(i,'home'+str(i))
  c.show(popup);c.ret()
  for i in range(5):c.label('home'+str(i));c.close();c.string('Campaign.NewHometown('+str(i)+')');c.method('FuncCall',1);c.ret()
 define('doExit',0,enter);define('djttNewHometownChoice',1,home);action.append(0);out.extend(action)
 item=append(struct.pack('<II',1,action_at));frames=struct.unpack_from('<I',raw,movie['offset']+12)[0];count,items=struct.unpack_from('<II',raw,frames);old=struct.unpack_from('<'+'I'*count,raw,items)
 array=append(struct.pack('<'+'I'*(count+1),*old,item));struct.pack_into('<II',out,frames,count+1,array)
 result=bytes(out)
 if any(a!=b and not frames<=i<frames+8 for i,(a,b)in enumerate(zip(raw,result))):raise ValueError('style patch modified unrelated original bytes')
 return result,dict(policy='djtt-native-initial-character-setup-1',original_apt_sha256=APT_SHA,original_const_sha256=CONST_SHA,patched_apt_sha256=digest(result),backgrounds=names,changed_frame_header=[frames,frames+8],original_art_retained=True)

def patch_archive(blob,venue_xml,*,continue_gate=False,profile_first=False):
 raw,entry_proof=entry_archive(blob,admission_ack=True,new_game_gate=True,continue_gate=continue_gate,profile_first=profile_first);rows=list(archive_entries(raw));index=next(i for i,(name,_)in enumerate(rows)if name==MOVIE)
 original=unpack_refpack(rows[index][1]);parts=list(archive_entries(original));lookup=dict(parts)
 names=[x.decode('ascii')for x in re.findall(rb'<AREANAME>(.*?)</AREANAME>',venue_xml)]
 apt,proof=patch_movie(lookup['chooseStyle.apt'],lookup['chooseStyle.const'],names)
 rows[index]=(MOVIE,refpack_literals(big([(n,apt if n=='chooseStyle.apt'else b)for n,b in parts],original[:4])))
 result=big(rows,raw[:4]);return result,dict(**proof,entry=entry_proof,source_venue_xml_sha256=digest(venue_xml),input_archive_sha256=digest(blob),output_archive_sha256=digest(result))
