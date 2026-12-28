#!/usr/bin/env python3
"""Two real native Map fights with full source phone, forced reads and token sync.

Research driver only: passive actual losses, copied saves, no human input,
no scripted outcomes. Default prepares; --commit-copy requires physical replay.
"""
import json
import os
from pathlib import Path
import shutil
from djtt_story_campaign import digest,json_bytes,write_once,read_checkpoint
from djtt_story_campaign_continuous import publish,RecordingSpaceGate,GuardedPoll
from campaign_slots import CampaignSlots
from djtt_native_hub_cycles import Controller as OrdinaryController,COUNT,VENUES,arguments,native_destination
from djtt_native_hub_data import source_phone_capsule,return_epoch_request,refresh_request
from djtt_hub import destinations,snapshot
from djtt_native_phone_span import ReadState,replay_span
from djtt_native_map_navigation import Navigator
from djtt_native_crib import NativeCribSetup

POLICY='djtt-native-full-phone-map-cycles-1'


def qualified_venues(hub,services):
    offered={r['venue']for r in destinations(hub,services)if r['supported']}
    return [dict(VENUES[i])for i in sorted(VENUES)if i in offered]


class Controller(OrdinaryController):
    policy=POLICY
    final_serial=COUNT
    allowed_outcomes=frozenset({(2,1)})
    deadline_seconds=850
    def __init__(self,root,args,services,hub,who,asset):
        self.asset=asset;self.navigation=[];self.read_epochs=[];self.reader=None;self.refresh_expected=None
        super().__init__(root,args,services,hub,who)
        self.reset_navigation(0)
    def runtime_source(self):
        from djtt_crew_health import mounted_source
        return mounted_source(self.root/'data/extracted')
    def configuration_context(self,config):
        config['frontend']='Original native Crib, complete phone and offered qualified Map pins; observed reads sync before another actual Map choice.'
        config['phone_asset']=self.asset
        return config
    def map_venues(self,hub):return qualified_venues(hub,self.services)
    def preferred_venue(self,hub,venues):return native_destination(hub,self.services)
    def export_hub(self):
        self.venues=self.map_venues(self.hub);self.venue=self.preferred_venue(self.hub,self.venues)
        raw,source=source_phone_capsule(self.hub,self.services,self.who['native_profile_index'],self.venues,self.asset)
        write_once(self.folder()/'hub.json',self.hub.encode());write_once(self.folder()/'source.json',json_bytes(source));write_once(self.folder()/'capsule.txt',raw)
        return raw,source
    def reset_navigation(self,start):
        self.map_start=start;self.info_seen=start;self.nav=Navigator([v['source_id']for v in self.venues],self.venue['source_id']);self.map_at=None
    def map_advance(self,tail,elapsed):
        if self.map_at is None:
            if not any('getscreeninfo(battle/chsvenue'in c for c in tail.calls[self.call_start:]):return
            self.map_at=elapsed
            resets=[r for r in self.trace.events if r['log_end']>self.map_start and r['text']=='[DJTT-NATIVE-HUB] MAP-RESET']
            if resets:self.info_seen=resets[-1]['log_end']
        for event in self.trace.events:
            if event['log_end']<=self.info_seen or not event['text'].startswith('[DJTT-NATIVE-HUB] MAP-PHOTO source='):continue
            bits=event['text'].split();identifier=int(bits[2].split('=')[1]);pin=int(bits[3].split('=')[1]);self.info_seen=event['log_end']
            if identifier==-1:continue
            venue=next((v for v in self.venues if v['source_id']==identifier),None)
            if venue is None or venue['fe_id']!=pin or bits[-1]!='token='+digest(self.hub.encode()):raise ValueError('full native Map photo differs from offered source view')
            self.nav.observe(identifier,event['log_end'])
        if elapsed-self.map_at>=12:
            move=self.nav.step(elapsed)
            if move:
                self.pulse(f'map-move-{len(self.nav.moves)}',move['key'],elapsed,elapsed)
                self.navigation.append(dict(serial=self.serial,**move))
        selected=self.trace.selected(digest(self.hub.encode()),self.venue,self.map_start)
        if selected:
            if not self.nav.selected:raise ValueError('full native Map selected without a verified target photo')
            self.prepare_fight(tail,elapsed,selected)
    def return_parent_token(self):
        return digest(self.hub.encode())
    def prepare_return(self,tail,elapsed):
        from djtt_story_capture import read_capture
        c=self.child;n=self.serial
        if len(c.events)!=n or len(c.results)!=n or c.pending is not None or c.pending_result is not None or not isinstance(c.stop_reason,dict)or not c.stop_reason.get('hub_ready'):raise ValueError('full native cycle needs one source-confirmed ordinary result')
        if(self.root/f'session/plan-{n+1:04d}.txt').exists():raise ValueError('full native cycle released a fight before Map')
        raw=(self.root/f'session/match-{n:04d}-result.bin').read_bytes();summary=(self.root/f'session/match-{n:04d}-summary.bin').read_bytes();observed=read_capture(raw)
        if(observed['winners'],observed['losers'])not in self.allowed_outcomes:raise ValueError('full native cycle received an undeclared actual outcome')
        completed=read_checkpoint(self.root/f'provisional/{n:04d}-complete.json')
        if getattr(self,'native_return_completion',None) is not None:
            from djtt_native_return_completion import POLICY as RETURN_POLICY,EXPANDED_POLICY,CAP_POLICY,ACTOR_POLICY,PHYSICAL_POLICY,CAMPAIGN_POLICY,complete
            if self.native_return_completion not in(RETURN_POLICY,EXPANDED_POLICY,CAP_POLICY,ACTOR_POLICY,PHYSICAL_POLICY,CAMPAIGN_POLICY):raise ValueError('unknown completed native return policy')
            receipt=json.loads((self.root/f'provisional/{n:04d}-receipt.json').read_text())
            completed,stop,proof,_=complete(self.root,self.services,completed,receipt,n,c.actions,tail.path,scene_only_events=self.args.scene_only_events,policy=self.native_return_completion)
            if stop!=c.stop_reason:raise ValueError('native completed scene return differs from child frontier')
            from djtt_story_checkpoint import encode
            write_once(self.folder()/'return-checkpoint.json',encode(completed));write_once(self.folder()/'return-completion.json',json_bytes(proof))
        hub=snapshot(completed,self.services,retail_venues=True)
        if digest(hub.encode())!=c.stop_reason['snapshot_sha256']:raise ValueError('full native cycle returned another source hub')
        venues=self.map_venues(hub);cap,source=source_phone_capsule(hub,self.services,self.who['native_profile_index'],venues,self.asset);folder=self.folder()
        write_once(folder/'returned-hub.json',hub.encode());write_once(folder/'returned-source.json',json_bytes(source));write_once(folder/'returned-capsule.txt',cap)
        request=return_epoch_request(self.return_parent_token(),n,digest((self.root/f'session/plan-{n:04d}.txt').read_bytes()),digest(raw),digest(summary),digest(cap));write_once(folder/'return.txt',request);publish(self.root/'next-capsule.txt',cap);publish(self.root/'return.txt',request)
        self.next_hub=hub;self.return_source=source;self.phase='returning';self.at=elapsed;self.call_start=len(tail.calls);self.return_log_start=tail.pos-len(tail.rest)
        self.returns.append(dict(serial=n,source_confirmed=elapsed,request_sha256=digest(request),returned_hub_sha256=digest(hub.encode())))
        publish(self.root/'card.txt',b'DJTG1\nTHE TAKEOVER\nReturning to the native Crib\nPlease wait.\n')
    def drain_reads(self,tail,elapsed):
        self.reader_position,self.reader_rest=self.feed_reader(tail.path,self.reader_position,self.reader_rest)
        screens=[(i,c)for i,c in enumerate(tail.calls[self.return_call_start:],self.return_call_start)if c.startswith('control.getscreeninfo(')];last=screens[-1]if screens else(-1,'')
        if last[0]!=self.read_room:self.read_room=last[0];self.read_room_at=elapsed
        if self.reader.reads and self.reader.reads[-1]['log_end']!=self.read_page:self.read_page=self.reader.reads[-1]['log_end'];self.read_page_at=elapsed
        if 'getscreeninfo(story/msgcentr'in last[1]and self.read_page_at is not None and elapsed-self.read_page_at>=8:self.pulse(f'continue-forced-{self.read_page}','a',elapsed,elapsed)
        forced={r['id']for r in self.return_source['selected_messages']if r['flag']==2}
        if forced<={r['id']for r in self.reader.reads}and'getscreeninfo(story/crib'in last[1]and elapsed-self.read_room_at>=9 and self.reader.cycle==self.reader.ids:
            following,proof=self.reader.finish();folder=self.folder();write_once(folder/'read-hub.json',following.encode())
            if proof['new_flags']:
                cap,source=source_phone_capsule(following,self.services,self.who['native_profile_index'],self.return_source['native_venues'],self.asset);request=refresh_request(digest(self.next_hub.encode()),digest(following.encode()),digest(cap),proof['new_flags'])
                write_once(folder/'refresh-source.json',json_bytes(source));write_once(folder/'refresh-capsule.txt',cap);write_once(folder/'refresh.txt',request)
                publish(self.root/'refresh-capsule.txt',cap);publish(self.root/'refresh.txt',request)
                self.refresh_expected=f'[DJTT-NATIVE-HUB] REFRESH from={digest(self.next_hub.encode())} to={digest(following.encode())} capsule={digest(cap)} reads={proof["new_flags"]} request={digest(request)}; observed native reads only'
                self.next_hub=following;self.phase='refreshing'
            else:
                self.finish_read_epoch(tail,elapsed,self.reader_position-len(self.reader_rest),None)
    def feed_reader(self,path,position,rest):
        with Path(path).open('rb')as f:
            f.seek(position)
            while block:=f.read(65536):
                at=position-len(rest);position+=len(block);lines=(rest+block).split(b'\n');rest=lines.pop()
                for line in lines:at+=len(line)+1;self.reader.feed(line+b'\n',at)
        return position,rest
    def finish_read_epoch(self,tail,elapsed,end,refresh):
        following,proof=replay_span(self.reader.initial,self.services,self.return_source,tail.path,self.read_start,end)
        if following.encode()!=self.next_hub.encode():raise ValueError('full native read span differs from queued source state')
        write_once(self.folder()/'read-span.json',json_bytes(proof));row=dict(serial=self.serial,log_start=self.read_start,log_end=end,refresh=refresh,read_hub_sha256=digest(following.encode()),new_flags=proof['new_flags'],elapsed=elapsed);write_once(self.folder()/'read-epoch.json',json_bytes(row));self.read_epochs.append(row)
        self.hub=following;self.returns[-1]['native_crib']=elapsed;self.reader=None
        if self.serial==self.final_serial:
            self.native_return=dict(phase='crib',start=elapsed,phase_at=elapsed,call_start=len(tail.calls),pulses=[],times=dict(returned_native_crib=elapsed),sent=[]);self.phase='final-tour'
        else:
            self.serial+=1;self.folder().mkdir();self.export_hub();self.phase='crib';self.at=elapsed;self.call_start=len(tail.calls);self.reset_navigation(tail.pos-len(tail.rest))
    def advance(self,tail,elapsed):
        self.faults.check(tail.path);self.trace.poll(tail.path)
        if self.phase in('initial-map','map'):self.map_advance(tail,elapsed)
        elif self.phase=='combat':
            self.child.advance(tail,elapsed)
            if self.child.error:raise ValueError(self.child.error)
            if self.child.finished is not None:self.prepare_return(tail,elapsed)
        elif self.phase=='returning':
            rows=[r for r in self.trace.events if r['log_end']>self.return_log_start and r['text'].startswith(f'[DJTT-NATIVE-HUB] RETURN serial={self.serial} ')]
            if rows:
                if len(rows)!=1:raise ValueError('duplicate full native return')
                publish(self.root/'card.txt',b'');self.read_start=rows[0]['log_end'];self.reader_position=self.read_start;self.reader_rest=b'';self.reader=ReadState(self.next_hub,self.services,self.return_source);self.return_call_start=self.call_start;self.read_room=None;self.read_room_at=elapsed;self.read_page=None;self.read_page_at=None;self.phase='reading';self.drain_reads(tail,elapsed)
        elif self.phase=='reading':self.drain_reads(tail,elapsed)
        elif self.phase=='refreshing':
            rows=[r for r in self.trace.events if r['log_end']>self.read_start and r['text'].startswith('[DJTT-NATIVE-HUB] REFRESH ')]
            if rows:
                if len(rows)!=1 or rows[0]['text']!=self.refresh_expected:raise ValueError('full native read refresh differs')
                row=rows[0];start=row['log_end']-len(row['text'].encode())-1;self.finish_read_epoch(tail,elapsed,start,row)
        elif self.phase=='crib':
            if elapsed-self.at>=9:publish(self.root/'card.txt',b'')
            self.pulse('open-next-map','a',self.at+15,elapsed)
            if any('getscreeninfo(battle/chsvenue'in c for c in tail.calls[self.call_start:]):self.phase='map';self.at=elapsed
        elif self.phase=='final-tour':
            from djtt_native_frontend_return import advance as tour
            if tour(self,tail,elapsed,self.root,self.args,self.services,None):self.phase='done';return True
        if elapsed>self.deadline_seconds:raise ValueError('full native phone/Map cycle bound exceeded')
        publish(self.root/'progress.json',json_bytes(dict(serial=self.serial,phase=self.phase,elapsed=elapsed,returns=self.returns,pulses=self.pulses,releases=self.mux.releases,reads=self.read_epochs,navigation=self.navigation)));return False


def finish_mount(game,old,shadow,*,isolated,processes):
    """Only a shared mount requires a machine-wide unmount exclusion.

    The harness already closes its owned child before restoring its private
    saves. An isolated runtime never borrowed the shared game link and needs
    no unmount; another workstream must neither be killed nor block its report.
    """
    if isolated:
        if not game.is_symlink()or os.readlink(game)!=old:
            raise ValueError('shared game link changed during isolated native session')
        return
    if processes():raise RuntimeError('refusing to unmount data while native process survives')
    if game.is_symlink()and game.resolve()==shadow.resolve():
        game.unlink();game.symlink_to(old)


def parallel_authorized(kind,*,human,isolated):
    requested=getattr(kind,'allow_parallel_native',False)
    if type(requested)is not bool:raise ValueError('parallel native authorization must be explicit')
    if requested and not(human and isolated):raise ValueError('parallel native playtest requires live input and an isolated runtime')
    return requested


def write_final_hub(root,controller):
    producer=getattr(controller,'final_hub_payload',None)
    payload=producer()if producer is not None else controller.hub.encode()
    if payload is not None:write_once(Path(root)/'final-hub.json',payload)


def run(opts,*,controller_type=Controller,policy=POLICY,human=False,assisted=False,auditor=None,isolated_workdir=False):
    POLICY=policy;COUNT=controller_type.final_serial
    concurrent=parallel_authorized(controller_type,human=human,isolated=isolated_workdir)
    from djtt_native_phone_probe import prepare
    import djtt_campaign_prototype_native as native
    from djtt_story_campaign_native import native_processes
    root,source,library,before,unused,services,hub=getattr(controller_type,'prepare_source',prepare)(opts,profile_indices=getattr(controller_type,'native_profile_indices',(2,)));who=before['record']['fighter'];args=arguments(opts,root)
    args.human_playtest=human;args.assist=assisted
    if human:args.passive_chain=False;args.confirm_frontend=False
    if hasattr(controller_type,'configure_arguments'):args=controller_type.configure_arguments(args)
    if getattr(controller_type,'native_profile_policy',None)is not None:
        from djtt_native_profile import check_arguments
        check_arguments(args,who)
    factory=getattr(controller_type,'create_services',None)
    services=factory(args,root,source)if factory is not None else native.services_for(args)
    for name in('epochs','session','provisional','scene-acks','ui-input'):(root/name).mkdir()
    for name in('card.txt','live-pad.txt'):publish(root/name,b'')
    write_once(root/'source-slot.json',json_bytes(dict(library=str(library.root),slot=source['slot'],commit=before['commit'],checkpoint_sha256=digest(before['checkpoint']),fighter=who)));probe_options=dict(policy=POLICY,cycles=COUNT,arguments=str(opts.arguments),record_returns=opts.record_returns)
    if isolated_workdir:probe_options['isolated_working_directory']=True
    write_once(root/'probe-options.json',json_bytes(probe_options))
    ctl=controller_type(root,args,services,hub,who,source['phone_asset']);publish(root/'capsule.txt',(ctl.folder()/'capsule.txt').read_bytes());source.update(json.loads((ctl.folder()/'source.json').read_text()));publish(root/'source.json',json_bytes(source))
    if not opts.run:return dict(prepared=True,cycles=COUNT,source_commit=before['commit'],native_launches=0,new_fights=0,new_credits=0)
    other_native=tuple(native_processes())
    if other_native and not concurrent:raise RuntimeError('another native game is running')
    import harness
    from djtt_crew_health import mounted_source
    setup=NativeCribSetup(who,fast=True);stock=mounted_source(root/'data/extracted');os.environ['DEFJAM_DATA']=str(root/'data')
    env=dict(RECOMP_DJTT_NATIVE_HUB=str(root/'capsule.txt'),RECOMP_DJTT_NATIVE_LAUNCH=str(root/'launch.txt'),RECOMP_DJTT_NATIVE_RETURN=str(root/'return.txt'),RECOMP_DJTT_NATIVE_HUB_NEXT=str(root/'next-capsule.txt'),RECOMP_DJTT_UI_STYLE='takeover',RECOMP_TEST_OBSERVATIONS='1',RECOMP_DJTT_STORY_PREVIEW=str(root/'card.txt'),RECOMP_DJTT_SCENE_ACK_DIR=str(root/'scene-acks'),RECOMP_DJTT_UI_INPUT_DIR=str(root/'ui-input'),RECOMP_PAD_LIVE=str(root/'live-pad.txt'),RECOMP_PAD_SCRIPT_FORMAT='seconds',RECOMP_RECORD='1'if opts.record_returns else'0',RECOMP_UNLOCK_ALL='0',RECOMP_TEST_RNG_SEED='1',RECOMP_ASPECT='4:3',RECOMP_START_LOG='1')
    env.update(RECOMP_DJTT_NATIVE_MAP_OBSERVE='1',RECOMP_DJTT_NATIVE_REFRESH=str(root/'refresh.txt'),RECOMP_DJTT_NATIVE_REFRESH_CAPSULE=str(root/'refresh-capsule.txt'))
    env.update(native.native_input_environment(human,menu_guard=True));env.pop('RECOMP_PAD_SCRIPT_VIRTUAL',None);env.pop('RECOMP_PAD_SCRIPT_KEYS',None);env.update(native.assistance_environment(assisted))
    if getattr(controller_type,'unattended_setup_input',False):env['RECOMP_INPUT_IGNORE_FOCUS']='1'
    env.update(RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR=str(root/'session'),RECOMP_DJTT_CAMPAIGN_V2='1',RECOMP_DJTT_CAMPAIGN_PROTOTYPE='1',RECOMP_DJTT_FULL_CAMPAIGN='1',RECOMP_DJTT_FULL_PREFIGHTS='1',RECOMP_DJTT_FULL_LIVE_MENUS='1',RECOMP_DJTT_CAMPAIGN_LIMBS='1',RECOMP_DJTT_ORDINARY_EVENTS='1',RECOMP_DJTT_EXPANDED_STORY='1',RECOMP_DJTT_CREW_ACTORS='1',RECOMP_DJTT_MIXED_STORY='1',RECOMP_DJTT_EITHER_SCENE='1',RECOMP_DJTT_LOSS_SCENE='1',RECOMP_DJTT_NARRATION_AUDIO='1')
    if opts.record_returns:env.update(RECOMP_RECORD_FPS='5',RECOMP_RECORD_SECONDS='12',RECOMP_RECORD_AUTO_HITCH_MS='0',RECOMP_RECORD_HANG_SECS='0',RECOMP_DJTT_NATIVE_RECORD_RETURN='1')
    if hasattr(ctl,'environment_context'):env=ctl.environment_context(env)
    stages=setup.stages()[:2]
    if not getattr(controller_type,'manual_map_selection',False):stages+=['getscreeninfo(story/crib=a@15']
    game=Path('game');old=os.readlink(game);shadow=root/'data/extracted';runtime=None;guard=None
    if isolated_workdir:
        runtime=root/'runtime';runtime.mkdir();(runtime/'game').symlink_to(shadow,target_is_directory=True)
        class SharedGameGuard(GuardedPoll):
            def __init__(self):super().__init__();self.checks=0
            def advance(self,tail,elapsed):
                if not game.is_symlink()or os.readlink(game)!=old:raise ValueError('shared game link changed during isolated native session')
                self.checks+=1
                return ctl.advance(tail,elapsed)
        guard=SharedGameGuard()
    try:
        if not isolated_workdir:game.unlink();game.symlink_to(shadow)
        from djtt_native_run_identity import run_label
        result=harness.run_game(run_label(root,isolated=isolated_workdir),stages=stages,shots=getattr(ctl,'shot_schedule','@getscreeninfo(story/crib,10,@getscreeninfo(battle/chsvenue,7,@getscreeninfo(story/crib#2,11,@getscreeninfo(battle/chsvenue#2,9,@getscreeninfo(story/crib#3,13'),secs=controller_type.deadline_seconds+20,story=True,controller=guard or ctl,env=env,inherit_recomp=False,working_directory=runtime)
        # Durable physical/controller evidence precedes optional conversion,
        # mount cleanup, source replay and copied publication. Preserve failures.
        report=dict(schema=POLICY,log=result.log,identity=result.identity,elapsed=result.elapsed,save_ok=result.save_ok,runtime_faults=harness.run_faults(result),controller_error=(guard.error if guard else None)or ctl.error,phase=ctl.phase,cycles=COUNT,source_slot_unchanged=library.load('djtt',source['slot'])==before,stock_unchanged=mounted_source(root/'data/extracted')==stock and os.readlink('game')==source['original_game_link'],events=ctl.child.events if ctl.child else[],actions=ctl.child.actions if ctl.child else[],results=ctl.child.results if ctl.child else[],initializations=ctl.child.initial_seen if ctl.child else{},releases=ctl.mux.releases,returns=ctl.returns,pulses=ctl.pulses,native_return=getattr(ctl,'native_return',None),captures=[],campaign_published=False,read_epochs=ctl.read_epochs,navigation=ctl.navigation)
        if isolated_workdir:report.update(isolated_working_directory=str(runtime),shared_game_link_checks=guard.checks,shared_game_link_mutations=0)
        if concurrent:report.update(native_parallel_authorized=True,parallel_native_processes_at_start=list(other_native),timing_qualified=False)
        if hasattr(ctl,'report_context'):report=ctl.report_context(report)
        write_once(root/'run-evidence.json',json_bytes(report))
        if ctl.phase=='done':write_final_hub(root,ctl)
    finally:
        finish_mount(game,old,shadow,isolated=isolated_workdir,processes=native_processes)
    report['stock_unchanged']=mounted_source(root/'data/extracted')==stock and os.readlink('game')==source['original_game_link']
    from PIL import Image
    captures=[]
    for i,p in enumerate(result.shots()):
        dest=root/f'native-capture-{i:02d}.png';im=Image.open(p);im.save(dest);captures.append(dict(path=str(dest),source=str(p),rgba_sha256=digest(im.convert('RGBA').tobytes())))
    report['captures']=captures
    write_once(root/'session.json',json_bytes(report))
    if not result.save_ok or report['runtime_faults']or report['controller_error']or ctl.phase!='done'or not report['source_slot_unchanged']or not report['stock_unchanged']:raise ValueError('native cycle did not close at a restored source boundary')
    write_final_hub(root,ctl)
    from djtt_native_full_hub_audit import audit
    accepted=(auditor or audit)(root,opts.arguments);write_once(root/'acceptance.json',json_bytes(accepted))
    if opts.commit_copy and(not human or accepted.get('winning_gate_passed')or getattr(ctl,'publish_verified_player_outcomes',False)):
        target=CampaignSlots(root/'library');shutil.copytree(library.directory('djtt',source['slot']),target.directory('djtt',source['slot']));payload=ctl.hub.encode();evidence=digest(json_bytes(accepted));operation=digest(json_bytes(dict(policy=POLICY,parent=before['commit'],checkpoint_sha256=digest(payload),evidence=evidence)));kw=dict(operation=operation,evidence=evidence,expected=before['commit']);saved=target.commit('djtt',source['slot'],payload,who,**kw)
        if target.commit('djtt',source['slot'],payload,who,**kw)!=saved:raise ValueError('native cycle duplicate publication changed')
        try:target.commit('djtt',source['slot'],payload,who,operation='0'*64,evidence=evidence,expected=before['commit'])
        except ValueError:pass
        else:raise ValueError('native cycle admitted stale publication')
        if library.load('djtt',source['slot'])!=before:raise ValueError('native cycle changed protected source')
        write_once(root/'publication.json',json_bytes(dict(policy=POLICY,library=str(target.root),slot=source['slot'],parent=before['commit'],commit=saved['commit'],revision=saved['record']['revision'],checkpoint_sha256=digest(payload),operation=operation,evidence=evidence,duplicate_identical=True,stale_parent_refused=True,source_unchanged=True,new_credits=sum(bool(e['won'])for e in(ctl.child.events if ctl.child else[])))))
        if hasattr(ctl,'saved_reference'):write_once(root/'next-source.json',json_bytes(ctl.saved_reference(target.root,source['slot'],saved['commit'])))
    return accepted


def parser():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    for name in('source','arguments','work'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--isolated-cwd',action='store_true',help='Launch from a private same-XBE data view without replacing repo/game');p.add_argument('--run',action='store_true');p.add_argument('--commit-copy',action='store_true');p.add_argument('--record-returns',action='store_true');return p

if __name__=='__main__':
    opts=parser().parse_args()
    if opts.commit_copy and not opts.run:raise SystemExit('--commit-copy requires --run')
    print(json.dumps(run(opts,isolated_workdir=opts.isolated_cwd),indent=2))
