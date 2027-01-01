#!/usr/bin/env python3
"""Bounded human pending Jervis win -> confirmed N.O.R.E. startup.

The separate --startup-check is unattended, supplies no result and stops at
Jervis input readiness. Neither mode publishes a campaign or credits a slot.
"""
import json
import os
from pathlib import Path
from types import SimpleNamespace
from campaign_native_pending import verify_source
from djtt_native_automatic import require
from djtt_native_pending_runtime import prepare
from djtt_native_pending_startup import Controller as Startup
from djtt_native_hub_cycles import arguments,Trace
from djtt_native_story_next import admission,request
from djtt_native_covered_loop import COVER
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_checkpoint import encode
from djtt_story_campaign_continuous import GuardedPoll,RuntimeFaultGate,RecordingSpaceGate,publish
from djtt_campaign_plan import plan_bytes
from djtt_crew_health import mounted_source
import djtt_campaign_prototype_native as native

POLICY='djtt-native-pending-player-jervis-nore-startup-1'
STARTUP='djtt-native-pending-player-jervis-first-start-check-1'


def player_environment(base,*,assisted,startup_check):
    require(type(assisted)is bool and type(startup_check)is bool,'pending player input contract differs')
    env=dict(base)
    for key in native.native_input_environment(False,menu_guard=True):env.pop(key,None)
    env.update(native.native_input_environment(True,menu_guard=True))
    for key in ('RECOMP_PAD_SCRIPT_KEYS',*native.assistance_environment(True)):env.pop(key,None)
    env.update(native.assistance_environment(assisted))
    if startup_check:env['RECOMP_INPUT_IGNORE_FOCUS']='1'
    env['RECOMP_DJTT_NATIVE_STORY_NEXT']='1';env['RECOMP_DJTT_NATIVE_TRANSITION_COVER']='1'
    return env


def validate_input(env,*,policy,assisted,startup_check):
    from djtt_test_ko import require_natural_outcome_environment
    require_natural_outcome_environment(env)
    require(type(assisted)is bool and type(startup_check)is bool and policy==(STARTUP if startup_check else POLICY),
        'pending player input ownership policy differs')
    wanted=player_environment({},assisted=assisted,startup_check=startup_check)
    require(all(env.get(k)==v for k,v in wanted.items())and all(env.get(k)is None for k in
        ('RECOMP_INPUT_NO_PADS','RECOMP_INPUT_VIRTUAL_PADS','RECOMP_PAD_SCRIPT_VIRTUAL','RECOMP_PAD_SCRIPT_KEYS')),
        'pending player physical-input environment differs')
    if not assisted:require(all(env.get(k)in(None,'0','off')for k in native.assistance_environment(True)),
        'pending player declared no assistance but cheats are enabled')


def configured_arguments(origin,root,*,assisted,startup_check):
    args=arguments(SimpleNamespace(arguments=Path(origin['arguments'])),root)
    args.data_root=root/'data';args.pause_on_initialization=False
    args.human_playtest=True;args.assist=assisted;args.passive_chain=False
    args.confirm_frontend=startup_check;args.initialization_only=startup_check
    args.stop_after_start=1 if startup_check else 2
    return args


def configuration(root,cp,services,args,origin,policy):
    config,*_=native.configuration_for(args,cp,cp,services,mounted_source(root/'data/extracted'))
    config.update(native_pending_player=policy,native_pending_fork=digest(json_bytes(origin)),
        native_input_policy='native-typed-port-snapshot-and-rebind-1',native_transition_cover=COVER,
        frontend='Original native profile-only loading; human Jervis win and source-confirmed automatic N.O.R.E. startup. No campaign publication.')
    return config


class Mux:
    def __init__(self,owner):self.owner=owner;self.releases=[]
    def poll(self,tail,elapsed,live):pass
    def arm(self,serial,elapsed,checkpoint):
        o=self.owner
        require(not o.startup_check and serial==2 and o.serial==1 and not self.releases,
            'pending player crossed its single winning edge')
        cp,plan,proof=admission(o.root,o.services,1,o.child.actions,o.child.results,o.child.events,o.last_log,o.who['native_profile_index'])
        require(checkpoint==plan['checkpoint_sha256'],'pending winning released checkpoint differs')
        proof['token']=o.context.token.decode();raw=json_bytes(proof)
        hashes={k:proof[k]for k in('parent_plan','result','summary','receipt','checkpoint','plan')}
        hashes.update(token=proof['token'],proof=digest(raw))
        wire=request(profile=o.who['native_profile_index'],parent=1,parent_event=70,event=75,**hashes)
        folder=o.root/'epochs/0002';folder.mkdir()
        for name,data in [('automatic-proof.json',raw),('automatic-request.txt',wire),('automatic-checkpoint.json',encode(cp))]:write_once(folder/name,data)
        publish(o.root/'automatic-proof.json',raw);publish(o.root/'automatic.txt',wire)
        row=dict(serial=2,parent=1,elapsed=elapsed,checkpoint=checkpoint,plan_sha256=proof['plan'],
            request_sha256=digest(wire),proof_sha256=digest(raw),automatic=True)
        write_once(folder/'launch.json',json_bytes(row));self.releases.append(row);o.serial=2


class Controller(GuardedPoll):
    def pending_session_policy(self,startup_check):return STARTUP if startup_check else POLICY
    def pending_session_arguments(self,context,*,assisted,startup_check):
        return configured_arguments(context.origin,self.root,assisted=assisted,startup_check=startup_check)
    def pending_session_configuration(self,config):return config
    def __init__(self,context,*,assisted,startup_check):
        super().__init__();self.context=context;self.root=context.root;self.who=context.who
        self.assisted=assisted;self.startup_check=startup_check;self.policy=self.pending_session_policy(startup_check)
        self.args=self.pending_session_arguments(context,assisted=assisted,startup_check=startup_check)
        self.services=native.services_for(self.args);self.plan=self.services.plan(context.cp,1)
        require(plan_bytes(self.plan)==context.packed,'pending player starting plan differs')
        for name in('epochs/0001','provisional','scene-acks','ui-input'):(self.root/name).mkdir(parents=True)
        write_once(self.root/'provisional/0001-before.json',encode(context.cp))
        write_once(self.root/'configuration.json',json_bytes(self.pending_session_configuration(configuration(self.root,context.cp,self.services,self.args,context.origin,self.policy))))
        write_once(self.root/'player-session.json',json_bytes(dict(policy=self.policy,assisted=assisted,startup_check=startup_check,
            source_fork_sha256=digest(json_bytes(context.origin)))))
        self.startup=Startup(self.root,self.plan,self.who,context.token);self.mux=Mux(self)
        self.child=native.controller_for(self.args,self.services,context.cp,self.plan,self.root,RecordingSpaceGate(self.root),subsequent_menus=self.mux)
        self.phase='entry';self.serial=1;self.boundary=None;self.faults=RuntimeFaultGate();self.trace=Trace();self.next_process_check=0
    def guard_frontier(self):
        require(not list((self.root/'session').glob('match-0002-result.bin'))and not(self.root/'session/plan-0003.txt').exists(),
            'pending player test crossed the next result boundary')
    def source_finished(self,tail,elapsed):
        require(self.serial==2 and self.child.stop_reason=='next-fight-initialized'and len(self.child.events)==len(self.child.results)==1,
            'pending player reached an unsupported source boundary; physical result retained')
        bound=[r for r in self.trace.events if r['text'].startswith('[DJTT-NATIVE-HUB] INPUT-BOUND serial=2 ')]
        if bound and elapsed-self.child.finished>=4:self.phase='done';return True
        return False
    def advance(self,tail,elapsed):
        from djtt_story_campaign_native import native_processes
        if elapsed>=self.next_process_check:
            require(len(native_processes())<=1,'another native workstream started; stopping only this pending player test')
            self.next_process_check=elapsed+2
        self.last_log=tail.path;self.faults.check(tail.path);self.trace.poll(tail.path)
        self.guard_frontier()
        if self.phase=='entry':
            if self.startup.advance(tail,elapsed):
                rows=[r for r in self.trace.events if r['text'].startswith('[DJTT-NATIVE-HUB] INPUT-BOUND serial=1 ')]
                require(len(rows)==1,'pending player first input binding differs')
                self.boundary=dict(log_end=rows[0]['log_end'],input_bound_elapsed=self.startup.bound_at,elapsed=elapsed,
                    initialization=self.startup.initial,zero_results_at_boundary=True)
                write_once(self.root/'startup-boundary.json',json_bytes(self.boundary))
                write_once(self.root/'ready.json',json_bytes(dict(serial=1,elapsed=elapsed,assisted=self.assisted,startup_check=self.startup_check)))
                self.phase='done'if self.startup_check else'combat'
                if self.startup_check:return True
        else:
            self.child.advance(tail,elapsed);require(not self.child.error,self.child.error or'pending player source controller failed')
            if self.child.finished is not None and self.source_finished(tail,elapsed):return True
        require(elapsed<(300 if self.startup_check else 2400),'pending player deadline exceeded')
        publish(self.root/'progress.json',json_bytes(dict(phase=self.phase,elapsed=elapsed,serial=self.serial,
            events=self.child.events,automatic_events=self.mux.releases)))
        return False


def run(opts,*,controller_type=Controller,auditor=None):
    from djtt_native_full_hub_cycles import finish_mount
    from djtt_story_campaign_native import native_processes
    from djtt_native_crib import NativeCribSetup
    import harness
    require(type(opts.assist)is bool and type(opts.startup_check)is bool,'pending player options differ')
    context=prepare(opts,verifier=verify_source);root=context.root
    ctl=controller_type(context,assisted=opts.assist,startup_check=opts.startup_check)
    env=player_environment(context.env,assisted=opts.assist,startup_check=opts.startup_check)
    env.update(RECOMP_DJTT_NATIVE_AUTOMATIC=str(root/'automatic.txt'),RECOMP_DJTT_NATIVE_AUTOMATIC_PROOF=str(root/'automatic-proof.json'),
        RECOMP_DJTT_NATIVE_RESULT_CLEANUP='1',RECOMP_DJTT_SCENE_ACK_DIR=str(root/'scene-acks'),RECOMP_DJTT_UI_INPUT_DIR=str(root/'ui-input'),
        RECOMP_PAD_LIVE=str(root/'live-pad.txt'),RECOMP_PAD_SCRIPT_FORMAT='seconds',RECOMP_DJTT_ORDINARY_EVENTS='1',
        RECOMP_DJTT_EXPANDED_STORY='1',RECOMP_DJTT_CREW_ACTORS='1',RECOMP_DJTT_MIXED_STORY='1',
        RECOMP_DJTT_EITHER_SCENE='1',RECOMP_DJTT_LOSS_SCENE='1',RECOMP_DJTT_NARRATION_AUDIO='1')
    if hasattr(ctl,'environment_context'):env=ctl.environment_context(env)
    try:
        result=harness.run_game('djtt-'+root.name,stages=NativeCribSetup(context.who,fast=True).stages()[:2],
            shots='@djtt.native.input-bound(1),1.001,@djtt.native.input-bound(2),1.002',secs=320 if opts.startup_check else 2450,
            story=True,controller=ctl,env=env,inherit_recomp=False,working_directory=context.runtime)
        report=dict(schema=ctl.policy,phase=ctl.phase,log=result.log,identity=result.identity,elapsed=result.elapsed,
            save_ok=result.save_ok,runtime_faults=harness.run_faults(result),controller_error=ctl.error,
            initialization=ctl.startup.initial,initializations=ctl.child.initial_seen,crib_loading=ctl.startup.crib.proof,
            startup_boundary=ctl.boundary,events=ctl.child.events,results=ctl.child.results,actions=ctl.child.actions,
            stop_reason=ctl.child.stop_reason,automatic_events=ctl.mux.releases,campaign_published=False,
            source_slot_unchanged=context.library.load('djtt',context.base['slot'])==context.before,
            stock_unchanged=mounted_source(root/'data/extracted')==context.stock and os.readlink(context.game)==context.old,captures=[])
        if hasattr(ctl,'report_context'):report=ctl.report_context(report)
        write_once(root/'run-evidence.json',json_bytes(report))
    finally:finish_mount(context.game,context.old,root/'data/extracted',isolated=True,processes=native_processes)
    from PIL import Image
    for i,path in enumerate(result.shots()):
        target=root/f'native-capture-{i:02d}.png';im=Image.open(path);im.save(target)
        report['captures'].append(dict(path=str(target),rgba_sha256=digest(im.convert('RGBA').tobytes())))
    write_once(root/'session.json',json_bytes(report))
    from djtt_native_pending_player_audit import audit
    accepted=(auditor or audit)(root);write_once(root/'acceptance.json',json_bytes(accepted));return accepted


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pending',type=Path,required=True);p.add_argument('--work',type=Path,required=True)
    p.add_argument('--run',action='store_true');p.add_argument('--assist',action='store_true');p.add_argument('--startup-check',action='store_true')
    print(json.dumps(run(p.parse_args()),indent=2))
