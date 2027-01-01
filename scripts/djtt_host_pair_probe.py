#!/usr/bin/env python3
"""Original Xbox entry/completion contrast for DJTT's paired submission lead.

Uses synthetic host objects and explicitly mapped continuation flags. No donor
object bytes are installed, and no live move or submission handler is run.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from djtt_animation import private_output
from djtt_xbox_oracle import XboxOracle, XBE_SHA, float_word
from djtt_assets import chunks

FIGHTERS,STRIDE = 0x1100000,0x12e8
RANGES = ((0x1a8050,0x1a809d),(0x1a8ab0,0x1a8bb9),
    (0x1b3b40,0x1b3c98),(0x1b3cd0,0x1b3ce4),(0x1b3cf0,0x1b3ddb),
    (0x1b5450,0x1b54cb),(0x1b5a50,0x1b5aa1),(0x1b5af0,0x1b5bfe))
DATA_SHA = 'f81f89f25d8a7d39a425dc45aead5858be03590873d360d78b65f53e24aa1ed4'
DECODER_RANGES = ((0x1a3530,0x1a38a7),)


class HostPairOracle(XboxOracle):
    def __init__(self, path):
        super().__init__(path)
        self.extra_writes = []
        self.allow_decoders = False
        self.argument_end = self.sp+4
        from unicorn import UC_HOOK_BLOCK, UC_HOOK_MEM_WRITE
        self.cpu.hook_add(UC_HOOK_BLOCK,self._block)
        self.cpu.hook_add(UC_HOOK_MEM_WRITE,self._write)
        # No other active fighters: paired entry's original reference cleanup runs.
        for slot in range(4):
            self.words(0x3b9308+slot*STRIDE,0xffffffff)

    def _block(self,cpu,address,size,user):
        ranges = RANGES + (DECODER_RANGES if self.allow_decoders else ())
        if not any(start<=address and address+size<=end for start,end in ranges):
            raise AssertionError(f'unreviewed host code: {address:#x}+{size:#x}')

    def _write(self,cpu,access,address,size,value,user):
        ranges = [(FIGHTERS,FIGHTERS+2*STRIDE),(self.sp-0x1000,self.argument_end)]+self.extra_writes
        if not any(start<=address and address+size<=end for start,end in ranges):
            raise AssertionError(f'unexpected host write: {address:#x}+{size}')

    def cdecl(self,entry,args):
        from unicorn.x86_const import UC_X86_REG_EAX,UC_X86_REG_EFLAGS
        self.words(self.sp,self.stop,*args)
        self.argument_end = self.sp+4+4*len(args)
        self.cpu.reg_write(self.esp,self.sp)
        self.cpu.reg_write(UC_X86_REG_EFLAGS,2)
        self.cpu.emu_start(entry,self.stop,count=100000)
        if self.cpu.reg_read(self.eip)!=self.stop or self.cpu.reg_read(self.esp)!=self.sp+4:
            raise AssertionError('host cdecl return/stack mismatch')
        return self.cpu.reg_read(UC_X86_REG_EAX)

    def word(self,address):
        return struct.unpack('<I',self.cpu.mem_read(address,4))[0]

    def snapshot(self,source,target):
        return [dict(partner=self.word(f),partner_copy=self.word(f+12),owned_partner=self.word(f+24),
            state=self.word(f+0x30),substate=self.word(f+0x34),time=self.word(f+0x38),
            previous_state=self.word(f+0x3c),previous_substate=self.word(f+0x40),
            partner_state=self.word(f+0xaa8),flags_936=self.cpu.mem_read(f+0x936,1)[0])
            for f in (source,target)]


def host_candidate(oracle, data_path):
    data=data_path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=DATA_SHA:
        raise ValueError('requires audited Xbox main_all.dat')
    parts=list(chunks(data))
    if [tag for _,tag,_ in parts[:6]]!=[b'WAZA',b'FZUI',b'NAME']*2:
        raise ValueError('unexpected host table order')
    waza=parts[0][2]
    stride,count,aux=struct.unpack_from('<3I',waza)
    if (stride,count,aux)!=(32,826,49):
        raise ValueError('unexpected host WAZA header')
    source,destination=0x1000000,0x1200000
    oracle.cpu.mem_write(source,data)
    oracle.allow_decoders=True
    oracle.extra_writes=[(destination,destination+64),(0x3be104,0x3be10c)]
    decoded=[]
    # Entry's referenced WAZA is the submission-phase record, not a motion ID.
    for ordinal in (445,804):
        pointer=source+8+12+4*aux+stride*ordinal
        oracle.cpu.mem_write(destination,b'\xa5'*80)
        oracle.cdecl(0x1a3630,[destination,pointer])
        record=bytes(oracle.cpu.mem_read(destination,64))
        if bytes(oracle.cpu.mem_read(destination+64,16))!=b'\xa5'*16:
            raise AssertionError('host WAZA output guard')
        decoded.append(dict(waza=ordinal,sha256=hashlib.sha256(record).hexdigest(),
            flags_2c=struct.unpack_from('<I',record,44)[0],
            field_3a=struct.unpack_from('<h',record,58)[0],
            field_3c=struct.unpack_from('<h',record,60)[0]))
    if decoded[0]['field_3c']!=804 or decoded[0]['flags_2c']&0x600!=0x400:
        raise AssertionError('host submission lead changed')
    paths=[]
    for profile in range((len(parts)-6)//2):
        payload=parts[7+2*profile][2]
        if len(payload)!=780:
            raise ValueError('host WWAZ extent')
        for slot in range(130):
            packed,selector,fzui=struct.unpack_from('<3H',payload,6*slot)
            if packed&0xfff==445:
                paths.append(dict(profile=profile,slot=slot,selector=selector,fzui=fzui))
    oracle.allow_decoders=False
    oracle.extra_writes=[]
    return dict(data_sha256=DATA_SHA,decoded=decoded,paths=paths,
        limits=['WWAZ profile ordinals are not identified characters.',
                'Entry/hold reference is consumer-backed; animation equality and complete record conversion remain open.'])


def run(path,data_path=None):
    oracle = HostPairOracle(path)
    rows = []
    # Both continuation branches, either fighter as owner, and a positive-time control.
    for owner in (0,1):
        for flag,next_state in ((0x400,0x41),(0x200,0x43)):
            for remaining in (1,0,-0.5):
                oracle.cpu.mem_write(FIGHTERS,bytes(2*STRIDE))
                for slot in (0,1):
                    f = FIGHTERS+slot*STRIDE
                    oracle.words(f+0x30,1,7,float_word(19))
                    oracle.words(f+0x35c,float_word(1))
                source,target = FIGHTERS+owner*STRIDE,FIGHTERS+(1-owner)*STRIDE
                oracle.cdecl(0x1b5a50,[source,0x21,target,0x22])
                entry = oracle.snapshot(source,target)
                for role,(row,partner) in enumerate(zip(entry,(target,source))):
                    expected=dict(partner=partner,partner_copy=partner,owned_partner=0 if role else partner,
                        state=0x21+role,substate=0,time=0,previous_state=1,previous_substate=7,
                        partner_state=0x22-role,flags_936=0x12 if role else 0x16)
                    if row!=expected:
                        raise AssertionError(f'host entry mismatch: {row}')
                oracle.words(source+0xa0,float_word(remaining))
                oracle.words(source+0x318,1)
                oracle.words(source+0xf98,flag)
                result = oracle.cdecl(0x1a8ab0,[source,2,0])
                final = oracle.snapshot(source,target)
                if remaining>0:
                    if final!=entry or result!=0:
                        raise AssertionError('host positive-time control advanced')
                else:
                    if result!=1:
                        raise AssertionError('host completion not consumed')
                    for role,(row,partner) in enumerate(zip(final,(target,source))):
                        expected=dict(partner=partner,partner_copy=partner,owned_partner=0 if role else partner,
                            state=next_state+role,substate=0,time=0,previous_state=0x21+role,previous_substate=0,
                            partner_state=next_state+1-role,flags_936=0x13 if role else 0x17)
                        if row!=expected:
                            raise AssertionError(f'host continuation mismatch: {row}')
                rows.append(dict(owner=owner,flag=flag,remaining=remaining,result=result,entry=entry,final=final))
    candidate=host_candidate(oracle,data_path) if data_path else None
    return dict(xbe_sha256=XBE_SHA,cases=len(rows),rows=rows,host_candidate=candidate,execution_and_write_guard_failures=0,
        limits=['Synthetic host objects and explicitly mapped continuation bits, not converted complete WAZA.',
                'No submission handlers, animation assets, damage or native fight executed.'])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--xbe',type=Path,required=True)
    parser.add_argument('--data',type=Path)
    parser.add_argument('--work',type=Path,required=True)
    args=parser.parse_args()
    work=private_output(args.work)
    work.mkdir(parents=True,exist_ok=True)
    result=run(args.xbe,args.data)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))


if __name__=='__main__':
    main()
