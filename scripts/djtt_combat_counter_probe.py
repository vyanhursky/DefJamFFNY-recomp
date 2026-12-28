#!/usr/bin/env python3
"""Compare complete PSP and Xbox counter writers against independent models.

Private original-code execution only. Equal event IDs are not declared equal
semantics. Requires the audited executables and a new private output directory.
"""
import argparse
import hashlib
import json
from pathlib import Path
import random
import struct

from djtt_animation import private_output
from djtt_combat_counters import psp_event,xbox_event
from djtt_move_probe import PSPMoveOracle,CODE_BASE,GLOBAL_BASE,INPUT,STACK,STOP
from djtt_story_rewards import write
from djtt_xbox_oracle import XboxOracle


class PSPCounterOracle(PSPMoveOracle):
    def __init__(self,path):
        super().__init__(path)
        from unicorn import UC_PROT_READ,UC_PROT_WRITE,UC_PROT_EXEC,UC_PROT_NONE
        self.cpu.hook_del(self.input_read_hook);self.cpu.hook_del(self.memory_write_hook)
        for at,end,_ in self.cpu.mem_regions():
            self.cpu.mem_protect(at,end-at+1,UC_PROT_READ|(UC_PROT_EXEC if at in (CODE_BASE,STOP) else 0))
        self.cpu.mem_protect(INPUT,0x200000,UC_PROT_NONE)
        for at,size in ((INPUT,0x3000),(GLOBAL_BASE+0x1b000,4096),
                        (STACK-0x2000,0x2000)):
            self.cpu.mem_protect(at,size,UC_PROT_READ|UC_PROT_WRITE)
        self.blocks=set()
        self.history_allowed=False

    def _block(self,cpu,address,size,user):
        rva=address-CODE_BASE
        if not (0x233cb8<=rva and rva+size<=0x234138) and not (
                self.history_allowed and 0x2363b4<=rva and rva+size<=0x236600):
            raise AssertionError('PSP counter execution escaped original function')
        self.blocks.add(address-CODE_BASE)

    def check(self,actors,counters,slot,event,clock):
        expected_actors,expected=psp_event(actors,counters,slot,event,clock)
        page=bytearray(b'\xa5'*4096);page[0xf20:0xfd4]=counters
        after=bytearray(page);after[0xf20:0xfd4]=expected
        actor_page=bytearray(b'\x9a'*0x3000)
        actor_page[:0x15f0]=actors[0];actor_page[0x15f0:2*0x15f0]=actors[1]
        actor_after=bytearray(actor_page)
        actor_after[:0x15f0]=expected_actors[0];actor_after[0x15f0:2*0x15f0]=expected_actors[1]
        self.cpu.mem_write(INPUT,bytes(actor_page))
        self.cpu.mem_write(GLOBAL_BASE+0x1b000,bytes(page))
        self.cpu.mem_write(GLOBAL_BASE+0x480a0,struct.pack('<2I',*clock))
        self.cpu.mem_write(STACK-0x2000,b'\x5a'*0x2000)
        self.call(0x233cb8,[INPUT+slot*0x15f0,event])
        actual=bytes(self.cpu.mem_read(GLOBAL_BASE+0x1b000,4096))
        actual_actors=bytes(self.cpu.mem_read(INPUT,0x3000))
        if actual!=after or actual_actors!=actor_after:
            raise AssertionError(('PSP full counter/actor pages differ',slot,event,
                [(hex(i),x,y) for i,(x,y) in enumerate(zip(actual,after)) if x!=y][:12],
                'category-bytes',actors[slot][0x15d6:0x15db].hex(),
                actual_actors[slot*0x15f0+0x15d6:slot*0x15f0+0x15db].hex(),
                'move',struct.unpack_from('<i',actors[slot],0x1380)[0]))
        if bytes(self.cpu.mem_read(STACK-0x2000,64))!=b'\x5a'*64:raise AssertionError('PSP stack canary changed')
        return hashlib.sha256(actual+actual_actors).hexdigest()


class XboxCounterOracle(XboxOracle):
    def __init__(self,path):
        super().__init__(path)
        from unicorn import UC_PROT_READ,UC_PROT_WRITE,UC_PROT_EXEC,UC_HOOK_BLOCK
        from unicorn.x86_const import UC_X86_REG_FPCW
        for at,end,_ in self.cpu.mem_regions():self.cpu.mem_protect(at,end-at+1,UC_PROT_READ|UC_PROT_EXEC)
        for at,size in ((0x1000000,0x2000),(0x3be000,4096),(self.sp-0x2000,0x3000)):
            self.cpu.mem_protect(at,size,UC_PROT_READ|UC_PROT_WRITE)
        self.cpu.reg_write(UC_X86_REG_FPCW,0x37f)
        self.blocks=set()
        self.history_allowed=False
        def block(cpu,at,size,user):
            ranges=((0x1a6870,0x1a698a),(0x200bcc,0x200c41))
            if self.history_allowed:ranges+=((0x1bcae0,0x1bcdcd),)
            if not any(a<=at and at+size<=b for a,b in ranges):
                raise AssertionError(('native counter escaped closure',hex(at),size))
            self.blocks.add(at)
        self.cpu.hook_add(UC_HOOK_BLOCK,block)

    def check(self,actor,counters,slot,event,world):
        expected=xbox_event(actor,counters,slot,event,world)
        page=bytearray(b'\xa5'*4096);page[0x160:0x620]=counters
        after=bytearray(page);after[0x160:0x620]=expected
        actor_page=actor+b'\x9a'*(0x2000-len(actor))
        self.cpu.mem_write(0x1000000,actor_page)
        self.cpu.mem_write(0x3be000,bytes(page));self.cpu.mem_write(0x3494e8,struct.pack('<f',world))
        self.cpu.mem_write(self.sp-0x2000,b'\x5a'*0x2000)
        self.words(self.sp,self.stop,0x1000000,event);self.cpu.reg_write(self.esp,self.sp)
        self.cpu.emu_start(0x1a6870,self.stop,count=10000)
        if self.cpu.reg_read(self.eip)!=self.stop or self.cpu.reg_read(self.esp)!=self.sp+4:
            raise AssertionError('native counter did not restore caller stack')
        actual=bytes(self.cpu.mem_read(0x3be000,4096))
        if actual!=after or bytes(self.cpu.mem_read(0x1000000,0x2000))!=actor_page:
            raise AssertionError(('native full counter/actor pages differ',slot,event,
                [(hex(i),x,y) for i,(x,y) in enumerate(zip(actual,after)) if x!=y][:12]))
        if bytes(self.cpu.mem_read(self.sp-0x2000,64))!=b'\x5a'*64:raise AssertionError('native stack canary changed')
        return hashlib.sha256(actual+actor_page).hexdigest()


def run(args):
    out=private_output(args.work);out.mkdir(parents=True,exist_ok=False)
    rng=random.Random(20261117);psp=PSPCounterOracle(args.elf);xbox=XboxCounterOracle(args.host)
    psp_cases=[];xbox_cases=[]
    for slot in range(2):
        for event in range(45):
            for value in (0,1,29999,30000,32767,-1,-32768):
                actors=[bytearray(rng.randbytes(0x15f0)) for _ in range(2)]
                for i,a in enumerate(actors):
                    write(a,0x18,i);write(a,0xd18,rng.randrange(1,6));write(a,0xcb4,rng.randrange(5))
                    write(a,0x1380,rng.choice((-1,0,1,20,21,34,35,37,38,41,42,45,46,49,50,122)))
                    for at,v in ((0xb9c,55.5),(0xba0,176),(0xba8,0.69),(0x1064,-58.75)):write(a,at,v,'f')
                counters=bytearray(rng.randbytes(180));write(counters,slot*90+2*event,value,'H')
                if value==0:counters=bytearray(180)
                psp_cases.append((tuple(map(bytes,actors)),bytes(counters),slot,event,(4,4)))
    for slot in range(4):
        for event in range(76):
            for value in (0,1,99999999,100000000,0x7fffffff,0xffffffff,0x80000000):
                actor=bytearray(rng.randbytes(0x12e8));write(actor,0x28,slot)
                for at,v in ((0x350,55.5),(0x354,176),(0x360,150),(0x35c,0.69),(0x848,1281),(0x850,255.5)):
                    write(actor,at,v,'f')
                counters=bytearray(rng.randbytes(1216));write(counters,slot*304+event*4,value)
                if value==0:counters=bytearray(1216)
                xbox_cases.append((bytes(actor),bytes(counters),slot,event,100.125))
    reports={}
    for game,oracle,cases in (('psp',psp,psp_cases),('xbox',xbox,xbox_cases)):
        hashes=[]
        for i,case in enumerate(cases):
            try:hashes.append(oracle.check(*case))
            except Exception:
                (out/'failure.json').write_text(json.dumps(dict(game=game,index=i,slot=case[2],event=case[3]))+'\n');raise
        for i in reversed(range(len(cases))):
            if oracle.check(*cases[i])!=hashes[i]:raise AssertionError('reverse repeat differs')
        reports[game]=dict(cases=len(cases),original_calls=2*len(cases),
            digest=hashlib.sha256(''.join(hashes).encode()).hexdigest(),blocks=sorted(oracle.blocks))
    reports['limits']=['Complete storage writers on retained bounded inputs, not caller semantic equivalence.',
        'Finite health/timer inputs with positive capacities; invalid dynamic indices excluded.',
        'Native clock/performance fields must not be inferred from matching integer event IDs.']
    (out/'result.json').write_text(json.dumps(reports,indent=2)+'\n')
    return {k:({x:y for x,y in v.items() if x!='blocks'} if isinstance(v,dict) else v) for k,v in reports.items()}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','host','work'):p.add_argument('--'+name,required=True,type=Path)
    print(json.dumps(run(p.parse_args()),indent=2))
