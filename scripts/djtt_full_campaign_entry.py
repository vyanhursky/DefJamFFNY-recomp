#!/usr/bin/env python3
"""Fresh Rollins tutorial shell into the full DJTT story, in one native process.

DJFFNY supplies combat. No tutorial combat detector or learned flags are invented.
Default prepares only. UI-only QA routes may skip/review training; actual wins
require the owner. All campaign publication follows original replay/save restore.
"""
import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
from types import SimpleNamespace

from djtt_animation import private_output
from djtt_story_campaign import digest,json_bytes,write_once,read_checkpoint
from djtt_story_checkpoint import encode
from djtt_tutorial import TutorialStore,initial_state,transition,state_token,require
from djtt_tutorial_campaign import TutorialServices,read_seed,seed_bytes
from djtt_tutorial_native import TutorialRuntime,TutorialMenu,prepare_session,handoff_views
from djtt_tutorial_ui import view,accepted_action
from djtt_scene_ui import UiTrace
from djtt_campaign_full import FullCampaignServices
from djtt_campaign_menus import CampaignMenus
from djtt_campaign_prototype_native import assisted_start,controller_for,configuration_for,native_input_environment,assistance_environment,prototype_start,recording_environment
import djtt_campaign_prototype_native as native_campaign
from djtt_story_campaign_native import native_processes
from djtt_story_campaign_continuous import RecordingSpaceGate,publish
from djtt_crew_health import mounted_source

POLICY='djtt-full-fresh-tutorial-to-campaign-1'


def options(args):
    for name in('full_campaign','full_prefights','full_live_menus','full_story_art','mapped_limbs','automatic_story',
        'compound_story','mixed_story','either_scene','loss_scene','ordinary_fights','scene_only_events','expanded_story','crew_recruitment','crew_actors'):
        setattr(args,name,True)
    for name,default in dict(temporary_arena=None,narration_assets=None,narration_scenes=None,narration_voices=None,
        cap_portrait_profile=None,story_portraits=None,stop_after_start=None,stop_after_next_start=False,
        fresh_profile=None,reference_completed_tutorial=None,rng_words=None,interrupt_after=None).items():
        if not hasattr(args,name):setattr(args,name,default)
    require(type(getattr(args,'native_profile_index',2))is int and 0<=getattr(args,'native_profile_index',2)<=3,'invalid native character index')
    require(not(args.assist and args.passive_chain),'passive campaign cannot enable assistance')
    require(not args.test_route or args.passive_chain or args.initialization_only,'tutorial QA navigation requires passive or initialization mode')
    require(not args.confirm_frontend or args.passive_chain or args.initialization_only,'automated confirmations cannot play a human test')
    require(1<=args.events<=100 and 1<=args.seconds_per_event<=3600,'invalid campaign bounds')
    require(not args.stop_after_next_start or args.events>=2,'next-start boundary requires at least2 events')
    require(args.stop_after_start is None or type(args.stop_after_start)is int and 2<=args.stop_after_start<=args.events,'invalid next-fight initialization boundary')
    require(not(args.stop_after_next_start and args.stop_after_start not in(None,2)),'conflicting next-start boundaries')
    from djtt_tutorial_paper import validate_options
    validate_options(args)
    return args


def configured_start(services,cp,args):
    cp=assisted_start(cp,args.assist,mapped_limbs=True,automatic_story=True,compound_story=True,mixed_story=True,
        either_scene=True,loss_scene=True,ordinary_fights=True,scene_only_events=True,expanded_story=True,crew_recruitment=True,crew_actors=True,full_campaign=bool(getattr(services,'full_campaign',False)))
    return services.prepare_initial(cp)


def audit_entry(root,args,saved,configuration,initial):
    """Read-only fresh constructor, tutorial UI/journal and first-offer replay."""
    require(configuration.get('tutorial_entry_policy')==POLICY and saved['identity']['environment'].get('RECOMP_DJTT_FULL_TUTORIAL')=='1','tutorial entry policy/environment differs')
    services=TutorialServices(args.elf,args.assets,args.host)
    seed=read_seed((root/'seed.json').read_bytes());services.validate(seed)
    require(seed['qualification']=='native-pending','fresh entry cannot import reference completion')
    origin=seed['profile_origin'];fresh,proof=services.fresh(origin['area'],origin['style_menu'],
        profile=seed['pages']['profile']if origin['kind']=='captured-fresh-character'else None,rng_words=tuple(seed['rng']['words']))
    require(seed_bytes(fresh)==seed_bytes(seed)and json_bytes(proof)==(root/'fresh-proof.json').read_bytes(),'fresh constructor replay differs')
    bootstrap=json.loads((root/'tutorial-journal/bootstrap.json').read_text())
    store=TutorialStore(root/'tutorial-journal',bootstrap,resume=True)
    require(store.state['phase']=='exited'and not store.state['successes']and bootstrap.get('detector_policy')is None,'unregistered tutorial success cannot enter campaign')
    receipt,closed,proof=services.close_journal(seed,store)
    cp,offer=services.first_offer(seed,closed,proof,receipt,venue=6);cp=prototype_start(cp)
    require(encode(cp)==encode(initial)and encode(cp)==(root/'entry-first-before.json').read_bytes(),'tutorial first campaign checkpoint differs')
    for name,value in(('exit-receipt',receipt),('exit-proof',proof),('first-offer',offer)):
        require((root/(name+'.json')).read_bytes()==json_bytes(value),'tutorial original replay differs: '+name)
    for kind,data in closed.items():require((root/('closed-'+kind+'.bin')).read_bytes()==data,'tutorial closed source page differs')
    boundary=json.loads((root/'tutorial-entry-receipt.json').read_text());end=boundary['prefix_log_end']
    require(boundary==dict(schema=POLICY,exit_journal_tip=store.parent,confirmed_message=handoff_views(services,store,cp,proof,receipt)[0]['token'],
        first_checkpoint_sha256=digest(encode(cp)),prefix_log_end=end,new_fights=0,new_wins=0,new_earnings=0),'tutorial entry receipt differs')
    trace=UiTrace();trace.poll(saved['log'],limit=end)
    state=initial_state(bootstrap['flags'],intro_pages=bootstrap['intro_pages'],lesson_pages=bootstrap['lesson_pages']);tokens=[]
    class ReplayStore:
        def __init__(self):self.bootstrap=bootstrap;self.state=state
        def action(self,kind,**fields):return dict(token=state_token(self.state,bootstrap['binding']),kind=kind,**fields)
    replay=ReplayStore()
    from djtt_tutorial_paper import saved_paper
    paper=saved_paper(configuration,services,seed);navigation={};paper_tokens=[]
    def check(value,expected_action):
        token=value['token'];tokens.append(token)
        require((root/'views'/(token+'.json')).read_bytes()==json_bytes(value),'tutorial source view differs')
        confirmed=json.loads((root/'views'/(token+'.confirmed.json')).read_text())
        require(set(confirmed)=={'token','action','log_end'}and confirmed['token']==token and confirmed['action']==expected_action,'tutorial action receipt differs')
        partial=UiTrace();partial.poll(saved['log'],limit=confirmed['log_end'])
        if paper is not None and value['phase']=='intro':
            navigation.update(paper.verify(root,value,replay.state['intro_page'],partial));paper_tokens.append(token)
        require(accepted_action(value,partial,(root/'scene-acks'/(token+'.ack')).read_bytes())==expected_action,'tutorial renderer action differs')
    for row in store.rows:
        check(view(replay,services.catalog,services.intro),row['action'])
        replay.state=transition(replay.state,row['action'],binding=bootstrap['binding'])
    check(handoff_views(services,store,cp,proof,receipt)[0],dict(kind='release-first-offer'))
    require(trace.pages==tokens and trace.acks==tokens and len(tokens)==len(set(tokens)),'tutorial prefix page order differs')
    require({p.stem.removesuffix('.paper')for p in(root/'views').glob('*.paper.json')}==set(paper_tokens),'unexpected or missing tutorial paper artifacts')
    inputs=[];keys=[]
    for path in (root/'input').iterdir():
        if path.name.endswith('.key'):
            require(paper is not None and path.name in navigation and path.read_bytes()==navigation[path.name],'tutorial source navigation differs');keys.append(path.name)
        else:
            require(path.name.endswith('.press')and path.stem in tokens and path.read_bytes()==f'DJTI1\n{path.stem}\n'.encode('ascii'),'tutorial QA input differs');inputs.append(path.stem)
        require((root/'ui-input'/path.name).read_bytes()==path.read_bytes(),'tutorial QA input forwarding differs')
    if paper is not None:require(sorted(keys)==configuration.get('tutorial_navigation_files',[]),'tutorial navigation configuration differs')
    else:require('tutorial_navigation_files'not in configuration,'legacy tutorial has unexpected navigation policy')
    require(sorted(inputs)==configuration.get('tutorial_input_tokens',[])and end==configuration.get('tutorial_prefix_end'),'tutorial prefix configuration differs')
    return dict(policy=POLICY,confirmed_tokens=tokens,input_tokens=sorted(inputs),original_replay_identical=True,
        learned=store.state['count'],native_lesson_successes=0,new_fights=0,new_credits=0,native_launches=0,prefix_log_end=end)


def run(args):
    args=options(args);root=private_output(args.work);args.checkpoint=root/'entry-first-before.json'
    if args.resume:
        require((root/'session.json').is_file(),'fresh entry resume requires a closed native session')
        if args.initialization_only:
            _,report,candidate=native_campaign.session_candidate(root,initialization=True)
            report['audit']=native_campaign.audit_session(root,args,candidate=candidate);return report
        return native_campaign.publish_session(root,args)
    live=bool(args.human_playtest or args.passive_chain or args.initialization_only)
    require(not live or not native_processes(),'another native game is running')
    root.mkdir(parents=True,exist_ok=False)
    tutorial=TutorialServices(args.elf,args.assets,args.host)
    seed,bootstrap=prepare_session(args,tutorial,root)
    store=TutorialStore(root/'tutorial-journal',bootstrap)
    if not live:return dict(prepared=True,native_launches=0,phase=store.state['phase'],policy=POLICY)
    require((args.data_root/'save/UserData/45410049').is_dir(),'fresh campaign needs the isolated retained native CAP save')
    import harness
    harness.pipeline_state.verify_build(Path(harness.REPO),harness.RELEASE_PRESET,python=harness.pipeline_state.RECORDED)
    campaign=native_campaign.services_for(args);stock=mounted_source(Path(harness.REPO)/'game')
    (root/'provisional').mkdir();(root/'ui-input').mkdir();(root/'scene-acks').mkdir()
    space=RecordingSpaceGate(root);space.check(0,starting=True)
    from djtt_tutorial_paper import TutorialPaperRuntime
    Runtime=TutorialPaperRuntime if getattr(args,'source_tutorial_dialogue',False)else TutorialRuntime
    class Entry(Runtime):
        def __init__(self):
            self.campaign=None;self.configuration=None
            super().__init__(tutorial,seed,store,root,route=args.test_route)
        def acknowledgement_directory(self):return root/'scene-acks'
        def begin_exit(self):
            super().begin_exit()
            # Full campaign owns the actual Meca pre-fight transaction next.
            self.handoff_views=self.handoff_views[:1]
        def on_handoff_complete(self,tail,elapsed):
            initial=self.cp
            write_once(args.checkpoint,encode(initial))
            write_once(root/'tutorial-entry-receipt.json',json_bytes(dict(schema=POLICY,exit_journal_tip=store.parent,
                confirmed_message=self.message_view['token'],first_checkpoint_sha256=digest(encode(initial)),
                prefix_log_end=self.prefix_end,new_fights=0,new_wins=0,new_earnings=0)))
            cp=configured_start(campaign,initial,args);cp,prefix=campaign.initial_frontend(cp)
            require(prefix is not None,'fresh entry must retain its unconfirmed original opening dialogue')
            first=campaign.preview_plan(cp,1)
            write_once(root/'initial-prefix-before.json',encode(cp));write_once(root/'initial-prefix-parent.json',json_bytes(prefix))
            configuration,*_=configuration_for(args,initial,cp,campaign,stock)
            configuration.update(tutorial_entry_policy=POLICY,tutorial_prefix_end=self.prefix_end,
                tutorial_input_tokens=sorted(p.stem for p in(root/'input').glob('*.press')))
            if hasattr(self,'paper'):configuration.update(tutorial_paper=self.paper.configuration,tutorial_navigation_files=sorted(p.name for p in(root/'input').glob('*.key')))
            write_once(root/'configuration.json',json_bytes(configuration));self.configuration=configuration
            menu=TutorialMenu(harness.build_pad_script(harness.ONE_ON_ONE_SETUP+['controllersetup(1,=a@24+4x6']),harness.TITLE_ANCHOR)
            self.campaign=controller_for(args,campaign,cp,first,root,space,prefix=prefix,menu=menu,
                subsequent_menus=CampaignMenus(harness),initial_log_start=self.prefix_end)
        def advance(self,tail,elapsed):
            if self.campaign is not None:return self.campaign.advance(tail,elapsed)
            done=super().advance(tail,elapsed)
            for pattern in(('*.press','*.key')if hasattr(self,'paper')else('*.press',)):
                for path in(root/'input').glob(pattern):write_once(root/'ui-input'/path.name,path.read_bytes())
            return done
    controller=Entry();os.environ['DEFJAM_DATA']=str(args.data_root)
    env=dict(RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR=str(root/'session'),RECOMP_DJTT_CAMPAIGN_V2='1',RECOMP_DJTT_CAMPAIGN_PROTOTYPE='1',
        RECOMP_DJTT_STORY_PREVIEW=str(root/'card.txt'),RECOMP_DJTT_SCENE_ACK_DIR=str(root/'scene-acks'),RECOMP_DJTT_UI_INPUT_DIR=str(root/'ui-input'),
        RECOMP_PAD_LIVE=str(root/'live-pad.txt'),RECOMP_PAD_SCRIPT='',RECOMP_PAD_SCRIPT_FORMAT='milliseconds',
        RECOMP_FE_INJECT=f'setbmcurrentuserindex#*=>MemCard.SetBMCurrentUserIndex(0,{getattr(args,"native_profile_index",2)})',
        RECOMP_START_LOG='1',RECOMP_TEST_OBSERVATIONS='1',RECOMP_TEST_RNG_SEED='1',
        RECOMP_DJTT_FULL_CAMPAIGN='1',RECOMP_DJTT_FULL_PREFIGHTS='1',RECOMP_DJTT_FULL_LIVE_MENUS='1',RECOMP_DJTT_FULL_TUTORIAL='1',
        RECOMP_DJTT_CAMPAIGN_LIMBS='1',RECOMP_DJTT_ORDINARY_EVENTS='1',RECOMP_DJTT_EXPANDED_STORY='1',RECOMP_DJTT_CREW_ACTORS='1',
        RECOMP_DJTT_MIXED_STORY='1',RECOMP_DJTT_EITHER_SCENE='1',RECOMP_DJTT_LOSS_SCENE='1',
        RECOMP_WINDOW_SHOT=str(root/'fresh-entry-window.bmp'),RECOMP_WINDOW_SHOT_FRAME='160')
    if getattr(args,'takeover_ui',False):env['RECOMP_DJTT_UI_STYLE']='takeover'
    env.update(recording_environment(args));env.update(native_input_environment(args.human_playtest));env.update(assistance_environment(args.assist))
    if args.narration_voices:env['RECOMP_DJTT_NARRATION_AUDIO']='1'
    require(not native_processes(),'another native game started during fresh preparation')
    # The full 25-lesson UI catalog precedes the ordinary native menu startup.
    startup_seconds = 600 if args.test_route == 'catalog' else 360
    native=harness.run_game('djtt-full-fresh-entry',secs=startup_seconds if args.initialization_only else args.seconds_per_event*args.events+300,
        scripted=False,controller=controller,env=env,inherit_recomp=False)
    require(mounted_source(Path(harness.REPO)/'game')==stock,'mounted native crew sources changed');native.identity['crew_runtime_source']=stock
    child=controller.campaign
    report=dict(policy=native_campaign.POLICY,log=native.log,identity=native.identity,summary=native.summary,
        assisted=args.assist,assistance=native_campaign.ASSISTANCE if args.assist else None,
        save_ok=native.save_ok,runtime_faults=harness.run_faults(native),verification_error=controller.error,
        events=child.events if child else[],initializations=child.initial_seen if child else{},actions=child.actions if child else[],
        pending_action=(dict(after_match=len(child.events),accepted=list(child.pending.accepted),log_start=child.pending.start,
            **(dict(selected_row=child.pending.selected_row)if child.pending.action.get('actor_selection')and child.pending.accepted else{}))if child and child.pending else None),
        stop_reason=child.stop_reason if child else None,elapsed=native.elapsed,campaign_committed=False,tutorial_entry_policy=POLICY)
    if getattr(args,'source_results',False):report.update(results=child.results if child else[],pending_result=child.pending_result.view if child and child.pending_result else None)
    publish(root/'session.json',json_bytes(report))
    if(root/'fresh-entry-window.bmp').exists():harness.bmp_to_png(root/'fresh-entry-window.bmp')
    require(native.save_ok and not report['runtime_faults']and controller.error is None and child is not None and child.stop_reason is not None,'fresh campaign did not close at a restored verified boundary')
    if args.initialization_only:
        _,_,candidate=native_campaign.session_candidate(root,initialization=True)
        report['audit']=native_campaign.audit_session(root,args,candidate=candidate);publish(root/'session.json',json_bytes(report));return report
    return native_campaign.publish_session(root,args)


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    for name in('elf','assets','host','data-root','work'):p.add_argument('--'+name,type=Path,required=True)
    mode=p.add_mutually_exclusive_group();mode.add_argument('--human-playtest',action='store_true');mode.add_argument('--passive-chain',action='store_true');mode.add_argument('--initialization-only',action='store_true')
    p.add_argument('--resume',action='store_true');p.add_argument('--test-route',choices=('skip','tour','catalog'))
    p.add_argument('--source-results',action='store_true',help='Source-art match summary; receipt earnings remain provisional')
    p.add_argument('--source-tutorial-dialogue',action='store_true',help='Source paper for the Rollins introduction; requires source dialogue/scroll and Takeover UI')
    p.add_argument('--source-dialogue',action='store_true',help='Source paper, paired portraits, venue backgrounds and fonts')
    p.add_argument('--retail-hub-offers',action='store_true',help='Original executable venue exclusions for new ordinary hubs; migrate legacy cached hubs explicitly')
    p.add_argument('--source-dialogue-scroll',action='store_true',help='Original five-line scroll window and final-window Continue gate; requires source dialogue')
    p.add_argument('--takeover-ui',action='store_true');p.add_argument('--return-to-hub',action='store_true');p.add_argument('--native-profile-index',type=int,choices=range(4),default=2)
    p.add_argument('--events',type=int,default=100);p.add_argument('--seconds-per-event',type=int,default=900)
    p.add_argument('--stop-after-next-start',action='store_true');p.add_argument('--stop-after-start',type=int)
    p.add_argument('--confirm-frontend',action='store_true');p.add_argument('--assist',action='store_true')
    p.add_argument('--no-record',action='store_true',help='Disable rolling audio/video and per-win bundles; retain typed campaign evidence and fixed screenshots')
    for name in('fresh-profile','cap-portrait-profile','narration-scenes','narration-voices'):p.add_argument('--'+name,type=Path)
    return p


if __name__=='__main__':print(json.dumps(run(parser().parse_args()),indent=2))
