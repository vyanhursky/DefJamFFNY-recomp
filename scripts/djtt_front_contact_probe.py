#!/usr/bin/env python3
"""Original front predicate and matched transient-flag writer controls.

Writer controls end before unrelated callees. The get-up window executes both
branches of the original condition. These are typed predicate inputs, not
whole actor or cross-game physics equivalence.
"""
import argparse
import json
from pathlib import Path
import random
import struct
from djtt_animation import private_output
from djtt_contact_flag_probe import NativeContactOracle,DonorContactOracle,digest
from djtt_front_contact import transient_predicates,front_hit
from djtt_combat_counters import psp_event
from djtt_move_probe import INPUT,STACK
from djtt_story_rewards import read,write


class NativeFlagOracle(NativeContactOracle):
    def writer(self,actor,bit,time=0.,threshold=1):
        from unicorn.x86_const import UC_X86_REG_ESI
        a=bytearray(actor);expected=bytearray(actor)
        if bit==0x80:
            write(a,0x9c,time,'f');write(a,0x2fc,threshold)
            expected=bytearray(a);expected[0xad4]|=1
        if bit!=0x80 or time<threshold:
            write(expected,0x91e,read(a,0x91e,'H')|bit,'H')
        start,stop={0x20:(0x1dc4ad,0x1dc4b4),0x40:(0x1dc625,0x1dc62c),
                    0x80:(0x1c8b89,0x1c8bb1)}[bit]
        page=bytes(a)+b'\xa5'*(0x2000-len(a));self.cpu.mem_write(0x1000000,page)
        self.cpu.mem_write(self.sp-0x2000,b'\x5a'*0x2000)
        self.cpu.reg_write(self.esp,self.sp);self.cpu.reg_write(UC_X86_REG_ESI,0x1000000)
        self.writable=[(0x1000000,0x1000000+len(a))]
        self.execute(start,stop)
        actual=bytes(self.cpu.mem_read(0x1000000,0x2000))
        if (actual!=bytes(expected)+page[len(a):] or self.cpu.reg_read(self.esp)!=self.sp or
                bytes(self.cpu.mem_read(self.sp-0x2000,0x2000))!=b'\x5a'*0x2000):
            raise ValueError('complete native phase-writer banks or stack differ')
        return read(actual,0x91e,'H'),digest(actual)


class FrontContactOracle(DonorContactOracle):
    def _block(self,cpu,address,size,user):
        from djtt_move_probe import CODE_BASE
        at=address-CODE_BASE
        if any(a<=at and at+size<=b for a,b in ((0x258b54,0x258b90),
                (0x258e44,0x258e70),(0x21f7fc,0x21f848))):return
        try:super()._block(cpu,address,size,user)
        except AssertionError as error:
            raise AssertionError(f'front predicate/writer escaped original block {at:x}+{size:x}') from error

    def writer(self,actors,counters,slot,bit,time=0.,threshold=1):
        a=list(map(bytearray,actors));at=INPUT+slot*0x15f0
        if bit==0x20:write(a[slot],0x8c,time,'f');write(a[slot],0x30c,threshold)
        original=tuple(map(bytes,a));expected=list(map(bytearray,a))
        if bit!=0x20 or time<threshold:
            write(expected[slot],0x10c2,read(a[slot],0x10c2,'H')|bit,'H')
        page,count=self.banks(original,counters);sp=STACK-0x100;r=self.reg
        self.cpu.mem_write(sp+0x10,struct.pack('<I',at));self.cpu.reg_write(r.UC_MIPS_REG_SP,sp)
        start,stop={8:(0x258b54,0x258b64),16:(0x258e44,0x258e54),
                    32:(0x21f7fc,0x21f830)}[bit]
        self.execute(start,stop)
        if self.cpu.reg_read(r.UC_MIPS_REG_SP)!=sp:raise ValueError('phase writer stack differs')
        proof=self.check_banks(tuple(map(bytes,expected)),counters,page,count)
        return read(expected[slot],0x10c2,'H'),proof

    def counter14(self,actors,counters,direction,kind,transient,slot=0):
        a=list(map(bytearray,actors));target=1-slot;sp=STACK-0x100;r=self.reg
        write(a[target],0x10bc,direction,'H');write(a[target],0x10b8,kind)
        write(a[target],0x10c2,transient,'H')
        original=tuple(map(bytes,a));page,count=self.banks(original,counters)
        self.cpu.mem_write(sp+0x20,struct.pack('<II',INPUT+slot*0x15f0,INPUT+target*0x15f0))
        self.cpu.reg_write(r.UC_MIPS_REG_SP,sp);self.cpu.reg_write(r.UC_MIPS_REG_S0,INPUT+target*0x15f0)
        self.execute(0x222c80,0x222cd0)
        expected=psp_event(original,counters,slot,14) if front_hit(direction,kind,transient) else (original,counters)
        if self.cpu.reg_read(r.UC_MIPS_REG_SP)!=sp:raise ValueError('front predicate stack differs')
        return self.check_banks(*expected,page,count)


def run(args):
    out=private_output(args.work);out.mkdir(parents=True,exist_ok=False)
    native=NativeFlagOracle(args.host);donor=FrontContactOracle(args.elf);rng=random.Random(20261117)
    cases=[]
    for slot in (0,1):
        for bit in (0x20,0x40,0x80):
            for mask in range(8):
                for time,threshold in ((-.25,0),(0.,0),(.25,0),(9.5,10),(10.,10),(10.5,10)):
                    n=bytearray(rng.randbytes(0x12e8));a=[bytearray(rng.randbytes(0x15f0)) for _ in range(2)]
                    for i,b in enumerate(a):write(b,0x18,i)
                    flags=(rng.randrange(65536)&~0xe0)|(mask<<5);write(n,0x91e,flags,'H')
                    write(a[slot],0x10c2,(rng.randrange(65536)&~0x38)|transient_predicates(flags),'H')
                    cases.append((slot,bit,time,threshold,bytes(n),tuple(map(bytes,a)),rng.randbytes(180)))
    def check(case):
        slot,bit,time,threshold,n,a,c=case
        nf,np=native.writer(n,bit,time,threshold);df,dp=donor.writer(a,c,slot,bit>>2,time,threshold)
        if transient_predicates(nf)!=df&0x38:raise ValueError('matched phase predicate differs')
        return np,dp
    rows=[check(case) for case in cases]
    for case,expected in zip(reversed(cases),reversed(rows)):
        if check(case)!=expected:raise ValueError('phase writer reverse repeat differs')
    predicates=[]
    for slot in (0,1):
        for direction in (2,5,9,17,8,16):
            for kind in (1,16,0x20,0x10000,0x10020):
                for mask in range(8):
                    actors=[bytearray(rng.randbytes(0x15f0)) for _ in range(2)]
                    for i,a in enumerate(actors):write(a,0x18,i)
                    counters=bytearray(rng.randbytes(180));write(counters,slot*90+28,29999,'H')
                    predicates.append((tuple(map(bytes,actors)),bytes(counters),direction,kind,mask<<3,slot))
    proofs=[donor.counter14(*case) for case in predicates]
    for case,expected in zip(reversed(predicates),reversed(proofs)):
        if donor.counter14(*case)!=expected:raise ValueError('front predicate reverse repeat differs')
    result=dict(writer_cases=len(cases),original_writer_prefix_runs=4*len(cases),
        writer_sha256=digest(json.dumps(rows).encode()),predicate_cases=len(predicates),
        original_predicate_runs=2*len(predicates),predicate_sha256=digest(json.dumps(proofs).encode()),
        limits=['Matched individual shared phase flags, not a raw actor copy or whole handler equivalence.',
                'Original get-up window condition uses typed native2FC/donor30C thresholds and native9C/donor8C times.',
                'Normal contact type comes from audited original callers; unrelated hit-type bits remain unmapped.'])
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','host','work'):p.add_argument('--'+name,type=Path,required=True)
    print(json.dumps(run(p.parse_args()),indent=2))
