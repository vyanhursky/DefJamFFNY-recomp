"""Independent three-round physical/source/Crib replay with induced-win labels."""
import json,re
from pathlib import Path
from types import SimpleNamespace
from campaign_slots import CampaignSlots
from native_runtime_errors import require_healthy_graphics
from djtt_native_automatic import require
from djtt_native_automatic_probe import initial_map
from djtt_native_compound_controlled import POLICY,CompoundProbe
from djtt_native_compound_next import admission,request,POLICY as ROUND
from djtt_native_hub_cycles import arguments
from djtt_campaign_plan import plan_bytes,read_initial
from djtt_story_campaign import digest,json_bytes,read_checkpoint
from djtt_story_checkpoint import encode
from djtt_story_capture import read_capture
from djtt_test_ko import POLICY as KO_POLICY
from djtt_test_ko_audit import intervention
from djtt_results_presentation import replay as replay_result,service as results_service
from djtt_native_return_completion import complete
from djtt_native_hub_data import source_phone_capsule,return_epoch_request
from djtt_native_map_projection import projected_venues
from djtt_native_visit_audit import replay_visit
from djtt_native_manual_hub import native_save_quit_seen
from djtt_native_appearance_audit import bound_profile,controller_ids
from djtt_native_commands import with_input_bootstrap,CONTROLLER_RETURN,menu_opponent
from djtt_hub import snapshot
import djtt_campaign_prototype_native as native


def compound_portraits(lines,profile,*,count=3,cold_serials=(1,)):
    require(type(count)is int and 2<=count<=100 and isinstance(cold_serials,tuple)
        and all(type(i)is int and 1<=i<=count for i in cold_serials)
        and tuple(sorted(set(cold_serials)))==cold_serials and cold_serials and cold_serials[0]==1,
        "native round portrait family differs")
    # Original cold Crib departure executes C1D70's second invalidation.
    # Warm main-menu bridges have no departing Crib destructor; their selected
    # loaded body is separately proved byte-for-byte across parent/shell/actor.
    caches=[];portraits=[]
    for line in lines:
        if line.startswith('[DJTT-NATIVE-HUB] KEEP-PROFILE-CACHE '):
            m=re.fullmatch(r'\[DJTT-NATIVE-HUB\] KEEP-PROFILE-CACHE serial=([1-9][0-9]*) profile=([0-3]) caller=([0-9a-f]{8}) mask=([1-3]); retain loaded selected profile only',line)
            require(m is not None and int(m[1])==len(portraits)+1 and int(m[2])==profile,'compound cache epoch/profile differs')
            caches.append((int(m[3],16),int(m[4])))
        if line.startswith('[DJTT-NATIVE-PORTRAIT] '):
            expected=[(0x1ec84,1),(0xc1daa,3)]if len(portraits)+1 in cold_serials else[(0x1ec84,1)]
            require(caches==expected,'compound original cold/warm cache frontier differs')
            m=re.fullmatch(r'\[DJTT-NATIVE-PORTRAIT\] controllers=([0-9a-f]{8}),([0-9a-f]{8}),([0-9a-f]{8}),([0-9a-f]{8}) profile=([0-3]) loaded=([0-9]+) photo=([0-9]+); original portrait factory',line)
            require(m is not None and int(m[1],16)!=0 and int(m[5])==profile and m[6]=='1'and m[7]=='1','compound selected profile lacks its original portrait')
            portraits.append(dict(serial=len(portraits)+1,profile=profile,selected_loaded_cache_retained=len(caches),
                original_portrait_controllers=[int(m[i],16)for i in range(1,5)]));caches=[]
    require(len(portraits)==count and not caches,'compound original portrait frontier differs')
    return portraits


def audit(root,argument_file):
    root=Path(root);load=lambda name:json.loads((root/name).read_text());s=load('session.json');source=load('source-slot.json')
    require_healthy_graphics(s['log'])
    require(s['schema']==POLICY and s['phase']=='done'and s['save_ok']and not s['runtime_faults']and not s['controller_error']
        and s['source_slot_unchanged']and s['stock_unchanged']and s['campaign_published']is False
        and s['outcome_policy']==KO_POLICY and s['human_wins']==0 and s['combat_scoring_qualified']is False,
        'controlled compound run did not close/restored or its classification differs')
    require(len(s['events'])==len(s['results'])==len(s['releases'])==3 and len(s['returns'])==1
        and len(s['automatic_events'])==2 and set(s['initializations'])=={'1','2','3'},'compound native outcome frontier differs')
    args=CompoundProbe.configure_arguments(arguments(SimpleNamespace(arguments=argument_file),root));services=native.services_for(args)
    first=initial_map(root,s,source,services,args,context_class=CompoundProbe,qa_fights=3)
    require(first['actual_map_venue']['source_id']==4,'compound selected a different original destination')
    token=load('epochs/0001/map-admission.json')['hub_sha256'];who=source['fighter'];profile=who['native_profile_index']
    frontier={f'{kind}-{i:04d}{suffix}'for i in(1,2,3)for kind,suffix in[('plan','.txt'),('match','-initial.bin'),('match','-result.bin'),('match','-summary.bin')]}
    require({p.name for p in(root/'session').iterdir()}==frontier,'compound contains an extra native plan/capture')
    proofs=[];lifecycles=[];receipts=[];physical_plans=[];characters={};tokens=[];result_hashes=set()
    for i in(1,2,3):
        cp=read_checkpoint(root/f'provisional/{i:04d}-before.json');plan=services.plan(cp,i);physical_plans.append(plan)
        require(cp.sequence==6 and plan['compound']['stage']==i-1 and plan['compound']['stage_count']==3
            and plan['venue']==8 and plan['presentation']['native_match_type']==5,'compound original stage/native arena differs')
        packed=(root/f'session/plan-{i:04d}.txt').read_bytes();initial=read_initial((root/f'session/match-{i:04d}-initial.bin').read_bytes(),plan)
        require(initial==s['initializations'][str(i)],'compound actual actor initialization differs')
        receipt=intervention(root,i,plan,packed,s['log']);receipts.append(receipt)
        raw=(root/f'session/match-{i:04d}-result.bin').read_bytes();summary=(root/f'session/match-{i:04d}-summary.bin').read_bytes();result_hashes.add(digest(raw))
        done,settled=services.complete(cp,raw,summary,plan)
        require(settled['won']is True and settled['terminal']is(i==3)
            and s['events'][i-1]==native.event_record(i,cp,done,settled,raw,initial)
            and(root/f'provisional/{i:04d}-complete.json').read_bytes()==encode(done)
            and(root/f'provisional/{i:04d}-receipt.json').read_bytes()==json_bytes(settled),'compound native/source winning settlement differs')
        try:services.complete(done,raw,summary,plan)
        except ValueError:pass
        else:raise ValueError('compound duplicate winning settlement accepted')
        tokens.append(replay_result(root,cp,done,settled,results_service(services),i,raw,s['log'],s['results'][i-1]))
        path=lambda stage,kind:root/f'native-appearance-{i:04d}-{stage}-{kind}.bin'
        characters[str(i)]=bound_profile(path('typed','setup').read_bytes(),path('actor','setup').read_bytes(),path('typed','profile').read_bytes(),path('actor','profile').read_bytes(),profile,who['name'])
        controller_ids(path('before-controller-ids','setup').read_bytes(),path('controller-ids','setup').read_bytes(),path('before-controller-ids','profile').read_bytes(),path('controller-ids','profile').read_bytes(),who)
        if i<3:
            child,next_plan,proof=admission(root,services,i,s['actions'],s['results'][:i],s['events'][:i],s['log'],profile)
            proof['token']=token;encoded=json_bytes(proof);proofs.append(proof)
            hashes={k:proof[k]for k in('parent_plan','result','summary','receipt','checkpoint','plan')};hashes.update(token=token,proof=digest(encoded))
            wire=request(profile=profile,parent=i,stage=i-1,next_stage=i,stage_count=3,lineup=proof['lineup_sha256'],**hashes);folder=root/f'epochs/{i+1:04d}'
            require((folder/'automatic-proof.json').read_bytes()==encoded and(folder/'automatic-request.txt').read_bytes()==wire
                and(folder/'automatic-checkpoint.json').read_bytes()==encode(child),'compound round transport/proof differs')
            release=load(f'epochs/{i+1:04d}/launch.json')
            require(release==s['automatic_events'][i-1]==s['releases'][i]and release['serial']==i+1 and release['parent']==i
                and release['request_sha256']==digest(wire)and release['proof_sha256']==digest(encoded)
                and release['checkpoint']==proof['checkpoint']and release['plan_sha256']==proof['plan'],'compound round release ledger differs')
            req=digest(wire);tag=f'[DJTT-NATIVE-HUB] AUTOMATIC parent={i} serial={i+1} event=6 token={token} profile={profile} request={req} proof={digest(encoded)} checkpoint={proof["checkpoint"]} plan={proof["plan"]}'
            lifecycles += [f'[DJTT-NATIVE-HUB] AUTOMATIC-CLEANUP serial={i} controllers=0; original Battle.EndUserIDThumbCtrl',
                f'[DJTT-NATIVE-HUB] AUTOMATIC-EXIT parent={i} request={req}; original main-menu lifecycle bridge',
                f'[DJTT-NATIVE-HUB] AUTOMATIC-SHELL parent={i} request={req}; original main-menu frontend observed',tag]
        else:last=(cp,plan,done,settled,raw,summary)
    require(len(result_hashes)==3 and len({p['lineup_sha256']for p in proofs})==1
        and {p.name for p in root.glob('test-ko-*.json')}=={f'test-ko-{i:04d}.json'for i in(1,2,3)},'compound reused an outcome or changed its resolved lineup')
    cp,plan,done,settled,raw,summary=last
    completed,stop,completion,post=complete(root,services,done,settled,3,s['actions'],s['log'],scene_only_events=args.scene_only_events)
    folder=root/'epochs/0003';require(not post and completed.phase=='complete'and stop.get('hub_ready')and stop['snapshot_sha256']==s['returns'][0]['returned_hub_sha256']
        and(folder/'return-checkpoint.json').read_bytes()==encode(completed)and(folder/'return-completion.json').read_bytes()==json_bytes(completion),'compound did not reach its genuine terminal source hub')
    hub=snapshot(completed,services,retail_venues=True);cap,view=source_phone_capsule(hub,services,profile,projected_venues(hub,services),load('asset-proof.json'))
    require((folder/'returned-hub.json').read_bytes()==hub.encode()and(folder/'returned-capsule.txt').read_bytes()==cap,'compound returned capsule differs')
    returned_wire=return_epoch_request(token,3,digest((root/'session/plan-0003.txt').read_bytes()),digest(raw),digest(summary),digest(cap))
    require((folder/'return.txt').read_bytes()==returned_wire and s['returns'][0]['serial']==3
        and s['returns'][0]['request_sha256']==digest(returned_wire),'compound returned epoch differs')
    close=s['manual_native_return'];require(close and close['native_crib']==s['returns'][0]['native_crib']and close['finish_elapsed']<s['elapsed'],'compound native Crib/save boundary differs')
    following,visit=replay_visit(hub,services,view,s['log'],close['log_start'],close['log_end'],root/'return-visits/0003',require_map=False,return_entry=True,result_cleanup=True)
    require((folder/'manual-return-replay.json').read_bytes()==json_bytes(visit)and close['phone_sync']==visit['sync']
        and(root/'final-hub.json').read_bytes()==following.encode(),'compound returned phone/save replay differs')
    all_lines=[];direct=[];lifecycle=[];bound=[];selections=[];returns=[];offset=0
    with open(s['log'],'rb')as stream:
        for line in stream:
            offset+=len(line);text=line.decode('ascii','replace').strip();all_lines.append(text)
            require(not text.startswith(('[DJTT-NATIVE-HUB-REFUSE]','[DJTT-PLAN-REFUSE]','[DJTT-TEST-KO-REFUSE]')),'compound native runtime refused')
            if text.startswith('[FE-INJECT-DIRECT] '):direct.append(text[len('[FE-INJECT-DIRECT] '):])
            if text.startswith(('[DJTT-NATIVE-HUB] AUTOMATIC-CLEANUP ','[DJTT-NATIVE-HUB] AUTOMATIC-EXIT ','[DJTT-NATIVE-HUB] AUTOMATIC-SHELL ','[DJTT-NATIVE-HUB] AUTOMATIC ')):lifecycle.append(text)
            if text.startswith('[DJTT-NATIVE-HUB] INPUT-BOUND '):bound.append(text)
            if text.startswith('[DJTT-NATIVE-HUB] SELECT '):selections.append(text)
            if text.startswith('[DJTT-NATIVE-HUB] RETURN serial='):returns.append(dict(text=text,log_end=offset))
    expected_return=f'[DJTT-NATIVE-HUB] RETURN serial=3 from={token} to={digest(hub.encode())} capsule={digest(cap)} result={digest(raw)} summary={digest(summary)}'
    require(lifecycle==lifecycles and len(selections)==1 and len(bound)==3
        and all(re.fullmatch(r'\[DJTT-NATIVE-HUB\] INPUT-BOUND serial='+str(i)+r' port=0 device=[0-9a-f]{8} original=0001fc10 rebuilt=[01] metadata-restored=1',tag)for i,tag in enumerate(bound,1))
        and returns==[dict(text=expected_return,log_end=close['log_start'])]and close['return_marker']==returns[0], 'compound native lifecycle/input/return trace differs')
    wanted=[]
    for i,p in enumerate(physical_plans,1):
        opponent=menu_opponent(p,full_campaign=True)
        wanted+=with_input_bootstrap(['Game.StartBattleMode()','Game.ResetMatchData()','Game.SetMatchRules(0)',f'MemCard.SetBMCurrentUserIndex(0,{profile})','Game.StartGame()',f'Game.ChooseVenue({p["venue"]})','Game.SetMatchType(0)','Controller.ControllerSetup(0,0,99,0)',f'Controller.ControllerSetup(1,-1,{opponent},1)'])+list(CONTROLLER_RETURN)
        if i<3:wanted+=['Battle.EndUserIDThumbCtrl()','Game.StartMainMenu(3)']
    wanted+=['Battle.EndUserIDThumbCtrl()',f'MemCard.SetCurrentUserIndex({profile},0)','Controller.ControllerSetup(-1,0,99,0)','Controller.ControllerSetup(0,0,99,0)','Game.StartStoryMode(0,0)']
    require(direct==wanted and sum(t.startswith('[FUNCCALL] MemCard.Save(')for t in all_lines)==1
        and native_save_quit_seen([t[11:]for t in all_lines if t.startswith('[FUNCCALL] ')])and not any(t.startswith('[FUNCCALL] Game.StartGame(')for t in all_lines),'compound original commands/save trace differs')
    for i in(2,3):
        raw_profile=lambda stage:(root/f'native-appearance-{i:04d}-{stage}-profile.bin').read_bytes()
        parent=raw_profile('automatic-parent');shell=raw_profile('automatic-shell');actor=raw_profile('actor')
        require(len(parent)==len(shell)==len(actor)==0x5950 and parent[0xc:]==shell[0xc:]==actor[0xc:]
            and parent[:8]==shell[:8]and parent[9:0xc]==shell[9:0xc]and parent[8]==shell[8]==1,'compound warm bridge changed selected profile/body')
    expected_inputs={}
    from djtt_comic_presentation import scroll_requests
    import djtt_campaign_frontend as frontend
    require(all(a['after_match']in(0,1,2)for a in s['actions']),'compound has an orphaned scene action')
    for parent,proof in enumerate(proofs,1):require([a['action']for a in s['actions']if a['after_match']==parent]==proof['scene_actions'],'compound source scene order differs')
    for action in s['actions']:
        path=frontend.directory(root,action['after_match'],transaction_id=action.get('transaction_id'),scene_only=action.get('scene_only',False),crew_selection=False,actor_selection=False)
        for page in json.loads((path/'action.json').read_text())['pages']:
            expected_inputs[page['token']+'.press']=f'DJTI1\n{page["token"]}\n'.encode()
            if args.source_dialogue_scroll:expected_inputs.update(scroll_requests(page))
    for token in tokens:expected_inputs[token+'.press']=f'DJTI1\n{token}\n'.encode()
    require({p.name:p.read_bytes()for p in(root/'ui-input').iterdir()}==expected_inputs,'compound UI acknowledgement/input ledger differs')
    qa=s['return_qa'];require(qa['phase']=='done'and all(close['start_elapsed']<=p['elapsed']<s['elapsed']for p in qa['pulses']),'compound returned-menu QA overlaps combat')
    env=s['identity']['environment'];require(env.get('RECOMP_DJTT_NATIVE_COMPOUND_NEXT')==env.get('RECOMP_DJTT_TEST_KO')=='1'
        and env.get('RECOMP_DJTT_TEST_KO_REQUEST')==str(root/'ko-request.txt')and env.get('RECOMP_DJTT_TEST_KO_EVIDENCE')==str(root)
        and env.get('RECOMP_DJTT_TEST_KO_STOCK')is None,'compound controlled runtime environment differs')
    before=CampaignSlots(source['library']).load('djtt',source['slot']);require(before['commit']==source['commit']and digest(before['checkpoint'])==source['checkpoint_sha256'],'compound changed source campaign')
    return dict(schema=POLICY,automatic_policy=ROUND,outcome_policy=KO_POLICY,simulated_native_wins=3,human_wins=0,
        combat_scoring_qualified=False,actual_map_selections=1,winning_round_transitions=2,initial_source_admission=first,
        interventions=receipts,source_round_proofs=proofs,selected_native_character=characters,
        native_result_portraits=compound_portraits(all_lines,profile),native_lifecycle=lifecycle,original_commands=direct,
        returned_phone=visit,native_save_quit=True,native_saves_restored=True,final_hub_sha256=digest(following.encode()),
        campaign_published=False,new_permanent_credits=0,duplicate_settlement_refused=True,
        scope='Three induced original native KOs, original SE6 lineup/stage/carry/pages/rewards, two original lifecycle bridges and native Crib/phone/SaveQuit. No natural combat/scoring or permanent campaign publication is qualified.')
