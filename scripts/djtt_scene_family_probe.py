#!/usr/bin/env python3
"""Census guarded original mixed-scene dispatch; admit no native events.

Terminal cursors and inherited results are synthetic. This checks caller
families, not whether a real campaign can reach those cursors/outcomes.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

from djtt_animation import private_output
from djtt_move_probe import CODE_BASE,STOP
from djtt_story import advance_story_pages,event_dialogue
from djtt_story_campaign import digest,json_bytes,read_checkpoint
from djtt_story_milestones import milestone_notifications
from djtt_story_rewards import read,write
from djtt_story_rewards import apply_rewards
from djtt_story_crew_probe import CrewRewardOracle
from djtt_story_initialization import initialize_crew
from djtt_story_scene_probe import SceneCloseOracle,OBJECT

CORPUS_SHA='a6a3ade79a2ee66dd6010f8f971666ac86e8e3666d2084de13bcc88b0113d130'


class FamilyOracle(SceneCloseOracle):
    def __init__(self,*args):
        self.targets=set();self.reached=None;self.seen=set();self.object_reads=set()
        super().__init__(*args)
        from unicorn import UC_HOOK_MEM_READ
        self.object_read_hook=self.cpu.hook_add(UC_HOOK_MEM_READ,self._object_read,begin=OBJECT,end=OBJECT+4095)

    def _object_read(self,cpu,access,address,size,value,user):
        self.object_reads.add((address-OBJECT,size))

    def _stop(self,cpu,address,size,user):
        if address in self.targets:self.reached=address;cpu.emu_stop()

    def _block(self,cpu,address,size,user):
        self.seen.add(address-CODE_BASE)
        if address in self.targets:return
        relative=address-CODE_BASE
        if 0x7fe20<=relative and relative+size<=0x8002c:return
        super()._block(cpu,address,size,user)

    def dispatch_family(self,pages,flags,*,entry=0x7fe20,expected=None,reset_object=True):
        if expected is None:
            s,p,u,f=pages;_,s,p=advance_story_pages(s,p,flags);_,s,p=milestone_notifications(s,p)
            expected=(s,p,u,f)
        if reset_object:self.cpu.mem_write(OBJECT,b'\xa5'*4096)
        self._begin(pages,flags);self.targets={CODE_BASE+0x47c14,CODE_BASE+0x133ff4};self.reached=None
        self.cpu.emu_start(CODE_BASE+entry,STOP,count=300000)
        if self.reached is None:raise AssertionError('caller did not reach a bounded dispatch target')
        proof=dict(boundary=hex(self.reached-CODE_BASE),**self._check(expected,flags))
        if self.reached==CODE_BASE+0x47c14:
            proof['queue']=[hex(self.cpu.reg_read(self.reg.UC_MIPS_REG_A0)-CODE_BASE),
                hex(self.cpu.reg_read(self.reg.UC_MIPS_REG_A1)-CODE_BASE),self.cpu.reg_read(self.reg.UC_MIPS_REG_A2)]
        return proof,expected

    def initialize_notification(self,pages,flags,identifier):
        s,p,u,f=pages;expected=bytearray(s);expected[0x202]=1
        self.cpu.mem_write(OBJECT,b'\xa5'*4096);object_expected=bytearray(b'\xa5'*4096);write(object_expected,4,identifier)
        self.targets=set();self.reached=None
        proof=self.compare(pages,flags,0xb7a74,(bytes(expected),p,u,f))
        if bytes(self.cpu.mem_read(OBJECT,4096))!=object_expected:
            raise AssertionError('notification changed its object beyond the identifier')
        return proof,(bytes(expected),p,u,f)


class CompleteFamilyOracle(CrewRewardOracle,FamilyOracle):
    """Continue the original notification callback after its reward callee."""
    def _block(self,cpu,address,size,user):
        relative=address-CODE_BASE
        # Inspected post-reward tail: load125a64/125b4c and queue argument0.
        # Stop at47c14; neither its allocator nor the callback epilogue runs.
        if 0xb7cf8<=relative and relative+size<=0xb7d68:
            self.seen.add(relative);return
        # Inspected phase0 predicate. Stop before the original recruitment queue;
        # observing that queue does not execute or qualify roster selection.
        if 0x130b0c<=relative and relative+size<=0x130b5c:
            self.seen.add(relative);return
        # Inspected four-instruction setter: profile+46 = a0.
        if 0x2e8b8<=relative and relative+size<=0x2e8c8:
            self.seen.add(relative);return
        super()._block(cpu,address,size,user)

    def finish_notification(self,pages,flags):
        expected=apply_rewards(*pages,flags,self.tables)
        self.targets={CODE_BASE+0x47c14};self.reached=None
        self.cpu.emu_start(CODE_BASE+0x133ff4,STOP,count=self.instruction_limit)
        if self.reached is None:raise AssertionError('notification callback did not reach the next UI queue')
        self.guard_cursor()
        proof=self._check(expected,flags)
        proof['queue']=[hex(self.cpu.reg_read(self.reg.UC_MIPS_REG_A0)-CODE_BASE),
            hex(self.cpu.reg_read(self.reg.UC_MIPS_REG_A1)-CODE_BASE),self.cpu.reg_read(self.reg.UC_MIPS_REG_A2)]
        return proof


def context(checkpoint,data,sequence):
    s,p=bytearray(checkpoint.state),bytearray(checkpoint.profile)
    s[0x210:0x324]=data;write(s,0,sequence);write(s,0x1f4,data[9]-1)
    s[0x1f8]=0;write(s,0x1fc,-1);s[0x200:0x203]=bytes(3)
    p[0x44:0x46]=bytes((66,66));p[0x46]=1;p[0x47]=0;write(p,0x14,23,'H')
    if 21<=sequence<=25 and data[9]==1 and read(data,12)==0:
        p[0xd]=sequence-21;p[0x1535:0x1544]=b'\xff'*15
        for slot in range(1,16):
            for offset,value in ((0,11.+slot),(4,99.+slot),*[(8+4*i,23.+i)for i in range(5)]):
                write(p,0x8c+28*slot+offset,value,'f')
    return bytes(s),bytes(p),checkpoint.unlocks,checkpoint.frontend


def run(args):
    root=private_output(args.work);root.mkdir(parents=True,exist_ok=False)
    checkpoint=read_checkpoint(args.checkpoint);assets=args.assets/'maestro'
    files=sorted((assets/'arisedata').glob('se[0-9][0-9][0-9][0-9].bin'))
    if len(files)!=1270:raise ValueError('requires the complete1270-record audited SE corpus')
    corpus=digest(json_bytes([dict(file=p.name.lower(),sha256=digest(p.read_bytes()))for p in files]))
    if corpus!=CORPUS_SHA:raise ValueError('SE corpus differs from the audited dump')
    names=(assets/'fightername.xml').read_bytes()
    oracle=(CompleteFamilyOracle(args.elf,names,(args.assets/'main_all.dat').read_bytes())
        if args.follow_reward_callback or args.include_phase_exit else FamilyOracle(args.elf,names))
    rows=[];repeats=[];representatives={}
    for path in files:
        data=path.read_bytes()
        if len(data)!=276:raise ValueError('unexpected SE record size')
        count=data[9]
        sequence=int(path.stem[2:]);identifier=read(data,228,'h')
        mixed=(count in (2,3) and read(data,12)==1 and read(data,12+60*(count-1))==0)
        phase_exit=(args.include_phase_exit and 21<=sequence<=25 and count==1 and read(data,12)==0)
        if not mixed and not phase_exit:continue
        event=read(data,26+60*(count-1),'h');event_path=assets/f'eventdata/EV{event:04d}.bin'
        event_data=event_path.read_bytes();page_count=len(event_dialogue(event_data)['pages'])
        for flags in (0,1):
            pages=context(checkpoint,data,sequence)
            row=dict(sequence=sequence,stages=count,notification=identifier,flags=flags,se_sha256=digest(data),
                event=event,event_sha256=digest(event_data),dialogue_pages=page_count)
            try:
                proof,after=oracle.dispatch_family(pages,flags)
                row.update(status='passed',proof=proof);repeats.append((pages,flags,proof))
                representatives.setdefault((identifier,flags,sequence if phase_exit else -1),(after,sequence))
            except Exception as error:row.update(status='refused',error=type(error).__name__+': '+str(error))
            rows.append(row)
    for pages,flags,expected in reversed(repeats):
        actual,_=oracle.dispatch_family(pages,flags)
        if actual!=expected:raise AssertionError('reverse caller reuse differs')
    controls=[]
    for (identifier,flags,_),(pages,sequence) in sorted(representatives.items()):
        if identifier<0:continue
        row=dict(sequence=sequence,notification=identifier,flags=flags)
        try:
            proof,after=oracle.initialize_notification(pages,flags,identifier)
            row['initialization']=proof
            before_reward=after
            if identifier==6 and sequence==pages[1][0xd]+21:
                s,p,u,f=after;p=bytearray(p);p[0x46]=0
                p=initialize_crew(p,oracle.roster_cores,oracle.wpar_stats)
                before_reward=(s,p,u,f)
                row['phase_exit']=dict(starting_area=pages[1][0xd],phase_after=p[0x46],
                    initial_crew=list(p[0x1535:0x1544]))
            dispatched,_=oracle.dispatch_family(after,flags,entry=0xb7b7c,expected=before_reward,reset_object=False)
            row.update(status='passed',after_confirmation=dispatched)
            if args.follow_reward_callback:row['complete_callback']=oracle.finish_notification(before_reward,flags)
        except Exception as error:row.update(status='refused',error=type(error).__name__+': '+str(error))
        controls.append(row)
    summary=dict(schema='djtt-mixed-scene-family-probe-1',
        scope='Forced final kind0 cursors, synthetic profile context and inherited flags; no reachability, native admission, UI queue or played-fight claim.',
        profile_context=dict(fights=23,progress=66,previous_progress=66,mode=1,counter=0),
        checkpoint_sha256=digest(args.checkpoint.read_bytes()),elf_sha256=digest(args.elf.read_bytes()),names_sha256=digest(names),
        corpus_sha256=corpus,
        records=len(rows)//2,cases=len(rows),reverse_reuse_identical=True,
        results=dict(Counter(r['status']for r in rows)),notification_cases=dict(Counter(r['notification']for r in rows)),
        dialogue_page_counts=dict(Counter(r['dialogue_pages']for r in rows if r['flags']==0)),
        distinct_event_ids=len({r['event']for r in rows}),
        distinct_event_contents=len({r['event_sha256']for r in rows}),
        controls=controls,object_reads=sorted(oracle.object_reads),native_launches=0,
        complete_callback_requested=args.follow_reward_callback)
    if args.include_phase_exit:summary['phase_exit_context']='SE21..25 use their matching starting area, empty crew and synthetic health canaries before the original phase/crew transition.'
    for name,value in [('result',summary),('rows',rows),('blocks',sorted(oracle.seen))]:
        (root/(name+'.json')).write_bytes(json_bytes(value))
    return summary


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','assets','checkpoint','work'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--follow-reward-callback',action='store_true',help='Execute complete crew rewards and the remainder of each representative notification callback')
    p.add_argument('--include-phase-exit',action='store_true',help='Also check scene-only SE21..25, notification6 and original phase/crew initialization')
    result=run(p.parse_args());print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['results'].get('refused',0)==0 and all(r['status']=='passed'for r in result['controls']) else 1)
