"""Route only a current-owned results Continue; retain the FFNY result movie.

Original stats animation, art, counters and stock Story/Battle key handler stay
in place. Unknown/unowned result scopes delegate to the original handler.
"""
import struct
from djtt_native_apt_overrides import append_overrides,require
from djtt_story_campaign import digest
from hd_assets import archive_entries,unpack_refpack
from langpack import big_replace,refpack_store
MOVIE='screens/battle/matchSm1.big'
APT='11a1f03425804c0cdf3c47251181bccf81f44ceb22705c6bac49d77adfbfb53c'
CONST='e51193cfd19500e0cb1fcd58b96ca38add1b0d26fce401f9bc1f744cf37423ac'


def build_continue(c,original):
 # Preserve original first-A stats snap. Only a completed list may continue.
 c.var('playerContent1');c.string('building');c.emit(0x4e,0x74,0x49);c.jump(0x9d,'query');c.jump(0x99,'original')
 c.label('query');c.string('Campaign.ResultContinue()');c.method('FuncCall',1,result=True);c.string('1');c.emit(0x49);c.jump(0x9d,'accepted')
 c.label('original');original()
 c.label('accepted');c.ret()


def build_dual_continue(c,original):
 # Native two-fighter summary has a post-snap lock and per-controller list.
 c.var('xLocked');c.emit(0x73,0x49);c.jump(0x9d,'original')
 c.string('playerContent');c.var('nContrID');c.emit(0x47,0x1c);c.string('building');c.emit(0x4e,0x74,0x49);c.jump(0x9d,'query');c.jump(0x99,'original')
 c.label('query');c.string('Campaign.ResultContinue()');c.method('FuncCall',1,result=True);c.string('1');c.emit(0x49);c.jump(0x9d,'accepted')
 c.label('original');original()
 c.label('accepted');c.ret()


TEXTS=('playerContent1','building','Campaign.ResultContinue()','FuncCall','_root','1')


def patch_movie(raw,const,*,dual=False):
 expected_apt='7a747a5d2bf12b82f0d7f9f6605867c54dd48080137b983892632cfa77fd7ac1'if dual else APT
 expected_const='6ff6d8cafdc44deeceedbc2020a9a109707c6586dee4366b80680cbb91838b55'if dual else CONST
 definition=0x2f54 if dual else 0x26d0;pool=0x2d5c if dual else 0x259c
 require(digest(raw)==expected_apt and digest(const)==expected_const,'native original result input differs')
 renamed=bytearray(raw);renamed.extend(bytes(-len(renamed)%4));name_at=len(renamed);renamed+=b'djttOriginalResultKeyX\0'
 require(raw[definition]==0x9b,'native result keyX definition differs');struct.pack_into('<I',renamed,definition+4,name_at)
 out,proof=append_overrides(bytes(renamed),const,frame=1,pool_at=pool,definitions=[dict(name='keyX',original_name='djttOriginalResultKeyX',definition=definition,build=build_dual_continue if dual else build_continue)],texts=TEXTS+('xLocked','playerContent','nContrID'))
 allowed=lambda i:definition+4<=i<definition+8 or proof['frame_header']<=i<proof['frame_header']+8
 require(all(a==b or allowed(i)for i,(a,b)in enumerate(zip(raw,out))),'native result wrapper changed unrelated original bytes')
 return out,dict(schema='djtt-native-owned-results-continue-1',participants=2 if dual else 1,input_apt_sha256=expected_apt,input_const_sha256=expected_const,output_apt_sha256=digest(out),wrapper=proof,original_results_art_retained=True,original_statistics_animation_retained=True,original_unowned_handler_retained=True,rewards_changed=False)


def patch_archive(raw):
 out=raw;proofs=[];changed_movies=set()
 for n in(1,2):
  movie=f'screens/battle/matchSm{n}.big';changed_movies.add(movie)
  inner=unpack_refpack(dict(archive_entries(out))[movie]);parts=dict(archive_entries(inner));key=f'matchSm{n}'
  changed,proof=patch_movie(parts[key+'.apt'],parts[key+'.const'],dual=n==2)
  out=big_replace(out,{movie:refpack_store(big_replace(inner,{key+'.apt':changed}))});proofs.append(proof)
 before=dict(archive_entries(raw));after=dict(archive_entries(out))
 require({k:v for k,v in before.items()if k not in changed_movies}=={k:v for k,v in after.items()if k not in changed_movies},'native result recipe changed another movie')
 return out,dict(schema='djtt-native-owned-results-continue-2',movies=proofs,input_archive_sha256=digest(raw),output_archive_sha256=digest(out),original_results_art_retained=True)
