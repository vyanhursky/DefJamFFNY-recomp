#!/usr/bin/env python3
"""Execute all 19 mode-1 EVT predicates against independent typed semantics.

Original profile getters, five inventory copies and RNG execute without stubs.
Each predicate is isolated; this does not prove the full candidate selector's
ordering, short-circuit RNG draws, special events, rewards or save integration.
"""
import argparse
import hashlib
import json
from pathlib import Path
import random
import struct

from djtt_animation import private_output
from djtt_move_probe import PSPMoveOracle, CODE_BASE, GLOBAL_BASE, INPUT, STACK, STOP
from djtt_story_conditions import ConditionState, ConditionGroup, PREDICATES, condition_table, condition_flags

RECORD = INPUT+0x1000-68
PROFILE = INPUT+0x2000
GROUPS = INPUT+0x5000
RNG = INPUT+0xb000
EQUIPMENT = (0x408, 0x42c, 0x454, 0x478, 0x4a0)


class ConditionOracle(PSPMoveOracle):
    def __init__(self, elf):
        super().__init__(elf)
        from unicorn import UC_PROT_NONE, UC_PROT_READ, UC_PROT_WRITE, UC_PROT_EXEC
        self.cpu.hook_del(self.input_read_hook)
        self.cpu.hook_del(self.memory_write_hook)
        for low, high, _ in self.cpu.mem_regions():
            self.cpu.mem_protect(low, high-low+1, UC_PROT_READ | (UC_PROT_EXEC if low in (CODE_BASE, STOP) else 0))
        self.cpu.mem_protect(INPUT, 0x200000, UC_PROT_NONE)
        self.cpu.mem_protect(INPUT, 0x1000, UC_PROT_READ)
        self.cpu.mem_protect(PROFILE, 0x2000, UC_PROT_READ)
        self.cpu.mem_protect(GROUPS, 0x6000, UC_PROT_READ)
        self.cpu.mem_protect(RNG, 0x1000, UC_PROT_READ | UC_PROT_WRITE)
        self.cpu.mem_protect(0x4000000, 0x10000, UC_PROT_NONE)
        self.cpu.mem_protect(STACK-0x1000, 0x1000, UC_PROT_READ | UC_PROT_WRITE)
        self.put(GLOBAL_BASE+0xe00, PROFILE)
        self.put(CODE_BASE+0x2d627c, RNG)
        self.put(CODE_BASE+0x2d5db0, 0)

    def _block(self, cpu, address, size, user):
        rva = address-CODE_BASE
        ranges = ((0x1315ac, 0x1327c4), (0x2f480, 0x2f490), (0x2e8c8, 0x2e8d8),
                  (0x2e7e8, 0x2e7f8), (0x31524, 0x31538), (0x3154c, 0x31560),
                  (0x309e8, 0x309fc), (0x30aa8, 0x30abc), (0x2eb6c, 0x2eb7c),
                  (0x2ebe4, 0x2ebf4), (0x2f594, 0x2f5a4), (0x2e970, 0x2e980),
                  (0x2e990, 0x2e9a0), (0x1a9318, 0x1a93d4), (0x299f34, 0x299f74),
                  (0x2fe18, 0x2fe44), (0x2ff1c, 0x2ff48), (0x30038, 0x30064),
                  (0x30130, 0x3015c), (0x3024c, 0x30278))
        if not any(a <= rva and rva+size <= b for a, b in ranges):
            raise AssertionError(f'outside condition closure: {rva:#x}+{size}')

    def prepare(self, state, seed):
        profile = bytearray(b'\xa5'*0x2000)
        for at, value in ((0x44, state.value_44), (0x46, state.value_46), (0xd, state.value_0d)):
            struct.pack_into('<B', profile, at, value)
        struct.pack_into('<2H', profile, 0x14, state.value_14, state.value_16)
        struct.pack_into('<b', profile, 0x24, state.value_24)
        struct.pack_into('<i', profile, 0x18, state.value_18)
        struct.pack_into('<i', profile, 0x28, state.value_28)
        for at, values in ((0x92b, state.completed), (0xe21, state.results),
                           (0x1317, state.flags_1317), (0x1518, state.flags_1518)):
            profile[at:at+len(values)] = bytes(value & 255 for value in values)
        for at, identifier in zip(EQUIPMENT, state.equipped_ids):
            struct.pack_into('<h', profile, at, identifier)
        groups = bytearray(b'\xa5'*0x6000)
        for index, group in enumerate(state.groups):
            at = index*0x1080
            struct.pack_into('<i', groups, at+0x20, len(group.members))
            struct.pack_into('<i', groups, at+0x28, group.shop_index)
            for member, (identifier, flag) in enumerate(group.members):
                struct.pack_into('<i', groups, at+0x2c+4*member, identifier)
                groups[at+0x128+member] = flag
        self.cpu.mem_write(PROFILE, bytes(profile))
        self.cpu.mem_write(GROUPS, bytes(groups))
        from djtt_rng_context import context,advanced
        from djtt_story_conditions import ConditionRandom
        self.rng_before=context(RNG,seed)
        random=ConditionRandom(seed)
        self.random_value=random.next()
        self.rng_after=advanced(self.rng_before,RNG,random)

    def predicate(self, entry, row):
        self.cpu.mem_write(RECORD, row)
        self.cpu.mem_write(RNG, bytes(self.rng_before))
        self.cpu.mem_write(STACK-0x1000, b'\x5a'*0x1000)
        args = [RECORD, GROUPS, 1] if entry in (0x1318b0, 0x131a38) else [RECORD, 1]
        self.call(entry, args)
        actual = self.cpu.reg_read(self.reg.UC_MIPS_REG_V0)
        if actual not in (0, 1):
            raise AssertionError('predicate returned nonboolean')
        expected_rng = self.rng_after if entry == 0x1324bc else self.rng_before
        if bytes(self.cpu.mem_read(RNG, 0x1000)) != expected_rng:
            raise AssertionError('RNG result/preservation mismatch')
        if bytes(self.cpu.mem_read(RECORD, 68)) != row or bytes(self.cpu.mem_read(STACK-0x1000, 64)) != b'\x5a'*64:
            raise AssertionError('condition input/stack canary changed')
        return bool(actual)


def fixture(index):
    rng = random.Random(20261107+index)
    binary = lambda size: tuple((index if index < 2 else rng.randrange(3)) for _ in range(size))
    groups = tuple(ConditionGroup(index % 5, tuple((group*5+member, (index+member) % 3)
                   for member in range(0 if index == 0 else 5))) for group in range(5))
    state = ConditionState(value_44=(0,100,50,1,99,25,75,100)[index], value_46=index % 2,
        value_0d=index % 5, value_14=(0,999,20,21,100,2,1,500)[index],
        value_16=(0,999,1,20,50,1,0,499)[index], value_24=-1 if index % 2 == 0 else 3,
        value_18=(0,100000,100,500,1000,-1,2500,9999)[index],
        value_28=(0,10000,10,100,500,-1,50,1000)[index],
        completed=binary(1270), results=binary(1270), flags_1317=binary(513), flags_1518=binary(29),
        equipped_ids=tuple(-1 if index % 2 == 0 else position for position in range(5)), groups=groups)
    return state, tuple(rng.getrandbits(32) for _ in range(4))


def run(args):
    out = private_output(args.work)
    out.mkdir(parents=True, exist_ok=True)
    records = [(path.name, index, row) for path in sorted(args.tables.glob('evt*.bin'))
               for index, row in enumerate(condition_table(path.read_bytes()))]
    if not records:
        raise ValueError('no EVT tables')
    if args.max_records:
        records = records[:args.max_records]
    oracle, samples = ConditionOracle(args.elf), []
    for case in range(8):
        state, seed = fixture(case)
        oracle.prepare(state, seed)
        for filename, index, row in records:
            expected = condition_flags(row, state, oracle.random_value)
            actual = []
            for entry, wanted in zip(PREDICATES, expected):
                try:
                    observed = oracle.predicate(entry, row)
                    if observed != wanted:
                        raise AssertionError(f'result {observed}, expected {wanted}')
                except Exception as error:
                    raise AssertionError(f'{filename} row{index} fixture{case} predicate{entry:#x}: {error}') from error
                actual.append(observed)
            samples.append(dict(file=filename, row=index, fixture=case, predicates=actual))
        print(f'fixture {case}: {len(records)*len(PREDICATES)} original predicate calls passed', flush=True)
    by_record = {(filename, index): row for filename, index, row in records}
    current_case = None
    for sample in reversed(samples):
        if sample['fixture'] != current_case:
            current_case = sample['fixture']
            oracle.prepare(*fixture(current_case))
        row = by_record[sample['file'], sample['row']]
        actual = [oracle.predicate(entry, row) for entry in reversed(PREDICATES)]
        if actual != list(reversed(sample['predicates'])):
            raise AssertionError('reverse predicate repeat differs')
    result = dict(records=len(records), fixtures=8, predicates=len(PREDICATES),
                  original_calls=2*len(samples)*len(PREDICATES), reverse_bit_identical=True,
                  sample_digest=hashlib.sha256(json.dumps(samples, sort_keys=True).encode()).hexdigest(),
                  limits=['Mode1 predicates individually, not complete candidate ordering or short-circuit RNG.',
                          'Synthetic profiles/context; no live PSP save, full reward or host story integration.'])
    result['table_inputs'] = [dict(file=path.name,bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest()) for path in sorted(args.tables.glob('evt*.bin'))]
    (out/'samples.json').write_text(json.dumps(samples, indent=2)+'\n')
    (out/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('elf', 'tables', 'work'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--max-records', type=int, default=0)
    print(json.dumps(run(parser.parse_args()), indent=2))
