"""Explicit source801 ordinary physical result return; old CAP returns stay frozen."""
from pathlib import Path
from djtt_native_automatic import require
from djtt_story_campaign import read_checkpoint,digest,json_bytes
from djtt_story_checkpoint import encode
POLICY='djtt-native-completed-source801-physical-red-hook-hub-return-5'


def complete(root,services,done,receipt,number,actions,log,*,scene_only_events):
    from djtt_native_source_scene_frontier import replay
    root=Path(root);before=read_checkpoint(root/f'provisional/{number:04d}-before.json');plan=services.plan(before,number)
    require(receipt.get('before_checkpoint_sha256')==digest(encode(before))and number==1 and before.sequence==done.sequence==receipt.get('sequence')==801
        and receipt.get('played_fight')is True and receipt.get('native_plan')==plan
        and plan.get('physical_venue',{}).get('admission',{}).get('key')=='djtt.red_hook'
        and plan['presentation']['native_match_type']==5 and done.phase=='complete'and receipt.get('terminal')is True,
        'physical return requires its actual original single-stage801 completion')
    closed,following_receipt,following,selection,used=replay(root,services,done,receipt,number,actions,log,scene_only_events=scene_only_events)
    require(closed.phase=='complete'and following is None and selection.get('hub_ready')is True
        and not used and not[a for a in actions if a['after_match']==number],
        'first physical return cannot skip another original action or fight')
    return closed,selection,dict(schema=POLICY,physical_admission_sha256=plan['physical_venue']['admission_sha256'],
        input_checkpoint_sha256=digest(encode(before)),completed_checkpoint_sha256=digest(encode(closed)),
        physical_receipt_sha256=digest(json_bytes(receipt)),stop_sha256=digest(json_bytes(selection))),used
