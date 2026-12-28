"""Read-only replay of native source sessions, including Save/Quit without combat."""
import json
from native_runtime_errors import require_healthy_graphics
from pathlib import Path
from types import SimpleNamespace
from campaign_slots import CampaignSlots
from djtt_hub import decode_hub
from djtt_native_appearance_audit import require,audit_cap_epochs
from djtt_native_continuous_hub import require_owned_input
from djtt_native_full_hub_cycles import arguments,qualified_venues
from djtt_native_hub_data import source_phone_capsule
from djtt_native_manual_hub import native_save_quit_seen
from djtt_native_visit_audit import replay_visit
from djtt_story_campaign import digest,json_bytes


def declaration(root,saved):
    from djtt_native_player_session import POLICY,MAX_FIGHTS,MAX_QA_FIGHTS,PlayerController
    from djtt_crew_health import mounted_source
    slot=json.loads((root/'source-slot.json').read_text());d=json.loads((root/'hub-session.json').read_text())
    live=d['live_player'];assisted=d['assisted'];count=saved['cycles']
    require(type(live)is bool and type(assisted)is bool and(not assisted or live),'native session input/assistance declaration differs')
    require(type(count)is int and 0<=count<=MAX_FIGHTS and saved.get('max_fights')==MAX_FIGHTS,'native session physical/max count differs')
    policy=PlayerController.policy if live else POLICY
    if not live:require(type(d['qa_fights'])is int and 0<=d['qa_fights']<=MAX_QA_FIGHTS and d['qa_fights']==count,'native QA session closed at an undeclared fight count')
    else:require(d['qa_fights']is None,'live native session contains a QA fight goal')
    expected=dict(schema=POLICY,policy=policy,max_fights=MAX_FIGHTS,
        source_slot_sha256=digest((root/'source-slot.json').read_bytes()),
        initial_hub_sha256=digest((root/'hub-before.json').read_bytes()),runtime_source=mounted_source(root/'data/extracted'),
        native_profile_index=slot['fighter']['native_profile_index'],live_player=live,assisted=assisted,qa_fights=d['qa_fights'])
    if 'native_map_projection'in d:
        from djtt_native_map_projection import POLICY_HASH
        require(d['native_map_projection']==POLICY_HASH,'native session declares an unknown Map projection')
        expected['native_map_projection']=POLICY_HASH
    if 'native_profile_policy'in d:
        from djtt_native_profile import POLICY_HASH as PROFILE_HASH
        require(d['native_profile_policy']==PROFILE_HASH,'native session declares an unknown CAP profile policy')
        expected['native_profile_policy']=PROFILE_HASH
    else:require(slot['fighter']['native_profile_index']==2,'legacy native session requires profile2')
    if 'native_direct_map'in d:
        from djtt_native_map_transition import SUPPORTED_POLICIES
        require(d['native_direct_map']in SUPPORTED_POLICIES,'native session declares an unknown Map transition')
        expected['native_direct_map']=d['native_direct_map']
    if 'native_controller_return'in d:
        from djtt_native_commands import CONTROLLER_RETURN_POLICY
        require(d['native_controller_return']==CONTROLLER_RETURN_POLICY,'native session declares an unknown controller-return policy')
        expected['native_controller_return']=CONTROLLER_RETURN_POLICY
    if 'frontend_call_log'in d:
        from djtt_native_player_session import FRONTEND_LOG_POLICY
        require(d['frontend_call_log']==FRONTEND_LOG_POLICY,'native session frontend logging policy differs')
        require(saved['identity']['environment'].get('RECOMP_DJTT_NATIVE_FULL_FE_LOG')=='1','native session complete frontend call log was not enabled')
        expected['frontend_call_log']=FRONTEND_LOG_POLICY
    if 'native_return_completion'in d:
        from djtt_native_return_completion import POLICY as RETURN_POLICY
        require(d['native_return_completion']==RETURN_POLICY,'native return completion policy differs')
        expected['native_return_completion']=RETURN_POLICY
    require(d==expected,'native session declaration differs from its source identity')
    require(saved['schema']==policy,'native session report uses another policy')
    require_owned_input(saved['identity'])
    env=saved['identity']['environment']
    require(env.get('RECOMP_DJTT_NATIVE_APPEARANCE_PROBE')==str(root)and env.get('RECOMP_DJTT_NATIVE_RESULT_CLEANUP')=='1','native session appearance/teardown transport differs')
    require((env.get('RECOMP_DJTT_NATIVE_CONTROLLER_RETURN')=='1')if 'native_controller_return'in d else env.get('RECOMP_DJTT_NATIVE_CONTROLLER_RETURN')in(None,'0','off'),'native controller-return environment differs from its declaration')
    from djtt_native_map_transition import validate
    validate(json.loads((root/'asset-proof.json').read_text())if(root/'asset-proof.json').exists()else{},env,d.get('native_direct_map',False))
    return d,slot


def no_fight(root,argument_file,saved,d,slot):
    from djtt_native_crib import NativeCribSetup
    from djtt_crew_health import mounted_source
    import djtt_campaign_prototype_native as native
    library=CampaignSlots(slot['library']);before=library.load('djtt',slot['slot'])
    require(before['commit']==slot['commit']and digest(before['checkpoint'])==slot['checkpoint_sha256']and before['record']['fighter']==slot['fighter'],'zero-fight native source changed')
    args=arguments(SimpleNamespace(arguments=argument_file),root);args.human_playtest=d['live_player'];args.assist=d['assisted']
    if d['live_player']:args.passive_chain=False;args.confirm_frontend=False;args.pause_on_initialization=False
    profile=slot['fighter']['native_profile_index']
    if d.get('native_profile_policy')is not None:
        from djtt_native_profile import check_arguments
        check_arguments(args,slot['fighter'])
    services=native.services_for(args);hub=decode_hub(before['checkpoint'],services)
    asset=json.loads((root/'asset-proof.json').read_text());source_record=json.loads((root/'source.json').read_text())
    map_venues=qualified_venues
    if d.get('native_map_projection')is not None:
        from djtt_native_map_projection import projected_venues
        map_venues=projected_venues
    capsule,source=source_phone_capsule(hub,services,profile,map_venues(hub,services),asset)
    require((root/'capsule.txt').read_bytes()==capsule and all(source_record[k]==v for k,v in source.items()),'zero-fight source capsule differs')
    require(digest((root/'data/extracted/screens/screens.viv').read_bytes())==asset['patched_archive_sha256']and digest(Path(source_record['original_archive_path']).read_bytes())==asset['original_archive_sha256'],'zero-fight phone archive differs')
    require(saved['phase']=='done'and saved['save_ok']and not saved['runtime_faults']and not saved['controller_error']and saved['source_slot_unchanged']and saved['stock_unchanged']and saved['campaign_published']is False,'zero-fight session did not close/restored')
    for field in('events','actions','results','releases','returns','pulses','read_epochs','navigation','native_chained_returns'):
        require(saved[field]==[],'zero-fight session has an undeclared '+field+' frontier')
    require(saved['initializations']=={} and saved['manual_native_return']is None,'zero-fight session contains combat or a returned-fight claim')
    for folder in('session','provisional','ui-input','scene-acks'):
        require(not list((root/folder).iterdir()),'zero-fight session contains '+folder+' evidence')
    require(not(root/'configuration.json').exists(),'zero-fight session created a fight configuration')
    options=json.loads((root/'probe-options.json').read_text())
    require(options==dict(policy=d['policy'],cycles=d['max_fights'],arguments=str(argument_file),record_returns=options['record_returns'],isolated_working_directory=True),'zero-fight session transport declaration differs')
    runtime=root/'runtime';require(saved['identity'].get('working_directory')==str(runtime.resolve())and saved.get('isolated_working_directory')==str(runtime)and saved.get('shared_game_link_mutations')==0 and saved.get('shared_game_link_checks',0)>0 and(runtime/'game').resolve()==(root/'data/extracted').resolve(),'zero-fight native isolation differs')
    env=saved['identity']['environment'];needed=dict(RECOMP_DJTT_NATIVE_HUB=str(root/'capsule.txt'),RECOMP_DJTT_NATIVE_LAUNCH=str(root/'launch.txt'),RECOMP_DJTT_NATIVE_RETURN=str(root/'return.txt'),RECOMP_DJTT_NATIVE_HUB_NEXT=str(root/'next-capsule.txt'),RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR=str(root/'session'),RECOMP_TEST_OBSERVATIONS='1',RECOMP_DJTT_FULL_CAMPAIGN='1',RECOMP_RECORD='1'if options['record_returns']else'0')
    needed.update(native.native_input_environment(d['live_player'],menu_guard=True));needed.pop('RECOMP_PAD_SCRIPT_VIRTUAL',None);needed.pop('RECOMP_PAD_SCRIPT_KEYS',None)
    require(all(env.get(k)==v for k,v in needed.items()),'zero-fight native environment differs')
    require((all(env.get(k)==v for k,v in native.assistance_environment(True).items())if d['assisted']else all(env.get(k)in(None,'0','off')for k in native.assistance_environment(True))),'zero-fight assistance differs')
    require(saved['identity']['input_schedule']['stages']==NativeCribSetup(slot['fighter'],fast=True).stages()[:2],'zero-fight startup input differs')
    close=saved['entry_close'];require(close is not None and close['log_start']==0 and close['finish_elapsed']<saved['elapsed'],'zero-fight Save/Quit lacks its initial native visit')
    following,proof=replay_visit(hub,services,source,saved['log'],0,close['log_end'],root/'visits/0001',require_map=False)
    require(proof['selection']is None and proof['sync']==close['phone_sync']and(root/'entry-close-replay.json').read_bytes()==json_bytes(proof),'zero-fight phone/Save-Quit replay differs')
    require({m['id']for m in source['selected_messages']if m['flag']==2}<={m['id']for m in proof['phone']['read_callbacks']},'zero-fight session skipped forced messages')
    calls=[];loaded=[];bound=[]
    with Path(saved['log']).open()as stream:
        for line in stream:
            if line.startswith('[FUNCCALL] '):calls.append(line[11:].strip())
            if line.startswith('[DJTT-NATIVE-HUB] loaded '):loaded.append(line.strip())
            if line.startswith('[DJTT-NATIVE-HUB] bound '):bound.append(line.strip())
            require(not line.startswith(('[DJTT-NATIVE-HUB] LAUNCH ','[DJTT-NATIVE-HUB] EPOCH ','[DJTT-NATIVE-HUB] RETURN ','[DJTT-NATIVE-HUB] RESULT-CLEANUP ','[DJTT-NATIVE-CONTROLLER-ID] ')),'zero-fight session crossed a combat epoch')
    require(native_save_quit_seen(calls)and not any(c.lower().replace(' ','').startswith('game.startgame(')for c in calls),'zero-fight session lacks Save/Quit or started combat')
    require(loaded==[f'[DJTT-NATIVE-HUB] loaded token={digest(hub.encode())} profile={profile} messages={source["original_queued_messages"]} read-only=1']and bound==[f'[DJTT-NATIVE-HUB] bound native profile={profile}'],'zero-fight session loaded another native source/profile')
    qa=saved.get('entry_qa');pulses=[]if qa is None else qa['pulses']
    require((qa is None)if d['live_player']else qa is not None and qa['phase']=='done','zero-fight QA ownership differs')
    require(all(p['key']in('a','b','up','down','left','right')and 0<=p['elapsed']<saved['elapsed']for p in pulses),'zero-fight QA input scope differs')
    require((root/'live-pad.txt').read_text()==''.join(p['key']+':180\n'for p in pulses),'zero-fight session contains extra pad input')
    require((root/'final-hub.json').read_bytes()==following.encode()and library.load('djtt',slot['slot'])==before and mounted_source(root/'data/extracted')==d['runtime_source'],'zero-fight final hub or protected source differs')
    return dict(schema='djtt-native-player-session-source-acceptance-1',policy=d['policy'],native_processes=1,actual_map_selections=0,actual_wins=0,actual_losses=0,native_crib_returns=0,source_summaries=0,native_save_quit=True,open_native_session=True,maximum_fights=d['max_fights'],winning_gate_required=False,earnings_settlements=0,player_owned_native_hub_controls=True,native_read_visits=[proof],final_hub_sha256=digest(following.encode()),source_slot_unchanged=True,native_saves_restored=True,new_permanent_credits=0,campaign_published=False,rendered_appearance_qualified=False)


def audit(root,argument_file):
    require_healthy_graphics(json.loads((Path(root)/'session.json').read_text())['log'])
    from djtt_native_full_hub_audit import audit as replay
    root=Path(root).resolve();saved=json.loads((root/'session.json').read_text());d,slot=declaration(root,saved)
    if saved['cycles']==0:
        accepted=no_fight(root,argument_file,saved,d,slot)
        if 'native_return_completion'in d:accepted['native_return_completion']=d['native_return_completion']
        if 'native_map_projection'in d:accepted['native_map_projection']=d['native_map_projection']
        if 'native_profile_policy'in d:
            from djtt_native_profile import entry
            accepted['native_bound_profile_entry']=entry(root,slot['fighter'])
        return accepted
    accepted=replay(root,argument_file,policy=d['policy'],count=saved['cycles'],human=d['live_player'],assisted=d['assisted'],actual_map_choice=True,live_visit=True,manual_map_selection=True,manual_return=True,chained_visits=True,result_cleanup=True,open_session=True,map_projection=d.get('native_map_projection'),native_profile_policy=d.get('native_profile_policy'),native_controller_return='native_controller_return'in d,return_completion=d.get('native_return_completion'))
    require({p.name for p in(root/'epochs').iterdir()}=={f'{n:04d}'for n in range(1,saved['cycles']+1)},'native session has unused/orphaned fight epochs')
    if 'native_direct_map'in d:
        from djtt_native_map_transition import physical
        accepted['native_direct_map']=physical(root,saved['cycles'],policy=d['native_direct_map'])
    accepted['selected_native_cap_epochs']=audit_cap_epochs(root,saved,slot['fighter'],saved['cycles'],controller_return='native_controller_return'in d)
    accepted['rendered_appearance_qualified']=False
    if 'native_profile_policy'in d:
        from djtt_native_profile import entry
        accepted['native_bound_profile_entry']=entry(root,slot['fighter'])
    return accepted
