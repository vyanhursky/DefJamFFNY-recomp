"""Keep native user-ID editing while guarding owned New/Continue choices.

The native profile list, name editor and other menu contexts remain original.
A read-only owned-scope query precedes Create/Load; a refused choice uses the
original popup. The recipe cannot load a character, switch a bank or save.
"""
import struct
from djtt_native_apt_overrides import append_overrides,require
from djtt_story_campaign import digest
from hd_assets import archive_entries,unpack_refpack
from langpack import big_replace,refpack_store

MOVIE='screens/options/userID.big'
APT='b129e12153e73dbb2b96baf665e8f6c3e4340eecec99584d47b1170f8c94239e'
CONST='1ed9abc453673e6f72fe9121298de70d0f5f8c626fa1b9a4164d8e87bc7952c3'
POPUP='name=djttProfileChoice&title=THE TAKEOVER&message=Choose Create User ID for a new game, or select your saved character when continuing.&options=OK&default=0&note=&help=&callback=CLOSE&static='


def patch_movie(raw,const):
 require(digest(raw)==APT and digest(const)==CONST,'native user-ID input differs')
 # Keep the old definition/body available under a private name. All original
 # keyX dispatches now reach the wrapper, including dynamically bound input.
 # A unique wrapper alone would leave those dynamic dispatches unguarded.
 renamed=bytearray(raw);renamed.extend(bytes(-len(renamed)%4));name_at=len(renamed);renamed+=b'djttOriginalProfileKeyX\0'
 require(raw[0x6e78]==0x9b,'native user-ID keyX definition differs');struct.pack_into('<I',renamed,0x6e7c,name_at)
 def wrapper(c,original):
  c.var('focus');c.string('userIDSelect');c.emit(0x49);c.jump(0x9d,'selection');c.jump(0x99,'original')
  c.label('selection');c.number(0);c.string('getContext');c.emit(0x3d);c.string('STORY_MODE');c.emit(0x49);c.jump(0x9d,'story');c.jump(0x99,'original')
  c.label('story');c.string('menu.listContents.menuItem');c.var('nMenuIndex');c.emit(0x47,0x1c);c.string('createUserItem');c.emit(0x4e,0x73,0x49);c.jump(0x9d,'create')
  c.string('Campaign.ProfileChoice(');c.var('nMenuIndex');c.var('bCreatePlayerShowing');c.emit(0x0b,0x47);c.string(')');c.emit(0x47);c.jump(0x99,'query')
  c.label('create');c.string('Campaign.ProfileChoice(create)')
  c.label('query');c.method('FuncCall',1,result=True);c.string('1');c.emit(0x49);c.jump(0x9d,'original');c.show(POPUP);c.ret()
  c.label('original');original()
 texts=('focus','userIDSelect','getContext','STORY_MODE','menu.listContents.menuItem','nMenuIndex','createUserItem','bCreatePlayerShowing','Campaign.ProfileChoice(',')','Campaign.ProfileChoice(create)','FuncCall','_root','1','openPopup',POPUP)
 result,proof=append_overrides(bytes(renamed),const,frame=1,pool_at=0x6e6c,definitions=[dict(name='keyX',original_name='djttOriginalProfileKeyX',definition=0x6e78,build=wrapper)],texts=texts)
 allowed=lambda i: 0x6e7c<=i<0x6e80 or proof['frame_header']<=i<proof['frame_header']+8
 require(all(a==b or allowed(i)for i,(a,b)in enumerate(zip(raw,result))),'native profile wrapper modified unrelated original bytes')
 return result,dict(schema='djtt-native-profile-choice-1',input_apt_sha256=APT,input_const_sha256=CONST,output_apt_sha256=digest(result),wrapper=proof,original_name_editor_retained=True,original_contexts_retained=True,read_only_admission=True)


def patch_archive(raw):
 packed=dict(archive_entries(raw))[MOVIE];inner=unpack_refpack(packed);parts=dict(archive_entries(inner));changed,proof=patch_movie(parts['userID.apt'],parts['userID.const'])
 result=big_replace(raw,{MOVIE:refpack_store(big_replace(inner,{'userID.apt':changed}))})
 before=dict(archive_entries(raw));after=dict(archive_entries(result));require({k:v for k,v in before.items()if k!=MOVIE}=={k:v for k,v in after.items()if k!=MOVIE},'native profile wrapper changed another movie')
 proof.update(input_archive_sha256=digest(raw),output_archive_sha256=digest(result));return result,proof
