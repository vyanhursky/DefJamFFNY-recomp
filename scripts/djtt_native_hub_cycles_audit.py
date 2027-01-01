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
from djtt_native_hub_cycles import POLICY,COUNT,MESSAGE_IDS,arguments,native_destination
from djtt_native_hub_data import source_capsule,launch_epoch_request,return_epoch_request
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


def audit(root,argument_file):
    import harness
    root=Path(root).resolve();saved=json.loads((root/'session.json').read_text());cfg=json.loads((root/'configuration.json').read_text());slot=json.loads((root/'source-slot.json').read_text());opts=json.loads((root/'probe-options.json').read_text())
    require(saved['schema']==POLICY and saved['cycles']==COUNT and saved['phase']=='done'and saved['save_ok']and not saved['runtime_faults']and not saved['controller_error']and saved['source_slot_unchanged']and saved['stock_unchanged']and saved['campaign_published']is False,'native cycles are not closed, restored and provisional')
    require(opts==dict(policy=POLICY,cycles=COUNT,arguments=str(argument_file),record_returns=opts['record_returns']),'native cycle options binding differs')
    require(len(saved['events'])==len(saved['results'])==len(saved['initializations'])==len(saved['releases'])==len(saved['returns'])==COUNT,'native cycle physical frontier differs')
    require(not(root/'session/plan-0003.txt').exists()and not list((root/'session').glob('match-0003-*')),'native cycle released an undeclared third fight')
    library=CampaignSlots(slot['library']);before=library.load('djtt',slot['slot']);who=before['record']['fighter'];require(before['commit']==slot['commit']and digest(before['checkpoint'])==slot['checkpoint_sha256']and who==slot['fighter'],'protected native cycle source changed')
    args=arguments(SimpleNamespace(arguments=argument_file),root);services=native.services_for(args);hub=decode_hub(before['checkpoint'],services);results=results_service(services);stock=mounted_source(Path(harness.REPO)/'game')
    require(cfg['menu_policy']==POLICY and cfg['native_cycle_count']==COUNT and cfg['crew_runtime_source']==stock,'native cycle source/transport policy differs')
    env=saved['identity']['environment'];needed=dict(RECOMP_DJTT_NATIVE_HUB=str(root/'capsule.txt'),RECOMP_DJTT_NATIVE_LAUNCH=str(root/'launch.txt'),RECOMP_DJTT_NATIVE_RETURN=str(root/'return.txt'),RECOMP_DJTT_NATIVE_HUB_NEXT=str(root/'next-capsule.txt'),RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR=str(root/'session'),RECOMP_DJTT_CAMPAIGN_V2='1',RECOMP_DJTT_FULL_CAMPAIGN='1',RECOMP_DJTT_FULL_PREFIGHTS='1',RECOMP_DJTT_FULL_LIVE_MENUS='1',RECOMP_DJTT_CAMPAIGN_LIMBS='1',RECOMP_PAD_SCRIPT_FORMAT='seconds',RECOMP_RECORD='1'if opts['record_returns']else'0',RECOMP_TEST_OBSERVATIONS='1')
    require(all(env.get(k)==v for k,v in needed.items())and all(env.get(k)in(None,'0','off')for k in native.assistance_environment(True)),'native cycle environment/assistance differs')
    require(saved['identity']['input_schedule']['stages']==NativeCribSetup(who,fast=True).stages()[:2]+['getscreeninfo(story/crib=a@15','getscreeninfo(battle/chsvenue=up@8;a@15'],'native cycle contains a different frontend or Battle-menu pad route')
    used=[];expected_inputs={};wanted_tags=[];wanted_commands=[];wanted_ready=[];rows=[];hashes=set();last_capsule=None
    for number in range(1,COUNT+1):
        folder=root/'epochs'/f'{number:04d}';token=digest(hub.encode());venue=native_destination(hub,services);cap,source=source_capsule(hub,services,2,[venue],MESSAGE_IDS)
        require((folder/'hub.json').read_bytes()==hub.encode()and(folder/'source.json').read_bytes()==json_bytes(source)and(folder/'capsule.txt').read_bytes()==cap,'native epoch source hub/message/Map capsule differs')
        if number==1:require((root/'capsule.txt').read_bytes()==cap,'initial native capsule differs')
        selected,proof=choose_venue(hub,venue['source_id'],services)
        require((folder/'selected.json').read_bytes()==encode(selected)and(folder/'selection.json').read_bytes()==json_bytes(proof),'native epoch original Map choice differs')
        cp=configured_start(services,selected,args);cp,prefix=services.initial_frontend(cp)
        require((folder/'prefix-before.json').read_bytes()==encode(cp)and(folder/'prefix-parent.json').read_bytes()==json_bytes(prefix),'native epoch prepared source prelude differs')
        if number==1:
            args.native_frontend_probe=dict(policy=POLICY,cycles=COUNT,hub_sha256=token)
            expected_cfg,*_=native.configuration_for(args,selected,cp,services,stock);expected_cfg.update(native_cycle_count=COUNT,frontend='Two ordinary original native Map/fight/Crib visits; no Battle-menu pad route; two-message phone subset.')
            if 'native_input_policy'in cfg:expected_cfg['native_input_policy']='native-typed-port-snapshot-and-rebind-1'
            require(expected_cfg==cfg and(root/'selected-before.json').read_bytes()==encode(selected),'native cycle configuration differs from source')
        records=[a for a in saved['actions']if a['after_match']==number-1]
        require(len(records)==(1 if prefix is not None else 0),'native epoch source action frontier differs')
        gate=None if number==1 else digest(json_bytes(proof))
        if prefix is not None:
            record=records[0];done,scene_receipt=frontend.replay(root,cp,prefix,services,saved['log'],record);following,selection=native.after_scene(services,done,scene_receipt,number,False,args.scene_only_events)
            require(following is not None and'frontend_action'not in selection,'native epoch prelude did not release a fight')
            path=frontend.directory(root,record['after_match'],transaction_id=record.get('transaction_id'),scene_only=record.get('scene_only',False),crew_selection=record.get('crew_selection',False),actor_selection=record.get('actor_selection',False))
            require((path/'following.json').read_bytes()==json_bytes(selection),'native epoch post-dialogue selection differs')
            cp=following;used.append(record['action']);gate=None if number==1 else digest(json_bytes(scene_receipt))
            for page in json.loads((path/'action.json').read_text())['pages']:
                expected_inputs[page['token']+'.press']=f'DJTI1\n{page["token"]}\n'.encode();expected_inputs.update(scroll_requests(page))
        plan=services.plan(cp,number);require(plan['venue']==venue['fe_id'],'native Map photo differs from declared physical fight arena');packed=plan_bytes(plan)if gate is None else plan_bytes(plan,gate)
        require((root/f'session/plan-{number:04d}.txt').read_bytes()==packed and(root/f'provisional/{number:04d}-before.json').read_bytes()==encode(cp),'native epoch typed plan/receipt gate differs')
        init=read_initial((root/f'session/match-{number:04d}-initial.bin').read_bytes(),plan);require(init==saved['initializations'][str(number)],'native epoch physical initialization differs')
        launch=launch_epoch_request(token,venue['source_id'],number,plan['checkpoint_sha256'],digest(packed));release=json.loads((folder/'launch.json').read_text())
        if number>1:wanted_ready.append(f'[DJTT-PLAN] verified next event={plan["sequence"]} serial={number} checkpoint={plan["checkpoint_sha256"]}')
        require((folder/'launch.txt').read_bytes()==launch and release==saved['releases'][number-1]and release['serial']==number and release['checkpoint']==plan['checkpoint_sha256']and release['plan_sha256']==digest(packed)and release['request_sha256']==digest(launch),'native epoch launch request differs')
        raw=(root/f'session/match-{number:04d}-result.bin').read_bytes();summary=(root/f'session/match-{number:04d}-summary.bin').read_bytes();physical=read_capture(raw)
        require((physical['winners'],physical['losers'])==(2,1)and digest(raw)not in hashes,'native cycles require distinct actual player losses');hashes.add(digest(raw))
        done,receipt=services.complete(cp,raw,summary,plan)
        require(saved['events'][number-1]==native.event_record(number,cp,done,receipt,raw,init)and(root/f'provisional/{number:04d}-complete.json').read_bytes()==encode(done)and(root/f'provisional/{number:04d}-receipt.json').read_bytes()==json_bytes(receipt),'native epoch settlement differs from original routines')
        try:services.complete(done,raw,summary,plan)
        except ValueError:pass
        else:raise ValueError('duplicate native epoch settlement accepted')
        result_token=replay_result(root,cp,done,receipt,results,number,raw,saved['log'],saved['results'][number-1]);expected_inputs[result_token+'.press']=f'DJTI1\n{result_token}\n'.encode()
        following,stop=services.following(done,receipt,number+1)
        require(following is None and stop.get('hub_ready')and(root/f'provisional/{number:04d}-selection.json').read_bytes()==json_bytes(stop),'native epoch did not stop at an ordinary source hub')
        returned=snapshot(done,services,retail_venues=True);next_cap,next_source=source_capsule(returned,services,2,[native_destination(returned,services)],MESSAGE_IDS)
        require((folder/'returned-hub.json').read_bytes()==returned.encode()and(folder/'returned-source.json').read_bytes()==json_bytes(next_source)and(folder/'returned-capsule.txt').read_bytes()==next_cap,'native epoch returned hub/capsule differs')
        returned_request=return_epoch_request(token,number,digest(packed),digest(raw),digest(summary),digest(next_cap));require((folder/'return.txt').read_bytes()==returned_request,'native epoch return capture binding differs')
        returned_record=saved['returns'][number-1]
        require(returned_record['serial']==number and returned_record['request_sha256']==digest(returned_request)and returned_record['returned_hub_sha256']==digest(returned.encode()),'native epoch returned timing/receipt record differs')
        native_selection=json.loads((folder/'native-selection.json').read_text());select=f'[DJTT-NATIVE-HUB] SELECT source={venue["source_id"]} pin={venue["fe_id"]} token={token}'
        require(native_selection['text']==select,'native epoch selection receipt differs')
        wanted_tags += [select,f'[DJTT-NATIVE-HUB] EPOCH version=2 serial={number} request={digest(launch)}',f'[DJTT-NATIVE-HUB] LAUNCH source={venue["source_id"]} serial={number} event={plan["sequence"]} checkpoint={plan["checkpoint_sha256"]} plan={digest(packed)}; no Battle-menu pad route',f'[DJTT-NATIVE-HUB] RETURN-EPOCH serial={number} request={digest(returned_request)}',f'[DJTT-NATIVE-HUB] RETURN serial={number} from={token} to={digest(returned.encode())} capsule={digest(next_cap)} result={digest(raw)} summary={digest(summary)}']
        opponent=3 if(plan['opponent'],plan['opponent_core'])in((41,72),(52,11),(78,41))else plan['opponent']
        wanted_commands += ['Game.StartBattleMode()','Game.ResetMatchData()','Game.SetMatchRules(0)','MemCard.SetBMCurrentUserIndex(0,2)','Game.StartGame()',f'Game.ChooseVenue({plan["venue"]})','Game.SetMatchType(0)','Controller.ControllerSetup(0,0,99,0)',f'Controller.ControllerSetup(1,-1,{opponent},1)','MemCard.SetCurrentUserIndex(2,0)','Controller.ControllerSetup(-1,0,99,0)','Controller.ControllerSetup(0,0,99,0)','Game.StartStoryMode(0,0)']
        rows.append(dict(serial=number,event=cp.sequence,hub_sha256=token,selected_checkpoint_sha256=digest(encode(selected)),plan_sha256=digest(packed),capture_sha256=digest(raw),completed_sha256=digest(encode(done)),result_summary=result_token,returned_hub_sha256=digest(returned.encode()),duplicate_refused=True,native_selection_log_end=native_selection['log_end']))
        hub=returned;last_capsule=next_cap
    require(used==[a['action']for a in saved['actions']],'orphaned native cycle source actions')
    require({p.name for p in(root/'ui-input').iterdir()}==set(expected_inputs)and all((root/'ui-input'/k).read_bytes()==v for k,v in expected_inputs.items()),'native cycle UI input contains extra/missing/changed requests')
    require((root/'final-hub.json').read_bytes()==hub.encode()and(root/'next-capsule.txt').read_bytes()==last_capsule,'native final hub/transport capsule differs')
    tags=[];commands=[];calls=[];loaded=[];bound=[];ready=[];ready_ends=[];tag_ends=[];offset=0;last_return_call=None
    prefixes=('[DJTT-NATIVE-HUB] SELECT ','[DJTT-NATIVE-HUB] EPOCH ','[DJTT-NATIVE-HUB] LAUNCH ','[DJTT-NATIVE-HUB] RETURN-EPOCH ','[DJTT-NATIVE-HUB] RETURN ')
    with Path(saved['log']).open('rb')as f:
        while raw:=f.readline(65537):
            offset+=len(raw);require(len(raw)<=65536 and raw.endswith(b'\n'),'native cycle trace line extent differs');text=raw.decode('utf-8','replace').rstrip('\r\n')
            if text.startswith('[DJTT-NATIVE-HUB-REFUSE]'):raise ValueError('native cycle refused a source/transport boundary')
            if text.startswith(prefixes):
                tags.append(text);tag_ends.append(offset)
                if text.startswith(f'[DJTT-NATIVE-HUB] RETURN serial={COUNT} '):last_return_call=len(calls)
            if text.startswith('[DJTT-PLAN] verified next '):ready.append(text);ready_ends.append(offset)
            if text.startswith('[FE-INJECT-DIRECT] '):commands.append(text[len('[FE-INJECT-DIRECT] '):])
            if text.startswith('[FUNCCALL] '):calls.append(text[11:].lower().replace(' ',''))
            if text.startswith('[DJTT-NATIVE-HUB] loaded '):loaded.append(text)
            if text.startswith('[DJTT-NATIVE-HUB] bound '):bound.append(text)
    require(tags==wanted_tags and commands_match(commands,wanted_commands),'native cycle actual Map/launch/return command sequence differs')
    require(ready==wanted_ready and len(ready_ends)==1 and tag_ends[5]<ready_ends[0]<tag_ends[6],'native next fight was not verified after its actual Map choice and before release')
    require([r['native_selection_log_end']for r in rows]==[tag_ends[(n-1)*5]for n in range(1,COUNT+1)],'native Map callback byte positions differ')
    initial_source=json.loads((root/'epochs/0001/source.json').read_text());require(loaded==[f'[DJTT-NATIVE-HUB] loaded token={initial_source["hub_sha256"]} profile=2 messages=2 read-only=1']and bound==['[DJTT-NATIVE-HUB] bound native profile=2'],'native cycle loaded/rebound another source/profile')
    require(not any(c.startswith('game.startgame(')for c in calls),'native cycle contained an untyped frontend fight start')
    final_calls=calls[last_return_call:];expected=['control.getscreeninfo(story/crib','control.getscreeninfo(story/msgcentr','crib.setmessageread(111)','control.getscreeninfo(story/crib','control.getscreeninfo(battle/chsvenue','control.getscreeninfo(story/crib','memcard.save(story/crib.swf)','game.startmainmenu(3)','control.getscreeninfo(intmain/mainmenu'];at=0
    for value in expected:
        while at<len(final_calls)and value not in final_calls[at]:at+=1
        require(at<len(final_calls),'native cycle final service order differs: '+value);at+=1
    route=saved['native_return'];require(route['phase']=='done','native cycle final native tour is incomplete')
    final_pulses=[('crib-messages-right','right'),('crib-messages-select','a'),('read-native-message','a'),('close-native-message','b'),('leave-native-phone','b'),('return-map-left','left'),('return-map-select','a'),('highlight-returned-offer','up'),('leave-returned-map','b'),('exit-icon-left','left'),('exit-icon-select','a'),('save-yes-up','up'),('save-yes-confirm','a')]
    if not any(p['label']=='leave-native-phone'for p in route['pulses']):final_pulses.remove(('leave-native-phone','b'))
    require([(p['label'],p['key'])for p in route['pulses']]==final_pulses,'native cycle final frontend input differs')
    require([(p['label'],p['key'])for p in saved['pulses']]==[('2:open-next-map','a'),('2:highlight-next-source-offer','up'),('2:select-next-source-offer','a')],'native intermediate Map input differs')
    for n in range(COUNT):
        release=saved['releases'][n];returned=saved['returns'][n]
        require(0<=release['elapsed']<returned['source_confirmed']<=returned['native_crib']<saved['elapsed'],'native epoch timing boundary differs')
        if n:require(saved['returns'][n-1]['native_crib']<release['elapsed'],'native next launch preceded the prior Crib')
    require(all(saved['returns'][0]['native_crib']<=p['elapsed']<=saved['releases'][1]['elapsed']for p in saved['pulses']),'native Map input entered combat instead of its frontend interval')
    require(route['start']==saved['returns'][-1]['native_crib']and all(route['start']<=p['elapsed']<saved['elapsed']for p in route['pulses']),'native final tour input entered the combat interval')
    pulses=sorted(saved['pulses']+route['pulses'],key=lambda p:p['elapsed']);require((root/'live-pad.txt').read_text()==''.join(p['key']+':180\n'for p in pulses),'native cycle has additional pad input')
    require(library.load('djtt',slot['slot'])==before and mounted_source(Path(harness.REPO)/'game')==stock,'native cycle protected source changed during audit')
    return dict(schema='djtt-native-two-cycle-source-acceptance-1',policy=POLICY,native_processes=1,actual_map_selections=COUNT,actual_losses=COUNT,native_crib_returns=COUNT,source_summaries=COUNT,battle_menu_pad_routes=0,cycles=rows,final_hub_sha256=digest(hub.encode()),native_save_quit=True,native_phone_subset=MESSAGE_IDS,source_slot_unchanged=True,native_saves_restored=True,new_permanent_credits=0,campaign_published=False)
