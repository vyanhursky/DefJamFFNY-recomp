"""Bind a native return to the completed source scene, never an unfinished fight.

V1 adds only the already-qualified SE26 loss dialogue. Automatic next fights,
crew/actor choices and other scene families remain outside this return contract.
"""
from pathlib import Path
import djtt_campaign_frontend as frontend
from djtt_story_checkpoint import encode
from djtt_story_campaign import digest, json_bytes

POLICY = 'djtt-native-completed-loss-scene-return-1'
EXPANDED_POLICY = 'djtt-native-completed-loss-notification-return-2'
from djtt_native_cap_return import POLICY as CAP_POLICY
from djtt_native_actor_return import POLICY as ACTOR_POLICY
from djtt_native_physical_return import POLICY as PHYSICAL_POLICY
from djtt_native_campaign_return import POLICY as CAMPAIGN_POLICY


def require(value, message):
    if not value:
        raise ValueError(message)


def complete(root, services, done, receipt, number, actions, log, *, scene_only_events, policy=POLICY):
    from djtt_campaign_prototype_native import after_scene
    require(policy in (POLICY, EXPANDED_POLICY, CAP_POLICY, ACTOR_POLICY, PHYSICAL_POLICY, CAMPAIGN_POLICY), 'native return completion policy is unknown')
    if policy==CAMPAIGN_POLICY:
        from djtt_native_campaign_return import complete as campaign_complete
        return campaign_complete(root,services,done,receipt,number,actions,log,scene_only_events=scene_only_events)
    if policy==PHYSICAL_POLICY:
        from djtt_native_physical_return import complete as physical_complete
        return physical_complete(root,services,done,receipt,number,actions,log,scene_only_events=scene_only_events)
    if policy==ACTOR_POLICY:
        from djtt_native_actor_return import complete as actor_complete
        return actor_complete(root,services,done,receipt,number,actions,log,scene_only_events=scene_only_events)
    if policy==CAP_POLICY:
        from djtt_native_cap_return import complete as cap_complete
        return cap_complete(root,services,done,receipt,number,actions,log,scene_only_events=scene_only_events)
    root = Path(root)
    following, selection = services.following(done, receipt, number + 1)
    require((root / f'provisional/{number:04d}-selection.json').read_bytes() == json_bytes(selection),
            'native return source selection differs')
    used = []
    parent_hash = digest(encode(done))
    if not selection.get('hub_ready'):
        action = selection.get('frontend_action')
        family = done.sequence == 26 or (policy == EXPANDED_POLICY and done.sequence == 148
            and isinstance(action, dict) and action.get('notification') == 3 and action.get('event') == -1
            and len(action.get('pages', [])) == 1 and action['pages'][0].get('kind') == 'notification'
            and action['pages'][0].get('notification') == 3)
        require(following is None and family and done.phase == 'awaiting_result'
                and receipt.get('terminal') is False and receipt.get('won') is False
                and isinstance(action, dict) and not action.get('crew_selection')
                and not action.get('actor_selection'),
                'native return scene family is not qualified')
        records = [r for r in actions if r['after_match'] == number and r['action'] == action['id']]
        require(len(records) == 1 and records[0].get('new_fight_result') is False,
                'native return requires one actual confirmed loss scene')
        record = records[0]
        done, scene_receipt = frontend.replay(root, done, receipt, services, log, record)
        following, selection = after_scene(services, done, scene_receipt, number + 1, False, scene_only_events)
        path = frontend.directory(root, record['after_match'], transaction_id=record.get('transaction_id'),
            scene_only=record.get('scene_only', False), crew_selection=False, actor_selection=False)
        require((path / 'following.json').read_bytes() == json_bytes(selection),
                'native return post-dialogue selection differs')
        used.append(record)
    require(following is None and selection.get('hub_ready') and done.phase == 'complete',
            'native return still requires a fight or source action')
    proof = dict(schema=policy, physical_checkpoint_sha256=parent_hash,
        completed_checkpoint_sha256=digest(encode(done)),
        stop_sha256=digest(json_bytes(selection)), scene_actions=[r['action'] for r in used])
    return done, selection, proof, used
