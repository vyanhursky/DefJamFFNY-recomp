#!/usr/bin/env python3
"""Qualify original mode-5 result messages, learning flags and roster unlock.

Runs the entire 80a68 closure in a sequence context. This is not a tutorial
fight, live result capture, or qualification of context-zero dialogue.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from djtt_animation import private_output
from djtt_move_probe import CODE_BASE, GLOBAL_BASE, INPUT
from djtt_story_dialogue_probe import DialogueOracle, CONTEXT
from djtt_story_reward_probe import fixture
from djtt_story_rewards import write
from djtt_story_conditions import ConditionRandom
from djtt_story_result import training_dialogue

RNG = INPUT+0x10000


class TrainingDialogueOracle(DialogueOracle):
    def __init__(self, elf, names):
        super().__init__(elf, names)
        from unicorn import UC_PROT_READ, UC_PROT_WRITE
        self.cpu.mem_protect(RNG, 4096, UC_PROT_READ | UC_PROT_WRITE)
        self.put(CODE_BASE+0x2d627c, RNG)
        self.put(CODE_BASE+0x2d5db0, 0)
        self.put(GLOBAL_BASE+0x180a8, 5)
        self.messages = struct.unpack('<104i', self.cpu.mem_read(CODE_BASE+0x2ced68, 416))

    def _block(self, cpu, address, size, user):
        rva = address-CODE_BASE
        if any(a <= rva and rva+size <= b for a, b in
               ((0x80b60, 0x80c28), (0x319e8, 0x31a10), (0x1a9318, 0x1a93d4))):
            self.blocks.add(rva)
            return
        super()._block(cpu, address, size, user)

    def select_training(self, state, profile, unlocks, frontend, seed, front=1, rear=3):
        random = ConditionRandom(seed, front, rear)
        selected, expected_unlocks, expected_front = training_dialogue(
            state, profile, unlocks, frontend, self.messages, random)
        context = bytearray(b'\xa5'*4096)
        write(context, 0, 1)
        self.cpu.mem_write(CONTEXT, bytes(context))
        rng = bytearray(b'\xa5'*4096)
        struct.pack_into('<4I', rng, 0, RNG+0x100, RNG+0x100+4*front,
                         RNG+0x100+4*rear, RNG+0x110)
        struct.pack_into('<4I', rng, 0x100, *seed)
        self.cpu.mem_write(RNG, bytes(rng))
        before = state, profile, unlocks, frontend
        value = self.compare(before, 0, 0x80a68, (state, profile, expected_unlocks, expected_front))
        write(context, 4, selected)
        if bytes(self.cpu.mem_read(CONTEXT, 4096)) != context:
            raise AssertionError('training message context differs')
        struct.pack_into('<4I', rng, 0x100, *random.words)
        struct.pack_into('<2I', rng, 4, RNG+0x100+4*random.front, RNG+0x100+4*random.rear)
        if bytes(self.cpu.mem_read(RNG, 4096)) != rng:
            raise AssertionError('training message RNG differs')
        if self.word(GLOBAL_BASE+0x180a8) != 5:
            raise AssertionError('training mode changed')
        return dict(selected=selected, draws=random.draws,
                    rng_sha256=hashlib.sha256(rng).hexdigest(), **value)


def run(args):
    out = private_output(args.work)
    out.mkdir(parents=True, exist_ok=True)
    oracle = TrainingDialogueOracle(args.elf, args.names.read_bytes())
    state, profile, unlocks, frontend = fixture(args.sequence.read_bytes(), 0, 0)
    state[0x1f0] = 0
    write(frontend, 0x70, -1)
    ids = {int(p.stem[2:]) for p in args.messages.glob('DE*.bin')}
    if not set(oracle.messages).issubset(ids) or 110 not in ids:
        raise AssertionError('training references a missing message')
    rows = []

    def sample(learning, unlocked, skip, override, seed, front, rear):
        profile[0x1596:0x15af] = bytes(learning)
        unlocks[0x24] = unlocked
        state[0x1f0] = skip
        write(frontend, 0x70, override)
        args_ = tuple(bytes(p) for p in (state, profile, unlocks, frontend))
        a = oracle.select_training(*args_, seed, front, rear)
        b = oracle.select_training(*args_, seed, front, rear)
        if a != b: raise AssertionError('training repeat differs')
        rows.append(dict(learning=list(learning), unlocked=unlocked, skip=skip,
                         override=override, seed=list(seed), front=front, rear=rear, **a))

    for front in range(4):
        for rear in range(4):
            if front == rear: continue
            for index in range(104):
                seed = [0]*4
                seed[front] = 2*index
                for learned, unlocked in ((0, 0), (0, 1), (1, 0), (1, 1)):
                    sample([learned]*25, unlocked, 0, -1, seed, front, rear)
    patterns = [[0]*25, [1]*25, [2]*25]
    patterns += [[0 if i == missing else 1 for i in range(25)] for missing in range(25)]
    for learning in patterns:
        for unlocked in (0, 1, 2):
            for skip in (0, 1, 2):
                for override in (-1, 0, 123):
                    sample(learning, unlocked, skip, override, (0xffffffff,)*4, 3, 0)
    report = dict(cases=len(rows), original_calls=2*len(rows),
                  digest=hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
                  message_count=len(oracle.messages), distinct_messages=len(set(oracle.messages)),
                  limits=['Complete original80a68 closure in sequence context with mode5.',
                          'Synthetic learning/unlock/profile/RNG inputs; no live tutorial result.',
                          'Context-zero message selection remains outside this boundary.'])
    for name, value in (('result', report), ('samples', rows), ('blocks', sorted(oracle.blocks)),
                        ('message-ids', oracle.messages)):
        (out/(name+'.json')).write_text(json.dumps(value, indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('elf', 'names', 'sequence', 'messages', 'work'):
        parser.add_argument('--'+name, type=Path, required=True)
    print(json.dumps(run(parser.parse_args()), indent=2))
