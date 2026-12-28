"""Read-only admission proof for one native Map-to-typed-fight transport.

Original offer/prelude/result replay remains with the campaign services. This
checks the separate native selection/launch transport without pretending that
any Battle menu pad stages ran. It never launches, advances or publishes.
"""
from pathlib import Path
from djtt_native_commands import commands_match
import json
from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_native_hub_data import capsule,launch_request,host_sender_labels,sender_label

POLICY='djtt-native-map-direct-start-1'
RETURN_POLICY='djtt-native-map-result-return-1'


def binding(source,*,returning=False):
    return dict(policy=RETURN_POLICY if returning else POLICY,source_sha256=digest(json_bytes(source)),hub_sha256=source['checkpoint_sha256'],capsule_sha256=source['capsule_sha256'],source_venue=source['source_destination']['venue'],native_profile_index=source['native_profile_index'])


def replay(root,configuration,saved,services,initial):
    from djtt_hub import decode_hub,choose_venue,messages
    root=Path(root).resolve();source=json.loads((root/'source.json').read_text());returning=configuration.get('menu_policy')==RETURN_POLICY;expected=binding(source,returning=returning)
    if configuration.get('native_frontend')!=expected or configuration.get('menu_policy')!=expected['policy']:raise ValueError('native frontend source binding differs')
    env=saved['identity']['environment'];index=expected['native_profile_index'];venue=expected['source_venue']
    if index!=2 or env.get('RECOMP_DJTT_NATIVE_HUB')!=str(root/'capsule.txt')or env.get('RECOMP_DJTT_NATIVE_LAUNCH')!=str(root/'launch.txt')or env.get('RECOMP_FE_INJECT'):raise ValueError('native frontend transport environment differs')
    raw=capsule(expected['hub_sha256'],index,source['selected_messages'],venues=source['native_venues'])
    if digest(raw)!=expected['capsule_sha256']or(root/'capsule.txt').read_bytes()!=raw:raise ValueError('native frontend source capsule changed')
    before=(root/'hub-before.json').read_bytes()
    if digest(before)!=expected['hub_sha256']:raise ValueError('native frontend hub checkpoint differs')
    hub=decode_hub(before,services)
    labels,portrait_proof=host_sender_labels(services.args.host)
    if portrait_proof!=source['native_portraits']:raise ValueError('native frontend original portrait labels differ')
    mail={r['id']:r for r in messages(hub,services)}
    if len(mail)!=source['original_queued_messages']:raise ValueError('native frontend source inbox differs')
    for row in source['selected_messages']:
        original=mail.get(row['id'])
        if original is None:raise ValueError('native frontend message was not received')
        expected_row=dict(id=original['id'],flag=original['flag'],**{'from':sender_label(original['sender_name'],labels)},subject=original['subject'],body='\n'.join(original['lines']))
        if row!=expected_row or row['flag']!=3:raise ValueError('native frontend message text/portrait/read state differs')
    selected,proof=choose_venue(hub,venue,services)
    if json_bytes(proof)!=json_bytes(source['selection'])or encode(selected)!=encode(initial)or digest(encode(selected))!=source['selected_checkpoint_sha256']:raise ValueError('native frontend original Map replay differs')
    plan=(root/'session/plan-0001.txt').read_bytes();checkpoint=plan.splitlines()[-1].decode('ascii')
    request=launch_request(expected['hub_sha256'],venue,1,checkpoint,digest(plan))
    if(root/'launch.txt').read_bytes()!=request:raise ValueError('native frontend confirmed plan request differs')
    release=json.loads((root/'direct-start-request.json').read_text())
    if release.get('checkpoint')!=checkpoint or release.get('source_venue')!=venue or release.get('plan_sha256')!=digest(plan)or release.get('request_sha256')!=digest(request):raise ValueError('native frontend release receipt differs')
    pins=[r['fe_id']for r in source['native_venues']if r['source_id']==venue]
    if len(pins)!=1:raise ValueError('native frontend selected pin differs')
    select=f"[DJTT-NATIVE-HUB] SELECT source={venue} pin={pins[0]} token={expected['hub_sha256']}"
    fields=plan.splitlines()[2].decode().split();event,opponent,native_venue,_=map(int,fields)
    if pins[0]!=native_venue:raise ValueError('native frontend temporary Map photo differs from the typed arena')
    launch=f"[DJTT-NATIVE-HUB] LAUNCH source={venue} serial=1 event={event} checkpoint={checkpoint} plan={digest(plan)}; no Battle-menu pad route"
    wanted=['Game.StartBattleMode()','Game.ResetMatchData()','Game.SetMatchRules(0)',f'MemCard.SetBMCurrentUserIndex(0,{index})','Game.StartGame()',f'Game.ChooseVenue({native_venue})','Game.SetMatchType(0)','Controller.ControllerSetup(0,0,99,0)',f'Controller.ControllerSetup(1,-1,{opponent},1)']
    if returning:
        if env.get('RECOMP_DJTT_NATIVE_RETURN')!=str(root/'return.txt')or env.get('RECOMP_DJTT_NATIVE_HUB_NEXT')!=str(root/'returned-capsule.txt'):raise ValueError('native return environment differs')
        wanted += [f'MemCard.SetCurrentUserIndex({index},0)','Controller.ControllerSetup(-1,0,99,0)','Controller.ControllerSetup(0,0,99,0)','Game.StartStoryMode(0,0)']
    selects=[];launches=[];commands=[];refusals=[];bound=[]
    with Path(saved['log']).open('rb')as stream:
        while True:
            raw=stream.readline(65537)
            if not raw:break
            if len(raw)>65536 or not raw.endswith(b'\n'):raise ValueError('native frontend log line extent differs')
            text=raw.decode('utf-8',errors='replace').rstrip('\r\n')
            if text.startswith('[DJTT-NATIVE-HUB] SELECT '):selects.append(text)
            if text.startswith('[DJTT-NATIVE-HUB] LAUNCH '):launches.append(text)
            if text.startswith('[FE-INJECT-DIRECT] '):commands.append(text.removeprefix('[FE-INJECT-DIRECT] '))
            if text.startswith('[DJTT-NATIVE-HUB-REFUSE]'):refusals.append(text)
            if text.startswith('[DJTT-NATIVE-HUB] bound '):bound.append(text)
    if selects!=[select]or launches!=[launch]or not commands_match(commands,wanted) or refusals or bound!=[f'[DJTT-NATIVE-HUB] bound native profile={index}']:raise ValueError('native frontend actual selection/start trace differs')
    stages=saved['identity']['input_schedule']['stages']
    if len(stages)!=4 or not stages[-2].startswith('getscreeninfo(story/crib=')or not stages[-1].startswith('getscreeninfo(battle/chsvenue=')or any('controllersetup('in x.lower()for x in stages):raise ValueError('native frontend input contains a Battle selection route')
    return dict(policy=expected['policy'],hub_sha256=expected['hub_sha256'],source_map_replayed=True,selected_source_venue=venue,native_pin=pins[0],plan_sha256=digest(plan),request_sha256=digest(request),native_processes=1,native_selection_count=1,direct_launch_count=1,battle_menu_pad_stages=0)


def replay_return(root,configuration,saved,services,completed):
    from djtt_hub import snapshot
    from djtt_native_hub_data import source_capsule,return_request
    root=Path(root).resolve();source=json.loads((root/'source.json').read_text())
    if configuration.get('menu_policy')!=RETURN_POLICY:raise ValueError('native return policy differs')
    hub=snapshot(completed,services,retail_venues=True)
    if(root/'returned-provisional-hub.json').read_bytes()!=hub.encode():raise ValueError('native return source hub replay differs')
    raw,record=source_capsule(hub,services,source['native_profile_index'],source['native_venues'],[r['id']for r in source['selected_messages']])
    if(root/'returned-capsule.txt').read_bytes()!=raw or(root/'returned-source.json').read_bytes()!=json_bytes(record):raise ValueError('native returned capsule/message/Map metadata differs')
    result_hash=digest((root/'session/match-0001-result.bin').read_bytes());summary_hash=digest((root/'session/match-0001-summary.bin').read_bytes());plan_hash=digest((root/'session/plan-0001.txt').read_bytes())
    request=return_request(source['checkpoint_sha256'],1,plan_hash,result_hash,summary_hash,digest(raw))
    if(root/'return.txt').read_bytes()!=request:raise ValueError('native return request differs')
    line=f"[DJTT-NATIVE-HUB] RETURN serial=1 from={source['checkpoint_sha256']} to={record['hub_sha256']} capsule={digest(raw)} result={result_hash} summary={summary_hash}"
    seen=[];calls=[];after=False
    with Path(saved['log']).open('rb')as stream:
        while True:
            item=stream.readline(65537)
            if not item:break
            if len(item)>65536 or not item.endswith(b'\n'):raise ValueError('native returned trace extent differs')
            text=item.decode('utf-8',errors='replace').rstrip('\r\n')
            if text.startswith('[DJTT-NATIVE-HUB] RETURN '):seen.append(text);after=True
            if after and text.startswith('[FUNCCALL] '):calls.append(text.removeprefix('[FUNCCALL] ').replace(' ','').lower())
    if seen!=[line]:raise ValueError('native return actual token transition differs')
    expected=['getscreeninfo(story/crib','getscreeninfo(story/msgcentr','getscreeninfo(story/crib','getscreeninfo(battle/chsvenue','getscreeninfo(story/crib','memcard.save(story/crib.swf)','game.startmainmenu(3)','getscreeninfo(intmain/mainmenu']
    at=0
    for wanted in expected:
        while at<len(calls)and wanted not in calls[at]:at+=1
        if at==len(calls):raise ValueError('native returned service order differs: '+wanted)
        at+=1
    if any('game.startgame('in c for c in calls):raise ValueError('native return unexpectedly started another fight')
    route=json.loads((root/'native-return-route.json').read_text())
    keys=[r['key']for r in route['pulses']]
    expected_pulses=[('crib-messages-right','right'),('crib-messages-select','a'),('read-native-message','a'),('close-native-message','b'),('leave-native-phone','b'),('return-map-left','left'),('return-map-select','a'),('highlight-returned-offer','up'),('leave-returned-map','b'),('exit-icon-left','left'),('exit-icon-select','a'),('save-yes-up','up'),('save-yes-confirm','a')]
    # Native Back can return directly from the opened message to the Crib.
    # The controller cancels its second Back as soon as that actual screen is
    # observed; requiring it would press Back on the Crib instead.
    if not any(r['label']=='leave-native-phone'for r in route['pulses']):expected_pulses.remove(('leave-native-phone','b'))
    if route['phase']!='done'or [(r['label'],r['key'])for r in route['pulses']]!=expected_pulses or(root/'live-pad.txt').read_text()!=''.join(k+':180\n'for k in keys):raise ValueError('native return input differs from bounded frontend tour')
    first=record['selected_messages'][0]['id']
    if f'crib.setmessageread({first})'not in calls:raise ValueError('native returned phone never opened its declared source message')
    if any(r['elapsed']<route['times']['source_summary_confirmed']for r in route['pulses']):raise ValueError('native return input preceded the confirmed result')
    return dict(policy=RETURN_POLICY,hub_sha256=record['hub_sha256'],native_return_count=1,native_crib=True,native_phone=True,native_map=True,native_save_quit=True,additional_fights=0,new_permanent_credits=0)
