#!/usr/bin/env python3
"""One assisted human Map win to an automatic next startup, never a supplied win.

A separate autonomous first-start check qualifies setup only. The live probe
retains the real result/checkpoints but cannot publish a campaign or run a
second outcome. Existing passive policies are unchanged.
"""
import json
from pathlib import Path
from types import SimpleNamespace
from djtt_native_automatic_probe import Probe
from djtt_native_automatic import require
from djtt_native_human_hub import recover_test_checkpoint
from djtt_native_startup_deadline import check
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_native_covered_loop import COVER

POLICY='djtt-native-live-map-automatic-startup-1'
STARTUP='djtt-native-live-transition-first-start-check-1'

class Controller(Probe):
    policy=POLICY
    live_player=True
    qa_fights=2  # bounded two-initialization research probe, not passive ownership
    deadline_seconds=2400
    unattended_setup_input=False
    initial_check=False
    @staticmethod
    def configure_arguments(args):
        args.human_playtest=True;args.assist=True;args.passive_chain=False
        args.confirm_frontend=False;args.pause_on_initialization=False
        args.initialization_only=False;args.stop_after_start=2
        return args
    audit_arguments=configure_arguments
    @staticmethod
    def replay_selected(root,services,chosen,args):
        recovered,proof=recover_test_checkpoint(chosen,services)
        require((Path(root)/'epochs/0001/health-fork.json').read_bytes()==json_bytes(proof),
            'live transition starting health fork differs')
        return recovered
    def configuration_context(self,config):
        config=super().configuration_context(config)
        config.update(native_live_transition_probe=self.policy,native_transition_cover=COVER,
            native_startup_deadline_seconds=180)
        if self.unattended_setup_input:config['unattended_setup_input']=True
        return config
    def environment_context(self,env):
        env=super().environment_context(env);env['RECOMP_DJTT_NATIVE_TRANSITION_COVER']='1';return env
    def advance(self,tail,elapsed):
        done=super().advance(tail,elapsed)
        self.startup_status=check(self.root,self.mux.releases,self.trace.events,elapsed)
        if self.child and 1 in self.child.initial_seen and not(self.root/'ready.json').exists():
            bounds=[r for r in self.trace.events if r['text'].startswith('[DJTT-NATIVE-HUB] INPUT-BOUND serial=1 ')]
            if bounds:
                write_once(self.root/'ready.json',json_bytes(dict(serial=1,elapsed=elapsed,
                    initialization=self.child.initial_seen[1],assisted=True,automatic_pause=False,
                    status='Native fighter and controls ready. Click the game window and play after the intro.')))
        return done
    def prepare_return(self,tail,elapsed):
        if self.initial_check and self.serial==1 and self.child.stop_reason=='initialization-verified':
            if not(self.root/'ready.json').exists():return
            ready=json.loads((self.root/'ready.json').read_text())
            if elapsed-ready['elapsed']<4:return
            require(not self.child.events and not self.child.results,'first-start check crossed an outcome')
            self.probe_complete=dict(initialized=1,actual_parent_results=0,initial_check=True,
                next_fight_outcome_imported=False,native_save_quit=False)
            self.phase='done';return
        if self.child.finished is not None and self.serial==1:
            raise ValueError('live result reached another source boundary; actual result retained, no unsupported next launch')
        return super().prepare_return(tail,elapsed)
    def report_context(self,report):
        report=super().report_context(report);report['native_startup_status']=getattr(self,'startup_status',None)
        return report

class ParallelController(Controller):
    policy='djtt-native-live-map-automatic-parallel-startup-1'
    allow_parallel_native=True
    def configuration_context(self,config):
        config=super().configuration_context(config)
        config.update(native_parallel_authorized=True,native_timing_qualification=False)
        return config


class StartupController(Controller):
    policy=STARTUP
    initial_check=True
    unattended_setup_input=True
    deadline_seconds=300
    shot_schedule='@djtt.native.input-bound(1),2.001'
    @staticmethod
    def configure_arguments(args):
        args=Controller.configure_arguments(args);args.initialization_only=True
        args.stop_after_start=1;args.confirm_frontend=True;return args
    audit_arguments=configure_arguments


def metadata(root,arguments,kind):
    import djtt_campaign_prototype_native as native
    from campaign_slots import CampaignSlots
    from djtt_native_full_hub_cycles import arguments as unpack
    from djtt_native_commands import CONTROLLER_RETURN_POLICY
    from djtt_native_player_session import POLICY as SCHEMA,FRONTEND_LOG_POLICY
    from djtt_native_return_completion import POLICY as RETURN_POLICY
    from djtt_crew_health import mounted_source
    root=Path(root);s=json.loads((root/'session.json').read_text());slot=json.loads((root/'source-slot.json').read_text());d=json.loads((root/'hub-session.json').read_text())
    require(s['schema']==kind.policy and s['phase']=='done'and s['save_ok']and not s['runtime_faults']
        and not s['controller_error']and s['source_slot_unchanged']and s['stock_unchanged']and not s['campaign_published'],
        'live transition did not close/restored')
    from djtt_test_ko import require_natural_outcome_environment,require_natural_outcome_log
    require_natural_outcome_environment(s['identity']['environment']);require_natural_outcome_log(s['log'])
    before=CampaignSlots(slot['library']).load('djtt',slot['slot'])
    require(before['commit']==slot['commit']and before['record']['fighter']==slot['fighter']and digest(before['checkpoint'])==slot['checkpoint_sha256'],
        'live transition protected source differs')
    wanted=dict(schema=SCHEMA,policy=kind.policy,max_fights=100,source_slot_sha256=digest((root/'source-slot.json').read_bytes()),
        initial_hub_sha256=digest(before['checkpoint']),native_profile_index=slot['fighter']['native_profile_index'],
        live_player=True,assisted=True,qa_fights=2,frontend_call_log=FRONTEND_LOG_POLICY,native_return_completion=RETURN_POLICY,
        native_controller_return=CONTROLLER_RETURN_POLICY,runtime_source=mounted_source(root/'data/extracted'))
    require(all(d.get(k)==v for k,v in wanted.items())and d.get('live_player')is True and d.get('assisted')is True,
        'live transition declaration/input ownership differs')
    env=s['identity']['environment'];expected=native.native_input_environment(True,menu_guard=True)
    if kind.unattended_setup_input:expected['RECOMP_INPUT_IGNORE_FOCUS']='1'
    expected.update(native.assistance_environment(True));expected.update(RECOMP_DJTT_NATIVE_TRANSITION_COVER='1',RECOMP_TEST_OBSERVATIONS='1',
        RECOMP_DJTT_STORY_PREVIEW=str(root/'card.txt'),RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR=str(root/'session'))
    require(all(env.get(k)==v for k,v in expected.items())and all(env.get(k)is None for k in('RECOMP_INPUT_NO_PADS','RECOMP_INPUT_VIRTUAL_PADS','RECOMP_PAD_SCRIPT_VIRTUAL','RECOMP_PAD_SCRIPT_KEYS')),
        'live transition physical-input/assistance environment differs')
    require(s['identity']['working_directory']==str((root/'runtime').resolve())and s['shared_game_link_mutations']==0
        and(root/'runtime/game').resolve()==(root/'data/extracted').resolve(),'live transition mount isolation differs')
    config=json.loads((root/'configuration.json').read_text());require(config['assisted']is True and config['mode']in('human-playtest','initialization-only') and config.get('native_live_transition_probe')==kind.policy,'live transition assistance label differs')
    ready=json.loads((root/'ready.json').read_text());require(ready['serial']==1 and ready['initialization']==s['initializations']['1']and ready['automatic_pause']is False,'live transition ready boundary differs')
    require(all(p['elapsed']<=ready['elapsed']for p in s['pulses']),'live transition supplied pad input after first fighter/control readiness')
    require((root/'live-pad.txt').read_text()==''.join(p['key']+':180\n'for p in s['pulses']),
        'live transition contains undeclared pad input')
    if not kind.initial_check:
        require(not list((root/'ui-input').iterdir()),'live transition queued scripted story confirmations')
    args=kind.audit_arguments(unpack(SimpleNamespace(arguments=arguments),root))
    return s,slot,args


def first_start_audit(root,arguments):
    import djtt_campaign_prototype_native as native
    from djtt_native_automatic_probe import initial_map
    from djtt_campaign_plan import read_initial,plan_bytes
    from djtt_story_campaign import read_checkpoint
    from djtt_native_appearance_audit import bound_profile,controller_ids
    from native_runtime_errors import require_healthy_graphics
    root=Path(root);s,slot,args=metadata(root,arguments,StartupController)
    require_healthy_graphics(s['log'])
    require(not s['events']and not s['results']and not s['returns']and len(s['releases'])==1
        and set(s['initializations'])=={'1'}and not list((root/'session').glob('*-result.bin'))
        and not(root/'session/plan-0002.txt').exists(),'live first-start check contains an outcome/next plan')
    services=native.services_for(args);admitted=initial_map(root,s,slot,services,args,context_class=StartupController)
    cp=read_checkpoint(root/'provisional/0001-before.json');plan=services.plan(cp,1)
    require((root/'session/plan-0001.txt').read_bytes()==plan_bytes(plan),'live first-start typed plan differs')
    initial=read_initial((root/'session/match-0001-initial.bin').read_bytes(),plan);require(initial==s['initializations']['1'],'live first-start actor initialization differs')
    def snap(stage,part):return(root/f'native-appearance-0001-{stage}-{part}.bin').read_bytes()
    who=slot['fighter'];appearance=bound_profile(snap('typed','setup'),snap('actor','setup'),snap('typed','profile'),snap('actor','profile'),who['native_profile_index'],who['name'])
    controller_ids(snap('before-controller-ids','setup'),snap('controller-ids','setup'),snap('before-controller-ids','profile'),snap('controller-ids','profile'),who)
    with Path(s['log']).open()as f:bounds=[line.strip()for line in f if line.startswith('[DJTT-NATIVE-HUB] INPUT-BOUND ')]
    require(len(bounds)==1 and bounds[0].startswith('[DJTT-NATIVE-HUB] INPUT-BOUND serial=1 '),'live first-start input binding differs')
    return dict(schema=STARTUP,source_admission=admitted,initialization=initial,character=appearance,
        physical_controls_enabled=True,actual_human_input_qualified=False,actual_results=0,actual_wins=0,
        native_saves_restored=True,source_unchanged=True,campaign_published=False,
        scope='Assisted physical-input setup and native actor readiness only. No human movement/win, automatic bridge or save publication qualification.')


def audit(root,arguments):
    from djtt_native_automatic_probe import audit as replay
    from djtt_native_covered_loop import cover_observations
    from djtt_story_capture import read_capture
    root=Path(root);saved=json.loads((root/'session.json').read_text())
    context={POLICY:Controller,ParallelController.policy:ParallelController}.get(saved['schema'])
    require(context is not None,'unknown live transition context')
    s,slot,args=metadata(root,arguments,context)
    if context is ParallelController:
        require(s.get('native_parallel_authorized')is True and s.get('timing_qualified')is False,'parallel authorization/provenance differs')
    accepted=replay(root,arguments,context_class=context)
    raw=read_capture((root/'session/match-0001-result.bin').read_bytes())
    require((raw['winners'],raw['losers'])==(1,2)and s['events'][0]['won']is True,
        'live winning gate needs one actual human win; losing evidence retained')
    require(set(s['initializations'])=={'1','2'}and not(root/'session/match-0002-result.bin').exists(),
        'live winning gate crossed a second result')
    accepted.update(schema=context.policy,actual_parent_wins=1,physical_controls_enabled=True,
        native_transition_cover=cover_observations(root,s),new_permanent_credits=0,
        scope='One actual assisted human Map win, manual source UI confirmations and source-selected automatic next actor/input startup. No second result, canonical campaign publication or supplied outcome.')
    if context is ParallelController:accepted.update(native_parallel_authorized=True,timing_qualified=False)
    return accepted


def prepare(opts):
    from campaign_slots import CampaignSlots
    from djtt_animation import private_output
    from djtt_native_full_hub_cycles import arguments
    from djtt_native_player_session import controller_type,qa_target
    from djtt_hub import decode_hub,choose_venue
    from djtt_full_campaign_entry import configured_start
    import djtt_campaign_prototype_native as native
    root=private_output(opts.work);require(not root.exists(),'live preparation needs a new work folder')
    record=json.loads(opts.source.read_text());library=CampaignSlots(record['library'])
    before=library.load('djtt',record['slot']);require(before['commit']==record['commit'],'live preparation source changed')
    args=Controller.configure_arguments(arguments(opts,root/'live'));services=native.services_for(args)
    hub=decode_hub(before['checkpoint'],services)
    base=controller_type(record,qa_fights=2);kind=type('PreparedLiveTransition',(Controller,base),{})
    view=object.__new__(kind);view.services=services;view.args=args
    venues=view.map_venues(hub);target=qa_target(venues,kind.target)
    chosen,choice=choose_venue(hub,target,services);recovered,proof=recover_test_checkpoint(chosen,services)
    cp=configured_start(services,recovered,args);cp,prefix=services.initial_frontend(cp)
    plan=services.preview_plan(cp,1);action=services.frontend_action(cp,prefix)if prefix is not None else None
    require(plan['sequence']==1178 and target==4,'live preparation requires the reviewed Manny/Dragon House start')
    report=dict(schema=POLICY,prepared=True,source=str(opts.source.resolve()),arguments=str(opts.arguments.resolve()),
        source_commit=before['commit'],source_checkpoint_sha256=digest(before['checkpoint']),
        fighter=before['record']['fighter'],map_source=target,sequence=plan['sequence'],opponent='Manny',
        physical_venue='Dragon House',prelude_pages=len(action['pages'])if action else 0,
        health_fork=proof,next_event='Determined only by the actual played result and original source selection; event70 is the supported automatic family.',
        run_work=str(root/'live'),native_launches=0,new_results=0,new_credits=0,
        source_unchanged=library.load('djtt',record['slot'])==before,canonical_publication=False)
    require(report['source_unchanged'],'live preparation modified source')
    root.mkdir(parents=True);write_once(root/'preflight.json',json_bytes(report))
    instructions=f"""Prepared, not launched. One assisted win only.

1. Setup selects Dragon House from the original native Map. Let setup navigate.
2. Read and confirm the {report['prelude_pages']} Manny story pages with A/Enter.
3. Click the game window; play once the intro finishes. No automatic pause.
4. Beat Manny. Player-only infinite health/full Blazin and explicit staged starting-health recovery are enabled. Ring-outs can still lose.
5. Confirm the real results summary and story pages with A/Enter.
6. Once the next fighter starts, put the controller down. The test stops after four seconds; no second win or Save/Quit.
7. Report a crash, stall, wrong fighter/character or unexpected menu immediately.

The next source-selected encounter is checked from your actual result. A different unsupported branch stops with evidence retained.
This is an isolated research fork, not permanent campaign progress. Original saves and source slot stay protected.
"""
    write_once(root/'instructions.txt',instructions.encode())
    return report


def run(opts):
    from djtt_native_full_hub_cycles import run as native_run
    from djtt_native_player_session import controller_type
    require(not opts.commit_copy,'live startup probe cannot publish a campaign')
    if not opts.run:return prepare(opts)
    parallel=getattr(opts,'allow_parallel',False)
    require(not parallel or not opts.initial_check,'parallel override is for the owner-present live test only')
    context=ParallelController if parallel else StartupController if opts.initial_check else Controller
    base=controller_type(json.loads(opts.source.read_text()),qa_fights=2)
    kind=type('LiveTransitionNative',(context,base),{})
    return native_run(opts,controller_type=kind,policy=context.policy,human=True,assisted=True,
        auditor=first_start_audit if opts.initial_check else audit,isolated_workdir=True)

if __name__=='__main__':
    from djtt_native_full_hub_cycles import parser
    p=parser();p.add_argument('--initial-check',action='store_true');p.add_argument('--allow-parallel',action='store_true');opts=p.parse_args()
    print(json.dumps(run(opts),indent=2))
