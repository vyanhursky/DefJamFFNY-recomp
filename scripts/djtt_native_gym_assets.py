"""Keep the owned Gym’s unqualified style and move paths behind a native notice."""
import struct

from djtt_native_apt_overrides import append_overrides, require
from djtt_native_entry_assets import popup
from djtt_story_campaign import digest
from hd_assets import archive_entries, unpack_refpack
from langpack import big_replace, refpack_store

MOVIE='screens/story/gym.big'
APT='35c819d5f13e32b0bc7df2216ae824f76cd79e89ea49b598d33f2f0834898000'
CONST='68ef67b2cf832289b407455a34aed535cc0204d2cfd4014c409ac06adbb03f78'
SELECT=0x10739
SELECT_NAME=0x1073c
ORIGINAL_NAME='djttOriginalGymKeyX'
TRAIN=0x11c65
TRAIN_NAME=0x11c68
ORIGINAL_TRAIN_NAME='djttOriginalTrainSkillsKeyX'
QUERY='Campaign.GymTrainingOnly()'
NOTICE=popup('djttGymTrainingOnly','THE TAKEOVER','Styles and moves are unavailable here. Choose Train Skills to spend development points.','Back','CLOSE')
BATCH='Campaign.GymTrainingBatch('
BATCH_NOTICE=popup('djttGymTrainingReview','THE TAKEOVER','Review your training levels and available development points before confirming.','Back','CLOSE')


def select(c,original):
 c.var('nMenuIndex');c.number(0);c.emit(0x49);c.jump(0x9d,'original')
 c.string(QUERY);root_method(c,'FuncCall',0x52);c.string('1');c.emit(0x49);c.jump(0x9d,'notice')
 c.label('original');original()
 c.label('notice');c.string(NOTICE);root_method(c,'openPopup',0x5d);c.ret()


def root_method(c, method, opcode):
 c.number(1);c.var('_level0');c.string('_root');c.emit(0x4e);c.string(method);c.emit(opcode)


def confirm_training(c,original):
 c.var('menuFocus');c.string('confirm');c.emit(0x49);c.jump(0x9d,'confirm');c.jump(0x99,'original')
 c.label('confirm')
 c.var('infoBox');c.string('confirmNo');c.emit(0x4e);c.string('textColor');c.emit(0x4e)
 c.number(0);c.emit(0x49);c.jump(0x9d,'selected');c.jump(0x99,'original')
 c.label('selected')
 c.string(BATCH)
 for row in range(5):
  c.var('aSkillIncrease');c.number(row);c.emit(0x4e);c.number(2);c.emit(0x0d,0x47)
  c.string(',' if row<4 else ')');c.emit(0x47)
 root_method(c,'FuncCall',0x52);c.string('1');c.emit(0x49);c.jump(0x9d,'original')
 c.string(BATCH_NOTICE);root_method(c,'openPopup',0x5d);c.ret()
 c.label('original');original()


def patch_movie(raw,const):
 require(digest(raw)==APT and digest(const)==CONST and raw[SELECT]==raw[TRAIN]==0x9b,'native Gym input differs')
 renamed=bytearray(raw)
 for offset,name in ((SELECT_NAME,ORIGINAL_NAME),(TRAIN_NAME,ORIGINAL_TRAIN_NAME)):
  renamed.extend(bytes(-len(renamed)%4))
  struct.pack_into('<I',renamed,offset,len(renamed))
  renamed+=name.encode('ascii')+b'\0'
 definitions=[dict(name='keyX',original_name=ORIGINAL_NAME,definition=SELECT,build=select)]
 changed,proof=append_overrides(bytes(renamed),const,frame=0,pool_at=0x104d0,definitions=definitions,
     texts=('nMenuIndex',QUERY,'FuncCall','1','_level0','_root',NOTICE,'openPopup'))
 definitions=[dict(name='keyX',original_name=ORIGINAL_TRAIN_NAME,definition=TRAIN,build=confirm_training)]
 changed,batch=append_overrides(changed,const,frame=2,pool_at=0x1161c,definitions=definitions,
     texts=('menuFocus','confirm','infoBox','confirmNo','textColor',BATCH,'aSkillIncrease',',',')',
            'FuncCall','1','_level0','_root',BATCH_NOTICE,'openPopup'))
 mutable=set(range(SELECT_NAME,SELECT_NAME+4))|set(range(TRAIN_NAME,TRAIN_NAME+4))
 for frame in (proof['frame_header'],batch['frame_header']):mutable.update(range(frame,frame+8))
 require(all(a==b or i in mutable for i,(a,b) in enumerate(zip(raw,changed))),
     'owned Gym wrapper changed unrelated original bytes')
 return changed,dict(schema='djtt-native-gym-training-2',input_apt_sha256=APT,input_const_sha256=CONST,
     output_apt_sha256=digest(changed),wrapper=proof,batch_wrapper=batch)


def patch_archive(raw):
 movies=dict(archive_entries(raw))
 inner=unpack_refpack(movies[MOVIE]);parts=dict(archive_entries(inner))
 changed,proof=patch_movie(parts['gym.apt'],parts['gym.const'])
 result=big_replace(raw,{MOVIE:refpack_store(big_replace(inner,{'gym.apt':changed}))})
 require({k:v for k,v in movies.items() if k!=MOVIE}=={k:v for k,v in archive_entries(result) if k!=MOVIE},
     'owned Gym wrapper changed another movie')
 proof.update(input_archive_sha256=digest(raw),output_archive_sha256=digest(result))
 return result,proof
