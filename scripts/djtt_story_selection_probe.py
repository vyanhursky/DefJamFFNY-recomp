#!/usr/bin/env python3
"""Compare complete original EVT selection, XML area parsing and RNG order.

Runs the original selector and original text/resource helpers without stubs.
Profiles and initial RNG state are synthetic. Event loading, fights, rewards,
UI rendering and campaign save/reload are outside this boundary.
"""
import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import struct

from djtt_animation import private_output
from djtt_move_probe import CODE_BASE, GLOBAL_BASE, INPUT, STACK, STOP
from djtt_story_condition_probe import ConditionOracle, RNG, fixture
from djtt_story_conditions import condition_table, venue_groups, ConditionRandom, select_conditions

STATE, TABLE = INPUT+0xc000, INPUT+0xd000
DESCRIPTORS, XML = INPUT+0x14000, INPUT+0x15000
VENUE_SHA = '3d1ac1ad6021ffa5d560899f309cd03f8a893bdab51b6a9cf1e9ac8a5168baf4'


class SelectionOracle(ConditionOracle):
    def __init__(self, elf, venues):
        super().__init__(elf)
        from unicorn import UC_PROT_READ, UC_PROT_WRITE
        if hashlib.sha256(venues).hexdigest() != VENUE_SHA:
            raise ValueError('requires audited venue_id.xml')
        self.cpu.mem_protect(STATE, 0x1000, UC_PROT_READ | UC_PROT_WRITE)
        self.cpu.mem_protect(TABLE, 0x6000, UC_PROT_READ)
        self.cpu.mem_protect(DESCRIPTORS, 0x3000, UC_PROT_READ)
        self.cpu.mem_protect(STACK-0x6000, 0x6000, UC_PROT_READ | UC_PROT_WRITE)
        self.put(GLOBAL_BASE+0xfac, STATE)
        self.put(CODE_BASE+0x2cd5b0, DESCRIPTORS)
        self.put(DESCRIPTORS+8, XML, len(venues))
        self.cpu.mem_write(XML, venues)
        self.groups = venue_groups(venues)

    def _block(self, cpu, address, size, user):
        rva = address-CODE_BASE
        ranges = ((0x133b64, 0x133ff4), (0x1327c4, 0x132924), (0x43378, 0x4338c),
                  (0x3d980, 0x3dd40), (0x6ba0, 0x7894), (0x29a008, 0x29a03c),
                  (0x29a188, 0x29a1bc), (0x298adc, 0x298afc), (0x2a08bc, 0x2a0ab8))
        if any(a <= rva and rva+size <= b for a, b in ranges):
            return
        super()._block(cpu, address, size, user)

    def select(self, data, state, seed, sequence=123, exclusions=(13,22), *, front=1, rear=3, story_page=None):
        rows = condition_table(data)
        state = replace(state, groups=self.groups)
        self.prepare(state, seed)
        random = ConditionRandom(seed, front, rear)
        struct.pack_into('<2I', self.rng_before, 4, RNG+0x100+4*front, RNG+0x100+4*rear)
        expected = select_conditions(rows, state, random, sequence, exclusions)
        self.cpu.mem_write(TABLE, data.ljust(340*68, b'\0'))
        if story_page is not None and len(story_page)!=4096:
            raise ValueError('selector requires a complete story page')
        before = bytearray(b'\xa5'*0x1000 if story_page is None else story_page)
        struct.pack_into('<i', before, 0, sequence)
        struct.pack_into('<I', before, 0x204, TABLE)
        self.cpu.mem_write(STATE, bytes(before))
        self.put(CODE_BASE+0x2d1690, *(value & 0xffffffff for value in exclusions))
        self.cpu.mem_write(RNG, bytes(self.rng_before))
        self.cpu.mem_write(STACK-0x6000, b'\x5a'*0x6000)
        for index in range(1,32):
            self.cpu.reg_write(self.reg.UC_MIPS_REG_0+index, 0)
        self.cpu.reg_write(self.reg.UC_MIPS_REG_SP, STACK)
        self.cpu.reg_write(self.reg.UC_MIPS_REG_RA, STOP)
        self.cpu.emu_start(CODE_BASE+0x133b64, STOP, count=2000000)
        if self.cpu.reg_read(self.reg.UC_MIPS_REG_PC) != STOP or self.cpu.reg_read(self.reg.UC_MIPS_REG_SP) != STACK:
            raise AssertionError('selector did not return/restore stack')
        struct.pack_into('<i', before, 0, expected['sequence_id'])
        before[0x1e8] = int(expected['automatic'])
        if expected['reset_candidates']:
            struct.pack_into('<15i', before, 4, *expected['candidates'])
            struct.pack_into('<105i', before, 0x40, *[item for row in expected['venues'] for item in row])
        actual = bytes(self.cpu.mem_read(STATE, 0x1000))
        if actual != before:
            differences = [hex(index) for index, (a,b) in enumerate(zip(actual,before)) if a!=b]
            raise AssertionError(('selector state mismatch', differences[:30], expected))
        rng_expected = self.rng_before.copy()
        struct.pack_into('<'+'I'*len(random.words), rng_expected, 0x100, *random.words)
        struct.pack_into('<2I', rng_expected, 4, RNG+0x100+4*random.front, RNG+0x100+4*random.rear)
        if bytes(self.cpu.mem_read(RNG, 0x1000)) != rng_expected:
            raise AssertionError(('selector RNG order/state mismatch', random.draws))
        if bytes(self.cpu.mem_read(STACK-0x6000, 64)) != b'\x5a'*64:
            raise AssertionError('selector stack canary changed')
        # The original selector parses venue_id.xml into its own stack context.
        parsed = expected['reset_candidates'] and not (state.value_46==1 and state.value_14 in (20,21))
        if parsed:
            context = STACK-0x52c0+0x10
            for index, group in enumerate(self.groups):
                at = context+index*0x1080
                if self.word(at+0x20)!=len(group.members) or self.word(at+0x28)!=group.shop_index:
                    raise AssertionError('original venue area header differs')
                for member, (identifier, flag) in enumerate(group.members):
                    if self.word(at+0x2c+4*member)!=identifier or self.cpu.mem_read(at+0x128+member,1)[0]!=flag:
                        raise AssertionError('original venue members differ')
        return dict(selection=expected, rng_draws=random.draws, venue_parser_executed=parsed,
                    state_sha256=hashlib.sha256(actual).hexdigest(),
                    rng_sha256=hashlib.sha256(rng_expected).hexdigest())



def synthetic_condition(sequence=100, venue=1, area=-1, automatic=False):
    row = bytearray(68)
    struct.pack_into('<2b', row, 0, -128, 127)
    for offset in (2,3,6,10,11,13,14,15,17,18,22,26,30,32,33):
        struct.pack_into('<b', row, offset, -1)
    for offset in (4,8):
        struct.pack_into('<h', row, offset, -1)
    for offset in (36,44):
        struct.pack_into('<i', row, offset, -1)
    row[56] = 100
    struct.pack_into('<i', row, 60, int(automatic))
    struct.pack_into('<2bh', row, 64, venue, area, sequence)
    return bytes(row)


def synthetic_controls(oracle):
    base, seed = fixture(0)
    cases = []
    cases.append(('capacity', b''.join(synthetic_condition(100+i) for i in range(20)), base, seed, 123, (13,22)))
    for automatic in (False, True):
        for area in range(5):
            data = b''.join(synthetic_condition(100+i,venue=-1,area=area,automatic=automatic and i==2) for i in range(4))
            cases.append((f'area-{area}-auto-{automatic}',data,base,seed,123,(1,22)))
    for threshold in (-1,0,99,100):
        for random_value in (0,1,99):
            row=bytearray(synthetic_condition());struct.pack_into('<b',row,56,threshold)
            cases.append((f'chance-{threshold}-{random_value}',bytes(row),base,(0,random_value*2,0,0),123,(13,22)))
    for stage in (20,21):
        for chapter in range(5):
            state=replace(base,value_46=1,value_14=stage,value_0d=chapter)
            cases.append((f'special-{stage}-{chapter}',synthetic_condition(),state,seed,123,(13,22)))
    for where in ('before-rng','after-rng'):
        row=bytearray(synthetic_condition())
        if where=='before-rng':struct.pack_into('<2b',row,0,1,2)
        else:struct.pack_into('<i',row,44,1)
        cases.append((where,bytes(row),base,seed,123,(13,22)))
    cases.append(('bootstrap',synthetic_condition(),base,seed,-1,(13,22)))
    for completion in (0,1,2):
        flags=list(base.completed);flags[100]=completion
        cases.append((f'completion-{completion}',synthetic_condition(),replace(base,completed=tuple(flags)),seed,123,(13,22)))
    results=[]
    for name,data,state,seed,current,excluded in cases:
        result=oracle.select(data,state,seed,current,excluded)
        repeated=oracle.select(data,state,seed,current,excluded)
        if result!=repeated:raise AssertionError('synthetic selection repeat differs')
        results.append(dict(name=name,**result))
    return results

def run(args):
    out = private_output(args.work)
    out.mkdir(parents=True, exist_ok=True)
    oracle = SelectionOracle(args.elf, args.venues.read_bytes())
    rows = []
    for path in sorted(args.tables.glob('evt*.bin')):
        data = path.read_bytes()
        for case in range(8):
            state, seed = fixture(case)
            for sequence in (-1,123):
                try:
                    result = oracle.select(data,state,seed,sequence)
                except Exception as error:
                    raise AssertionError(f'{path.name} fixture{case} current{sequence}: {error}') from error
                rows.append(dict(file=path.name,fixture=case,current_sequence=sequence,**result))
        print(path.name,'passed',flush=True)
    for row in reversed(rows):
        state,seed = fixture(row['fixture'])
        result = oracle.select((args.tables/row['file']).read_bytes(),state,seed,row['current_sequence'])
        if result['state_sha256']!=row['state_sha256'] or result['rng_sha256']!=row['rng_sha256']:
            raise AssertionError('reverse selection repeat differs')
    controls=synthetic_controls(oracle)
    result = dict(cases=len(rows), original_calls=2*len(rows), synthetic_calls=2*len(controls),
                  synthetic_digest=hashlib.sha256(json.dumps(controls,sort_keys=True).encode()).hexdigest(),
                  reverse_bit_identical=True,
                  sample_digest=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest(),
                  limits=['Synthetic profile and RNG initialization; mode1 selector boundary only.',
                          'No SE loading, actual fights, full rewards, UI or saves.'])
    result['table_inputs'] = [dict(file=path.name,bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest()) for path in sorted(args.tables.glob('evt*.bin'))]
    (out/'samples.json').write_text(json.dumps(rows,indent=2)+'\n')
    (out/'synthetic.json').write_text(json.dumps(controls,indent=2)+'\n')
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','venues','tables','work'):
        parser.add_argument('--'+name,type=Path,required=True)
    print(json.dumps(run(parser.parse_args()),indent=2))
