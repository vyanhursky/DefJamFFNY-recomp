#!/usr/bin/env python3
"""Real SE635 stage0 pre-fight pages, then one native startup in one process.

This isolated uncredited prefix proves menu/plan release after presentation.
It does not extend the continuous campaign journal, complete a fight or supply wins.
Legacy live pad commands drive menus only after all visible page ACKs.
"""
import argparse
import json
import os
from pathlib import Path
import re
import struct
from djtt_animation import private_output
from djtt_campaign_plan import plan_bytes,read_initial
from djtt_campaign_prototype_native import native_input_environment
from djtt_campaign_prototype_services import PrototypeServices
from djtt_prefight_portraits import CompoundPrefight
from djtt_scene_ui import UiTrace
from djtt_story_campaign import read_checkpoint,digest,json_bytes,write_once
from djtt_story_campaign_continuous import GuardedPoll,RuntimeFaultGate,publish
from djtt_story_campaign_native import native_processes
from djtt_story_checkpoint import encode

POLICY='djtt-se635-prefight-first-start-1'


class LiveMenu:
    """Replay existing menu pulse spans through the legacy live-input path.

    Optional anchors may be skipped. Reaching a later anchor closes all older
    spans, like the existing seconds script. No combat tokens are accepted.
    """
    def __init__(self,script,first_anchor):
        self.anchors=[first_anchor];self.steps=[];self.started={};self.sent=set();self.gate=None;self.stopped=False
        for token in script.split(','):
            # Native scripts match the prefix before a comma in an anchor;
            # their numeric/empty trailing fragment is ignored by sscanf.
            if token in('','0'):continue
            if token.startswith('@'):self.anchors.append(token[1:]);continue
            match=re.fullmatch(r'(start|a|b|up|down|left|right):([0-9.]+):([0-9.]+)',token)
            if not match:raise ValueError('prefix menu contains unsupported/non-menu input')
            key,begin,end=match.groups();begin,end=float(begin),float(end)
            if not 0<=begin<end<=300 or end-begin>2:raise ValueError('menu pulse outside bound')
            self.steps.append((len(self.anchors)-1,key,begin,end))
    def release(self,elapsed):
        if self.gate is not None:raise ValueError('pre-fight menu release already consumed')
        self.gate=elapsed
    def poll(self,tail,elapsed,path):
        if self.gate is None or self.stopped:return
        if tail.saw('game.startgame('):self.stopped=True;return
        for index,anchor in enumerate(self.anchors):
            if index not in self.started and tail.saw(anchor):self.started[index]=elapsed
        latest=max(self.started,default=-1)
        pending=[]
        for index,(group,key,begin,end)in enumerate(self.steps):
            if group!=latest or index in self.sent:continue
            age=elapsed-self.started[group]
            if begin<=age<=end:
                pending.append(f'{key}:{round((end-begin)*1000)}\n');self.sent.add(index)
        if pending:
            with Path(path).open('a')as stream:stream.write(''.join(pending))


def run(args):
    if native_processes():raise RuntimeError('another native game is running')
    cp=read_checkpoint(args.checkpoint)
    if cp.phase!='awaiting_result'or cp.sequence!=635 or struct.unpack_from('<i',cp.state,0x1f4)[0]!=0:
        raise ValueError('requires genuine awaiting SE635 stage0; no synthetic later cursor')
    original=encode(cp);service=CompoundPrefight(args.story_portraits,args.elf,args.assets,cap_profile=args.cap_portrait_profile)
    services=PrototypeServices(args);first=services.plan(cp,1);plan=plan_bytes(first)
    items=[]
    for ctx,page in service.pages(cp):
        if page['stage']!=0:continue
        if ctx.state!=cp.state or ctx.profile!=cp.profile:raise ValueError('prefix context differs from actual source checkpoint')
        item={**page,'synthetic_cursor':False};item['token']=digest(json_bytes(dict(policy=POLICY,input_sha256=digest(original),source=service.source,page=item)))
        items.append((ctx,item))
    interrupt=getattr(args,'interrupt_after_pages',None)
    if interrupt is not None and(type(interrupt)is not int or not 1<=interrupt<len(items)):raise ValueError('interruption requires a confirmed proper page prefix')
    root=private_output(args.work);root.mkdir(parents=True,exist_ok=False);ipc=root/'session';ipc.mkdir();(root/'acks').mkdir();(root/'input').mkdir()
    write_once(root/'before.json',original);rows=[]
    for ctx,page in items:
        picture=service.image(ctx,page);token=page['token'];name=picture['evidence']['name']if picture else'Created fighter'
        magic='DJTS5'if picture else'DJTS1';binding=f'128 135\nSHA256 {digest(picture["pixels"])}\n'if picture else''
        card=(f'{magic}\n{token}\n{binding}THE TAKEOVER / PRE-FIGHT STARTUP PROBE\n{name} / page {page["number"]+1}\n{page["body"]}\n').encode('ascii')
        write_once(root/(token+'.card'),card)
        if picture:write_once(root/(token+'.rgba'),picture['pixels'])
        row=dict(**page,card_sha256=digest(card),picture=picture['evidence']if picture else None);write_once(root/(token+'.json'),json_bytes(row));rows.append(row)
    write_once(root/'action.json',json_bytes(dict(policy=POLICY,input_sha256=digest(original),native_plan=first,source_service_sha256=service.source,rows=rows,new_credit=0)))
    import harness
    stages=harness.ONE_ON_ONE_SETUP+['controllersetup(1,=a@24+4x6'];menu=LiveMenu(harness.build_pad_script(stages),harness.TITLE_ANCHOR)
    card=root/'card.txt';live=root/'live-pad.txt';publish(live,b'');publish(card,(root/(rows[0]['token']+'.card')).read_bytes())
    class Controller(GuardedPoll):
        def __init__(self):
            super().__init__();self.trace=UiTrace();self.runtime=RuntimeFaultGate();self.number=0;self.shown={};self.prefix_end=None;self.finished=None;self.initial=None;self.release_at=None;self.interrupted=False
        def advance(self,tail,elapsed):
            self.runtime.check(tail.path)
            if self.finished is not None:return elapsed-self.finished>=3
            if self.prefix_end is None:
                self.trace.poll(tail.path)
                for token in self.trace.pages:self.shown.setdefault(token,elapsed)
                row=rows[self.number];token=row['token'];since=self.shown.get(token);request=root/'input'/(token+'.press')
                if interrupt is not None and self.number>=interrupt:
                    if since is not None and elapsed-since>=3:
                        self.interrupted=True;publish(card,b'');self.finished=elapsed
                    return False
                if since is not None and elapsed-since>=3 and not request.exists():write_once(request,f'DJTI1\n{token}\n'.encode('ascii'))
                if len(self.trace.acks)>self.number:
                    if self.trace.acks!=[r['token']for r in rows[:self.number+1]]:raise ValueError('pre-fight ACK order differs')
                    self.number+=1
                    if self.number==len(rows):
                        self.prefix_end=tail.pos-len(tail.rest);self.release_at=elapsed;publish(card,b'')
                        publish(ipc/'plan-0001.txt',plan);menu.release(elapsed)
                        write_once(root/'provisional-prefix-receipt.json',json_bytes(dict(policy=POLICY,accepted=self.trace.acks,
                            before_sha256=digest(original),after_sha256=digest(encode(cp)),log_end=self.prefix_end,
                            native_plan_sha256=digest(plan),release_elapsed=elapsed,new_fights=0,new_credit=0,provisional=True)))
                    else:publish(card,(root/(rows[self.number]['token']+'.card')).read_bytes())
                return False
            menu.poll(tail,elapsed,live)
            observed=ipc/'match-0001-initial.bin'
            if observed.is_file()and observed.stat().st_size==10960:
                self.initial=read_initial(observed.read_bytes(),first);menu.stopped=True;self.finished=elapsed
            return False
    os.environ['DEFJAM_DATA']=str(args.data_root);controller=Controller()
    env=dict(RECOMP_TEST_OBSERVATIONS='1',RECOMP_DJTT_STORY_PREVIEW=str(card),RECOMP_DJTT_SCENE_ACK_DIR=str(root/'acks'),
        RECOMP_DJTT_UI_INPUT_DIR=str(root/'input'),RECOMP_PAD_SCRIPT='',RECOMP_PAD_SCRIPT_FORMAT='milliseconds',RECOMP_PAD_LIVE=str(live),
        RECOMP_RECORD='0',RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR=str(ipc),RECOMP_DJTT_CAMPAIGN_V2='1',RECOMP_DJTT_CAMPAIGN_PROTOTYPE='1',
        RECOMP_DJTT_CAMPAIGN_LIMBS='1',RECOMP_DJTT_EXPANDED_STORY='1',RECOMP_DJTT_MIXED_STORY='1',
        RECOMP_FE_INJECT='setbmcurrentuserindex#*=>MemCard.SetBMCurrentUserIndex(0,2)',
        RECOMP_WINDOW_SHOT=str(root/'prefight-start-window.bmp'),RECOMP_WINDOW_SHOT_FRAME='160',RECOMP_TEST_RNG_SEED='1')
    env.update(native_input_environment(False))
    native=harness.run_game('djtt-prefight-first-start',secs=240,scripted=False,controller=controller,env=env,inherit_recomp=False)
    report=dict(schema=POLICY,log=native.log,identity=native.identity,save_ok=native.save_ok,runtime_faults=harness.run_faults(native),
        verification_error=controller.error,interrupted=controller.interrupted,pages=controller.trace.pages,acks=controller.trace.acks,prefix_log_end=controller.prefix_end,
        release_elapsed=controller.release_at,initialization=controller.initial,new_results=0,new_credit=0,continuous_controller_integration=False)
    publish(root/'session.json',json_bytes(report))
    if(root/'prefight-start-window.bmp').exists():harness.bmp_to_png(root/'prefight-start-window.bmp')
    if not native.save_ok or report['runtime_faults']or controller.error:
        raise ValueError('pre-fight prefix did not close at a restored verified boundary')
    resources=[]
    with Path(native.log).open('rb')as stream:
        for line in stream:
            if line.startswith(b'[DJTT-PICTURE-RESOURCE]'):resources.append(line.decode('ascii').strip())
    report['resources']=resources;publish(root/'session.json',json_bytes(report))
    if controller.interrupted:
        trace=UiTrace();trace.poll(native.log);shown=rows[:interrupt+1];accepted=[row['token']for row in rows[:interrupt]]
        wanted=[(row['token'],128,135)for row in shown if row['picture']]
        if(trace.pages!=[row['token']for row in shown]or trace.acks!=accepted or trace.pictures!=wanted
                or(ipc/'plan-0001.txt').exists()or(root/'provisional-prefix-receipt.json').exists()or live.read_bytes()
                or any(ipc.iterdir())or encode(cp)!=original or args.checkpoint.read_bytes()!=(root/'before.json').read_bytes()):
            raise ValueError('interrupted prefix released a plan, changed state or lost its confirmed prefix')
        if wanted and(len([line for line in resources if 'action=upload 'in line])!=len(wanted)or len([line for line in resources if 'action=destroy 'in line])!=len(wanted)or not resources[-1].endswith('action=destroy alive=0')):raise ValueError('interrupted prefix resource cleanup differs')
        report.update(verified=True,physical_startups=0,source_state_unchanged=True);publish(root/'session.json',json_bytes(report))
        return dict(verified=True,interrupted=True,confirmed_pages=interrupt,next_page_visible=True,physical_startups=0,new_credit=0,log=native.log)
    if controller.initial is None or controller.prefix_end is None:raise ValueError('pre-fight prefix never reached verified startup')
    trace=UiTrace();trace.poll(native.log,limit=controller.prefix_end);tokens=[r['token']for r in rows]
    wanted=[(r['token'],128,135)for r in rows if r['picture']];blobs={(r['token'],'rgba'):(r['picture']['rgba_sha256'],128*135*4)for r in rows if r['picture']}
    if (trace.pages!=tokens or trace.acks!=tokens or trace.pictures!=wanted or{(t,k):(h,n)for t,k,h,n in trace.blobs}!=blobs
            or any(not{key for key in blobs if key[0]==token}<=trace.page_blobs.get(token,set())for token in tokens)
            or encode(cp)!=original or args.checkpoint.read_bytes()!=(root/'before.json').read_bytes()
            or any(ipc.glob('*-result.bin'))or any(ipc.glob('*-summary.bin'))):raise ValueError('prefix replay, source state, media or no-result boundary differs')
    if(ipc/'plan-0001.txt').read_bytes()!=plan or(root/'provisional-prefix-receipt.json').read_bytes()!=json_bytes(dict(policy=POLICY,accepted=tokens,
        before_sha256=digest(original),after_sha256=digest(original),log_end=controller.prefix_end,native_plan_sha256=digest(plan),
        release_elapsed=controller.release_at,new_fights=0,new_credit=0,provisional=True)):raise ValueError('prefix release receipt differs')
    if wanted and(len([line for line in resources if 'action=upload 'in line])!=len(wanted)or len([line for line in resources if 'action=destroy 'in line])!=len(wanted)or not resources[-1].endswith('action=destroy alive=0')):raise ValueError('pre-fight resource cleanup differs')
    report.update(verified=True,actual_source_cursor=0,source_state_unchanged=True,physical_startups=1);publish(root/'session.json',json_bytes(report))
    return dict(verified=True,pages=len(rows),physical_startups=1,new_results=0,new_credit=0,log=native.log,continuous_controller_integration=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in('elf','assets','host','data-root','checkpoint','story-portraits','work'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--cap-portrait-profile',type=Path)
    parser.add_argument('--interrupt-after-pages',type=int,help='Confirm only this proper prefix, show the next page, then close without a plan or fight')
    print(json.dumps(run(parser.parse_args()),indent=2))
