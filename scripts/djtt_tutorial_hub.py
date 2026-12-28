"""Fresh Rollins UI to a source-checked Crib, before any ordinary fight.

Reuses the existing constructor, exit journal and actual UI replay. The old
first-offer research calculation is retained only to reproduce its exit-message
view; its chosen battle is never released. Hub RNG starts from the closed
noncombat tutorial boundary. No learned flag, fight, win or earnings is invented.
"""
from pathlib import Path
from dataclasses import replace
import json,os
from djtt_tutorial_campaign import TutorialServices,read_seed,seed_bytes
from djtt_tutorial import TutorialStore,require
from djtt_tutorial_native import TutorialRuntime,prepare_session
from djtt_full_campaign_entry import options,audit_entry,POLICY as ENTRY_POLICY
from djtt_campaign_prototype_native import prototype_start,native_input_environment
from djtt_campaign_full import FullCampaignServices,start
from djtt_campaign_limb import start as limbs
from djtt_story_checkpoint import Checkpoint,encode
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_campaign_continuous import publish
from djtt_story_campaign_native import native_processes
from djtt_animation import private_output
from djtt_hub import snapshot

POLICY='djtt-fresh-tutorial-to-crib-1'


def opening_hub(services,seed,closed,proof,receipt):
    require(seed['qualification']=='native-pending'and proof['qualification']=='native-pending','tutorial hub cannot import reference completion')
    require(proof['seed_sha256']==digest(seed_bytes(seed))and proof['receipt_sha256']==digest(json_bytes(receipt))and
        proof['closed_sha256']=={k:digest(v)for k,v in closed.items()},'tutorial hub boundary differs')
    s,p,u,f=(closed[k]for k in('state','profile','unlocks','frontend'));rng=proof['rng']
    require(int.from_bytes(s[:4],'little',signed=True)==0,'tutorial hub parent is not SE0000')
    sources={**seed['sources'],'profile':digest(p),'tutorial_seed':proof['seed_sha256'],'tutorial_exit_receipt':proof['receipt_sha256'],
        'tutorial_exit_proof':digest(json_bytes(proof)),'tutorial_noncombat_hub':digest(POLICY.encode('ascii'))}
    cp=Checkpoint(0,'complete',s,p[:8192],u,f,tuple(rng['words']),rng['front'],rng['rear'],rng['draws'],sources,(proof['receipt_sha256'],))
    cp=start(limbs(cp,True));cp.validate();return snapshot(cp,services,**(dict(retail_venues=True)if getattr(getattr(services,'args',None),'retail_hub_offers',False)else {}))


def audit(root,args):
    root=Path(root);report=json.loads((root/'session.json').read_text());configuration=json.loads((root/'configuration.json').read_text())
    require(report.get('save_ok')is True and not report.get('runtime_faults')and not report.get('verification_error')and report.get('policy')==POLICY,'tutorial-to-hub session is not restored and fault-free')
    tutorial=TutorialServices(args.elf,args.assets,args.host);seed=read_seed((root/'seed.json').read_bytes());tutorial.validate(seed)
    bootstrap=json.loads((root/'tutorial-journal/bootstrap.json').read_text());store=TutorialStore(root/'tutorial-journal',bootstrap,resume=True)
    receipt,closed,proof=tutorial.close_journal(seed,store)
    cp,_=tutorial.first_offer(seed,closed,proof,receipt,venue=6);cp=prototype_start(cp)
    checks=audit_entry(root,args,report,configuration,cp)
    require(not list((root/'session').glob('match-*')),'tutorial hub contains a battle startup or result')
    hub=opening_hub(FullCampaignServices(args),seed,closed,proof,receipt)
    require((root/'hub.json').read_bytes()==hub.encode(),'tutorial opening hub replay differs')
    return hub,{**checks,'policy':POLICY,'ordinary_fight_released':False,'hub_sha256':digest(hub.encode())}


def run(args):
    args=options(args);require(not native_processes(),'another native game is running')
    root=private_output(args.work);root.mkdir(parents=True,exist_ok=False)
    tutorial=TutorialServices(args.elf,args.assets,args.host);seed,bootstrap=prepare_session(args,tutorial,root);store=TutorialStore(root/'tutorial-journal',bootstrap)
    (root/'ui-input').mkdir();(root/'scene-acks').mkdir()
    from djtt_tutorial_paper import TutorialPaperRuntime
    Runtime=TutorialPaperRuntime if getattr(args,'source_tutorial_dialogue',False)else TutorialRuntime
    class Entry(Runtime):
        def __init__(self):super().__init__(tutorial,seed,store,root,route=args.test_route,pictures=True)
        def acknowledgement_directory(self):return root/'scene-acks'
        def begin_exit(self):
            super().begin_exit();self.handoff_views=self.handoff_views[:1]
        def on_handoff_complete(self,tail,elapsed):
            write_once(root/'entry-first-before.json',encode(self.cp))
            write_once(root/'tutorial-entry-receipt.json',json_bytes(dict(schema=ENTRY_POLICY,exit_journal_tip=store.parent,
                confirmed_message=self.message_view['token'],first_checkpoint_sha256=digest(encode(self.cp)),prefix_log_end=self.prefix_end,new_fights=0,new_wins=0,new_earnings=0)))
            publish(self.card_path,b'');self.finished=elapsed
        def advance(self,tail,elapsed):
            done=super().advance(tail,elapsed)
            for pattern in(('*.press','*.key')if hasattr(self,'paper')else('*.press',)):
                for path in(root/'input').glob(pattern):write_once(root/'ui-input'/path.name,path.read_bytes())
            return done
    import harness
    harness.pipeline_state.verify_build(Path(harness.REPO),harness.RELEASE_PRESET,python=harness.pipeline_state.RECORDED)
    controller=Entry();os.environ['DEFJAM_DATA']=str(args.data_root)
    env=dict(RECOMP_TEST_OBSERVATIONS='1',RECOMP_DJTT_FULL_TUTORIAL='1',RECOMP_DJTT_STORY_PREVIEW=str(root/'card.txt'),
        RECOMP_DJTT_SCENE_ACK_DIR=str(root/'scene-acks'),RECOMP_DJTT_UI_INPUT_DIR=str(root/'ui-input'),RECOMP_PAD_LIVE=str(root/'live-pad.txt'),
        RECOMP_PAD_SCRIPT='',RECOMP_PAD_SCRIPT_FORMAT='milliseconds',RECOMP_RECORD='0',RECOMP_UNLOCK_ALL='0',
        RECOMP_WINDOW_SHOT=str(root/'tutorial-window.bmp'),RECOMP_WINDOW_SHOT_FRAME='120')
    env.update(native_input_environment(args.human_playtest))
    if getattr(args,'takeover_ui',False):env['RECOMP_DJTT_UI_STYLE']='takeover'
    native=harness.run_game('djtt-tutorial-to-hub',secs=600,scripted=False,controller=controller,env=env,inherit_recomp=False)
    configuration=dict(tutorial_entry_policy=ENTRY_POLICY,tutorial_prefix_end=controller.prefix_end,tutorial_input_tokens=sorted(p.stem for p in(root/'input').glob('*.press')))
    if hasattr(controller,'paper'):configuration.update(tutorial_paper=controller.paper.configuration,tutorial_navigation_files=sorted(p.name for p in(root/'input').glob('*.key')))
    write_once(root/'configuration.json',json_bytes(configuration))
    report=dict(policy=POLICY,log=native.log,identity=native.identity,save_ok=native.save_ok,runtime_faults=harness.run_faults(native),verification_error=controller.error,
        tutorial_complete=controller.finished is not None,new_fights=0,new_wins=0,new_earnings=0)
    write_once(root/'session.json',json_bytes(report))
    require(report['save_ok']and not report['runtime_faults']and not report['verification_error']and controller.message_done,'tutorial did not reach a restored confirmed exit')
    receipt,closed,proof=tutorial.close_journal(seed,store);hub=opening_hub(FullCampaignServices(args),seed,closed,proof,receipt)
    write_once(root/'hub.json',hub.encode());hub,checks=audit(root,args);write_once(root/'hub-receipt.json',json_bytes(checks))
    if(root/'tutorial-window.bmp').exists():harness.bmp_to_png(root/'tutorial-window.bmp')
    return dict(**report,audit=checks,hub_sha256=digest(hub.encode()))
