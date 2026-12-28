#!/usr/bin/env python3
"""Compare original donor profile/story constructors, without allocator stubs.

Storage is provided by the harness, as it is by the caller before these
constructors. This does not execute character creation or a retail save load.
"""
import argparse
import hashlib
import json
from pathlib import Path

from djtt_animation import private_output
from djtt_move_probe import PSPMoveOracle, CODE_BASE, GLOBAL_BASE, INPUT, STACK, STOP
from djtt_story_initialization import PROFILE_BYTES, initialize_profile, initialize_story, initialize_area, choose_initial_style
from djtt_story_conditions import venue_groups
from djtt_story_selection_probe import VENUE_SHA

PROFILE, STATE = INPUT, INPUT+0x24000


class InitializationOracle(PSPMoveOracle):
    def __init__(self, elf, venues):
        super().__init__(elf)
        from unicorn import UC_PROT_NONE, UC_PROT_READ, UC_PROT_WRITE, UC_PROT_EXEC
        self.cpu.hook_del(self.input_read_hook)
        self.cpu.hook_del(self.memory_write_hook)
        for low, high, _ in self.cpu.mem_regions():
            self.cpu.mem_protect(low, high-low+1, UC_PROT_READ | (UC_PROT_EXEC if low in (CODE_BASE, STOP) else 0))
        self.cpu.mem_protect(INPUT, 0x200000, UC_PROT_NONE)
        self.cpu.mem_protect(PROFILE, 0x23000, UC_PROT_READ | UC_PROT_WRITE)
        self.cpu.mem_protect(STATE, 0x1000, UC_PROT_READ | UC_PROT_WRITE)
        self.cpu.mem_protect(0x4000000, 0x10000, UC_PROT_NONE)
        self.cpu.mem_protect(STACK-0x6000, 0x6000, UC_PROT_READ | UC_PROT_WRITE)
        self.put(GLOBAL_BASE+0xe00, PROFILE)
        self.put(GLOBAL_BASE+0xfac, STATE)
        if hashlib.sha256(venues).hexdigest() != VENUE_SHA:
            raise ValueError('requires audited venue_id.xml')
        descriptors, xml = INPUT+0x26000, INPUT+0x27000
        self.cpu.mem_protect(descriptors, 0x2000, UC_PROT_READ)
        self.put(CODE_BASE+0x2cd5b0, descriptors)
        self.put(descriptors+8, xml, len(venues))
        self.cpu.mem_write(xml, venues)
        self.groups = venue_groups(venues)
        self.ui, self.actor = INPUT+0x29000, INPUT+0x2b000
        self.cpu.mem_protect(self.ui, 4096, UC_PROT_READ)
        self.cpu.mem_protect(self.actor, 4096, UC_PROT_READ | UC_PROT_WRITE)
        self.put(GLOBAL_BASE+0xf58, self.ui)
        self.put(CODE_BASE+0x2cc1ac, self.actor)
        self.blocks = set()
        common = self.word(CODE_BASE+0x2ccd08)
        empty = self.word(CODE_BASE+0x2ccd0c)
        addresses = {4: self.word(CODE_BASE+0x2cd13c),
                     0x264: CODE_BASE+0x2b3980, 0x26d: CODE_BASE+0x2b398c,
                     0x294: CODE_BASE+0x2b399c, 0x29d: CODE_BASE+0x2b39a8,
                     0x2f4: CODE_BASE+0x2b39b8, 0x2fd: CODE_BASE+0x2b39c4}
        for base in (0x32c, 0x350, 0x378, 0x39c, 0x3c0, 0x3e4, 0x408, 0x42c, 0x454, 0x478):
            addresses[base+8], addresses[base+17] = common, empty
        for at in (0x380, 0x45c): addresses[at] = CODE_BASE+0x2b3944
        addresses[0x3c8] = CODE_BASE+0x2b39d4
        for at in range(0x4f4, 0x4f4+9*17, 17): addresses[at] = empty
        self.strings = {}
        for at, address in addresses.items():
            raw = bytes(self.cpu.mem_read(address, 64))
            if b'\0' not in raw: raise AssertionError('unbounded constructor string')
            self.strings[at] = raw.split(b'\0', 1)[0]

    def _block(self, cpu, address, size, user):
        rva = address-CODE_BASE
        if not any(a <= rva and rva+size <= b for a, b in (
                (0x31a10, 0x31f80), (0x132c74, 0x132e28), (0x2f5c4, 0x2f5d4),
                (0x29a008, 0x29a03c), (0x29a1bc, 0x29a224), (0x299f34, 0x299f74),
                (0x2e7d8, 0x2e8b8), (0x30a68, 0x30a94), (0x43378, 0x4338c),
                (0x3d980, 0x3dd40), (0x6ba0, 0x7894), (0x29a188, 0x29a1bc),
                (0x298adc, 0x298afc), (0x2a08bc, 0x2a0ab8),
                (0x9fe34, 0xa0094), (0xa189c, 0xa1a38), (0x2f218, 0x2f45c),
                (0x21c898, 0x21c944), (0x30a40, 0x30a54), (0x31430, 0x31468),
                (0x1b478, 0x1b488))):
            raise AssertionError(f'outside initialization closure: {rva:#x}+{size}')
        self.blocks.add(rva)

    def initialize(self, pattern):
        if not 0 <= pattern <= 255: raise ValueError('invalid canary byte')
        before = bytes([pattern])*0x1000
        self.cpu.mem_write(PROFILE, bytes([pattern])*0x23000)
        self.cpu.mem_write(STATE, before)
        for entry in (0x31a10, 0x132c74):
            self.cpu.mem_write(STACK-0x1000, b'\x5a'*0x1000)
            for index in range(1, 32): self.cpu.reg_write(self.reg.UC_MIPS_REG_0+index, 0)
            self.cpu.reg_write(self.reg.UC_MIPS_REG_SP, STACK)
            self.cpu.reg_write(self.reg.UC_MIPS_REG_RA, STOP)
            self.cpu.emu_start(CODE_BASE+entry, STOP, count=4000000)
            if self.cpu.reg_read(self.reg.UC_MIPS_REG_PC) != STOP or self.cpu.reg_read(self.reg.UC_MIPS_REG_SP) != STACK:
                raise AssertionError(('constructor did not return/restore stack', hex(entry),
                    hex(self.cpu.reg_read(self.reg.UC_MIPS_REG_PC)), hex(self.cpu.reg_read(self.reg.UC_MIPS_REG_SP))))
            if bytes(self.cpu.mem_read(STACK-0x1000, 64)) != b'\x5a'*64:
                raise AssertionError('constructor stack canary changed')
        profile = bytes(self.cpu.mem_read(PROFILE, PROFILE_BYTES))
        state = bytes(self.cpu.mem_read(STATE, 0x1000))
        for name, actual, expected in (('profile', profile, initialize_profile(self.strings)),
                                        ('story', state, initialize_story(before))):
            if actual != expected:
                raise AssertionError((name, [(hex(i), a, b) for i, (a, b) in enumerate(zip(actual, expected)) if a != b][:30]))
        if bytes(self.cpu.mem_read(PROFILE+PROFILE_BYTES, 0x23000-PROFILE_BYTES)) != bytes([pattern])*(0x23000-PROFILE_BYTES):
            raise AssertionError('profile constructor overran exact object extent')
        return profile, state

    def area(self, profile, area):
        expected = initialize_area(profile, area, self.groups)
        self.cpu.mem_write(PROFILE, profile)
        for entry in (0x2e7d8, 0x2e7f8):
            self.cpu.mem_write(STACK-0x6000, b'\x5a'*0x6000)
            for index in range(1, 32): self.cpu.reg_write(self.reg.UC_MIPS_REG_0+index, 0)
            self.cpu.reg_write(self.reg.UC_MIPS_REG_A0, area)
            self.cpu.reg_write(self.reg.UC_MIPS_REG_SP, STACK)
            self.cpu.reg_write(self.reg.UC_MIPS_REG_RA, STOP)
            self.cpu.emu_start(CODE_BASE+entry, STOP, count=1000000)
            if self.cpu.reg_read(self.reg.UC_MIPS_REG_PC) != STOP or self.cpu.reg_read(self.reg.UC_MIPS_REG_SP) != STACK:
                raise AssertionError('area initialization did not return/restore stack')
            if bytes(self.cpu.mem_read(STACK-0x6000, 64)) != b'\x5a'*64:
                raise AssertionError('area initialization stack canary changed')
        actual = bytes(self.cpu.mem_read(PROFILE, PROFILE_BYTES))
        if actual != expected:
            raise AssertionError(('area initialization', [(hex(i), a, b) for i, (a, b) in enumerate(zip(actual, expected)) if a != b][:30]))
        return actual

    def first_style(self, profile, menu_index):
        import struct
        from djtt_story_identity import PSP_MENU_TO_STYLE
        from djtt_story_match import cap_core
        expected = choose_initial_style(profile, menu_index)
        self.cpu.mem_write(PROFILE, profile)
        ui = bytearray(b'\xa5'*4096)
        struct.pack_into('<i', ui, 0, 0)
        struct.pack_into('<i', ui, 8, menu_index)
        self.cpu.mem_write(self.ui, bytes(ui))
        actor = bytearray(b'\xa5'*4096)
        self.cpu.mem_write(self.actor, bytes(actor))
        for entry in (0x9fe34, 0xa189c):
            self.cpu.mem_write(STACK-0x1000, b'\x5a'*0x1000)
            self.call(entry, [])
            if bytes(self.cpu.mem_read(STACK-0x1000, 64)) != b'\x5a'*64:
                raise AssertionError('first-style stack canary changed')
        actual = bytes(self.cpu.mem_read(PROFILE, PROFILE_BYTES))
        if actual != expected:
            raise AssertionError(('first style', [(hex(i), a, b) for i, (a, b) in enumerate(zip(actual, expected)) if a != b][:30]))
        struct.pack_into('<i', actor, 0x68, cap_core((PSP_MENU_TO_STYLE[menu_index], -1, -1)))
        if bytes(self.cpu.mem_read(self.actor, 4096)) != actor or bytes(self.cpu.mem_read(self.ui, 4096)) != ui:
            raise AssertionError('first-style actor/UI differs outside audited core field')
        return actual


def run(args):
    out = private_output(args.work)
    out.mkdir(parents=True, exist_ok=False)
    oracle = InitializationOracle(args.elf, args.venues.read_bytes())
    rows = []
    for pattern in (0, 0x55, 0xaa, 0xff):
        profile, state = oracle.initialize(pattern)
        again = oracle.initialize(pattern)
        if again != (profile, state): raise AssertionError('constructor repetition differs')
        rows.append(dict(pattern=pattern, profile_sha256=hashlib.sha256(profile).hexdigest(),
                         state_sha256=hashlib.sha256(state).hexdigest()))
    areas = []
    for area in range(5):
        for mask in (0, 1, 0x55, 0xff):
            before = bytearray(profile)
            before[0x1518:0x1535] = bytes([mask])*29
            actual = oracle.area(bytes(before), area)
            if oracle.area(bytes(before), area) != actual: raise AssertionError('area repetition differs')
            areas.append(dict(area=area, prior_flags=mask, sha256=hashlib.sha256(actual).hexdigest()))
    styles = []
    for area in range(5):
        before = oracle.area(profile, area)
        for choice in range(5):
            actual = oracle.first_style(before, choice)
            if oracle.first_style(before, choice) != actual: raise AssertionError('first-style repetition differs')
            styles.append(dict(area=area, menu_index=choice, sha256=hashlib.sha256(actual).hexdigest()))
            (out/f'area{area}-style{choice}.bin').write_bytes(actual)
    (out/'profile.bin').write_bytes(profile)
    (out/'state.bin').write_bytes(state)
    (out/'areas.json').write_text(json.dumps(areas, indent=2)+'\n')
    (out/'styles.json').write_text(json.dumps(styles, indent=2)+'\n')
    (out/'blocks.json').write_text(json.dumps(sorted(oracle.blocks), indent=2)+'\n')
    result = dict(original_calls=16, profile_bytes=PROFILE_BYTES, state_bytes=0x324,
                  digest=hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(), samples=rows,
                  area_original_calls=80, area_setup_calls=10,
                  area_digest=hashlib.sha256(json.dumps(areas, sort_keys=True).encode()).hexdigest(),
                  first_style_original_calls=100, first_style_digest=hashlib.sha256(json.dumps(styles, sort_keys=True).encode()).hexdigest(),
                  limits=['Complete profile/story constructors, area and first-style setters; appearance choices remain default.',
                          'Caller-provided storage; no allocation, save file or native campaign UI.'])
    (out/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('elf', 'venues', 'work'): parser.add_argument('--'+name, type=Path, required=True)
    print(json.dumps(run(parser.parse_args()), indent=2))
