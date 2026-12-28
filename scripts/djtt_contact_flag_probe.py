#!/usr/bin/env python3
"""Original native/PSP physical predicates and blocked-counter financial tail.

Only original instructions execute. Equal supplied angles qualify the direction
classifier, not whole cross-game geometry. Native dispatch is checked before
the indirect call; it proves the earlier native72/counter label was incorrect.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from djtt_animation import private_output
from djtt_contact_flags import direction_flags,donor_direction,counter_return
from djtt_combat_counter_probe import PSPCounterOracle
from djtt_move_probe import INPUT,GLOBAL_BASE,STACK,CODE_BASE
from djtt_story_rewards import read,write
from djtt_xbox_oracle import XboxOracle


def digest(data):return hashlib.sha256(data).hexdigest()


class NativeContactOracle(XboxOracle):
    def __init__(self,host):
        super().__init__(host)
        from unicorn import UC_HOOK_MEM_WRITE,UC_HOOK_CODE
        self.writable=[];self.boundary=None;self.hit=False
        self.cpu.hook_add(UC_HOOK_MEM_WRITE,self._write)
        self.cpu.hook_add(UC_HOOK_CODE,self._stop)

    def _write(self,cpu,access,address,size,value,user):
        if not any(lo<=address and address+size<=hi for lo,hi in self.writable):
            raise ValueError(f'native contact write outside controls: {address:x}')

    def _stop(self,cpu,address,size,user):
        if address==self.boundary:self.hit=True;cpu.emu_stop()

    def execute(self,start,stop):
        from unicorn.x86_const import UC_X86_REG_FPTAG
        self.boundary=stop;self.hit=False
        self.cpu.reg_write(UC_X86_REG_FPTAG,0xffff)
        self.cpu.emu_start(start,0x10004,count=100000)
        if not self.hit:raise ValueError('native contact boundary not reached')

    def dispatch(self,state):
        from unicorn.x86_const import UC_X86_REG_ECX
        actor=bytearray(0x12e8);write(actor,0x30,state)
        for off,v in ((0x350,176.),(0x354,176.),(0x360,176.)):write(actor,off,v,'f')
        self.cpu.mem_write(0x1000000,bytes(actor));self.words(self.sp,self.stop,0x1000000)
        self.cpu.reg_write(self.esp,self.sp)
        self.writable=[(self.sp-0x2000,self.sp+12),(0x1000000,0x10012e8)]
        self.execute(0x1b54d0,0x1b5a36)
        sp=self.cpu.reg_read(self.esp);index=self.cpu.reg_read(UC_X86_REG_ECX)
        if index!=state:raise ValueError('native dispatch index differs')
        return read(bytes(self.cpu.mem_read(sp+state*4+8,4)),0,'I')

    def angle(self,angle):
        from unicorn.x86_const import UC_X86_REG_ESI
        a=bytearray(0x12e8);write(a,0xd4,angle,'f')
        # Two completed-bearing-call arguments remain until1C5F05's add esp,8.
        self.cpu.mem_write(0x1000000,bytes(a));self.words(self.sp,0,0,0x12345678,self.stop)
        self.cpu.reg_write(self.esp,self.sp);self.cpu.reg_write(UC_X86_REG_ESI,0x1000000)
        self.writable=[(self.sp-0x2000,self.sp+20),(0x1000000,0x10012e8)]
        self.execute(0x1c5ef9,self.stop)
        after=bytes(self.cpu.mem_read(0x1000000,len(a)))
        expected=bytearray(a);native,_=direction_flags(angle)
        write(expected,0x918,native,'H');write(expected,0x924,2 if native&8 else 0,'H')
        if after!=expected or self.cpu.reg_read(self.esp)!=self.sp+16:
            raise ValueError(('complete native direction classifier differs',angle,after[0x918:0x91a].hex()))
        return digest(after)

    def observed(self,before,after):
        """Replay the full original direction helper on the captured native poses."""
        a=before.actor;target=bytearray(before.other_actor)
        if not a or not target:raise ValueError('paired physical context required')
        write(target,0x918,0,'H') # Original1C6D42 precedes the direction helper.
        source=a+b'\xa5'*(0x2000-len(a));other=bytes(target)+b'\x96'*(0x2000-len(target))
        self.cpu.mem_write(0x1000000,source);self.cpu.mem_write(0x1002000,other)
        self.words(self.sp,self.stop,0x1000000,0x1002000,1);self.cpu.reg_write(self.esp,self.sp)
        self.writable=[(self.sp-0x2000,self.sp+20),(0x1002000,0x1002000+len(target))]
        self.execute(0x1c5e90,self.stop)
        actual=bytes(self.cpu.mem_read(0x1002000,0x2000))
        native=read(actual,0x918,'H');donor=donor_direction(native)
        expected=bytearray(other)
        expected[0x474:0x478]=after.other_actor[0x474:0x478]
        write(expected,0x918,native,'H')
        write(expected,0x924,(read(target,0x924,'H')&~2)|(2 if native&8 else 0),'H')
        if (actual!=expected or bytes(self.cpu.mem_read(0x1000000,0x2000))!=source or
                native&0xf8!=read(after.other_actor,0x918,'H')&0xf8 or self.cpu.reg_read(self.esp)!=self.sp+4):
            raise ValueError('original native direction differs from captured contact')
        return dict(native=native,donor=donor,proof=digest(actual+source))


class DonorContactOracle(PSPCounterOracle):
    def __init__(self,elf):
        super().__init__(elf)
        from unicorn import UC_HOOK_CODE
        self.boundary=None;self.hit=False
        self.cpu.hook_add(UC_HOOK_CODE,self._stop)

    def _stop(self,cpu,address,size,user):
        if address==self.boundary:self.hit=True;cpu.emu_stop()

    def _block(self,cpu,address,size,user):
        # Blocks may include instructions after an exact stop; the code hook
        # stops before those execute, and execute() requires that boundary hit.
        ranges=((0x22eed8,0x22f068),(0x222c80,0x222d08),(0x21fe10,0x21fe78),
                (0x21de54,0x21dec8),(0x251b10,0x251b68))
        at=address-CODE_BASE
        if any(lo<=at and at+size<=hi for lo,hi in ranges):return
        super()._block(cpu,address,size,user)

    def execute(self,start,stop):
        self.boundary=CODE_BASE+stop;self.hit=False
        self.cpu.emu_start(CODE_BASE+start,0x5000000,count=20000)
        if not self.hit:raise ValueError('donor contact boundary not reached')

    def banks(self,actors,counters):
        page=b''.join(actors)+b'\x9a'*(0x3000-2*0x15f0)
        count=bytearray(b'\xa5'*4096);count[0xf20:0xfd4]=counters
        self.cpu.mem_write(INPUT,page);self.cpu.mem_write(GLOBAL_BASE+0x1b000,bytes(count))
        self.cpu.mem_write(STACK-0x2000,b'\x5a'*64)
        return page,bytes(count)

    def dispatch(self,state):
        return read(bytes(self.cpu.mem_read(CODE_BASE+0x2dc988+4*state,4)),0,'I')-CODE_BASE

    def check_banks(self,actors,counters,page,count):
        expected=b''.join(actors)+page[2*0x15f0:]
        counts=bytearray(count);counts[0xf20:0xfd4]=counters
        actual=bytes(self.cpu.mem_read(INPUT,0x3000));raw=bytes(self.cpu.mem_read(GLOBAL_BASE+0x1b000,4096))
        if (actual!=expected or raw!=counts or bytes(self.cpu.mem_read(STACK-0x2000,64))!=b'\x5a'*64):
            raise ValueError('complete donor physical-return banks or stack guard differ')
        return digest(actual+raw)

    def angle(self,angle):
        a=bytearray(0x15f0);write(a,0x10c8,0xffff,'H')
        page,count=self.banks((bytes(a),bytes(0x15f0)),bytes(180));r=self.reg
        sp=STACK-0x100;self.cpu.mem_write(sp+0x14,struct.pack('<I',INPUT))
        self.cpu.reg_write(r.UC_MIPS_REG_SP,sp)
        self.cpu.reg_write(r.UC_MIPS_REG_S0,INPUT)
        self.cpu.reg_write(r.UC_MIPS_REG_F12,read(struct.pack('<f',angle),0,'I'))
        self.execute(0x22eed8,0x22f058)
        if self.cpu.reg_read(r.UC_MIPS_REG_SP)!=sp:raise ValueError('donor direction stack differs')
        _,donor=direction_flags(angle);write(a,0x10bc,donor,'H')
        write(a,0x10c8,(0xffff&~2)|(2 if donor&1 else 0),'H')
        return self.check_banks((bytes(a),bytes(0x15f0)),bytes(180),page,count)

    def rear_counter14(self,actors,counters,donor_flags):
        """Front bit is false; the other two target predicates are irrelevant."""
        if donor_flags&1:raise ValueError('front-hit financial context is not qualified')
        a=list(map(bytearray,actors));target=INPUT+0x15f0
        write(a[1],0x10bc,donor_flags,'H')
        write(a[1],0x10b8,0xffffffff);write(a[1],0x10c2,0xffff,'H')
        original=tuple(map(bytes,a));page,count=self.banks(original,counters);r=self.reg
        sp=STACK-0x100;self.cpu.mem_write(sp+0x20,struct.pack('<II',INPUT,target))
        self.cpu.reg_write(r.UC_MIPS_REG_SP,sp);self.cpu.reg_write(r.UC_MIPS_REG_S0,target)
        self.execute(0x222c80,0x222cd0)
        if self.cpu.reg_read(r.UC_MIPS_REG_SP)!=sp:raise ValueError('donor predicate stack differs')
        return self.check_banks(original,counters,page,count)

    def blocked_counter(self,actors,counters,flags):
        a=list(map(bytearray,actors));write(a[0],0xc64,flags,'H')
        expected=counter_return(a[0],flags);page,count=self.banks(tuple(map(bytes,a)),counters);r=self.reg
        sp=STACK-0x100;self.cpu.mem_write(sp+0x10,struct.pack('<I',INPUT))
        self.cpu.reg_write(r.UC_MIPS_REG_SP,sp);self.cpu.reg_write(r.UC_MIPS_REG_S0,INPUT)
        self.execute(0x21fe10,0x21fe58)
        if self.cpu.reg_read(r.UC_MIPS_REG_SP)!=sp:raise ValueError('donor counter-return stack differs')
        return self.check_banks((expected,bytes(a[1])),counters,page,count)


def run(args):
    out=private_output(args.work);out.mkdir(parents=True,exist_ok=False)
    native=NativeContactOracle(args.host);donor=DonorContactOracle(args.elf)
    dispatch={state:native.dispatch(state) for state in range(69,75)}
    if dispatch!={69:0x1c85d0,70:0x1c8840,71:0x1c8a00,72:0x1c8c00,73:0x1c8d80,74:0x1c8ec0}:
        raise ValueError('native actual dispatch table differs')
    psp_dispatch={state:donor.dispatch(state) for state in range(73,79)}
    if psp_dispatch!={73:0x21df64,74:0x21ed6c,75:0x21f160,76:0x21f990,77:0x21fcd4,78:0x21fee8}:
        raise ValueError('donor actual dispatch table differs')
    angles={-180.+n*.5 for n in range(721)}
    for value in (45.,90.,135.):
        bits=read(struct.pack('<f',value),0,'I')
        for word in (bits-1,bits,bits+1):
            sample=struct.unpack('<f',struct.pack('<I',word))[0]
            angles.update((sample,-sample))
    angles=sorted(angles)
    rows=[]
    for angle in angles:rows.append((native.angle(angle),donor.angle(angle)))
    for angle,expected in zip(reversed(angles),reversed(rows)):
        if (native.angle(angle),donor.angle(angle))!=expected:raise ValueError('direction repeat differs')
    result=dict(dispatch={str(k):hex(v) for k,v in dispatch.items()},
        donor_dispatch={str(k):hex(v) for k,v in psp_dispatch.items()},angle_cases=len(angles),
        original_classifier_runs=len(rows)*4,proofs_sha256=digest(json.dumps(rows).encode()),
        limits=['Original direction classifiers with the same authored wrapped angle, not whole geometry equivalence.',
                'Native actual stack-built dispatch is read before calling a handler; native72 is dash,73 counter.',
                'Native91E state-change bit is not PSP10BC front-direction bit.'])
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','host','work'):p.add_argument('--'+name,type=Path,required=True)
    print(json.dumps(run(p.parse_args()),indent=2))
