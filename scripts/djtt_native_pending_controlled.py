#!/usr/bin/env python3
"""Disposable integration QA: original native KO -> source Jervis win -> N.O.R.E.

This is an induced outcome, not player/combat/scoring acceptance. Never publishes
an application slot. Old human and passive auditors reject this environment.
"""
import json,os
from pathlib import Path
from types import SimpleNamespace
import djtt_campaign_prototype_native as native
from campaign_native_pending import verify_source
from djtt_native_pending_runtime import prepare
from djtt_native_pending_startup import Controller as Startup
from djtt_native_pending_player import Controller as PlayerController,Mux
from djtt_native_hub_cycles import arguments,Trace
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_checkpoint import encode
from djtt_story_campaign_continuous import GuardedPoll,RuntimeFaultGate,RecordingSpaceGate,publish
from djtt_campaign_plan import plan_bytes
from djtt_crew_health import mounted_source
from djtt_native_automatic import require
from djtt_test_ko import request as ko_request,POLICY as KO_POLICY
POLICY='djtt-native-controlled-jervis-nore-startup-1'


def configured_arguments(origin,root):
    args=arguments(SimpleNamespace(arguments=Path(origin['arguments'])),root)
    args.data_root=root/'data';args.pause_on_initialization=False
    args.human_playtest=False;args.assist=False;args.passive_chain=True
    args.confirm_frontend=True;args.initialization_only=False;args.stop_after_start=2
    return args


def configuration(root,cp,services,args,origin):
    config,*_=native.configuration_for(args,cp,cp,services,mounted_source(root/'data/extracted'))
    config.update(native_controlled_outcome=KO_POLICY,native_pending_fork=digest(json_bytes(origin)),
        human_playtest=False,combat_scoring_qualified=False,campaign_published=False,
        frontend='TEST ONLY original native health/state24 KO, autonomous source page acknowledgements and N.O.R.E. startup.')
    return config


class Controller(PlayerController):
    policy=POLICY
    deadline_seconds=420
    shot_schedule="@djtt.native.input-bound(1),1.001,@djtt.native.input-bound(2),1.002"
    def configure_arguments(self,context):return configured_arguments(context.origin,self.root)
    def configuration_context(self,config):return config
    def environment_context(self,env):return env
    def report_context(self,report):return report
    def __init__(self,context):
        GuardedPoll.__init__(self);self.context=context;self.root=context.root;self.who=context.who
        self.assisted=False;self.startup_check=False
        self.args=self.configure_arguments(context)
        self.services=native.services_for(self.args);self.plan=self.services.plan(context.cp,1)
        require(plan_bytes(self.plan)==context.packed,'pending player starting plan differs')
        for name in('epochs/0001','provisional','scene-acks','ui-input'):(self.root/name).mkdir(parents=True)
        write_once(self.root/'provisional/0001-before.json',encode(context.cp))
        write_once(self.root/'configuration.json',json_bytes(self.configuration_context(configuration(self.root,context.cp,self.services,self.args,context.origin))))
        self.startup=Startup(self.root,self.plan,self.who,context.token);self.mux=Mux(self)
        self.child=native.controller_for(self.args,self.services,context.cp,self.plan,self.root,RecordingSpaceGate(self.root),subsequent_menus=self.mux)
        self.phase='entry';self.serial=1;self.boundary=None;self.faults=RuntimeFaultGate();self.trace=Trace();self.next_process_check=0
    def advance(self,tail,elapsed):
        done=super().advance(tail,elapsed)
        if self.phase=='combat' and not(self.root/'ko-request.txt').exists():
            raw=(self.root/'session/match-0001-initial.bin').read_bytes()
            write_once(self.root/'ko-request.txt',ko_request(1,0,180,self.plan['presentation']['native_match_type'],
                self.plan['opponent_core'],digest(raw),digest(self.context.packed)))
        return done


def run(opts,*,controller_type=Controller,auditor=None):
    from djtt_native_full_hub_cycles import finish_mount
    from djtt_story_campaign_native import native_processes
    from djtt_native_crib import NativeCribSetup
    import harness
    context=prepare(opts,verifier=verify_source);root=context.root
    ctl=controller_type(context)
    env=dict(context.env)
    env.update(native.assistance_environment(False))
    env.update(RECOMP_DJTT_NATIVE_STORY_NEXT='1',RECOMP_DJTT_NATIVE_TRANSITION_COVER='1',
        RECOMP_DJTT_TEST_KO='1',RECOMP_DJTT_TEST_KO_REQUEST=str(root/'ko-request.txt'),RECOMP_DJTT_TEST_KO_EVIDENCE=str(root))
    env.update(RECOMP_DJTT_NATIVE_AUTOMATIC=str(root/'automatic.txt'),RECOMP_DJTT_NATIVE_AUTOMATIC_PROOF=str(root/'automatic-proof.json'),
        RECOMP_DJTT_NATIVE_RESULT_CLEANUP='1',RECOMP_DJTT_SCENE_ACK_DIR=str(root/'scene-acks'),RECOMP_DJTT_UI_INPUT_DIR=str(root/'ui-input'),
        RECOMP_PAD_LIVE=str(root/'live-pad.txt'),RECOMP_PAD_SCRIPT_FORMAT='seconds',RECOMP_DJTT_ORDINARY_EVENTS='1',
        RECOMP_DJTT_EXPANDED_STORY='1',RECOMP_DJTT_CREW_ACTORS='1',RECOMP_DJTT_MIXED_STORY='1',
        RECOMP_DJTT_EITHER_SCENE='1',RECOMP_DJTT_LOSS_SCENE='1',RECOMP_DJTT_NARRATION_AUDIO='1')
    env=ctl.environment_context(env)
    try:
        result=harness.run_game('djtt-'+root.name,stages=NativeCribSetup(context.who,fast=True).stages()[:2],
            shots=ctl.shot_schedule,secs=ctl.deadline_seconds,
            story=True,controller=ctl,env=env,inherit_recomp=False,working_directory=context.runtime)
        report=dict(schema=ctl.policy,outcome_policy=KO_POLICY,human_playtest=False,combat_scoring_qualified=False,phase=ctl.phase,log=result.log,identity=result.identity,elapsed=result.elapsed,
            save_ok=result.save_ok,runtime_faults=harness.run_faults(result),controller_error=ctl.error,
            initialization=ctl.startup.initial,initializations=ctl.child.initial_seen,crib_loading=ctl.startup.crib.proof,
            startup_boundary=ctl.boundary,events=ctl.child.events,results=ctl.child.results,actions=ctl.child.actions,
            stop_reason=ctl.child.stop_reason,automatic_events=ctl.mux.releases,campaign_published=False,
            source_slot_unchanged=context.library.load('djtt',context.base['slot'])==context.before,
            stock_unchanged=mounted_source(root/'data/extracted')==context.stock and os.readlink(context.game)==context.old,captures=[])
        report=ctl.report_context(report)
        write_once(root/'run-evidence.json',json_bytes(report))
    finally:finish_mount(context.game,context.old,root/'data/extracted',isolated=True,processes=native_processes)
    from PIL import Image
    for i,path in enumerate(result.shots()):
        target=root/f'native-capture-{i:02d}.png';im=Image.open(path);im.save(target)
        report['captures'].append(dict(path=str(target),rgba_sha256=digest(im.convert('RGBA').tobytes())))
    write_once(root/'session.json',json_bytes(report))
    from djtt_native_controlled_audit import audit
    accepted=(auditor or audit)(root);write_once(root/'acceptance.json',json_bytes(accepted));return accepted


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pending',type=Path,required=True);p.add_argument('--work',type=Path,required=True)
    p.add_argument('--run',action='store_true')
    print(json.dumps(run(p.parse_args()),indent=2))
