#!/usr/bin/env python3
"""Observe one actual Map fight and automatic Jervis startup, without publishing.

Stops after the second actor/input initialization. No next result is imported,
no native Save/Quit is claimed and the source campaign remains unchanged.
"""
import json
from pathlib import Path
from djtt_native_hub_cycles import Mux
from djtt_native_player_session import QAController, controller_type
from djtt_native_automatic import POLICY as AUTO_POLICY, admission, request, transport_request, require
import djtt_campaign_frontend as frontend
import djtt_campaign_prototype_native as native
from djtt_story_campaign import digest, json_bytes, write_once, read_checkpoint
from djtt_story_campaign_continuous import publish
from djtt_story_checkpoint import encode

POLICY = 'djtt-native-automatic-jervis-startup-probe-1'


class AutomaticMux(Mux):
    def arm(self, serial, elapsed, checkpoint):
        owner = self.owner
        if serial == owner.serial:
            return super().arm(serial, elapsed, checkpoint)
        if serial != owner.serial + 1 or serial != len(self.releases) + 1:
            raise ValueError('automatic native epoch is not next')
        cp, plan, proof = admission(owner.root, owner.services, owner.serial,
            owner.child.actions, owner.child.results, owner.child.events, owner.last_log,
            owner.who['native_profile_index'],policy=getattr(owner,'automatic_source_policy',AUTO_POLICY))
        if checkpoint != plan['checkpoint_sha256']:
            raise ValueError('automatic released checkpoint differs')
        proof['token'] = digest(owner.hub.encode())
        owner.serial = serial
        folder = owner.folder()
        folder.mkdir()
        raw_proof = json_bytes(proof)
        hashes = {k: proof[k] for k in ('parent_plan','result','summary','receipt','checkpoint','plan')}
        hashes.update(token=proof['token'], proof=digest(raw_proof))
        wire = transport_request(getattr(owner,'automatic_source_policy',AUTO_POLICY),proof['next_event'],
            profile=owner.who['native_profile_index'], parent=serial-1, **hashes)
        write_once(folder/'automatic-proof.json', raw_proof)
        write_once(folder/'automatic-request.txt', wire)
        write_once(folder/'automatic-checkpoint.json', encode(cp))
        publish(owner.root/'automatic-proof.json', raw_proof)
        publish(owner.root/'automatic.txt', wire)
        row = dict(serial=serial, elapsed=elapsed, checkpoint=checkpoint,
            plan_sha256=proof['plan'], request_sha256=digest(wire), automatic=True,
            parent=serial-1, proof_sha256=digest(raw_proof))
        self.releases.append(row)
        write_once(folder/'launch.json', json_bytes(row))
        owner.automatic_events.append(row)


class Probe:
    policy = POLICY
    startup_only = True
    deadline_seconds = 800
    shot_schedule = '@djtt.native.input-bound(1),3.001,@djtt.native.input-bound(2),2.002'
    @staticmethod
    def configure_arguments(args):
        args.pause_on_initialization=False
        args.stop_after_start=2
        return args
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.mux=AutomaticMux(self)
        self.automatic_events=[]
        self.probe_complete=None
    def configuration_context(self, config):
        config=super().configuration_context(config)
        config['native_automatic_policy']=AUTO_POLICY
        config['native_automatic_startup_only']=self.startup_only
        config['native_automatic_lifecycle']='original-main-menu-observed-1'
        return config
    def environment_context(self, env):
        env=super().environment_context(env)
        env.update(RECOMP_DJTT_NATIVE_AUTOMATIC=str(self.root/'automatic.txt'),
            RECOMP_DJTT_NATIVE_AUTOMATIC_PROOF=str(self.root/'automatic-proof.json'))
        return env
    def advance(self,tail,elapsed):
        # Shared-machine tests are serial. If another workstream launches a
        # game after our preflight, fail our own probe and leave theirs alone.
        if not getattr(self,'allow_parallel_native',False)and elapsed>=getattr(self,'next_process_check',0):
            from djtt_story_campaign_native import native_processes
            if len(native_processes())>1:
                raise ValueError('another native workstream started; stopping only this probe')
            self.next_process_check=elapsed+2
        self.last_log=tail.path
        return super().advance(tail,elapsed)
    def prepare_return(self,tail,elapsed):
        c=self.child
        if self.startup_only and self.serial==2 and c.stop_reason=='next-fight-initialized':
            if len(c.events)!=1 or len(c.results)!=1 or set(c.initial_seen)!={1,2}:
                raise ValueError('automatic startup probe crossed an outcome boundary')
            bound=[r for r in self.trace.events if r['text'].startswith('[DJTT-NATIVE-HUB] INPUT-BOUND serial=2 ')]
            if not bound or elapsed-c.finished<4:return
            self.probe_complete=dict(elapsed=elapsed,initialized=2,actual_parent_results=1,
                next_fight_outcome_imported=False,native_save_quit=False)
            self.phase='done'
            return
        return super().prepare_return(tail,elapsed)
    def report_context(self,report):
        report=super().report_context(report)
        report['automatic_events']=self.automatic_events
        report['automatic_startup_probe']=self.probe_complete
        return report


def initial_map(root, saved, source, services, args, *, context_class=Probe, qa_fights=2):
    from campaign_slots import CampaignSlots
    from djtt_hub import decode_hub, choose_venue
    from djtt_full_campaign_entry import configured_start
    from djtt_native_visit_audit import replay_visit
    from djtt_crew_health import mounted_source
    library=CampaignSlots(source['library']);before=library.load('djtt',source['slot'])
    require(before['commit']==source['commit'] and before['record']['fighter']==source['fighter'],
        'automatic initial campaign/profile binding differs')
    hub=decode_hub(before['checkpoint'],services)
    start=json.loads((root/'source.json').read_text())
    record=json.loads((root/'epochs/0001/map-admission.json').read_text())
    accepted,visit=replay_visit(hub,services,start,saved['log'],record['visit_log_start'],
        record['visit_log_end'],root/'visits/0001')
    require(digest(accepted.encode())==record['hub_sha256'] and visit['sync']==record['read_sync'],
        'automatic parent Map/read admission differs')
    chosen,choice=choose_venue(accepted,record['venue']['source_id'],services)
    require((root/'epochs/0001/selected.json').read_bytes()==encode(chosen)
        and (root/'epochs/0001/selection.json').read_bytes()==json_bytes(choice),
        'automatic initial source selection differs')
    selected=context_class.replay_selected(root,services,chosen,args) if hasattr(context_class,'replay_selected') else chosen
    cp=configured_start(services,selected,args);cp,prefix=services.initial_frontend(cp)
    prepared=cp
    actions=[a for a in saved['actions'] if a['after_match']==0]
    require(len(actions)==(1 if prefix is not None else 0),'automatic initial prelude count differs')
    if prefix is not None:
        done,receipt=frontend.replay(root,cp,prefix,services,saved['log'],actions[0])
        cp,following=native.after_scene(services,done,receipt,1,False,True)
        require(cp is not None and 'frontend_action' not in following,'automatic parent prelude did not release one fight')
    require((root/'provisional/0001-before.json').read_bytes()==encode(cp),'automatic parent checkpoint differs from actual Map/prelude')
    args.native_frontend_probe=dict(policy=context_class.policy,cycles=100,hub_sha256=record['hub_sha256'])
    expected,*_=native.configuration_for(args,chosen,prepared,services,mounted_source(root/'data/extracted'))
    expected.update(native_cycle_count=100,frontend='Two ordinary original native Map/fight/Crib visits; no Battle-menu pad route; two-message phone subset.',native_input_policy='native-typed-port-snapshot-and-rebind-1')
    source_view=json.loads((root/'source.json').read_text())
    declared=json.loads((root/'hub-session.json').read_text())
    flags={k:declared[k]for k in('native_map_projection','native_profile_policy','native_direct_map')if k in declared}
    base=controller_type(flags,qa_fights=qa_fights);kind=type('AuditAutomaticNativeContext',(context_class,base),{})
    view=object.__new__(kind);view.asset=source_view['phone_asset'];view.args=args
    expected=view.configuration_context(expected)
    require(json.loads((root/'configuration.json').read_text())==expected,'automatic initial runtime configuration differs')
    return dict(source_commit=before['commit'],actual_map_venue=record['venue'],
        checkpoint_sha256=digest(encode(cp)),confirmed_prefight=len(actions),phone_visit=visit)


def audit(root, argument_file, *, context_class=Probe, completed_loss=False):
    from types import SimpleNamespace
    from campaign_slots import CampaignSlots
    from djtt_native_full_hub_cycles import arguments
    from djtt_campaign_prototype_native import services_for
    from djtt_campaign_plan import read_initial
    from djtt_native_appearance_audit import bound_profile, controller_ids
    from djtt_native_profile import entry
    from djtt_crew_health import mounted_source
    root=Path(root)
    saved=json.loads((root/'session.json').read_text())
    source=json.loads((root/'source-slot.json').read_text())
    require(completed_loss is (not context_class.startup_only),'automatic audit context differs')
    require(saved['schema']==context_class.policy and saved['phase']=='done' and saved['save_ok']
        and not saved['runtime_faults'] and not saved['controller_error']
        and saved['source_slot_unchanged'] and saved['stock_unchanged'], 'automatic startup did not close/restored')
    require(len(saved['events'])==len(saved['results'])==(2 if completed_loss else 1) and len(saved['releases'])==2
        and len(saved['returns'])==(1 if completed_loss else 0) and not saved['campaign_published'], 'automatic startup imported an undeclared result/return')
    args=arguments(SimpleNamespace(arguments=argument_file),root)
    if hasattr(context_class,'audit_arguments'):args=context_class.audit_arguments(args)
    args.stop_after_start=None if completed_loss else 2
    services=services_for(args)
    initial_proof=initial_map(root,saved,source,services,args,context_class=context_class)
    admit=getattr(context_class,'startup_source_admission',admission)
    cp,plan,proof=admit(root,services,1,saved['actions'],saved['results'][:1],saved['events'][:1],saved['log'],source['fighter']['native_profile_index'])
    proof['token']=digest((root/'epochs/0001/hub.json').read_bytes())
    # Phone reads can update the Map-choice checkpoint before launch.
    admission_record=json.loads((root/'epochs/0001/map-admission.json').read_text())
    proof['token']=admission_record['hub_sha256']
    expected=json_bytes(proof)
    require((root/'epochs/0002/automatic-proof.json').read_bytes()==expected,'automatic proof differs from original source replay')
    hashes={k:proof[k]for k in('parent_plan','result','summary','receipt','checkpoint','plan')}
    hashes.update(token=proof['token'],proof=digest(expected))
    if hasattr(context_class,'startup_source_wire'):wire=context_class.startup_source_wire(proof,**hashes)
    else:wire=request(profile=source['fighter']['native_profile_index'],parent=1,**hashes)
    require((root/'epochs/0002/automatic-request.txt').read_bytes()==wire,'automatic native request differs')
    init=read_initial((root/'session/match-0002-initial.bin').read_bytes(),plan)
    require(init==saved['initializations']['2'],'automatic next physical initialization differs')
    who=source['fighter'];evidence={}
    for serial in(1,2):
        path=lambda stage,kind:root/f'native-appearance-{serial:04d}-{stage}-{kind}.bin'
        evidence[str(serial)]=bound_profile(path('typed','setup').read_bytes(),path('actor','setup').read_bytes(),
            path('typed','profile').read_bytes(),path('actor','profile').read_bytes(),who['native_profile_index'],who['name'])
        controller_ids(path('before-controller-ids','setup').read_bytes(),path('controller-ids','setup').read_bytes(),
            path('before-controller-ids','profile').read_bytes(),path('controller-ids','profile').read_bytes(),who)
    from djtt_native_commands import with_input_bootstrap, CONTROLLER_RETURN
    tags=[];starts=0;map_selections=0;save_calls=0;direct=[];lifecycle=[];bound=[]
    with Path(saved['log']).open()as stream:
        for line in stream:
            line=line.strip()
            if line.startswith('[DJTT-NATIVE-HUB] AUTOMATIC '):tags.append(line)
            if line.startswith(('[DJTT-NATIVE-HUB] AUTOMATIC-CLEANUP ',
                '[DJTT-NATIVE-HUB] AUTOMATIC-EXIT ','[DJTT-NATIVE-HUB] AUTOMATIC-SHELL ',
                '[DJTT-NATIVE-HUB] AUTOMATIC ')):lifecycle.append(line)
            if line.startswith('[FE-INJECT-DIRECT] '):direct.append(line[len('[FE-INJECT-DIRECT] '):])
            if line.startswith('[DJTT-NATIVE-HUB] INPUT-BOUND '):bound.append(line)
            map_selections+=line.startswith('[DJTT-NATIVE-HUB] SELECT ')
            starts+=line.startswith('[FUNCCALL] Game.StartGame(')
            save_calls+=line.startswith('[FUNCCALL] MemCard.Save(')
    req=digest(wire)
    wanted=f'[DJTT-NATIVE-HUB] AUTOMATIC parent=1 serial=2 event={cp.sequence} token={proof["token"]} profile={who["native_profile_index"]} request={req} proof={digest(expected)} checkpoint={proof["checkpoint"]} plan={proof["plan"]}'
    require(tags==[wanted] and map_selections==1 and starts==0 and save_calls==(1 if completed_loss else 0),'automatic launch/Map/save observation differs')
    require(lifecycle==[
        '[DJTT-NATIVE-HUB] AUTOMATIC-CLEANUP serial=1 controllers=0; original Battle.EndUserIDThumbCtrl',
        f'[DJTT-NATIVE-HUB] AUTOMATIC-EXIT parent=1 request={req}; original main-menu lifecycle bridge',
        f'[DJTT-NATIVE-HUB] AUTOMATIC-SHELL parent=1 request={req}; original main-menu frontend observed',
        wanted],'automatic native teardown/readiness observation differs')
    wanted_commands=[]
    for serial in(1,2):
        physical=services.plan(read_checkpoint(root/f'provisional/{serial:04d}-before.json'),serial)
        wanted_commands+=with_input_bootstrap(['Game.StartBattleMode()','Game.ResetMatchData()',
            'Game.SetMatchRules(0)',f'MemCard.SetBMCurrentUserIndex(0,{who["native_profile_index"]})',
            'Game.StartGame()',f'Game.ChooseVenue({physical["venue"]})','Game.SetMatchType(0)',
            'Controller.ControllerSetup(0,0,99,0)',f'Controller.ControllerSetup(1,-1,{physical["opponent"]},1)'])+list(CONTROLLER_RETURN)
        if serial==1:wanted_commands+=['Battle.EndUserIDThumbCtrl()','Game.StartMainMenu(3)']
    if completed_loss:wanted_commands+=['Battle.EndUserIDThumbCtrl()',f'MemCard.SetCurrentUserIndex({who["native_profile_index"]},0)','Controller.ControllerSetup(-1,0,99,0)','Controller.ControllerSetup(0,0,99,0)','Game.StartStoryMode(0,0)']
    require(direct==wanted_commands and len(bound)==2
        and all(f'serial={i} port=0 'in line for i,line in enumerate(bound,1)),
        'automatic original native commands/input frontier differs')
    old=(root/'native-appearance-0002-automatic-parent-profile.bin').read_bytes()
    shell=(root/'native-appearance-0002-automatic-shell-profile.bin').read_bytes()
    actor=(root/'native-appearance-0002-actor-profile.bin').read_bytes()
    require(len(old)==len(shell)==len(actor)==0x5950
        and old[0xc:]==shell[0xc:]==actor[0xc:],
        'automatic original exit/start changed selected profile appearance/body')
    require(old[:8]==shell[:8] and old[9:0xc]==shell[9:0xc] and shell[8]in(0,1),
        'automatic original exit changed another selected-profile header field')
    previous=(root/'native-appearance-0001-actor-profile.bin').read_bytes()
    native_profile_lifecycle=dict(before_bridge_body_sha256=digest(old[0xc:]),
        after_bridge_body_sha256=digest(shell[0xc:]),actor_body_sha256=digest(actor[0xc:]),
        before_bridge_loaded=old[8],after_bridge_loaded=shell[8],
        actual_parent_battle_changed_bytes=sum(a!=b for a,b in zip(previous[0xc:],old[0xc:])),
        bridge_changed_body_bytes=0)

    library=CampaignSlots(source['library']);before=library.load('djtt',source['slot'])
    require(before['commit']==source['commit'] and digest(before['checkpoint'])==source['checkpoint_sha256'], 'automatic probe changed source campaign')
    return dict(schema=context_class.policy,automatic_policy=AUTO_POLICY,actual_parent_results=1,
        actual_source_map_selections=1,initial_source_admission=initial_proof,next_event=cp.sequence,next_initialization=init,native_lifecycle=lifecycle,original_commands=direct,
        selected_native_character=evidence,native_profile_lifecycle=native_profile_lifecycle,native_entry=entry(root,who),native_saves_restored=True,
        native_save_quit=False,campaign_published=False,new_permanent_credits=0,
        scope='One real source-selected Map result plus confirmed source automatic Jervis startup. No winning outcome or subsequent result/save/credit is claimed. Initial Map, native phone reads and parent prelude replay independently; this probe does not publish campaign progress.')


def run(opts):
    from djtt_native_full_hub_cycles import run as run_native
    if opts.commit_copy:
        raise ValueError('automatic startup probe cannot publish a campaign')
    source=json.loads(opts.source.read_text())
    base=controller_type(source,qa_fights=2)
    kind=type('AutomaticJervisStartup',(Probe,base),{})
    return run_native(opts,controller_type=kind,policy=POLICY,auditor=audit,isolated_workdir=True)


if __name__=='__main__':
    from djtt_native_full_hub_cycles import parser
    opts=parser().parse_args()
    print(json.dumps(run(opts),indent=2))
