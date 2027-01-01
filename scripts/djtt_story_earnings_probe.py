#!/usr/bin/env python3
"""Compare original 15a528 and all callees with guarded typed cash credit."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import struct

from djtt_animation import private_output
from djtt_move_probe import PSPMoveOracle,CODE_BASE,GLOBAL_BASE,INPUT,STACK,STOP
from djtt_story_earnings import EarningsRow,credit_earnings
from djtt_story_rewards import write

PROFILE,CONTEXT,LEDGER,FRONTEND=INPUT,INPUT+0x3000,INPUT+0x5000,INPUT+0xb000


class EarningsOracle(PSPMoveOracle):
    def __init__(self,elf):
        super().__init__(elf)
        from unicorn import UC_PROT_NONE,UC_PROT_READ,UC_PROT_WRITE,UC_PROT_EXEC
        self.cpu.hook_del(self.input_read_hook);self.cpu.hook_del(self.memory_write_hook)
        for at,end,_ in self.cpu.mem_regions():
            self.cpu.mem_protect(at,end-at+1,UC_PROT_READ|(UC_PROT_EXEC if at in (CODE_BASE,STOP) else 0))
        self.cpu.mem_protect(INPUT,0x200000,UC_PROT_NONE)
        for at,size in ((PROFILE,8192),(CONTEXT,4096),(LEDGER,0x5000),(FRONTEND,4096)):
            self.cpu.mem_protect(at,size,UC_PROT_READ|(UC_PROT_WRITE if at==PROFILE else 0))
        self.cpu.mem_protect(0x4000000,0x10000,UC_PROT_NONE)
        self.cpu.mem_protect(STACK-0x1000,0x1000,UC_PROT_READ|UC_PROT_WRITE)
        self.put(GLOBAL_BASE+0xe00,PROFILE);self.put(CODE_BASE+0x2d3000,CONTEXT)
        self.put(CODE_BASE+0x2d0358,FRONTEND)
        self.blocks=set()

    def _block(self,cpu,address,size,user):
        rva=address-CODE_BASE
        if not any(a<=rva and rva+size<=b for a,b in
            ((0x15a528,0x15a660),(0x2e8e8,0x2e91c),(0xb967c,0xb9698))):
            raise AssertionError(f'outside earnings closure: {rva:#x}+{size}')
        self.blocks.add(rva)

    def check(self,profile,mode,rows,selected_slot=0):
        amount,expected=credit_earnings(profile,mode,rows,selected_slot)
        context,ledger,front=bytearray(b'\xa5'*4096),bytearray(b'\x5a'*0x5000),bytearray(b'\xa5'*4096)
        write(context,0,mode);write(context,0x98,LEDGER);write(front,0x20,selected_slot)
        for i,row in enumerate(rows):
            for at,value in ((0,row.identity),(8,row.base_amount),(12,row.score)):
                write(ledger,i*0x11d0+at,value)
        guards=((CONTEXT,bytes(context)),(LEDGER,bytes(ledger)),(FRONTEND,bytes(front)))
        self.cpu.mem_write(PROFILE,profile)
        for at,data in guards:self.cpu.mem_write(at,data)
        self.cpu.mem_write(STACK-0x1000,b'\x5a'*0x1000)
        self.call(0x15a528,[])
        if bytes(self.cpu.mem_read(PROFILE,8192))!=expected:raise AssertionError('cash/profile differs')
        for at,data in guards:
            if bytes(self.cpu.mem_read(at,len(data)))!=data:raise AssertionError('earnings input changed')
        if bytes(self.cpu.mem_read(STACK-0x1000,64))!=b'\x5a'*64:raise AssertionError('stack canary changed')
        return dict(amount=amount,profile_sha256=hashlib.sha256(expected).hexdigest())


def run(args):
    out=private_output(args.work);out.mkdir(parents=True,exist_ok=False)
    oracle=EarningsOracle(args.elf);samples=[];rng=random.Random(20261115)
    values=(0,1,67,68,69,99,100,101,12300,99999999,0x7fffffff,0x80000000,0xffffffff)
    for mode in (0,1,2,3,4,0xffffffff):
        for slot in range(4):
            for score in values:
                for identity in (0,67,68,0xffffffff):
                    for base in (0,500,0xffffffff):
                        p=bytearray(rng.randbytes(8192));write(p,0x18,rng.choice(values))
                        rows=tuple(EarningsRow(identity,(base+i)&0xffffffff,(score+i)&0xffffffff) for i in range(4))
                        samples.append((bytes(p),mode,rows,slot))
    rows=[oracle.check(*sample) for sample in samples]
    for i in reversed(range(len(samples))):
        if oracle.check(*samples[i])!=rows[i]:raise AssertionError('reverse earnings differs')
    report=dict(cases=len(rows),original_calls=len(rows)*2,
        digest=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest(),
        limits=['Original complete cash-credit closure; controlled ledger and profile inputs.',
                'No host combat-score generation, live UI lifecycle or automatic native result projection.'])
    for name,value in (('result',report),('samples',rows),('blocks',sorted(oracle.blocks))):
        (out/(name+'.json')).write_text(json.dumps(value,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--elf',type=Path,required=True);parser.add_argument('--work',type=Path,required=True)
    print(json.dumps(run(parser.parse_args()),indent=2))
