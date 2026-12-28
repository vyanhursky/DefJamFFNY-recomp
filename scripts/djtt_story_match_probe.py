#!/usr/bin/env python3
"""Execute original story fight configuration after qualified opponent resolution.

The complete 4037c routine and reached callees run, including CAP/stat/health
getters, descriptor lookups and venue setup. Rendering contexts are unloaded;
original renderer-update functions take their natural null-context returns.
Descriptor payloads are synthetic except actual fighter core IDs. This is a
configuration proof, not a rendered fight or resource-loader qualification.
"""
import argparse
import hashlib
import json
import itertools
from pathlib import Path
import re
import struct

from djtt_animation import private_output
from djtt_move_probe import CODE_BASE,GLOBAL_BASE,INPUT,STACK,STOP
from djtt_story_opponent_probe import OpponentOracle,read_opponents,STATE,PROFILE
from djtt_story_conditions import ConditionRandom
from djtt_story_opponents import resolve_opponents
from djtt_story_rewards import read,write
from djtt_story_match import match_plan

MANAGER=CODE_BASE+0x2cc168
FRONTEND,MATCH,FIGHTERS,VENUES=(INPUT+v for v in (0xe000,0x10000,0x12000,0x15000))
CONFIG=GLOBAL_BASE+0x180a8
FIGHTERS_SHA='832a8b9f67fd265dbbc2752c9ac79e0750c7cb391e19c997aa727697a08ba142'
VENUES_SHA='1b6543b3b11fe57635ec048efea2c7596641b5788f1b52cd1024eb8db9ea6ca7'
PAGES=((STATE,4096),(PROFILE,8192),(FRONTEND,4096),(MATCH,4096),
       (GLOBAL_BASE+0x18000,4096),(GLOBAL_BASE,4096),(CODE_BASE+0x2cc000,4096))


def records(data,tag):
    return re.findall('<'+tag+'>(.*?)</'+tag+'>',data.decode('latin1'),re.S)


def field(row,name):
    matches=re.findall('<'+name+'>(.*?)</'+name+'>',row,re.S)
    if len(matches)!=1:raise ValueError('missing/duplicate descriptor field: '+name)
    return matches[0].strip()


class MatchOracle(OpponentOracle):
    def __init__(self,elf,common,fighters,venues):
        if hashlib.sha256(fighters).hexdigest()!=FIGHTERS_SHA or hashlib.sha256(venues).hexdigest()!=VENUES_SHA:
            raise ValueError('requires audited fighter/venue XML')
        super().__init__(elf,read_opponents(common))
        from unicorn import UC_PROT_READ,UC_PROT_WRITE,UC_HOOK_CODE
        for at in (CODE_BASE+0x2cc000,GLOBAL_BASE,GLOBAL_BASE+0x18000,FRONTEND,MATCH):
            self.cpu.mem_protect(at,4096,UC_PROT_READ|UC_PROT_WRITE)
        self.cpu.mem_protect(FIGHTERS,0x5000,UC_PROT_READ)
        self.put(MANAGER+0x44,MATCH);self.put(MANAGER+0x680,FIGHTERS,VENUES)
        for off in (0x3e0,0x3e4,0x43c):self.put(MANAGER+off,0)
        self.put(CODE_BASE+0x2cd528,FRONTEND)
        fighter_rows=records(fighters,'fighter');venue_rows=records(venues,'venue')
        if len(fighter_rows)!=191 or len(venue_rows)!=33:raise ValueError('requires audited descriptor counts')
        self.fighter_cores=tuple(int(field(row,'coreID'))-1 for row in fighter_rows)
        self.venue_names=tuple(field(row,'filename').encode('ascii') for row in venue_rows)
        if any(len(name)>=32 for name in self.venue_names):raise ValueError('venue name extent')
        self.roster=struct.unpack('<68i',self.cpu.mem_read(CODE_BASE+0x2cd300,272))
        self.venue_map=struct.unpack('<29i',self.cpu.mem_read(CODE_BASE+0x2cc9d4,116))
        if any(core not in self.fighter_cores[:86] for core in self.roster):raise ValueError('roster descriptor missing')
        if any(not 0<=index<len(venue_rows) for index in self.venue_map):raise ValueError('venue descriptor missing')
        data=bytearray(b'\xa5'*0x3000)
        for i,core in enumerate(self.fighter_cores):write(data,i*52+0x30,core+1)
        self.cpu.mem_write(FIGHTERS,bytes(data))
        data=bytearray(b'\xa5'*0x2000)
        for i in range(len(venue_rows)):write(data,i*204+0x70,0x1000+i)
        self.cpu.mem_write(VENUES,bytes(data))
        self.manager_before=bytes(self.cpu.mem_read(CODE_BASE+0x2cc000,4096))
        self.global_before=bytes(self.cpu.mem_read(GLOBAL_BASE,4096))
        self.cpu.hook_add(UC_HOOK_CODE,self._venue_boundary,
                         begin=CODE_BASE+0x1335f8,end=CODE_BASE+0x1335f8)

    def _venue_boundary(self,cpu,address,size,user):
        self.venue_boundary_reached=True;cpu.emu_stop()

    def _block(self,cpu,address,size,user):
        r=address-CODE_BASE
        ranges=((0x4037c,0x40790),(0x130838,0x130880),(0x130a3c,0x130a5c),(0x130aa0,0x130ab0),
                (0x1b478,0x1b4e8),(0x1b9b4,0x1ba0c),(0x1bb40,0x1bb7c),(0x1c660,0x1c72c),
                (0x1f134,0x1f16c),(0x1d6a8,0x1d724),(0x3f5d8,0x3fb4c),
                (0x2f2d0,0x2f394),(0x2f430,0x2f45c),(0x2f5d4,0x2f600),(0x2e7c8,0x2e7d8),
                (0x30d5c,0x30d98),(0x3147c,0x3150c),(0x2ebe4,0x2ebf4),(0x315c8,0x315d8),
                (0x298f4,0x29c74),(0x29a1bc,0x29a210),(0x299f34,0x299f74),
                (0x31f80,0x323d4),(0x2eb6c,0x2eb7c),(0x1335d4,0x133624))
        if any(a<=r and r+size<=b for a,b in ranges):
            if hasattr(self,'blocks'):self.blocks.add(r)
            return
        super()._block(cpu,address,size,user)

    def fill_venue(self,state,selected):
        expected=bytearray(state);write(expected,0x1e4,selected)
        self.cpu.mem_write(STATE,bytes(expected))
        if read(expected,0x22c,'b')==-1:write(expected,0x22c,selected,'B')
        self.cpu.reg_write(self.reg.UC_MIPS_REG_A1,GLOBAL_BASE)
        self.venue_boundary_reached=False
        self.cpu.emu_start(CODE_BASE+0x1335d4,STOP,count=1000)
        if not self.venue_boundary_reached or self.cpu.reg_read(self.reg.UC_MIPS_REG_PC)!=CODE_BASE+0x1335f8:
            raise AssertionError(('venue resolution did not reach boundary',hex(self.cpu.reg_read(self.reg.UC_MIPS_REG_PC))))
        actual=bytes(self.cpu.mem_read(STATE,4096))
        if actual!=expected:raise AssertionError('selected venue resolution differs')
        return actual

    def expected_pages(self,before,plan):
        state,profile,front,match,config,globals,manager=map(bytearray,before)
        base=CONFIG-(GLOBAL_BASE+0x18000)
        def cfg(off,value,kind='I'):write(config,base+off,value,kind)
        write(front,4,8);cfg(0,plan.mode)
        for slot,(identifier,core) in enumerate(zip(plan.roster_ids,plan.core_ids)):
            write(front,0x18+slot*4,core if identifier==-1 else identifier)
            write(match,0x68+slot*4,core+1);cfg(0x28+slot*4,core)
            if identifier==-1:
                write(match,0xc8,self.word(CODE_BASE+0x2cd520))
                write(match,0xd0,PROFILE+4);write(match,0xd8,self.word(CODE_BASE+0x2cd524))
                for off,value in ((0x88,0),(0x90,1),(0x98,plan.cap_appearance_00),(0xa0,0)):write(match,off,value)
                for index,value in enumerate(plan.cap_moves):write(front,0x44+4*index,value);cfg(0xe0+4*index,value)
                cfg(0x148,plan.cap_appearance_09)
            else:
                address=FIGHTERS+self.fighter_cores.index(core)*52
                write(match,0xc8+slot*4,address+0x10);write(match,0xd0+slot*4,address+0x1c)
        for index,value in enumerate(plan.cap_stats or (0,)*7):cfg(0x60+4*index,value)
        for index in range(7):cfg(0x7c+4*index,0)
        cfg(0x100,1);cfg(0x104,plan.health_ratio,'f')
        for index,value in enumerate(plan.limb_health):cfg(0x10c+4*index,value,'f')
        venue_index=self.venue_map[plan.venue_id];descriptor=VENUES+venue_index*204
        write(match,0x60,plan.venue_id);write(match,0x64,GLOBAL_BASE+0xde0);write(match,0xac,0x1000+venue_index)
        for at,offset in ((0xb0,0x74),(0xb4,0x7c),(0xb8,0x9c),(0xbc,0xac),(0xc0,0xbc),(0xc4,0xc4)):
            write(match,at,descriptor+offset)
        # 298f4 has explicit names only for0..23; its default uses venue1's
        # name while the descriptor lookup still uses the supplied24..28 ID.
        name=self.venue_names[self.venue_map[plan.venue_id if plan.venue_id<24 else 1]]
        globals[0xde0:0xe00]=name.ljust(32,b'\0')
        flags_at=MANAGER-(CODE_BASE+0x2cc000)+0x28;flags=read(manager,flags_at,'I')
        if plan.field_18 in (-1,0):
            cfg(0x134,0);write(front,0x64,2 if plan.field_18==-1 else 0);flags&=~4
        else:
            cfg(0x134,plan.field_18);cfg(0x138,plan.field_19);write(front,0x64,1);flags|=4
        write(manager,flags_at,flags)
        cfg(0xd4,plan.field_0d);cfg(0xd8,plan.win_ratio,'f');cfg(0xdc,plan.progress_ratio,'f')
        return tuple(map(bytes,(state,profile,front,match,config,globals,manager)))

    def configure(self,data,sequence,stage,case):
        return self.configure_pages(*fixture(data,sequence,stage,case),selected_venue=(0,1,17,23)[case])

    def configure_pages(self,state,profile,seed,selected_venue=1,*,front=1,rear=3):
        self.cpu.mem_write(CODE_BASE+0x2cc000,self.manager_before)
        self.cpu.mem_write(GLOBAL_BASE,self.global_before)
        self.resolve(state,profile,seed,front=front,rear=rear)
        resolved=bytes(self.cpu.mem_read(STATE,4096))
        expected=resolve_opponents(state,profile,self.pools,ConditionRandom(seed,front,rear),self.bases)
        if resolved!=expected:raise AssertionError('resolved state differs before fight setup')
        resolved=self.fill_venue(resolved,selected_venue)
        plan=match_plan(resolved,profile,self.roster)
        return self._configure_loaded(plan)

    def configure_resolved_pages(self,state,profile):
        """Configure the supplied resolved stage without another pool draw.

        Resolution is checked separately when the sequence is prepared. Stage
        continuation must preserve those choices and the carried profile.
        """
        plan=match_plan(state,profile,self.roster)
        self.cpu.mem_write(CODE_BASE+0x2cc000,self.manager_before)
        self.cpu.mem_write(GLOBAL_BASE,self.global_before)
        self.cpu.mem_write(STATE,state);self.cpu.mem_write(PROFILE,profile)
        return self._configure_loaded(plan)

    def _configure_loaded(self,plan):
        self.cpu.mem_write(FRONTEND,b'\xa5'*4096);self.put(FRONTEND+8,0)
        self.cpu.mem_write(MATCH,b'\xa5'*4096)
        self.cpu.mem_write(GLOBAL_BASE+0x18000,b'\xa5'*4096)
        before=tuple(bytes(self.cpu.mem_read(at,size)) for at,size in PAGES)
        expected=self.expected_pages(before,plan)
        self.cpu.mem_write(STACK-0x2000,b'\x5a'*0x2000)
        self.call(0x4037c,[])
        actual=tuple(bytes(self.cpu.mem_read(at,size)) for at,size in PAGES)
        for (at,_),a,b in zip(PAGES,actual,expected):
            if a!=b:
                differences=[(hex(index),x,y) for index,(x,y) in enumerate(zip(a,b)) if x!=y]
                raise AssertionError(('match page differs',hex(at),differences[:30]))
        if bytes(self.cpu.mem_read(STACK-0x2000,64))!=b'\x5a'*64:raise AssertionError('match stack canary')
        return dict(sha256=hashlib.sha256(b''.join(actual)).hexdigest(),roster_ids=plan.roster_ids,
                    core_ids=plan.core_ids,venue=plan.venue_id,health_slot=plan.health_slot)


def fixture(data,sequence,stage,case):
    state=bytearray(b'\xa5'*4096);state[0x210:0x324]=data;write(state,0,sequence);write(state,0x1f4,stage)
    profile=bytearray(b'\xff'*8192)
    styles=((0,-1,-1),(2,3,4),(4,4,4),(0,1,2))[case]
    struct.pack_into('<3i',profile,0x54,*styles)
    struct.pack_into('<7i',profile,0x60,*(10*(index+1)+case for index in range(7)))
    struct.pack_into('<4i',profile,0x7c,*(case*4+index for index in range(4)))
    write(profile,0x250,case,'B');write(profile,0x259,case+5,'B')
    write(profile,0x14,(0,5,21,100)[case],'H');write(profile,0x16,(0,3,20,50)[case],'H')
    write(profile,0xe,(0,50,99,254)[case],'B')
    actor=read(state,0x224+60*stage,'b')
    if actor>=0 and case in (1,2):
        crew=(actor,) if case==1 else ((actor+1)%68,(actor+2)%68,(actor+3)%68,actor)
        profile[0x1535:0x1535+len(crew)]=bytes(crew)
    for slot in range(16):
        write(profile,0x8c+28*slot,35.0+slot+case,'f');write(profile,0x90+28*slot,100.0+slot,'f')
        for limb in range(5):write(profile,0x94+28*slot+4*limb,20.0+slot+limb,'f')
    for at in (0x408,0x42c,0x454,0x478,0x4a0):write(profile,at,-1,'H')
    return bytes(state),bytes(profile),(7717,case*232+7,129,13479)


def synthetic_controls(oracle,data):
    template,profile,seed=fixture(data,0,0,0)
    cases=[]
    for styles in itertools.product(range(-1,5),repeat=3):
        p=bytearray(profile);struct.pack_into('<3i',p,0x54,*styles)
        cases.append(('styles-'+str(styles),template,bytes(p)))
    for actor in range(68):
        s=bytearray(template);write(s,0x224,actor,'B')
        for slot in (0,15):
            p=bytearray(profile)
            if slot:
                p[0x1535:0x1544]=bytes([(actor+1)%68]*14+[actor])
            cases.append((f'actor-{actor}-health-{slot}',bytes(s),bytes(p)))
    for venue in range(24,29):
        s=bytearray(template);write(s,0x22c,venue,'B')
        cases.append((f'venue-{venue}',bytes(s),profile))
    for value in (-2,-1,0,1,20):
        s=bytearray(template);write(s,0x234,value,'B');write(s,0x235,-7,'B')
        cases.append((f'field18-{value}',bytes(s),profile))
    p=bytearray(profile)
    struct.pack_into('<7i',p,0x60,0x7fffffff,-19,-2147483648,2147483640,-1,-9,-10)
    cases.append(('signed-stats-wrap',template,bytes(p)))
    rows=[]
    for name,s,p in cases:
        result=oracle.configure_pages(s,p,seed)
        if result!=oracle.configure_pages(s,p,seed):raise AssertionError('synthetic match repeat differs')
        rows.append(dict(name=name,**result))
    return rows


def run(args):
    out=private_output(args.work);out.mkdir(parents=True,exist_ok=True)
    oracle=MatchOracle(args.elf,args.common,args.fighters.read_bytes(),args.venues.read_bytes());rows=[]
    for index,path in enumerate(sorted(args.sequences.glob('se*.bin'))):
        data=path.read_bytes();sequence=int(path.stem[2:])
        for stage in range(data[9]):
            if read(data,12+60*stage)!=1:continue
            for case in range(4):
                try:result=oracle.configure(data,sequence,stage,case)
                except Exception as error:raise AssertionError(f'{path.name} stage{stage} fixture{case}: {error}') from error
                rows.append(dict(file=path.name,stage=stage,fixture=case,**result))
        if index%100==0:print(path.name,'passed',flush=True)
    for row in reversed(rows):
        path=args.sequences/row['file'];result=oracle.configure(path.read_bytes(),int(path.stem[2:]),row['stage'],row['fixture'])
        if result!={k:row[k] for k in ('sha256','roster_ids','core_ids','venue','health_slot')}:
            raise AssertionError('reverse fight configuration differs')
    controls=synthetic_controls(oracle,(args.sequences/'se0000.bin').read_bytes())
    report=dict(synthetic_match_calls=2*len(controls),
                synthetic_digest=hashlib.sha256(json.dumps(controls,sort_keys=True).encode()).hexdigest(),
                fighters_sha256=FIGHTERS_SHA,venues_sha256=VENUES_SHA,cases=len(rows),original_match_calls=2*len(rows),opponent_loop_calls=2*len(rows),
                venue_resolution_calls=2*len(rows),
                digest=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest(),
                limits=['Whole original4037c closure, with naturally unloaded rendering contexts.',
                        'Descriptor payloads synthetic except actual fighter core IDs; no resource loader/graphics proof.',
                        'Original opponent and venue-resolution fragments; synthetic profile/RNG inputs.',
                        'Donor configuration only; no host identity conversion, rendered fight, result or campaign save.'])
    for name,value in (('result',report),('samples',rows),('controls',controls),('blocks',sorted(oracle.blocks))):
        (out/(name+'.json')).write_text(json.dumps(value,indent=2)+'\n')
    return report


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','common','fighters','venues','sequences','work'):ap.add_argument('--'+name,type=Path,required=True)
    print(json.dumps(run(ap.parse_args()),indent=2))
