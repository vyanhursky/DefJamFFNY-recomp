#!/usr/bin/env python3
"""Opt-in native campaign selector and DJTT hub explorer.

Default operation prepares a view only. --run displays real native menus;
--qa-route supplies menu navigation only and never starts a fight. The default
DJFFNY launcher/story implementation is unchanged. This initial entry exports
its selected route; orchestration of a selected fight is a separate consumer.
"""
import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
from types import SimpleNamespace
from campaign_slots import CampaignSlots,fighter,data,sha
from campaign_frontend import CampaignFrontend
from campaign_menu_runtime import MenuRuntime,replay,result_record
from djtt_campaign_full import FullCampaignServices
from djtt_campaign_prototype_native import native_input_environment
from djtt_story_campaign_native import native_processes
from djtt_story_campaign_continuous import GuardedPoll,RuntimeFaultGate,publish
from djtt_story_campaign import write_once,json_bytes
from djtt_animation import private_output
from djtt_story_checkpoint import encode


def characters(data_root):
    from importlib.util import spec_from_file_location,module_from_spec
    spec=spec_from_file_location('campaign_save_meta',Path(__file__).with_name('save-import.py'));module=module_from_spec(spec);spec.loader.exec_module(module)
    result=[];root=data_root/'save/UserData/45410049'
    for p in sorted(root.glob('*/SaveMeta.xbx')):
        name=module.parse_save_meta(p.read_bytes())
        if not name or name=='Options' or len(p.parent.name)!=12:continue
        # Enumeration is provisional until each index/name pair has its own
        # native startup observation. Existing retained index2 is qualified.
        result.append(fighter(name,p.parent.name,len(result)))
    if len(result)>4:raise ValueError('native character list exceeds four profiles')
    return result


def run(args,*,result_out=None):
    if args.run and native_processes():raise RuntimeError('another native game is running')
    native_crib_requested=bool(getattr(args,'native_crib',False))
    from djtt_native_crib import requested_aspect
    aspect=requested_aspect(args)
    fast=getattr(args,'fast_crib',False)
    if type(fast)is not bool or fast and not native_crib_requested:raise ValueError('fast Crib requires native Crib mode')
    native_crib=native_crib_requested and bool(getattr(args,'resume_slot',None))
    if getattr(args,'source_map_markers',False)and not getattr(args,'source_map_navigation',False):raise ValueError('source Map markers require source-map-navigation')
    root=private_output(args.work);root.mkdir(parents=True,exist_ok=False)
    library=CampaignSlots(args.library);who=characters(args.data_root)
    if native_crib:native_crib=json.loads(library.load('djtt',args.resume_slot)['checkpoint']).get('hub')is not None
    defaults=dict(full_campaign=True,full_story_art=False,narration_assets=None,narration_scenes=None,narration_voices=None,story_portraits=None,cap_portrait_profile=None)
    services=FullCampaignServices(SimpleNamespace(**vars(args),**defaults))
    if getattr(args,'source_map_navigation',False)and not(getattr(args,'source_map',False)or native_crib_requested):raise ValueError('source Map navigation requires the graphical Map')
    presentation=None
    if getattr(args,'source_map',False)or native_crib_requested:
        from djtt_map_presentation import HubPresentation
        presentation=HubPresentation(args.assets,elf=args.elf,native_crib=native_crib,source_typeface=True,map_navigation=getattr(args,'source_map_navigation',False),map_markers=getattr(args,'source_map_markers',False))
    elif getattr(args,'source_phone',False):
        from djtt_phone_presentation import PhonePresentation
        presentation=PhonePresentation(args.assets,source_typeface=True,elf=args.elf)
    front=CampaignFrontend(library,who,services,start_slot=getattr(args,'resume_slot',None),presentation=presentation,defer_native_crib=native_crib_requested and not native_crib);runtime=MenuRuntime(root/'menu',front,start_slot=getattr(args,'resume_slot',None),guard_handoff=native_crib_requested)
    setup=None
    if native_crib:
        if front.hub is None:raise ValueError('native Crib prototype requires a saved ordinary hub')
        from djtt_native_crib import NativeCribSetup,guard_card
        setup=NativeCribSetup(front.character,fast=fast,aspect=aspect)
    card=root/'card.txt';live=root/'live-pad.txt';acks=root/'scene-acks';acks.mkdir();inputs=root/'ui-input';inputs.mkdir();publish(live,b'');runtime.show(card)
    if not args.run:return dict(prepared=True,view=front.view(),native_launches=0)
    if setup is not None:publish(card,guard_card())
    import harness
    harness.pipeline_state.verify_build(Path(harness.REPO),harness.RELEASE_PRESET,python=harness.pipeline_state.RECORDED)
    class Controller(GuardedPoll):
        def __init__(self):super().__init__();self.faults=RuntimeFaultGate();self.done=None
        def advance(self,tail,elapsed):
            self.faults.check(tail.path)
            if setup is not None and not setup.ready:
                if setup.poll(tail,elapsed):runtime.show(card)
                return False
            if self.done is not None:return elapsed-self.done>=3
            result=runtime.poll(tail.path,card,acks,elapsed)
            if result is not None:self.done=elapsed;return False
            if args.qa_route:
                waiting=args.capture_phase==front.phase and not(root/'menu-window.bmp').exists()
                if not waiting:runtime.qa(elapsed,live,inputs,args.qa_route,venue=getattr(args,'qa_venue',None))
            return False
    controller=Controller();os.environ['DEFJAM_DATA']=str(args.data_root)
    env=dict(RECOMP_TEST_OBSERVATIONS='1',RECOMP_DJTT_STORY_PREVIEW=str(card),RECOMP_DJTT_SCENE_ACK_DIR=str(acks),RECOMP_PAD_LIVE=str(live),
        RECOMP_PAD_SCRIPT='',RECOMP_PAD_SCRIPT_FORMAT='milliseconds',RECOMP_RECORD='0',RECOMP_UNLOCK_ALL='0',RECOMP_TEST_RNG_SEED='1',
        RECOMP_WINDOW_SHOT=str(root/'menu-window.bmp'),RECOMP_WINDOW_SHOT_FRAME='4200'if setup is not None and args.capture_phase else'1800'if args.capture_phase else'160')
    if setup is not None:
        env.pop('RECOMP_PAD_SCRIPT');env['RECOMP_PAD_SCRIPT_FORMAT']='seconds';env['RECOMP_ASPECT']=setup.aspect
    if getattr(args,'takeover_ui',False):env['RECOMP_DJTT_UI_STYLE']='takeover'
    env.update(native_input_environment(not args.qa_route,menu_guard=setup is not None))
    if setup is not None:
        env.pop('RECOMP_PAD_SCRIPT_VIRTUAL',None);env.pop('RECOMP_PAD_SCRIPT_KEYS',None)
    if args.qa_route:env['RECOMP_DJTT_UI_INPUT_DIR']=str(inputs)
    native=harness.run_game('campaign-entry',stages=setup.stages()if setup is not None else(),story=setup is not None,secs=args.seconds,scripted=setup is not None,controller=controller,env=env,inherit_recomp=False)
    faults=harness.run_faults(native);result=front.result;proof=None;replay_error=None
    if native.save_ok and not faults and controller.error is None and result is not None:
        try:
            repeated,proof=replay(root/'menu',services,native.log,acks)
            if result_record(repeated)!=result_record(result):raise ValueError('cold menu replay differs')
        except (ValueError,AssertionError)as error:
            proof=None;replay_error=type(error).__name__+': '+str(error)
    report=dict(schema='defjam-native-campaign-entry-1',save_ok=native.save_ok,runtime_faults=faults,verification_error=controller.error or replay_error,
        result=result_record(result),audit=proof,log=native.log,native_fights=0,native_launches=1,qa_route=args.qa_route,default_djffny_entry_changed=False)
    if setup is not None:report['native_crib']=setup.proof
    write_once(root/'session.json',json_bytes(report))
    if(root/'menu-window.bmp').exists():harness.bmp_to_png(root/'menu-window.bmp')
    if not proof:raise ValueError('campaign menu did not close at a restored replayed boundary')
    if result['kind']=='save-djtt-hub':
        current=library.load('djtt',result['slot']);payload=result['hub'].encode()
        if current['commit']!=front.slot_commit:raise ValueError('campaign slot changed before menu save')
        if payload!=current['checkpoint']:
            value=library.commit('djtt',result['slot'],payload,result['character'],operation=sha((root/'menu/result.json').read_bytes()+(root/'menu/bootstrap.json').read_bytes()),
                evidence=sha(data(dict(report=sha((root/'session.json').read_bytes()),audit=proof))),expected=front.slot_commit)
            write_once(root/'slot-save-receipt.json',json_bytes(dict(commit=value['commit'],revision=value['record']['revision'],native_saves_restored=True,new_fight_credit=0)))
    if result['kind']=='start-djtt-fight':
        menu_evidence=sha(data(dict(report=sha((root/'session.json').read_bytes()),audit=proof)))
        selected_cp=replace(result['checkpoint'],sources={**result['checkpoint'].sources,'native_campaign_menu':menu_evidence})
        payload=encode(selected_cp);write_once(root/'selected-fight.json',payload)
        write_once(root/'selected-binding.json',json_bytes(dict(source_checkpoint_sha256=sha(encode(result['checkpoint'])),selected_checkpoint_sha256=sha(payload),native_menu_evidence=menu_evidence,new_fight_results=0)))
        selected=library.commit('djtt',result['slot'],payload,result['character'],
            operation=sha((root/'menu/result.json').read_bytes()+(root/'menu/bootstrap.json').read_bytes()),
            evidence=sha(data(dict(report=sha((root/'session.json').read_bytes()),audit=proof))),expected=front.slot_commit)
        write_once(root/'slot-save-receipt.json',json_bytes(dict(commit=selected['commit'],revision=selected['record']['revision'],native_saves_restored=True,new_fight_credit=0)))
    if result_out is not None:result_out.append(result)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in('elf','assets','host','data-root','library','work'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--crib-aspect',choices=('4:3','16:9'),default='4:3',help='Prototype native Crib backdrop aspect; default4:3 remains unchanged')
    parser.add_argument('--fast-crib',action='store_true',help='Opt-in shorter native Crib menu waits; retains profile/settlement guards')
    parser.add_argument('--native-crib',action='store_true',help='Prototype: borrow the bound native3D Crib; selected slots export an isolated hub reload')
    parser.add_argument('--source-map',action='store_true',help='Opt-in source graphical fight Map plus source phone')
    parser.add_argument('--retail-hub-offers',action='store_true',help='Original executable venue exclusions for new ordinary hubs; migrate legacy cached hubs explicitly')
    parser.add_argument('--source-map-markers',action='store_true',help='Source selected venue paper logos and compact controls; requires source Map navigation')
    parser.add_argument('--source-map-navigation',action='store_true',help='Source visibility/directional priorities with read-only shop destinations; requires graphical Map')
    parser.add_argument('--source-phone',action='store_true',help='Opt-in source phone shell with the existing campaign menu transactions')
    parser.add_argument('--takeover-ui',action='store_true');parser.add_argument('--run',action='store_true');parser.add_argument('--seconds',type=int,default=300)
    parser.add_argument('--qa-venue',type=int,choices=range(29));parser.add_argument('--resume-slot');parser.add_argument('--qa-route',choices=('legacy','hub-tour','hub-fight','new-hub','opening-fight','map-fight','source-map-tour','completed-exit'));parser.add_argument('--capture-phase',choices=('campaigns','slots','crib','messages','message','map','complete'))
    args=parser.parse_args()
    if args.qa_route and not args.run:parser.error('QA navigation requires --run')
    if args.capture_phase and not args.qa_route:parser.error('phase capture is QA-only')
    print(json.dumps(run(args),indent=2))
