#!/usr/bin/env python3
"""Two actual native opening fights in one game process, with verified carry.

The existing DJFFNY menus load each bout. An external original-code verifier
releases the next menu-input gate only after checking the first actual result.
Mid-session checkpoints are provisional until the complete-save guard restores.
This is an opt-in research backend, not full DJTT menu or combat integration.
"""
import argparse
import json
import os
from pathlib import Path
import shutil

from djtt_animation import private_output
from djtt_story import event_dialogue,information_message
from djtt_story_campaign import CampaignStore,digest,drive,json_bytes,prepare_manny,write_once
from djtt_story_campaign_native import native_processes,validate_sources
from djtt_story_checkpoint import encode
from djtt_story_match_probe import MatchOracle
from djtt_story_native_summary import read_summary
from djtt_story_notification_probe import NotificationOracle
from djtt_story_opening_probe import Verifier
from djtt_story_result import result_dialogue
from djtt_story_selection_probe import SelectionOracle
from djtt_combat_capture import read_combat


CONTINUOUS_LIMITS=['Two qualified opening losses, native DJFFNY CAP/combat.',
    'Both fights in one native process through the existing native menus; external verified donor controller.',
    'Summary earnings pending semantic counter conversion; no guessed credit.',
    'Explicit research RNG/scheduler; full donor frontend and broader outcomes remain unsupported.']

EARNINGS_LIMITS=[CONTINUOUS_LIMITS[0],CONTINUOUS_LIMITS[1],
    'Exact-once donor earnings for the no-action loss payout class only; other combat refuses credit.',
    CONTINUOUS_LIMITS[3]]

ACTIVE_LIMITS=[CONTINUOUS_LIMITS[0],CONTINUOUS_LIMITS[1],
    'Qualified catch/weak opening loss and passive Manny loss only; unknown combat refuses the next gate.',
    'Provisional DJTT campaign wallet; native DJFFNY CAP and wallet remain separate.',CONTINUOUS_LIMITS[3]]

GETUP_LIMITS=[CONTINUOUS_LIMITS[0],CONTINUOUS_LIMITS[1],
    'Qualified rear get-up/weak contacts, catch awards and blocked counter tail; unknown combat refuses the next gate.',
    'Configured repetition; provisional donor wallet; whole-session restoration precedes exact-once credit.',CONTINUOUS_LIMITS[3]]

FRONT_GETUP_LIMITS=[CONTINUOUS_LIMITS[0],CONTINUOUS_LIMITS[1],
    'Direction-mapped normal weak/get-ups; blocked front or unknown contexts refuse the next gate.',
    GETUP_LIMITS[3],CONTINUOUS_LIMITS[3]]

COUNTER_GETUP_LIMITS=[CONTINUOUS_LIMITS[0],CONTINUOUS_LIMITS[1],
    'Normal rear counter-foot financial counterpart plus qualified weak/get-up contacts; both successful actions required.',
    GETUP_LIMITS[3],CONTINUOUS_LIMITS[3]]


def capture_run(directory,number,raw,combat=False):
    summary=directory/f'match-{number:04d}-summary.bin';data=summary.read_bytes()
    run=dict(summary_path=str(summary),summary_capture_sha256=digest(data),native_summary=read_summary(data,raw))
    if combat:
        path=directory/f'match-{number:04d}-combat.bin';trace=read_combat(path.read_bytes())
        if trace['final'].counters!=data[64:64+1216]:raise ValueError('per-match combat/summary counters differ')
        run.update(combat_path=str(path),combat_trace=dict(sha256=trace['sha256'],records=len(trace['records']),
            pairs=len(trace['pairs']),unchanged_setters=trace['unchanged_setters']))
    return run


def opening_tail(mode,getup_windows='single',getup_input='windows'):
    if getup_input not in ('windows','grounded','counter-grounded','counter-sampled'):raise ValueError('unknown get-up input recipe')
    if getup_input in ('counter-grounded','counter-sampled'):
        if mode!='counter-getup-loss' or getup_windows!='single':
            raise ValueError('counter recipe requires the counter policy without static attack windows')
        return '@game.startgame(,back:50:51,ls:50:51,back:115:116,ls:115:116'
    if getup_input=='grounded':
        if mode!='front-getup-loss' or getup_windows!='single':
            raise ValueError('grounded recipe requires the front policy without host attack windows')
        return '@game.startgame(,back:50:51,ls:50:51,back:115:116,ls:115:116'
    if getup_windows not in ('single','short-repeat','repeat'):
        raise ValueError('unknown get-up input experiment')
    if getup_windows!='single' and mode not in ('paired-getup-loss','front-getup-loss','counter-getup-loss'):
        raise ValueError('additional get-up input windows require the paired policy')
    if mode=='counter-role-loss':raise ValueError('counter-role policy retired: native72 is dash')
    if mode in ('paired-getup-loss','front-getup-loss','counter-getup-loss'):
        extra=',x:65:80:2:0.15' if getup_windows=='short-repeat' else ',x:65:110:2:0.15' if getup_windows=='repeat' else ''
        return '@game.startgame(,x:24:48:2:0.15'+extra+',back:50:51,ls:50:51,back:115:116,ls:115:116'
    if mode=='active-loss':return '@game.startgame(,x:24:48:2:0.15,back:50:51,ls:50:51'
    return '@game.startgame(,back:35:36,ls:35:36'


class GuardedPoll:
    """Return through the harness shutdown on rejection, before save restore."""
    def __init__(self):self.error=None
    def poll(self,tail,elapsed):
        if self.error is not None:return True
        try:return self.advance(tail,elapsed)
        except Exception as error:
            self.error=f'{type(error).__name__}: {error}'
            return True


from native_runtime_errors import graphics_device_lost


class RuntimeFaultGate:
    """Incrementally reject known runtime failures before a financial gate."""
    def __init__(self):self.position=0;self.rest=b''
    def check(self,path):
        with open(path,'rb') as stream:
            stream.seek(self.position)
            while block:=stream.read(65536):
                self.position+=len(block);lines=(self.rest+block).split(b'\n');self.rest=lines.pop()
                for line in lines:
                    if (graphics_device_lost(line)or b'[ICALL] Failed to resolve' in line or
                            (b'[ICALL] target ' in line and b'is not code -- skipped' in line) or
                            b'[CRASH]' in line or b'[WATCHDOG]' in line or
                            b'[UNIMPL] untranslated instruction REACHED' in line or
                            b'[DJTT-TEST-KO-REFUSE]' in line or
                            b'[DJTT-PLAN-REFUSE]' in line or
                            b'[DJTT-NATIVE-HUB-REFUSE]' in line or
                            b'[DJTT-OPENING-RULES-REFUSE]' in line or
                            b'[DJTT-CAMPAIGN-REFUSE]' in line or
                            b'[DJTT-CAP-FIXTURE-REFUSE]' in line):
                        raise ValueError('native runtime failure before campaign gate: '+line.decode('utf-8','replace')[:240])


class RecordingSpaceGate:
    """Keep enough room to close captures and restore the small save backup."""
    def __init__(self,path):self.path=path;self.last=-10.
    def check(self,elapsed,starting=False):
        if not starting and elapsed-self.last<1.:return
        self.last=elapsed
        reserve=(2 if starting else 1)*1024**3
        if shutil.disk_usage(self.path).free<reserve:
            raise ValueError('insufficient recording disk space; preserve capture and restore saves before continuing')


def gate_bytes(receipt,checkpoint):
    if any(len(s)!=64 or any(c not in '0123456789abcdef' for c in s) for s in (receipt,checkpoint)):
        raise ValueError('gate requires verified result and checkpoint digests')
    return f'DJCG1\n1\n1169 74 8\n{receipt}\n{checkpoint}\n'.encode()


def publish(path,data):
    temporary=path.with_suffix('.tmp');temporary.write_bytes(data);temporary.replace(path)


def second_route(harness):
    return harness.raw_stages([
        'djtt.campaign.ready(1)=a@4+3x12',
        'getscreeninfo(battle/cmtype#2=a@5+4x7',
        'setmatchtype(#2=a@5+4x7',
        'getscreeninfo(options/battleid#2=start@6+4x7',
        'controllerbind(0#2=a@5+4x8',
        'setbmcurrentuserindex(#2=a@5+5x6',
        # raw_stages is already comma-delimited runtime syntax. Anchors must
        # use partial names without parameter commas, unlike build_pad_script.
        'controllersetup(0#2=right@4;a@6;right@10;a@12;a@16;a@20;a@24;a@28',
        'controllersetup(1#2=a@24+4x6'])


def run(args):
    import harness
    initial,paths=validate_sources(args)
    if args.profile_index!=2:raise ValueError('continuous pilot requires the retained VY2 profile at index 2')
    out=private_output(args.work)
    if out.exists():raise ValueError('continuous pilot requires a new private output directory')
    if native_processes():raise RuntimeError('native game already running; refusing to interrupt it')
    harness.pipeline_state.verify_build(Path(harness.REPO),harness.RELEASE_PRESET,python=harness.pipeline_state.RECORDED)
    verifier=Verifier(args.elf,args.assets)
    match=MatchOracle(args.elf,paths['common'],paths['fighters'].read_bytes(),paths['venues'].read_bytes())
    notifier=NotificationOracle(args.elf,paths['groups'].read_bytes())
    selector=SelectionOracle(args.elf,paths['groups'].read_bytes())
    earnings_mode=getattr(args,'earnings','pending')
    space_gate=RecordingSpaceGate(harness.REPO) if earnings_mode=='counter-getup-loss' else None
    if space_gate:space_gate.check(0,starting=True)
    input_mode=getattr(args,'getup_input','windows')
    first_tail=opening_tail(earnings_mode,getattr(args,'getup_attack_windows','single'),input_mode)
    active=earnings_mode in ('active-loss','paired-getup-loss','front-getup-loss','counter-getup-loss')
    from djtt_continuous_earnings import make_settler
    settle=make_settler(earnings_mode,args.elf,args.assets,args.host)
    out.mkdir(parents=True);ipc=out/'session';ipc.mkdir();staged=out/'provisional';staged.mkdir()
    write_once(out/'configuration.json',json_bytes(dict(profile_index=2,data_root=str(args.data_root.resolve()),
        initial_sha256=digest(args.checkpoint.read_bytes()),evidence_mode='one native game process; actual guarded fights',
        recording_seconds=args.record_seconds,
        opening_pad_script=first_tail,opening_pad_script_sha256=digest(first_tail.encode('ascii')),
        combat_input_recipe=input_mode,
        earnings_policy=settle.policy if settle else None,
        limits=['Two qualified losses only; donor/native CAP separate.',
                ('Exact-once earnings for the bounded '+earnings_mode+' class.' if settle else
                 'Summary earnings pending counter conversion; no guessed credit.'),
                'Provisional carry is not committed campaign state until full save restoration.'])))
    card=out/'card.txt';publish(card,b'')
    player_input=None
    if input_mode=='grounded':
        from djtt_getup_input import GroundedGetupInput
        player_input=GroundedGetupInput(ipc/'match-0001-combat.bin',out/'live-pad.txt')
    elif input_mode=='counter-grounded':
        from djtt_counter_input import CounterGetupInput
        player_input=CounterGetupInput(ipc/'match-0001-combat.bin',out/'live-pad.txt')
    elif input_mode=='counter-sampled':
        from djtt_counter_input import SampledCounterGetupInput
        player_input=SampledCounterGetupInput(ipc/'match-0001-combat.bin',out/'live-pad.txt')
    def show(subtitle,body):publish(card,('DJTV1\nTHE TAKEOVER\n'+subtitle+'\n'+body+'\n').encode('ascii'))
    class Controller(GuardedPoll):
        def __init__(self):
            super().__init__()
            self.cp=initial;self.events=[];self.prepared=[];self.finished_at=None
            self.intro=None;self.page=None;self.started=set()
            self.runtime_gate=RuntimeFaultGate()
        def advance(self,tail,elapsed):
            if space_gate:space_gate.check(elapsed)
            number=len(self.events)+1
            if player_input and number==1:
                player_input.poll(elapsed)
                if input_mode=='counter-sampled':player_input.poll_samples(tail.path,elapsed)
            if number<=2:
                anchor='game.startgame('+('' if number==1 else '#2')
                if number not in self.started and tail.saw(anchor):
                    self.started.add(number);self.intro=elapsed;self.page=None
                if self.intro is not None and self.finished_at is None:
                    page=int((elapsed-self.intro)//6)
                    if page!=self.page:
                        self.page=page
                        tag,name,place=('EV0928','Meca','Red Hook') if number==1 else ('EV0827','Manny','Dragon House')
                        pages=event_dialogue((args.assets/f'maestro/eventdata/{tag}.bin').read_bytes())['pages']
                        if page<len(pages):
                            item=pages[page];show(place+' / '+('You' if item['speaker_slot']==0 else name),
                                '\n'.join(item['lines'][:item['declared_line_count']]))
                        else:publish(card,b'')
                result=ipc/f'match-{number:04d}-result.bin';summary=ipc/f'match-{number:04d}-summary.bin'
                if result.exists() and summary.exists() and result.stat().st_size==20416 and summary.stat().st_size==2640:
                    if player_input:player_input.disabled=True
                    if earnings_mode in ('front-getup-loss','counter-getup-loss'):self.runtime_gate.check(tail.path)
                    raw=result.read_bytes();observed=capture_run(ipc,number,raw,active)
                    native_summary=observed['native_summary']
                    finished,proof=verifier.complete(self.cp,raw)
                    economics=None
                    if settle:
                        if active:
                            finished,economics=settle.provisional(self.cp,finished,raw,
                                dict(observed,guard_status='pending-complete-session-restoration'))
                        else:finished,economics=settle(self.cp,finished,raw,observed)
                        write_once(staged/f'{number:04d}-earnings.json',json_bytes(economics))
                    write_once(staged/f'{number:04d}-complete.json',encode(finished))
                    write_once(staged/f'{number:04d}-proof.json',json_bytes(proof))
                    self.events.append(dict(number=number,sequence=self.cp.sequence,capture_sha256=digest(raw),
                        checkpoint_sha256=digest(encode(self.cp)),native_summary=native_summary,
                        combat_trace=observed.get('combat_trace'),observed_seconds=elapsed,
                        status='provisional-until-session-save-restoration'))
                    if number==1:
                        following,selection=prepare_manny(finished,args.assets,match,notifier,selector)
                        self.prepared.append(following)
                        write_once(staged/'0002-before.json',encode(following))
                        write_once(staged/'0001-next-selection.json',json_bytes(selection))
                        self.cp=following;self.intro=None
                        earnings_line=(f'DJTT +${economics["credited_amount"]}; cash ${economics["cash_after"]} (provisional).'
                            if economics else 'Summary earnings remain pending conversion.')
                        show('Next event verified','Manny / Dragon House\n\nContinuing through the native menus.\n'+earnings_line)
                        # This is published last. The game keeps presenting its original
                        # summary while verification runs, with no next-menu inputs.
                        publish(ipc/'next-0001.txt',gate_bytes(digest(raw),digest(encode(following))))
                    else:
                        self.finished_at=elapsed
                        message,_=result_dialogue(self.cp.state,self.cp.frontend,0)
                        response=information_message((args.assets/f'maestro/infomation/DE{message:04d}.bin').read_bytes())
                        show('Two consecutive events complete','\n'.join(response['lines'])+
                             '\n\nOriginal-code progression checked.\nSaving the guarded session evidence.')
                    publish(out/'live-state.json',json_bytes(dict(phase='provisional',events=self.events)))
            return self.finished_at is not None and elapsed-self.finished_at>=18
    controller=Controller();os.environ['DEFJAM_DATA']=str(args.data_root)
    env=dict(RECOMP_START_FIGHTERS='99,10',RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR=str(ipc),
        RECOMP_DJTT_STORY_PREVIEW=str(card),RECOMP_DJTT_OPENING_RULES='normal',
        RECOMP_FE_INJECT=f'setbmcurrentuserindex#1=>MemCard.SetBMCurrentUserIndex(0,2)|game.choosevenue#1=>Game.ChooseVenue(24)|game.choosevenue#1=>Game.SetMatchType(0)|setbmcurrentuserindex#2=>MemCard.SetBMCurrentUserIndex(0,2)|game.choosevenue#2=>Game.ChooseVenue(8)|game.choosevenue#2=>Game.SetMatchType(0)',
        RECOMP_INPUT_HOST='1',RECOMP_INPUT_IGNORE_FOCUS='1',RECOMP_PAD_HOST='1',RECOMP_INPUT_NO_PADS='1',
        RECOMP_INPUT_VIRTUAL_PADS='1',RECOMP_PAD_SCRIPT_VIRTUAL='1',RECOMP_RECORD='1',RECOMP_RECORD_FPS='20',
        RECOMP_RECORD_SECONDS=str(args.record_seconds),RECOMP_START_LOG='1',RECOMP_TEST_OBSERVATIONS='1',RECOMP_TEST_RNG_SEED='1')
    if active:env['RECOMP_DJTT_COMBAT_TRACE_DIR']=str(ipc)
    if earnings_mode in ('paired-getup-loss','front-getup-loss','counter-getup-loss'):env['RECOMP_DJTT_COMBAT_PAIR_CONTEXT']='1'
    if player_input:env['RECOMP_PAD_LIVE']=str(player_input.live_path)
    if input_mode=='counter-sampled':env['RECOMP_TEST_PAD_DUMP']='1'
    native=harness.run_game('djtt-continuous-opening',
        stages=harness.ONE_ON_ONE_SETUP+['controllersetup(1,=a@24+4x6'],
        tail=first_tail+','+second_route(harness)+',@game.startgame(#2,back:35:36,ls:35:36',
        shots='@game.startgame(,15,@game.getmatchsummary(,1,@game.startgame(#2,10,@game.getmatchsummary(#3,2',
        secs=1100,controller=controller,inherit_recomp=False,env=env)
    report=dict(log=native.log,save_ok=native.save_ok,elapsed=native.elapsed,summary=native.summary,
        events=controller.events,native_complete=len(controller.events)==2 and controller.error is None,
        campaign_committed=False,
        verification_error=controller.error,
        identity=native.identity,
        earnings_policy=settle.policy if settle else None,
        qualification='single complete-save-root guard; one native game launch')
    runtime_faults=harness.run_faults(native) if earnings_mode in ('front-getup-loss','counter-getup-loss') else []
    if earnings_mode in ('front-getup-loss','counter-getup-loss'):
        report['runtime_faults']=runtime_faults
        report['native_complete']=report['native_complete'] and not runtime_faults
    if player_input:report['controlled_input']=player_input.snapshot()
    write_once(out/'session.json',json_bytes(report))
    for shot in native.shots():shutil.copy2(harness.bmp_to_png(shot),out/Path(shot).with_suffix('.png').name)
    if not native.save_ok or len(controller.events)!=2 or controller.error is not None or runtime_faults:
        raise AssertionError('continuous session lacks two verified results or complete save restoration')
    # Publish qualified campaign state only after the whole native session's
    # save restoration is known. Recheck original progression from immutable
    # captured evidence; the provisional files remain explicitly separate.
    limits=COUNTER_GETUP_LIMITS if earnings_mode=='counter-getup-loss' else FRONT_GETUP_LIMITS if earnings_mode=='front-getup-loss' else GETUP_LIMITS if earnings_mode=='paired-getup-loss' else ACTIVE_LIMITS if active else EARNINGS_LIMITS if settle else CONTINUOUS_LIMITS
    store=CampaignStore(out/'campaign',args.checkpoint,limits=limits)
    def launch(cp,current,parent,target):
        number=len(store.value['events'])+1;target.mkdir(parents=True)
        raw=(ipc/f'match-{number:04d}-result.bin').read_bytes()
        summary=(ipc/f'match-{number:04d}-summary.bin').read_bytes()
        write_once(target/'summary.bin',summary)
        observed=capture_run(ipc,number,raw,active)
        observed['summary_path']=str(target/'summary.bin')
        if active:
            write_once(target/'combat.bin',Path(observed['combat_path']).read_bytes())
            observed['combat_path']=str(target/'combat.bin')
        return raw,dict(observed,captured=True,save_ok=True,checkpoint_sha256=digest(current.read_bytes()),log=native.log)
    if settle:
        from djtt_continuous_earnings import CheckedSessionSettlement
        final_settle=CheckedSessionSettlement(settle,staged)
    final=drive(store,launch,verifier.complete,
        lambda cp:(prepare_manny(cp,args.assets,match,notifier,selector) if cp.sequence==1 else (None,dict(stopped='end of qualified two-event pilot'))),
        settle=final_settle if settle else None)
    for n,event in enumerate(final['events'],1):
        if (store.root/event['completed']).read_bytes()!=(staged/f'{n:04d}-complete.json').read_bytes():
            raise AssertionError('post-restoration replay differs from provisional original-code check')
        if settle and (store.root/f'earnings/{n:04d}.json').read_bytes()!=(staged/f'{n:04d}-earnings.json').read_bytes():
            raise AssertionError('post-restoration economic receipt differs from provisional check')
    publish(out/'live-state.json',json_bytes(dict(phase='complete-save-restored',events=final['events'])))
    report.update(complete=True,campaign_committed=True,campaign_sha256=digest(store.path.read_bytes()))
    publish(out/'session.json',json_bytes(report))
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','assets','host','checkpoint','data-root','work'):p.add_argument('--'+name,required=True,type=Path)
    p.add_argument('--profile-index',required=True,type=int)
    p.add_argument('--record-seconds',type=int,default=40,choices=(40,120),
        help='Private recording window; 120 retains the first-summary-to-second-fight handoff')
    p.add_argument('--getup-attack-windows',choices=('single','short-repeat','repeat'),default='single',
        help='Bounded P0 input experiment for the paired policy; does not change its accepted combat domain')
    p.add_argument('--getup-input',choices=('windows','grounded','counter-grounded','counter-sampled'),default='windows',
        help='Use ordinary live pad pulses from observed grounded state, stopping after an actual get-up award')
    p.add_argument('--earnings',choices=('pending','passive-loss','active-loss','paired-getup-loss','front-getup-loss','counter-getup-loss','counter-role-loss'),default='pending',
        help='Opt-in qualified loss policy; active policies capture separate combat traces for both bouts')
    print(json.dumps(run(p.parse_args()),indent=2))
