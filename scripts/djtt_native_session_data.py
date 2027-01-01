"""Canonical native Continue manifest, separate from New/legacy entry packets.

Rows bind actual signed native profiles to saved source commits/capsules. This
module prepares data only; native menu intent and loaded-profile checks still
own admission. It never starts a game, drives controls or publishes a save.
"""
import re
from djtt_story_campaign import digest
from djtt_native_cap_photo import validate,_save


def require(ok,message):
 if not ok:raise ValueError(message)


def hexfield(value,size):
 return isinstance(value,str)and re.fullmatch('[0-9a-f]{'+str(size)+'}',value)is not None


def nonce(process,serial):
 require(hexfield(process,64)and type(serial)is int and 1<=serial<=0xffffffff,'Continue menu epoch differs')
 return digest(f'djtt-native-session-menu-1\n{process}\n{serial}\n'.encode('ascii'))


def character(index,profile,commit,hub_raw,capsule):
 require(type(index)is int and 0<=index<4,'Continue native profile index differs')
 name=validate(profile)
 require(1<=len(name)<=8 and name[-1]not in' .'and not any(c in name for c in'\\/:*?"<>|'),'Continue native name is not portable')
 require(hexfield(commit,64)and isinstance(hub_raw,bytes)and isinstance(capsule,bytes),'Continue source binding differs')
 fields=capsule.split(b'\n',2);token=digest(hub_raw)
 require(len(fields)==3 and fields[0]in(b'DJNH3',b'DJNH4')and fields[1]==digest(fields[2]).encode('ascii')and capsule.endswith(b'\n'),'Continue source capsule differs')
 payload=fields[2].split(b'\n')
 require(len(payload)>=4 and payload[0]==token.encode('ascii')and payload[1]==str(index).encode('ascii'),'Continue source token/profile differs')
 return dict(index=index,name=name,folder=_save.folder_name(name),profile_hash=digest(profile),commit=commit,token=token,capsule_hash=digest(capsule))


def manifest(bank,serial,menu_nonce,characters):
 require(hexfield(bank,16)and hexfield(menu_nonce,64)and type(serial)is int and 1<=serial<=0xffffffff,'Continue manifest identity differs')
 require(isinstance(characters,list)and 1<=len(characters)<=4,'Continue character count differs')
 fields=['DJCM1',bank,str(serial),menu_nonce,str(len(characters))];last=-1
 keys={'index','name','folder','profile_hash','commit','token','capsule_hash'}
 for c in characters:
  require(isinstance(c,dict)and set(c)==keys and type(c['index'])is int and last<c['index']<4,'Continue character index/order differs');last=c['index']
  name=c['name'];require(isinstance(name,str)and 1<=len(name)<=8 and all(32<=ord(x)<127 for x in name)and name[-1]not in' .'and not any(x in name for x in'\\/:*?"<>|')and c['folder']==_save.folder_name(name),'Continue name/folder differs')
  require(all(hexfield(c[k],64)for k in('profile_hash','commit','token','capsule_hash')),'Continue character hashes differ')
  fields += [str(c['index']),name,c['folder'],c['profile_hash'],c['commit'],c['token'],c['capsule_hash']]
 raw=('\n'.join(fields)+'\n').encode('ascii');require(len(raw)<2048,'Continue manifest extent differs');return raw


def save_ack(bank,serial,menu_nonce,request_hash,commit,profile_hash,token):
 require(hexfield(bank,16)and type(serial)is int and 1<=serial<=0xffffffff and all(hexfield(x,64)for x in(menu_nonce,request_hash,commit,profile_hash,token)),'native campaign Save acknowledgement differs')
 return ('\n'.join(['DJSV1',bank,str(serial),menu_nonce,request_hash,commit,profile_hash,token])+'\n').encode('ascii')
