"""Ordinary live pad pulses from observed grounded state; never writes actors.

This is a research input recipe, not simulation-step deterministic replay.
The final complete trace and economic policy still decide acceptance.
"""
from pathlib import Path
import struct
from djtt_combat_capture import PAIR_PAYLOAD
from djtt_story_rewards import read


class GroundedGetupInput:
    def __init__(self,trace,live_path):
        self.trace=Path(trace);self.live_path=Path(live_path);self.live_path.write_text('',encoding='ascii')
        self.position=0;self.last_serial=0;self.last_press=-10.;self.success=None;self.disabled=False
        self.commands=[];self.records=0;self.seen_serials=set()

    def emit(self,command,elapsed,row):
        with self.live_path.open('a',encoding='ascii') as stream:stream.write(command+'\n')
        self.commands.append(dict(command=command,observed_seconds=elapsed,serial=row[0],
            simulation_step=row[1],native_state=row[2]))

    def poll(self,elapsed):
        if self.disabled or not self.trace.exists():return
        stride=64+PAIR_PAYLOAD;latest=None
        with self.trace.open('rb') as stream:
            stream.seek(self.position)
            while True:
                raw=stream.read(stride)
                if len(raw)!=stride:break
                h=struct.unpack_from('<16I',raw);actor=raw[64:64+0x12e8]
                if ((h[0],h[1],h[12],h[6])!=(0x32584344,2,PAIR_PAYLOAD,0x3b92e0) or
                        h[4] in self.seen_serials or read(actor,0x28)!=0 or read(actor,0x2c)!=97 or actor[0x937]&1):
                    raise ValueError('grounded input requires the expected complete native player observations')
                self.position+=stride;self.seen_serials.add(h[4]);self.records+=1
                state=read(actor,0x30)
                # Outer records are emitted at return, after nested callees.
                # Pick the newest logical observation, not the last file row.
                if h[4]>self.last_serial:
                    self.last_serial=h[4];latest=(h[4],h[10],state,h[2])
                if h[2]==1 and h[3]==1 and state==71 and h[13]>0:
                    self.success=dict(serial=h[4],simulation_step=h[10],native_state=state,points=h[13])
                if h[2]==9:self.disabled=True
        if latest is None:return
        if self.success is not None:
            self.emit('back+lthumb:150',elapsed,latest);self.disabled=True
        elif not self.disabled and latest[3] in (3,6) and latest[2] in (21,22,26,27) and elapsed-self.last_press>=1.:
            self.emit('x:150',elapsed,latest);self.last_press=elapsed

    def snapshot(self):
        return dict(policy='observed-grounded-native-pad-pulses-2',commands=self.commands,
            successful_getup_observed=self.success,records_read=self.records,disabled=self.disabled,
            limits=['Only ordinary pad input and a recorder mark; no actor/health/AI/result writes.',
                'Observations occur at existing combat boundaries; host polling is not deterministic step input.',
                'Input stops after an observed get-up award and before the next campaign event.'])
