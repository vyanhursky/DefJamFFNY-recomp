#!/usr/bin/env python3
"""Run one bounded opening checkpoint with a retained, disposable native CAP.

Capture only: campaign persistence still requires djtt_story_opening_probe.py.
The native VY2 fixture uses DJFFNY stats/moves, separate from the donor profile.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil

from djtt_animation import private_output
from djtt_story import event_dialogue,information_message
from djtt_story_capture import read_capture
from djtt_story_checkpoint import decode
from djtt_story_identity import declarations,fighter_identities,venue_identities
from djtt_story_match import match_plan
from djtt_story_match_probe import MatchOracle
from djtt_story_result import result_dialogue
from djtt_story_rewards import read


def step_button_fixture(path):
    """Normalize bounded P0 neutral/raw-0x40 pad input before opening saves."""
    raw=Path(path).read_bytes()
    if len(raw)>1024*1024:raise ValueError('step input fixture is oversized')
    rows=[]
    for line in raw.decode('ascii').splitlines():
        line=line.split('#',1)[0].strip()
        if not line:continue
        words=line.split()
        if len(words)!=4:raise ValueError('step input requires slot, first, last and hex buttons')
        slot,first,last=map(int,words[:3]);buttons=int(words[3],16)
        if slot!=0 or not 1<=first<=last<=20000 or buttons not in (0,0x40):
            raise ValueError('step input permits only bounded P0 neutral/0x40 intervals')
        rows.append(f'0 {first} {last} {buttons:x}\n')
    if not rows or len(rows)>16384 or not any(row.endswith(' 40\n') for row in rows):
        raise ValueError('step input requires a bounded 0x40-button experiment')
    return ''.join(rows).encode('ascii')


def run(args):
    import harness
    repeated=getattr(args,'repeat_attacks',False)
    controlled=getattr(args,'controlled_attacks',False) or repeated
    paired=getattr(args,'pair_context',False)
    if paired and not controlled:raise ValueError('pair context requires an explicit controlled opening capture')
    step_path=getattr(args,'step_input',None)
    if step_path and not controlled:raise ValueError('step input requires an explicit controlled opening capture')
    step_bytes=step_button_fixture(step_path) if step_path else None
    if controlled and (getattr(args,'passive',False) or args.parent is not None):
        raise ValueError('controlled attacks require the first fight without passive mode')
    from djtt_story_campaign_native import native_processes
    if native_processes():raise RuntimeError('native game already running; refusing to interrupt it')
    harness.pipeline_state.verify_build(Path(harness.REPO),harness.RELEASE_PRESET,python=harness.pipeline_state.RECORDED)
    out=private_output(args.work);out.mkdir(parents=True,exist_ok=False)
    raw=args.checkpoint.read_bytes();sources=json.loads(raw)['checkpoint']['sources']
    if step_bytes is not None:(out/'step-input.txt').write_bytes(step_bytes)
    cp=decode(raw,sources)
    if cp.phase!='awaiting_result' or cp.sequence not in (1,1169):
        raise ValueError('requires an unconsumed bounded opening checkpoint')
    first=cp.sequence==1
    for key,path in [('elf',args.elf),('host',args.host/'default.xbe'),
        ('fighters',args.assets/'fighter.xml'),('venues',args.assets/'venue.xml'),
        ('host_fighters',args.host/'fighter.xml'),('host_venues',args.host/'venue.xml')]:
        if sources.get(key)!=hashlib.sha256(path.read_bytes()).hexdigest():
            raise ValueError('checkpoint input version differs: '+key)
    if not first:
        if args.parent is None or sources.get('parent_checkpoint')!=hashlib.sha256(args.parent.read_bytes()).hexdigest():
            raise ValueError('second event requires its completed parent file')
        parent_raw=args.parent.read_bytes()
        parent=decode(parent_raw,json.loads(parent_raw)['checkpoint']['sources'])
        if parent.phase!='complete' or parent.sequence!=1 or parent.sources!={k:v for k,v in sources.items() if k!='parent_checkpoint'}:
            raise ValueError('parent checkpoint does not match opening campaign')
    if args.profile_index<0:raise ValueError('requires a prepared disposable native CAP profile')
    m=args.assets/'maestro'
    match=MatchOracle(args.elf,m/'fe_common/FE_COMMON.gz',
        (args.assets/'fighter.xml').read_bytes(),(args.assets/'venue.xml').read_bytes())
    plan=match_plan(cp.state,cp.profile,match.roster)
    roster,venue,character,dialogue,name,place=(40,6,74,'EV0928','Meca','Red Hook') if first else (38,4,53,'EV0827','Manny','Dragon House')
    if (plan.roster_ids!=(-1,roster) or plan.venue_id!=venue or plan.mode!=2
        or plan.core_ids[0]!=86 or plan.health_ratio!=1 or plan.limb_health!=(50.,)*5
        or read(cp.profile,0x14,'H')!=int(not first) or read(cp.profile,0x16,'H')!=0):
        raise ValueError('unsupported donor checkpoint configuration')
    fighters=fighter_identities(declarations((args.assets/'fighter.xml').read_bytes(),'fighterlist','fighter',('name','coreID','model')),
        declarations((args.host/'fighter.xml').read_bytes(),'fighterlist','fighter',('name','coreID','model','ID')),match.roster)
    venues=venue_identities(declarations((args.assets/'venue.xml').read_bytes(),'venuelist','venue',('filename',)),
        declarations((args.host/'venue.xml').read_bytes(),'venuelist','venue',('filename','ID','feID')),match.venue_map)
    fighter,arena=fighters[roster],venues[venue]
    (out/'campaign-input.json').write_bytes(raw)
    (out/'identity.json').write_text(json.dumps(dict(opponent=fighter.__dict__,venue=arena.__dict__),indent=2)+'\n')
    event=event_dialogue((m/f'eventdata/{dialogue}.bin').read_bytes())
    message,_=result_dialogue(cp.state,cp.frontend,0)
    response=information_message((m/f'infomation/DE{message:04d}.bin').read_bytes())
    card,capture=out/'card.txt',out/'result.bin'
    def publish(subtitle='',body=''):
        data=('DJTV1\nTHE TAKEOVER\n'+subtitle+'\n'+body+'\n').encode('ascii') if body else b''
        temporary=out/'card.tmp';temporary.write_bytes(data);temporary.replace(card)
    publish()
    class Controller:
        def __init__(self):self.started=None;self.page=None;self.finished=False
        def poll(self,tail,elapsed):
            if self.started is None and tail.saw('controllersetup(1,'):self.started=elapsed
            if self.started is not None and not self.finished:
                page=int((elapsed-self.started)//6)
                if page!=self.page:
                    self.page=page
                    if page<len(event['pages']):
                        item=event['pages'][page]
                        publish(place+' / '+('You' if item['speaker_slot']==0 else name),
                            '\n'.join(item['lines'][:item['declared_line_count']]))
                    else:publish()
            if not self.finished and capture.exists() and capture.stat().st_size==20416:
                value=read_capture(capture.read_bytes());actors={a['slot']:a for a in value['fighters']}
                if (value['code']!=33 or value['match_type']!=5 or value['winners']!=2 or value['losers']!=1
                    or set(actors)!={0,1} or actors[0]['character']!=97 or actors[1]['character']!=character
                    or actors[0]['health']!=0 or actors[0]['capacity']!=176):
                    raise ValueError('native result failed the expected normal CAP loss gate')
                (out/'result.json').write_text(json.dumps(value,indent=2)+'\n')
                publish(place+' / DJTT response', '\n'.join(response['lines'])+
                    '\n\nResearch checkpoint verification runs separately.')
                self.finished=True
            return False
    controller=Controller();os.environ['DEFJAM_DATA']=str(args.data_root)
    env={'RECOMP_START_FIGHTERS':f'99,{fighter.host_frontend_id}',
        'RECOMP_DJTT_STORY_SUMMARY_CAPTURE':str(out/'summary.bin'),
        'RECOMP_FE_INJECT':f'setbmcurrentuserindex#1=>MemCard.SetBMCurrentUserIndex(0,{args.profile_index})|game.choosevenue#1=>Game.ChooseVenue({arena.host_frontend_id})|game.choosevenue#1=>Game.SetMatchType(0)',
        'RECOMP_DJTT_STORY_RESULT_CAPTURE':str(capture),'RECOMP_DJTT_STORY_PREVIEW':str(card),
        'RECOMP_INPUT_HOST':'1','RECOMP_INPUT_IGNORE_FOCUS':'1','RECOMP_PAD_HOST':'1',
        'RECOMP_INPUT_NO_PADS':'1','RECOMP_INPUT_VIRTUAL_PADS':'1','RECOMP_PAD_SCRIPT_VIRTUAL':'1',
        'RECOMP_RECORD':'1','RECOMP_RECORD_FPS':'20','RECOMP_RECORD_SECONDS':'40',
        'RECOMP_START_LOG':'1','RECOMP_TEST_OBSERVATIONS':'1','RECOMP_TEST_RNG_SEED':'1'}
    if first:env['RECOMP_DJTT_OPENING_RULES']='normal'
    if controlled:
        if not first:raise ValueError('controlled attack experiment is opening-only')
        env['RECOMP_DJTT_COMBAT_TRACE']=str(out/'combat.bin')
        if paired:env['RECOMP_DJTT_COMBAT_PAIR_CONTEXT']='1'
        if step_bytes is not None:env['RECOMP_TEST_INPUT']=str(out/'step-input.txt')
    route='djtt-opening-'+str(cp.sequence)
    native=harness.run_game(route,stages=harness.ONE_ON_ONE_SETUP+['controllersetup(1,=a@24+4x6'],
        tail=('@game.startgame(,x:24:48:2:0.15,x:65:110:2:0.15,back:50:51,ls:50:51,back:115:116,ls:115:116' if repeated else
              '@game.startgame(,x:24:48:2:0.15,back:50:51,ls:50:51' if controlled else
              harness.FIGHT_TAIL+',back:60:61,ls:60:61,back:160:161,ls:160:161' if first and not getattr(args,'passive',False)
              else '@game.startgame(,back:35:36,ls:35:36'),
        # Screenshot checkpoints are sequential. Do not put a distant fight
        # time before the result anchor: a short match would block its image.
        shots='@game.startgame(,15,@game.getmatchsummary(,1',
        secs=650,until='game.getmatchsummary(',after=18,controller=controller,
        inherit_recomp=False,env=env)
    report=dict(log=native.log,save_ok=native.save_ok,elapsed=native.elapsed,summary=native.summary,identity=native.identity,
        captured=controller.finished,checkpoint_sha256=hashlib.sha256(raw).hexdigest(),message=message,
        combat_input_policy='P0 step-timed raw-0x40 fixture; host combat windows overridden' if step_bytes is not None else 'two controlled X-button windows' if repeated else 'controlled X-button window' if controlled else 'passive' if getattr(args,'passive',False) else 'original pilot route',
        limits=['Retained native VY2 CAP, DJFFNY stats/moves; donor campaign kept separately.',
                'Research dialogue overlay and raw result only; run the original-code campaign verifier next.'])
    if (out/'summary.bin').exists():
        from djtt_story_native_summary import read_summary
        raw_summary=(out/'summary.bin').read_bytes()
        report['native_summary']=read_summary(raw_summary,capture.read_bytes())
        report['summary_capture_sha256']=hashlib.sha256(raw_summary).hexdigest()
    if controlled:
        from djtt_combat_capture import read_combat
        events=read_combat((out/'combat.bin').read_bytes())
        report['combat_trace']=dict(sha256=events['sha256'],records=len(events['records']),
            pairs=len(events['pairs']),unchanged_setters=events['unchanged_setters'])
        if paired:
            if events['version']!=2:raise ValueError('paired capture lacks DCX2 actor context')
            report['combat_context']=dict(format='DCX2',version=2,record_bytes=events['record_bytes'],
                scope='Fixed native participants0/1; original contact boundaries, no donor credit policy enabled.')
    if step_bytes is not None:
        if (out/'step-input.txt').read_bytes()!=step_bytes:raise ValueError('step fixture changed during capture')
        report['step_input_sha256']=hashlib.sha256(step_bytes).hexdigest()
    (out/'run.json').write_text(json.dumps(report,indent=2)+'\n')
    for shot in native.shots():shutil.copy2(harness.bmp_to_png(shot),out/Path(shot).with_suffix('.png').name)
    if not native.save_ok or not controller.finished:raise AssertionError('native result or save restoration incomplete')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--controlled-attacks',action='store_true')
    parser.add_argument('--repeat-attacks',action='store_true',help='Two bounded X-button windows, separated by a pause; opening loss only')
    parser.add_argument('--pair-context',action='store_true',help='Separate DCX2 research format with both native actors; existing credit policies refuse it')
    parser.add_argument('--step-input',type=Path,help='Bounded P0 neutral/raw-0x40 simulation-step input; requires explicit controlled/repeated capture')
    for name in ('elf','assets','host','checkpoint','data-root','work'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--profile-index',type=int,required=True)
    parser.add_argument('--parent',type=Path)
    parser.add_argument('--passive',action='store_true',help='No combat inputs; observe the actual outcome without actor/result writes')
    print(json.dumps(run(parser.parse_args()),indent=2))
