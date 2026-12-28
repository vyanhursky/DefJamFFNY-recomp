#!/usr/bin/env python3
"""Guard original pre-fight event/header/queue seams; inventory source dialogue.

No filesystem/UI callbacks, actual combat or native campaign integration run.
The queue is observed at entry. Reports and source-derived data stay private.
"""
import argparse
import json
from pathlib import Path
import struct
from djtt_animation import private_output
from djtt_prefight_source import event_id,patch_opponent,entry_queue,continuation_queue
from djtt_story import event_dialogue
from djtt_story_campaign import digest,json_bytes,write_once


def inventory(assets):
    root=assets/'maestro';rows=[];unknown=[];events={}
    for path in sorted((root/'arisedata').glob('se*.bin')):
        raw=path.read_bytes();sequence=int(path.stem[2:])
        if len(raw)!=276 or not 0<=raw[9]<=3:raise ValueError('source SE extent/count differs')
        for stage in range(raw[9]):
            at=12+60*stage
            if struct.unpack_from('<i',raw,at)[0]!=1:continue
            event=struct.unpack_from('<h',raw,at+14)[0];file=root/f'eventdata/EV{event:04d}.bin'
            if event<0 or not file.is_file():unknown.append(dict(sequence=sequence,stage=stage,event=event));continue
            if event not in events:
                data=file.read_bytes();parsed=event_dialogue(data)
                events[event]=dict(event=event,event_sha256=digest(data),actors=parsed['header_words'][3:7],
                    pages=len(parsed['pages']),speaker_slots=[p['speaker_slot']for p in parsed['pages']])
            rows.append(dict(sequence=sequence,stage=stage,sequence_sha256=digest(raw),header_word=struct.unpack_from('<i',raw,4)[0],event=event))
    return dict(fight_stages=len(rows)+len(unknown),stages_with_event=len(rows),unique_events=len(events),
        total_pages=sum(v['pages']for v in events.values()),opponent_placeholder_events=sum(100 in v['actors']for v in events.values()),
        zero_page_events=sum(not v['pages']for v in events.values()),unavailable=unknown,rows=rows,events=list(events.values()))


def run(args):
    import djtt_move_probe as p
    from unicorn import UC_HOOK_CODE
    queue=p.CODE_BASE+0x47c14
    p.CODE_RANGES=(*p.CODE_RANGES,(0x7cddc,0x7ce64),(0x7ced8,0x7cf14),
        (0x130838,0x130848),(0x130aa0,0x130ab0),(0x130a1c,0x130a3c),(0x130a80,0x130aa0),
        (0x133678,0x1336c0),(0x80db4,0x80df4),(0x80fd8,0x80fec),(0x7fdbc,0x7fdd4))
    class Oracle(p.PSPMoveOracle):
        def _block(self,cpu,address,size,user):
            if address==queue:return
            super()._block(cpu,address,size,user)
    root=private_output(args.work);root.mkdir(parents=True,exist_ok=False);o=Oracle(args.elf)
    o.cpu.hook_del(o.input_read_hook);o.cpu.hook_add(UC_HOOK_CODE,lambda cpu,*_:cpu.emu_stop(),begin=queue,end=queue)
    state_at,obj,event_at=p.INPUT,p.INPUT+0x2000,p.INPUT+0x3000
    o.put(p.GLOBAL_BASE+0xfac,state_at);o.put(p.CODE_BASE+0x2cecb8,obj);patches=[];selectors=[];queues=[]
    patterns=[(-2,-1,9,17),*(tuple(100 if i==slot else(-2,-1,9,17)[i]for i in range(4))for slot in range(4)),(100,100,-2,100)]
    cases=[(stage,actor,flag,pattern)for stage in range(3)for actor in(-1,0,13,21,55,67)for flag in(0,1,255)for pattern in patterns]
    for reverse,corpus in((False,cases),(True,list(reversed(cases)))):
        for stage,actor,flag,pattern in corpus:
            state=bytearray(b'\xa5'*4096);state[0x219]=3;struct.pack_into('<i',state,0,635);struct.pack_into('<i',state,0x1f4,stage)
            struct.pack_into('<b',state,0x228+60*stage,actor);raw=bytearray(b'\xc7'*6596);struct.pack_into('<4i',raw,12,*pattern)
            objraw=bytearray(b'\xa5'*0x100);objraw[0x34]=flag;struct.pack_into('<I',objraw,0x58,event_at)
            o.cpu.mem_write(state_at,bytes(state));o.cpu.mem_write(obj,bytes(objraw));o.cpu.mem_write(event_at,bytes(raw)+b'\x69'*32)
            o.allowed_writes=[(event_at+12,event_at+28)];o.call(0x7cddc,[]);expected=patch_opponent(bytes(raw),bytes(state),flag)
            if (bytes(o.cpu.mem_read(event_at,6596+32))!=expected+b'\x69'*32 or bytes(o.cpu.mem_read(obj,0x100))!=objraw
                    or bytes(o.cpu.mem_read(state_at,4096))!=state):raise AssertionError('original opponent patch whole pages/guards differ')
            patches.append(dict(stage=stage,opponent=actor,flag=flag,actors=list(pattern),reverse=reverse,after_sha256=digest(expected)))
    cases=[(sequence,stage,event)for sequence in(-1,1,635,640)for stage in range(3)for event in(-1,0,928,1062,1063,1064)]
    for reverse,corpus in((False,cases),(True,list(reversed(cases)))):
        for sequence,stage,event in corpus:
            state=bytearray(b'\xa5'*4096);state[0x219]=3;struct.pack_into('<i',state,0,sequence);struct.pack_into('<i',state,0x1f4,stage);struct.pack_into('<h',state,0x22a+60*stage,event)
            o.cpu.mem_write(state_at,bytes(state));o.allowed_writes=[];o.call(0x7ced8,[])
            if o.cpu.reg_read(o.reg.UC_MIPS_REG_V0)!=(event_id(state)&0xffffffff)or bytes(o.cpu.mem_read(state_at,4096))!=state:
                raise AssertionError('original event selector/read-only page differs')
            selectors.append(dict(sequence=sequence,stage=stage,event=event,reverse=reverse,selected=event_id(state)))
    cases=[('entry',v)for v in(-1,0,1,2)]+[('continuation',v)for v in(0,1)]+[('after-dialogue',0)]
    for reverse,corpus in((False,cases),(True,list(reversed(cases)))):
        for kind,value in corpus:
            state=bytearray(b'\xa5'*4096);struct.pack_into('<i',state,0x214,value);o.cpu.mem_write(state_at,bytes(state));o.allowed_writes=[];r=o.reg
            for i in range(1,32):o.cpu.reg_write(r.UC_MIPS_REG_0+i,0)
            o.cpu.reg_write(r.UC_MIPS_REG_SP,p.STACK);o.cpu.reg_write(r.UC_MIPS_REG_S0,1);o.cpu.reg_write(r.UC_MIPS_REG_V0,value&0xffffffff)
            entry={'entry':0x133678,'continuation':0x80db4,'after-dialogue':0x7fdbc}[kind]
            o.cpu.emu_start(p.CODE_BASE+entry,p.STOP,count=10000)
            actual=tuple(o.cpu.reg_read(v)for v in(r.UC_MIPS_REG_A0,r.UC_MIPS_REG_A1,r.UC_MIPS_REG_A2))
            wanted=entry_queue(value)if kind=='entry'else continuation_queue(value)if kind=='continuation'else(0x1300fc,0x130194,1)
            expected=(p.CODE_BASE+wanted[0],p.CODE_BASE+wanted[1],wanted[2])
            if (o.cpu.reg_read(r.UC_MIPS_REG_PC)!=queue or actual!=expected or o.cpu.reg_read(r.UC_MIPS_REG_SP)!=p.STACK
                    or bytes(o.cpu.mem_read(state_at,4096))!=state):raise AssertionError('original bounded pre-fight queue/read-only page differs')
            queues.append(dict(kind=kind,value=value,reverse=reverse,queue_rvas=list(wanted),state_preserved=True,scope='fragment stopped before original queue; no full caller-return/UI claim'))
    catalog=inventory(args.assets)
    report=dict(schema='djtt-original-prefight-boundaries-1',elf_sha256=digest(args.elf.read_bytes()),opponent_patch_calls=len(patches),
        event_selector_calls=len(selectors),queue_fragments=len(queues),patches=patches,selectors=selectors,queues=queues,inventory=catalog,
        native_launches=0,new_fights=0,new_credit=0,scope='Original pure event/header routines and bounded dispatch fragments; synthetic contexts, no native pre-fight integration or campaign reachability.')
    write_once(root/'result.json',json_bytes(report))
    return dict(verified=True,opponent_patch_calls=len(patches),event_selector_calls=len(selectors),queue_fragments=len(queues),
        inventory={k:v for k,v in catalog.items()if k not in('rows','events','unavailable')},unavailable=len(catalog['unavailable']),native_launches=0,new_credit=0)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in('elf','assets','work'):p.add_argument('--'+key,type=Path,required=True)
    print(json.dumps(run(p.parse_args()),indent=2))
