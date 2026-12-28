"""Independent source/transport replay for the bounded two native hub visits.

No legacy overlay-menu proof is inferred. Each visit has a cached source hub,
an actual native Map callback, typed initialization, real result, source summary
ACK and original frontend return. This audit never starts native combat.
"""
from djtt_native_commands import commands_match
import json
from pathlib import Path
import djtt_campaign_prototype_native as native
import djtt_campaign_frontend as frontend
from djtt_native_full_hub_cycles import POLICY,COUNT,arguments,native_destination,qualified_venues
from djtt_native_hub_data import source_phone_capsule,launch_epoch_request,return_epoch_request,refresh_request
from djtt_native_phone_span import replay_span
from djtt_hub import decode_hub,choose_venue,snapshot
from djtt_full_campaign_entry import configured_start
from djtt_story_checkpoint import encode
from djtt_story_campaign import digest,json_bytes
from djtt_campaign_plan import plan_bytes,read_initial
from djtt_story_capture import read_capture
from djtt_results_presentation import replay as replay_result,service as results_service
from djtt_comic_presentation import scroll_requests
from djtt_crew_health import mounted_source
from djtt_native_crib import NativeCribSetup
from campaign_slots import CampaignSlots
from types import SimpleNamespace


def require(value,message):
    if not value:raise ValueError(message)


def qa_inbox_detour(log,span,pulses,number):
    """Admit only the observed unread-popup→inbox→Crib→Map QA detour."""
    names=(f'{number}:qa-leave-ordinary-inbox',f'{number}:qa-open-map-after-inbox')
    selected=[p for p in pulses if p['label']in names]
    if not selected:return []
    require([p['label']for p in selected]==list(names)and[p['key']for p in selected]==['b','a'],
        'native QA inbox detour input pair differs')
    initial=[p for p in pulses if p['label']==f'{number}:qa-open-initial-map']
    first=[p for p in pulses if p['label']==f'{number}:map-move-1']
    require(len(initial)==len(first)==1 and initial[0]['elapsed']<selected[0]['elapsed']<selected[1]['elapsed']<first[0]['elapsed'],
        'native QA inbox detour entered another input/combat epoch')
    calls=[]
    with Path(log).open('rb')as stream:
        stream.seek(span['log_start'])
        while stream.tell()<span['log_end']:
            raw=stream.readline(min(65537,span['log_end']-stream.tell()))
            require(raw and raw.endswith(b'\n'),'native QA detour trace span is incomplete')
            if raw.startswith(b'[FUNCCALL] '):calls.append(raw[11:].decode('ascii').strip().lower().replace(' ',''))
    at=0
    for wanted in('loc.getstring(~crib_messagewait)','control.getscreeninfo(story/msgcentr','control.getscreeninfo(story/crib','control.getscreeninfo(battle/chsvenue'):
        while at<len(calls)and wanted not in calls[at]:at+=1
        require(at<len(calls),'native QA inbox detour lacks its actual modal/screen sequence');at+=1
    return[(p['label'],p['key'],p['elapsed'])for p in selected]


def audit(root,argument_file,*,policy=POLICY,count=COUNT,human=False,assisted=False,actual_map_choice=False,live_visit=False,manual_map_selection=False,manual_return=False,chained_visits=False,result_cleanup=False,open_session=False,map_projection=None,native_profile_policy=None,native_controller_return=False,return_completion=None):
    POLICY=policy;COUNT=count
    map_venues=qualified_venues
    if map_projection is not None:
        from djtt_native_map_projection import POLICY_HASH,projected_venues,verify_plan
        require(map_projection==POLICY_HASH and open_session,'native logical Map projection lacks its declared session policy')
        map_venues=projected_venues
    if native_controller_return:
        from djtt_native_commands import CONTROLLER_RETURN,CONTROLLER_RETURN_POLICY
        require(open_session,'native controller-return setup requires its declared player session')
    declared=100 if open_session else COUNT
    require(not open_session or(type(COUNT)is int and 1<=COUNT<=declared and chained_visits and result_cleanup),'open native session physical count or declared protocol differs')
    require(not chained_visits or(manual_return and live_visit and(COUNT==2 or open_session)),'continuous native gate requires exactly two complete player-owned visits')
    require(not live_visit or(actual_map_choice and(COUNT==1 or chained_visits)),'live native visit count lacks a declared continuous policy')
    require(not result_cleanup or chained_visits,'native result cleanup requires the declared continuous policy')
    require(not manual_return or live_visit,'manual native return requires complete visit replay')
    import harness
    root=Path(root).resolve();saved=json.loads((root/'session.json').read_text());cfg=json.loads((root/'configuration.json').read_text());slot=json.loads((root/'source-slot.json').read_text());opts=json.loads((root/'probe-options.json').read_text())
    profile=slot['fighter']['native_profile_index']
    if native_profile_policy is None:require(profile==2,'legacy native gate requires profile2')
    else:
        from djtt_native_profile import POLICY_HASH as PROFILE_HASH,check_arguments
        require(native_profile_policy==PROFILE_HASH and open_session,'native CAP profile policy lacks its declared player session')
    require(saved['schema']==POLICY and saved['cycles']==COUNT and saved['phase']=='done'and saved['save_ok']and not saved['runtime_faults']and not saved['controller_error']and saved['source_slot_unchanged']and saved['stock_unchanged']and saved['campaign_published']is False,'native cycles are not closed, restored and provisional')
    expected_options=dict(policy=POLICY,cycles=declared,arguments=str(argument_file),record_returns=opts['record_returns'])
    if 'isolated_working_directory'in opts:
        expected_options['isolated_working_directory']=True
        runtime=root/'runtime'
        require(saved['identity'].get('working_directory')==str(runtime.resolve())and saved.get('isolated_working_directory')==str(runtime)and saved.get('shared_game_link_mutations')==0 and saved.get('shared_game_link_checks',0)>0 and(runtime/'game').resolve()==(root/'data/extracted').resolve(),'isolated native runtime or shared-link guard differs')
    require(opts==expected_options,'native cycle options binding differs')
    require(len(saved['events'])==len(saved['results'])==len(saved['initializations'])==len(saved['releases'])==len(saved['returns'])==COUNT,'native cycle physical frontier differs')
    require(not(root/f'session/plan-{COUNT+1:04d}.txt').exists()and not list((root/'session').glob(f'match-{COUNT+1:04d}-*')),'native cycle released an undeclared next fight')
    library=CampaignSlots(slot['library']);before=library.load('djtt',slot['slot']);who=before['record']['fighter'];require(before['commit']==slot['commit']and digest(before['checkpoint'])==slot['checkpoint_sha256']and who==slot['fighter'],'protected native cycle source changed')
    args=arguments(SimpleNamespace(arguments=argument_file),root);args.human_playtest=human;args.assist=assisted
    if human:args.passive_chain=False;args.confirm_frontend=False;args.pause_on_initialization=False
    if native_profile_policy is not None:check_arguments(args,slot['fighter'])
    services=native.services_for(args);hub=decode_hub(before['checkpoint'],services);results=results_service(services);stock=mounted_source(root/'data/extracted');asset=json.loads((root/'asset-proof.json').read_text())
    source_record=json.loads((root/'source.json').read_text())
    require(digest((root/'data/extracted/screens/screens.viv').read_bytes())==asset['patched_archive_sha256']and digest(Path(source_record['original_archive_path']).read_bytes())==asset['original_archive_sha256'],'full native phone archive proof differs')
    require(cfg['menu_policy']==POLICY and cfg['native_cycle_count']==declared and cfg['crew_runtime_source']==stock,'native cycle source/transport policy differs')
    env=saved['identity']['environment'];needed=dict(RECOMP_DJTT_NATIVE_HUB=str(root/'capsule.txt'),RECOMP_DJTT_NATIVE_LAUNCH=str(root/'launch.txt'),RECOMP_DJTT_NATIVE_RETURN=str(root/'return.txt'),RECOMP_DJTT_NATIVE_HUB_NEXT=str(root/'next-capsule.txt'),RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR=str(root/'session'),RECOMP_DJTT_CAMPAIGN_V2='1',RECOMP_DJTT_FULL_CAMPAIGN='1',RECOMP_DJTT_FULL_PREFIGHTS='1',RECOMP_DJTT_FULL_LIVE_MENUS='1',RECOMP_DJTT_CAMPAIGN_LIMBS='1',RECOMP_PAD_SCRIPT_FORMAT='seconds',RECOMP_RECORD='1'if opts['record_returns']else'0',RECOMP_TEST_OBSERVATIONS='1')
    if result_cleanup:needed['RECOMP_DJTT_NATIVE_RESULT_CLEANUP']='1'
    require(all(env.get(k)==v for k,v in needed.items())and(all(env.get(k)==v for k,v in native.assistance_environment(True).items())if assisted else all(env.get(k)in(None,'0','off')for k in native.assistance_environment(True))),'native cycle environment/assistance differs')
    expected_stages=NativeCribSetup(who,fast=True).stages()[:2]
    if not(manual_map_selection or(actual_map_choice and human)):expected_stages+=['getscreeninfo(story/crib=a@15']
    require(saved['identity']['input_schedule']['stages']==expected_stages,'native cycle contains a different frontend or Battle-menu pad route')
    read_rows=[];select_indices=[];return_indices=[];used=[];expected_inputs={};wanted_tags=[];wanted_commands=[];wanted_ready=[];rows=[];hashes=set();last_capsule=None;wins=losses=0;visits=[]
    for number in range(1,COUNT+1):
        folder=root/'epochs'/f'{number:04d}';token=digest(hub.encode());venue=native_destination(hub,services)if map_projection is None else None;cap,source=source_phone_capsule(hub,services,profile,map_venues(hub,services),asset)
        require((folder/'hub.json').read_bytes()==hub.encode()and(folder/'source.json').read_bytes()==json_bytes(source)and(folder/'capsule.txt').read_bytes()==cap,'native epoch source hub/message/Map capsule differs')
        if number==1:require((root/'capsule.txt').read_bytes()==cap and all(source_record[k]==v for k,v in source.items()),'initial native capsule/source record differs')
        visit_tags=None
        if live_visit:
            from djtt_native_visit_audit import replay_visit
            admission=json.loads((folder/'map-admission.json').read_text())
            visit_start=0 if number==1 else saved['native_chained_returns'][number-2]['return_marker']['log_end']
            require(admission['visit_log_start']==visit_start,'live native visit skipped its physical entry prefix')
            updates=root/'return-visits'/f'{number-1:04d}'if open_session and number>1 else root/'visits'/f'{number:04d}'
            hub,visit_proof=replay_visit(hub,services,source,saved['log'],visit_start,admission['visit_log_end'],updates,return_entry=chained_visits and number>1,result_cleanup=result_cleanup and number>1)
            require((folder/'visit-replay.json').read_bytes()==json_bytes(visit_proof),'live native visit replay receipt differs')
            venue=visit_proof['venue'];token=digest(hub.encode());native_choice=json.loads((folder/'native-selection.json').read_text())
            expected_admission=dict(venue=venue,selection=visit_proof['selection'],hub_sha256=token,read_sync=visit_proof['sync'],visit_log_start=visit_start,visit_log_end=visit_proof['log_end'])
            require(admission==expected_admission and native_choice==visit_proof['selection'],'live native Map admission differs from actual phone/choice callbacks')
            require({r['id']for r in source['selected_messages']if r['flag']==2}<={r['id']for r in visit_proof['phone']['read_callbacks']},'live native visit skipped a forced message')
            visits.append(visit_proof);visit_tags=[r['text']for r in visit_proof['runtime_tags']]
            if chained_visits and number>1:read_rows.append(visit_proof['phone'])
        elif actual_map_choice:
            import re
            native_choice=json.loads((folder/'native-selection.json').read_text());match=re.fullmatch(r'\[DJTT-NATIVE-HUB\] SELECT source=([0-9]+) pin=([0-9]+) token=([0-9a-f]{64})',native_choice['text'])
            require(match is not None and match[3]==token,'actual Map choice lacks its source view')
            venue=next((v for v in source['native_venues']if v['source_id']==int(match[1])and v['fe_id']==int(match[2])),None)
            require(venue is not None,'actual Map choice is outside the cached offered projection')
            sync=dict(schema='djtt-native-live-phone-sync-1',checkpoint_sha256=token,synced=True,acks=[],stales=[],retained=[],actual_read_flags=0,offer_refreshes=0,new_fights=0,new_credits=0)
            require((folder/'map-admission.json').read_bytes()==json_bytes(dict(venue=venue,selection=native_choice,hub_sha256=token,read_sync=sync))and not list((root/'visits'/f'{number:04d}').iterdir()),'actual Map admission differs or contains unqualified initial read changes')
            visit_hub,visit_proof=replay_span(hub,services,source,saved['log'],0 if number==1 else saved['read_epochs'][number-2]['log_end'],native_choice['log_end']-len(native_choice['text'].encode('ascii'))-1)
            require(visit_hub.encode()==hub.encode()and visit_proof['new_flags']==0,'actual Map admission has unacknowledged source reads')
        selected,proof=choose_venue(hub,venue['source_id'],services)
        require((folder/'selected.json').read_bytes()==encode(selected)and(folder/'selection.json').read_bytes()==json_bytes(proof),'native epoch original Map choice differs')
        if human and(not open_session or assisted):
            from djtt_native_human_hub import recover_test_checkpoint
            selected_for_setup,health_fork=recover_test_checkpoint(selected,services);require((folder/'health-fork.json').read_bytes()==json_bytes(health_fork),'human starting-health test fork differs')
        else:selected_for_setup=selected
        cp=configured_start(services,selected_for_setup,args);cp,prefix=services.initial_frontend(cp)
        require((folder/'prefix-before.json').read_bytes()==encode(cp)and(folder/'prefix-parent.json').read_bytes()==json_bytes(prefix),'native epoch prepared source prelude differs')
        if number==1:
            args.native_frontend_probe=dict(policy=POLICY,cycles=declared,hub_sha256=token)
            expected_cfg,*_=native.configuration_for(args,selected,cp,services,stock);expected_cfg.update(native_cycle_count=declared,frontend='Original native Crib, complete phone and offered qualified Map pins; observed reads sync before another actual Map choice.',phone_asset=asset)
            if manual_return:expected_cfg['manual_native_hub_controls']=True
            if chained_visits:expected_cfg['native_chained_visits']=True
            if result_cleanup:expected_cfg['native_result_cleanup']='original-user-id-controller-end-1'
            if open_session:expected_cfg['native_open_session']=True
            if map_projection is not None:expected_cfg['native_map_projection']=map_projection
            if native_profile_policy is not None:expected_cfg['native_profile_policy']=native_profile_policy
            if native_controller_return:expected_cfg['native_controller_return']=CONTROLLER_RETURN_POLICY
            if return_completion is not None:expected_cfg['native_return_completion']=return_completion
            if human and open_session:expected_cfg['native_live_player_session']=True
            if human and(not open_session or assisted):expected_cfg['native_human_setup_policy']='manual-start-no-scripted-combat-input-1'
            if 'native_input_policy'in cfg:expected_cfg['native_input_policy']='native-typed-port-snapshot-and-rebind-1'
            require(expected_cfg==cfg and(root/'selected-before.json').read_bytes()==encode(selected),'native cycle configuration differs from source')
        records=[a for a in saved['actions']if a['after_match']==number-1 and(return_completion is None or a['action']not in used)]
        require(len(records)==(1 if prefix is not None else 0),'native epoch source action frontier differs')
        gate=None if number==1 else digest(json_bytes(proof))
        if prefix is not None:
            record=records[0];done,scene_receipt=frontend.replay(root,cp,prefix,services,saved['log'],record);following,selection=native.after_scene(services,done,scene_receipt,number,False,args.scene_only_events)
            require(following is not None and'frontend_action'not in selection,'native epoch prelude did not release a fight')
            path=frontend.directory(root,record['after_match'],transaction_id=record.get('transaction_id'),scene_only=record.get('scene_only',False),crew_selection=record.get('crew_selection',False),actor_selection=record.get('actor_selection',False))
            require((path/'following.json').read_bytes()==json_bytes(selection),'native epoch post-dialogue selection differs')
            cp=following;used.append(record['action']);gate=None if number==1 else digest(json_bytes(scene_receipt))
            for page in([]if human else json.loads((path/'action.json').read_text())['pages']):
                expected_inputs[page['token']+'.press']=f'DJTI1\n{page["token"]}\n'.encode();expected_inputs.update(scroll_requests(page))
        plan=services.plan(cp,number)
        if map_projection is not None:verify_plan(venue,plan,services)
        else:require(plan['venue']==venue['fe_id'],'native Map photo differs from declared physical fight arena')
        packed=plan_bytes(plan)if gate is None else plan_bytes(plan,gate)
        require((root/f'session/plan-{number:04d}.txt').read_bytes()==packed and(root/f'provisional/{number:04d}-before.json').read_bytes()==encode(cp),'native epoch typed plan/receipt gate differs')
        init=read_initial((root/f'session/match-{number:04d}-initial.bin').read_bytes(),plan);require(init==saved['initializations'][str(number)],'native epoch physical initialization differs')
        launch=launch_epoch_request(token,venue['source_id'],number,plan['checkpoint_sha256'],digest(packed));release=json.loads((folder/'launch.json').read_text())
        if number>1:wanted_ready.append(f'[DJTT-PLAN] verified next event={plan["sequence"]} serial={number} checkpoint={plan["checkpoint_sha256"]}')
        require((folder/'launch.txt').read_bytes()==launch and release==saved['releases'][number-1]and release['serial']==number and release['checkpoint']==plan['checkpoint_sha256']and release['plan_sha256']==digest(packed)and release['request_sha256']==digest(launch),'native epoch launch request differs')
        raw=(root/f'session/match-{number:04d}-result.bin').read_bytes();summary=(root/f'session/match-{number:04d}-summary.bin').read_bytes();physical=read_capture(raw)
        require((physical['winners'],physical['losers'])in({(1,2),(2,1)}if human else{(2,1)})and digest(raw)not in hashes,'native cycles require distinct declared actual results');hashes.add(digest(raw));wins+=physical['winners']==1;losses+=physical['winners']==2
        done,receipt=services.complete(cp,raw,summary,plan)
        require(saved['events'][number-1]==native.event_record(number,cp,done,receipt,raw,init)and(root/f'provisional/{number:04d}-complete.json').read_bytes()==encode(done)and(root/f'provisional/{number:04d}-receipt.json').read_bytes()==json_bytes(receipt),'native epoch settlement differs from original routines')
        try:services.complete(done,raw,summary,plan)
        except ValueError:pass
        else:raise ValueError('duplicate native epoch settlement accepted')
        result_token=replay_result(root,cp,done,receipt,results,number,raw,saved['log'],saved['results'][number-1])
        if not human:expected_inputs[result_token+'.press']=f'DJTI1\n{result_token}\n'.encode()
        completed=done
        if return_completion is not None:
            from djtt_native_return_completion import POLICY as RETURN_POLICY,complete
            require(return_completion==RETURN_POLICY,'native return completion policy differs')
            completed,stop,return_proof,post_records=complete(root,services,done,receipt,number,saved['actions'],saved['log'],scene_only_events=args.scene_only_events)
            require((folder/'return-checkpoint.json').read_bytes()==encode(completed)and(folder/'return-completion.json').read_bytes()==json_bytes(return_proof),'native completed return evidence differs')
            for post in post_records:
                used.append(post['action'])
                path=frontend.directory(root,post['after_match'],transaction_id=post.get('transaction_id'),scene_only=post.get('scene_only',False),crew_selection=False,actor_selection=False)
                for page in([]if human else json.loads((path/'action.json').read_text())['pages']):
                    expected_inputs[page['token']+'.press']=f'DJTI1\n{page["token"]}\n'.encode();expected_inputs.update(scroll_requests(page))
        else:
            following,stop=services.following(done,receipt,number+1)
            require(following is None and stop.get('hub_ready')and(root/f'provisional/{number:04d}-selection.json').read_bytes()==json_bytes(stop),'native epoch did not stop at an ordinary source hub')
        returned=snapshot(completed,services,retail_venues=True);next_cap,next_source=source_phone_capsule(returned,services,profile,map_venues(returned,services),asset)
        require((folder/'returned-hub.json').read_bytes()==returned.encode()and(folder/'returned-source.json').read_bytes()==json_bytes(next_source)and(folder/'returned-capsule.txt').read_bytes()==next_cap,'native epoch returned hub/capsule differs')
        returned_request=return_epoch_request(token,number,digest(packed),digest(raw),digest(summary),digest(next_cap));require((folder/'return.txt').read_bytes()==returned_request,'native epoch return capture binding differs')
        returned_record=saved['returns'][number-1]
        require(returned_record['serial']==number and returned_record['request_sha256']==digest(returned_request)and returned_record['returned_hub_sha256']==digest(returned.encode()),'native epoch returned timing/receipt record differs')
        native_selection=json.loads((folder/'native-selection.json').read_text());select=native_selection['text']if live_visit else f'[DJTT-NATIVE-HUB] SELECT source={venue["source_id"]} pin={venue["fe_id"]} token={token}'
        require(native_selection['text']==select,'native epoch selection receipt differs')
        if visit_tags is None:visit_tags=[select]
        require(visit_tags.count(select)==1,'native visit selection frontier differs')
        select_indices.append(len(wanted_tags)+visit_tags.index(select));return_indices.append(len(wanted_tags)+len(visit_tags)+3)
        wanted_tags += visit_tags+[f'[DJTT-NATIVE-HUB] EPOCH version=2 serial={number} request={digest(launch)}',f'[DJTT-NATIVE-HUB] LAUNCH source={venue["source_id"]} serial={number} event={plan["sequence"]} checkpoint={plan["checkpoint_sha256"]} plan={digest(packed)}; no Battle-menu pad route',f'[DJTT-NATIVE-HUB] RETURN-EPOCH serial={number} request={digest(returned_request)}',f'[DJTT-NATIVE-HUB] RETURN serial={number} from={token} to={digest(returned.encode())} capsule={digest(next_cap)} result={digest(raw)} summary={digest(summary)}']
        opponent=3 if(plan['opponent'],plan['opponent_core'])in((41,72),(52,11),(78,41))else plan['opponent']
        wanted_commands += ['Game.StartBattleMode()','Game.ResetMatchData()','Game.SetMatchRules(0)',f'MemCard.SetBMCurrentUserIndex(0,{profile})','Game.StartGame()',f'Game.ChooseVenue({plan["venue"]})','Game.SetMatchType(0)','Controller.ControllerSetup(0,0,99,0)',f'Controller.ControllerSetup(1,-1,{opponent},1)']+(list(CONTROLLER_RETURN)if native_controller_return else[])+(['Battle.EndUserIDThumbCtrl()']if result_cleanup else[])+[f'MemCard.SetCurrentUserIndex({profile},0)','Controller.ControllerSetup(-1,0,99,0)','Controller.ControllerSetup(0,0,99,0)','Game.StartStoryMode(0,0)']
        rows.append(dict(serial=number,event=cp.sequence,hub_sha256=token,selected_checkpoint_sha256=digest(encode(selected)),plan_sha256=digest(packed),capture_sha256=digest(raw),completed_sha256=digest(encode(done)),result_summary=result_token,returned_hub_sha256=digest(returned.encode()),duplicate_refused=True,native_selection_log_end=native_selection['log_end']))
        if chained_visits and number<COUNT:
            hub=returned;last_capsule=next_cap
            continue
        if manual_return:
            close=saved['manual_native_return'];require(close is not None and close['log_start']==close['return_marker']['log_end']and close['native_crib']==returned_record['native_crib']and close['finish_elapsed']<saved['elapsed'],'manual native return boundary differs')
            from djtt_native_visit_audit import replay_visit
            read_hub,close_proof=replay_visit(returned,services,next_source,saved['log'],close['log_start'],close['log_end'],root/'return-visits'/f'{number:04d}',require_map=False,return_entry=True,result_cleanup=result_cleanup)
            require((folder/'manual-return-replay.json').read_bytes()==json_bytes(close_proof)and close['phone_sync']==close_proof['sync'],'manual native return source replay differs')
            require({r['id']for r in next_source['selected_messages']if r['flag']==2}<={r['id']for r in close_proof['phone']['read_callbacks']},'manual native return skipped a forced message')
            wanted_tags.extend(r['text']for r in close_proof['runtime_tags']);read_rows.append(close_proof['phone']);hub=read_hub;last_capsule=next_cap
            continue
        read_record=json.loads((folder/'read-epoch.json').read_text());require(read_record['serial']==number and read_record in saved['read_epochs'],'full native read epoch record differs')
        read_hub,read_proof=replay_span(returned,services,next_source,saved['log'],read_record['log_start'],read_record['log_end'])
        require((folder/'read-hub.json').read_bytes()==read_hub.encode()and(folder/'read-span.json').read_bytes()==json_bytes(read_proof)and read_record['new_flags']==read_proof['new_flags']and read_record['read_hub_sha256']==digest(read_hub.encode()),'full native read span differs from actual source reads')
        require({r['id']for r in next_source['selected_messages']if r['flag']==2}<={r['id']for r in read_proof['read_callbacks']},'full native epoch skipped a forced message')
        if read_proof['new_flags']:
            refreshed,refreshed_source=source_phone_capsule(read_hub,services,profile,map_venues(returned,services),asset);refresh_request_bytes=refresh_request(digest(returned.encode()),digest(read_hub.encode()),digest(refreshed),read_proof['new_flags'])
            refresh_tag=f'[DJTT-NATIVE-HUB] REFRESH from={digest(returned.encode())} to={digest(read_hub.encode())} capsule={digest(refreshed)} reads={read_proof["new_flags"]} request={digest(refresh_request_bytes)}; observed native reads only'
            require((folder/'refresh-source.json').read_bytes()==json_bytes(refreshed_source)and(folder/'refresh-capsule.txt').read_bytes()==refreshed and(folder/'refresh.txt').read_bytes()==refresh_request_bytes and read_record['refresh']['text']==refresh_tag,'full native token refresh differs')
            wanted_tags.append(refresh_tag)
        else:require(read_record['refresh']is None,'full native epoch refreshed without observed reads')
        read_rows.append(read_proof);hub=read_hub;last_capsule=next_cap
    if manual_return:
        final_phone_proof=close_proof
        require(saved['read_epochs']==[]and saved['native_return']is None,'manual native return contains a legacy automated service tour')
        with Path(saved['log']).open('rb')as stream:
            stream.seek(close['log_end'])
            for raw in stream:
                require(not raw.startswith((b'[DJTT-NATIVE-HUB]',b'[DJTT-NATIVE-HUB-REFUSE]',b'[DJTT-STORY-CAPTURE]',b'[DJTT-PLAN-INITIAL]')),'manual native return omitted a later source observation')
    else:
        final_source=source_phone_capsule(hub,services,profile,map_venues(hub,services),asset)[1]
        final_unchanged,final_phone_proof=replay_span(hub,services,final_source,saved['log'],saved['read_epochs'][-1]['log_end'],Path(saved['log']).stat().st_size)
        require(final_unchanged.encode()==hub.encode()and final_phone_proof['new_flags']==0,'final native phone changed unrefreshed source reads')
    require(used==[a['action']for a in saved['actions']],'orphaned native cycle source actions')
    require({p.name for p in(root/'ui-input').iterdir()}==set(expected_inputs)and all((root/'ui-input'/k).read_bytes()==v for k,v in expected_inputs.items()),'native cycle UI input contains extra/missing/changed requests')
    require((root/'final-hub.json').read_bytes()==hub.encode()and(root/'next-capsule.txt').read_bytes()==last_capsule,'native final hub/transport capsule differs')
    tags=[];commands=[];calls=[];cleanups=[];loaded=[];bound=[];ready=[];ready_ends=[];tag_ends=[];photos={};offset=0;last_return_call=None
    prefixes=('[DJTT-NATIVE-HUB] SELECT ','[DJTT-NATIVE-HUB] EPOCH ','[DJTT-NATIVE-HUB] LAUNCH ','[DJTT-NATIVE-HUB] RETURN-EPOCH ','[DJTT-NATIVE-HUB] RETURN ','[DJTT-NATIVE-HUB] REFRESH ')
    if live_visit:prefixes+=('[DJTT-NATIVE-HUB] REFRESH-STALE ','[DJTT-NATIVE-HUB] REFRESH-SELECTION ')
    with Path(saved['log']).open('rb')as f:
        while raw:=f.readline(65537):
            offset+=len(raw);require(len(raw)<=65536 and raw.endswith(b'\n'),'native cycle trace line extent differs');text=raw.decode('utf-8','replace').rstrip('\r\n')
            if text.startswith('[DJTT-NATIVE-HUB-REFUSE]'):raise ValueError('native cycle refused a source/transport boundary')
            if text.startswith(prefixes):
                tags.append(text);tag_ends.append(offset)
                if text.startswith(f'[DJTT-NATIVE-HUB] RETURN serial={COUNT} '):last_return_call=len(calls)
            if text.startswith('[DJTT-NATIVE-HUB] RESULT-CLEANUP '):cleanups.append(dict(text=text,log_end=offset))
            if text.startswith('[DJTT-NATIVE-HUB] MAP-PHOTO '):photos[offset]=text
            if text.startswith('[DJTT-PLAN] verified next '):ready.append(text);ready_ends.append(offset)
            if text.startswith('[FE-INJECT-DIRECT] '):commands.append(text[len('[FE-INJECT-DIRECT] '):])
            if text.startswith('[FUNCCALL] '):calls.append(text[11:].lower().replace(' ',''))
            if text.startswith('[DJTT-NATIVE-HUB] loaded '):loaded.append(text)
            if text.startswith('[DJTT-NATIVE-HUB] bound '):bound.append(text)
    require(tags==wanted_tags and commands_match(commands,wanted_commands,require_bootstrap=cfg.get('native_input_policy')=='native-typed-port-snapshot-and-rebind-1'),'native cycle actual Map/launch/return command sequence differs')
    require(ready==wanted_ready and len(ready_ends)==COUNT-1 and all(tag_ends[select_indices[i+1]]<end<tag_ends[select_indices[i+1]+1]for i,end in enumerate(ready_ends)),'native next fight was not verified after its actual Map choice and before release')
    if chained_visits:
        expected_chains=[dict(serial=i+1,next_serial=i+2,return_marker=dict(text=wanted_tags[return_indices[i]],log_end=tag_ends[return_indices[i]]))for i in range(COUNT-1)]
        require(saved.get('native_chained_returns')==expected_chains,'continuous native visit did not start at its preceding physical return')
    if result_cleanup:
        require([r['text']for r in cleanups]==[f'[DJTT-NATIVE-HUB] RESULT-CLEANUP serial={i} controllers=0; original Battle.EndUserIDThumbCtrl'for i in range(1,COUNT+1)],'original native result cleanup frontier differs')
        require(all(tag_ends[return_indices[i]]<row['log_end']<(tag_ends[select_indices[i+1]]if i+1<COUNT else Path(saved['log']).stat().st_size)for i,row in enumerate(cleanups)),'native result cleanup preceded its source-confirmed return or entered another epoch')
    require([r['native_selection_log_end']for r in rows]==[tag_ends[select_indices[n-1]]for n in range(1,COUNT+1)],'native Map callback byte positions differ')
    initial_source=json.loads((root/'epochs/0001/source.json').read_text());require(loaded==[f'[DJTT-NATIVE-HUB] loaded token={initial_source["hub_sha256"]} profile={profile} messages={initial_source["original_queued_messages"]} read-only=1']and bound==[f'[DJTT-NATIVE-HUB] bound native profile={profile}'],'native cycle loaded/rebound another source/profile')
    require(not any(c.startswith('game.startgame(')for c in calls),'native cycle contained an untyped frontend fight start')
    if manual_return:
        require(close['return_marker']==dict(text=wanted_tags[return_indices[-1]],log_end=tag_ends[return_indices[-1]])and close['log_start']==tag_ends[return_indices[-1]],'manual returned visit did not start after its actual source return')
        final_calls=calls[last_return_call:];expected=['control.getscreeninfo(story/crib','control.getscreeninfo(story/msgcentr','control.getscreeninfo(story/crib','memcard.save(story/crib.swf)','game.startmainmenu(3)','control.getscreeninfo(intmain/mainmenu'];at=0
        for value in expected:
            while at<len(final_calls)and value not in final_calls[at]:at+=1
            require(at<len(final_calls),'manual native return service order differs: '+value);at+=1
        qa=saved.get('return_qa');return_pulses=[]if qa is None else qa['pulses']
        require((qa is None)if human else qa is not None and qa['phase']=='done','manual return QA ownership differs')
        require(all(p['key']in('a','b','up','down','left','right')and close['start_elapsed']<=p['elapsed']<saved['elapsed']for p in return_pulses),'returned-menu QA input entered combat or another scope')
    else:
        final_calls=calls[last_return_call:];expected=['control.getscreeninfo(story/crib','control.getscreeninfo(story/msgcentr','crib.setmessageread(0)','control.getscreeninfo(story/crib','control.getscreeninfo(battle/chsvenue','control.getscreeninfo(story/crib','memcard.save(story/crib.swf)','game.startmainmenu(3)','control.getscreeninfo(intmain/mainmenu'];at=0
        for value in expected:
            while at<len(final_calls)and value not in final_calls[at]:at+=1
            require(at<len(final_calls),'native cycle final service order differs: '+value);at+=1
        route=saved['native_return'];require(route['phase']=='done','native cycle final native tour is incomplete')
        final_pulses=[('crib-messages-right','right'),('crib-messages-select','a'),('read-native-message','a'),('close-native-message','b'),('leave-native-phone','b'),('return-map-left','left'),('return-map-select','a'),('highlight-returned-offer','up'),('leave-returned-map','b'),('exit-icon-left','left'),('exit-icon-select','a'),('save-yes-up','up'),('save-yes-confirm','a')]
        if not any(p['label']=='leave-native-phone'for p in route['pulses']):final_pulses.remove(('leave-native-phone','b'))
        require([(p['label'],p['key'])for p in route['pulses']]==final_pulses,'native cycle final frontend input differs')
        require(len(saved['read_epochs'])==COUNT,'full native read epoch count differs')
    nav=saved['navigation'];expected_moves=[]
    for number in range(1,COUNT+1):
        folder=root/'epochs'/f'{number:04d}';epoch_source=json.loads((folder/'source.json').read_text());goal=(json.loads((folder/'map-admission.json').read_text())['venue']['source_id']if actual_map_choice else native_destination(decode_hub((folder/'hub.json').read_bytes(),services),services)['source_id']);moves=[m for m in nav if m['serial']==number]
        require(not moves if(actual_map_choice and human)else moves and moves[-1]['key']=='a'and moves[-1]['source']==goal and all(m['key']in('up','down','left','right')for m in moves[:-1]),'full native Map navigation differs from the declared physical/QA route')
        for index,move in enumerate(moves,1):
            require(move['info_log_end']<rows[number-1]['native_selection_log_end'],'full native Map used a future highlight')
            if move['source']is not None:
                photo=photos.get(move['info_log_end'],'');v=next((v for v in epoch_source['native_venues']if v['source_id']==move['source']),None)
                require(v is not None and photo==f'[DJTT-NATIVE-HUB] MAP-PHOTO source={v["source_id"]} pin={v["fe_id"]} file=vp{v["fe_id"]+1} token={(json.loads((folder/'map-admission.json').read_text())['hub_sha256']if live_visit else epoch_source['hub_sha256'])}','full native Map move lacks its actual source photo')
            expected_moves.append((f'{number}:map-move-{index}',move['key'],move['elapsed']))
        if live_visit and not human:
            require(manual_map_selection,'live native QA did not declare its manual-entry adapter')
            expected_moves.append((f'{number}:qa-open-initial-map','a',next(p['elapsed']for p in saved['pulses']if p['label']==f'{number}:qa-open-initial-map')))
            for read in visits[number-1]['phone']['read_callbacks']:
                if read['previous']==2:
                    label=f'{number}:qa-continue-initial-{read["log_end"]}'
                    expected_moves.append((label,'a',next(p['elapsed']for p in saved['pulses']if p['label']==label)))
        if live_visit and not human and chained_visits:expected_moves.extend(qa_inbox_detour(saved['log'],visits[number-1],saved['pulses'],number))
        if number>1 and not chained_visits:expected_moves.append((f'{number}:open-next-map','a',next(p['elapsed']for p in saved['pulses']if p['label']==f'{number}:open-next-map')))
        if not manual_return:
            for read in read_rows[number-1]['read_callbacks']:
                expected_moves.append((f'{number}:continue-forced-{read["log_end"]}','a',next(p['elapsed']for p in saved['pulses']if p['label']==f'{number}:continue-forced-{read["log_end"]}')))
    require([(p['label'],p['key'],p['elapsed'])for p in saved['pulses']]==sorted(expected_moves,key=lambda p:p[2]),'full native frontend contains additional inputs')
    if not manual_return:
        for index,proof in enumerate(read_rows):
            require(proof['log_start']==tag_ends[return_indices[index]],'full native read span did not start after its physical return')
            record=saved['read_epochs'][index]
            if record['refresh']is not None:
                refresh=record['refresh'];position=wanted_tags.index(refresh['text']);require(refresh['log_end']==tag_ends[position]and proof['log_end']==refresh['log_end']-len(refresh['text'].encode())-1,'full native read span did not close at its actual refresh')
    for n in range(COUNT):
        release=saved['releases'][n];returned=saved['returns'][n]
        require(0<=release['elapsed']<returned['source_confirmed']<=returned['native_crib']<saved['elapsed'],'native epoch timing boundary differs')
        if n:require(saved['returns'][n-1]['native_crib']<release['elapsed'],'native next launch preceded the prior Crib')
    for pulse in saved['pulses']:
        number=int(pulse['label'].split(':')[0]);release=saved['releases'][number-1];returned=saved['returns'][number-1]
        if ':continue-forced-'in pulse['label']:require(returned['source_confirmed']<=pulse['elapsed']<=returned['native_crib'],'native forced-read input entered combat')
        else:require((0 if number==1 else saved['returns'][number-2]['native_crib'])<=pulse['elapsed']<=release['elapsed'],'native Map input entered combat')
    if not manual_return:require(route['start']==saved['returns'][-1]['native_crib']and all(route['start']<=p['elapsed']<saved['elapsed']for p in route['pulses']),'native final tour input entered the combat interval')
    pulses=sorted(saved['pulses']+(return_pulses if manual_return else route['pulses']),key=lambda p:p['elapsed']);expected_live=[p['key']+':180\n'for p in pulses]
    if human:
        require(all(env.get(k)==v for k,v in native.native_input_environment(True,menu_guard=True).items())and env.get('RECOMP_PAD_SCRIPT_KEYS')is None and env.get('RECOMP_INPUT_NO_PADS')is None,'human native combat input is not enabled')
        if not open_session:
            ready=json.loads((root/'ready.json').read_text());require(ready==dict(initialization=saved['initializations']['1'],serial=1,status='Combat initialized. Click the game window and play after the intro; no automatic pause.'),'human native readiness does not bind the actual initialization')
    require((root/'live-pad.txt').read_text()==''.join(expected_live),'native cycle has additional pad input')
    require(library.load('djtt',slot['slot'])==before and mounted_source(root/'data/extracted')==stock,'native cycle protected source changed during audit')
    acceptance=dict(schema='djtt-native-full-phone-map-source-acceptance-1',policy=POLICY,native_processes=1,actual_map_selections=COUNT,actual_losses=losses,native_crib_returns=COUNT,source_summaries=COUNT,battle_menu_pad_routes=0,cycles=rows,final_hub_sha256=digest(hub.encode()),native_save_quit=True,full_phone=True,read_epochs=read_rows,final_phone_span=final_phone_proof,qualified_native_map=True,source_slot_unchanged=True,native_saves_restored=True,new_permanent_credits=0,campaign_published=False)

    if manual_return:acceptance.update(manual_native_return=close_proof,player_owned_native_hub_controls=True)
    if live_visit:acceptance['native_read_visits']=visits
    if chained_visits:acceptance.update(continuous_player_owned_visits=True,native_chained_returns=saved['native_chained_returns'])
    if result_cleanup:acceptance['original_native_result_cleanup']=cleanups
    if actual_map_choice:acceptance.update(actual_native_map_choice=True,qa_target_separate=True)
    if human:acceptance.update(schema='djtt-native-human-native-hub-source-acceptance-1',actual_wins=wins,winning_gate_passed=wins==COUNT,assistance=assisted)
    if open_session:acceptance.update(open_native_session=True,maximum_fights=declared,winning_gate_required=False,actual_wins=wins,earnings_settlements=COUNT)
    if map_projection is not None:acceptance['native_map_projection']=map_projection
    if return_completion is not None:acceptance['native_return_completion']=return_completion
    return acceptance
