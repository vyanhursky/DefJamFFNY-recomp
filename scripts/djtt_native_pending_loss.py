#!/usr/bin/env python3
"""One actual pending Jervis loss → first source hub → native phone/SaveQuit.

Private fork only. No initial hub/Map, supplied result, win, copied publication
or canonical app resume. Native first-pending-return support is a separate gate.
"""
import json
import os
from pathlib import Path
from types import SimpleNamespace
from djtt_native_pending_runtime import prepare
from djtt_native_pending_startup import Controller as Startup
from djtt_native_manual_hub import Controller as Manual,QAController as ReturnedQA
from djtt_native_full_hub_cycles import Controller as FullHub,finish_mount
from djtt_native_automatic import require
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_checkpoint import encode
from djtt_story_campaign_continuous import GuardedPoll,RuntimeFaultGate,RecordingSpaceGate,publish
from djtt_native_hub_cycles import arguments,Trace
from djtt_native_map_projection import projected_venues,POLICY_HASH as MAP_POLICY
from djtt_native_return_completion import POLICY as RETURN_POLICY
from djtt_story_capture import read_capture
from djtt_campaign_plan import plan_bytes
from djtt_crew_health import mounted_source
import djtt_campaign_prototype_native as native

POLICY='djtt-native-pending-jervis-actual-loss-native-save-1'


class Controller(GuardedPoll):
    policy=POLICY
    native_result_cleanup=True
    native_return_completion=RETURN_POLICY
    allowed_outcomes=frozenset({(2,1)})
    deadline_seconds=800
    def __init__(self,context):
        super().__init__();self.context=context;self.root=context.root;self.who=context.who;self.serial=1
        self.args=arguments(SimpleNamespace(arguments=Path(context.origin['arguments'])),self.root)
        self.args.data_root=self.root/'data';self.args.pause_on_initialization=False
        self.services=native.services_for(self.args);self.cp=context.cp;self.plan=self.services.plan(self.cp,1)
        require(plan_bytes(self.plan)==context.packed,'pending result services changed its actual source entry plan')
        self.asset=json.loads((self.root/'asset-proof.json').read_text())
        for name in('epochs/0001','provisional','scene-acks','ui-input','return-visits'):(self.root/name).mkdir(parents=True)
        write_once(self.root/'provisional/0001-before.json',encode(self.cp))
        config,*_=native.configuration_for(self.args,self.cp,self.cp,self.services,mounted_source(self.root/'data/extracted'))
        config.update(native_pending_entry=self.policy,native_pending_fork=digest(json_bytes(context.origin)),
            native_map_projection=MAP_POLICY,native_input_policy='native-typed-port-snapshot-and-rebind-1',
            native_return_completion=RETURN_POLICY,menu_policy=self.policy,
            frontend='Original native profile-only loading and required fight, then the first genuine source hub/native phone/SaveQuit.')
        write_once(self.root/'configuration.json',json_bytes(self.configuration_context(config)))
        self.startup=Startup(self.root,self.plan,self.who,context.token)
        self.child=native.controller_for(self.args,self.services,self.cp,self.plan,self.root,RecordingSpaceGate(self.root),menu=None)
        self.phase='entry';self.startup_boundary=None;self.initial=None;self.faults=RuntimeFaultGate();self.trace=Trace()
        self.pulses=[];self.returns=[];self.at=0;self.call_start=0;self.manual_return=None
    def configuration_context(self,config):return config
    def environment_context(self,env):return env
    def outcome_report(self):return {}
    def folder(self):return self.root/'epochs/0001'
    def return_parent_token(self):return self.context.token.decode()
    def map_venues(self,hub):return projected_venues(hub,self.services)
    def prepare_return(self,tail,elapsed):return FullHub.prepare_return(self,tail,elapsed)
    def begin_return_visit(self,tail,elapsed,row):return Manual.begin_return_visit(self,tail,elapsed,row)
    def return_menu_adapter(self,tail,elapsed):return ReturnedQA.return_menu_adapter(self,tail,elapsed)
    def feed_return(self,tail,elapsed):return Manual.feed_return(self,tail,elapsed)
    def advance(self,tail,elapsed):
        from djtt_story_campaign_native import native_processes
        if elapsed>=getattr(self,'next_process_check',0):
            require(len(native_processes())<=1,'another native workstream started; stopping only this pending test')
            self.next_process_check=elapsed+2
        self.faults.check(tail.path);self.trace.poll(tail.path)
        require(not(self.root/'session/plan-0002.txt').exists()
            and not list((self.root/'session').glob('match-0002-*')),'pending single-result gate crossed another fight')
        if self.phase=='entry':
            if self.startup.advance(tail,elapsed):
                bound=[x for x in self.trace.events if x['text'].startswith('[DJTT-NATIVE-HUB] INPUT-BOUND serial=1 ')]
                require(len(bound)==1,'pending actual startup boundary differs')
                self.initial=self.startup.initial
                self.startup_boundary=dict(log_end=bound[0]['log_end'],input_bound_elapsed=self.startup.bound_at,
                    elapsed=elapsed,initialization=self.initial,zero_results_at_boundary=True)
                write_once(self.root/'startup-boundary.json',json_bytes(self.startup_boundary));self.phase='combat'
        elif self.phase=='combat':
            capture=self.root/'session/match-0001-result.bin'
            if capture.exists()and capture.stat().st_size==20416:
                actual=read_capture(capture.read_bytes())
                require((actual['winners'],actual['losers'])in self.allowed_outcomes,'pending gate received a different actual outcome; no next result admitted')
            self.child.advance(tail,elapsed)
            require(not self.child.error,self.child.error or'pending source controller failed')
            if self.child.finished is not None:self.prepare_return(tail,elapsed)
        elif self.phase in('returning','returned-hub'):
            if Manual.advance(self,tail,elapsed):return True
        require(elapsed<self.deadline_seconds,'pending actual-loss/native-save deadline exceeded')
        publish(self.root/'progress.json',json_bytes(dict(phase=self.phase,elapsed=elapsed,
            startup_boundary=self.startup_boundary,events=self.child.events,returns=self.returns)))
        return False


def run(opts,*,preparer=prepare,controller_type=Controller,auditor=None):
    context=preparer(opts);root=context.root;ctl=controller_type(context)
    from djtt_story_campaign_native import native_processes
    from djtt_native_crib import NativeCribSetup
    import harness
    env=context.env
    env.update(RECOMP_DJTT_NATIVE_RETURN=str(root/'return.txt'),RECOMP_DJTT_NATIVE_HUB_NEXT=str(root/'next-capsule.txt'),
        RECOMP_DJTT_NATIVE_RESULT_CLEANUP='1',RECOMP_DJTT_NATIVE_REFRESH=str(root/'refresh.txt'),
        RECOMP_DJTT_NATIVE_REFRESH_CAPSULE=str(root/'refresh-capsule.txt'),RECOMP_DJTT_SCENE_ACK_DIR=str(root/'scene-acks'),
        RECOMP_DJTT_UI_INPUT_DIR=str(root/'ui-input'),RECOMP_PAD_LIVE=str(root/'live-pad.txt'),RECOMP_PAD_SCRIPT_FORMAT='seconds',
        RECOMP_DJTT_ORDINARY_EVENTS='1',RECOMP_DJTT_EXPANDED_STORY='1',RECOMP_DJTT_CREW_ACTORS='1',
        RECOMP_DJTT_MIXED_STORY='1',RECOMP_DJTT_EITHER_SCENE='1',RECOMP_DJTT_LOSS_SCENE='1',RECOMP_DJTT_NARRATION_AUDIO='1')
    env=ctl.environment_context(env)
    try:
        result=harness.run_game('djtt-'+root.name,stages=NativeCribSetup(context.who,fast=True).stages()[:2],
            shots='@djtt.native.input-bound(1),1.001,@game.getmatchsummary(,0.002,@getscreeninfo(story/crib#2,8.003',
            secs=850,story=True,controller=ctl,env=env,inherit_recomp=False,working_directory=context.runtime)
        report=dict(schema=ctl.policy,phase=ctl.phase,log=result.log,identity=result.identity,elapsed=result.elapsed,
            save_ok=result.save_ok,runtime_faults=harness.run_faults(result),controller_error=ctl.error,
            initialization=ctl.initial,crib_loading=ctl.startup.crib.proof,startup_boundary=ctl.startup_boundary,
            events=ctl.child.events,results=ctl.child.results,actions=ctl.child.actions,stop_reason=ctl.child.stop_reason,
            returns=ctl.returns,manual_native_return=ctl.manual_return,campaign_published=False,
            source_slot_unchanged=context.library.load('djtt',context.base['slot'])==context.before,
            stock_unchanged=mounted_source(root/'data/extracted')==context.stock and os.readlink(context.game)==context.old,captures=[])
        report.update(ctl.outcome_report())
        Manual.report_context(ctl,report)
        write_once(root/'run-evidence.json',json_bytes(report))
    finally:finish_mount(context.game,context.old,root/'data/extracted',isolated=True,processes=native_processes)
    from PIL import Image
    for i,path in enumerate(result.shots()):
        target=root/f'native-capture-{i:02d}.png';im=Image.open(path);im.save(target)
        report['captures'].append(dict(path=str(target),rgba_sha256=digest(im.convert('RGBA').tobytes())))
    write_once(root/'session.json',json_bytes(report))
    require(report['phase']=='done'and report['save_ok']and not report['runtime_faults']and not report['controller_error']
        and report['source_slot_unchanged']and report['stock_unchanged'],'pending actual-loss/native-save gate did not close/restored')
    write_once(root/'final-hub.json',ctl.hub.encode())
    from djtt_native_pending_loss_audit import audit
    accepted=(auditor or audit)(root);write_once(root/'acceptance.json',json_bytes(accepted));return accepted


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--pending',type=Path,required=True)
    p.add_argument('--work',type=Path,required=True);p.add_argument('--run',action='store_true')
    a=p.parse_args();print(json.dumps(run(a),indent=2))
