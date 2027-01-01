"""Compose named native Map presentation while retaining original shop widgets.

Only an owned V4 campaign changes confirmed Story selection. Original FFNY
delegates to the original function, including its original opponent/tournament
chooser. Venue import art comes from the verified local conversion recipes.
No fight, purchase, save or campaign choice is authorized by this recipe.
"""
import struct
from pathlib import Path
from djtt_native_map_identity import SHOPS
from djtt_native_named_map_data import POLICY,IDENTITY
from djtt_native_map_transition import MOVIE,ORIGINAL_APT
from djtt_native_map_transition_v2 import ORIGINAL_CONST
from djtt_native_apt_overrides import append_overrides,require
from djtt_native_map_geometry import scene
from djtt_story_campaign import digest
from hd_assets import archive_entries,unpack_refpack
from langpack import big_replace,refpack_store


def query(c,command='Campaign.NamedMap()'):
 c.string(command);c.method('FuncCall',1,result=True);c.string('1');c.emit(0x49)


def patch_movie(raw,const):
 # Called only after the already audited five-import venue frontend recipe.
 from djtt_venue_menu_audit import original_pins
 from djtt_native_map_geometry import parser
 apt=parser();entry,_=apt.parse_const(const);pins=original_pins(apt,raw,entry)
 require(set(range(28,34))<=set(pins)and set(range(34,39))<=set(pins),'named native Map lacks original shops/import widgets')
 expected=struct.unpack('<f',struct.pack('<f',pins[0][0]+60))[0]
 def select(c,original):
  query(c);c.jump(0x9d,'source-choice');original()
  c.label('source-choice');query(c,'Campaign.GymNeedsSave()');c.jump(0x9d,'gym-save')
  c.string('Crib.ResetMatchList(');c.var('selectedID');c.emit(0x47);c.string(')');c.emit(0x47);c.method('FuncCall',1);c.ret()
  c.label('gym-save')
  # The measured keyBack path (DF90–DFAC) changes both the original room
  # and the original movie. The locked confirmation can't receive keyBack.
  c.var('_root');c.string('shopImIn');c.number(0);c.emit(0x4f)
  c.string('Crib.Go2Place(0)');c.method('FuncCall',1)
  c.string('story/crib.swf');c.method('transitionStart',1,obj='_parent');c.ret()
 def venues(c,original):
  query(c);c.jump(0x9d,'source-layout');c.jump(0x99,'original-layout')
  c.label('source-layout');c.string('map.pin0._x');c.emit(0xb4);c.raw+=struct.pack('<f',expected);c.emit(0x1d)
  c.label('original-layout');original()
 texts=('Campaign.NamedMap()','Campaign.GymNeedsSave()','FuncCall','_root','1','Crib.ResetMatchList(','selectedID',')','map.pin0._x',
        'shopImIn','Crib.Go2Place(0)','story/crib.swf','transitionStart','_parent')
 result,override=append_overrides(raw,const,frame=0,pool_at=0xd3e4,definitions=[dict(name='djttNamedMapSelect',original_name='storyModeSelect',definition=0xe08d,build=select),dict(name='djttNamedMapVenues',original_name='getAvailableVenues',definition=0xe32b,build=venues)],texts=texts)
 # Native frame0 ends in Stop: put unique wrappers before it. Original
 # definitions retain their names; only the two call-name constants dispatch
 # to wrappers, so the original initialization cannot replace them.
 constants=bytearray(const);_,entries=apt.parse_const(const);aliases=[]
 for index,old,new in((144,'storyModeSelect','djttNamedMapSelect'),(373,'getAvailableVenues','djttNamedMapVenues')):
  require(entries[index].type==1 and entries[index].value==old,'native Map call-name constant differs')
  struct.pack_into('<I',constants,32+index*8+4,len(constants));constants+=new.encode('ascii')+b'\0';aliases.append(dict(index=index,original=old,wrapper=new))
 constants=bytes(constants)
 require(original_pins(apt,result,entry)==pins,'named native Map changed authored widget geometry')
 proof=dict(policy=POLICY,identity_sha256=IDENTITY,input_apt_sha256=digest(raw),input_const_sha256=digest(const),patched_apt_sha256=digest(result),patched_const_sha256=digest(constants),overrides=override,function_call_aliases=aliases,
  original_shops_unchanged=True,original_shop_district_unchanged=True,original_twin_handling_retained=True,source_selection_only=True,stock_opponent_chooser_preserved=True,original_gym_save_return=True,
  source_only_position=dict(frontend=0,original=list(pins[0]),named=[expected,pins[0][1]],reason='Stapleton fight marker must coexist with original Shop District32; native shop/district positions stay fixed.'),
  shops=[dict(key=k,backend=b,pin=p,position=list(pins[p]))for k,b,p in SHOPS],runtime_admitted=False)
 return result,constants,proof


def patch_archive(original,stock_scene,psp,manifest):
 from djtt_venue_red_hook_map import patch_screens as red_hook
 from djtt_venue_red_hook_pack import archive_with_new_members
 from djtt_venue_staten_island_pack import patch_screens as islands
 rows=dict(archive_entries(original));parts=dict(archive_entries(unpack_refpack(rows[MOVIE])))
 require(digest(parts['chsVenue.apt'])==ORIGINAL_APT and digest(parts['chsVenue.const'])==ORIGINAL_CONST,'named Map requires original native frontend input')
 red,_=red_hook(original,stock_scene,Path(psp),Path(manifest),archive_with_new_members)
 extended,locations=islands(original,red,stock_scene,Path(psp),Path(manifest))
 packed=dict(archive_entries(extended))[MOVIE];inner=unpack_refpack(packed);parts=dict(archive_entries(inner))
 raw,const,proof=patch_movie(parts['chsVenue.apt'],parts['chsVenue.const'])
 movie=big_replace(inner,{'chsVenue.apt':raw,'chsVenue.const':const});result=big_replace(extended,{MOVIE:refpack_store(movie)})
 source_rows=dict(archive_entries(extended));out=dict(archive_entries(result));require({k:v for k,v in out.items()if k!=MOVIE}=={k:v for k,v in source_rows.items()if k!=MOVIE},'named Map changed another movie')
 proof.update(original_apt_sha256=ORIGINAL_APT,original_const_sha256=ORIGINAL_CONST,input_archive_sha256=digest(original),patched_archive_sha256=digest(result),imports={str(k):list(v)for k,v in locations.items()},original_native_venue_photos_retained=19,source_import_photos=5)
 return result,proof
