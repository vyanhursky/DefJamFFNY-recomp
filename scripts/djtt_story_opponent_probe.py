#!/usr/bin/env python3
"""Qualify original opponent XML parsing and the bounded stage-selection loop.

The parser and RNG/history callees execute original instructions. Selection
starts after asynchronous loading/UI work and stops before resource release.
It does not emulate those lifecycle callbacks or claim a full story replay.
"""
import argparse
import hashlib
import json
from pathlib import Path
import random as host_random
import struct

from djtt_animation import private_output
from djtt_assets import inflate,pak_entries
from djtt_move_probe import PSPMoveOracle,CODE_BASE,GLOBAL_BASE,INPUT,STACK,STOP
from djtt_story_conditions import ConditionRandom
from djtt_story_opponents import opponent_tables,resolve_opponents,POOL_COUNT,POOL_BYTES

STATE,PROFILE,CONTROL,POOLS,RNG,DESCRIPTORS,XML=(INPUT+v for v in (0,0x2000,0x4000,0x5000,0x7000,0x8000,0x9000))
OPPONENT_SHA='8a8e78dbdb5459f1d2d76fd6300272b886e4c7d307f7ddd019067fca887d6b6c'


def read_opponents(path):
    data=inflate(path.read_bytes())
    matches=[(at,size) for name,at,size in pak_entries(data) if name=='ev_opponent.xml']
    if len(matches)!=1:raise ValueError('requires one ev_opponent.xml member')
    at,size=matches[0];return data[at:at+size]


class OpponentOracle(PSPMoveOracle):
    def __init__(self,elf,xml):
        super().__init__(elf)
        from unicorn import UC_PROT_NONE,UC_PROT_READ,UC_PROT_WRITE,UC_PROT_EXEC
        if hashlib.sha256(xml).hexdigest()!=OPPONENT_SHA:raise ValueError('requires audited opponent XML')
        self.cpu.hook_del(self.input_read_hook);self.cpu.hook_del(self.memory_write_hook)
        for low,high,_ in self.cpu.mem_regions():
            self.cpu.mem_protect(low,high-low+1,UC_PROT_READ|(UC_PROT_EXEC if low in (CODE_BASE,STOP) else 0))
        self.cpu.mem_protect(INPUT,0x200000,UC_PROT_NONE)
        for at,size,write in ((STATE,0x1000,True),(PROFILE,0x2000,False),(CONTROL,0x1000,False),
                              (POOLS,0x2000,True),(RNG,0x1000,True),(DESCRIPTORS,0x1000,False),(XML,0x4000,False)):
            self.cpu.mem_protect(at,size,UC_PROT_READ|(UC_PROT_WRITE if write else 0))
        self.cpu.mem_protect(0x4000000,0x10000,UC_PROT_NONE)
        self.cpu.mem_protect(STACK-0x2000,0x2000,UC_PROT_READ|UC_PROT_WRITE)
        self.put(GLOBAL_BASE+0xfac,STATE,CONTROL);self.put(GLOBAL_BASE+0xe00,PROFILE)
        self.put(CODE_BASE+0x2cd5b4,DESCRIPTORS);self.put(DESCRIPTORS+8,XML,len(xml))
        self.put(CODE_BASE+0x2d627c,RNG);self.put(CODE_BASE+0x2d5db0,0)
        self.cpu.mem_write(XML,xml);self.put(CONTROL,1);self.put(CONTROL+0xc,POOLS)
        self.pools=opponent_tables(xml);self.blocks=set()
        self.cpu.mem_write(POOLS,b'\0'*(POOL_COUNT*POOL_BYTES)+b'\xa5'*(8192-POOL_COUNT*POOL_BYTES))
        self.cpu.mem_write(STACK-0x2000,b'\x5a'*0x2000)
        self.cpu.reg_write(self.reg.UC_MIPS_REG_SP,STACK)
        self.cpu.reg_write(self.reg.UC_MIPS_REG_RA,STOP)
        self.cpu.emu_start(CODE_BASE+0x132924,STOP,count=2000000)
        if self.cpu.reg_read(self.reg.UC_MIPS_REG_PC)!=STOP or self.cpu.reg_read(self.reg.UC_MIPS_REG_SP)!=STACK:
            raise AssertionError('opponent parser did not return/restore stack')
        expected=bytearray(b'\0'*(POOL_COUNT*POOL_BYTES)+b'\xa5'*(8192-POOL_COUNT*POOL_BYTES))
        for index,members in enumerate(self.pools):
            if members:struct.pack_into('<'+str(1+len(members))+'i',expected,index*POOL_BYTES,len(members),*members)
        actual=bytes(self.cpu.mem_read(POOLS,8192))
        if actual!=expected:raise AssertionError('original opponent XML parser differs')
        if bytes(self.cpu.mem_read(STACK-0x2000,64))!=b'\x5a'*64:raise AssertionError('parser stack canary')
        self.parser_digest=hashlib.sha256(actual).hexdigest()
        self.cpu.mem_protect(POOLS,0x2000,UC_PROT_READ)
        self.bases=struct.unpack('<4i',self.cpu.mem_read(CODE_BASE+0x2d16ac,16))

    def _block(self,cpu,address,size,user):
        rva=address-CODE_BASE
        ranges=((0x132924,0x132b98),(0x4338c,0x433a0),(0x6ba0,0x7894),
                (0x29a008,0x29a03c),(0x29a188,0x29a1bc),(0x298adc,0x298afc),(0x2a08bc,0x2a0ab8),
                (0x1333c8,0x13359c),(0x30eb4,0x30ef0),(0x1a9318,0x1a93d4))
        if not any(a<=rva and rva+size<=b for a,b in ranges):
            raise AssertionError(f'outside opponent closure: {rva:#x}+{size}')
        self.blocks.add(rva)

    def resolve(self,state,profile,seed,*,front=1,rear=3):
        random=ConditionRandom(seed,front,rear)
        expected=resolve_opponents(state,profile,self.pools,random,self.bases)
        from djtt_rng_context import context
        before=context(RNG,seed,front,rear)
        self.cpu.mem_write(STATE,state);self.cpu.mem_write(PROFILE,profile);self.cpu.mem_write(RNG,bytes(before))
        self.cpu.mem_write(STACK-0x2000,b'\x5a'*0x2000)
        for index in range(1,32):self.cpu.reg_write(self.reg.UC_MIPS_REG_0+index,0)
        self.cpu.reg_write(self.reg.UC_MIPS_REG_SP,STACK-0x40)
        self.cpu.reg_write(self.reg.UC_MIPS_REG_A0,CONTROL)
        self.cpu.reg_write(self.reg.UC_MIPS_REG_S3,GLOBAL_BASE)
        self.cpu.emu_start(CODE_BASE+0x1333c8,CODE_BASE+0x13359c,count=2000000)
        if self.cpu.reg_read(self.reg.UC_MIPS_REG_PC)!=CODE_BASE+0x13359c:
            raise AssertionError('opponent loop did not reach release boundary')
        actual=bytes(self.cpu.mem_read(STATE,4096))
        if actual!=expected:raise AssertionError('original resolved story page differs')
        struct.pack_into('<'+'I'*len(random.words),before,0x100,*random.words)
        struct.pack_into('<2I',before,4,RNG+0x100+4*random.front,RNG+0x100+4*random.rear)
        if bytes(self.cpu.mem_read(RNG,4096))!=before:raise AssertionError('opponent RNG state/order differs')
        if bytes(self.cpu.mem_read(STACK-0x2000,64))!=b'\x5a'*64:raise AssertionError('selection stack canary')
        return dict(sha256=hashlib.sha256(actual+before).hexdigest(),draws=random.draws,
                    opponents=[struct.unpack_from('<b',actual,0x228+60*i)[0] for i in range(actual[0x219])])


def fixture(data,sequence,case):
    state=bytearray(b'\xa5'*4096);state[0x210:0x324]=data;struct.pack_into('<i',state,0,sequence)
    profile=bytearray(b'\xff'*8192)
    # History contains no exclusions for case0; other cases retain valid sparse
    # roster IDs throughout the readable profile, including unusual alias reads.
    if case:profile[:]=bytes((i+case*7)%68 if i%4==0 else 255 for i in range(8192))
    generator=host_random.Random(7717+case)
    seed=tuple(generator.getrandbits(32) for _ in range(4))
    return bytes(state),bytes(profile),seed


def synthetic_controls(oracle):
    original_pools=oracle.pools
    original_page=bytes(oracle.cpu.mem_read(POOLS,8192))
    synthetic=list(original_pools)
    for identifier in (0,69,85,149):synthetic[identifier]=(3,4)
    synthetic[1]=(3,)
    page=bytearray(original_page)
    for identifier in (0,1,69,85,149):
        members=synthetic[identifier]
        struct.pack_into('<'+str(len(members)+1)+'i',page,identifier*POOL_BYTES,len(members),*members)
    oracle.pools=tuple(synthetic);oracle.cpu.mem_write(POOLS,bytes(page))
    cases=[]
    def add(name,ids,mode,seed,exclusions=(),history_index=0):
        state=bytearray(b'\xa5'*4096);state[0x218]=mode;state[0x219]=len(ids)
        for index,identifier in enumerate(ids):struct.pack_into('<h',state,0x226+60*index,identifier)
        profile=bytearray(b'\xff'*8192)
        for index,value in enumerate(exclusions):profile[0x15af+history_index*8+index]=value
        cases.append((name,bytes(state),bytes(profile),seed))
    add('single-member-bypasses-history',(1,),1,(0,0,0,0),(3,))
    add('sentinel-untouched',(-1,),0,(0,0,0,0))
    add('third-stage-accepts-any-difference',(0,0,0),0,(0,0,0,2))
    add('second-stage-reroll',(0,0),0,(0,0,2,2))
    add('history-reroll',(85,),1,(0,0,0,2),(4,))
    add('negative-history-index',(69,),1,(0,0,0,2),(4,),-16)
    add('unmatched-history-defaults-zero',(149,),1,(0,0,0,2),(4,))
    try:
        rows=[]
        for name,state,profile,seed in cases:
            result=oracle.resolve(state,profile,seed)
            if result!=oracle.resolve(state,profile,seed):raise AssertionError('synthetic opponent repeat differs')
            rows.append(dict(name=name,**result))
        if rows[2]['opponents']!=[4,3,3] or rows[3]['draws']!=3:
            raise AssertionError('synthetic reroll/third-stage control did not exercise expected path')
        if any(row['draws']!=2 for row in rows[4:]):raise AssertionError('history controls did not reroll')
        return rows
    finally:
        oracle.pools=original_pools;oracle.cpu.mem_write(POOLS,original_page)


def run(args):
    out=private_output(args.work);out.mkdir(parents=True,exist_ok=True)
    oracle=OpponentOracle(args.elf,read_opponents(args.common));rows=[]
    for index,path in enumerate(sorted(args.sequences.glob('se*.bin'))):
        for case in range(4):
            sequence=int(path.stem[2:]);inputs=fixture(path.read_bytes(),sequence,case)
            try:result=oracle.resolve(*inputs)
            except Exception as error:raise AssertionError(f'{path.name} fixture{case}: {error}') from error
            rows.append(dict(file=path.name,fixture=case,**result))
        if index%100==0:print(path.name,'passed',flush=True)
    for row in reversed(rows):
        path=args.sequences/row['file'];inputs=fixture(path.read_bytes(),int(path.stem[2:]),row['fixture'])
        if oracle.resolve(*inputs)!= {k:row[k] for k in ('sha256','draws','opponents')}:
            raise AssertionError('reverse opponent repeat differs')
    controls=synthetic_controls(oracle)
    report=dict(synthetic_calls=2*len(controls),synthetic_digest=hashlib.sha256(json.dumps(controls,sort_keys=True).encode()).hexdigest(),tables=sum(p is not None for p in oracle.pools),cases=len(rows),original_calls=2*len(rows),
                parser_digest=oracle.parser_digest,opponent_xml_sha256=OPPONENT_SHA,
                digest=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest(),
                maximum_rng_draws=max(row['draws'] for row in rows),
                limits=['Original XML parser; bounded original opponent selection loop, not whole UI state machine.',
                        'Synthetic profile histories and RNG initialization; no fight, persistence or natural seed policy.'])
    for name,value in (('result',report),('samples',rows),('controls',controls),('blocks',sorted(oracle.blocks))):
        (out/(name+'.json')).write_text(json.dumps(value,indent=2)+'\n')
    return report


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','common','sequences','work'):ap.add_argument('--'+name,type=Path,required=True)
    print(json.dumps(run(ap.parse_args()),indent=2))
