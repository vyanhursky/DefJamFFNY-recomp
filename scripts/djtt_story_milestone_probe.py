#!/usr/bin/env python3
"""Compare complete original milestone notifications with guarded whole pages."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import struct

from djtt_animation import private_output
from djtt_move_probe import CODE_BASE
from djtt_story_advance_probe import AdvanceOracle
from djtt_story_milestones import milestone_notifications


class MilestoneOracle(AdvanceOracle):
    def _block(self, cpu, address, size, user):
        rva = address-CODE_BASE
        if any(a <= rva and rva+size <= b for a, b in
               ((0x134ad4, 0x135238), (0x2f4b4, 0x2f530))):
            self.blocks.add(rva)
            return
        super()._block(cpu, address, size, user)

    def check(self, state, profile):
        identifier, after_state, after_profile = milestone_notifications(state, profile)
        others = (b'\xa5'*4096, b'\xa5'*4096)
        proof = self.compare((state, profile, *others), 0, 0x134ad4,
                             (after_state, after_profile, *others))
        if self.cpu.reg_read(self.reg.UC_MIPS_REG_V0) != identifier & 0xffffffff:
            raise AssertionError('milestone identifier differs')
        return dict(identifier=identifier, **proof)


def fixture(fights, current, previous, counter, flags=0, history=0, phase=1, stopped=0):
    state, profile = bytearray(b'\xa5'*4096), bytearray(b'\x5a'*8192)
    state[0x200] = stopped
    struct.pack_into('<H', profile, 0x14, fights)
    profile[0x44:0x48] = bytes((current, previous, phase, counter))
    for bit in range(9):
        profile[0x48+bit] = ((flags >> bit) & 1)*7
    for index in range(171):
        struct.pack_into('<h', profile, 0x13c2+2*index, -1 if index >= history else index)
    return bytes(state), bytes(profile)


def run(args):
    out = private_output(args.work)
    out.mkdir(parents=True, exist_ok=False)
    oracle = MilestoneOracle(args.elf, args.names.read_bytes())
    rng, rows, samples = random.Random(20261115), [], []
    # Every byte pair covers both sides of all tier thresholds, including
    # downward transitions and the previous>=81 early return.
    for current in range(256):
        for previous in range(256):
            index = current*256+previous
            samples.append((index % 41, current, previous, (0, 1, 2, 126, 127, 254, 255)[index % 7],
                            (0, 511, rng.randrange(512))[index % 3], (0, 3, 171)[index % 3],
                            (0, 1, 2, 255)[index % 4], (0, 1, 2)[index % 3]))
    # Exercise each positive fight trigger and its suppressors, queue capacity
    # and signed-counter boundaries in all four progress tiers.
    for fights in (0, 1, 7, 8, 15, 16, 23, 24, 31, 32, 39, 40, 41, 48, 65535):
        for current in (0, 20, 21, 40, 41, 60, 61, 80, 81, 255):
            for previous in (0, 20, 21, 40, 41, 60, 61, 80, 81, 255):
                for counter in (0, 1, 2, 126, 127, 128, 254, 255):
                    samples.append((fights, current, previous, counter, 0, 0, 1, 0))
    for index, sample in enumerate(samples):
        proof = oracle.check(*fixture(*sample))
        rows.append(dict(input=list(sample), **proof))
        if index % 10000 == 0:
            print(index, 'milestone cases passed', flush=True)
    for index in reversed(range(len(samples))):
        if oracle.check(*fixture(*samples[index])) != {k: rows[index][k] for k in ('identifier', 'sha256', 'changed_bytes')}:
            raise AssertionError('reverse milestone result differs')
    report = dict(cases=len(rows), original_calls=2*len(rows),
                  digest=hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
                  identifiers=sorted({row['identifier'] for row in rows}),
                  limits=['Complete original134ad4 and reached notification/profile helpers.',
                          'Controlled pages; original UI, message acknowledgement and real campaign triggers excluded.'])
    for name, value in (('result', report), ('samples', rows), ('blocks', sorted(oracle.blocks))):
        (out/(name+'.json')).write_text(json.dumps(value, indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('elf', 'names', 'work'):
        parser.add_argument('--'+name, type=Path, required=True)
    print(json.dumps(run(parser.parse_args()), indent=2))
