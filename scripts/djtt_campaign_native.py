#!/usr/bin/env python3
"""Versioned native campaign controller driven by verified offered-event plans.

One guarded native process. Each menu gate requires original progression and
provisional earnings; publication requires restored replay to match exactly.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
from djtt_animation import private_output
from djtt_campaign_plan import POLICIES,plan_bytes,read_initial
from djtt_campaign_services import PlanServices,PlanCheckedSettlement
from djtt_story_campaign import CampaignStore,digest,drive,json_bytes,write_once
from djtt_story_campaign_native import native_processes,validate_sources
from djtt_story_campaign_continuous import GuardedPoll,RuntimeFaultGate,RecordingSpaceGate,capture_run,publish
from djtt_story_checkpoint import encode


LIMITS=['Registered ordinary losses only; native CAP/stats/moves remain separate from the donor profile.',
    'One native process; original native health initialization from versioned event configuration.',
    'Provisional original-code carry is committed only after whole-save restoration and byte-identical replay.',
    'Explicit research scheduler; no full donor menu, arbitrary outcomes or unregistered events.']


def next_route(harness,number):
    if not 2<=number<=100:raise ValueError('next menu serial must be 2..100')
    n=number
    return harness.raw_stages([
        f'djtt.campaign.ready({n-1})=a@4+3x12',
        f'getscreeninfo(battle/cmtype#{n}=a@5+4x7',f'setmatchtype(#{n}=a@5+4x7',
        f'getscreeninfo(options/battleid#{n}=start@6+4x7',f'controllerbind(0#{n}=a@5+4x8',
        f'setbmcurrentuserindex(#{n}=a@5+5x6',
        f'controllersetup(0#{n}=right@4;a@6;right@10;a@12;a@16;a@20;a@24;a@28',
        f'controllersetup(1#{n}=a@24+4x6'])


def observed_run(directory,plan):
    n=plan['serial'];raw=(directory/f'match-{n:04d}-result.bin').read_bytes()
    observed=capture_run(directory,n,raw,True)
    path=directory/f'match-{n:04d}-initial.bin'
    observed.update(plan=plan,initial_path=str(path),initialization=read_initial(path.read_bytes(),plan),runtime_faults=[])
    return raw,observed


def screenshot_route(count):
    if not 1<=count<=100:raise ValueError('screenshot route requires 1..100 events')
    # Native screenshot names use the time alone. Distinct fractional labels
    # preserve per-event anchors without collisions or long waits in short bouts.
    selected=list(range(1,count+1))if count<=8 else [1,2,3,4,count-3,count-2,count-1,count]
    items=[]
    for n in selected:
        items.extend(['@game.startgame('+(''if n==1 else f'#{n}'),f'15.{n:03d}',
            '@game.getmatchsummary('+(''if n==1 else f'#{2*n-1}'),f'2.{n:03d}'])
    return ','.join(items)


def run(args):
    import harness
    initial,_=validate_sources(args)
    events=tuple(args.events)
    if (not events or events[0]!=initial.sequence or len(set(events))!=len(events)
        or any(seq not in POLICIES for seq in events)or args.profile_index!=2):
        raise ValueError('requires a unique registered route and retained native CAP index2')
    if native_processes():raise RuntimeError('native game already running')
    harness.pipeline_state.verify_build(Path(harness.REPO),harness.RELEASE_PRESET,python=harness.pipeline_state.RECORDED)
    out=private_output(args.work)
    if out.exists():raise ValueError('requires a new private campaign directory')
    space=RecordingSpaceGate(out.parent);space.check(0,starting=True)
    services=PlanServices(args);settle=services.settlement(args.opening)
    out.mkdir(parents=True);ipc=out/'session';ipc.mkdir();staged=out/'provisional';staged.mkdir()
    configuration=dict(events=list(events),opening=args.opening,profile_index=2,
        data_root=str(args.data_root.resolve()),initial_sha256=digest(encode(initial)),policy=settle.policy,limits=LIMITS)
    write_once(out/'configuration.json',json_bytes(configuration))
    first=services.plan(initial,1);publish(ipc/'plan-0001.txt',plan_bytes(first))
    input_control=None
    if args.opening=='counter-getup-loss':
        from djtt_counter_input import SampledCounterGetupInput
        input_control=SampledCounterGetupInput(ipc/'match-0001-combat.bin',out/'live-pad.txt')
    class Controller(GuardedPoll):
        def __init__(self):
            super().__init__();self.cp=initial;self.plan=first;self.events=[];self.finished_at=None;self.runtime=RuntimeFaultGate()
        def advance(self,tail,elapsed):
            space.check(elapsed);self.runtime.check(tail.path)
            n=len(self.events)+1
            if input_control and n==1:
                input_control.poll(elapsed);input_control.poll_samples(tail.path,elapsed)
            if n<=len(events):
                result=ipc/f'match-{n:04d}-result.bin';summary=ipc/f'match-{n:04d}-summary.bin'
                if result.exists()and summary.exists()and result.stat().st_size==20416 and summary.stat().st_size==2640:
                    if input_control:input_control.disabled=True
                    raw,observed=observed_run(ipc,self.plan)
                    finished,proof=services.complete(self.cp,raw)
                    finished,earnings=settle.provisional(self.cp,finished,raw,
                        dict(observed,guard_status='pending-complete-session-restoration'))
                    for kind,data in (('complete',encode(finished)),('proof',json_bytes(proof)),('earnings',json_bytes(earnings))):
                        write_once(staged/f'{n:04d}-{kind}.json',data)
                    event=dict(number=n,sequence=self.cp.sequence,plan=self.plan,capture_sha256=digest(raw),
                        checkpoint_sha256=digest(encode(self.cp)),initialization=observed['initialization'],
                        cash_after=earnings['cash_after'],credited_amount=earnings['credited_amount'],
                        observed_seconds=elapsed,status='provisional-until-whole-session-restoration')
                    self.events.append(event)
                    following,selection=services.following(finished,events)
                    write_once(staged/f'{n:04d}-selection.json',json_bytes(selection))
                    if following is None:self.finished_at=elapsed
                    else:
                        plan=services.plan(following,n+1)
                        write_once(staged/f'{n+1:04d}-before.json',encode(following))
                        self.cp,self.plan=following,plan
                        # Publish last: no next-menu inputs before verified carry.
                        publish(ipc/f'plan-{n+1:04d}.txt',plan_bytes(plan,digest(raw)))
                    publish(out/'live-state.json',json_bytes(dict(phase='provisional',events=self.events)))
            return self.finished_at is not None and elapsed-self.finished_at>=18
    controller=Controller();os.environ['DEFJAM_DATA']=str(args.data_root)
    inject=[]
    for n,seq in enumerate(events,1):
        venue=services.venues[POLICIES[seq].venue].host_frontend_id
        inject.extend([f'setbmcurrentuserindex#{n}=>MemCard.SetBMCurrentUserIndex(0,2)',
            f'game.choosevenue#{n}=>Game.ChooseVenue({venue})',f'game.choosevenue#{n}=>Game.SetMatchType(0)'])
    env=dict(RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR=str(ipc),RECOMP_DJTT_CAMPAIGN_V2='1',
        RECOMP_DJTT_OPENING_RULES='normal',RECOMP_DJTT_COMBAT_TRACE_DIR=str(ipc),RECOMP_DJTT_COMBAT_PAIR_CONTEXT='1',
        RECOMP_FE_INJECT='|'.join(inject),RECOMP_INPUT_HOST='1',RECOMP_INPUT_IGNORE_FOCUS='1',RECOMP_PAD_HOST='1',
        RECOMP_INPUT_NO_PADS='1',RECOMP_INPUT_VIRTUAL_PADS='1',RECOMP_PAD_SCRIPT_VIRTUAL='1',RECOMP_RECORD='0',
        RECOMP_START_LOG='1',RECOMP_TEST_OBSERVATIONS='1',RECOMP_TEST_RNG_SEED='1')
    if input_control:env.update(RECOMP_PAD_LIVE=str(input_control.live_path),RECOMP_TEST_PAD_DUMP='1')
    tail='@game.startgame('
    for n in range(2,len(events)+1):tail+=','+next_route(harness,n)
    shots=screenshot_route(len(events))
    native=harness.run_game('djtt-event-plan',stages=harness.ONE_ON_ONE_SETUP+['controllersetup(1,=a@24+4x6'],
        tail=tail,shots=shots,secs=650*len(events),controller=controller,inherit_recomp=False,env=env)
    faults=harness.run_faults(native)
    report=dict(log=native.log,save_ok=native.save_ok,runtime_faults=faults,verification_error=controller.error,
        events=controller.events,identity=native.identity,summary=native.summary,elapsed=native.elapsed,
        native_complete=len(controller.events)==len(events)and controller.error is None and not faults,
        campaign_committed=False,policy=settle.policy)
    if input_control:report['controlled_input']=input_control.snapshot()
    publish(out/'session.json',json_bytes(report))
    for shot in native.shots():shutil.copy2(harness.bmp_to_png(shot),out/Path(shot).with_suffix('.png').name)
    if not native.save_ok or not report['native_complete']:raise AssertionError('event-plan session not fully verified/restored')
    store=CampaignStore(out/'campaign',args.checkpoint,limits=LIMITS)
    def launch(cp,current,parent,target):
        n=len(store.value['events'])+1;plan=services.plan(cp,n);raw,observed=observed_run(ipc,plan)
        target.mkdir(parents=True)
        for key,name in (('summary_path','summary.bin'),('combat_path','combat.bin'),('initial_path','initial.bin')):
            write_once(target/name,Path(observed[key]).read_bytes());observed[key]=str(target/name)
        return raw,dict(observed,captured=True,save_ok=True,checkpoint_sha256=digest(current.read_bytes()),log=native.log)
    value=drive(store,launch,services.complete,lambda cp:services.following(cp,events),steps=len(events),
        settle=PlanCheckedSettlement(settle,staged))
    for n,event in enumerate(value['events'],1):
        if (store.root/event['completed']).read_bytes()!=(staged/f'{n:04d}-complete.json').read_bytes():
            raise ValueError('restored event-plan checkpoint differs from provisional carry')
    report.update(complete=True,campaign_committed=True,campaign_sha256=digest(store.path.read_bytes()))
    publish(out/'session.json',json_bytes(report));return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','assets','host','checkpoint','data-root','work'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--profile-index',type=int,required=True)
    p.add_argument('--events',type=lambda v:tuple(map(int,v.split(','))),default=(1,1169,1170))
    p.add_argument('--opening',choices=('counter-getup-loss','passive-loss'),default='counter-getup-loss')
    print(json.dumps(run(p.parse_args()),indent=2))
