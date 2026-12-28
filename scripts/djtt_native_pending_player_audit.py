"""Independent replay of pending player startup or one real winning handoff."""
import json
import re
from pathlib import Path
from native_runtime_errors import require_healthy_graphics
from campaign_native_pending import verify_source
from djtt_native_automatic import require
from djtt_native_pending_binding import entry_binding
from djtt_native_pending_player import POLICY,STARTUP,configured_arguments,configuration
from djtt_native_story_next import admission,request
from djtt_story_campaign import digest,json_bytes
from djtt_campaign_plan import read_initial


def audit(root):
    root=Path(root);load=lambda name:json.loads((root/name).read_text())
    saved=load('session.json');source=load('source.json');declaration=load('player-session.json')
    from djtt_test_ko import require_natural_outcome_environment,require_natural_outcome_log
    require_natural_outcome_environment(saved.get('identity',{}).get('environment',{}))
    if saved.get('log'):require_natural_outcome_log(saved['log'])
    require(saved.get('phase')=='done'and saved.get('save_ok')is True
        and not saved.get('runtime_faults')and not saved.get('controller_error')
        and saved.get('source_slot_unchanged')is True and saved.get('stock_unchanged')is True,
        'pending player run did not close/restored: '+str(saved.get('controller_error')or saved.get('phase')))
    require_healthy_graphics(saved['log'])
    check=declaration['startup_check'];assisted=declaration['assisted'];policy=STARTUP if check else POLICY
    require(type(check)is bool and type(assisted)is bool and declaration['policy']==policy
        and saved['schema']==policy and saved['campaign_published']is False,'pending player declaration differs')
    boundary=load('startup-boundary.json')
    require(saved['startup_boundary']==boundary and boundary['zero_results_at_boundary']is True
        and boundary['input_bound_elapsed']+3<=boundary['elapsed']<=saved['elapsed'],
        'pending player actual startup boundary differs')
    binding=entry_binding(root,saved,source,policy=policy,log_end=boundary['log_end'],verifier=verify_source,
        player=True,assisted=assisted,startup_check=check)
    require(binding['physical_initialization']==boundary['initialization']
        and not(root/'live-pad.txt').read_bytes(),'pending player contains scripted combat or another startup')
    cp,plan,packed,origin=verify_source(Path(source['pending_source']));who=origin['protected_source']['fighter'];profile=who['native_profile_index']
    require(cp.sequence==70 and profile==2 and declaration['source_fork_sha256']==digest(json_bytes(origin)),
        'pending player source/fighter differs')
    args=configured_arguments(origin,root,assisted=assisted,startup_check=check)
    import djtt_campaign_prototype_native as native
    services=native.services_for(args)
    require(load('configuration.json')==configuration(root,cp,services,args,origin,policy),
        'pending player configuration differs')
    frontier={'plan-0001.txt','match-0001-initial.bin'}
    if not check:frontier|={'plan-0002.txt','match-0002-initial.bin','match-0001-result.bin','match-0001-summary.bin'}
    require({p.name for p in(root/'session').iterdir()}==frontier and not(root/'hub-before.json').exists()
        and not(root/'capsule.txt').exists(),'pending player manufactured a hub or crossed its capture frontier')
    env=saved['identity']['environment']
    needed=dict(RECOMP_DJTT_NATIVE_AUTOMATIC=str(root/'automatic.txt'),RECOMP_DJTT_NATIVE_AUTOMATIC_PROOF=str(root/'automatic-proof.json'),
        RECOMP_DJTT_NATIVE_RESULT_CLEANUP='1',RECOMP_DJTT_SCENE_ACK_DIR=str(root/'scene-acks'),RECOMP_DJTT_UI_INPUT_DIR=str(root/'ui-input'),
        RECOMP_PAD_LIVE=str(root/'live-pad.txt'),RECOMP_PAD_SCRIPT_FORMAT='seconds')
    require(all(env.get(k)==v for k,v in needed.items())and env.get('RECOMP_DJTT_NATIVE_RETURN')is None
        and env.get('RECOMP_DJTT_NATIVE_HUB')is None,'pending player native environment differs')
    if check:
        require(not saved['events']and not saved['results']and not saved['actions']and not saved['automatic_events']
            and not saved['initializations']and not list((root/'scene-acks').iterdir())and not list((root/'ui-input').iterdir())
            and not(root/'automatic.txt').exists(),'pending player setup check crossed an outcome or UI action')
        with Path(saved['log']).open()as stream:
            require(not any(line.startswith(('[DJTT-STORY-CAPTURE]','[DJTT-SUMMARY-CAPTURE]',
                '[DJTT-NATIVE-HUB] AUTOMATIC ','[DJTT-NATIVE-HUB] RETURN ','[FUNCCALL] MemCard.Save('))for line in stream),
                'pending setup check crossed an original result/return/save')
        return dict(schema=policy,startup=binding,source_checkpoint_sha256=plan['checkpoint_sha256'],
            new_results=0,new_wins=0,new_credits=0,actual_map_selections=0,ordinary_source_hubs=0,
            physical_player_input_ready=True,assisted=assisted,native_saves_restored=True,campaign_published=False,
            scope='Autonomous preparation with physical player input configuration, stopping at actual Jervis actor/input startup. No human play, outcome, winning bridge, native save or campaign publication is qualified.')
    from djtt_native_pending_handoff_audit import winning_handoff
    result=winning_handoff(root,saved,binding,boundary,who,services,scripted_ui=False)
    return dict(schema=policy,startup=binding,actual_parent_wins=1,**result,
        scope='One actual human Jervis win from a saved pending checkpoint, original result/confirmed scenes and physical N.O.R.E. actor/input startup. No second result, source hub, saved pending75 or campaign credit publication is claimed.')
