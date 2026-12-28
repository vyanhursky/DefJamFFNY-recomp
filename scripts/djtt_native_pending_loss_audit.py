"""Independent replay of a real pending Jervis loss and its first native hub.

The default remains a natural loss. A separately named controlled75 policy
may admit an original induced win, with explicit intervention evidence.
No captured evidence is filtered into a fictitious zero-result session. Only
the actual INPUT-BOUND log prefix is shared with startup binding; every later
physical result, original source transition, native command and input is checked.
"""
import json
from native_runtime_errors import require_healthy_graphics
from pathlib import Path
from types import SimpleNamespace
from djtt_native_automatic import require
from djtt_native_pending import verify,entry_request
from djtt_native_pending_binding import entry_binding
from djtt_native_hub_cycles import arguments
from djtt_native_hub_data import source_phone_capsule,return_epoch_request
from djtt_native_visit_audit import replay_visit
from djtt_native_appearance_audit import returned_profile
from djtt_native_manual_hub import native_save_quit_seen
from djtt_native_map_projection import projected_venues,POLICY_HASH as MAP_POLICY
from djtt_native_return_completion import complete as complete_return,POLICY as RETURN_POLICY
from djtt_results_presentation import replay as replay_result,service as results_service
from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_story_capture import read_capture
from djtt_hub import snapshot
from djtt_crew_health import mounted_source
import djtt_campaign_prototype_native as native

POLICY='djtt-native-pending-jervis-actual-loss-native-save-1'


CONTROLLED75="djtt-native-controlled-required75-win-native-save-1"

def audit(root,*,policy=POLICY,verifier=verify,entry_builder=entry_request,controlled_75_win=False):
    require(type(controlled_75_win)is bool and (not controlled_75_win or policy==CONTROLLED75),
        "pending controlled winning return policy differs")
    root=Path(root);load=lambda name:json.loads((root/name).read_text())
    saved=load('session.json');source=load('source.json');boundary=load('startup-boundary.json')
    require_healthy_graphics(saved['log'])
    require(saved['schema']==policy and saved['phase']=='done'and not saved['campaign_published']
        and saved['startup_boundary']==boundary and boundary['zero_results_at_boundary']is True
        and boundary['input_bound_elapsed']+3<=boundary['elapsed']<saved['elapsed'],
        'pending actual-result startup boundary differs')
    binding=entry_binding(root,saved,source,policy=policy,log_end=boundary['log_end'],verifier=verifier,entry_builder=entry_builder,controlled_ko=controlled_75_win)
    require(boundary['initialization']==binding['physical_initialization'],
        'pending actual-result initial observation differs')
    require({p.name for p in(root/'session').iterdir()}=={'plan-0001.txt','match-0001-initial.bin','match-0001-result.bin','match-0001-summary.bin'}
        and len(saved['events'])==len(saved['results'])==len(saved['returns'])==1 and saved['actions']==[],
        'pending actual-result physical/source frontier differs')
    cp,plan,packed,origin=verifier(Path(source['pending_source']));who=origin['protected_source']['fighter'];profile=who['native_profile_index']
    args=arguments(SimpleNamespace(arguments=Path(origin['arguments'])),root);args.data_root=root/'data';args.pause_on_initialization=False
    services=native.services_for(args)
    if controlled_75_win:require(cp.sequence==75 and saved.get('outcome_policy')=='djtt-controlled-native-health-state24-1'and saved.get('human_wins')==0 and saved.get('combat_scoring_qualified')is False,'controlled winning return ancestry/classification differs')
    expected,*_=native.configuration_for(args,cp,cp,services,mounted_source(root/'data/extracted'))
    expected.update(native_pending_entry=policy,native_pending_fork=digest(json_bytes(origin)),
        native_map_projection=MAP_POLICY,native_input_policy='native-typed-port-snapshot-and-rebind-1',
        native_return_completion=RETURN_POLICY,menu_policy=policy,
        frontend='Original native profile-only loading and required fight, then the first genuine source hub/native phone/SaveQuit.')
    if controlled_75_win:expected.update(native_controlled_outcome='djtt-controlled-native-health-state24-1',human_combat_qualified=False)
    require(load('configuration.json')==expected,'pending actual-result configuration differs')
    raw=(root/'session/match-0001-result.bin').read_bytes();summary=(root/'session/match-0001-summary.bin').read_bytes()
    physical=read_capture(raw)
    winner_mask,loser_mask=(1,2)if controlled_75_win else(2,1)
    require((physical['winners'],physical['losers'])==(winner_mask,loser_mask)
        and physical['step']>binding['physical_initialization']['step'],'pending result is not the later actual loss')
    done,receipt=services.complete(cp,raw,summary,plan)
    require(receipt['won']is controlled_75_win and saved['events']==[native.event_record(1,cp,done,receipt,raw,binding['physical_initialization'])]
        and(root/'provisional/0001-before.json').read_bytes()==encode(cp)
        and(root/'provisional/0001-complete.json').read_bytes()==encode(done)
        and(root/'provisional/0001-receipt.json').read_bytes()==json_bytes(receipt),
        'pending original physical-result settlement differs')
    try:services.complete(done,raw,summary,plan)
    except ValueError:pass
    else:raise ValueError('pending physical result was consumed twice')
    result_token=replay_result(root,cp,done,receipt,results_service(services),1,raw,saved['log'],saved['results'][0])
    completed,stop,completion,post=complete_return(root,services,done,receipt,1,saved['actions'],saved['log'],scene_only_events=args.scene_only_events)
    folder=root/'epochs/0001'
    require({p.name for p in folder.iterdir()}=={'return-checkpoint.json','return-completion.json','returned-hub.json',
        'returned-source.json','returned-capsule.txt','return.txt','manual-return-replay.json'}|({'test-ko-request.txt'}if controlled_75_win else set())
        and not(root/'hub-before.json').exists()and not(root/'capsule.txt').exists()
        and not(root/'selected-before.json').exists(),'pending entry manufactured an initial Map/source hub')
    require(not post and completed.phase=='complete'and stop==saved['stop_reason']
        and(folder/'return-checkpoint.json').read_bytes()==encode(completed)
        and(folder/'return-completion.json').read_bytes()==json_bytes(completion),
        'pending loss did not complete at its first actual source hub')
    hub=snapshot(completed,services,retail_venues=True);asset=load('asset-proof.json')
    cap,view=source_phone_capsule(hub,services,profile,projected_venues(hub,services),asset)
    require((folder/'returned-hub.json').read_bytes()==hub.encode()
        and(folder/'returned-source.json').read_bytes()==json_bytes(view)
        and(folder/'returned-capsule.txt').read_bytes()==cap,'pending first source hub/capsule differs')
    token=(root/'entry.txt').read_bytes().splitlines()[1].decode()
    wire=return_epoch_request(token,1,digest(packed),digest(raw),digest(summary),digest(cap))
    require((folder/'return.txt').read_bytes()==wire and(root/'return.txt').read_bytes()==wire,
        'pending first native return request differs')
    returned=saved['returns'][0];close=saved['manual_native_return']
    require(returned['serial']==1 and returned['request_sha256']==digest(wire)
        and returned['returned_hub_sha256']==digest(hub.encode())and close is not None
        and close['log_start']==close['return_marker']['log_end']and close['native_crib']is not None
        and close['native_crib']==returned['native_crib']and close['finish_elapsed']<saved['elapsed'],
        'pending actual native Crib/save boundary differs')
    following,visit=replay_visit(hub,services,view,saved['log'],close['log_start'],close['log_end'],
        root/'return-visits/0001',require_map=False,return_entry=True,result_cleanup=True)
    require((folder/'manual-return-replay.json').read_bytes()==json_bytes(visit)
        and visit['sync']==close['phone_sync']and(root/'final-hub.json').read_bytes()==following.encode(),
        'pending returned phone/SaveQuit source replay differs')
    expected_return=f'[DJTT-NATIVE-HUB] RETURN serial=1 from={token} to={digest(hub.encode())} capsule={digest(cap)} result={digest(raw)} summary={digest(summary)}'
    all_lines=[];entries=[];direct=[];returns=[];captures=[];summaries=[];calls=[];bounds=[];offset=0
    with Path(saved['log']).open('rb')as stream:
        for line in stream:
            offset+=len(line);text=line.decode('ascii','replace').strip();all_lines.append(text)
            require(not text.startswith(('[DJTT-NATIVE-HUB-REFUSE]','[DJTT-PLAN-REFUSE]','[DJTT-NATIVE-HUB] loaded ',
                '[DJTT-NATIVE-HUB] SELECT ','[DJTT-NATIVE-HUB] LAUNCH ','[DJTT-NATIVE-HUB] AUTOMATIC ')),
                'pending result created another hub/Map/fight or refused')
            if text.startswith('[DJTT-NATIVE-ENTRY] '):entries.append(text)
            if text.startswith('[FE-INJECT-DIRECT] '):direct.append(text[len('[FE-INJECT-DIRECT] '):])
            if text.startswith('[DJTT-NATIVE-HUB] RETURN serial='):returns.append(dict(text=text,log_end=offset))
            if text.startswith('[DJTT-NATIVE-HUB] INPUT-BOUND '):bounds.append(dict(text=text,log_end=offset))
            if text.startswith('[DJTT-STORY-CAPTURE] '):captures.append(dict(text=text,log_end=offset))
            if text.startswith('[DJTT-SUMMARY-CAPTURE] '):summaries.append(text)
            if offset>close['log_start']and text.startswith('[FUNCCALL] '):calls.append(text[11:])
    capture_line=f'[DJTT-STORY-CAPTURE] result={physical["code"]} winners={winner_mask} losers={loser_mask} step={physical["step"]} bytes=20416 io_error=0; private raw evidence'
    require(len(captures)==1 and captures[0]['text']==capture_line
        and boundary['log_end']<captures[0]['log_end']<close['log_start']
        and summaries==['[DJTT-SUMMARY-CAPTURE] bytes=2640 io_error=0; original native counters/snapshot, read-only']
        and len(bounds)==1 and bounds[0]['log_end']==boundary['log_end'],
        'pending result or input capture log differs from physical bytes')
    require(entries==binding['original_entry_tags']+[f'[DJTT-NATIVE-ENTRY] COMPLETE serial=1 from={token} to={digest(hub.encode())}; first actual source hub']
        and returns==[dict(text=expected_return,log_end=close['log_start'])]and close['return_marker']==returns[0],
        'pending first actual source-hub transition marker differs')
    commands=binding['original_commands']+['Battle.EndUserIDThumbCtrl()',f'MemCard.SetCurrentUserIndex({profile},0)',
        'Controller.ControllerSetup(-1,0,99,0)','Controller.ControllerSetup(0,0,99,0)','Game.StartStoryMode(0,0)']
    require(direct==commands and native_save_quit_seen(calls)
        and sum(x.startswith('[FUNCCALL] MemCard.Save(')for x in all_lines)==1
        and not any(x.startswith('[FUNCCALL] Game.StartGame(')for x in all_lines),
        'pending native command/save ledger differs')
    portrait=returned_profile(all_lines,profile,serial=1)
    require({p.name for p in(root/'ui-input').iterdir()}=={result_token+'.press'}
        and(root/'ui-input'/(result_token+'.press')).read_bytes()==f'DJTI1\n{result_token}\n'.encode()
        and {p.name for p in(root/'scene-acks').iterdir()}=={result_token+'.ack'},
        'pending single-result UI contains missing or extra actions')
    qa=saved.get('return_qa')
    require(qa is not None and qa['phase']=='done'and all(close['start_elapsed']<=p['elapsed']<saved['elapsed']
        and p['key']in('up','down','left','right','a','b')for p in qa['pulses'])
        and(root/'live-pad.txt').read_bytes()==''.join(p['key']+':180\n'for p in qa['pulses']).encode(),
        'pending returned-menu QA input overlaps combat or another action')
    env=saved['identity']['environment']
    needed=dict(RECOMP_DJTT_NATIVE_RETURN=str(root/'return.txt'),RECOMP_DJTT_NATIVE_HUB_NEXT=str(root/'next-capsule.txt'),
        RECOMP_DJTT_NATIVE_RESULT_CLEANUP='1',RECOMP_DJTT_NATIVE_REFRESH=str(root/'refresh.txt'),
        RECOMP_DJTT_NATIVE_REFRESH_CAPSULE=str(root/'refresh-capsule.txt'),RECOMP_DJTT_SCENE_ACK_DIR=str(root/'scene-acks'),
        RECOMP_DJTT_UI_INPUT_DIR=str(root/'ui-input'),RECOMP_PAD_LIVE=str(root/'live-pad.txt'),RECOMP_PAD_SCRIPT_FORMAT='seconds')
    require(all(env.get(k)==v for k,v in needed.items()),'pending returned native environment differs')
    acceptance=dict(schema=policy,startup=binding,startup_boundary=boundary,actual_map_selections=0,ordinary_initial_source_hubs=0,
        actual_losses=1,new_wins=0,new_credits=0,source_results=1,duplicate_settlement_refused=True,
        native_crib_returns=1,native_result_portrait=portrait,returned_phone=visit,native_save_quit=True,
        native_saves_restored=True,source_slot_unchanged=True,campaign_published=False,
        first_hub_sha256=digest(hub.encode()),final_hub_sha256=digest(following.encode()),
        scope='One actual passive Jervis loss from a fork of a genuinely observed pending checkpoint, followed by its first source hub, native phone/read/SaveQuit and restored saves. No initial Map/hub, win, campaign publication or canonical app resume is claimed.')

    if controlled_75_win:
        from djtt_test_ko_audit import intervention
        proof=intervention(root,1,plan,packed,saved['log'])
        require(env.get('RECOMP_DJTT_TEST_KO')=='1'and env.get('RECOMP_DJTT_TEST_KO_REQUEST')==str(root/'ko-request.txt')
            and env.get('RECOMP_DJTT_TEST_KO_EVIDENCE')==str(root)and 'RECOMP_DJTT_TEST_KO_STOCK'not in env,
            'controlled winning return runtime scope differs')
        acceptance.update(actual_losses=0,new_wins=0,simulated_native_wins=1,human_wins=0,
            carried_simulated_wins=1,combat_scoring_qualified=False,intervention=proof,
            cash=saved['events'][0]['cash'],dp=saved['events'][0]['dp'],
            scope='One induced original native required75 win from serialized TEST ancestry, original source settlement, first genuine hub and native phone/SaveQuit. No human win, authentic scoring or owner publication is claimed.')
    return acceptance
