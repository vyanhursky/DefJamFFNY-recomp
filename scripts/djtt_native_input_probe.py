#!/usr/bin/env python3
"""Bounded native Map-back and input-path reproduction; no attacks or results.

Compare raw scripted reports with SDL virtual-device reports in the same
source-bound Dan G startup. Original source/native saves restore. The owner
is not asked to play. Trace and screenshots stay outside Git.
"""
import csv
import json
from pathlib import Path
from djtt_native_human_startup import ChoiceController, audit as startup_audit
from djtt_native_full_hub_cycles import parser, run
from djtt_story_campaign import json_bytes, write_once


TIMELINE = '@djtt.native.input-bound(1),left:5:5.18,left:8:8.18,left:11:11.18'


class Controller(ChoiceController):
    policy = 'djtt-native-map-back-input-probe-1'
    original_controller_return = False
    def configuration_context(self,config):
        config=super().configuration_context(config)
        if self.original_controller_return:
            from djtt_native_commands import CONTROLLER_RETURN_POLICY
            config['native_controller_return']=CONTROLLER_RETURN_POLICY
        return config
    def environment_context(self,env):
        if hasattr(super(),'environment_context'):env=super().environment_context(env)
        if self.original_controller_return:env['RECOMP_DJTT_NATIVE_CONTROLLER_RETURN']='1'
        return env
    shot_schedule = '@getscreeninfo(story/crib#2,8,10,@getscreeninfo(battle/chsvenue#2,7,9,@djtt.native.input-bound(1),12,16'
    def map_advance(self, tail, elapsed):
        calls = [c.replace(' ', '') for c in tail.calls]
        maps = sum('getscreeninfo(battle/chsvenue' in c for c in calls)
        if not getattr(self, 'back_ready', False):
            if maps == 1:
                if not hasattr(self, 'back_at'): self.back_at = elapsed
                self.pulse('qa-map-back', 'b', self.back_at + 4, elapsed)
                after = calls[max(i for i,c in enumerate(calls) if 'getscreeninfo(battle/chsvenue' in c):]
                if any('getscreeninfo(story/crib' in c for c in after):
                    if not hasattr(self, 'back_crib_at'): self.back_crib_at = elapsed
                    self.pulse('qa-reopen-map', 'a', self.back_crib_at + 12, elapsed)
                return
            if maps >= 2:
                self.back_ready = True
            else:
                return super().map_advance(tail, elapsed)
        return super().map_advance(tail, elapsed)
    def advance(self, tail, elapsed):
        done = super().advance(tail, elapsed)
        if self.phase == 'combat' and hasattr(self, 'initialized_at') and not getattr(self, 'host_timeline', False):
            for i, delay in enumerate((5, 8, 11)):
                self.pulse('qa-movement-' + str(i), 'left', self.initialized_at + delay, elapsed)
        return done



def movement_trace(path):
    """Require left input past the host layer into the actual human fighter."""
    import struct
    wanted = ('host_mapped', 'usb_latched', 'xdk_read', 'pad_cache_after', 'guest_pad_read', 'fighter_after')
    counts = {stage: 0 for stage in wanted}
    fighting = False
    with Path(path).open() as stream:
        for row in csv.DictReader(stream):
            if row['stage'] == 'game_step': fighting = True
            if not fighting or row['stage'] not in counts: continue
            stage = row['stage']; data = bytes.fromhex(row['payload']); slot = int(row['slot'])
            if stage in ('host_mapped', 'pad_cache_after') and slot != 0: continue
            if stage == 'host_mapped' and len(data) >= 2: value = int.from_bytes(data[:2], 'little')
            elif stage == 'usb_latched' and len(data) >= 4: value = int.from_bytes(data[2:4], 'little')
            elif stage == 'xdk_read' and len(data) == 22: value = int.from_bytes(data[4:6], 'little')
            elif stage == 'pad_cache_after' and len(data) == 32: value = int.from_bytes(data[:4], 'little')
            elif stage in ('guest_pad_read', 'fighter_after') and len(data) == 48:
                words = struct.unpack('<12I', data)
                if slot != 0 or words[11] & 1: continue
                value = words[0 if stage == 'guest_pad_read' else 8]
            else: continue
            if value & 4: counts[stage] += 1
    return dict(left_samples=counts, complete_human_p1_path=all(counts.values()))


def audit(root, argument_file):
    root = Path(root)
    proof = startup_audit(root, argument_file, policy=Controller.policy, actual_map_choice=True)
    saved = json.loads((root / 'session.json').read_text())
    tail = saved['identity']['input_schedule']['tail']
    if tail not in ('', TIMELINE): raise ValueError('input probe contains an undeclared scripted timeline')
    if tail == TIMELINE and saved['identity']['environment'].get('RECOMP_PAD_SCRIPT_VIRTUAL') != '1':
        raise ValueError('input probe timeline bypasses the SDL virtual pad')
    samples = []
    homes = []
    diagnostics = []
    with Path(saved['log']).open() as stream:
        for line in stream:
            if line.startswith('[DJTT-NATIVE-HUB] HOME '): homes.append(line.strip())
            if line.startswith('[DJTT-NATIVE-INPUT] '): diagnostics.append(line.strip())
            if line.startswith('[TEST-STATE] '):
                row = json.loads(line[13:])
                samples.extend(x for x in row.get('fighters', []) if x['slot'] == 0)
    if len(homes) != 1: raise ValueError('Map Back did not use exactly one original home lifecycle')
    if not samples or any(x['cpu'] for x in samples): raise ValueError('input probe lacks a human P1')
    counts = {}
    trace = root / 'input-trace.csv'
    if trace.exists():
        with trace.open() as stream:
            for row in csv.DictReader(stream):
                stage = row['stage']; counts[stage] = counts.get(stage, 0) + 1
    result = dict(schema=Controller.policy, source_startup=proof, original_home=homes,
        p1_samples=len(samples), p1_nonzero_held=sum(bool(x['held']) for x in samples),
        p1_nonzero_stick=sum(bool(x['stick_x'] or x['stick_y']) for x in samples),
        p1_input_delivered=any(x['held'] or x['stick_x'] or x['stick_y'] for x in samples),
        native_diagnostics=diagnostics, trace_stage_counts=counts,
        scope='Automated input-path reproduction only. No human hardware input qualification, scripted attack, win, result or credit.')
    result['movement_trace'] = movement_trace(trace)
    write_once(root / 'input-observation.json', json_bytes(result))
    if not result['p1_input_delivered'] or not result['movement_trace']['complete_human_p1_path']:
        raise ValueError('native P1 movement did not pass the complete host-to-fighter input path')
    return result


if __name__ == '__main__':
    import harness
    p = parser(); p.description = __doc__
    p.add_argument('--input-route', choices=('direct', 'virtual'), default='virtual')
    p.add_argument('--controller-return',action='store_true',help='Qualify movement after original per-slot controller-ID finalization')
    opts = p.parse_args()
    Controller.original_controller_return=opts.controller_return
    if not opts.run or opts.commit_copy: raise SystemExit('requires --run and refuses --commit-copy')
    original_run = harness.run_game
    def traced_run(*args, **kwargs):
        env = kwargs['env']
        env.update(RECOMP_INPUT_NO_PADS='1', RECOMP_INPUT_VIRTUAL_PADS='1', RECOMP_INPUT_IGNORE_FOCUS='1',
            RECOMP_INPUT_TRACE=str(opts.work / 'input-trace.csv'), RECOMP_INPUT_TRACE_LIMIT='2000000',
            RECOMP_TEST_PAD_DUMP='1', RECOMP_DJTT_NATIVE_INPUT_DIAGNOSTICS='1')
        if opts.input_route == 'virtual': env['RECOMP_PAD_SCRIPT_VIRTUAL'] = '1'
        if opts.input_route == 'virtual': kwargs['tail'] = TIMELINE
        return original_run(*args, **kwargs)
    Controller.host_timeline = opts.input_route == 'virtual'
    harness.run_game = traced_run
    try:
        result = run(opts, controller_type=Controller, policy=Controller.policy, human=True,
            assisted=True, auditor=audit, isolated_workdir=True)
        write_once(opts.work / 'input-route.json', json_bytes(dict(route=opts.input_route, host_timeline=Controller.host_timeline)))
        print(json.dumps(result, indent=2))
    finally:
        harness.run_game = original_run
