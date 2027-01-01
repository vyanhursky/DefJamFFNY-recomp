#!/usr/bin/env python3
"""Compare complete PSP story rewards for empty-crew/unequipped profiles.

Executes every original callee reached by this boundary, including the original
fighter-name XML parser, recovery, rewards, unlock accounting and state reset.
The result bit and starting profile are synthetic; no fight, UI or save replay.
"""
import argparse
from dataclasses import asdict
import hashlib
import itertools
import json
from pathlib import Path
import struct

from djtt_animation import private_output
from djtt_move_probe import PSPMoveOracle, CODE_BASE, GLOBAL_BASE, INPUT, STACK, STOP
from djtt_story_rewards import RewardTables, apply_rewards, chain_flags, write, read, reset_story, restore_health

STATE, PROFILE, UNLOCKS, FRONTEND = INPUT, INPUT+0x2000, INPUT+0x5000, INPUT+0x7000
DESCRIPTORS, XML = INPUT+0x9000, INPUT+0xa000
NAME_SHA = 'e3b02866d6a33a3b5b1ccac127cc29fe3cd6ce47d3fa128fb6fb8e097007086b'
PAGES = ((STATE,0x1000),(PROFILE,0x2000),(UNLOCKS,0x1000),(FRONTEND,0x1000))


class RewardOracle(PSPMoveOracle):
    def __init__(self, elf, names):
        super().__init__(elf)
        from unicorn import UC_PROT_NONE, UC_PROT_READ, UC_PROT_WRITE, UC_PROT_EXEC
        if hashlib.sha256(names).hexdigest()!=NAME_SHA: raise ValueError('requires audited fightername.xml')
        self.cpu.hook_del(self.input_read_hook)
        self.cpu.hook_del(self.memory_write_hook)
        for low,high,_ in self.cpu.mem_regions():
            self.cpu.mem_protect(low,high-low+1,UC_PROT_READ|(UC_PROT_EXEC if low in (CODE_BASE,STOP) else 0))
        self.cpu.mem_protect(INPUT,0x200000,UC_PROT_NONE)
        for at,size in PAGES: self.cpu.mem_protect(at,size,UC_PROT_READ|UC_PROT_WRITE)
        self.cpu.mem_protect(DESCRIPTORS,0x2000,UC_PROT_READ)
        self.cpu.mem_protect(0x4000000,0x10000,UC_PROT_NONE)
        self.cpu.mem_protect(STACK-0x3000,0x3000,UC_PROT_READ|UC_PROT_WRITE)
        for at,value in ((GLOBAL_BASE+0xfac,STATE),(GLOBAL_BASE+0xe00,PROFILE),
                         (GLOBAL_BASE+0xf20,UNLOCKS),(CODE_BASE+0x2cd528,FRONTEND),
                         (CODE_BASE+0x2cd5b0,DESCRIPTORS)):
            self.put(at,value)
        self.put(DESCRIPTORS,XML,len(names));self.cpu.mem_write(XML,names)
        def words(at,count): return struct.unpack('<'+str(count)+'i',self.cpu.mem_read(CODE_BASE+at,4*count))
        target_ids={0x49cd0:1,0x49ce8:2,0x49d00:3,0x49d18:4,0x49d30:5,0x49d3c:None}
        links=tuple(target_ids[value-CODE_BASE] for value in words(0x2b4af0,12))
        self.tables=RewardTables(tuple(words(at,15) for at in
            (0x2ccf98,0x2ccfd4,0x2cd010,0x2cd04c,0x2cd0c4,0x2cd088,0x2cd100)),
            words(0x2cce28,68),chain_flags(names),words(0x2d1698,4),words(0x2d16ac,4),links)
        self.blocks=set()

    def _block(self,cpu,address,size,user):
        rva=address-CODE_BASE
        ranges=((0x133ff4,0x1345d8),(0x135238,0x1353bc),(0x2e7e8,0x2e7f8),
                (0x2e8c8,0x2e944),(0x2e980,0x2e990),(0x2e9b0,0x2e9e4),
                (0x2eb6c,0x2eb7c),(0x2ef60,0x2f0f8),(0x2f120,0x2f150),
                (0x2f480,0x2f490),(0x2f5a4,0x2f5b4),(0x30994,0x309fc),
                (0x30a40,0x30aa8),(0x30cfc,0x30d34),(0x30ef0,0x30f34),
                (0x3113c,0x31430),(0x3150c,0x315c8),(0x31f80,0x323d4),
                (0x3e77c,0x3e78c),(0x3f5d8,0x3f638),(0x3fb28,0x3fb4c),
                (0x43378,0x4338c),(0x48bf8,0x48d88),(0x492a0,0x49374),
                (0x49c3c,0x49d68),(0x6ba0,0x7894),(0x29a188,0x29a1bc),
                (0x29a008,0x29a03c),(0x299f34,0x299f74),(0x132b98,0x132c74),
                (0x3039c,0x303f8),(0x2fe18,0x2fe44),(0x2ff1c,0x2ff48),
                (0x30038,0x30064),(0x30130,0x3015c),(0x3024c,0x30278))
        if not any(a<=rva and rva+size<=b for a,b in ranges):
            raise AssertionError(f'outside reward closure: {rva:#x}+{size}')
        self.blocks.add(rva)

    def reward(self,data,sequence,fixture_id,result):
        before=fixture(data,sequence,fixture_id)
        return self.compare(before,result)

    def compare(self,before,result,entry=0x133ff4,expected=None):
        if expected is None: expected=apply_rewards(*before,result,self.tables)
        for (at,_),page in zip(PAGES,before): self.cpu.mem_write(at,bytes(page))
        self.cpu.mem_write(GLOBAL_BASE+0x1bdf8,struct.pack('<H',result))
        self.cpu.mem_write(STACK-0x3000,b'\x5a'*0x3000)
        for index in range(1,32): self.cpu.reg_write(self.reg.UC_MIPS_REG_0+index,0)
        self.cpu.reg_write(self.reg.UC_MIPS_REG_SP,STACK)
        self.cpu.reg_write(self.reg.UC_MIPS_REG_RA,STOP)
        self.cpu.emu_start(CODE_BASE+entry,STOP,count=getattr(self,'instruction_limit',2000000))
        if self.cpu.reg_read(self.reg.UC_MIPS_REG_PC)!=STOP or self.cpu.reg_read(self.reg.UC_MIPS_REG_SP)!=STACK:
            raise AssertionError('reward did not return and restore stack')
        actual=tuple(bytes(self.cpu.mem_read(at,size)) for at,size in PAGES)
        for name,a,b in zip(('story','profile','unlocks','frontend'),actual,expected):
            if a!=b:
                differences=[(hex(i),x,y) for i,(x,y) in enumerate(zip(a,b)) if x!=y]
                raise AssertionError((name,differences[:40]))
        if bytes(self.cpu.mem_read(STACK-0x3000,64))!=b'\x5a'*64:
            raise AssertionError('reward stack canary changed')
        return dict(sha256=hashlib.sha256(b''.join(actual)).hexdigest(),
                    changed_bytes=[sum(a!=b for a,b in zip(x,y)) for x,y in zip(before,actual)])


def fixture(data,sequence,number):
    if len(data)!=276: raise ValueError('requires SE size 276')
    state=bytearray(b'\xa5'*4096);state[0x210:0x324]=data;write(state,0,sequence)
    profile=bytearray(b'\xa5'*8192)
    for at,value in ((0xd,number%5),(0xe,(0,50,99,254)[number%4]),(0x44,(0,50,100)[number%3]),
                     (0x46,number%2),(0x92a,(1,7,14,15)[number%4])):write(profile,at,value,'B')
    write(profile,0x14,(0,20,21,81)[number%4],'H')
    for at,value in ((0x18,(0,500,99999990,0xffffffff)[number%4]),
                     (0x1c,(0,1000,9999990,0xffffffff)[number%4]),(0x28,777),
                     (0x6c,(0,50,190,250)[number%4]),(0x70,(0,50,90,150)[number%4])): write(profile,at,value)
    styles=((-1,-1,-1),(0,1,2),(3,3,3),(4,4,4),(0,0,0),(1,1,1),(2,2,2),(4,2,3))[number%8]
    struct.pack_into('<3i',profile,0x54,*styles)
    write(profile,0x90,137.25,'f');write(profile,0x8c,(0,7.3,137.25,200)[number%4],'f')
    for index in range(5): write(profile,0x94+4*index,(-10,0,33.3,49.9,100)[index],'f')
    for at in (0x408,0x42c,0x454,0x478,0x4a0): write(profile,at,-1,'H')
    profile[0x1535:0x1544]=b'\xff'*15
    profile[0x1317:0x13c2]=bytes((i+number)%3 if number&1 else 0 for i in range(171))
    profile[0x13c2:0x1518]=b'\xff'*342
    if number>=4:profile[0x13c2:0x1518]=b'\x02\x00'*171
    profile[0x1518:0x1535]=bytes((i+number)%3 for i in range(29))
    profile[0x1544:0x1596]=bytes((i+number)%3 if number&1 else 0 for i in range(82))
    profile[0x15a7:0x15d7]=b'\xff'*48
    unlocks=bytearray(b'\xa5'*4096)
    unlocks[:0xc8]=bytes((i+number)%3 if number&1 else 0 for i in range(0xc8))
    frontend=bytearray(b'\xa5'*4096);frontend[0x80]=number%3
    return state,profile,unlocks,frontend


def synthetic_controls(oracle):
    template=bytearray(4096);reset_story(template)
    cases=[]
    def add(name,changes=(),profile_changes=(),result=1,number=0,sequence=123):
        pages=fixture(template[0x210:0x324],sequence,number)
        for at,value,kind in changes:write(pages[0],at,value,kind)
        for at,value,kind in profile_changes:write(pages[1],at,value,kind)
        cases.append((name,pages,result))
    for fight in (False,True):
        for result in (0,1,2,3):
            changes=[(0x21c,int(fight),'I'),(0x310,1,'I'),(0x314,1,'I'),(0x318,1,'I'),
                     (0x31c,11,'I'),(0x320,1269,'I'),(0x2d0,1,'I'),(0x2d4,1001,'I'),
                     (0x2d8,1001,'I'),(0x2dc,1,'I')]
            add(f'completion-fight{fight}-result{result}',changes,result=result)
    for mode in (0,1):
        for level in (1,14,15):
            for progress in (0,99,254,255):
                add(f'progress-{mode}-{level}-{progress}',[(0x2f8,1,'I'),(0x218,1,'B')],
                    [(0x46,mode,'B'),(0x92a,level,'B'),(0xe,progress,'B')])
    for identifier in range(29):
        add(f'unlock-category2-{identifier}',[(0x21c,1,'I'),(0x2d0,1,'I'),(0x2e7,identifier,'B')])
    for kind in (0,1,2):
        for result in (0,1):
            for venue in (0,12,28):
                add(f'venue-{kind}-{result}-{venue}',[(0x21c,1,'I'),(0x218,kind,'B'),(0x22c,venue,'B')],result=result)
    for amount in (-1,0,1,10000001):
        for initial in (0,100,99999999,0xffffffff):
            for difficulty in (0,1,2):
                add(f'amount-{amount}-{initial}-{difficulty}',[(0x21c,1,'I'),(0x2d0,1,'I'),
                    (0x2d4,amount,'I'),(0x2d8,amount,'I')],[(0x18,initial,'I'),(0x1c,initial,'I')],number=difficulty)
    samples=[]
    for name,pages,result in cases:
        actual=oracle.compare(pages,result)
        if actual!=oracle.compare(pages,result):raise AssertionError('synthetic reward repeat differs')
        samples.append(dict(name=name,**actual))
    # Independently cover every style triplet, and recovery's three rate branches.
    health=[]
    for styles in itertools.product(range(-1,5),repeat=3):
        for number in range(4):
            before=fixture(template[0x210:0x324],123,number)
            struct.pack_into('<3i',before[1],0x54,*styles)
            expected=list(map(bytearray,before));restore_health(expected[1])
            sample=oracle.compare(before,0,0x3113c,tuple(map(bytes,expected)))
            health.append(dict(styles=styles,fixture=number,**sample))
    return samples,health


def run(args):
    out=private_output(args.work);out.mkdir(parents=True,exist_ok=True)
    oracle=RewardOracle(args.elf,args.names.read_bytes());rows=[];inputs=[]
    files=[] if args.controls_only else sorted(args.sequences.glob('se*.bin'))
    if args.limit: files=files[:args.limit]
    if not files and not args.controls_only: raise ValueError('no SE files')
    for ordinal,path in enumerate(files):
        data=path.read_bytes();sequence=int(path.stem[2:])
        inputs.append(dict(file=path.name,sha256=hashlib.sha256(data).hexdigest()))
        for number in range(args.fixtures):
            for result in (0,1):
                try: sample=oracle.reward(data,sequence,number,result)
                except Exception as error: raise AssertionError(f'{path.name} fixture{number} result{result}: {error}') from error
                rows.append(dict(file=path.name,fixture=number,result=result,**sample))
        if ordinal%50==0: print(path.name,'passed',flush=True)
    for index,row in enumerate(reversed(rows)):
        data=(args.sequences/row['file']).read_bytes()
        repeated=oracle.reward(data,int(Path(row['file']).stem[2:]),row['fixture'],row['result'])
        if repeated['sha256']!=row['sha256']: raise AssertionError('reverse repeat differs')
        if index%800==0: print('reverse',index,'passed',flush=True)
    controls,health=synthetic_controls(oracle)
    report=dict(files=len(files),fixtures=args.fixtures,cases=len(rows),original_calls=len(rows)*2,
                synthetic_calls=len(controls)*2,health_calls=len(health),
                synthetic_digest=hashlib.sha256(json.dumps(controls,sort_keys=True).encode()).hexdigest(),
                health_digest=hashlib.sha256(json.dumps(health,sort_keys=True).encode()).hexdigest(),
                sample_digest=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest(),
                reverse_bit_identical=True,inputs=inputs,names_sha256=NAME_SHA,
                limits=['Empty crew and no equipped accessories only.',
                        'Synthetic profile and external fight result; no executed fights or save/UI integration.'])
    for name,value in (('result',report),('samples',rows),('tables',asdict(oracle.tables)),
                       ('blocks',sorted(oracle.blocks)),('synthetic',controls),('health',health)):
        (out/(name+'.json')).write_text(json.dumps(value,indent=2)+'\n')
    return {k:v for k,v in report.items() if k!='inputs'}


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','names','sequences','work'): ap.add_argument('--'+name,type=Path,required=True)
    ap.add_argument('--fixtures',type=int,default=8);ap.add_argument('--limit',type=int,default=0)
    ap.add_argument('--controls-only',action='store_true')
    print(json.dumps(run(ap.parse_args()),indent=2))
