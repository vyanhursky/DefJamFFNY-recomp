#!/usr/bin/env python3
"""Three induced SE6 native wins, original stage pages, then Crib/phone/save.

Only a genuine offered source Map choice starts the event. Normal native
health/state KO routines exercise outcomes; test progress is never published.
"""
import json
from pathlib import Path
from djtt_native_automatic_probe import Probe
from djtt_native_hub_cycles import Mux
from djtt_native_player_session import controller_type
from djtt_native_full_hub_cycles import run as native_run,parser
from djtt_native_compound_next import admission,request,POLICY as ROUND
from djtt_native_automatic import require
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_checkpoint import encode
from djtt_story_campaign_continuous import publish
from djtt_test_ko import request as ko_request,POLICY as KO_POLICY
POLICY='djtt-native-controlled-compound6-three-wins-save-1'


class CompoundMux(Mux):
    def arm(self,serial,elapsed,checkpoint):
        o=self.owner
        if serial==o.serial:return super().arm(serial,elapsed,checkpoint)
        require(serial==o.serial+1==len(self.releases)+1 and 2<=serial<=100,'compound native epoch differs')
        cp,plan,proof=admission(o.root,o.services,o.serial,o.child.actions,o.child.results,o.child.events,o.last_log,o.who['native_profile_index'])
        require(checkpoint==plan['checkpoint_sha256'],'compound released source checkpoint differs')
        proof['token']=digest(o.hub.encode());raw=json_bytes(proof)
        hashes={k:proof[k]for k in('parent_plan','result','summary','receipt','checkpoint','plan')}
        hashes.update(token=proof['token'],proof=digest(raw))
        wire=request(profile=o.who['native_profile_index'],parent=o.serial,stage=proof['parent_stage'],
            next_stage=proof['next_stage'],stage_count=proof['stage_count'],lineup=proof['lineup_sha256'],**hashes)
        o.serial=serial;folder=o.folder();folder.mkdir()
        for name,data in [('automatic-proof.json',raw),('automatic-request.txt',wire),('automatic-checkpoint.json',encode(cp))]:write_once(folder/name,data)
        publish(o.root/'automatic-proof.json',raw);publish(o.root/'automatic.txt',wire)
        row=dict(serial=serial,parent=serial-1,elapsed=elapsed,checkpoint=checkpoint,plan_sha256=proof['plan'],
            request_sha256=digest(wire),proof_sha256=digest(raw),automatic=True)
        self.releases.append(row);write_once(folder/'launch.json',json_bytes(row));o.automatic_events.append(row)


class CompoundProbe(Probe):
    policy=POLICY
    startup_only=False
    expected_stages=(0,1,2)
    expected_winners=(0,0,0)
    allowed_outcomes=frozenset({(1,2)})
    deadline_seconds=1100
    # The native screenshot queue consumes entries in order. Source prelude
    # pages1..6 precede round1, pages7/8 follow it, pages9/10 follow round2.
    # Raw backbuffer shots do not qualify ImGui overlay presentation.
    shot_schedule='@djtt.scene.page,0.251,@djtt.scene.page#2,0.252,@djtt.scene.page#3,0.253,@djtt.scene.page#4,0.254,@djtt.scene.page#5,0.255,@djtt.scene.page#6,0.256,@djtt.native.input-bound(1),1.001,@djtt.scene.page#7,0.257,@djtt.scene.page#8,0.258,@djtt.native.input-bound(2),1.002,@djtt.scene.page#9,0.259,@djtt.scene.page#10,0.260,@djtt.native.input-bound(3),1.003'

    @staticmethod
    def configure_arguments(args):
        args.pause_on_initialization=False;args.stop_after_start=None
        return args
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.mux=CompoundMux(self);self.ko_bound={};self.ko_requests=[]
    def configuration_context(self,config):
        config=super().configuration_context(config)
        config.update(native_automatic_policy=ROUND,native_controlled_outcome=KO_POLICY,
            human_combat_qualified=False,expected_compound_wins=self.expected_winners.count(0))
        return config
    def environment_context(self,env):
        env=super().environment_context(env)
        env.update(RECOMP_DJTT_UI_SHOT_ANCHORS='1',RECOMP_DJTT_NATIVE_COMPOUND_NEXT='1',RECOMP_DJTT_TEST_KO='1',
            RECOMP_DJTT_TEST_KO_REQUEST=str(self.root/'ko-request.txt'),RECOMP_DJTT_TEST_KO_EVIDENCE=str(self.root))
        return env
    def check_controlled_plan(self,plan,serial):
        require(plan['sequence']==6 and 1<=serial<=len(self.expected_stages) and plan['compound']['stage']==self.expected_stages[serial-1],'controlled compound plan/stage differs')
    def advance(self,tail,elapsed):
        done=super().advance(tail,elapsed)
        if self.phase=='combat'and self.child is not None:
            serial=self.serial;folder=self.root/f'epochs/{serial:04d}';initial=self.root/f'session/match-{serial:04d}-initial.bin'
            bound=any(r['text'].startswith(f'[DJTT-NATIVE-HUB] INPUT-BOUND serial={serial} ')for r in self.trace.events)
            if bound and serial not in self.ko_bound:self.ko_bound[serial]=elapsed
            if bound and elapsed-self.ko_bound[serial]>=3 and initial.exists()and initial.stat().st_size==10960 and not(folder/'test-ko-request.txt').exists():
                plan=self.child.plan;self.check_controlled_plan(plan,serial)
                packed=(self.root/f'session/plan-{serial:04d}.txt').read_bytes()
                wire=ko_request(serial,self.expected_winners[serial-1],180,plan['presentation']['native_match_type'],plan['opponent_core'],digest(initial.read_bytes()),digest(packed))
                write_once(folder/'test-ko-request.txt',wire);publish(self.root/'ko-request.txt',wire)
                self.ko_requests.append(dict(serial=serial,request_sha256=digest(wire),elapsed=elapsed))
        return done
    def report_context(self,report):
        report=super().report_context(report)
        report.update(outcome_policy=KO_POLICY,human_wins=0,combat_scoring_qualified=False,controlled_requests=self.ko_requests)
        return report


def run(opts):
    from djtt_native_compound_controlled_audit import audit
    source=json.loads(opts.source.read_text());kind=type('ControlledCompoundQA',(CompoundProbe,controller_type(source,qa_fights=3)),{})
    require(not opts.commit_copy,'controlled compound outcomes require the separate QA persistence workstream')
    return native_run(opts,controller_type=kind,policy=POLICY,auditor=audit,isolated_workdir=True)


if __name__=='__main__':
    p=parser();p.description=__doc__;print(json.dumps(run(p.parse_args()),indent=2))
