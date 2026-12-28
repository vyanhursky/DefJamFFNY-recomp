#!/usr/bin/env python3
"""Qualify original post-result DE message selection for ordinary story sequences."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from djtt_animation import private_output
from djtt_move_probe import CODE_BASE, GLOBAL_BASE, INPUT
from djtt_story_reward_probe import RewardOracle, fixture
from djtt_story_rewards import write
from djtt_story_result import result_dialogue

CONTEXT = INPUT+0xe000


class DialogueOracle(RewardOracle):
    def __init__(self, elf, names):
        super().__init__(elf, names)
        from unicorn import UC_PROT_READ, UC_PROT_WRITE
        self.cpu.mem_protect(CONTEXT, 4096, UC_PROT_READ | UC_PROT_WRITE)
        self.put(GLOBAL_BASE+0xf4c, CONTEXT)
        self.put(GLOBAL_BASE+0x180a8, 2)

    def _block(self, cpu, address, size, user):
        rva = address-CODE_BASE
        if any(a <= rva and rva+size <= b for a, b in
               ((0x80a44, 0x80b60), (0x80c28, 0x80d00), (0x130e84, 0x130e94),
                (0x3e4fc, 0x3e614), (0x130858, 0x130880),
                (0x130aa0, 0x130ab0), (0x130ad8, 0x130afc), (0x3fb0c, 0x3fb4c))):
            self.blocks.add(rva)
            return
        super()._block(cpu, address, size, user)

    def select(self, state, frontend, flags):
        selected, expected_front = result_dialogue(state, frontend, flags)
        context = bytearray(b'\xa5'*4096)
        write(context, 0, 1)
        self.cpu.mem_write(CONTEXT, bytes(context))
        profile, unlocks = b'\xa5'*8192, b'\xa5'*4096
        before = state, profile, unlocks, frontend
        value = self.compare(before, flags, 0x80a68, (state, profile, unlocks, expected_front))
        write(context, 4, selected)
        if bytes(self.cpu.mem_read(CONTEXT, 4096)) != context:
            raise AssertionError('result dialogue context differs')
        if bytes(self.cpu.mem_read(GLOBAL_BASE+0x1bdf8, 2)) != struct.pack('<H', flags):
            raise AssertionError('external result changed')
        return dict(selected=selected, **value)


def run(args):
    out = private_output(args.work)
    out.mkdir(parents=True, exist_ok=True)
    oracle = DialogueOracle(args.elf, args.names.read_bytes())
    rows = []
    def sample(path, stage, flags):
        state, _, _, frontend = fixture(path.read_bytes(), int(path.stem[2:]), 0)
        state[0x1f0] = 0
        write(state, 0x1f4, stage)
        write(frontend, 0x70, -1)
        return oracle.select(bytes(state), bytes(frontend), flags)
    ids = {int(path.stem[2:]) for path in args.messages.glob('DE*.bin')}
    for index, path in enumerate(sorted(args.sequences.glob('se*.bin'))):
        for stage in range(path.read_bytes()[9]):
            for flags in (0, 1, 2, 3):
                value = sample(path, stage, flags)
                if value['selected'] != -1 and value['selected'] not in ids:
                    raise AssertionError(('selected missing DE', path.name, stage, flags, value['selected']))
                rows.append(dict(file=path.name, stage=stage, flags=flags, **value))
        if index % 100 == 0: print(path.name, 'passed', flush=True)
    for row in reversed(rows):
        value = sample(args.sequences/row['file'], row['stage'], row['flags'])
        if value != {key: row[key] for key in ('selected', 'sha256', 'changed_bytes')}:
            raise AssertionError('reverse dialogue selection differs')
    controls = []
    state, _, _, frontend = fixture((args.sequences/'se0003.bin').read_bytes(), 3, 0)
    write(state, 0x1f4, 0)
    for skip in (0, 1, 2):
        state[0x1f0] = skip
        for override in (-1, 0, 123, 32767):
            write(frontend, 0x70, override)
            for flags in (0, 1, 2, 3):
                controls.append(dict(skip=skip, override=override, flags=flags,
                                     **oracle.select(bytes(state), bytes(frontend), flags)))
    report = dict(cases=len(rows), original_calls=2*len(rows), synthetic_calls=len(controls),
                  digest=hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
                  synthetic_digest=hashlib.sha256(json.dumps(controls, sort_keys=True).encode()).hexdigest(),
                  limits=['Whole original 80a68 with all reached callees; ordinary sequence context only.',
                          'Mode 5 random/tutorial and non-sequence context excluded.',
                          'DE message selection only, no result screen or native dialogue rendering.'])
    for name, value in (('result', report), ('samples', rows), ('controls', controls), ('blocks', sorted(oracle.blocks))):
        (out/(name+'.json')).write_text(json.dumps(value, indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('elf', 'names', 'sequences', 'messages', 'work'):
        parser.add_argument('--'+name, type=Path, required=True)
    print(json.dumps(run(parser.parse_args()), indent=2))
