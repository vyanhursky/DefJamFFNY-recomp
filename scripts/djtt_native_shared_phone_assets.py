"""Build a private shared Message Center from the owner's FFNY dump.

Only a read-only native source-version reply selects the four-field portrait
lookup. The original three-field stock lookup and other consumers stay intact.
Legacy source-only phone recipes remain frozen. Outputs are never shipped here.
"""
import struct,importlib.util
from pathlib import Path
from djtt_native_entry_assets import Code
from djtt_native_phone_assets import append_blank_frame,NEUTRAL,ORIGINAL_APT,big,refpack_literals,MOVIE
from hd_assets import archive_entries,unpack_refpack
from djtt_story_campaign import digest
POLICY='djtt-native-shared-phone-1'
ORIGINAL_CONST='b3aa53fb8969db7be63864a546b2b609cc990fec1dc32848e91a39419c2dc9dc'
PATCHED_APT='f4b6159ec3b3c971db1da3668d8b97900040b966ca9f6ac8c36337d0fbd7127b'
PATCHED_CONST='f079fc60977636b0726f0932508e3346aafd4db1d711275c41e283016b0f429e'

def patch_movie(raw,const):
 if digest(raw)!=ORIGINAL_APT or digest(const)!=ORIGINAL_CONST:raise ValueError('original phone APT/constants differ')
 sp=importlib.util.spec_from_file_location('shared_phone_apt',Path(__file__).with_name('apt-dump.py'));apt=importlib.util.module_from_spec(sp);sp.loader.exec_module(apt)
 entry,rows=apt.parse_const(const);movie=apt.parse_character(raw,entry);chars=apt.read_characters_list(raw,movie)
 if rows[91].type!=1 or rows[91].value!='getViewedSubject(_root.aMessages[messageIndex]) = 'or raw[0x30d9:0x30db]!=bytes([0xa2,43]):raise ValueError('phone trace/portrait call binding differs')
 constants=bytearray(const);struct.pack_into('<I',constants,32+91*8+4,len(constants));constants+=b'djttMessagePortrait\0'
 sprite=chars[89];raw0=append_blank_frame(raw,sprite['offset'],sprite['frames'][0][0][1]['instructions_at'],NEUTRAL);out=bytearray(raw0);out[0x30da]=91
 def append(blob):out.extend(bytes((-len(out))%4));pos=len(out);out.extend(blob);return pos
 texts=('_root','message','FuncCall','Campaign.PhoneV3()','1','getID','getTypeFrom','djttMessagePortrait')
 strings={x:append(x.encode()+b'\0')for x in texts};parameter=append(struct.pack('<I',strings['message']));action_at=append(b'');head=bytearray([0x9b]);head.extend(bytes((-(action_at+1))%4));c=Code(action_at+len(head)+24,strings)
 c.string('Campaign.PhoneV3()');c.method('FuncCall',1,result=True);c.string('1');c.emit(0x49);c.jump(0x9d,'source')
 c.var('message');c.number(1);c.string('getTypeFrom');c.emit(0x3d,0x3e);c.label('source');c.var('message');c.number(1);c.string('getID');c.emit(0x3d,0x3e)
 code=c.finish();out+=head+struct.pack('<6I',strings['djttMessagePortrait'],1,parameter,len(code),0x98765432,0x12345678)+code+b'\0'
 item=append(struct.pack('<II',1,action_at));frames=struct.unpack_from('<I',raw,movie['offset']+12)[0];count,items=struct.unpack_from('<II',raw,frames);old=struct.unpack_from('<'+str(count)+'I',raw,items);array=append(struct.pack('<'+str(count+1)+'I',*old,item));struct.pack_into('<II',out,frames,count+1,array)
 allowed=set(range(sprite['offset']+8,sprite['offset']+16))|set(range(frames,frames+8))|{0x30da}
 if any(x!=y and i not in allowed for i,(x,y)in enumerate(zip(raw,out))):raise ValueError('unrelated phone APT byte changed')
 _,updated=apt.parse_const(bytes(constants))
 if [(x.type,x.value)for i,x in enumerate(updated)if i!=91]!=[(x.type,x.value)for i,x in enumerate(rows)if i!=91]:raise ValueError('unrelated phone constant changed')
 if digest(out)!=PATCHED_APT or digest(constants)!=PATCHED_CONST:raise ValueError('shared phone recipe fingerprint differs')
 proof=dict(policy=POLICY,original_portraits=[v['name']for frame in sprite['frames']for kind,v in frame if kind=='FrameLabel'],neutral_label=NEUTRAL,original_apt_sha256=digest(raw),patched_apt_sha256=digest(out),original_const_sha256=digest(const),patched_const_sha256=digest(constants),stock_portrait_function='getTypeFrom',source_portrait_function='getID',portrait_call_operand=0x30da,trace_constant_rebound=91,native_activation_qualified=False)
 return bytes(out),bytes(constants),proof


def patch_archive(blob, *, assets=None):
 rows=list(archive_entries(blob));matches=[i for i,(n,_)in enumerate(rows)if n==MOVIE]
 if len(matches)!=1:raise ValueError('shared phone archive entry differs')
 index=matches[0];original=unpack_refpack(rows[index][1]);parts=list(archive_entries(original));lookup=dict(parts)
 if len(lookup)!=len(parts):raise ValueError('shared phone duplicate member')
 apt,const,proof=patch_movie(lookup['msgCentr.apt'],lookup['msgCentr.const'])
 replacements={'msgCentr.apt':apt,'msgCentr.const':const}
 changed=[(n,replacements.get(n,b)) for n,b in parts]
 if assets is not None:
  from djtt_native_phone_og import LABEL, MOVIE as portrait_movie, replace_icon, texture
  alternate={'apt':apt,'const':const,'o':lookup['msgCentr.o'],
             'xsh':replace_icon(lookup['msgCentr.xsh'],texture(assets))}
  changed.extend((f'{portrait_movie}.{extension}',data) for extension,data in alternate.items())
  proof.update(og_portrait_label=LABEL,phone_movie=portrait_movie,native_wrap=True,member_alignment=16)
 rebuilt=big(changed,original[:4],alignment=proof.get('member_alignment',1))
 if assets is not None:
  offset=16
  for name,_ in changed:
   start=struct.unpack_from('>I',rebuilt,offset)[0]
   if start%16:raise ValueError(f'phone archive member {name} lost native alignment')
   offset+=9+len(name)
 rows[index]=(MOVIE,refpack_literals(rebuilt));output=big(rows,blob[:4])
 if list(archive_entries(unpack_refpack(dict(archive_entries(output))[MOVIE])))!=changed:raise ValueError('shared phone archive round-trip differs')
 if [(n,digest(b))for n,b in archive_entries(output)if n!=MOVIE]!=[(n,digest(b))for n,b in archive_entries(blob)if n!=MOVIE]:raise ValueError('shared phone changed another movie')
 return output,dict(**proof,original_archive_sha256=digest(blob),patched_archive_sha256=digest(output),unchanged_outer_movies=len(rows)-1,unchanged_inner_assets=[n for n,b in parts if n not in replacements])
