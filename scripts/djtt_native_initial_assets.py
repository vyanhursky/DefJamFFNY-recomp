"""Keep original native Crib actions behind the short first-save boundary.

Owned initial registration and the optional final-save boundary can delay
actions. Camera movement, unread messages and original action bodies remain
native. The default recipe preserves the frozen initial-save wrapper.
"""
import struct
from djtt_native_apt_overrides import append_overrides,require
from djtt_story_campaign import digest
from hd_assets import archive_entries,unpack_refpack
from langpack import big_replace,refpack_store

MOVIE='screens/story/crib.big'
APT='dce41ce878482f511b6115096d60a453ecd9af3eaf066ed2a4842ab9ffb00489'
CONST='07b8cd5b3356d4ab4c9fdf42b8fef29717061f7d6fda007c4adcda11d8fc0d6b'
TEXTS=('_root','FuncCall','Campaign.InitialReady()','1')
SAVE_TEXTS=('Campaign.SaveQuit()','iPopupResult')


def build_ready(c,original):
 c.string('Campaign.InitialReady()');c.method('FuncCall',1,result=True);c.string('1');c.emit(0x49);c.jump(0x9d,'ready');c.ret()
 c.label('ready');original()


def build_save_quit(c,original):
 c.var('iPopupResult');c.number(0);c.emit(0x49);c.jump(0x9d,'yes');original()
 c.label('yes');c.string('Campaign.SaveQuit()');c.method('FuncCall',1,result=True);c.string('1');c.emit(0x49);c.jump(0x9d,'ready');c.ret()
 c.label('ready');original()


def patch_movie(raw,const,*,final_save=False):
 require(type(final_save)is bool,'native Crib final-save option differs')
 require(digest(raw)==APT and digest(const)==CONST,'native initial-save Crib input differs')
 renamed=bytearray(raw);renamed.extend(bytes(-len(renamed)%4));name=len(renamed);renamed+=b'djttOriginalCribKeyX\0'
 require(raw[0x76cc]==0x9b,'native Crib keyX boundary differs');struct.pack_into('<I',renamed,0x76d0,name)
 # Original keyX is defined in frame0; frame1 installs the wrapper after it.
 # Earlier in frame0 would let the original definition overwrite the wrapper.
 definitions=[dict(name='keyX',original_name='djttOriginalCribKeyX',definition=0x76cc,build=build_ready)]
 if final_save:
  require(raw[0x78b0]==0x9b,'native Crib Save/Yes boundary differs');renamed.extend(bytes(-len(renamed)%4));at=len(renamed);renamed+=b'djttOriginalCribConfirmExit\0';struct.pack_into('<I',renamed,0x78b4,at)
  definitions.append(dict(name='confirmExitCallback',original_name='djttOriginalCribConfirmExit',definition=0x78b0,build=build_save_quit))
 result,proof=append_overrides(bytes(renamed),const,frame=1,pool_at=0x72ac,definitions=definitions,texts=TEXTS+(SAVE_TEXTS if final_save else()))
 allowed=lambda i:0x76d0<=i<0x76d4 or final_save and 0x78b4<=i<0x78b8 or proof['frame_header']<=i<proof['frame_header']+8
 require(all(a==b or allowed(i)for i,(a,b)in enumerate(zip(raw,result))),'native initial-save Crib changed unrelated bytes')
 return result,dict(schema='djtt-native-initial-save-Crib-2'if final_save else'djtt-native-initial-save-Crib-1',input_apt_sha256=APT,input_const_sha256=CONST,output_apt_sha256=digest(result),wrapper=proof,original_crib_art_and_actions_retained=True,read_only_query=True)


def patch_archive(raw,*,final_save=False):
 inner=unpack_refpack(dict(archive_entries(raw))[MOVIE]);parts=dict(archive_entries(inner));changed,proof=patch_movie(parts['crib.apt'],parts['crib.const'],final_save=final_save)
 result=big_replace(raw,{MOVIE:refpack_store(big_replace(inner,{'crib.apt':changed}))})
 require({k:v for k,v in archive_entries(raw)if k!=MOVIE}=={k:v for k,v in archive_entries(result)if k!=MOVIE},'native initial-save wrapper changed another movie')
 proof.update(input_archive_sha256=digest(raw),output_archive_sha256=digest(result));return result,proof
