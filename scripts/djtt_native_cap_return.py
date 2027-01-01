"""CAP mixed-event terminal scenes into an actual original campaign hub."""
from djtt_native_automatic import require
from djtt_story_campaign import digest,json_bytes,read_checkpoint
from djtt_story_checkpoint import encode
from djtt_story_rewards import read
POLICY='djtt-native-completed-cap-scene-hub-return-3'


def complete(root,services,done,receipt,number,actions,log,*,scene_only_events):
    from djtt_native_source_scene_frontier import replay
    from djtt_campaign_full import enabled
    parent_hash=digest(encode(done));count=done.state[0x219];stage=read(done.state,0x1f4)
    require(enabled(done)and receipt.get('full_campaign_stage')is True and type(receipt.get('won'))is bool
        and 1<=count<=3,'CAP return requires an actual completed full-campaign fight')
    following,selection=services.following(done,receipt,number+1)
    if following is None and selection.get('hub_ready')is True and done.phase=='complete':
        from pathlib import Path
        require((Path(root)/f'provisional/{number:04d}-selection.json').read_bytes()==json_bytes(selection),
            'CAP direct hub source selection differs')
        # Original terminal loss completion clears stage kinds. Validate the
        # receipt-bound pre-result lineup, never reinterpret cleared stages.
        # Original terminal losses may also collapse a2/3-stage record to
        # one empty stage; a win cannot borrow that losing-only shape.
        from djtt_native_cap_chain import scope
        before_path=Path(root)/f'provisional/{number:04d}-before.json'
        require(digest(before_path.read_bytes())==receipt.get('before_checkpoint_sha256'),
            'CAP direct hub pre-result checkpoint differs')
        before=read_checkpoint(before_path);original=scope(before,receipt['native_plan'])
        require(enabled(before)and before.phase=='awaiting_result'and before.sequence==done.sequence
            and original['stage']==receipt.get('stage')
            and(original['count']==count or receipt['won']is False and count==1
                and read(done.state,0x21c)==0)
            and receipt.get('stage_kind')==1 and receipt.get('terminal')is True,
            'CAP direct hub requires the original completed CAP fight')
        proof=dict(schema=POLICY,physical_checkpoint_sha256=parent_hash,completed_checkpoint_sha256=parent_hash,
            stop_sha256=digest(json_bytes(selection)),scene_actions=[])
        return done,selection,proof,[]
    # A one-fight CAP loss may stop at original notification3 before the
    # notification callback closes the event. It has no trailing scene stage.
    # Bind its played input and require the actual source/UI replay below;
    # never infer a hub merely from the notification number.
    notification_loss=(count==1 and stage==0 and receipt['won']is False
        and receipt.get('pending_notification')==3 and receipt.get('terminal')is False
        and receipt.get('stage')==0 and receipt.get('stage_kind')==1)
    if notification_loss:
        from pathlib import Path
        from djtt_native_cap_chain import scope
        before_path=Path(root)/f'provisional/{number:04d}-before.json'
        require(digest(before_path.read_bytes())==receipt.get('before_checkpoint_sha256'),
            'CAP notification pre-result checkpoint differs')
        before=read_checkpoint(before_path);original=scope(before,receipt['native_plan'])
        require(enabled(before)and before.phase=='awaiting_result'and before.sequence==done.sequence
            and original['count']==1 and original['stage']==0,
            'CAP notification requires the original single played CAP fight')
    else:
        require(done.phase=='awaiting_result'and 0<stage<count,
            'CAP scene return requires an authored terminal scene tail')
        kinds=[read(done.state,0x21c+60*i)for i in range(count)]
        require(all(k in(0,1)for k in kinds)and 1 in kinds[:stage]and all(k==0 for k in kinds[stage:])
            and all(read(done.state,0x224+60*i,'b')==-1 for i,k in enumerate(kinds)if k==1),
            'CAP scene return cannot skip a fight or crew actor')
    require(done.phase=='awaiting_result','CAP frontend return requires its pending original callback')
    done,scene_receipt,following,selection,used=replay(root,services,done,receipt,number,actions,log,
        scene_only_events=scene_only_events)
    require(used and following is None and selection.get('hub_ready')is True and done.phase=='complete',
        'CAP scene return still requires a fight, choice or another boundary')
    proof=dict(schema=POLICY,physical_checkpoint_sha256=parent_hash,
        completed_checkpoint_sha256=digest(encode(done)),stop_sha256=digest(json_bytes(selection)),
        scene_actions=[r['action']for r in used])
    return done,selection,proof,used
