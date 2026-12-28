#!/usr/bin/env python3
"""Bounded two-fight native Map/fight/Crib investigation; default prepares only.

No Battle-menu pad navigation or combat input. Each real loss must reach its
source summary and ordinary hub. A second actual Map selection releases the
next typed plan. --commit-copy requires a closed independent source replay.
The two-message DJNH2 subset isolates transport from the full-inbox/V3 gate.
"""
import json
import os
from pathlib import Path
import shutil
from campaign_slots import CampaignSlots
from djtt_story_campaign import digest,json_bytes,write_once,read_checkpoint
from djtt_story_checkpoint import encode
from djtt_story_campaign_continuous import GuardedPoll,RuntimeFaultGate,RecordingSpaceGate,publish
from djtt_native_hub_data import source_capsule,launch_epoch_request,return_epoch_request
from djtt_native_crib import NativeCribSetup
from djtt_hub import decode_hub,choose_venue,snapshot

POLICY='djtt-native-map-ordinary-cycles-1'
COUNT=2
VENUES={16:dict(source_id=16,fe_id=17,description='DJTT: The Limit - TEMP: Gun Hill Garage'),4:dict(source_id=4,fe_id=8,description='DJTT: Dragon House - Native: Dragon House'),1:dict(source_id=1,fe_id=1,description='DJTT: Foundation - Native: Foundation'),18:dict(source_id=18,fe_id=6,description='DJTT: 7th Heaven - TEMP: The Terrordome')}


def native_destination(hub,services):
    from djtt_hub import destinations
    offered={r['venue']for r in destinations(hub,services)if r['supported']}
    for identifier in(16,4,1,18):
        if identifier in offered:return dict(VENUES[identifier])
    raise ValueError('no source-offered destination has a qualified native Map/fight pair')
MESSAGE_IDS=[111,148]


def arguments(opts,root):
    from djtt_inprocess_return_publish import arguments as unpack
    args=unpack(json.loads(opts.arguments.read_text())['args'])
    for k,v in dict(work=root,checkpoint=root/'selected-before.json',assist=False,human_playtest=False,confirm_frontend=True,initialization_only=False,passive_chain=True,events=100,no_record=True,stop_after_start=None,stop_after_next_start=False,pause_each_fight=False,return_to_hub=True).items():setattr(args,k,v)
    for k in('mapped_limbs','automatic_story','compound_story','mixed_story','either_scene','loss_scene','ordinary_fights','scene_only_events','expanded_story','crew_recruitment','crew_actors'):setattr(args,k,True)
    return args


class Trace:
    def __init__(self):self.position=0;self.rest=b'';self.events=[]
    def poll(self,path):
        with Path(path).open('rb')as f:
            f.seek(self.position)
            while block:=f.read(65536):
                start=self.position-len(self.rest);self.position+=len(block);lines=(self.rest+block).split(b'\n');self.rest=lines.pop()
                for raw in lines:
                    start+=len(raw)+1
                    if raw.startswith(b'[DJTT-NATIVE-HUB-REFUSE]'):raise ValueError(raw.decode())
                    if raw.startswith(b'[DJTT-NATIVE-HUB] '):self.events.append(dict(text=raw.decode('ascii'),log_end=start))
    def selected(self,token,venue,after):
        expected=f'[DJTT-NATIVE-HUB] SELECT source={venue["source_id"]} pin={venue["fe_id"]} token={token}'
        rows=[r for r in self.events if r['log_end']>after and r['text'].startswith('[DJTT-NATIVE-HUB] SELECT ')]
        if len(rows)>1 or rows and rows[0]['text']!=expected:raise ValueError('native cycle actual Map selection differs')
        return rows[0]if rows else None


class Mux:
    def __init__(self,owner):self.owner=owner;self.releases=[]
    def poll(self,tail,elapsed,live):pass
    def release(self,elapsed):self.arm(1,elapsed,None)
    def arm(self,serial,elapsed,checkpoint):
        owner=self.owner
        if serial!=owner.serial or serial!=len(self.releases)+1:raise ValueError('native cycle launch epoch is not next')
        plan=(owner.root/f'session/plan-{serial:04d}.txt').read_bytes();token=plan.splitlines()[-1].decode('ascii')
        if checkpoint is not None and checkpoint!=token:raise ValueError('native cycle released another typed checkpoint')
        raw=launch_epoch_request(digest(owner.hub.encode()),owner.venue['source_id'],serial,token,digest(plan));folder=owner.folder()
        write_once(folder/'launch.txt',raw);publish(owner.root/'launch.txt',raw)
        row=dict(serial=serial,elapsed=elapsed,checkpoint=token,plan_sha256=digest(plan),request_sha256=digest(raw));self.releases.append(row);write_once(folder/'launch.json',json_bytes(row))


class Controller(GuardedPoll):
    def __init__(self,root,args,services,hub,who):
        super().__init__();self.root=root;self.args=args;self.services=services;self.hub=hub;self.who=who;self.serial=1;self.phase='initial-map';self.at=0;self.call_start=0;self.map_start=0;self.sent=set();self.pulses=[];self.faults=RuntimeFaultGate();self.trace=Trace();self.child=None;self.mux=Mux(self);self.returns=[];self.times={};self.folder().mkdir();self.export_hub()
    def configuration_context(self,config):return config
    def runtime_source(self):
        import harness
        from djtt_crew_health import mounted_source
        return mounted_source(Path(harness.REPO)/'game')
    def configured_checkpoint(self,chosen):
        from djtt_full_campaign_entry import configured_start
        return configured_start(self.services,chosen,self.args)
    def folder(self):return self.root/'epochs'/f'{self.serial:04d}'
    def export_hub(self):
        self.venue=native_destination(self.hub,self.services)
        raw,source=source_capsule(self.hub,self.services,2,[self.venue],MESSAGE_IDS);write_once(self.folder()/'hub.json',self.hub.encode());write_once(self.folder()/'source.json',json_bytes(source));write_once(self.folder()/'capsule.txt',raw)
        return raw,source
    def pulse(self,label,key,when,elapsed):
        label=f'{self.serial}:{label}'
        if elapsed>=when and label not in self.sent:
            with(self.root/'live-pad.txt').open('a')as f:f.write(key+':180\n')
            self.sent.add(label);self.pulses.append(dict(label=label,key=key,elapsed=elapsed))
    def prepare_fight(self,tail,elapsed,selected):
        import djtt_campaign_prototype_native as native
        import djtt_campaign_frontend as frontend
        from djtt_full_campaign_entry import configured_start
        from djtt_campaign_plan import plan_bytes
        from djtt_crew_health import mounted_source
        import harness
        chosen,proof=choose_venue(self.hub,self.venue['source_id'],self.services);cp=self.configured_checkpoint(chosen);cp,prefix=self.services.initial_frontend(cp);folder=self.folder()
        write_once(folder/'selected.json',encode(chosen));write_once(folder/'selection.json',json_bytes(proof));write_once(folder/'prefix-before.json',encode(cp));write_once(folder/'prefix-parent.json',json_bytes(prefix));write_once(folder/'native-selection.json',json_bytes(selected))
        if self.serial==1:
            write_once(self.root/'selected-before.json',encode(chosen));self.args.native_frontend_probe=dict(policy=getattr(self,'policy',POLICY),cycles=getattr(self,'final_serial',COUNT),hub_sha256=digest(self.hub.encode()))
            config,*_=native.configuration_for(self.args,chosen,cp,self.services,self.runtime_source());config.update(native_cycle_count=getattr(self,'final_serial',COUNT),frontend='Two ordinary original native Map/fight/Crib visits; no Battle-menu pad route; two-message phone subset.')
            config['native_input_policy']='native-typed-port-snapshot-and-rebind-1'
            config=self.configuration_context(config)
            write_once(self.root/'configuration.json',json_bytes(config));self.child=native.controller_for(self.args,self.services,cp,self.services.preview_plan(cp,1),self.root,RecordingSpaceGate(self.root),prefix=prefix,menu=self.mux,subsequent_menus=self.mux,initial_log_start=tail.pos-len(tail.rest))
        else:
            c=self.child
            if c.pending is not None or c.pending_result is not None or c.blocked is not None or c.error:raise ValueError('cannot resume a pending/blocked native campaign')
            c.cp=cp;c.plan=self.services.preview_plan(cp,self.serial);c.finished=None;c.stop_reason=None;c.handoff_shown=False;c.intro=None;c.page=-1
            if prefix is not None:c.pending=frontend.PendingScene(self.root,cp,prefix,self.services,tail.pos-len(tail.rest),self.serial-1);c.pending.show(self.root/'card.txt')
        if prefix is None:
            c=self.child;c.plan=self.services.plan(cp,self.serial);write_once(self.root/f'provisional/{self.serial:04d}-before.json',encode(cp));publish(self.root/f'session/plan-{self.serial:04d}.txt',native.plan_packet(self.services,c.plan)if self.serial==1 else native.plan_packet(self.services,c.plan,digest(json_bytes(proof))))
            self.mux.arm(self.serial,elapsed,c.plan['checkpoint_sha256'])
        self.phase='combat';self.at=elapsed
    def prepare_return(self,tail,elapsed):
        from djtt_story_capture import read_capture
        c=self.child;n=self.serial
        if len(c.events)!=n or len(c.results)!=n or c.pending is not None or c.pending_result is not None or not isinstance(c.stop_reason,dict)or not c.stop_reason.get('hub_ready'):raise ValueError('native cycle requires one acknowledged ordinary outcome per epoch')
        if(self.root/f'session/plan-{n+1:04d}.txt').exists():raise ValueError('ordinary native cycle released a next fight before Map selection')
        raw=(self.root/f'session/match-{n:04d}-result.bin').read_bytes();summary=(self.root/f'session/match-{n:04d}-summary.bin').read_bytes();observed=read_capture(raw)
        if(observed['winners'],observed['losers'])!=(2,1):raise ValueError('native passive cycle requires an actual player loss')
        hub=snapshot(read_checkpoint(self.root/f'provisional/{n:04d}-complete.json'),self.services,retail_venues=True)
        if digest(hub.encode())!=c.stop_reason['snapshot_sha256']:raise ValueError('native cycle returned another source hub')
        destination=native_destination(hub,self.services)
        cap,source=source_capsule(hub,self.services,2,[destination],MESSAGE_IDS);folder=self.folder();write_once(folder/'returned-hub.json',hub.encode());write_once(folder/'returned-source.json',json_bytes(source));write_once(folder/'returned-capsule.txt',cap)
        request=return_epoch_request(digest(self.hub.encode()),n,digest((self.root/f'session/plan-{n:04d}.txt').read_bytes()),digest(raw),digest(summary),digest(cap));write_once(folder/'return.txt',request);publish(self.root/'next-capsule.txt',cap);publish(self.root/'return.txt',request)
        self.next_hub=hub;self.phase='returning';self.at=elapsed;self.call_start=len(tail.calls);self.return_log_start=tail.pos-len(tail.rest);self.returns.append(dict(serial=n,source_confirmed=elapsed,request_sha256=digest(request),returned_hub_sha256=digest(hub.encode())))
        publish(self.root/'card.txt',b'DJTG1\nTHE TAKEOVER\nReturning to the native Crib\nPlease wait.\n')
    def advance(self,tail,elapsed):
        self.faults.check(tail.path);self.trace.poll(tail.path)
        calls=[c.replace(' ','')for c in tail.calls[self.call_start:]]
        if self.phase=='initial-map':
            selected=self.trace.selected(digest(self.hub.encode()),self.venue,0)
            if selected:self.prepare_fight(tail,elapsed,selected)
        elif self.phase=='combat':
            self.child.advance(tail,elapsed)
            if self.child.error:raise ValueError(self.child.error)
            if self.child.finished is not None:self.prepare_return(tail,elapsed)
        elif self.phase=='returning':
            if any('game.startgame('in c for c in calls):raise ValueError('native return started another fight')
            if any('getscreeninfo(story/crib'in c for c in calls):
                expected=f'[DJTT-NATIVE-HUB] RETURN serial={self.serial} '
                if len([e for e in self.trace.events if e['log_end']>self.return_log_start and e['text'].startswith(expected)])!=1:raise ValueError('native room appeared without its actual source return')
                self.returns[-1]['native_crib']=elapsed;self.hub=self.next_hub
                if self.serial==COUNT:
                    self.native_return=dict(phase='crib',start=elapsed,phase_at=elapsed,call_start=len(tail.calls),pulses=[],times=dict(returned_native_crib=elapsed),sent=[]);self.phase='final-tour'
                else:
                    self.serial+=1;self.folder().mkdir();self.export_hub();self.phase='crib';self.at=elapsed;self.call_start=len(tail.calls)
        elif self.phase=='crib':
            if elapsed-self.at>=9:publish(self.root/'card.txt',b'')
            self.pulse('open-next-map','a',self.at+15,elapsed)
            if any('getscreeninfo(battle/chsvenue'in c for c in calls):self.phase='map';self.at=elapsed;self.map_start=tail.pos-len(tail.rest);self.call_start=len(tail.calls)
        elif self.phase=='map':
            self.pulse('highlight-next-source-offer','up',self.at+8,elapsed);self.pulse('select-next-source-offer','a',self.at+15,elapsed)
            selected=self.trace.selected(digest(self.hub.encode()),self.venue,self.map_start)
            if selected:self.prepare_fight(tail,elapsed,selected)
        elif self.phase=='final-tour':
            from djtt_native_frontend_return import advance as tour
            if tour(self,tail,elapsed,self.root,self.args,self.services,None):self.phase='done';return True
        if elapsed>650:raise ValueError('bounded native ordinary-cycle deadline expired')
        publish(self.root/'progress.json',json_bytes(dict(serial=self.serial,phase=self.phase,elapsed=elapsed,returns=self.returns,pulses=self.pulses,releases=self.mux.releases)));return False


def run(opts):
    from djtt_animation import private_output
    import djtt_campaign_prototype_native as native
    from djtt_story_campaign_native import native_processes
    root=private_output(opts.work);root.mkdir(parents=True,exist_ok=False)
    source=json.loads(opts.source.read_text());library=CampaignSlots(source['library']);before=library.load('djtt',source['slot'])
    if before['commit']!=source['commit']:raise ValueError('native cycle source slot changed')
    args=arguments(opts,root);services=native.services_for(args);hub=decode_hub(before['checkpoint'],services);who=before['record']['fighter']
    if who['native_profile_index']!=2:raise ValueError('native cycle qualifies profile2 only')
    for name in('epochs','session','provisional','scene-acks','ui-input'):(root/name).mkdir()
    for name in('card.txt','live-pad.txt'):publish(root/name,b'')
    write_once(root/'source-slot.json',json_bytes(dict(library=str(library.root),slot=source['slot'],commit=before['commit'],checkpoint_sha256=digest(before['checkpoint']),fighter=who)));write_once(root/'probe-options.json',json_bytes(dict(policy=POLICY,cycles=COUNT,arguments=str(opts.arguments),record_returns=opts.record_returns)))
    ctl=Controller(root,args,services,hub,who);write_once(root/'capsule.txt',(ctl.folder()/'capsule.txt').read_bytes())
    if not opts.run:return dict(prepared=True,cycles=COUNT,source_commit=before['commit'],native_launches=0,new_fights=0,new_credits=0)
    if native_processes():raise RuntimeError('another native game is running')
    import harness
    from djtt_crew_health import mounted_source
    setup=NativeCribSetup(who,fast=True);stock=mounted_source(Path(harness.REPO)/'game');os.environ['DEFJAM_DATA']=str(args.data_root)
    env=dict(RECOMP_DJTT_NATIVE_HUB=str(root/'capsule.txt'),RECOMP_DJTT_NATIVE_LAUNCH=str(root/'launch.txt'),RECOMP_DJTT_NATIVE_RETURN=str(root/'return.txt'),RECOMP_DJTT_NATIVE_HUB_NEXT=str(root/'next-capsule.txt'),RECOMP_DJTT_UI_STYLE='takeover',RECOMP_TEST_OBSERVATIONS='1',RECOMP_DJTT_STORY_PREVIEW=str(root/'card.txt'),RECOMP_DJTT_SCENE_ACK_DIR=str(root/'scene-acks'),RECOMP_DJTT_UI_INPUT_DIR=str(root/'ui-input'),RECOMP_PAD_LIVE=str(root/'live-pad.txt'),RECOMP_PAD_SCRIPT_FORMAT='seconds',RECOMP_RECORD='1'if opts.record_returns else'0',RECOMP_UNLOCK_ALL='0',RECOMP_TEST_RNG_SEED='1',RECOMP_ASPECT='4:3',RECOMP_START_LOG='1')
    env.update(native.native_input_environment(False,menu_guard=True));env.pop('RECOMP_PAD_SCRIPT_VIRTUAL',None);env.pop('RECOMP_PAD_SCRIPT_KEYS',None)
    env.update(RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR=str(root/'session'),RECOMP_DJTT_CAMPAIGN_V2='1',RECOMP_DJTT_CAMPAIGN_PROTOTYPE='1',RECOMP_DJTT_FULL_CAMPAIGN='1',RECOMP_DJTT_FULL_PREFIGHTS='1',RECOMP_DJTT_FULL_LIVE_MENUS='1',RECOMP_DJTT_CAMPAIGN_LIMBS='1',RECOMP_DJTT_ORDINARY_EVENTS='1',RECOMP_DJTT_EXPANDED_STORY='1',RECOMP_DJTT_CREW_ACTORS='1',RECOMP_DJTT_MIXED_STORY='1',RECOMP_DJTT_EITHER_SCENE='1',RECOMP_DJTT_LOSS_SCENE='1',RECOMP_DJTT_NARRATION_AUDIO='1')
    if opts.record_returns:env.update(RECOMP_RECORD_FPS='5',RECOMP_RECORD_SECONDS='12',RECOMP_RECORD_AUTO_HITCH_MS='0',RECOMP_RECORD_HANG_SECS='0',RECOMP_DJTT_NATIVE_RECORD_RETURN='1')
    stages=setup.stages()[:2]+['getscreeninfo(story/crib=a@15','getscreeninfo(battle/chsvenue=up@8;a@15']
    result=harness.run_game('djtt-'+root.name,stages=stages,shots='@getscreeninfo(story/crib,10,@getscreeninfo(battle/chsvenue,7,@getscreeninfo(story/crib#2,11,@getscreeninfo(battle/chsvenue#2,9,@getscreeninfo(story/crib#3,13',secs=670,story=True,controller=ctl,env=env,inherit_recomp=False)
    from PIL import Image
    captures=[]
    for i,p in enumerate(result.shots()):
        dest=root/f'native-capture-{i:02d}.png';im=Image.open(p);im.save(dest);captures.append(dict(path=str(dest),source=str(p),rgba_sha256=digest(im.convert('RGBA').tobytes())))
    report=dict(schema=POLICY,log=result.log,identity=result.identity,elapsed=result.elapsed,save_ok=result.save_ok,runtime_faults=harness.run_faults(result),controller_error=ctl.error,phase=ctl.phase,cycles=COUNT,source_slot_unchanged=library.load('djtt',source['slot'])==before,stock_unchanged=mounted_source(Path(harness.REPO)/'game')==stock,events=ctl.child.events if ctl.child else[],actions=ctl.child.actions if ctl.child else[],results=ctl.child.results if ctl.child else[],initializations=ctl.child.initial_seen if ctl.child else{},releases=ctl.mux.releases,returns=ctl.returns,pulses=ctl.pulses,native_return=getattr(ctl,'native_return',None),captures=captures,campaign_published=False)
    write_once(root/'session.json',json_bytes(report))
    if not result.save_ok or report['runtime_faults']or ctl.error or ctl.phase!='done'or not report['source_slot_unchanged']or not report['stock_unchanged']:raise ValueError('native cycle did not close at a restored source boundary')
    write_once(root/'final-hub.json',ctl.hub.encode())
    from djtt_native_hub_cycles_audit import audit
    accepted=audit(root,opts.arguments);write_once(root/'acceptance.json',json_bytes(accepted))
    if opts.commit_copy:
        target=CampaignSlots(root/'library');shutil.copytree(library.directory('djtt',source['slot']),target.directory('djtt',source['slot']));payload=ctl.hub.encode();evidence=digest(json_bytes(accepted));operation=digest(json_bytes(dict(policy=POLICY,parent=before['commit'],checkpoint_sha256=digest(payload),evidence=evidence)));kw=dict(operation=operation,evidence=evidence,expected=before['commit']);saved=target.commit('djtt',source['slot'],payload,who,**kw)
        if target.commit('djtt',source['slot'],payload,who,**kw)!=saved:raise ValueError('native cycle duplicate publication changed')
        try:target.commit('djtt',source['slot'],payload,who,operation='0'*64,evidence=evidence,expected=before['commit'])
        except ValueError:pass
        else:raise ValueError('native cycle admitted stale publication')
        if library.load('djtt',source['slot'])!=before:raise ValueError('native cycle changed protected source')
        write_once(root/'publication.json',json_bytes(dict(policy=POLICY,library=str(target.root),slot=source['slot'],parent=before['commit'],commit=saved['commit'],revision=saved['record']['revision'],checkpoint_sha256=digest(payload),operation=operation,evidence=evidence,duplicate_identical=True,stale_parent_refused=True,source_unchanged=True,new_credits=0)))
    return accepted


def parser():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    for name in('source','arguments','work'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--run',action='store_true');p.add_argument('--commit-copy',action='store_true');p.add_argument('--record-returns',action='store_true');return p

if __name__=='__main__':
    opts=parser().parse_args()
    if opts.commit_copy and not opts.run:raise SystemExit('--commit-copy requires --run')
    print(json.dumps(run(opts),indent=2))
