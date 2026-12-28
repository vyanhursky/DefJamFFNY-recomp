#!/usr/bin/env python3
"""Execute the original complete MSG selector and compare every output byte."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from djtt_animation import private_output
from djtt_move_probe import CODE_BASE, STACK, STOP
from djtt_story_selection_probe import SelectionOracle, STATE, TABLE
from djtt_story_condition_probe import PROFILE, RNG
from djtt_story_conditions import ConditionRandom
from djtt_story_notifications import update_notifications, notification_table
from djtt_story_rewards import write


class NotificationOracle(SelectionOracle):
    def __init__(self, elf, venues):
        super().__init__(elf, venues)
        from unicorn import UC_PROT_READ, UC_PROT_WRITE
        self.cpu.mem_protect(PROFILE, 8192, UC_PROT_READ | UC_PROT_WRITE)
        self.blocks = set()

    def _block(self, cpu, address, size, user):
        rva = address-CODE_BASE
        self.blocks.add(rva)
        if any(a <= rva and rva+size <= b for a, b in (
                (0x1345d8, 0x134ad4), (0x30994, 0x309e8), (0x2f120, 0x2f130))):
            return
        super()._block(cpu, address, size, user)

    def update(self, state, profile, data, seed, *, front=1, rear=3):
        notification_table(data)
        random = ConditionRandom(seed, front, rear)
        expected_state, expected_profile = update_notifications(state, profile, data, self.groups, random)
        before = bytearray(state)
        write(before, 0x208, TABLE, 'I')
        expected_state = bytearray(expected_state)
        write(expected_state, 0x208, TABLE, 'I')
        table = data.ljust(128*48, b'\0')
        self.cpu.mem_write(TABLE, table)
        self.cpu.mem_write(STATE, bytes(before))
        self.cpu.mem_write(PROFILE, profile)
        from djtt_rng_context import context
        rng=context(RNG,seed,front,rear)
        self.cpu.mem_write(RNG, bytes(rng))
        self.cpu.mem_write(STACK-0x6000, b'\x5a'*0x6000)
        for index in range(1, 32): self.cpu.reg_write(self.reg.UC_MIPS_REG_0+index, 0)
        self.cpu.reg_write(self.reg.UC_MIPS_REG_SP, STACK)
        self.cpu.reg_write(self.reg.UC_MIPS_REG_RA, STOP)
        self.cpu.emu_start(CODE_BASE+0x1345d8, STOP, count=2000000)
        if self.cpu.reg_read(self.reg.UC_MIPS_REG_PC) != STOP or self.cpu.reg_read(self.reg.UC_MIPS_REG_SP) != STACK:
            raise AssertionError('notification routine did not return and restore stack')
        struct.pack_into('<2I', rng, 4, RNG+0x100+4*random.front, RNG+0x100+4*random.rear)
        struct.pack_into('<'+'I'*len(random.words), rng, 0x100, *random.words)
        for name, address, expected in (('state', STATE, expected_state), ('profile', PROFILE, expected_profile),
                                        ('rng', RNG, rng), ('table', TABLE, table)):
            actual = bytes(self.cpu.mem_read(address, len(expected)))
            if actual != expected:
                raise AssertionError((name, [(hex(i), a, b) for i, (a, b) in enumerate(zip(actual, expected)) if a != b][:30]))
        if bytes(self.cpu.mem_read(STACK-0x6000, 64)) != b'\x5a'*64:
            raise AssertionError('notification stack canary changed')
        return dict(sha256=hashlib.sha256(bytes(expected_state)+expected_profile+bytes(rng)).hexdigest(),
                    rng_draws=random.draws, message=struct.unpack_from('<i', expected_state, 0x1ec)[0])


def run(args):
    out = private_output(args.work); out.mkdir(parents=True, exist_ok=True)
    oracle = NotificationOracle(args.elf, args.venues.read_bytes())
    rows = []
    for area in range(5):
        data = (args.tables/f'msg{area}.bin').read_bytes()
        for case in range(16):
            profile = bytearray((args.profiles/f'area{area}-style0.bin').read_bytes()[:8192])
            profile[0x46] = case % 2
            profile[0x44] = (0, 1, 50, 81, 99, 100, 254, 255)[case//2]
            write(profile, 0x14, (0, 1, 19, 20, 21, 22, 39, 40, 41, 99, 100, 101, 999, 65535, 20, 21)[case], 'H')
            write(profile, 0x16, (0, 1, 20, 999)[case%4], 'H')
            profile[0x92a] = (1, 2, 4, 15)[case%4]
            if case >= 8:
                profile[0x92b:0xe21] = bytes([case%3])*1270
                profile[0xe21:0x1317] = bytes([(case+1)%3])*1270
            if case >= 12: profile[0x1317:0x13c2] = bytes([case%3])*171
            for seed in ((1, 2, 3, 4), (0xffffffff, 0x7fffffff, 0x80000000, 0xfffffffe)):
                for front in range(4):
                    for rear in range(4):
                        if front == rear: continue
                        for repeat in range(2):
                            result = oracle.update(bytes([0xa5])*4096, bytes(profile), data, seed, front=front, rear=rear)
                            rows.append(dict(area=area, case=case, seed=seed, front=front, rear=rear, repeat=repeat, **result))
    report = dict(original_calls=len(rows), digest=hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
                  reached_blocks=len(oracle.blocks), limits=['Synthetic profile/cursor fixtures; no original UI or campaign replay.'])
    (out/'samples.json').write_text(json.dumps(rows, indent=2)+'\n')
    (out/'result.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


def run_predicates(args):
    from djtt_story_condition_probe import fixture, RECORD, GROUPS
    from djtt_story_conditions import PREDICATES
    from djtt_story_notifications import notification_flags
    out = private_output(args.work); out.mkdir(parents=True, exist_ok=True)
    oracle = NotificationOracle(args.elf, args.venues.read_bytes())
    entries = (*PREDICATES[:4], *PREDICATES[5:17], 0x132554)
    records = [(path.name, index, row) for path in sorted(args.tables.glob('msg[0-4].bin'))
               for index, row in enumerate(notification_table(path.read_bytes()))]
    if not records: raise ValueError('no message tables found')
    results = []
    for reverse in (False, True):
        for case in range(8):
            condition, seed = fixture(case)
            oracle.prepare(condition, seed)
            level = (0, 1, 2, 3, 4, 15, 16, 255)[case]
            oracle.cpu.mem_write(PROFILE+0x92a, bytes([level]))
            for file, index, row in (reversed(records) if reverse else records):
                oracle.cpu.mem_write(RECORD, row+bytes(20))
                expected = notification_flags(row, condition, level, oracle.random_value)
                actual = []
                for predicate, entry in enumerate(entries):
                    oracle.cpu.mem_write(RNG, bytes(oracle.rng_before))
                    oracle.cpu.mem_write(STACK-0x1000, b'\x5a'*0x1000)
                    values = ([RECORD, GROUPS, 0] if entry in (0x1318b0, 0x131a38)
                              else [RECORD] if entry == 0x132554 else [RECORD, 0])
                    oracle.call(entry, values)
                    value = oracle.cpu.reg_read(oracle.reg.UC_MIPS_REG_V0)
                    if value != expected[predicate]:
                        raise AssertionError((file, index, case, hex(entry), value, expected[predicate]))
                    rng = oracle.rng_after if entry == 0x1324bc else oracle.rng_before
                    if bytes(oracle.cpu.mem_read(RNG, 4096)) != rng:
                        raise AssertionError('predicate RNG changed unexpectedly')
                    if (bytes(oracle.cpu.mem_read(RECORD, 48)) != row
                            or bytes(oracle.cpu.mem_read(STACK-0x1000, 64)) != b'\x5a'*64):
                        raise AssertionError('predicate input/stack guard changed')
                    actual.append(value)
                results.append(dict(file=file, row=index, case=case, reverse=reverse, values=actual))
            print('predicate pass', reverse, case, flush=True)
    report = dict(rows=len(records), original_calls=len(results)*len(entries),
                  digest=hashlib.sha256(json.dumps(results, sort_keys=True).encode()).hexdigest())
    for name, value in (('result', report), ('samples', results)):
        (out/(name+'.json')).write_text(json.dumps(value, indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('elf', 'venues', 'tables', 'profiles', 'work'): parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--only-predicates', action='store_true')
    args = parser.parse_args()
    print(json.dumps((run_predicates if args.only_predicates else run)(args), indent=2))
