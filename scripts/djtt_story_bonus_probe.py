#!/usr/bin/env python3
"""Qualify the complete original bonus selector and display sorter privately."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import struct

from djtt_animation import private_output
from djtt_move_probe import PSPMoveOracle,CODE_BASE,INPUT,STACK,STOP
from djtt_story_bonuses import summary_bonuses
from djtt_story_rewards import write

CONTEXT,LEDGER,NAMES=INPUT,INPUT+0x2000,INPUT+0x6000


class BonusOracle(PSPMoveOracle):
    def __init__(self,elf):
        super().__init__(elf)
        from unicorn import UC_PROT_NONE,UC_PROT_READ,UC_PROT_WRITE,UC_PROT_EXEC
        self.cpu.hook_del(self.input_read_hook);self.cpu.hook_del(self.memory_write_hook)
        for at,end,_ in self.cpu.mem_regions():
            self.cpu.mem_protect(at,end-at+1,UC_PROT_READ|(UC_PROT_EXEC if at in (CODE_BASE,STOP) else 0))
        self.cpu.mem_protect(INPUT,0x200000,UC_PROT_NONE)
        for at,size,writable in ((CONTEXT,4096,False),(LEDGER,0x3000,True),(NAMES,4096,False)):
            self.cpu.mem_protect(at,size,UC_PROT_READ|(UC_PROT_WRITE if writable else 0))
        self.cpu.mem_protect(0x4000000,0x10000,UC_PROT_NONE)
        self.cpu.mem_protect(STACK-0x2000,0x2000,UC_PROT_READ|UC_PROT_WRITE)
        self.put(CODE_BASE+0x2d3000,CONTEXT)
        for i in range(40):
            self.put(CODE_BASE+0x2d3004+i*4,NAMES+i*32)
            self.cpu.mem_write(NAMES+i*32,f'bonus{i:02d}'.encode()+b'\0')
        self.blocks=set()

    def _block(self,cpu,address,size,user):
        rva=address-CODE_BASE
        if not any(a<=rva and rva+size<=b for a,b in (
            (0x15a85c,0x15ad24),(0x15b35c,0x15d3e8),(0x16079c,0x160c40),
            (0x299f34,0x299f74),(0x29a008,0x29a03c),(0x29a188,0x29a200))):
            raise AssertionError(f'outside bonus closure: {rva:#x}+{size}')
        self.blocks.add(rva)

    def check(self,summary,winner,slot):
        bonuses=summary_bonuses(summary,winner,slot)
        ctx=bytearray(4096);ctx[0x14:0x6e]=summary;write(ctx,0x10,winner);write(ctx,0x98,LEDGER)
        before=bytes(b'\xa5'*0x3000);expected=bytearray(before);base=slot*0x11d0
        expected[base+0x1d:base+0x5bd]=bytes(0x5a0)
        expected[base+0x5c0:base+0x674]=bytes(0xb4)
        for i,(label,points) in enumerate(bonuses):
            value=f'bonus{label:02d}'.encode()+b'\0'
            expected[base+0x1d+i*32:base+0x1d+i*32+len(value)]=value
            write(expected,base+0x5c0+i*4,points)
        write(expected,base+0x11b4,len(bonuses))
        self.cpu.mem_write(CONTEXT,bytes(ctx));self.cpu.mem_write(LEDGER,before)
        self.cpu.mem_write(STACK-0x2000,b'\x5a'*0x2000)
        self.call(0x15a85c,[slot]);self.call(0x15abb4,[slot])
        actual=bytes(self.cpu.mem_read(LEDGER,len(before)))
        if actual!=expected:
            diffs=[hex(i) for i,(a,b) in enumerate(zip(actual,expected)) if a!=b]
            raise AssertionError(('bonus ledger differs',diffs[:20],bonuses))
        if bytes(self.cpu.mem_read(CONTEXT,4096))!=ctx:raise AssertionError('context changed')
        if bytes(self.cpu.mem_read(STACK-0x2000,64))!=b'\x5a'*64:raise AssertionError('stack guard changed')
        return hashlib.sha256(actual).hexdigest()


def run(args):
    out=private_output(args.work);out.mkdir(parents=True,exist_ok=False)
    oracle=BonusOracle(args.elf);cases=[];rng=random.Random(20261116)
    def add(b):
        for winner in (0,1):
            for slot in (0,1):cases.append((bytes(b),winner,slot))
    add(bytes(90))
    for offset in range(0,90,2):
        for value in (0,1,2,3,4,5,6,20,21,30,31,39,40,49,50,59,60,61,69,70,79,80,89,90,99,100,180,181,32767):
            b=bytearray(90);write(b,offset,value,'H');add(b)
    for _ in range(128):
        b=bytearray(struct.pack('<45h',*(rng.choice((0,1,2,3,5,20,60,100,200)) for _ in range(45))))
        write(b,0x3c,rng.randrange(-100,101),'h');add(b)
    for value in (-32768,-100,-90,-89,-70,-69,-1):
        b=bytearray(90);write(b,0x3c,value,'h');add(b)
    digests=[]
    for index,case in enumerate(cases):
        try:digests.append(oracle.check(*case))
        except Exception:
            (out/'failure.json').write_text(json.dumps(dict(index=index,summary=case[0].hex(),winner=case[1],slot=case[2]))+'\n')
            raise
    for i in reversed(range(len(cases))):
        if oracle.check(*cases[i])!=digests[i]:raise AssertionError('reverse repeat differs')
    report=dict(cases=len(cases),original_calls=4*len(cases),
        digest=hashlib.sha256(''.join(digests).encode()).hexdigest(),
        limits=['Nonnegative summary counters except signed performance delta; two participants.',
                'Unique bounded placeholder labels; original selectors, sorter and string callees run.',
                'No native counter/result-class mapping or whole combat-score equivalence.'])
    (out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    (out/'blocks.json').write_text(json.dumps(sorted(oracle.blocks))+'\n')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--elf',required=True,type=Path);p.add_argument('--work',required=True,type=Path)
    print(json.dumps(run(p.parse_args()),indent=2))
