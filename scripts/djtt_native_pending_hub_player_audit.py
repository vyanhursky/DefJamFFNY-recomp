"""Independent natural pending70/75 first-Hub/SaveQuit audit, never KO evidence."""
import json
import re
from pathlib import Path
from campaign_native_pending import verify_source
from djtt_native_automatic import require
from djtt_native_pending_binding import entry_binding
from djtt_native_pending_hub_player import POLICY,STARTUP,configured_arguments,configuration,validate_input,first_hub_frontier
from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_campaign_plan import plan_bytes,read_initial
from djtt_results_presentation import replay as replay_result,service as results_service
from djtt_native_return_completion import complete
from djtt_native_story_next import admission,request
from djtt_native_appearance_audit import bound_profile,controller_ids
from djtt_native_commands import with_input_bootstrap,CONTROLLER_RETURN,menu_opponent_commands
from djtt_native_hub_data import source_phone_capsule,return_epoch_request
from djtt_native_map_projection import projected_venues
from djtt_native_visit_audit import replay_visit
from djtt_native_manual_hub import native_save_quit_seen
from djtt_native_compound_controlled_audit import compound_portraits
from djtt_native_covered_loop import cover_observations
from djtt_hub import snapshot
from djtt_story_capture import read_capture
from native_runtime_errors import require_healthy_graphics
import djtt_campaign_prototype_native as native


def audit(root):
    root=Path(root);load=lambda name:json.loads((root/name).read_text())
    saved=load('session.json');source=load('source.json');declaration=load('player-session.json')
    from djtt_test_ko import require_natural_outcome_environment,require_natural_outcome_log
    require_natural_outcome_environment(saved.get('identity',{}).get('environment',{}))
    if saved.get('log'):require_natural_outcome_log(saved['log'])
    require(saved.get('phase')=='done' and saved.get('save_ok')is True and not saved.get('runtime_faults')
        and not saved.get('controller_error') and saved.get('source_slot_unchanged')is True and saved.get('stock_unchanged')is True,
        'natural pending first-hub did not close/restored: '+str(saved.get('controller_error')or saved.get('phase')))
    check=declaration['startup_check'];assisted=declaration['assisted'];policy=STARTUP if check else POLICY
    require(type(check)is bool and type(assisted)is bool and declaration['policy']==policy
        and saved['schema']==policy and saved['campaign_published']is False
        and saved['natural_pending_first_hub']is True and saved['human_playtest']is True
        and saved['assisted']==assisted and saved['maximum_physical_results']==2,
        'natural pending first-hub declaration differs')
    boundary=load('startup-boundary.json')
    require(saved['startup_boundary']==boundary and boundary['zero_results_at_boundary']is True
        and boundary['input_bound_elapsed']+3<=boundary['elapsed']<=saved['elapsed'],
        'natural pending actual input boundary differs')
    binding=entry_binding(root,saved,source,policy=policy,log_end=boundary['log_end'],verifier=verify_source,
        player=True,assisted=assisted,startup_check=check,player_input_validator=validate_input)
    require_healthy_graphics(saved['log'])
    require(binding['physical_initialization']==boundary['initialization'] and not(root/'live-pad.txt').read_bytes()
        and not list((root/'ui-input').iterdir()) and not saved['pulses'] and saved.get('return_qa')is None
        and not list(root.glob('test-ko-*')) and not(root/'ko-request.txt').exists(),
        'natural pending first-hub contains scripted UI/combat or an intervention')
    cp,first,packed,origin=verify_source(Path(source['pending_source']));who=origin['protected_source']['fighter'];profile=who['native_profile_index']
    require(cp.sequence==70 and profile==2 and declaration['source_fork_sha256']==digest(json_bytes(origin)),
        'natural pending first-hub source/fighter differs')
    args=configured_arguments(origin,root,assisted=assisted,startup_check=check);services=native.services_for(args)
    require(load('configuration.json')==configuration(root,cp,services,args,origin,policy),
        'natural pending first-hub configuration differs')
    needed=dict(RECOMP_DJTT_NATIVE_AUTOMATIC=str(root/'automatic.txt'),RECOMP_DJTT_NATIVE_AUTOMATIC_PROOF=str(root/'automatic-proof.json'),
        RECOMP_DJTT_NATIVE_RESULT_CLEANUP='1',RECOMP_DJTT_SCENE_ACK_DIR=str(root/'scene-acks'),RECOMP_DJTT_UI_INPUT_DIR=str(root/'ui-input'),
        RECOMP_PAD_LIVE=str(root/'live-pad.txt'),RECOMP_PAD_SCRIPT_FORMAT='seconds',RECOMP_DJTT_NATIVE_RETURN=str(root/'return.txt'),
        RECOMP_DJTT_NATIVE_HUB_NEXT=str(root/'next-capsule.txt'),RECOMP_DJTT_NATIVE_REFRESH=str(root/'refresh.txt'),
        RECOMP_DJTT_NATIVE_REFRESH_CAPSULE=str(root/'refresh-capsule.txt'))
    require(all(saved['identity']['environment'].get(k)==v for k,v in needed.items())
        and not(root/'hub-before.json').exists() and not(root/'capsule.txt').exists(),
        'natural pending first-hub environment or invented initial hub differs')
    if check:
        require(not saved['events'] and not saved['results'] and not saved['actions'] and not saved['automatic_events']
            and not saved['initializations'] and not saved['returns'] and saved['manual_native_return']is None
            and not list((root/'scene-acks').iterdir()) and not(root/'automatic.txt').exists()
            and {p.name for p in(root/'session').iterdir()}=={'plan-0001.txt','match-0001-initial.bin'},
            'natural first-hub startup crossed an outcome or source action')
        with Path(saved['log']).open()as stream:
            require(not any(line.startswith(('[DJTT-STORY-CAPTURE]','[DJTT-SUMMARY-CAPTURE]','[DJTT-NATIVE-HUB] AUTOMATIC ',
                '[DJTT-NATIVE-HUB] RETURN ','[FUNCCALL] MemCard.Save('))for line in stream),'natural startup crossed a result/return/save')
        return dict(schema=STARTUP,startup=binding,source_checkpoint_sha256=first['checkpoint_sha256'],new_results=0,new_wins=0,new_credits=0,
            actual_map_selections=0,ordinary_source_hubs=0,physical_player_input_ready=True,assisted=assisted,
            native_saves_restored=True,campaign_published=False,
            scope='Unattended natural-input startup only. No human play, result, first-hub chain, SaveQuit or application publication qualified.')
    count=first_hub_frontier(saved['events'])
    require(count in(1,2) and len(saved['results'])==len(saved['initializations'])==count
        and len(saved['automatic_events'])==count-1 and len(saved['returns'])==1,
        'natural first-hub physical result frontier differs')
    expected={f'{kind}-{n:04d}{suffix}' for n in range(1,count+1) for kind,suffix in
        [('plan','.txt'),('match','-initial.bin'),('match','-result.bin'),('match','-summary.bin')]}
    require({p.name for p in(root/'session').iterdir()}==expected and {p.name for p in(root/'epochs').iterdir()}=={f'{n:04d}'for n in range(1,count+1)},
        'natural first-hub contains an extra/unfinished physical epoch')
    token=(root/'entry.txt').read_bytes().splitlines()[1].decode();gate='0'*64
    plans=[];physical=[];characters={};results=[];proof=None;wire=None;used=[]
    for n in range(1,count+1):
        require(cp.sequence==(70 if n==1 else 75) and(root/f'provisional/{n:04d}-before.json').read_bytes()==encode(cp),
            'natural first-hub changed original required-event order')
        plan=services.plan(cp,n);plans.append(plan);packet=(root/f'session/plan-{n:04d}.txt').read_bytes()
        require(packet==plan_bytes(plan,gate),'natural first-hub typed plan differs')
        initial=read_initial((root/f'session/match-{n:04d}-initial.bin').read_bytes(),plan)
        require(initial==saved['initializations'][str(n)],'natural first-hub actor initialization differs')
        raw=(root/f'session/match-{n:04d}-result.bin').read_bytes();summary=(root/f'session/match-{n:04d}-summary.bin').read_bytes()
        captured=read_capture(raw);done,receipt=services.complete(cp,raw,summary,plan)
        require((captured['winners'],captured['losers'])in((1,2),(2,1)) and
            saved['events'][n-1]==native.event_record(n,cp,done,receipt,raw,initial)
            and(root/f'provisional/{n:04d}-complete.json').read_bytes()==encode(done)
            and(root/f'provisional/{n:04d}-receipt.json').read_bytes()==json_bytes(receipt),
            'natural first-hub actual result/source settlement differs')
        try:services.complete(done,raw,summary,plan)
        except ValueError:pass
        else:raise ValueError('natural first-hub duplicate settlement accepted')
        results.append(replay_result(root,cp,done,receipt,results_service(services),n,raw,saved['log'],saved['results'][n-1]))
        path=lambda stage,kind:root/f'native-appearance-{n:04d}-{stage}-{kind}.bin'
        characters[str(n)]=bound_profile(path('typed','setup').read_bytes(),path('actor','setup').read_bytes(),
            path('typed','profile').read_bytes(),path('actor','profile').read_bytes(),profile,who['name'])
        controller_ids(path('before-controller-ids','setup').read_bytes(),path('controller-ids','setup').read_bytes(),
            path('before-controller-ids','profile').read_bytes(),path('controller-ids','profile').read_bytes(),who)
        physical.append((cp,done,receipt,raw,summary,captured))
        if n<count:
            require(receipt['won']is True,'natural first-hub cannot continue75 from a Jervis loss')
            cp,next_plan,proof=admission(root,services,n,saved['actions'],saved['results'][:n],saved['events'][:n],saved['log'],profile)
            proof['token']=token;encoded=json_bytes(proof)
            hashes={k:proof[k]for k in('parent_plan','result','summary','receipt','checkpoint','plan')};hashes.update(token=token,proof=digest(encoded))
            wire=request(profile=profile,parent=1,parent_event=70,event=75,**hashes);folder=root/'epochs/0002'
            require((folder/'automatic-proof.json').read_bytes()==encoded and(root/'automatic-proof.json').read_bytes()==encoded
                and(folder/'automatic-request.txt').read_bytes()==wire and(root/'automatic.txt').read_bytes()==wire
                and(folder/'automatic-checkpoint.json').read_bytes()==encode(cp),
                'natural first-hub automatic source/physical proof differs')
            launch=load('epochs/0002/launch.json')
            require(saved['automatic_events']==[launch] and launch['serial']==2 and launch['parent']==1
                and launch['request_sha256']==digest(wire) and launch['proof_sha256']==digest(encoded)
                and launch['checkpoint']==proof['checkpoint'] and launch['plan_sha256']==proof['plan'],
                'natural first-hub automatic release differs')
            used+=proof['scene_actions'];gate=proof['receipt']
    require(count==2 or physical[0][2]['won']is False,'natural first-hub stopped before required75 after Jervis win')
    cp,done,receipt,raw,summary,captured=physical[-1]
    completed,stop,completion,post=complete(root,services,done,receipt,count,saved['actions'],saved['log'],scene_only_events=args.scene_only_events)
    used +=[row['action']for row in post]
    require(used==[row['action']for row in saved['actions']] and completed.phase=='complete' and stop==saved['stop_reason'],
        'natural first-hub has missing/orphaned source scenes')
    folder=root/f'epochs/{count:04d}'
    require((folder/'return-checkpoint.json').read_bytes()==encode(completed) and(folder/'return-completion.json').read_bytes()==json_bytes(completion),
        'natural first-hub return completion differs')
    hub=snapshot(completed,services,retail_venues=True)
    cap,view=source_phone_capsule(hub,services,profile,projected_venues(hub,services),load('asset-proof.json'))
    require((folder/'returned-hub.json').read_bytes()==hub.encode() and(folder/'returned-source.json').read_bytes()==json_bytes(view)
        and(folder/'returned-capsule.txt').read_bytes()==cap,'natural first-hub source capsule differs')
    returned_wire=return_epoch_request(token,count,digest((root/f'session/plan-{count:04d}.txt').read_bytes()),digest(raw),digest(summary),digest(cap))
    row=saved['returns'][0];close=saved['manual_native_return']
    require((folder/'return.txt').read_bytes()==returned_wire and(root/'return.txt').read_bytes()==returned_wire
        and row['serial']==count and row['request_sha256']==digest(returned_wire) and row['returned_hub_sha256']==digest(hub.encode())
        and close and close['native_crib']==row['native_crib'] and close['log_start']==close['return_marker']['log_end']
        and close['finish_elapsed']<saved['elapsed'],'natural first-hub native return boundary differs')
    following,visit=replay_visit(hub,services,view,saved['log'],close['log_start'],close['log_end'],root/f'return-visits/{count:04d}',
        require_map=False,return_entry=True,result_cleanup=True)
    require((folder/'manual-return-replay.json').read_bytes()==json_bytes(visit) and visit['sync']==close['phone_sync']
        and(root/'final-hub.json').read_bytes()==following.encode(),'natural first-hub phone/SaveQuit replay differs')
    require({m['id']for m in view['selected_messages']if m['flag']==2}<={m['id']for m in visit['phone']['read_callbacks']},
        'natural first-hub skipped a forced source message')
    lines=[];direct=[];lifecycle=[];entries=[];returns=[];return_epochs=[];bounds=[];captures=[];summaries=[];offset=0
    with Path(saved['log']).open('rb')as stream:
        for raw_line in stream:
            offset+=len(raw_line);text=raw_line.decode('ascii','replace').strip();lines.append(text)
            require(not text.startswith(('[DJTT-NATIVE-HUB-REFUSE]','[DJTT-PLAN-REFUSE]',
                '[DJTT-NATIVE-HUB] SELECT ','[DJTT-NATIVE-HUB] LAUNCH ','[DJTT-NATIVE-HUB] loaded ')),
                'natural first-hub refused or fabricated an initial Map/hub')
            if text.startswith('[FE-INJECT-DIRECT] '):direct.append(text[len('[FE-INJECT-DIRECT] '):])
            if text.startswith(('[DJTT-NATIVE-HUB] AUTOMATIC-CLEANUP ','[DJTT-NATIVE-HUB] AUTOMATIC-EXIT ',
                '[DJTT-NATIVE-HUB] AUTOMATIC-SHELL ','[DJTT-NATIVE-HUB] AUTOMATIC ')):lifecycle.append(text)
            if text.startswith('[DJTT-NATIVE-ENTRY] '):entries.append(text)
            if text.startswith('[DJTT-NATIVE-HUB] RETURN serial='):returns.append(dict(text=text,log_end=offset))
            if text.startswith('[DJTT-NATIVE-HUB] RETURN-EPOCH '):return_epochs.append(text)
            if text.startswith('[DJTT-NATIVE-HUB] INPUT-BOUND '):bounds.append(dict(text=text,log_end=offset))
            if text.startswith('[DJTT-STORY-CAPTURE] '):captures.append((offset,text))
            if text.startswith('[DJTT-SUMMARY-CAPTURE] '):summaries.append(text)
    expected_lifecycle=[]
    if count==2:
        req=digest(wire);expected_lifecycle=[
            '[DJTT-NATIVE-HUB] AUTOMATIC-CLEANUP serial=1 controllers=0; original Battle.EndUserIDThumbCtrl',
            f'[DJTT-NATIVE-HUB] AUTOMATIC-EXIT parent=1 request={req}; original main-menu lifecycle bridge',
            f'[DJTT-NATIVE-HUB] AUTOMATIC-SHELL parent=1 request={req}; original main-menu frontend observed',
            f'[DJTT-NATIVE-HUB] AUTOMATIC parent=1 serial=2 event=75 token={token} profile={profile} request={req} proof={digest(json_bytes(proof))} checkpoint={proof["checkpoint"]} plan={proof["plan"]}']
        old=(root/'native-appearance-0002-automatic-parent-profile.bin').read_bytes()
        shell=(root/'native-appearance-0002-automatic-shell-profile.bin').read_bytes();actor=(root/'native-appearance-0002-actor-profile.bin').read_bytes()
        require(len(old)==len(shell)==len(actor)==0x5950 and old[0xc:]==shell[0xc:]==actor[0xc:]
            and old[:8]==shell[:8] and old[9:0xc]==shell[9:0xc] and shell[8]in(0,1) and actor[8]==1,
            'natural first-hub bridge changed selected native body')
    expected_entry=(f'[DJTT-NATIVE-ENTRY] COMPLETE-CHAIN serial=2 parent=1 from={token} to={digest(hub.encode())}; first actual source hub' if count==2
        else f'[DJTT-NATIVE-ENTRY] COMPLETE serial=1 from={token} to={digest(hub.encode())}; first actual source hub')
    expected_return=f'[DJTT-NATIVE-HUB] RETURN serial={count} from={token} to={digest(hub.encode())} capsule={digest(cap)} result={digest(raw)} summary={digest(summary)}'
    require(lifecycle==expected_lifecycle and entries==binding['original_entry_tags']+[expected_entry]
        and return_epochs==[f'[DJTT-NATIVE-HUB] RETURN-EPOCH serial={count} request={digest(returned_wire)}']
        and returns==[dict(text=expected_return,log_end=close['log_start'])] and close['return_marker']==returns[0]
        and len(bounds)==count and bounds[0]['log_end']==boundary['log_end']
        and all(re.fullmatch(r'\[DJTT-NATIVE-HUB\] INPUT-BOUND serial='+str(n)+r' port=0 device=[0-9a-f]{8} original=0001fc10 rebuilt=[01] metadata-restored=1',b['text'])
            and int(re.search(r'device=([0-9a-f]{8})',b['text'])[1],16) for n,b in enumerate(bounds,1)),
        'natural first-hub lifecycle/input/return observation differs')
    expected_captures=[f'[DJTT-STORY-CAPTURE] result={p[5]["code"]} winners={p[5]["winners"]} losers={p[5]["losers"]} step={p[5]["step"]} bytes=20416 io_error=0; private raw evidence'for p in physical]
    require([text for _,text in captures]==expected_captures and boundary['log_end']<captures[0][0]
        and captures[-1][0]<close['log_start'] and summaries==['[DJTT-SUMMARY-CAPTURE] bytes=2640 io_error=0; original native counters/snapshot, read-only']*count,
        'natural first-hub result/summary capture frontier differs')
    commands=list(binding['original_commands'])
    if count==2:
        plan=plans[1];commands+=['Battle.EndUserIDThumbCtrl()','Game.StartMainMenu(3)']+with_input_bootstrap([
            'Game.StartBattleMode()','Game.ResetMatchData()','Game.SetMatchRules(0)',f'MemCard.SetBMCurrentUserIndex(0,{profile})','Game.StartGame()',
            f'Game.ChooseVenue({plan["venue"]})','Game.SetMatchType(0)','Controller.ControllerSetup(0,0,99,0)',
            *menu_opponent_commands(plan,full_campaign=True)])+list(CONTROLLER_RETURN)
    commands+=['Battle.EndUserIDThumbCtrl()',f'MemCard.SetCurrentUserIndex({profile},0)','Controller.ControllerSetup(-1,0,99,0)',
        'Controller.ControllerSetup(0,0,99,0)','Game.StartStoryMode(0,0)']
    require(direct==commands and sum(text.startswith('[FUNCCALL] MemCard.Save(')for text in lines)==1
        and not any(text.startswith('[FUNCCALL] Game.StartGame(')for text in lines)
        and native_save_quit_seen([text[11:]for text in lines if text.startswith('[FUNCCALL] ')]),
        'natural first-hub original command/save ledger differs')
    expected_acks=set(results)|{token for action in saved['actions']for token in action['accepted']}
    require({p.name for p in(root/'scene-acks').iterdir()}=={token+'.ack'for token in expected_acks},
        'natural first-hub has missing/orphaned scene/result acknowledgements')
    portraits=compound_portraits(lines,profile,count=count)
    cover=cover_observations(root,saved) if count==2 else None
    wins=sum(p[2]['won']is True for p in physical)
    return dict(schema=POLICY,startup=binding,source_results=count,actual_wins=wins,actual_losses=count-wins,
        actual_map_selections=0,ordinary_initial_source_hubs=0,native_crib_returns=1,duplicate_settlement_refused=True,
        selected_characters=characters,native_result_portraits=portraits,native_transition_cover=cover,
        returned_phone=visit,source_cash=[e['cash']for e in saved['events']],source_dp=[e['dp']for e in saved['events']],
        final_hub_sha256=digest(following.encode()),native_save_quit=True,native_saves_restored=True,
        natural_physical_input=True,assisted=assisted,simulated_native_wins=0,new_permanent_credits=0,campaign_published=False,
        scope='Natural pending70 loss or70win/75result through first source hub, native Crib/phone/SaveQuit. No scripted combat/UI, KO or campaign publication; provisional scoring retained.')
