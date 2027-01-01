#!/usr/bin/env python3
"""Qualify roster-stat decoding and reward recovery with actual DJTT crew IDs.

Runs the original full WPAR decoder and roster getters. Profiles and fights are
synthetic, equipment remains empty, and no native campaign is claimed.
"""
import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import struct

from djtt_animation import private_output
from djtt_move_probe import CODE_BASE, GLOBAL_BASE, INPUT, STACK, TABLE, CURSOR, DATA_SHA
from djtt_move_metadata import Bits, tables
from djtt_story_reward_probe import RewardOracle, fixture, PAGES
from djtt_story_rewards import write, read, reset_story, restore_health
from djtt_story_initialization import initialize_crew

DATA=0x6000000


def roster_stats(record):
    if len(record)!=68:raise ValueError('WPAR must contain 68 bytes')
    bits=Bits(record)
    styles=tuple(-1 if value==7 else value for value in (bits.read(3) for _ in range(3)))
    for width in (5,5,2,3,3,3,3,3,3,5,3,*([4]*10)):bits.read(width)
    return styles+tuple(bits.read(4) for _ in range(7))


class CrewRewardOracle(RewardOracle):
    def __init__(self,elf,names,data):
        super().__init__(elf,names)
        from unicorn import UC_PROT_READ, UC_PROT_WRITE
        if hashlib.sha256(data).hexdigest()!=DATA_SHA:raise ValueError('requires audited PSP main_all.dat')
        parts,_,profiles=tables(data)
        self.cpu.mem_map(DATA,(len(data)+4095)&~4095,UC_PROT_READ)
        self.cpu.mem_write(DATA,data)
        self.cpu.mem_protect(GLOBAL_BASE+0x7000,0x1000,UC_PROT_READ|UC_PROT_WRITE)
        self.cursor_page=bytes(self.cpu.mem_read(GLOBAL_BASE+0x7000,0x1000))
        self.wpar_stats=[]
        for index in range(len(profiles)):
            at,tag,record=parts[7+index*2]
            self.put(TABLE+0xa4+index*36,DATA+at+8)
            self.wpar_stats.append(roster_stats(record))
        mapping=struct.unpack('<68I',self.cpu.mem_read(CODE_BASE+0x2cd968,68*4))
        if any(index>=len(profiles) for index in mapping):raise ValueError('roster profile outside table')
        self.roster_mapping=mapping
        self.roster_cores=struct.unpack('<68I',self.cpu.mem_read(CODE_BASE+0x2ccd18,68*4))
        self.tables=replace(self.tables,roster_stats=tuple(self.wpar_stats[index] for index in mapping))
        self.instruction_limit=10000000

    def _block(self,cpu,address,size,user):
        rva=address-CODE_BASE
        if any(a<=rva and rva+size<=b for a,b in ((0x30d98,0x30e80),(0x21c898,0x21c944),
                                                (0x48d88,0x48ef0),(0x211c60,0x211d6c),
                                                (0x214bb0,0x215250),(0x2132dc,0x213500))):
            self.blocks.add(rva);return
        super()._block(cpu,address,size,user)

    def guard_cursor(self):
        actual=bytearray(self.cpu.mem_read(GLOBAL_BASE+0x7000,0x1000))
        actual[0x97c:0x984]=self.cursor_page[0x97c:0x984]
        if actual!=self.cursor_page:raise AssertionError('WPAR decoder changed other global-page bytes')

    def compare(self,*args,**kwargs):
        self.cpu.mem_write(GLOBAL_BASE+0x7000,self.cursor_page)
        result=super().compare(*args,**kwargs)
        self.guard_cursor()
        return result

    def initialize_crew(self, profile):
        before = (bytes(4096), profile, bytes(4096), bytes(4096))
        after = (before[0], initialize_crew(profile, self.roster_cores, self.wpar_stats), *before[2:])
        return self.compare(before, 0, 0x30d98, after)

    def stats(self,index):
        self.cpu.mem_write(INPUT,b'\xa5'*4096)
        self.cpu.mem_write(GLOBAL_BASE+0x7000,self.cursor_page)
        self.call(0x211c60,[index,INPUT])
        expected=bytearray(b'\xa5'*4096)
        struct.pack_into('<10i',expected,0,*self.wpar_stats[index])
        actual=bytes(self.cpu.mem_read(INPUT,4096))
        if actual!=expected:raise AssertionError(('WPAR stats mismatch',index,actual[:40].hex(),expected[:40].hex()))
        self.guard_cursor()
        # 214bb0 consumes 530 meaningful bits (66 complete bytes plus two bits).
        cursor=struct.unpack('<2I',self.cpu.mem_read(CURSOR,8))
        if cursor!=(66,2):raise AssertionError(('WPAR cursor mismatch',cursor))
        return hashlib.sha256(actual).hexdigest()


def crew_fixture(data,sequence,number,crew):
    pages=fixture(data,sequence,number);profile=pages[1]
    if len(crew)>15 or any(not 0<=identifier<68 for identifier in crew):raise ValueError('invalid crew')
    profile[0x1535:0x1544]=bytes(crew).ljust(15,b'\xff')
    for slot in range(1,len(crew)+1):
        write(profile,0x90+slot*28,100.0+slot*.25,'f')
        write(profile,0x8c+slot*28,(0,13.5,99,150)[number%4],'f')
        for limb in range(5):write(profile,0x94+slot*28+limb*4,(-10,0,33.3,49.9,100)[limb],'f')
    return pages


def run(args):
    out=private_output(args.work);out.mkdir(parents=True,exist_ok=True)
    oracle=CrewRewardOracle(args.elf,args.names.read_bytes(),args.data.read_bytes())
    stats=[oracle.stats(index) for index in range(len(oracle.wpar_stats))]
    for index in reversed(range(len(stats))):
        if oracle.stats(index)!=stats[index]:raise AssertionError('reverse stats differ')
    print('all WPAR stat records passed',flush=True)
    template=bytearray(4096);reset_story(template);data=template[0x210:0x324]
    health=[]
    for identifier in range(68):
        for number in range(4):
            for complete in (False,True):
                before=crew_fixture(data,123,number,[identifier]);expected=list(map(bytearray,before))
                restore_health(expected[1],complete=complete,roster_stats=oracle.tables.roster_stats)
                result=oracle.compare(before,0,0x313c0 if complete else 0x3113c,tuple(map(bytes,expected)))
                health.append(dict(identifier=identifier,fixture=number,complete=complete,**result))
        if identifier%10==0:print('crew',identifier,'passed',flush=True)
    rows=[]
    # Representative real sequence records cover each distinct reward control
    # tuple. Keep complete recipient recovery while varying crew length.
    selected={}
    for path in sorted(args.sequences.glob('se*.bin')):
        raw=path.read_bytes()
        key=tuple(read(raw,at-0x210) for at in (0x2d0,0x2e0,0x2f8,0x308,0x30c,0x310,0x314,0x318))
        selected.setdefault(key,path)
    crews=([0],[67],[3,17,41],list(range(15)))
    for path in selected.values():
        for number,crew in enumerate(crews):
            for result in (0,1):
                before=crew_fixture(path.read_bytes(),int(path.stem[2:]),number,crew)
                value=oracle.compare(before,result)
                if value!=oracle.compare(before,result):raise AssertionError('crew reward repeat differs')
                rows.append(dict(file=path.name,crew=crew,result=result,**value))
        print(path.name,'complete crew reward passed',flush=True)
    report=dict(wpar_records=len(stats),stat_calls=2*len(stats),roster_ids=68,health_calls=len(health),
                representative_sequences=len(selected),reward_calls=2*len(rows),
                stats_digest=hashlib.sha256(''.join(stats).encode()).hexdigest(),
                health_digest=hashlib.sha256(json.dumps(health,sort_keys=True).encode()).hexdigest(),
                reward_digest=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest(),
                limits=['Synthetic crew/profile state; no equipped accessories, fights, native UI or saves.',
                        'Representative control tuples, not all events crossed with every crew.'])
    for name,value in (('result',report),('stats',stats),('health',health),('rewards',rows),('mapping',oracle.roster_mapping)):
        (out/(name+'.json')).write_text(json.dumps(value,indent=2)+'\n')
    return report


def run_initialization(args):
    if args.profiles is None: raise ValueError('--only-initialization requires --profiles')
    out = private_output(args.work); out.mkdir(parents=True, exist_ok=True)
    oracle = CrewRewardOracle(args.elf, args.names.read_bytes(), args.data.read_bytes())
    rows = []
    for area in range(5):
        for pattern in (0, 0x5a, 0xa5, 255):
            profile = bytearray((args.profiles/f'area{area}-style0.bin').read_bytes()[:8192])
            profile[0x1535:0x1544] = bytes([pattern])*15
            profile[0xa8:0x24c] = bytes([pattern])*(0x24c-0xa8)
            for repeat in range(2):
                rows.append(dict(area=area, pattern=pattern, repeat=repeat,
                                 **oracle.initialize_crew(bytes(profile))))
    report = dict(original_calls=len(rows),
                  digest=hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
                  limits=['Caller-supplied initialization boundary; no UI or campaign dispatch executed.'])
    for name, value in (('result', report), ('samples', rows)):
        (out/(name+'.json')).write_text(json.dumps(value, indent=2)+'\n')
    return report


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','names','data','sequences','work'):ap.add_argument('--'+name,type=Path,required=True)
    ap.add_argument('--profiles',type=Path)
    ap.add_argument('--only-initialization',action='store_true')
    args=ap.parse_args()
    print(json.dumps((run_initialization if args.only_initialization else run)(args),indent=2))
