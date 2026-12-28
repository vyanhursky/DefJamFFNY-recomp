"""Consolidated native return dispatch; every old source owner stays explicit."""
from djtt_native_automatic import require
POLICY='djtt-native-campaign-verified-hub-return-1'


def complete(root,services,done,receipt,number,actions,log,*,scene_only_events):
    if done.sequence==640:
        from djtt_native_actor_return import complete as replay
        from djtt_native_source_scene_frontier import replay as frontier
        # A later Map prelude shares after_match=number. Bound the old actor
        # owner to its actual source callback; the unified audit consumes the
        # later Map records separately and rejects every orphaned action.
        _,_,_,_,used=frontier(root,services,done,receipt,number,actions,log,scene_only_events=scene_only_events)
        boundary=used[-1]['log_end']if used else -1
        actions=[a for a in actions if a['after_match']!=number or a['log_end']<=boundary]
    elif done.sequence in(756,807,858)and receipt.get('won')is True:
        from djtt_native_later_recruitment import complete as replay
    elif not receipt.get('full_campaign_stage')and done.sequence in(26,148):
        from djtt_native_return_completion import complete as old,POLICY as LOSS,EXPANDED_POLICY
        return old(root,services,done,receipt,number,actions,log,scene_only_events=scene_only_events,
            policy=EXPANDED_POLICY if done.sequence==148 else LOSS)
    elif receipt.get('full_campaign_stage')is True:
        from djtt_native_campaign_cap_return import complete as replay
    else:
        from djtt_native_cap_return import complete as replay
    return replay(root,services,done,receipt,number,actions,log,scene_only_events=scene_only_events)
