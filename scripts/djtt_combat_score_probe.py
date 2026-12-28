#!/usr/bin/env python3
"""Qualify complete original donor move awards and reached repetition/adder."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import struct
from collections import Counter
from djtt_animation import private_output
from djtt_move_probe import PSPMoveOracle,CODE_BASE,INPUT,STACK,STOP
from djtt_combat_score import award_move,native_ordinary_award
from djtt_story_rewards import write,read
from djtt_xbox_oracle import XboxOracle
from djtt_move_metadata import tables,decode_waza
from djtt_move_probe import DATA_SHA


class MoveScoreOracle(PSPMoveOracle):
    def __init__(self,elf):
        super().__init__(elf)
        from unicorn import UC_PROT_NONE,UC_PROT_READ,UC_PROT_WRITE,UC_PROT_EXEC
        self.cpu.hook_del(self.input_read_hook);self.cpu.hook_del(self.memory_write_hook)
        for at,end,_ in self.cpu.mem_regions():
            self.cpu.mem_protect(at,end-at+1,UC_PROT_READ|(UC_PROT_EXEC if at in (CODE_BASE,STOP) else 0))
        self.cpu.mem_protect(INPUT,0x200000,UC_PROT_NONE)
        self.cpu.mem_protect(INPUT,0x2000,UC_PROT_READ|UC_PROT_WRITE)
        self.cpu.mem_protect(INPUT+0x2000,0x3000,UC_PROT_READ)
        self.cpu.mem_protect(0x4000000,0x10000,UC_PROT_NONE)
        self.cpu.mem_protect(STACK-0x2000,0x2000,UC_PROT_READ|UC_PROT_WRITE)
        self.percentages=struct.unpack('<5f',self.cpu.mem_read(CODE_BASE+0x2dc32c,20))
        self.blocks=set()

    def _block(self,cpu,address,size,user):
        at=address-CODE_BASE
        if not 0x235fe4<=at or at+size>0x236360:raise AssertionError('move award escaped original closure')
        self.blocks.add(at)

    def check(self,actor,opponent,descriptor):
        amount,expected=award_move(actor,opponent,descriptor,self.percentages,CODE_BASE+0x2c6250)
        inputs=((INPUT,actor+b'\xa5'*(0x2000-len(actor))),
                (INPUT+0x2000,opponent+b'\x96'*(0x2000-len(opponent))),
                (INPUT+0x4000,descriptor+b'\x9a'*(4096-len(descriptor))))
        for at,data in inputs:self.cpu.mem_write(at,data)
        self.cpu.mem_write(STACK-0x2000,b'\x5a'*0x2000)
        self.call(0x235fe4,[INPUT,INPUT+0x2000,INPUT+0x4000])
        returned=self.cpu.reg_read(self.reg.UC_MIPS_REG_V0)
        actual=bytes(self.cpu.mem_read(INPUT,0x2000))
        if returned!=amount or actual!=expected+inputs[0][1][len(actor):]:
            raise AssertionError(('original move award differs',returned,amount,
                [hex(i) for i,(a,b) in enumerate(zip(actual,expected)) if a!=b][:15]))
        for at,data in inputs[1:]:
            if bytes(self.cpu.mem_read(at,len(data)))!=data:raise AssertionError('move award modified protected input')
        if bytes(self.cpu.mem_read(STACK-0x2000,64))!=b'\x5a'*64:raise AssertionError('move award stack guard changed')
        return hashlib.sha256(actual+struct.pack('<I',amount)).hexdigest()


class NativeMoveScoreOracle(XboxOracle):
    def __init__(self,host):
        super().__init__(host)
        from unicorn import UC_PROT_READ,UC_PROT_WRITE,UC_PROT_EXEC,UC_HOOK_BLOCK
        from unicorn.x86_const import UC_X86_REG_FPCW
        for at,end,_ in self.cpu.mem_regions():self.cpu.mem_protect(at,end-at+1,UC_PROT_READ|UC_PROT_EXEC)
        self.cpu.mem_protect(0x1000000,0x2000,UC_PROT_READ|UC_PROT_WRITE)
        self.cpu.mem_protect(self.sp-0x2000,0x3000,UC_PROT_READ|UC_PROT_WRITE)
        self.cpu.reg_write(UC_X86_REG_FPCW,0x37f)
        self.cpu.mem_write(0x3b9084,struct.pack('<I',5))
        self.percentages=struct.unpack('<5f',self.cpu.mem_read(0x2f03b0,20))
        self.scale=struct.unpack('<f',self.cpu.mem_read(0x292378,4))[0]
        self.blocks=set()
        def block(cpu,at,size,user):
            if not any(a<=at and at+size<=b for a,b in ((0x1bc900,0x1bca4a),(0x1bcdd0,0x1bcef1),
                                                       (0x1a3610,0x1a362f),(0x200bcc,0x200c41))):
                raise AssertionError(('native move score escaped closure',hex(at),size))
            self.blocks.add(at)
        self.cpu.hook_add(UC_HOOK_BLOCK,block)

    def check(self,donor_actor,donor_opponent,donor_descriptor):
        from unicorn.x86_const import UC_X86_REG_EAX,UC_X86_REG_FPTAG
        a=bytearray(0x12e8);b=bytearray(a);d=bytearray(0x60)
        for source,target in ((0xd0c,0x480),(0xd10,0x484),(0x70,0x80)):
            write(a,target,read(donor_actor,source,'I'))
        a[0x47c]=donor_actor[0xd08]
        for i in range(10):
            write(a,0x49c+4*i,read(donor_actor,0xd28+4*i));write(a,0x4c4+4*i,read(donor_actor,0xd50+4*i))
        for src,target in ((0,0),(0x46,0x52),(0x4a,0x56)):
            write(d,target,read(donor_descriptor,src,'h' if src else 'i'),'H' if src else 'I')
        write(d,0xc,-1);write(d,0x48,0x10000000 if read(donor_descriptor,0x40,'I')&0x20000 else 0)
        write(a,0x932,0x200 if read(donor_actor,0x10d2,'H')&0x400 else 0,'H')
        write(b,0x932,0x200 if read(donor_opponent,0x10d2,'H')&0x400 else 0,'H')
        points=0 if read(b,0x932,'H')&0x200 else native_ordinary_award(a,0x1002000,d,self.percentages,self.scale)
        expected=bytearray(a)
        if points:
            total=(read(a,0x480,'I')+points)&0xffffffff
            signed=total if total<0x80000000 else total-0x100000000
            write(expected,0x480,min(9999999,max(0,signed)));write(expected,0x484,read(a,0x484,'I')+points)
            expected[0x47c]|=1;write(expected,0x488,0x2ca5e0)
        page=bytes(a)+b'\xa5'*(0x2000-len(a));opponent=bytes(b)+b'\x96'*(0x2000-len(b))
        descriptor=bytes(d)+b'\x9a'*(4096-len(d))
        for at,data in ((0x1000000,page),(0x1002000,opponent),(0x1004000,descriptor)):
            self.cpu.mem_write(at,data)
        self.cpu.mem_write(self.sp-0x2000,b'\x5a'*0x2000)
        self.words(self.sp,self.stop,0x1000000,0x1002000,0x1004000)
        self.cpu.reg_write(self.esp,self.sp);self.cpu.reg_write(UC_X86_REG_FPTAG,0xffff)
        self.cpu.emu_start(0x1bcdd0,self.stop,count=20000)
        actual=bytes(self.cpu.mem_read(0x1000000,0x2000))
        returned=self.cpu.reg_read(UC_X86_REG_EAX)
        if self.cpu.reg_read(self.eip)!=self.stop or self.cpu.reg_read(self.esp)!=self.sp+4 or returned!=points:
            raise AssertionError(('native award return differs',returned,points))
        if actual!=bytes(expected)+page[len(a):]:raise AssertionError('native award actor differs')
        for at,data in ((0x1002000,opponent),(0x1004000,descriptor)):
            if bytes(self.cpu.mem_read(at,len(data)))!=data:raise AssertionError('native award changed protected input')
        if bytes(self.cpu.mem_read(self.sp-0x2000,64))!=b'\x5a'*64:raise AssertionError('native award stack guard changed')
        return hashlib.sha256(actual+struct.pack('<I',points)).hexdigest(),points


def run(args):
    out=private_output(args.work);out.mkdir(parents=True,exist_ok=False)
    oracle=MoveScoreOracle(args.elf);rng=random.Random(20261116);cases=[]
    for move in (0,30,31,34,35,37,38,41,42,9999,10000,10028):
        for weight in (-32768,-1,0,1,2,3,7,33,100,32767):
            for matches in range(6):
                for match_key in (False,True):
                    a=bytearray(rng.randbytes(0x15f0));b=bytearray(rng.randbytes(0x15f0));d=bytearray(0x60)
                    write(a,0x10d2,0,'H');write(b,0x10d2,0,'H');write(a,0x70,-7)
                    write(a,0xd0c,rng.choice((0,1,9999999,0x7fffffff,0xffffffff)))
                    for i in range(10):
                        write(a,0xd28+4*i,move if i<matches and not match_key else -1)
                        write(a,0xd50+4*i,-7 if i<matches and match_key else -9)
                    write(d,0,move);write(d,0x40,0x20000);write(d,0x46,weight,'H');write(d,0x4a,-7,'H')
                    write(d,0x58,0 if matches%2 else 0x12345678)
                    cases.append((bytes(a),bytes(b),bytes(d)))
    for enabled in (0,0x20000):
        for flag_a in (0,0x400):
            for flag_b in (0,0x400):
                a=bytearray(0x15f0);b=bytearray(a);d=bytearray(0x60)
                write(a,0x10d2,flag_a,'H');write(b,0x10d2,flag_b,'H')
                write(d,0x40,enabled);write(d,0x46,100,'H');cases.append((bytes(a),bytes(b),bytes(d)))
    hashes=[]
    for index,case in enumerate(cases):
        try:hashes.append(oracle.check(*case))
        except Exception:
            (out/'failure.json').write_text(json.dumps(dict(index=index))+'\n');raise
    for i in reversed(range(len(cases))):
        if oracle.check(*cases[i])!=hashes[i]:raise AssertionError('move score reverse repeat differs')
    report=dict(cases=len(cases),original_calls=2*len(cases),
        digest=hashlib.sha256(''.join(hashes).encode()).hexdigest(),
        coefficient_sha256=hashlib.sha256(struct.pack('<5f',*oracle.percentages)).hexdigest(),
        limits=['Complete original 235FE4, repetition and adder; no substituted callees.',
                'Whole actor/output guards, protected opponent/descriptor, stack and reverse repeats checked.',
                'Caller supplies donor descriptor and translated pre-award history; no final native score ratio.'])
    if args.host:
        native=NativeMoveScoreOracle(args.host);native_hashes=[];differences=[]
        for i,case in enumerate(cases):
            result,points=native.check(*case);native_hashes.append(result)
            donor_points=award_move(*case,oracle.percentages,CODE_BASE+0x2c6250)[0]
            if points!=donor_points:differences.append(dict(case=i,native=points,donor=donor_points))
        for i in reversed(range(len(cases))):
            if native.check(*cases[i])[0]!=native_hashes[i]:raise AssertionError('native score reverse repeat differs')
        report['native_ordinary_contrast']=dict(cases=len(cases),original_calls=2*len(cases),
            digest=hashlib.sha256(''.join(native_hashes).encode()).hexdigest(),
            differing_controlled_awards=len(differences),examples=differences[:12],
            limits=['Mode 5 only, negative caption index with original lookup fallback.',
                    'Equal synthetic weights/history do not establish real move-ID or WAZA equivalence.'])
    if args.data:
        data=args.data.read_bytes()
        if hashlib.sha256(data).hexdigest()!=DATA_SHA:raise ValueError('requires audited donor move data')
        _,groups,_=tables(data);decoder=PSPMoveOracle(args.elf);weights=Counter();checks=[];records=[]
        for group,g in enumerate(groups):
            for index,(_,packed) in enumerate(g['moves']):
                actual=decoder.decode(0x213500,packed);decoded,_=decode_waza(packed,INPUT)
                if actual!=decoded:raise AssertionError('point-weight WAZA decoder differs')
                # Original 24CAC0 installs the decoded record at actor+1398,
                # within its move descriptor starting at +1380 (prefix 0x18).
                d=bytearray(0x60);d[0x18:0x5c]=decoded;write(d,0,54 if group==0 else 10000)
                weight=read(d,0x46,'h')
                if weight!=read(decoded,0x2e,'H'):raise AssertionError('packed point-weight placement differs')
                weights[weight]+=1;records.append((group,index,bytes(d)))
        def check_record(item):
            group,index,d=item;out=[]
            for count in range(6):
                a=bytearray(0x15f0);write(a,0x70,-7)
                key=read(d,0x4a,'h') if group==0 else -7
                for i in range(10):
                    write(a,0xd28+4*i,read(d,0) if i<count else -1)
                    write(a,0xd50+4*i,key if i<count else key-1)
                out.append(oracle.check(bytes(a),bytes(0x15f0),d))
            return hashlib.sha256(''.join(out).encode()).hexdigest()
        checks=[check_record(item) for item in records]
        for i in reversed(range(len(records))):
            if check_record(records[i])!=checks[i]:raise AssertionError('real-weight reverse repeat differs')
        report['packed_point_weights']=dict(records=len(records),original_decoder_calls=len(records),
            original_award_calls=len(records)*12,weight_counts=dict(sorted(weights.items())),
            digest=hashlib.sha256(''.join(checks).encode()).hexdigest(),
            limits=['WAZA+2E -> descriptor+46 -> signed weight times 100; both packed groups.',
                    'Controlled move prefix and history; not real input reachability or a native move crosswalk.'])
    (out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    (out/'blocks.json').write_text(json.dumps(sorted(oracle.blocks))+'\n')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','work'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--host',type=Path)
    p.add_argument('--data',type=Path)
    print(json.dumps(run(p.parse_args()),indent=2))
