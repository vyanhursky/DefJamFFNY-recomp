#!/usr/bin/env python3
"""Guarded original recruit append/persist/reward tails; synthetic UI boundary.

Full original recruitment initialization/input/render/teardown is NOT claimed.
A retained full-input Unicorn exception is separate from these bounded seams.
"""
import argparse
import json
import struct
from pathlib import Path

from djtt_animation import private_output
from djtt_campaign_recruitment import CANDIDATES,append,selected
from djtt_move_probe import CODE_BASE,STOP
from djtt_scene_family_probe import CompleteFamilyOracle,OBJECT
from djtt_story_campaign import read_checkpoint,json_bytes,digest
from djtt_story_rewards import write,apply_rewards


class RecruitmentOracle(CompleteFamilyOracle):
    def __init__(self,*args):
        super().__init__(*args)
        # Unicorn MIPS: a range-limited READ trace duplicates some branch-target
        # instructions (including the append prologue). This hook only counted
        # UI reads; removing it does not remove page protections or comparisons.
        # Preserve the failure controls privately and use snapshots for this UI.
        self.cpu.hook_del(self.object_read_hook)
        self.sound_calls=[]

    def _block(self,cpu,address,size,user):
        r=address-CODE_BASE
        if address in self.targets:return
        if any(a<=r and r+size<=b for a,b in ((0xb6108,0xb6480),(0xb5ca8,0xb5d04),(0xb49a0,0xb4a38),(0xb4974,0xb4994),(0x30c48,0x30cfc))):return
        super()._block(cpu,address,size,user)

    def offer(self,state,profile):
        # Pinned BOOT hash is checked by the base oracle. Row0 and the eight
        # entries are read from that image, not substituted by a host list.
        if profile[0xd]!=0 or struct.unpack_from('<b',state,0x22c)[0]!=1:
            raise ValueError('only SE635 Bronx recruitment offer is qualified')
        count=self.word(CODE_BASE+0x2cfd30)
        ids=tuple(struct.unpack('<8I',self.cpu.mem_read(CODE_BASE+0x2cfd44,32)))
        if count!=8 or ids!=CANDIDATES:raise ValueError('original recruitment table differs')
        return dict(starting_area=0,venue=1,region=0,count=count,ids=list(ids),
            count_rva='0x2cfd30',ids_rva='0x2cfd44',
            scope='Pinned image table; venue-map row read separately, original UI construction not executed.')

    def persist(self,pages,flags,mask,expected):
        indices=selected(mask);obj=bytearray(b'\xa5'*4096)
        write(obj,0x24,9);write(obj,0xc,OBJECT+0x400);write(obj,0x18,OBJECT+0x500)
        struct.pack_into('<9i',obj,0x400,*CANDIDATES,0)
        obj[0x500:0x509]=bytes(int(i in indices) for i in range(9))
        self.cpu.mem_write(OBJECT,bytes(obj));self.put(CODE_BASE+0x2cfec0,OBJECT)
        self.targets=set();self.reached=None
        proof=self.compare(pages,flags,0xb49a0,expected)
        if bytes(self.cpu.mem_read(OBJECT,4096))!=obj:raise AssertionError('recruit persistence changed UI/guards')
        return proof

    def input_control(self,pages,*,mode=0,cursor=0,mask=0,direction=0,tip=0,existing=3,flags=0,confirmation=1,entry=0xb6108):
        obj=bytearray(4096)
        for at,value in ((4,cursor),(0xc,OBJECT+0x400),(0x10,mode),(0x18,OBJECT+0x500),
                (0x1c,existing),(0x20,flags.bit_count()),(0x24,9),(0x28,-1),(0x40,1),
                (0x8c,OBJECT+0x200),(0x90,OBJECT+0x300),(0x94,confirmation),(0x108,direction),
                (0x144,mask),(0x20c,1),(0x30c,1)):
            write(obj,at,value)
        obj[0xb0]=tip;obj[0x500:0x508]=bytes(int(bool(flags&(1<<i))) for i in range(8))
        self.cpu.mem_write(OBJECT,bytes(obj));self.put(CODE_BASE+0x2cfec0,OBJECT)
        self._begin(pages,1);self.cpu.reg_write(self.reg.UC_MIPS_REG_A0,OBJECT+0x100)
        self.cpu.reg_write(self.reg.UC_MIPS_REG_RA,STOP)
        self.targets={CODE_BASE+at for at in (0xb2240,0xb2420,0xb50ec,0xb60a8,0xb49a0,0x36c68)}
        self.sound_calls=[];start=CODE_BASE+entry
        for _ in range(4):
            self.reached=None;self.cpu.emu_start(start,STOP,count=10000)
            if self.reached!=CODE_BASE+0x36c68:break
            self.sound_calls.append(self.cpu.reg_read(self.reg.UC_MIPS_REG_A0))
            # Explicit side-effect-free sound seam: stop before it executes,
            # resume the inspected caller at its real return address.
            start=self.cpu.reg_read(self.reg.UC_MIPS_REG_RA)
        if self.reached is None and self.cpu.reg_read(self.reg.UC_MIPS_REG_PC)!=STOP:
            raise AssertionError('recruit input did not reach an inspected boundary or return')
        self._check(pages,1)
        after=bytes(self.cpu.mem_read(OBJECT,4096))
        return dict(boundary=hex(self.reached-CODE_BASE) if self.reached is not None else 'returned',mode=struct.unpack_from('<i',after,0x10)[0],
            confirmation=struct.unpack_from('<i',after,0x94)[0],selected_count=struct.unpack_from('<i',after,0x20)[0],
            selected_flags=list(after[0x500:0x508]),warning=after[0xa4],tip=after[0xb0],
            sound_ids=list(self.sound_calls),changed_ui_bytes=[hex(i) for i,(a,b) in enumerate(zip(obj,after)) if a!=b])


def input_controls(oracle,pages):
    rows=[]
    for existing in (3,13,14):
        r=oracle.input_control(pages,cursor=1,mask=0x80,existing=existing)
        permitted=existing<14
        if r['selected_count']!=int(permitted) or r['selected_flags'][0]!=int(permitted) or r['warning']!=int(not permitted):
            raise AssertionError('original recruitment capacity differs')
        rows.append(dict(case='capacity',existing=existing,**r))
    r=oracle.input_control(pages,cursor=1,mask=0x40,flags=1)
    if r['selected_count'] or any(r['selected_flags']):raise AssertionError('original removal differs')
    rows.append(dict(case='remove',**r))
    for mask,mode,expected in ((0x80,0,1),(0,1,2)):
        r=oracle.input_control(pages,mask=mask,mode=mode)
        if r['mode']!=expected:raise AssertionError('zero-selection done/confirmation transition differs')
        rows.append(dict(case='zero-selection-done',**r))
    r=oracle.input_control(pages,mode=2,direction=1)
    if r['confirmation']!=0:raise AssertionError('Yes direction differs')
    rows.append(dict(case='choose-yes',**r))
    for answer,expected in ((0,3),(1,0)):
        r=oracle.input_control(pages,mode=2,mask=0x80,confirmation=answer)
        if r['mode']!=expected or r['confirmation']!=1:raise AssertionError('Yes/No confirmation transition differs')
        rows.append(dict(case='confirm-yes' if not answer else 'confirm-no',**r))
    r=oracle.input_control(pages,mode=3)
    if r['boundary']!='0xb49a0':raise AssertionError('confirmed input did not reach original persistence')
    rows.append(dict(case='confirmed-ready',**r))
    r=oracle.input_control(pages,mask=0x80,tip=1)
    if r['mode'] or r['tip']!=1 or any(r['selected_flags']):raise AssertionError('tip did not gate generic choice')
    rows.append(dict(case='instruction-bypass',**r))
    r=oracle.input_control(pages,mask=0x80,tip=1,entry=0xb5ca8)
    if r['tip'] or r['mode'] or any(r['selected_flags']):raise AssertionError('tip dismissal changed selection')
    rows.append(dict(case='instruction-dismissal',**r))
    return rows


def run(args):
    root=private_output(args.work);root.mkdir(parents=True,exist_ok=False)
    cp=read_checkpoint(args.checkpoint);pages=(cp.state,cp.profile,cp.unlocks,cp.frontend)
    oracle=RecruitmentOracle(args.elf,(args.assets/'maestro/fightername.xml').read_bytes(),(args.assets/'main_all.dat').read_bytes())
    offer=oracle.offer(cp.state,cp.profile);controls=input_controls(oracle,pages);rows=[]
    for flags in (0,1):
        for mask in range(256):
            ids=tuple(CANDIDATES[i] for i in selected(mask))
            p=append(cp.profile,ids,oracle.roster_cores,oracle.wpar_stats);after=(cp.state,p,cp.unlocks,cp.frontend)
            persistence=oracle.persist(pages,flags,mask,after)
            dispatch,_=oracle.dispatch_family(after,flags,entry=0xb4974,expected=after)
            if dispatch['boundary']!='0x133ff4':raise AssertionError('reward dispatch differs')
            completion=oracle.finish_notification(after,flags)
            expected=apply_rewards(*after,flags,oracle.tables)
            if completion['pages_sha256']!=digest(b''.join(expected)):raise AssertionError('completion digest differs')
            rows.append(dict(flags=flags,mask=mask,ids=ids,persistence=persistence,completion=completion))
        print('all256 selections and original rewards passed for inherited result',flags,flush=True)
    # Reusing the same oracle in reverse must not leak append/cursor state.
    for row in reversed(rows):
        ids=row['ids'];p=append(cp.profile,ids,oracle.roster_cores,oracle.wpar_stats)
        if oracle.persist(pages,row['flags'],row['mask'],(cp.state,p,cp.unlocks,cp.frontend))!=row['persistence']:
            raise AssertionError('reverse recruitment persistence differs')
    report=dict(schema='djtt-recruitment-original-probe-1',offer=offer,cases=len(rows),
        persistence_calls=2*len(rows),reward_calls=len(rows),reverse_identical=True,input_controls=controls,
        checkpoint_sha256=digest(args.checkpoint.read_bytes()),rows_sha256=digest(json_bytes(rows)),native_launches=0,
        scope='Synthetic ready UI objects and selected flags. Complete original b49a0/30c48, reward tail and queue. No original UI allocator, input loop, teardown, rendered selection or played compound wins.')
    for name,value in (('result',report),('rows',rows)):(root/(name+'.json')).write_bytes(json_bytes(value))
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','assets','checkpoint','work'):p.add_argument('--'+name,type=Path,required=True)
    print(json.dumps(run(p.parse_args()),indent=2))
