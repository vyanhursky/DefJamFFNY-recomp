#!/usr/bin/env python3
"""Autonomous assisted native Map startup check; no result or win is supplied."""
from djtt_native_commands import commands_match
import json
from pathlib import Path
from types import SimpleNamespace
from campaign_slots import CampaignSlots
from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_native_human_hub import Controller as HumanController,recover_test_checkpoint
from djtt_native_full_hub_cycles import arguments,native_destination
from djtt_hub import decode_hub,choose_venue
from djtt_full_campaign_entry import configured_start
from djtt_native_hub_data import launch_epoch_request
from djtt_campaign_plan import plan_bytes,read_initial

POLICY='djtt-native-assisted-map-startup-1'


class Controller(HumanController):
    policy=POLICY
    deadline_seconds=180
    unattended_setup_input=True
    def configuration_context(self,config):
        config=super().configuration_context(config);config['unattended_setup_input']=True
        return config
    shot_schedule='95,105,110'
    @staticmethod
    def configure_arguments(args):
        args=HumanController.configure_arguments(args);args.confirm_frontend=True
        return args
    def advance(self,tail,elapsed):
        if self.phase=='combat':
            self.faults.check(tail.path);self.trace.poll(tail.path);self.child.advance(tail,elapsed)
            if self.child.error:raise ValueError(self.child.error)
            if self.child.events or self.child.results:raise ValueError('startup-only check unexpectedly produced a result')
            self.ready_after_initialization()
            if self.child.initial_seen:
                if not hasattr(self,'initialized_at'):self.initialized_at=elapsed
                if elapsed-self.initialized_at>=30:self.phase='done';return True
            if elapsed>self.deadline_seconds:raise ValueError('native assisted startup deadline expired')
            return False
        return super().advance(tail,elapsed)


def require(test,message):
    if not test:raise ValueError(message)


def audit(root,argument_file,*,policy=POLICY,actual_map_choice=False):
    POLICY=policy
    import djtt_campaign_prototype_native as native
    import djtt_campaign_frontend as frontend
    root=Path(root);saved=json.loads((root/'session.json').read_text());slot=json.loads((root/'source-slot.json').read_text());library=CampaignSlots(slot['library']);before=library.load('djtt',slot['slot']);args=arguments(SimpleNamespace(arguments=argument_file),root);args.assist=True;services=native.services_for(args);hub=decode_hub(before['checkpoint'],services);folder=root/'epochs/0001';venue=native_destination(hub,services)
    if actual_map_choice:
        from djtt_native_hub_data import source_phone_capsule
        from djtt_native_phone_span import replay_span
        from djtt_native_crib import NativeCribSetup
        admission=json.loads((folder/'map-admission.json').read_text());source=json.loads((folder/'source.json').read_text());venue=next((v for v in source['native_venues']if v==admission['venue']),None)
        require(venue is not None,'assisted actual Map choice is outside its cached projection')
        cap,expected_source=source_phone_capsule(hub,services,2,source['native_venues'],source['phone_asset']);require((folder/'hub.json').read_bytes()==hub.encode()and(folder/'capsule.txt').read_bytes()==cap and source==expected_source and(root/'capsule.txt').read_bytes()==cap,'assisted actual Map source differs')
        actual=json.loads((folder/'native-selection.json').read_text());sync=dict(schema='djtt-native-live-phone-sync-1',checkpoint_sha256=digest(hub.encode()),synced=True,acks=[],stales=[],retained=[],actual_read_flags=0,offer_refreshes=0,new_fights=0,new_credits=0)
        require(admission==dict(venue=venue,selection=actual,hub_sha256=digest(hub.encode()),read_sync=sync)and not list((root/'visits/0001').iterdir()),'assisted actual Map admission differs')
        observed,read_proof=replay_span(hub,services,source,saved['log'],0,actual['log_end']-len(actual['text'].encode('ascii'))-1);require(observed.encode()==hub.encode()and read_proof['new_flags']==0,'assisted actual Map has unqualified read changes')
        require(saved['identity']['input_schedule']['stages']==NativeCribSetup(before['record']['fighter'],fast=True).stages()[:2],'assisted manual-entry test added a scheduled Map selection')
        require(json.loads((root/'configuration.json').read_text())['menu_policy']==POLICY,'assisted actual Map configuration differs')
    require(saved['schema']==POLICY and saved['phase']=='done'and saved['save_ok']and not saved['controller_error']and not saved['runtime_faults']and saved['source_slot_unchanged']and saved['stock_unchanged'],'assisted native startup did not close restored')
    require(before['commit']==slot['commit']and saved['events']==saved['results']==saved['returns']==[]and len(saved['initializations'])==len(saved['releases'])==1,'assisted startup has an undeclared result/frontier')
    require(not list((root/'session').glob('*-result.bin'))and not list((root/'session').glob('*-summary.bin'))and not(root/'publication.json').exists(),'assisted startup has a result or publication')
    selected,choice=choose_venue(hub,venue['source_id'],services);recovered,proof=recover_test_checkpoint(selected,services)
    require((folder/'selected.json').read_bytes()==encode(selected)and(folder/'selection.json').read_bytes()==json_bytes(choice)and(folder/'health-fork.json').read_bytes()==json_bytes(proof),'assisted startup source choice or health fork differs')
    cp=configured_start(services,recovered,args);cp,prefix=services.initial_frontend(cp);require(len(saved['actions'])==1,'assisted startup prelude count differs');action=saved['actions'][0];done,receipt=frontend.replay(root,cp,prefix,services,saved['log'],action);cp,selection=native.after_scene(services,done,receipt,1,False,args.scene_only_events);require(cp is not None and'frontend_action'not in selection,'assisted startup prelude did not release the intended fight')
    plan=services.plan(cp,1);packed=plan_bytes(plan);require((root/'session/plan-0001.txt').read_bytes()==packed and(root/'provisional/0001-before.json').read_bytes()==encode(cp),'assisted startup typed plan differs')
    initialization=read_initial((root/'session/match-0001-initial.bin').read_bytes(),plan);require(saved['initializations']=={'1':initialization},'assisted startup physical CAP/opponent/venue differs')
    request=launch_epoch_request(digest(hub.encode()),venue['source_id'],1,plan['checkpoint_sha256'],digest(packed));require((folder/'launch.txt').read_bytes()==request,'assisted startup launch request differs')
    tags=[];commands=[]
    with Path(saved['log']).open()as f:
        for line in f:
            if line.startswith('[DJTT-NATIVE-HUB-REFUSE]'):raise ValueError('assisted native startup refused its source')
            if line.startswith(('[DJTT-NATIVE-HUB] SELECT ','[DJTT-NATIVE-HUB] EPOCH ','[DJTT-NATIVE-HUB] LAUNCH ','[DJTT-NATIVE-HUB] RETURN ')):tags.append(line.rstrip())
            if line.startswith('[FE-INJECT-DIRECT] '):commands.append(line.rstrip()[19:])
    expected=[f'[DJTT-NATIVE-HUB] SELECT source={venue["source_id"]} pin={venue["fe_id"]} token={digest(hub.encode())}',f'[DJTT-NATIVE-HUB] EPOCH version=2 serial=1 request={digest(request)}',f'[DJTT-NATIVE-HUB] LAUNCH source={venue["source_id"]} serial=1 event={plan["sequence"]} checkpoint={plan["checkpoint_sha256"]} plan={digest(packed)}; no Battle-menu pad route']
    wanted_commands=['Game.StartBattleMode()','Game.ResetMatchData()','Game.SetMatchRules(0)','MemCard.SetBMCurrentUserIndex(0,2)','Game.StartGame()',f'Game.ChooseVenue({plan["venue"]})','Game.SetMatchType(0)','Controller.ControllerSetup(0,0,99,0)',f'Controller.ControllerSetup(1,-1,{plan["opponent"]},1)']
    config=json.loads((root/'configuration.json').read_text())
    if 'native_controller_return'in config:
        from djtt_native_commands import CONTROLLER_RETURN_POLICY,CONTROLLER_RETURN
        require(config['native_controller_return']==CONTROLLER_RETURN_POLICY,'startup declares an unknown controller-return policy')
        require(saved['identity']['environment'].get('RECOMP_DJTT_NATIVE_CONTROLLER_RETURN')=='1','startup controller-return environment differs')
        wanted_commands+=list(CONTROLLER_RETURN)
        from djtt_native_appearance_audit import controller_ids
        def snapshot(stage,kind):return(root/f'native-appearance-0001-{stage}-{kind}.bin').read_bytes()
        controller_ids(snapshot('before-controller-ids','setup'),snapshot('controller-ids','setup'),snapshot('before-controller-ids','profile'),snapshot('controller-ids','profile'),slot['fighter'])
    else:
        require(saved['identity']['environment'].get('RECOMP_DJTT_NATIVE_CONTROLLER_RETURN')in(None,'0','off'),'startup has undeclared controller-return commands')
    require(tags==expected and commands_match(commands,wanted_commands,require_bootstrap=config.get('native_input_policy')=='native-typed-port-snapshot-and-rebind-1'),'assisted startup native launch boundary differs')
    env=saved['identity']['environment'];require(all(env.get(k)==v for k,v in native.assistance_environment(True).items()),'assisted startup flags differ')
    inputs=''.join(p['key']+':180\n'for p in sorted(saved['pulses'],key=lambda p:p['elapsed']))
    if env.get('RECOMP_INPUT_NO_PADS')is None:
        expected_input=native.native_input_environment(True,menu_guard=True)
        if json.loads((root/'configuration.json').read_text()).get('unattended_setup_input')is True:expected_input['RECOMP_INPUT_IGNORE_FOCUS']='1'
        require(all(env.get(k)==v for k,v in expected_input.items()),'human input startup environment differs')
        ready=json.loads((root/'ready.json').read_text());require(ready['initialization']==initialization and ready['serial']==1,'human input startup pause differs')
        if ((root/'pause-proof.json').exists()or ready.get('status','').startswith('Combat verified; pause requested.'))and not any(p['key']=='start'for p in saved['pulses']):inputs+='start:180\n'
    require((root/'live-pad.txt').read_text()==inputs,'assisted startup supplied undeclared combat input')
    return dict(schema=POLICY,physical_initialization=initialization,explicit_health_fork=proof,native_map_launches=1,actual_results=0,actual_wins=0,new_credits=0,native_saves_restored=True,source_slot_unchanged=True,scope='Startup-only assisted fixture. Automated prelude confirmations, no human keyboard/controller or winning outcome qualification.')


from djtt_native_choice_cycles import QAController


class ChoiceController(QAController,Controller):
    policy='djtt-native-assisted-actual-map-startup-1'
    manual_map_selection=True
    target=16
    shot_schedule='@getscreeninfo(story/crib,10,@getscreeninfo(battle/chsvenue,7,9,95,105,110'
    def map_advance(self,tail,elapsed):
        # QA adapter only: the actual human route contains no such input.
        if any('getscreeninfo(story/crib'in c for c in tail.calls)and not any('getscreeninfo(battle/chsvenue'in c for c in tail.calls):
            if not hasattr(self,'qa_crib_at'):self.qa_crib_at=elapsed
            self.pulse('qa-open-initial-map','a',self.qa_crib_at+15,elapsed)
        return super().map_advance(tail,elapsed)


def choice_audit(root,argument_file):return audit(root,argument_file,policy=ChoiceController.policy,actual_map_choice=True)


if __name__=='__main__':
    from djtt_native_full_hub_cycles import parser,run
    p=parser();p.description=__doc__;p.add_argument('--actual-map-choice',action='store_true');opts=p.parse_args()
    if not opts.run or opts.commit_copy:raise SystemExit('startup-only probe requires --run and refuses --commit-copy')
    kind=ChoiceController if opts.actual_map_choice else Controller
    print(json.dumps(run(opts,controller_type=kind,policy=kind.policy,human=True,assisted=True,auditor=choice_audit if opts.actual_map_choice else audit,isolated_workdir=True),indent=2))
