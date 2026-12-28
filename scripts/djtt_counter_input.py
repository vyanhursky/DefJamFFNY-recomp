"""Ordinary live pad input for a counter/get-up research bout.

Observes existing paired boundaries, targeting the native dash opportunity seen
before the saved counter. This is host-polled input, not deterministic replay.
"""
import struct
import json
from djtt_getup_input import GroundedGetupInput
from djtt_combat_capture import PAIR_PAYLOAD,PAYLOAD
from djtt_story_rewards import read


class CounterGetupInput(GroundedGetupInput):
    def __init__(self,*args):
        super().__init__(*args);self.successes={};self.last_probe=-10.

    def poll(self,elapsed):
        if self.disabled or not self.trace.exists():return
        stride=64+PAIR_PAYLOAD;latest=None
        with self.trace.open('rb')as stream:
            stream.seek(self.position)
            while True:
                raw=stream.read(stride)
                if len(raw)!=stride:break
                h=struct.unpack_from('<16I',raw);actor=raw[64:64+0x12e8];other=raw[64+PAYLOAD:]
                if ((h[0],h[1],h[12],h[6])!=(0x32584344,2,PAIR_PAYLOAD,0x3b92e0) or
                        h[4] in self.seen_serials or read(actor,0x28)!=0 or read(actor,0x2c)!=97 or actor[0x937]&1 or
                        read(other,0x28)!=1 or read(other,0x2c)!=74 or not other[0x937]&1):
                    raise ValueError('counter input requires the expected paired native participants')
                self.position+=stride;self.seen_serials.add(h[4]);self.records+=1
                state=read(actor,0x30)
                if h[4]>self.last_serial:
                    self.last_serial=h[4];latest=(h[4],h[10],state,h[2],read(other,0x30))
                if h[2]==1 and h[3]==1 and state in (71,73) and h[13]>0:
                    if state not in self.successes:
                        self.successes[state]=dict(serial=h[4],simulation_step=h[10],native_state=state,points=h[13])
                        self.emit('back+lthumb:1000',elapsed,(h[4],h[10],state))
                if h[2]==9:self.disabled=True
        if set(self.successes)=={71,73}:self.disabled=True
        if latest is None or self.disabled or getattr(self,'observe_only',False):return
        if latest[2]in(21,22,26,27) and 71 not in self.successes and elapsed-self.last_press>=1.:
            self.emit('x:150',elapsed,latest);self.last_press=elapsed
        elif latest[2]in(1,2,3) and 73 not in self.successes:
            if latest[4]==72 and elapsed-self.last_press>=.3:
                self.emit('x:150',elapsed,latest);self.last_press=elapsed
            elif elapsed-self.last_probe>=3. and elapsed-self.last_press>=1.:
                self.emit('x:150',elapsed,latest);self.last_press=elapsed;self.last_probe=elapsed

    def snapshot(self):
        return dict(policy='observed-native-counter-getup-pad-pulses-2',commands=self.commands,
            successful_actions=list(self.successes.values()),records_read=self.records,disabled=self.disabled,
            limits=['Ordinary pad presses only; no actor/health/AI/result writes.',
                'Host-polled existing boundaries, not deterministic step input.',
                'Stops after both successful actions or first result; never drives Manny.'])


class SampledCounterGetupInput(CounterGetupInput):
    """Use existing regular telemetry; sparse financial boundaries miss windups."""
    def __init__(self,*args):
        super().__init__(*args);self.observe_only=True
        self.log_position=0;self.log_rest=b'';self.sample_step=0;self.injured=False

    def poll_samples(self,path,elapsed):
        if self.disabled:return
        latest=None
        with open(path,'rb')as stream:
            stream.seek(self.log_position)
            while block:=stream.read(65536):
                self.log_position+=len(block);lines=(self.log_rest+block).split(b'\n');self.log_rest=lines.pop()
                for line in lines:
                    if not line.startswith(b'[TEST-STATE] '):continue
                    row=json.loads(line[len(b'[TEST-STATE] '):])
                    if row.get('match')==1 and row.get('step',0)>self.sample_step:
                        self.sample_step=row['step'];latest=row
        if latest is None:return
        actors={a['slot']:a for a in latest['fighters']}
        if (set(actors)!={0,1} or actors[0]['character']!=97 or actors[0]['cpu'] or
                actors[1]['character']!=74 or not actors[1]['cpu']):
            raise ValueError('sampled input requires the retained opening participants')
        player,opponent=actors[0],actors[1]
        if player['health']<=0:return
        self.injured|=player['health']<player['health_max']
        if not self.injured:return  # Let the NPC establish first attack.
        state=player['state'];opportunity=opponent['state']==72
        if state in range(21,28):ready=elapsed-self.last_press>=.6
        elif state in (1,2,3) and 73 not in self.successes:
            ready=elapsed-self.last_press>=(.3 if opportunity else 1.)
        else:ready=False
        if ready:
            self.emit('x:150',elapsed,(self.last_serial,self.sample_step,state));self.last_press=elapsed
            self.commands[-1]['sampled_opponent_state']=opponent['state']

    def snapshot(self):
        report=super().snapshot();report.update(policy='sampled-native-counter-getup-pad-pulses-2',
            latest_sample_step=self.sample_step,waited_for_injury=True)
        return report
