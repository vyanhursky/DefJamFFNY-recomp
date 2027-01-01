"""Bind an owned Map choice or required Crib entry to its native CAP cache.

Read-only capture/derivation, not battle admission. Original core/stat routines
run offline against the audited Xbox image. No controls, source RNG, currency,
character or game state are changed by this module.
"""
from pathlib import Path
import struct
from djtt_story_campaign import digest,json_bytes
from djtt_native_session_data import hexfield
from djtt_native_shop_wallet import require
from djtt_native_named_map_data import FRONTENDS

POLICY='djtt-owned-native-cap-context-1'
FIELDS={'bank','menu','nonce','profile','source','pin','ordinal','name','token','profile_sha','setup_sha'}


def packet(value):
    require(type(value)is dict and set(value)==FIELDS,'native CAP context fields differ')
    require(hexfield(value['bank'],16)and all(hexfield(value[k],64)for k in('nonce','token','profile_sha','setup_sha')),'native CAP context digests differ')
    for k,lo,hi in(('menu',1,0xffffffff),('profile',0,3),('source',0,23),('pin',0,38),('ordinal',1,4096)):
        require(type(value[k])is int and lo<=value[k]<=hi,'native CAP context '+k+' differs')
    require(FRONTENDS[value['source']]==value['pin'],'native CAP named Map correspondence differs')
    name=value['name'];require(isinstance(name,str)and 1<=len(name)<=8 and all(32<=ord(c)<127 for c in name)and name[-1]not in' .'and not any(c in name for c in'\\/:*?"<>|'),'native CAP context name differs')
    return (f"DJCX1\n{value['bank']}\n{value['menu']}\n{value['nonce']}\n{value['profile']} {value['source']} {value['pin']} {value['ordinal']}\n{name}\n{value['token']}\n{value['profile_sha']}\n{value['setup_sha']}\n").encode('ascii')


def parse(raw):
    require(isinstance(raw,bytes)and len(raw)<512,'native CAP context packet exceeds bound')
    fields=raw.decode('ascii').splitlines();require(len(fields)==9 and fields[0]=='DJCX1','native CAP context packet differs')
    numbers=fields[4].split(' ');require(len(numbers)==4,'native CAP context selection differs')
    value=dict(bank=fields[1],menu=int(fields[2]),nonce=fields[3],profile=int(numbers[0]),source=int(numbers[1]),pin=int(numbers[2]),ordinal=int(numbers[3]),name=fields[5],token=fields[6],profile_sha=fields[7],setup_sha=fields[8])
    require(packet(value)==raw,'native CAP context canonical bytes differ');return value


def _read(path,size):
    require(not path.is_symlink(),'native CAP capture traverses symlink')
    with path.open('rb')as f:raw=f.read(size+1)
    require(len(raw)<=size,'native CAP capture exceeds bound');return raw


def log_line(value,request,*,required=False):
    origin='required Crib entry' if required else 'Map confirmation'
    return (f"[DJTT-NATIVE-CAP] CONTEXT menu={value['menu']} ordinal={value['ordinal']} profile={value['profile']} source={value['source']} pin={value['pin']} "
        f"nonce={value['nonce']} token={value['token']} request={request}; read-only native {origin}")


def load(root,ordinal,*,expected,line,required=False):
    require(type(ordinal)is int and 1<=ordinal<=4096,'native CAP capture ordinal differs')
    root=Path(root);directory=root/'contexts';require(directory.resolve()==directory and directory.is_dir(),'native CAP capture root differs')
    stem=directory/f'cap-{ordinal:04d}-';raw=_read(Path(str(stem)+'context.txt'),511);value=parse(raw)
    require(value['ordinal']==ordinal and all(value.get(k)==v for k,v in expected.items()),'native CAP capture differs from current owned episode/choice')
    request=digest(raw);require(line.rstrip('\r\n')==log_line(value,request,required=required),'native CAP capture differs from actual callback log')
    profile=_read(Path(str(stem)+'profile.bin'),0x5950);setup=_read(Path(str(stem)+'setup.bin'),0x1ad4)
    require(len(profile)==0x5950 and len(setup)==0x1ad4 and digest(profile)==value['profile_sha']and digest(setup)==value['setup_sha'],'native CAP captured bytes differ')
    require(profile[8]==1 and profile[12:44].split(b'\0',1)[0]==value['name'].encode('ascii'),'native CAP loaded identity differs')
    return dict(metadata=value,request_sha256=request,profile=profile,setup=setup)


def derive(context,xbe):
    from djtt_xbox_oracle import XboxOracle,XBE_SHA
    from unicorn.x86_const import UC_X86_REG_EAX
    raw=context['profile'];meta=context['metadata'];styles=[-1 if v==255 else v for v in raw[0x140:0x143]]
    count=sum(v!=-1 for v in styles)
    require(1<=count<=3 and all(0<=v<5 for v in styles[:count])and styles[count:]==[-1]*(3-count)and len(set(styles[:count]))==count,'native CAP learned-style shape differs')
    o=XboxOracle(Path(xbe));o.words(o.sp,o.stop,*[v&0xffffffff for v in styles]);o.cpu.reg_write(o.ecx,0);o.cpu.reg_write(o.esp,o.sp);o.cpu.emu_start(0x1a4700,o.stop,count=20000)
    require(o.cpu.reg_read(o.eip)==o.stop and o.cpu.reg_read(o.esp)==o.sp+4,'native CAP original core query did not return')
    core=o.cpu.reg_read(UC_X86_REG_EAX)
    require(0<=core<254 and raw[0x143]==raw[0x4d93]==core+1,'native CAP cached core differs from original styles')
    users=0x1100000;setup=0x1200000;index=meta['profile']
    o.cpu.mem_write(users+0x177c+index*0x5950,raw);o.words(users+0x5ac7c,(index+1)%4);o.words(setup+4,users);o.words(setup+0x344,1)
    o.cpu.mem_write(setup+0x1aab,b'\0');o.cpu.mem_write(setup+0x1abd,bytes((index,)));o.call(0x1ee80,setup,(0,))
    block=bytes(o.cpu.mem_read(setup,0x400));stats=list(struct.unpack_from('<7I',block,0x2b0))
    require(block[0x2ac]==1 and all(v<=255 for v in stats),'native CAP original stat conversion differs')
    return dict(policy=POLICY,context_request_sha256=context['request_sha256'],metadata=meta,xbe_sha256=XBE_SHA,styles=styles,
        original_core_index=core,profile_core_byte=core+1,attributes=list(struct.unpack_from('<6I',raw,0xfc)),native_battle_stat_overrides=stats,
        native_wallet=dict(cash=struct.unpack_from('<I',raw,0x20)[0],dp=struct.unpack_from('<I',raw,0x28)[0]),
        actual_actor_initialized=False,actual_health_qualified=False,battle_admitted=False,source_mutated=False,new_fights=0,new_credits=0)
