#!/usr/bin/env python3
"""Qualify original ready-resource SE loading and automatic dispatch fragments.

The resource context is synthetic and already loaded. No filesystem, async
callback, UI or special combat implementation is claimed. All executed callees
are original instructions; unexpected branches or memory accesses refuse.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from djtt_animation import private_output
from djtt_move_probe import PSPMoveOracle,CODE_BASE,GLOBAL_BASE,INPUT,STACK,STOP,BOOT_SHA

STATE,CONTEXT,CONTROL,PAYLOAD=INPUT,INPUT+0x2000,INPUT+0x3000,INPUT+0x5000-276


class SequenceLoadOracle(PSPMoveOracle):
    def __init__(self,elf):
        super().__init__(elf)
        from unicorn import UC_PROT_NONE,UC_PROT_READ,UC_PROT_WRITE,UC_PROT_EXEC,UC_HOOK_CODE
        self.cpu.hook_del(self.input_read_hook)
        self.allowed_writes=[]
        for low,high,_ in self.cpu.mem_regions():
            self.cpu.mem_protect(low,high-low+1,UC_PROT_READ|(UC_PROT_EXEC if low in (CODE_BASE,STOP) else 0))
        self.cpu.mem_protect(INPUT,0x200000,UC_PROT_NONE)
        for at in (STATE,CONTEXT,CONTROL):
            self.cpu.mem_protect(at,4096,UC_PROT_READ|UC_PROT_WRITE)
        self.cpu.mem_protect(INPUT+0x4000,4096,UC_PROT_READ)
        self.cpu.mem_protect(0x4000000,0x10000,UC_PROT_NONE)
        self.cpu.mem_protect(STACK-0x1000,4096,UC_PROT_READ|UC_PROT_WRITE)
        self.put(GLOBAL_BASE+0xfac,STATE,CONTROL)
        self.blocks=set()
        self.cpu.hook_add(UC_HOOK_CODE,lambda cpu,*_:cpu.emu_stop(),
                          begin=CODE_BASE+0x133250,end=CODE_BASE+0x133250)

    def _block(self,cpu,address,size,user):
        rva=address-CODE_BASE
        ranges=((0x130430,0x130634),(0x5d90,0x5dcc),(0x5e88,0x5ea8),
                (0x299f34,0x29a008),(0x29a008,0x29a03c),
                (0x132f80,0x132fbc),(0x133250,0x133254))
        if not any(a<=rva and rva+size<=b for a,b in ranges):
            raise AssertionError(f'outside ready-loader closure: {rva:#x}+{size:#x}')
        self.blocks.add(rva)

    def initialize(self,state):
        if len(state)!=4096:raise ValueError('requires full story page')
        state=bytearray(state);struct.pack_into('<I',state,0x20c,CONTEXT)
        self.cpu.mem_write(STATE,bytes(state))
        self.cpu.mem_write(STACK-0x1000,b'\x5a'*4096)
        return state

    def load(self,state,payload,*,phase=1,flags=8):
        if len(payload)!=276 or phase not in (-1,1,2,3) or flags not in (0,8):
            raise ValueError('requires bounded record/ready-state fixture')
        expected=self.initialize(state)
        context=bytearray(b'\xa5'*4096)
        struct.pack_into('<i',context,0,phase)
        struct.pack_into('<I',context,0x64,PAYLOAD)
        struct.pack_into('<I',context,0x74,flags)
        self.cpu.mem_write(CONTEXT,bytes(context))
        self.cpu.mem_write(INPUT+0x4000,b'\xc7'*4096)
        self.cpu.mem_write(PAYLOAD,payload)
        input_before=bytes(self.cpu.mem_read(INPUT+0x4000,4096))
        ready=phase==1 and flags==8
        if ready:
            expected[0x210:0x324]=payload
            struct.pack_into('<i',context,0,2)
        self.allowed_writes=[(STATE+0x210,STATE+0x324),(CONTEXT,CONTEXT+4)]
        self.call(0x130470,[])
        value=self.cpu.reg_read(self.reg.UC_MIPS_REG_V0)
        if value!=int(ready or phase==2):raise AssertionError('original loader return differs')
        if bytes(self.cpu.mem_read(STATE,4096))!=expected:raise AssertionError('original loader story page differs')
        if bytes(self.cpu.mem_read(CONTEXT,4096))!=context:raise AssertionError('original loader context differs')
        if bytes(self.cpu.mem_read(INPUT+0x4000,4096))!=input_before:raise AssertionError('loader changed input record')
        self.check_stack()
        return dict(return_value=value,state_sha256=hashlib.sha256(expected).hexdigest(),
                    context_sha256=hashlib.sha256(context).hexdigest(),phase_after=struct.unpack_from('<i',context)[0])

    def dispatch(self,state,automatic,phase=2):
        if automatic not in (0,1):raise ValueError('bounded automatic flag required')
        expected=self.initialize(state);expected[0x1e8]=automatic
        self.cpu.mem_write(STATE,bytes(expected))
        context=bytearray(b'\xa5'*4096);control=bytearray(b'\xc7'*4096)
        struct.pack_into('<i',control,0,phase)
        self.cpu.mem_write(CONTEXT,bytes(context));self.cpu.mem_write(CONTROL,bytes(control))
        self.allowed_writes=[(CONTEXT,CONTEXT+0x90),(CONTROL,CONTROL+4),(CONTROL+8,CONTROL+9)]
        r=self.reg
        for index in range(1,32):self.cpu.reg_write(r.UC_MIPS_REG_0+index,0)
        # Original caller 132e5c sets s0=1 before this branch. s1/s3 carry
        # the relocated global base; stop before common frontend epilogue.
        for register,value in ((r.UC_MIPS_REG_S0,1),(r.UC_MIPS_REG_S1,GLOBAL_BASE),
                               (r.UC_MIPS_REG_S3,GLOBAL_BASE),(r.UC_MIPS_REG_SP,STACK)):
            self.cpu.reg_write(register,value)
        # Keep Unicorn's until fixed across calls; use an entry hook for the
        # frontend boundary so cached blocks cannot retain a prior stop point.
        self.cpu.emu_start(CODE_BASE+0x132f80,STOP,count=10000)
        if self.cpu.reg_read(r.UC_MIPS_REG_PC)!=CODE_BASE+0x133250 or self.cpu.reg_read(r.UC_MIPS_REG_SP)!=STACK:
            raise AssertionError('automatic dispatch missed boundary/stack')
        if automatic:
            context[:0x90]=b'\0'*0x90;struct.pack_into('<i',control,0,phase+1)
        else:control[8]=1
        if bytes(self.cpu.mem_read(STATE,4096))!=expected:raise AssertionError('dispatch changed story page')
        actual=bytes(self.cpu.mem_read(CONTEXT,4096))
        if actual!=context:
            differences=[(hex(i),a,b) for i,(a,b) in enumerate(zip(actual,context)) if a!=b]
            raise AssertionError(('dispatch context differs',automatic,differences[:16]))
        if bytes(self.cpu.mem_read(CONTROL,4096))!=control:raise AssertionError('dispatch controller differs')
        self.check_stack()
        return dict(automatic=bool(automatic),phase_before=phase,phase_after=struct.unpack_from('<i',control)[0],
                    context_reset=bool(automatic),map_request=control[8] if not automatic else None,
                    state_sha256=hashlib.sha256(expected).hexdigest())

    def check_stack(self):
        if bytes(self.cpu.mem_read(STACK-0x1000,4096-0x100))!=b'\x5a'*(4096-0x100):
            raise AssertionError('loader stack exceeded bounded frame')


def run(args):
    out=private_output(args.work);out.mkdir(parents=True,exist_ok=True)
    oracle=SequenceLoadOracle(args.elf);rows=[]
    state=bytearray(b'\xa5'*4096)
    for path in sorted(args.sequences.glob('se*.bin')):
        payload=path.read_bytes();struct.pack_into('<i',state,0,int(path.stem[2:]))
        result=oracle.load(state,payload)
        # A second poll must not recopy a changed input buffer.
        loaded=bytearray(state);loaded[0x210:0x324]=payload
        again=oracle.load(loaded,bytes(v^255 for v in payload),phase=2)
        rows.append(dict(sequence=int(path.stem[2:]),record_sha256=hashlib.sha256(payload).hexdigest(),
                         ready=result,second_poll=again))
    controls=[dict(phase=p,flags=f,**oracle.load(state,b'\0'*276,phase=p,flags=f))
              for p,f in ((-1,8),(1,0),(2,0),(3,8))]
    dispatch=[oracle.dispatch(state,automatic) for automatic in (0,1)]
    report=dict(schema='djtt-ready-se-loader-original-1',boot_sha256=BOOT_SHA,records=len(rows),
                rows=rows,controls=controls,dispatch=dispatch,blocks=[hex(v) for v in sorted(oracle.blocks)],
                scope='Original ready-resource polling/copy and bounded automatic-vs-map dispatch; synthetic loaded resource, no async file I/O, rendered UI or combat.')
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:report[k] for k in ('schema','records','controls','dispatch','scope')},indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--elf',type=Path,required=True);p.add_argument('--sequences',type=Path,required=True)
    p.add_argument('--work',type=Path,required=True);run(p.parse_args())
