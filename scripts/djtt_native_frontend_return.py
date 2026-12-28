"""Bounded native result -> actual Crib/phone/Map/Save-Quit route.

Only frontend navigation follows a completed, source-confirmed real loss. No
combat buttons, second fight or campaign publication are allowed by this probe.
"""
from djtt_story_campaign import read_checkpoint,digest,json_bytes,write_once
from djtt_story_campaign_continuous import publish
from djtt_native_hub_data import source_capsule,return_request
from djtt_inprocess_hub_return import CallEpoch


def advance(ctl,tail,elapsed,root,args,services,source):
    if not hasattr(ctl,'native_return'):
        ctl.child.advance(tail,elapsed)
        child=ctl.child
        if child.finished is None:return False
        if len(child.events)!=1 or len(child.results)!=1 or child.pending is not None or child.pending_result is not None or not isinstance(child.stop_reason,dict)or not child.stop_reason.get('hub_ready')or(root/'session/plan-0002.txt').exists():raise ValueError('native return requires one confirmed ordinary hub outcome')
        from djtt_story_capture import read_capture
        raw=read_capture((root/'session/match-0001-result.bin').read_bytes())
        if(raw['winners'],raw['losers'])!=(2,1):raise ValueError('native passive return requires an actual player loss')
        from djtt_hub import snapshot
        hub=snapshot(read_checkpoint(root/'provisional/0001-complete.json'),services,retail_venues=True)
        if digest(hub.encode())!=child.stop_reason['snapshot_sha256']:raise ValueError('native returned hub differs from confirmed source boundary')
        write_once(root/'returned-provisional-hub.json',hub.encode())
        capsule,record=source_capsule(hub,services,source['native_profile_index'],source['native_venues'],[r['id']for r in source['selected_messages']])
        write_once(root/'returned-source.json',json_bytes(record));publish(root/'returned-capsule.txt',capsule)
        request=return_request(source['checkpoint_sha256'],1,digest((root/'session/plan-0001.txt').read_bytes()),digest((root/'session/match-0001-result.bin').read_bytes()),digest((root/'session/match-0001-summary.bin').read_bytes()),digest(capsule))
        publish(root/'return.txt',request)
        ctl.native_return=dict(phase='returning',start=elapsed,call_start=len(tail.calls),pulses=[],times=dict(source_summary_confirmed=elapsed),sent=[])
        publish(root/'card.txt',b'DJTG1\nTHE TAKEOVER\nReturning to the native Crib\nPlease wait.\n')
        return False
    state=ctl.native_return;phase=state['phase'];window=CallEpoch(tail,state['call_start']);calls=[c.replace(' ','')for c in window.calls]
    def saw(text):return any(text in c for c in calls)
    def pulse(label,key,when):
        if elapsed>=when and label not in state['sent']:
            with(root/'live-pad.txt').open('a')as f:f.write(key+':180\n')
            state['sent'].append(label);state['pulses'].append(dict(label=label,key=key,elapsed=elapsed))
    def enter(name):
        state['phase']=name;state['phase_at']=elapsed;state['call_start']=len(tail.calls);state['times'][name]=elapsed
    if phase=='returning':
        if saw('getscreeninfo(story/crib'):
            enter('crib');state['times']['returned_native_crib']=elapsed
        elif elapsed-state['start']>100:raise ValueError('native direct return did not reach the original Crib')
    elif phase=='crib':
        age=elapsed-state['phase_at']
        if age>=9:publish(root/'card.txt',b'')
        pulse('crib-messages-right','right',state['phase_at']+12);pulse('crib-messages-select','a',state['phase_at']+15)
        if saw('getscreeninfo(story/msgcentr'):enter('messages')
    elif phase=='messages':
        pulse('read-native-message','a',state['phase_at']+8);pulse('close-native-message','b',state['phase_at']+17);pulse('leave-native-phone','b',state['phase_at']+24)
        if saw('getscreeninfo(story/crib'):enter('map-icon')
    elif phase=='map-icon':
        pulse('return-map-left','left',state['phase_at']+10);pulse('return-map-select','a',state['phase_at']+14)
        if saw('getscreeninfo(battle/chsvenue'):enter('map')
    elif phase=='map':
        pulse('highlight-returned-offer','up',state['phase_at']+5);pulse('leave-returned-map','b',state['phase_at']+11)
        if saw('getscreeninfo(story/crib'):enter('exit-icon')
    elif phase=='exit-icon':
        pulse('exit-icon-left','left',state['phase_at']+9);pulse('exit-icon-select','a',state['phase_at']+13)
        if saw('~crib_conf_exit_msg'):enter('exit-popup')
    elif phase=='exit-popup':
        pulse('save-yes-up','up',state['phase_at']+1);pulse('save-yes-confirm','a',state['phase_at']+3)
        if saw('memcard.save(story/crib.swf)'):state['times'].setdefault('native_save_requested',elapsed)
        if saw('game.startmainmenu(3)'):state['times'].setdefault('native_exit_requested',elapsed)
        if saw('getscreeninfo(intmain/mainmenu'):
            if not all(k in state['times']for k in('native_save_requested','native_exit_requested')):raise ValueError('native return reached main menu without original Save/Quit')
            enter('done')
    elif phase=='done':return elapsed-state['phase_at']>=3
    if elapsed-state['start']>260:raise ValueError('bounded native Crib/phone/Map/Save-Quit route did not finish')
    publish(root/'native-return-progress.json',json_bytes(state));return False
