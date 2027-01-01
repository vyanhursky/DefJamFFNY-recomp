#!/usr/bin/env python3
"""Actual Map loss → source-selected Jervis loss → native Crib/phone/SaveQuit.

One Map choice, two physical fights and one source-confirmed native return.
No supplied outcomes, attacks or wins. Copied publication requires full replay.
"""
import json
import re
from pathlib import Path
from types import SimpleNamespace
from djtt_native_automatic_probe import Probe, audit as startup_audit
from djtt_native_player_session import controller_type
from djtt_native_automatic import admission, require
from djtt_story_campaign import digest, json_bytes, read_checkpoint
from djtt_story_checkpoint import encode
import djtt_campaign_frontend as frontend
import djtt_campaign_prototype_native as native

POLICY='djtt-native-automatic-jervis-loss-save-1'


class LossProbe(Probe):
    policy=POLICY
    startup_only=False
    deadline_seconds=1100
    shot_schedule=('@djtt.native.input-bound(1),3.001,@djtt.native.input-bound(2),2.002,'
        '@game.getmatchsummary(#3,0.004,@getscreeninfo(story/crib#3,8.003')
    @staticmethod
    def configure_arguments(args):
        args.pause_on_initialization=False
        args.stop_after_start=None
        return args



def automatic_portrait(lines,profile,*,serial=2):
    # The automatic bridge leaves a main-menu flow, so there is no old Crib
    # destructor/C1DAA invalidation in this epoch. Preserve the ordinary audit.
    kept=[];portraits=[]
    require(type(serial)is int and 2<=serial<=100,'automatic portrait epoch differs')
    expected=f'[DJTT-NATIVE-HUB] KEEP-PROFILE-CACHE serial={serial} profile={profile} caller=0001ec84 mask=1; retain loaded selected profile only'
    for line in lines:
        if line.startswith('[DJTT-NATIVE-HUB] KEEP-PROFILE-CACHE '):
            require(not portraits,'automatic profile cache changed after portrait creation');kept.append(line)
        if line.startswith('[DJTT-NATIVE-PORTRAIT] '):
            require(kept==[expected],'automatic original portrait preceded its selected-cache handoff')
            m=re.fullmatch(r'\[DJTT-NATIVE-PORTRAIT\] controllers=([0-9a-f]{8}),([0-9a-f]{8}),([0-9a-f]{8}),([0-9a-f]{8}) profile=([0-3]) loaded=([0-9]+) photo=([0-9]+); original portrait factory',line)
            require(m is not None and int(m[1],16)and int(m[5])==profile and m[6]==m[7]=='1',
                'automatic selected profile lacks its original native result portrait')
            portraits.append([int(m[i],16)for i in range(1,5)])
    require(kept==[expected]and len(portraits)==1,'automatic original results portrait/cache frontier differs')
    return dict(profile=profile,selected_loaded_cache_retained=1,
        original_portrait_controllers=portraits[0],old_crib_destructor=False)


def audit(root, argument_file):
    from djtt_native_full_hub_cycles import arguments, qualified_venues
    from djtt_campaign_plan import read_initial
    from djtt_results_presentation import replay as replay_result, service as results_service
    from djtt_story_capture import read_capture
    from djtt_native_return_completion import complete
    from djtt_native_hub_data import source_phone_capsule, return_epoch_request
    from djtt_native_visit_audit import replay_visit
    from djtt_native_manual_hub import native_save_quit_seen
    from djtt_native_appearance_audit import returned_profile
    from djtt_comic_presentation import scroll_requests
    from djtt_hub import snapshot
    root=Path(root)
    prefix=startup_audit(root,argument_file,context_class=LossProbe,completed_loss=True)
    saved=json.loads((root/'session.json').read_text());source=json.loads((root/'source-slot.json').read_text())
    args=arguments(SimpleNamespace(arguments=argument_file),root);services=native.services_for(args)
    cp,plan,proof=admission(root,services,1,saved['actions'],saved['results'][:1],saved['events'][:1],
        saved['log'],source['fighter']['native_profile_index'])
    require(cp.sequence==70 and not(root/'session/plan-0003.txt').exists()
        and not list((root/'session').glob('match-0003-*')),'automatic loss crossed an undeclared next fight')
    result_hashes=set()
    for number in(1,2):
        raw=(root/f'session/match-{number:04d}-result.bin').read_bytes()
        physical=read_capture(raw);result_hashes.add(digest(raw))
        require((physical['winners'],physical['losers'])==(2,1),'automatic loss received another actual outcome')
    require(len(result_hashes)==2,'automatic loss replayed a duplicate physical capture')
    raw=(root/'session/match-0002-result.bin').read_bytes()
    summary=(root/'session/match-0002-summary.bin').read_bytes()
    init=read_initial((root/'session/match-0002-initial.bin').read_bytes(),plan)
    done,receipt=services.complete(cp,raw,summary,plan)
    require(saved['events'][1]==native.event_record(2,cp,done,receipt,raw,init)
        and(root/'provisional/0002-complete.json').read_bytes()==encode(done)
        and(root/'provisional/0002-receipt.json').read_bytes()==json_bytes(receipt),
        'automatic physical Jervis settlement differs from original replay')
    try:services.complete(done,raw,summary,plan)
    except ValueError:pass
    else:raise ValueError('automatic physical Jervis duplicate settlement accepted')
    result_token=replay_result(root,cp,done,receipt,results_service(services),2,raw,saved['log'],saved['results'][1])
    completed,stop,completion,post=complete(root,services,done,receipt,2,saved['actions'],saved['log'],
        scene_only_events=args.scene_only_events)
    require(not post and completed.phase=='complete' and not receipt['won'],
        'automatic Jervis loss requires another source action')
    folder=root/'epochs/0002'
    require((folder/'return-checkpoint.json').read_bytes()==encode(completed)
        and(folder/'return-completion.json').read_bytes()==json_bytes(completion),
        'automatic completed return checkpoint/proof differs')
    hub=snapshot(completed,services,retail_venues=True)
    declared=json.loads((root/'hub-session.json').read_text())
    if 'native_map_projection'in declared:
        from djtt_native_map_projection import POLICY_HASH, projected_venues
        require(declared['native_map_projection']==POLICY_HASH,'automatic returned Map projection differs')
        venues=projected_venues(hub,services)
    else:venues=qualified_venues(hub,services)
    asset=json.loads((root/'asset-proof.json').read_text())
    cap,view=source_phone_capsule(hub,services,source['fighter']['native_profile_index'],venues,asset)
    require((folder/'returned-hub.json').read_bytes()==hub.encode()
        and(folder/'returned-source.json').read_bytes()==json_bytes(view)
        and(folder/'returned-capsule.txt').read_bytes()==cap,'automatic returned source capsule differs')
    token=json.loads((root/'epochs/0001/map-admission.json').read_text())['hub_sha256']
    wire=return_epoch_request(token,2,digest((root/'session/plan-0002.txt').read_bytes()),digest(raw),digest(summary),digest(cap))
    require((folder/'return.txt').read_bytes()==wire,'automatic native return request differs')
    returned=saved['returns'][0]
    require(returned['serial']==2 and returned['request_sha256']==digest(wire)
        and returned['returned_hub_sha256']==digest(hub.encode()),'automatic returned epoch differs')
    close=saved['manual_native_return']
    require(close is not None and close['log_start']==close['return_marker']['log_end']
        and close['native_crib']==returned['native_crib'] and close['finish_elapsed']<saved['elapsed'],
        'automatic native Crib/save boundary differs')
    following,visit=replay_visit(hub,services,view,saved['log'],close['log_start'],close['log_end'],
        root/'return-visits/0002',require_map=False,return_entry=True,result_cleanup=True)
    require((folder/'manual-return-replay.json').read_bytes()==json_bytes(visit)
        and close['phone_sync']==visit['sync'] and(root/'final-hub.json').read_bytes()==following.encode(),
        'automatic returned phone/save replay differs')
    require({r['id']for r in view['selected_messages']if r['flag']==2}
        <={r['id']for r in visit['phone']['read_callbacks']},'automatic returned inbox skipped a forced message')
    expected_return=f'[DJTT-NATIVE-HUB] RETURN serial=2 from={token} to={digest(hub.encode())} capsule={digest(cap)} result={digest(raw)} summary={digest(summary)}'
    seen=[];calls=[];cache=[];groups={1:[],2:[]};serial=0;offset=0
    with Path(saved['log']).open('rb')as stream:
        for line in stream:
            offset+=len(line);text=line.decode('ascii','replace').strip()
            if text.startswith('[DJTT-NATIVE-HUB] LAUNCH '):serial=1
            if text.startswith('[DJTT-NATIVE-HUB] AUTOMATIC '):serial=2
            if serial:groups[serial].append(text)
            if text.startswith('[DJTT-NATIVE-HUB] AUTOMATIC-KEEP-CACHE '):cache.append(text)
            if text.startswith('[DJTT-NATIVE-HUB] RETURN serial='):seen.append(dict(text=text,log_end=offset))
            if offset>close['log_start']and text.startswith('[FUNCCALL] '):calls.append(text[11:])
    require(seen==[dict(text=expected_return,log_end=close['log_start'])]
        and close['return_marker']==seen[0] and native_save_quit_seen(calls),
        'automatic native return marker or actual Save/Quit differs')
    require(prefix['native_profile_lifecycle']['before_bridge_loaded']==prefix['native_profile_lifecycle']['after_bridge_loaded']==1
        and cache==[f'[DJTT-NATIVE-HUB] AUTOMATIC-KEEP-CACHE parent=1 profile={source["fighter"]["native_profile_index"]} caller=0001ec84; retain already loaded selected profile during original menu bridge'],
        'automatic native bridge lost its selected loaded profile')
    portraits={'1':returned_profile(groups[1],source['fighter']['native_profile_index'],1),
        '2':automatic_portrait(groups[2],source['fighter']['native_profile_index'])}
    expected_inputs={}
    require([a['action']for a in saved['actions']if a['after_match']==1]==proof['scene_actions']
        and all(a['after_match']in(0,1)for a in saved['actions']),'automatic loss has orphaned source actions')
    for action in saved['actions']:
        path=frontend.directory(root,action['after_match'],transaction_id=action.get('transaction_id'),
            scene_only=action.get('scene_only',False),crew_selection=False,actor_selection=False)
        for page in json.loads((path/'action.json').read_text())['pages']:
            expected_inputs[page['token']+'.press']=f'DJTI1\n{page["token"]}\n'.encode()
            expected_inputs.update(scroll_requests(page))
    tokens=[proof['result_summary_token'],result_token]
    for t in tokens:expected_inputs[t+'.press']=f'DJTI1\n{t}\n'.encode()
    require({p.name for p in(root/'ui-input').iterdir()}==set(expected_inputs)
        and all((root/'ui-input'/k).read_bytes()==v for k,v in expected_inputs.items()),
        'automatic loss contains extra/missing UI acknowledgements')
    qa=saved.get('return_qa')
    require(qa is not None and qa['phase']=='done'and all(close['start_elapsed']<=p['elapsed']<saved['elapsed']
        for p in qa['pulses']),'automatic returned-menu QA overlaps combat')
    return dict(schema=POLICY,startup=prefix,actual_map_selections=1,actual_losses=2,
        native_crib_returns=1,native_save_quit=True,native_saves_restored=True,
        automatic_event=70,duplicate_settlement_refused=True,source_slot_unchanged=True,
        result_summary_tokens=tokens,native_result_portraits=portraits,returned_phone=visit,
        returned_hub_sha256=digest(hub.encode()),final_hub_sha256=digest(following.encode()),
        campaign_published=False,new_wins=0,new_credits=0,
        scope='Two actual passive losses, one source-selected automatic Jervis70 handoff, original Crib/phone/SaveQuit and independently replayed source progress. No winning outcome or exact earning qualification.')


def run(opts):
    from djtt_native_full_hub_cycles import run as run_native
    require(not opts.commit_copy or opts.run,'copied publication requires an actual run')
    source=json.loads(opts.source.read_text());base=controller_type(source,qa_fights=2)
    kind=type('AutomaticJervisLossSave',(LossProbe,base),{})
    return run_native(opts,controller_type=kind,policy=POLICY,auditor=audit,isolated_workdir=True)


if __name__=='__main__':
    from djtt_native_full_hub_cycles import parser
    print(json.dumps(run(parser().parse_args()),indent=2))
