#!/usr/bin/env python3
"""Execute the full original story-mode result-statistics closure.

Fight summaries are controlled donor-shaped inputs. This does not reconstruct
their live producer or the surrounding leaderboard/upload UI lifecycle.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from djtt_animation import private_output
from djtt_move_probe import CODE_BASE, GLOBAL_BASE
from djtt_story_reward_probe import RewardOracle, fixture
from djtt_story_rewards import write
from djtt_story_result import result_statistics, retain_health


class ResultOracle(RewardOracle):
    def __init__(self,elf,names):
        super().__init__(elf,names)
        self.gate_elf=elf;self.gate_oracle=None

    def statistics_gate(self,state):
        if self.gate_oracle is None:
            from djtt_story_statistics_gate_probe import StatisticsGateOracle
            self.gate_oracle=StatisticsGateOracle(self.gate_elf)
        return self.gate_oracle.check(state)

    def _block(self, cpu, address, size, user):
        rva = address-CODE_BASE
        if any(a <= rva and rva+size <= b for a, b in
               ((0x15b0a4, 0x15b35c), (0x1589ec, 0x158a20), (0x3e4fc, 0x3e614),
                (0x130858, 0x130880), (0x130aa0, 0x130ab0), (0x2eb7c, 0x2ef60),
                (0x81c28, 0x81e7c), (0x3e7c0, 0x3e7e8), (0x130e84, 0x130e94),
                (0x1309fc, 0x130a1c), (0x30d5c, 0x30d98), (0x2f150, 0x2f1c4))):
            self.blocks.add(rva)
            return
        super()._block(cpu, address, size, user)

    def transfer(self, state, profile, summary, flags):
        unlocks = b'\xa5'*4096
        frontend = bytearray(b'\xa5'*4096)
        write(frontend, 8, 0)  # Actual story mode branch of original 3e4fc(1).
        before = (state, profile, unlocks, bytes(frontend))
        expected = (state, result_statistics(state, profile, summary, flags), unlocks, bytes(frontend))
        self.cpu.mem_write(GLOBAL_BASE+0x1bf20, summary)
        value = self.compare(before, flags, 0x15b0a4, expected)
        if bytes(self.cpu.mem_read(GLOBAL_BASE+0x1bf20, 90)) != summary:
            raise AssertionError('fight summary input changed')
        return value

    def transfer_health(self, state, profile, frontend, health, flags):
        unlocks = b'\xa5'*4096
        before = (state, profile, unlocks, frontend)
        expected = (state, retain_health(state, profile, frontend, health, flags), unlocks, frontend)
        self.cpu.mem_write(GLOBAL_BASE+0x1beb8, health)
        value = self.compare(before, flags, 0x81c28, expected)
        if bytes(self.cpu.mem_read(GLOBAL_BASE+0x1beb8, 28)) != health:
            raise AssertionError('live health record changed')
        return value


def run(args):
    out = private_output(args.work)
    out.mkdir(parents=True, exist_ok=True)
    oracle = ResultOracle(args.elf, args.names.read_bytes())
    rows = []
    def sample(path, stage, case, flags):
        state, profile, _, _ = fixture(path.read_bytes(), int(path.stem[2:]), case)
        write(state, 0x1f4, stage)
        for at in (0x14, 0x16, 0x34, 0x36, 0x38, 0x3a, 0x3e, 0x40):
            write(profile, at, (0, 998, 999, 65535)[case], 'H')
        profile[0x3c] = (0, 1, 2, 1)[case]
        write(profile, 0x30, (0, 359998, 359999, 0xffffffff)[case])
        summary = bytearray(90)
        write(summary, 0x3e, (0, 5, -1, -32768)[case], 'H')
        write(summary, (0x42, 0x4c, 0x50, 0x4e)[case], 1, 'H')
        return oracle.transfer(bytes(state), bytes(profile), bytes(summary), flags)
    for index, path in enumerate(sorted(args.sequences.glob('se*.bin'))):
        data = path.read_bytes()
        for stage in range(data[9]):
            if struct.unpack_from('<i', data, 12+60*stage)[0] != 1:
                continue
            for case in range(4):
                for flags in (0, 1):
                    rows.append(dict(file=path.name, stage=stage, fixture=case, flags=flags,
                                     **sample(path, stage, case, flags)))
        if index % 100 == 0:
            print(path.name, 'passed', flush=True)
    for row in reversed(rows):
        value = sample(args.sequences/row['file'], row['stage'], row['fixture'], row['flags'])
        if value != {k: row[k] for k in ('sha256', 'changed_bytes')}:
            raise AssertionError('reverse result transfer differs')
    state, profile, _, _ = fixture((args.sequences/'se0000.bin').read_bytes(), 0, 0)
    write(state, 0x1f4, 0)
    for at in (0x14, 0x16, 0x34, 0x36, 0x38, 0x3a, 0x3e, 0x40):
        write(profile, at, 10, 'H')
    controls = []
    for mask in range(512):
        summary = bytearray(90)
        for bit in range(9):
            write(summary, 0x40+2*bit, (mask >> bit) & 1, 'H')
        for count_flag in (-1, 0, 1, 2):
            write(state, 0x254, count_flag)
            for flags in (0, 1, 2, 3):
                value = oracle.transfer(bytes(state), bytes(profile), bytes(summary), flags)
                controls.append(dict(mask=mask, count_flag=count_flag, flags=flags, **value))
    report = dict(cases=len(rows), original_calls=2*len(rows), synthetic_calls=len(controls),
                  digest=hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
                  synthetic_digest=hashlib.sha256(json.dumps(controls, sort_keys=True).encode()).hexdigest(),
                  limits=['Original complete 15b0a4 closure in story mode, with synthetic fight summaries.',
                          'No live summary producer, combat health transfer, leaderboard UI or native result conversion.'])
    for name, value in (('result', report), ('samples', rows), ('controls', controls), ('blocks', sorted(oracle.blocks))):
        (out/(name+'.json')).write_text(json.dumps(value, indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('elf', 'names', 'sequences', 'work'):
        parser.add_argument('--'+name, type=Path, required=True)
    print(json.dumps(run(parser.parse_args()), indent=2))
