"""Read-only replay through actual acknowledged noninteractive source pages."""
from pathlib import Path
from djtt_native_automatic import require
from djtt_story_campaign import json_bytes
import djtt_campaign_frontend as frontend


def replay(root,services,done,receipt,number,actions,log,*,scene_only_events):
    from djtt_campaign_prototype_native import after_scene
    root=Path(root);following,selection=services.following(done,receipt,number+1)
    require((root/f'provisional/{number:04d}-selection.json').read_bytes()==json_bytes(selection),
        'source scene frontier initial selection differs')
    used=[]
    while 'frontend_action'in selection:
        require(len(used)<16,'source scene frontier action bound exceeded')
        action=selection['frontend_action']
        require(not action.get('crew_selection')and not action.get('actor_selection'),
            'source scene frontier needs a separate interactive choice gate')
        matches=[r for r in actions if r['after_match']==number and r['action']==action['id']]
        require(len(matches)==1 and matches[0].get('new_fight_result')is False
            and action['id']not in [r['action']for r in used],
            'source scene frontier lacks a unique actual acknowledgement')
        record=matches[0];prepared=selection.get('scene_only')or selection.get('pre_fight')
        scene_cp=following if prepared else done;parent=selection['preparation']if prepared else receipt
        require(scene_cp is not None,'source scene frontier lacks its prepared checkpoint')
        done,receipt=frontend.replay(root,scene_cp,parent,services,log,record)
        following,selection=after_scene(services,done,receipt,number+1,False,scene_only_events)
        folder=frontend.directory(root,number,transaction_id=record.get('transaction_id'),
            scene_only=record.get('scene_only',False),crew_selection=False,actor_selection=False)
        require((folder/'following.json').read_bytes()==json_bytes(selection),
            'source scene frontier acknowledgement following differs')
        used.append(record)
    return done,receipt,following,selection,used
