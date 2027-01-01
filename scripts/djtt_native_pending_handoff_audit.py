"""Common replay of original pending winning transport; caller owns outcome policy.

This helper does not classify a human/natural or induced outcome. Each caller
must authenticate its input policy and intervention ledger before using it.
"""
import re
from pathlib import Path
from djtt_native_automatic import require
from djtt_native_story_next import admission,request
from djtt_story_campaign import digest,json_bytes
from djtt_campaign_plan import read_initial


def winning_handoff(root,saved,binding,boundary,who,services,*,scripted_ui):
    require(type(scripted_ui)is bool,'pending winning UI ownership differs')
    import json
    load=lambda name:json.loads((root/name).read_text());profile=who['native_profile_index']
    require(len(saved['events'])==len(saved['results'])==len(saved['automatic_events'])==1
        and set(saved['initializations'])=={'1','2'}and saved['initializations']['1']==binding['physical_initialization']
        and saved['events'][0]['won']is True and saved['stop_reason']=='next-fight-initialized',
        'pending player winning/next-start frontier differs')
    following,next_plan,proof=admission(root,services,1,saved['actions'],saved['results'],saved['events'],saved['log'],profile)
    proof['token']=(root/'entry.txt').read_bytes().splitlines()[1].decode();proof_bytes=json_bytes(proof)
    hashes={k:proof[k]for k in('parent_plan','result','summary','receipt','checkpoint','plan')}
    hashes.update(token=proof['token'],proof=digest(proof_bytes))
    wire=request(profile=profile,parent=1,parent_event=70,event=75,**hashes);folder=root/'epochs/0002'
    require((folder/'automatic-proof.json').read_bytes()==proof_bytes and(root/'automatic-proof.json').read_bytes()==proof_bytes
        and(folder/'automatic-request.txt').read_bytes()==wire and(root/'automatic.txt').read_bytes()==wire,
        'pending player original winning proof/transport differs')
    from djtt_story_checkpoint import encode
    require((folder/'automatic-checkpoint.json').read_bytes()==encode(following)
        and read_initial((root/'session/match-0002-initial.bin').read_bytes(),next_plan)==saved['initializations']['2']
        and [a['action']for a in saved['actions']]==proof['scene_actions'],
        'pending player next checkpoint/actor/scenes differ')
    release=load('epochs/0002/launch.json')
    require(saved['automatic_events']==[release]and release['serial']==2 and release['parent']==1
        and release['checkpoint']==proof['checkpoint']and release['plan_sha256']==proof['plan']
        and release['request_sha256']==digest(wire)and release['proof_sha256']==digest(proof_bytes),
        'pending player next release ledger differs')
    direct=[];bound=[];lifecycle=[];captures=[];summaries=[];offset=0;bound_offsets=[];automatic_offset=None
    with Path(saved['log']).open('rb')as stream:
        for line in stream:
            offset+=len(line)
            text=line.decode('ascii','replace').strip()
            require(not text.startswith(('[DJTT-NATIVE-HUB-REFUSE]','[DJTT-PLAN-REFUSE]',
                '[DJTT-NATIVE-HUB] SELECT ','[DJTT-NATIVE-HUB] LAUNCH ','[DJTT-NATIVE-HUB] RETURN ',
                '[DJTT-NATIVE-HUB] loaded ','[FUNCCALL] MemCard.Save(','[FUNCCALL] Game.StartGame(')),
                'pending player created another Map/hub/save or refused')
            if text.startswith('[FE-INJECT-DIRECT] '):direct.append(text[len('[FE-INJECT-DIRECT] '):])
            if text.startswith('[DJTT-NATIVE-HUB] INPUT-BOUND '):bound.append(text);bound_offsets.append(offset)
            if text.startswith('[DJTT-STORY-CAPTURE] '):captures.append((text,offset))
            if text.startswith('[DJTT-SUMMARY-CAPTURE] '):summaries.append(text)
            if text.startswith('[DJTT-NATIVE-HUB] AUTOMATIC '):automatic_offset=offset
            if text.startswith(('[DJTT-NATIVE-HUB] AUTOMATIC-CLEANUP ','[DJTT-NATIVE-HUB] AUTOMATIC-EXIT ',
                '[DJTT-NATIVE-HUB] AUTOMATIC-SHELL ','[DJTT-NATIVE-HUB] AUTOMATIC ')):lifecycle.append(text)
    tag=f'[DJTT-NATIVE-HUB] AUTOMATIC parent=1 serial=2 event=75 token={proof["token"]} profile={profile} request={digest(wire)} proof={digest(proof_bytes)} checkpoint={proof["checkpoint"]} plan={proof["plan"]}'
    require(lifecycle==['[DJTT-NATIVE-HUB] AUTOMATIC-CLEANUP serial=1 controllers=0; original Battle.EndUserIDThumbCtrl',
        f'[DJTT-NATIVE-HUB] AUTOMATIC-EXIT parent=1 request={digest(wire)}; original main-menu lifecycle bridge',
        f'[DJTT-NATIVE-HUB] AUTOMATIC-SHELL parent=1 request={digest(wire)}; original main-menu frontend observed',tag]
        and len(bound)==2 and all(re.fullmatch(r'\[DJTT-NATIVE-HUB\] INPUT-BOUND serial='+str(i)+r' port=0 device=[0-9a-f]{8} original=0001fc10 rebuilt=[01] metadata-restored=1',text)
            for i,text in enumerate(bound,1)),'pending player native lifecycle/input ledger differs')
    from djtt_story_capture import read_capture
    physical=read_capture((root/'session/match-0001-result.bin').read_bytes())
    expected_capture=f'[DJTT-STORY-CAPTURE] result={physical["code"]} winners=1 losers=2 step={physical["step"]} bytes=20416 io_error=0; private raw evidence'
    require((physical['winners'],physical['losers'])==(1,2)and physical['step']>binding['physical_initialization']['step']
        and len(captures)==1 and captures[0][0]==expected_capture
        and summaries==['[DJTT-SUMMARY-CAPTURE] bytes=2640 io_error=0; original native counters/snapshot, read-only']
        and bound_offsets[0]==boundary['log_end']<captures[0][1]<automatic_offset<bound_offsets[1]
        and all(int(re.search(r'device=([0-9a-f]{8})',text)[1],16)>0 for text in bound),
        'pending player physical capture log/timeline differs')
    from djtt_native_commands import with_input_bootstrap,CONTROLLER_RETURN
    commands=binding['original_commands']+['Battle.EndUserIDThumbCtrl()','Game.StartMainMenu(3)']+with_input_bootstrap([
        'Game.StartBattleMode()','Game.ResetMatchData()','Game.SetMatchRules(0)',f'MemCard.SetBMCurrentUserIndex(0,{profile})',
        'Game.StartGame()',f'Game.ChooseVenue({next_plan["venue"]})','Game.SetMatchType(0)',
        'Controller.ControllerSetup(0,0,99,0)',f'Controller.ControllerSetup(1,-1,{next_plan["opponent"]},1)',
        f'Controller.ControllerSetup(1,-1,{next_plan["opponent"]},1)'])+list(CONTROLLER_RETURN)
    # The retained full-campaign StartGame handler issues the ordinary CPU setup
    # and its event75 alternate-entry setup. Both exact calls are expected; do
    # not collapse duplicates or admit arbitrary extra commands.
    require(direct==commands,'pending player original commands differ')
    from djtt_native_appearance_audit import bound_profile,controller_ids
    raw=lambda stage,kind:(root/f'native-appearance-0002-{stage}-{kind}.bin').read_bytes()
    character=bound_profile(raw('typed','setup'),raw('actor','setup'),raw('typed','profile'),raw('actor','profile'),profile,who['name'])
    controller_ids(raw('before-controller-ids','setup'),raw('controller-ids','setup'),raw('before-controller-ids','profile'),raw('controller-ids','profile'),who)
    parent=raw('automatic-parent','profile');shell=raw('automatic-shell','profile');actor=raw('actor','profile')
    require(len(parent)==len(shell)==len(actor)==0x5950 and parent[0xc:]==shell[0xc:]==actor[0xc:]
        and parent[:8]==shell[:8]and parent[9:0xc]==shell[9:0xc]and shell[8]in(0,1),
        'pending player automatic bridge changed selected appearance/body')
    tokens={proof['result_summary_token']}
    for action in saved['actions']:tokens.update(action['accepted'])
    require({p.name for p in(root/'scene-acks').iterdir()}=={t+'.ack'for t in tokens},
        'pending winning scene acknowledgements differ')
    controls={p.name:p.read_bytes()for p in(root/'ui-input').iterdir()}
    expected={t+'.press':f'DJTI1\n{t}\n'.encode('ascii')for t in tokens} if scripted_ui else {}
    require(controls==expected,'pending winning UI input ownership differs')
    from djtt_native_covered_loop import cover_observations
    return dict(next_event=75,next_initialization=saved['initializations']['2'],
        selected_native_character=character,bridge_body_sha256=digest(actor[0xc:]),original_commands=direct,
        native_lifecycle=lifecycle,native_transition_cover=cover_observations(root,saved),source_scene_actions=proof['scene_actions'],
        actual_map_selections=0,ordinary_source_hubs=0,next_outcomes=0,new_permanent_credits=0,native_saves_restored=True,
        campaign_published=False)
