"""Add scoped APT wrappers without moving original bytecode.

Original functions can branch to extension code beyond their declared body.
Delegate by the original scoped name, preserving those branch destinations,
constant pools and argument semantics. Each wrapper owns its relocated
parameter-name table; callers pin the original frame/function boundaries.
"""
import struct
from djtt_native_entry_assets import Code
from djtt_native_map_geometry import parser
from djtt_story_campaign import digest


def require(ok,message):
 if not ok:raise ValueError(message)


def append_overrides(raw,const,*,frame,pool_at,definitions,texts):
 apt=parser();entry,_=apt.parse_const(const);movie=apt.parse_character(raw,entry)
 require(movie['type']=='Movie'and type(frame)is int and 0<=frame<len(movie['frames']),'native override movie/frame differs')
 require(raw[pool_at]==0x88,'native override constant pool differs');p=(pool_at+4)&~3
 count,table=struct.unpack_from('<II',raw,p);require(0<count<=4096 and 0<table<=len(raw)-4*count,'native override pool extent differs')
 original_pool=raw[table:table+4*count];out=bytearray(raw);records=[]
 def append(data):
  out.extend(bytes(-len(out)%4));at=len(out);out.extend(data);return at
 specs=[];alltexts=list(texts)
 for item in definitions:
  at=item['definition'];require(raw[at]==0x9b,'native override function boundary differs');word=(at+4)&~3
  name,nargs,params,size,a,b=struct.unpack_from('<6I',raw,word);body=word+24
  require((a,b)==(0x98765432,0x12345678)and 0<size<=65536 and body+size<=len(raw)and nargs<=8,'native override definition extent differs')
  label=apt.read_cstr(raw,name);require(label==item.get('original_name',item['name']),'native override function name differs')
  args=[apt.read_cstr(raw,struct.unpack_from('<I',raw,params+i*4)[0])for i in range(nargs)]
  alltexts += [item['name'],label,*args];specs.append((item,body,raw[body:body+size],args,label))
 strings={text:append(text.encode('ascii')+b'\0')for text in dict.fromkeys(alltexts)}
 pool=append(original_pool);parameters=[append(struct.pack('<'+'I'*len(args),*(strings[x]for x in args)))if args else 0 for _,_,_,args,_ in specs]
 out.extend(bytes(-len(out)%4));action_at=len(out);action=bytearray(struct.pack('<B3xII',0x88,count,pool))
 for (item,original_at,original,args,label),params in zip(specs,parameters):
  origin=action_at+len(action);header=bytearray([0x9b]);header.extend(bytes(-(origin+1)%4));body_at=origin+len(header)+24
  c=Code(body_at,strings)
  def original_body():
   for arg in reversed(args):c.var(arg)
   c.number(len(args));c.string(label);c.emit(0x3d,0x3e)
  item['build'](c,original_body)
  payload=c.finish();header+=struct.pack('<6I',strings[item['name']],len(args),params,len(payload),0x98765432,0x12345678)
  action+=header+payload;records.append(dict(name=item['name'],original_body=original_at,original_size=len(original),original_body_sha256=digest(original),original_scoped_name=label,delegates_without_relocating_body=True,new_body=body_at,new_size=len(payload),parameters=params))
 action.append(0);out.extend(action)
 item_at=append(struct.pack('<II',1,action_at));frames=struct.unpack_from('<II',raw,entry+8)[1];frame_at=frames+frame*8
 n,items=struct.unpack_from('<II',raw,frame_at);require(n<=4096 and items+4*n<=len(raw),'native override frame items differ')
 pointers=struct.unpack_from('<'+'I'*n,raw,items);new_list=append(struct.pack('<'+'I'*(n+1),item_at,*pointers));struct.pack_into('<II',out,frame_at,n+1,new_list)
 require(all(a==b or frame_at<=i<frame_at+8 for i,(a,b)in enumerate(zip(raw,out))),'native override changed unrelated original content')
 return bytes(out),dict(frame=frame,frame_header=frame_at,action=action_at,constant_pool=pool,pool_count=count,functions=records,original_bytes=len(raw),output_bytes=len(out),only_original_frame_header_changed=True,action_order='before-original-stop')
