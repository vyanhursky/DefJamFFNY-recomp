"""Explicit completed selected-actor640 return into an actual original Hub."""
import json
import djtt_campaign_frontend as frontend
from pathlib import Path
from djtt_native_automatic import require
from djtt_story_campaign import digest,json_bytes,read_checkpoint
from djtt_story_checkpoint import encode
from djtt_story_rewards import read
POLICY='djtt-native-completed-selected-actor640-hub-return-4'


def complete(root,services,done,receipt,number,actions,log,*,scene_only_events):
    import djtt_campaign_actor as actor
    from djtt_native_source_scene_frontier import replay
    root=Path(root);before_path=root/f'provisional/{number:04d}-before.json'
    require(digest(before_path.read_bytes())==receipt.get('before_checkpoint_sha256'),
        'actor return original input differs')
    before=read_checkpoint(before_path);chosen=actor.validate_ready(before)
    plan=services.plan(before,number)
    require(before.sequence==done.sequence==640 and receipt.get('sequence')==640
        and type(receipt.get('won'))is bool and receipt.get('played_fight')is True
        and receipt.get('stage')==0 and receipt.get('stage_kind')==1
        and receipt.get('native_plan')==plan,
        'actor return requires the actual selected640 result and plan')
    won=receipt['won'];physical_hash=digest(encode(done))
    if won:
        require(done.phase=='awaiting_result'and receipt.get('terminal')is False
            and read(done.state,0x1f4)==1 and done.state[0x219]==2,
            'actor win must confirm its authored terminal scene')
    else:
        require(done.phase=='complete'and receipt.get('terminal')is True,
            'actor loss has not reached original terminal completion')
    closed,following_receipt,following,selection,used=replay(root,services,done,receipt,number,actions,log,
        scene_only_events=scene_only_events)
    require(closed.phase=='complete'and following is None and selection.get('hub_ready')is True
        and len(used)==(1 if won else 0)
        and len([a for a in actions if a['after_match']==number])==len(used),
        'actor return has an unfinished or undeclared source frontier')
    if won:
        a=used[0];folder=frontend.directory(root,number,transaction_id=a.get('transaction_id'))
        action=json.loads((folder/'action.json').read_text())
        require(action.get('event')==1018 and action.get('actor_story_scene')is True
            and len(action['pages'])==4 and not action.get('actor_selection')and not action.get('crew_selection'),
            'actor return lacks the original four-page winning scene')
    proof=dict(schema=POLICY,physical_checkpoint_sha256=physical_hash,
        completed_checkpoint_sha256=digest(encode(closed)),stop_sha256=digest(json_bytes(selection)),
        scene_actions=[r['action']for r in used],selected_roster=chosen,
        selected_health_slot=plan.get('native_player',{}).get('health_slot',0))
    return closed,selection,proof,used
