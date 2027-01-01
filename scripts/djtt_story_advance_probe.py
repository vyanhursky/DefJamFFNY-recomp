#!/usr/bin/env python3
"""Original stage advancement with complete preserved campaign pages."""
import argparse
import hashlib
import json
from pathlib import Path

from djtt_animation import private_output
from djtt_move_probe import CODE_BASE
from djtt_story import advance_story_pages
from djtt_story_reward_probe import RewardOracle, fixture
from djtt_story_rewards import write


class AdvanceOracle(RewardOracle):
    def _block(self, cpu, address, size, user):
        rva = address-CODE_BASE
        if any(a <= rva and rva+size <= b for a, b in
               ((0x130634, 0x1307d4), (0x130838, 0x130848), (0x130a80, 0x130ab0),
                (0x7ced8, 0x7cf14), (0x2f45c, 0x2f4b4))):
            self.blocks.add(rva)
            return
        super()._block(cpu, address, size, user)

    def advance(self, state, profile, flags):
        status, after_state, after_profile = advance_story_pages(state, profile, flags)
        others = (b'\xa5'*4096, b'\xa5'*4096)
        value = self.compare((state, profile, *others), flags, 0x130634,
                             (after_state, after_profile, *others))
        actual = self.cpu.reg_read(self.reg.UC_MIPS_REG_V0)
        if actual != status & 0xffffffff:
            raise AssertionError('stage status differs')
        return dict(status=status, **value)


def run(args):
    out = private_output(args.work)
    out.mkdir(parents=True, exist_ok=True)
    oracle = AdvanceOracle(args.elf, args.names.read_bytes())
    rows = []
    def sample(path, stage, flags, case):
        state, profile, _, _ = fixture(path.read_bytes(), int(path.stem[2:]), case)
        write(state, 0x1f4, stage)
        state[0x200:0x202] = ((b'\0\0', b'\1\0', b'\0\1', b'\x07\x08')[case])
        profile[0x45] = (0, 23, 99, 255)[case]
        return oracle.advance(bytes(state), bytes(profile), flags)
    for index, path in enumerate(sorted(args.sequences.glob('se*.bin'))):
        for stage in range(path.read_bytes()[9]):
            for flags in (0, 1, 2, 3):
                for case in range(4):
                    rows.append(dict(file=path.name, stage=stage, flags=flags, case=case,
                                     **sample(path, stage, flags, case)))
        if index % 100 == 0: print(path.name, 'passed', flush=True)
    for row in reversed(rows):
        value = sample(args.sequences/row['file'], row['stage'], row['flags'], row['case'])
        if value != {k: row[k] for k in ('status', 'sha256', 'changed_bytes')}:
            raise AssertionError('reverse advance differs')
    report = dict(cases=len(rows), original_calls=2*len(rows),
                  digest=hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
                  limits=['Whole original stage advancement, complete page preservation.',
                          'Supplied result flags; UI dispatch and campaign serialization excluded.'])
    for name, value in (('result', report), ('samples', rows), ('blocks', sorted(oracle.blocks))):
        (out/(name+'.json')).write_text(json.dumps(value, indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('elf', 'names', 'sequences', 'work'): parser.add_argument('--'+name, type=Path, required=True)
    print(json.dumps(run(parser.parse_args()), indent=2))
