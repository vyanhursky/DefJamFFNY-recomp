#!/usr/bin/env python3
"""Original fighter offer/allocation and actor commit under guarded UI seams.

The allocator is observed at its real entry and replaced with private guarded
storage. All offer construction/getter/memset and commit instructions are donor
code. No original UI rendering, event pages, combat or campaign reachability.
"""
import argparse
import json
from pathlib import Path
import struct
from djtt_animation import private_output
from djtt_crew_actor import offered_rows,selected_actor,commit_actor
from djtt_recruitment_probe import RecruitmentOracle
from djtt_scene_family_probe import OBJECT
from djtt_move_probe import CODE_BASE,GLOBAL_BASE,STOP,STACK
from djtt_story_campaign import read_checkpoint,json_bytes,digest
from djtt_story_rewards import write

ALLOCATOR=CODE_BASE+0x36c68


class ActorOracle(RecruitmentOracle):
    def __init__(self,*args):
        super().__init__(*args)
        self.put(GLOBAL_BASE+0xf5c,OBJECT)
        self.put(CODE_BASE+0x2d627c,OBJECT+0x800)

    def _block(self,cpu,address,size,user):
        r=address-CODE_BASE
        if address in self.targets:return
        if any(a<=r and r+size<=b for a,b in ((0xaf540,0xaf640),(0xaf990,0xaf9cc),
                (0x30cfc,0x30d98),(0x130b70,0x130bc8))):return
        super()._block(cpu,address,size,user)

    def offer_rows(self,pages):
        rows=offered_rows(pages[1]);obj=bytearray(b'\xa5'*4096)
        write(obj,0x908,ALLOCATOR)
        self.cpu.mem_write(OBJECT,bytes(obj));self._begin(pages,0)
        self.cpu.reg_write(self.reg.UC_MIPS_REG_RA,STOP)
        self.targets={ALLOCATOR};self.reached=None
        self.cpu.emu_start(CODE_BASE+0xaf540,STOP,count=10000)
        r=self.reg
        args=tuple(self.cpu.reg_read(v)for v in (r.UC_MIPS_REG_A0,r.UC_MIPS_REG_A1,r.UC_MIPS_REG_RA))
        if self.reached!=ALLOCATOR or args!=(4*len(rows),0xa0,CODE_BASE+0xaf580):
            raise AssertionError(('fighter-list allocation seam differs',self.reached,args))
        self.cpu.reg_write(r.UC_MIPS_REG_V0,OBJECT+0x400)
        self.targets=set();self.reached=None
        self.cpu.emu_start(args[2],STOP,count=10000)
        if self.cpu.reg_read(r.UC_MIPS_REG_PC)!=STOP or self.cpu.reg_read(r.UC_MIPS_REG_SP)!=STACK:
            raise AssertionError('fighter offer did not return with restored stack')
        write(obj,0xc,OBJECT+0x400);write(obj,0x10,len(rows))
        struct.pack_into('<'+'i'*len(rows),obj,0x400,*rows)
        if bytes(self.cpu.mem_read(OBJECT,4096))!=obj:raise AssertionError('fighter offer UI/list/guard differs')
        proof=self._check(pages,0)
        return dict(rows=list(rows),allocated_bytes=args[0],allocation_tag=args[1],**proof)

    def commit(self,pages,row):
        actor,slot=selected_actor(pages[1],row);rows=offered_rows(pages[1]);obj=bytearray(b'\xa5'*4096)
        write(obj,4,row);write(obj,0xc,OBJECT+0x400);struct.pack_into('<'+'i'*len(rows),obj,0x400,*rows)
        self.cpu.mem_write(OBJECT,bytes(obj));self._begin(pages,0);r=self.reg
        self.cpu.reg_write(r.UC_MIPS_REG_RA,STOP);self.cpu.reg_write(r.UC_MIPS_REG_V0,0x12345678)
        self.targets=set();self.reached=None
        self.cpu.emu_start(CODE_BASE+0xaf990,STOP,count=10000)
        if (self.cpu.reg_read(r.UC_MIPS_REG_PC)!=STOP or self.cpu.reg_read(r.UC_MIPS_REG_SP)!=STACK
                or self.cpu.reg_read(r.UC_MIPS_REG_V0)!=0x12345678
                or self.cpu.reg_read(r.UC_MIPS_REG_A0)!=(0 if not row else actor)):
            raise AssertionError('fighter commit return/register contract differs')
        expected=(commit_actor(pages[0],pages[1],row),*pages[1:])
        proof=self._check(expected,0)
        if bytes(self.cpu.mem_read(OBJECT,4096))!=obj:raise AssertionError('fighter commit changed UI/list guards')
        return dict(row=row,actor=actor,health_slot=slot,
            changed_story_bytes=[hex(i)for i,(a,b)in enumerate(zip(pages[0],expected[0]))if a!=b],**proof)


def run(args):
    root=private_output(args.work);root.mkdir(parents=True,exist_ok=False)
    cp=read_checkpoint(args.checkpoint);record=(args.assets/'maestro/arisedata/se0640.bin').read_bytes()
    if len(record)!=276:raise ValueError('requires complete SE640 source')
    state=bytearray(cp.state);write(state,0,640);write(state,0x1f4,0);state[0x210:0x324]=record
    pages=(bytes(state),cp.profile,cp.unlocks,cp.frontend)
    oracle=ActorOracle(args.elf,(args.assets/'maestro/fightername.xml').read_bytes(),(args.assets/'main_all.dat').read_bytes())
    cases=[];repeats=[]
    for ids in ((),(27,46,57),(27,46,57,21,63),(27,46,57,21,13,18,52,54,55,58,63),
                (27,46,57,21,63,21),tuple(range(14)),tuple(range(15))):
        p=bytearray(cp.profile);p[0x1535:0x1544]=bytes(ids).ljust(15,b'\xff')
        for slot in range(1,len(ids)+1):
            struct.pack_into('<7f',p,0x8c+slot*28,10.+slot,200.+slot,*([25.+slot]*5))
        fixture=(pages[0],bytes(p),*pages[2:]);offer=oracle.offer_rows(fixture)
        commits=[oracle.commit(fixture,row)for row in range(len(ids)+1)]
        cases.append(dict(crew=list(ids),offer=offer,commits=commits));repeats.append((fixture,offer,commits))
    for fixture,offer,commits in reversed(repeats):
        if oracle.offer_rows(fixture)!=offer:raise AssertionError('fighter offer reverse reuse differs')
        for row in reversed(commits):
            if oracle.commit(fixture,row['row'])!=row:raise AssertionError('fighter commit reverse reuse differs')
    report=dict(schema='djtt-original-crew-actor-probe-1',source_se_sha256=digest(record),cases=cases,
        offer_calls=2*len(cases),commit_calls=2*sum(len(x['commits'])for x in cases),reverse_identical=True,
        native_launches=0,scope=__doc__)
    (root/'result.json').write_bytes(json_bytes(report));return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','assets','checkpoint','work'):p.add_argument('--'+name,type=Path,required=True)
    print(json.dumps(run(p.parse_args()),indent=2))
