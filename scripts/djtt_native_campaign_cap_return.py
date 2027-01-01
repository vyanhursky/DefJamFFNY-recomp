"""Full original replay for noninteractive CAP returns in the consolidated controller.

Qualify from the intact played record and actual callbacks. Reward cleanup can
clear or collapse the completed record on either a winning or losing branch.
The frozen CAP return family retains its narrower historical contract.
"""
from pathlib import Path
from djtt_native_automatic import require
from djtt_story_campaign import read_checkpoint,digest,json_bytes
from djtt_story_checkpoint import encode
POLICY='djtt-native-campaign-original-cap-hub-return-1'


def complete(root,services,done,receipt,number,actions,log,*,scene_only_events):
    from djtt_native_cap_chain import scope
    from djtt_native_source_scene_frontier import replay
    from djtt_campaign_full import enabled
    require(receipt.get('full_campaign_stage')is True and receipt.get('played_fight')is True
        and type(receipt.get('won'))is bool,'campaign CAP return requires its actual native result')
    root=Path(root);path=root/f'provisional/{number:04d}-before.json';before=read_checkpoint(path)
    require(enabled(before)and enabled(done)and before.phase=='awaiting_result'
        and before.sequence==done.sequence==receipt.get('sequence')
        and digest(path.read_bytes())==receipt.get('before_checkpoint_sha256'),
        'campaign CAP return source boundary differs')
    original=scope(before,receipt['native_plan'])
    require(original['stage']==receipt.get('stage')and receipt.get('stage_kind')==1,
        'campaign CAP return did not consume its actual source fight')
    raw=(root/f'session/match-{number:04d}-result.bin').read_bytes();summary=(root/f'session/match-{number:04d}-summary.bin').read_bytes()
    expected,checked=services.complete(before,raw,summary,receipt['native_plan'])
    require(encode(expected)==encode(done)and json_bytes(checked)==json_bytes(receipt)
        and checked.get('original_progression_checked')is True
        and all(k in checked['original_checks']for k in('health','advance')),
        'campaign CAP return differs from original native result/progression replay')
    closed,final,following,selection,used=replay(root,services,done,receipt,number,actions,log,scene_only_events=scene_only_events)
    require(closed.phase=='complete'and following is None and selection.get('hub_ready')is True,
        'campaign CAP return still requires a fight, choice or source callback')
    return closed,selection,dict(schema=POLICY,physical_checkpoint_sha256=digest(encode(done)),
        completed_checkpoint_sha256=digest(encode(closed)),before_checkpoint_sha256=digest(encode(before)),
        original_stage_count=original['count'],completed_stage_count=closed.state[0x219],
        original_result_and_frontend_replayed=True,stop_sha256=digest(json_bytes(selection)),
        scene_actions=[a['action']for a in used]),used
