#!/usr/bin/env python3
"""Compare packed move readers with original PSP routines in isolated memory.

Requires pyelftools and Unicorn. The only adapted callee is animation duration
for synthetic selector cases; decoding, table initialization and lookup run the
original instructions. This is not a PSP boot, combat replay or Xbox integration.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

from djtt_animation import private_output
from djtt_move_metadata import candidate_paths, decode_mapp, decode_waza, tables

BOOT_SHA = '27c28efcc59327c1cd9ccc84a0d7d8e2356002b7026cfa130a43d944efb4b27a'
DATA_SHA = '38b3a2d9ba9269f90cea453b375e176d675977929e207eb357df0f5963a44ca3'
CODE_RANGES = ((0x1c4e4,0x1c4f4), (0x1386c4,0x1386e0), (0x138ef0,0x138ef4),
    (0x2122f4,0x212758), (0x2132dc,0x214820), (0x223c40,0x223da0),
    (0x22cd68,0x22d130), (0x24cac0,0x24ce34), (0x29a008,0x29a03c))
CODE_BASE, GLOBAL_BASE = 0x1000000, 0x2000000
INPUT, OUTPUT, STACK, STOP = 0x3000000, 0x3010000, 0x400f000, 0x5000000
TABLE, FIGHTERS, CURSOR = GLOBAL_BASE+0x4acf8, GLOBAL_BASE+0x480f0, GLOBAL_BASE+0x797c


def relocate_word(word, kind, base):
    """PSP PRX relocation for this oracle's deliberately 64-KiB-aligned bases."""
    if base & 65535:
        raise ValueError('oracle bases must be 64-KiB aligned')
    if kind == 2:
        return (word + base) & 0xffffffff
    if kind == 4:
        return (word & 0xfc000000) | (((word & 0x3ffffff) + (base >> 2)) & 0x3ffffff)
    if kind == 5:
        return (word & 0xffff0000) | (((word & 65535) + (base >> 16)) & 65535)
    if kind == 6:
        return word
    raise ValueError('unsupported PSP relocation')


class PSPMoveOracle:
    def __init__(self, elf_path):
        from elftools.elf.elffile import ELFFile
        from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS32, UC_MODE_LITTLE_ENDIAN
        from unicorn import UC_HOOK_BLOCK, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
        from unicorn import mips_const as reg
        self.reg = reg
        if hashlib.sha256(elf_path.read_bytes()).hexdigest() != BOOT_SHA:
            raise ValueError('requires the audited PSP executable')
        self.cpu = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 | UC_MODE_LITTLE_ENDIAN)
        bases = [CODE_BASE, GLOBAL_BASE]
        self.relocations = Counter()
        with elf_path.open('rb') as stream:
            elf = ELFFile(stream)
            segments = [s for s in elf.iter_segments() if s['p_type'] == 'PT_LOAD']
            if len(segments) != 2:
                raise ValueError('unexpected PSP segments')
            blobs = [bytearray(s.data()) for s in segments]
            for section in elf.iter_sections():
                if section['sh_type'] != 0x700000a0:
                    continue
                for offset, info in struct.iter_unpack('<II', section.data()):
                    kind, target, source = info & 255, (info >> 8) & 255, (info >> 16) & 255
                    if target >= 2 or source >= 2 or offset + 4 > len(blobs[target]):
                        raise ValueError('relocation outside supported segment')
                    word = struct.unpack_from('<I', blobs[target], offset)[0]
                    struct.pack_into('<I', blobs[target], offset, relocate_word(word,kind,bases[source]))
                    self.relocations[kind] += 1
            for base, segment, blob in zip(bases, segments, blobs):
                self.cpu.mem_map(base, (segment['p_memsz'] + 4095) & ~4095)
                self.cpu.mem_write(base, bytes(blob))
        self.cpu.mem_map(INPUT,0x200000)
        self.cpu.mem_map(0x4000000,0x10000)
        self.cpu.mem_map(STOP,0x1000)
        self.allowed_writes = []
        self.input_length = None
        self.duration_calls = []
        self.allow_duration_adapter = False
        self.cpu.hook_add(UC_HOOK_BLOCK,self._block)
        self.memory_write_hook = self.cpu.hook_add(UC_HOOK_MEM_WRITE,self._write)
        self.input_read_hook = self.cpu.hook_add(UC_HOOK_MEM_READ,self._read)
        self.cpu.hook_add(UC_HOOK_CODE,self._duration,
                          begin=CODE_BASE+0x138ef0,end=CODE_BASE+0x138ef0)

    def _block(self, cpu, address, size, user):
        rva = address - CODE_BASE
        if rva == 0x138ef0 and self.allow_duration_adapter:
            return  # Entry hook returns before any duration-subsystem instruction executes.
        if not any(start <= rva and rva + size <= end for start,end in CODE_RANGES):
            raise AssertionError(f'execution outside audited functions: {address:#x}+{size:#x}')

    def _write(self, cpu, access, address, size, value, user):
        ranges = [(STACK-0x1000,STACK), (CURSOR,CURSOR+8)] + self.allowed_writes
        if not any(start <= address and address + size <= end for start,end in ranges):
            raise AssertionError(f'unexpected guest write: {address:#x}+{size}')

    def _read(self, cpu, access, address, size, value, user):
        if self.input_length is not None and INPUT <= address < OUTPUT:
            if address + size > INPUT + self.input_length:
                raise AssertionError('original decoder read beyond the record')

    def _duration(self, cpu, address, size, user):
        if not self.allow_duration_adapter:
            raise AssertionError('unexpected animation-duration boundary')
        r = self.reg
        self.duration_calls.append([cpu.reg_read(x) for x in (r.UC_MIPS_REG_A0,r.UC_MIPS_REG_A1,r.UC_MIPS_REG_A2)])
        cpu.reg_write(r.UC_MIPS_REG_F0,struct.unpack('<I',struct.pack('<f',64))[0])
        cpu.reg_write(r.UC_MIPS_REG_PC,cpu.reg_read(r.UC_MIPS_REG_RA))

    def call(self, rva, args):
        r = self.reg
        for index in range(1,32):
            self.cpu.reg_write(r.UC_MIPS_REG_0+index,0)
        for register,value in zip((r.UC_MIPS_REG_A0,r.UC_MIPS_REG_A1,r.UC_MIPS_REG_A2,r.UC_MIPS_REG_A3),args):
            self.cpu.reg_write(register,value)
        self.cpu.reg_write(r.UC_MIPS_REG_SP,STACK)
        self.cpu.reg_write(r.UC_MIPS_REG_RA,STOP)
        self.cpu.emu_start(CODE_BASE+rva,STOP,count=100000)
        if self.cpu.reg_read(r.UC_MIPS_REG_PC) != STOP or self.cpu.reg_read(r.UC_MIPS_REG_SP) != STACK:
            raise AssertionError('original routine did not return and restore stack')

    def decode(self, rva, record, duration=64):
        size = 212 if rva == 0x213abc else 68
        self.cpu.mem_write(INPUT,record)
        self.cpu.mem_write(OUTPUT,b'\xaa'*(size+16))
        self.input_length = len(record)
        self.allowed_writes = [(OUTPUT,OUTPUT+size)]
        self.call(rva,[OUTPUT,INPUT,duration])
        if bytes(self.cpu.mem_read(OUTPUT+size,16)) != b'\xaa'*16:
            raise AssertionError('output guard overwritten')
        return bytes(self.cpu.mem_read(OUTPUT,size))

    def word(self, address):
        return struct.unpack('<I',self.cpu.mem_read(address,4))[0]

    def put(self, address, *values):
        self.cpu.mem_write(address,struct.pack('<'+'I'*len(values),*values))


def run(elf_path, data_path):
    data = data_path.read_bytes()
    if hashlib.sha256(data).hexdigest() != DATA_SHA:
        raise ValueError('requires audited main_all.dat')
    parts, groups, profiles = tables(data)
    oracle = PSPMoveOracle(elf_path)
    counts, digest = Counter(), hashlib.sha256()
    for group in groups:
        for _,record in group['moves']:
            expected,_ = decode_waza(record,INPUT)
            actual = oracle.decode(0x213500,record)
            if actual != expected:
                raise AssertionError('WAZA original/reference mismatch')
            counts['waza'] += 1
            digest.update(actual)
        for _,record in group['motions']:
            for duration in (0,64,146):
                expected,_ = decode_mapp(record,duration,INPUT)
                actual = oracle.decode(0x213abc,record,duration)
                if actual != expected:
                    raise AssertionError('MAPP original/reference mismatch')
                counts['mapp'] += 1
                digest.update(actual)
    oracle.input_length = None
    oracle.cpu.mem_write(INPUT,data)
    oracle.put(CODE_BASE+0x2cc264,INPUT)
    oracle.allowed_writes = [(TABLE,TABLE+0x9c+36*len(profiles))]
    oracle.call(0x2122f4,[])
    pointer_checks = 0
    for group_index,group in enumerate(groups):
        header = TABLE+group_index*0x44
        waza_offset = parts[group_index*3][0]
        count = len(group['moves'])
        expected = {8:count,12:INPUT+waza_offset+12,16:len(group['auxiliary']),
            20:INPUT+waza_offset+16+4*count,
            24:INPUT+waza_offset+8+group['moves'][0][0]}
        for table_offset,part_index in ((0x1c,group_index*3+1),(0x30,group_index*3+2)):
            offset,_,payload = parts[part_index]
            count = struct.unpack_from('<I',payload)[0]
            expected.update({table_offset+8:count,table_offset+12:INPUT+offset+12,
                             table_offset+16:INPUT+offset+12+4*count})
        for offset,value in expected.items():
            if oracle.word(header+offset) != value:
                raise AssertionError('original loader table mismatch')
            pointer_checks += 1
    for profile in range(len(profiles)):
        base = INPUT+parts[8+profile*2][0]+8
        for offset,relative in ((20,0),(24,300),(28,450),(32,600)):
            if oracle.word(TABLE+0x9c+profile*36+offset) != base+relative:
                raise AssertionError('original WWAZ pointer mismatch')
            pointer_checks += 1
    paths = candidate_paths(data)
    if len(paths) != 15:
        raise AssertionError('candidate path census changed')
    oracle.allowed_writes = [(FIGHTERS,FIGHTERS+2*0x15f0)]
    oracle.allow_duration_adapter = True
    selector_rows = []
    for path in paths:
        for owner in (0,1):
            oracle.cpu.mem_write(FIGHTERS,b'\0'*(2*0x15f0))
            for actor in (0,1):
                oracle.put(FIGHTERS+actor*0x15f0+0x18,actor,path['profile'] if actor==owner else 2)
            source = FIGHTERS+owner*0x15f0
            oracle.call(0x24cac0,[source,source,path['slot']])
            if oracle.word(source+0x1384) != path['waza']:
                raise AssertionError('move slot did not resolve candidate WAZA')
            selector = oracle.word(source+0x13e4)
            if selector != owner*1000+path['primary_selector']:
                raise AssertionError('owner-qualified motion selector mismatch')
            for role in (0,1):
                recipient = owner if role==0 else 1-owner
                fighter = FIGHTERS+recipient*0x15f0
                oracle.call(0x22cd68,[fighter,selector+role,14])
                ordinal = oracle.word(fighter+0x7c)
                if ordinal != path['mapp_ordinals'][role]:
                    raise AssertionError('paired MAPP selector mismatch')
                _,record = groups[0]['motions'][ordinal]
                expected,_ = decode_mapp(record,64,INPUT+parts[1][0]+8+groups[0]['motions'][ordinal][0])
                # The caller supplies a fallback clock for a disabled timing field at +0x3c.
                expected = bytearray(expected)
                if struct.unpack_from('<I',expected,0x3c)[0] == 2047:
                    struct.pack_into('<I',expected,0x3c,64)
                if bytes(oracle.cpu.mem_read(fighter+0x2c4,212)) != expected:
                    raise AssertionError('selector-installed MAPP differs from reader')
                args = oracle.duration_calls[-1]
                if args != [recipient,1,selector+role]:
                    raise AssertionError('unexpected duration adapter arguments')
                selector_rows.append(dict(profile=path['profile'],owner=owner,recipient=recipient,
                    role=role,selector=selector+role,mapp=ordinal,duration_adapter_args=args))
    return dict(boot_sha256=BOOT_SHA,data_sha256=DATA_SHA,decoder_calls=dict(counts),
        result_sha256=digest.hexdigest(),loader_value_checks=pointer_checks,
        candidate_paths=len(paths),selector_cases=len(selector_rows),selectors=selector_rows,
        relocation_counts=dict(oracle.relocations),execution_write_and_record_read_guard_failures=0,
        limits=['Original MIPS instructions, not newly recompiled native routines.',
                'Synthetic fighter objects; no live PSP combat or Xbox integration.',
                'Duration lookup is explicitly adapted to 64 asset units in selector cases.',
                'Actual input reachability, damage, contacts and recovery remain unqualified.'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--elf',type=Path,required=True)
    parser.add_argument('--data',type=Path,required=True)
    parser.add_argument('--work',type=Path,required=True)
    args = parser.parse_args()
    work = private_output(args.work)
    work.mkdir(parents=True,exist_ok=True)
    result = run(args.elf,args.data)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({key:value for key,value in result.items() if key!='selectors'},indent=2))


if __name__ == '__main__':
    main()
