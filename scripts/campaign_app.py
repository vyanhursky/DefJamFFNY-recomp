#!/usr/bin/env python3
"""Opt-in campaign application: separate saves, native hub menus and fights.

The reference route closes each hub/fight process before reopening the next
screen. --continuous-native-session instead resumes a bound DJTT hub inside
one native Crib/Map/fight lifetime until actual Save/Quit. Both preserve the
stock launcher and DJFFNY Story. Human combat is never automated; separate
passive QA may navigate menus and observe real losses without supplying outcomes.
"""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
from types import SimpleNamespace
import subprocess
from campaign_slots import CampaignSlots,sha,data,identifier
from campaign_entry_native import run as menu_run
from djtt_campaign_session import publish_closed
from djtt_story_campaign import read_checkpoint,json_bytes,write_once
from djtt_story_checkpoint import encode
from djtt_animation import private_output
from djtt_hub import snapshot,decode_hub
from djtt_story_campaign_native import native_processes
import djtt_campaign_prototype_native as campaign


def hub_save(library,slot,args,*,expected,session):
    """Materialize exactly one hub snapshot after a verified ordinary boundary."""
    current=library.load('djtt',slot)
    cpfile=Path(session)/'continuation.json';cp=read_checkpoint(cpfile)
    if json.loads(current['checkpoint']).get('hub')is not None:
        hub=decode_hub(current['checkpoint'],campaign.services_for(args))
        if encode(hub.parent)!=encode(cp):raise ValueError('saved hub belongs to a different session')
        return current
    if current['commit']!=expected:raise ValueError('campaign changed before hub materialization')
    if encode(cp)!=current['checkpoint']:raise ValueError('hub parent differs from verified continuation')
    report=json.loads((Path(session)/'session.json').read_text());stop=report.get('stop_reason')
    if cp.sources.get('full_campaign_authored_finale'):return current
    if not isinstance(stop,dict)or not stop.get('hub_ready'):raise ValueError('campaign stopped outside an ordinary verified hub boundary')
    hub=snapshot(cp,campaign.services_for(args),**(dict(retail_venues=True)if getattr(args,'retail_hub_offers',False)else {}));payload=hub.encode()
    if sha(payload)!=stop['snapshot_sha256']:raise ValueError('returned hub differs from source-checked boundary')
    return library.commit('djtt',slot,payload,current['record']['fighter'],
        operation=sha(data(dict(kind='materialize-hub',parent=current['commit'],snapshot=sha(payload)))),
        evidence=sha(data(dict(parent_evidence=current['record']['evidence'],session=sha((Path(session)/'session.json').read_bytes())))),expected=expected)


def inherit_hub_policy(args,raw):
    from djtt_hub import RETAIL_SCHEMA
    from djtt_native_shop_wallet import HUB_SCHEMA
    from djtt_hub_venue_policy import SOURCE_MARKER,POLICY_HASH
    hub=raw.get('hub');checkpoint=raw.get('checkpoint',{})
    if hub is not None:
        schema=hub.get('base_schema')if hub['schema']==HUB_SCHEMA else hub['schema']
        if schema==RETAIL_SCHEMA:args.retail_hub_offers=True
    else:
        value=checkpoint.get('sources',{}).get(SOURCE_MARKER)
        if value is not None:
            if value!=POLICY_HASH:raise ValueError('unsupported saved campaign hub policy')
            args.retail_hub_offers=True


def presentation_arguments(args):
    values=[]
    for name in('source_results','source_dialogue','source_dialogue_scroll'):
        if getattr(args,name,False):values+=['--'+name.replace('_','-')]
    for key in('narration_assets','narration_scenes','narration_voices','cap_portrait_profile'):
        value=getattr(args,key,None)
        if value is not None:values+=['--'+key.replace('_','-'),str(value)]
    return values


def fresh_args(args,work,index):
    from djtt_full_campaign_entry import parser
    values=[]
    for key in('elf','assets','host','data_root'):values+=['--'+key.replace('_','-'),str(getattr(args,key))]
    values+=['--work',str(work),'--takeover-ui','--return-to-hub','--native-profile-index',str(index),'--seconds-per-event',str(args.seconds_per_event)]
    if getattr(args,'retail_hub_offers',False):values+=['--retail-hub-offers']
    values+=presentation_arguments(args)
    if getattr(args,'source_tutorial_dialogue',False):values+=['--source-tutorial-dialogue']
    if args.passive_chain:values+=['--passive-chain','--confirm-frontend','--test-route','skip']
    else:values+=['--human-playtest']
    if args.no_record:values+=['--no-record']
    return parser().parse_args(values)


def fight_args(args,work,checkpoint,index):
    values=[]
    for key in('elf','assets','host','data_root'):values+=['--'+key.replace('_','-'),str(getattr(args,key))]
    values+=['--work',str(work),'--checkpoint',str(checkpoint),'--full-campaign','--full-prefights','--full-live-menus','--full-story-art','--takeover-ui','--return-to-hub',
        '--native-profile-index',str(index),'--events','100','--seconds-per-event',str(args.seconds_per_event)]
    if getattr(args,'retail_hub_offers',False):values+=['--retail-hub-offers']
    values+=presentation_arguments(args)
    if args.passive_chain:values+=['--passive-chain','--confirm-frontend']
    else:values+=['--human-playtest']

    if args.no_record:values+=['--no-record']
    if args.assist:values+=['--assist']
    return campaign.argument_parser().parse_args(values)


def original_game(args,root):
    """Normal native entry with no DJTT hooks; native saves keep normal ownership."""
    if native_processes():raise RuntimeError('another native game is running')
    import harness
    harness.pipeline_state.verify_build(Path(harness.REPO),harness.RELEASE_PRESET,python=harness.pipeline_state.RECORDED)
    env={k:v for k,v in os.environ.items()if not k.upper().startswith('RECOMP_')};env['DEFJAM_DATA']=str(args.data_root)
    write_once(root/'legacy-route.json',json_bytes(dict(route='original native game entry',djtt_hooks=False,save_owner='DJFFNY native game',return_to_stock_title=True)))
    # No scripted inputs, unlock overrides or disposable save guard on the
    # normal original-game route. Its player's ordinary saves must persist.
    return subprocess.run([harness.exe_path(harness.RELEASE_PRESET)],cwd=harness.REPO,env=env).returncode


def arguments_record(args):
    return {k:dict(path=str(v))if isinstance(v,Path)else v for k,v in vars(args).items()}


def recover(library,step):
    """Finish only a closed, independently replayable publication; no launch."""
    step=private_output(Path(step));record=json.loads((step/'pending-publication.json').read_text())
    if record['schema']!='defjam-campaign-pending-publication-1' or Path(record['library']).resolve()!=library.root:raise ValueError('publication library differs')
    args=SimpleNamespace(**{k:Path(v['path'])if isinstance(v,dict)and set(v)=={'path'}else v for k,v in record['args'].items()})
    if record['fresh']:
        from djtt_full_campaign_entry import options
        args=options(args)
    work=step/'fight'
    if args.work.resolve()!=work.resolve():raise ValueError('publication work differs')
    report=json.loads((work/'session.json').read_text())
    if record['fresh']:
        from djtt_tutorial_hub import audit
        hub,proof=audit(work,args)
        return library.commit('djtt',record['slot'],hub.encode(),record['character'],operation=sha((work/'hub-receipt.json').read_bytes()),
            evidence=sha(data(proof)),expected=None)
    if not report.get('campaign_committed'):raise ValueError('session is not closed and committed; unfinished fight remains uncredited')
    slot=record['slot'];rows=library.slots('djtt');current=next((r for r in rows if r['record']['slot']==slot),None)
    if current is None:raise ValueError('pending campaign slot disappeared')
    if json.loads(current['checkpoint']).get('hub')is not None:
        campaign.audit_session(work,args)
        return hub_save(library,slot,args,expected=current['commit'],session=work)
    saved=publish_closed(library,slot,work,args,expected=record['parent']if not record['fresh']else current['commit'])
    return hub_save(library,slot,args,expected=saved['slot']['commit'],session=work)


def pending(step,library,slot,character,args,*,fresh,parent=None):
    write_once(step/'pending-publication.json',json_bytes(dict(schema='defjam-campaign-pending-publication-1',library=str(library.root),slot=slot,
        character=character,args=arguments_record(args),fresh=fresh,parent=parent)))


def run(args):
    from campaign_native_required import requested
    requested(args)
    from campaign_native_winning import requested as requested_winning
    winning=requested_winning(args)
    from campaign_native_pending_hub import requested as requested_pending_hub
    pending_hub=requested_pending_hub(args)
    if args.assist and not args.human_playtest:raise ValueError('assistance requires human playtest mode')
    if getattr(args,'native_bound_profile',False)and not getattr(args,'continuous_native_session',False):raise ValueError('bound native profile policy requires continuous native entry')
    if getattr(args,'native_all_destinations',False)and not getattr(args,'continuous_native_session',False):raise ValueError('native destination projection requires continuous native entry')
    if getattr(args,'native_session_qa_fights',None)is not None and not getattr(args,'continuous_native_session',False):raise ValueError('native session QA requires continuous native entry')
    if args.qa_route=='map-fight'and args.qa_venue is None:raise ValueError('Map QA requires an explicit displayed venue ID')
    if args.qa_route and not args.passive_chain:raise ValueError('menu QA requires passive mode')
    if getattr(args,'recover_native_win',None):
        if args.recover_step or args.continuous_native_session:raise ValueError('winning recovery cannot launch/resume another session')
        from campaign_pending_win import recover as recover_win
        from djtt_native_pending_player import POLICY as PENDING_WIN
        observed=json.loads((args.recover_native_win/'session.json').read_text())
        if observed.get('schema')==PENDING_WIN:
            from campaign_pending_continuation import recover as recover_win
        root=private_output(args.work);root.mkdir(parents=True,exist_ok=True)
        return recover_win(args.recover_native_win,root,CampaignSlots(args.library),args.resume_slot)
    if args.recover_step:
        if (args.recover_step/'pending-hub-native-session-binding.json').is_file():
            from campaign_native_pending_hub import finalize
            saved=finalize(args.recover_step,CampaignSlots(args.library))
            return dict(recovered=True,commit=saved['commit'],new_native_launches=0,continuous_native_session=True)
        if (args.recover_step/'winning-native-session-binding.json').is_file():
            from campaign_native_winning import finalize
            saved=finalize(args.recover_step,CampaignSlots(args.library))
            return dict(recovered=True,commit=saved['commit'],new_native_launches=0,continuous_native_session=True)
        if (args.recover_step/'continued-native-session-binding.json').is_file():
            from campaign_native_continuation import finalize
            saved=finalize(args.recover_step,CampaignSlots(args.library))
            return dict(recovered=True,commit=saved['commit'],new_native_launches=0,continuous_native_session=True)
        if (args.recover_step/'pending-native-session-binding.json').is_file():
            from campaign_native_pending import finalize
            saved=finalize(args.recover_step,CampaignSlots(args.library))
            return dict(recovered=True,commit=saved['commit'],new_native_launches=0,continuous_native_session=True)
        if (args.recover_step/'native-session-binding.json').is_file():
            from campaign_native_session import finalize
            saved=finalize(args.recover_step,CampaignSlots(args.library))
            return dict(recovered=True,commit=saved['commit'],new_native_launches=0,continuous_native_session=True)
        saved=recover(CampaignSlots(args.library),args.recover_step)
        return dict(recovered=True,commit=saved['commit'],new_native_launches=0)
    if not(args.passive_chain or args.human_playtest):raise ValueError('select a human or passive session mode')
    from djtt_presentation_resources import activate
    profile=activate(args)
    from djtt_native_crib import requested_aspect
    requested_aspect(args)
    root=private_output(args.work);root.mkdir(parents=True,exist_ok=False);library=CampaignSlots(args.library)
    if profile is not None:write_once(root/'presentation-profile.json',json_bytes(profile))
    from campaign_pending import is_pending
    from campaign_pending_continuation import is_continued
    if getattr(args,'continuous_native_session',False):
        from campaign_native_session import run as native_session
        if args.resume_slot and is_pending(library.load('djtt',args.resume_slot)['checkpoint']):
            from campaign_native_pending import run as native_session
        if args.resume_slot and is_continued(library.load('djtt',args.resume_slot)['checkpoint']):
            from campaign_native_continuation import run as native_session
        if pending_hub:
            if not args.resume_slot or not is_pending(library.load('djtt',args.resume_slot)['checkpoint']):raise ValueError('natural pending first-hub requires its saved70 parent')
            from campaign_native_pending_hub import run as native_session
        if winning:
            if is_pending(library.load('djtt',args.resume_slot)['checkpoint'])or is_continued(library.load('djtt',args.resume_slot)['checkpoint']):raise ValueError('live winning save starts from an ordinary hub; pending entry is separate')
            from campaign_native_winning import run as native_session
        report=native_session(args,root,library)
        write_once(root/'session.json',json_bytes(report));return report
    if args.resume_slot and (is_pending(library.load('djtt',args.resume_slot)['checkpoint'])or is_continued(library.load('djtt',args.resume_slot)['checkpoint'])):
        raise ValueError('saved required fight needs --continuous-native-session; ordinary hub entry cannot resume it')
    events=[];resume=args.resume_slot;played=False
    for number in range(1,args.max_stages+1):
        step=root/f'{number:04d}';step.mkdir();result=[]
        route=args.qa_route
        if played and route in('hub-fight','opening-fight','map-fight'):route='hub-tour'
        menu=SimpleNamespace(**{k:getattr(args,k)for k in('elf','assets','host','data_root','library')},
            work=step/'menu',run=True,takeover_ui=True,source_phone=getattr(args,'source_phone',False),source_map=getattr(args,'source_map',False),native_crib=getattr(args,'native_crib',False),fast_crib=getattr(args,'fast_crib',False),crib_aspect=getattr(args,'crib_aspect','4:3'),source_map_navigation=getattr(args,'source_map_navigation',False),source_map_markers=getattr(args,'source_map_markers',False),retail_hub_offers=getattr(args,'retail_hub_offers',False),qa_venue=args.qa_venue,seconds=900,qa_route=route,capture_phase=None,resume_slot=resume)
        current=library.load('djtt',resume)if resume else None
        raw=json.loads(current['checkpoint'])if current else None
        if raw is not None:inherit_hub_policy(args,raw)
        menu.retail_hub_offers=getattr(args,'retail_hub_offers',False)
        if current and raw.get('hub')is None and not raw['checkpoint']['sources'].get('full_campaign_authored_finale'):
            result.append(dict(kind='resume-djtt-campaign',slot=resume,commit=current['commit'],character=current['record']['fighter']))
        else:menu_run(menu,result_out=result)
        chosen=result[0];kind=chosen['kind'];resume=None
        write_once(step/'route.json',json_bytes({k:v for k,v in chosen.items()if k not in('checkpoint','hub')}));events.append(dict(step=number,kind=kind))
        if kind=='exit':break
        if kind=='open-djtt-hub':
            resume=chosen['slot'];continue
        if kind=='save-djtt-hub':
            if chosen['destination']=='exit':break
            continue
        if kind=='legacy-native-story':
            if not args.passive_chain:events[-1]['exit_code']=original_game(args,step)
            break
        slot=chosen.get('slot');index=chosen['character']['native_profile_index'];work=step/'fight'
        if kind=='new-djtt-campaign':
            from djtt_tutorial_hub import run as fresh_run
            slot=identifier(args.new_slot or('story-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')))
            if any(r['record']['slot']==slot for r in library.slots('djtt')):raise ValueError('new campaign slot already exists')
            live=fresh_args(args,work,index)
            live.checkpoint=work/'entry-first-before.json'
            pending(step,library,slot,chosen['character'],live,fresh=True)
            report=fresh_run(live)
            current=recover(library,step)
            events[-1].update(slot=slot,commit=current['commit'],events=0,stop_reason='tutorial-to-crib')
            write_once(step/'published.json',json_bytes(events[-1]));resume=slot;continue
        elif kind in('resume-djtt-campaign','start-djtt-fight'):
            current=library.load('djtt',slot);inherit_hub_policy(args,json.loads(current['checkpoint']));checkpoint=step/'fight-before.json';write_once(checkpoint,current['checkpoint'])
            live=fight_args(args,work,checkpoint,index)
            pending(step,library,slot,chosen['character'],live,fresh=False,parent=current['commit'])
            report=campaign.run(live)
        else:raise ValueError('unsupported campaign route; no fight was launched')
        if not report.get('campaign_committed'):raise ValueError('native fight did not publish a verified campaign boundary')
        saved=publish_closed(library,slot,work,live,expected=current['commit'])
        current=hub_save(library,slot,live,expected=saved['slot']['commit'],session=work)
        events[-1].update(slot=slot,commit=current['commit'],events=len(report['events']),stop_reason=report['stop_reason'])
        write_once(step/'published.json',json_bytes(events[-1]));played=True
        if json.loads(current['checkpoint']).get('hub')is None:break # authored finale
        resume=slot
    else:raise ValueError('application stage limit reached; latest committed campaign remains resumable')
    report=dict(schema='defjam-campaign-app-1',events=events,process_reload_seam=True,original_story_implementation_changed=False)
    if profile is not None:report['presentation_profile']=profile
    write_once(root/'session.json',json_bytes(report));return report


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    for name in('elf','assets','host','data-root','library','work'):p.add_argument('--'+name,type=Path,required=True)
    mode=p.add_mutually_exclusive_group();mode.add_argument('--human-playtest',action='store_true');mode.add_argument('--passive-chain',action='store_true')
    p.add_argument('--continuous-native-session',action='store_true',help='Opt-in existing bound DJTT hub: one native Crib/Map/fight lifetime until actual Save/Quit')
    p.add_argument('--native-pending-hub',action='store_true',help='Natural saved Jervis/required-next session until first native Crib/phone/SaveQuit; separate DJTT save')
    p.add_argument('--prepare-native-pending-hub',action='store_true',help='Prepare the natural first-hub session without launching or saving')
    p.add_argument('--native-pending-hub-startup-check',action='store_true',help='Unattended first-start rehearsal only; no result or campaign publication')
    p.add_argument('--native-winning-save',action='store_true',help='Bounded assisted live Manny win to Jervis startup; automatically save after a clean restored exit')
    p.add_argument('--prepare-native-winning-save',action='store_true',help='Prepare the live winning application route without launching or saving')
    p.add_argument('--native-winning-startup-check',action='store_true',help='Autonomous first-start rehearsal only; no result or campaign publication')
    p.add_argument('--native-required-events',action='store_true',help='R&D passive QA only: original Map/required-event continuation and verified native Save/Quit; requires3..32 QA fights, or2..32 with explicit source-cap-3')
    p.add_argument('--native-required-policy',choices=('jervis-1','pool148-2','source-cap-3'),help='R&D required-event generation; requires --native-required-events; default retains Jervis-only replay')
    from djtt_native_map_transition import SUPPORTED_POLICIES
    p.add_argument('--native-direct-map-policy',choices=SUPPORTED_POLICIES,help='R&D replay generation; requires --native-direct-map')
    p.add_argument('--native-direct-map',action='store_true',help='R&D: source-bound native Map selection without the stock opponent-picker movie')
    p.add_argument('--native-bound-profile',action='store_true',help='R&D: bind native CAP index0..3 through observed entry snapshots; per-profile runtime qualification required')
    p.add_argument('--native-all-destinations',action='store_true',help='R&D: project all currently supported source fight destinations onto distinct native Map pins with labelled temporary arenas')
    from djtt_native_player_session import MAX_QA_FIGHTS
    p.add_argument('--native-session-qa-fights',type=int,choices=range(MAX_QA_FIGHTS+1),help='Separate passive frontend QA goal for continuous native entry; requires passive mode')
    p.add_argument('--djtt-presentation',type=Path,help='Verified source presentation descriptor: native Crib, phone/Map/dialogue/summary and12scene/voice packs')
    p.add_argument('--crib-aspect',choices=('4:3','16:9'),default='4:3',help='Opt-in16:9 native Crib backdrop; requires native Crib or its presentation preset')
    p.add_argument('--fast-crib',action='store_true',help='Opt-in shorter guarded native Crib setup; requires native Crib/presentation preset')
    p.add_argument('--native-crib',action='store_true',help='Prototype: isolated native3D Crib plus source phone and graphical Map')
    p.add_argument('--source-results',action='store_true',help='Source-art provisional match summary with actual Continue boundary')
    p.add_argument('--source-tutorial-dialogue',action='store_true',help='Source paper for the fresh Rollins introduction; requires source dialogue/scroll')
    p.add_argument('--source-dialogue',action='store_true',help='Opt-in source paper dialogue with both speaker portraits and original fonts')
    p.add_argument('--retail-hub-offers',action='store_true',help='Original executable venue exclusions for new ordinary hubs; migrate legacy cached hubs explicitly')
    p.add_argument('--source-dialogue-scroll',action='store_true',help='Original five-line scroll window and final-window Continue gate; requires source dialogue')
    p.add_argument('--source-map',action='store_true',help='Opt-in source graphical fight Map and phone')
    p.add_argument('--source-map-markers',action='store_true',help='Source selected venue paper logos and compact controls; requires source Map navigation')
    p.add_argument('--source-map-navigation',action='store_true',help='Source visibility/directional priorities with read-only shop destinations; requires graphical Map')
    p.add_argument('--source-phone',action='store_true',help='Opt-in source phone presentation; list hub controller remains available')
    p.add_argument('--recover-native-win',type=Path,help='Recover an independently accepted native Manny win into a separate copied campaign library; launches no game')
    p.add_argument('--recover-step',type=Path);p.add_argument('--resume-slot');p.add_argument('--new-slot');p.add_argument('--max-stages',type=int,choices=range(1,101),default=20)
    p.add_argument('--seconds-per-event',type=int,default=900);p.add_argument('--no-record',action='store_true');p.add_argument('--assist',action='store_true')
    for name in('narration-assets','narration-scenes','narration-voices','cap-portrait-profile'):p.add_argument('--'+name,type=Path)
    p.add_argument('--qa-venue',type=int,choices=range(29));p.add_argument('--qa-route',choices=('legacy','hub-tour','hub-fight','new-hub','opening-fight','map-fight','source-map-tour','completed-exit'))
    return p


if __name__=='__main__':print(json.dumps(run(parser().parse_args()),indent=2))
