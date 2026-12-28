"""Read-only native required-fight startup binding, including bounded prefixes.

A result-return auditor may use only the actual INPUT-BOUND prefix. It must
separately replay every later outcome, command and input; no report or captured
file is rewritten into a startup-only session.
"""
import json
import re
from pathlib import Path
from djtt_native_pending import ENTRY_POLICY,verify,entry_request,native_cache_refresh
from djtt_native_automatic import require
from djtt_story_campaign import digest,json_bytes
from djtt_campaign_plan import read_initial
from djtt_native_appearance_audit import bound_profile,controller_ids
from djtt_native_profile import entry
from djtt_native_commands import with_input_bootstrap,CONTROLLER_RETURN
from djtt_native_crib import NativeCribSetup


def entry_binding(root,saved,source,*,policy,log_end=None,verifier=verify,player=False,assisted=False,startup_check=False,controlled_ko=False,entry_builder=entry_request,player_input_validator=None):
    require(all(type(v)is bool for v in(player,assisted,startup_check))and(player or not(assisted or startup_check)),
        'pending entry input ownership options differ')
    require(player_input_validator is None or player and callable(player_input_validator),'pending player input validator contract differs')
    root=Path(root)
    from djtt_test_ko import require_natural_outcome_environment,require_natural_outcome_log
    require(type(controlled_ko)is bool,'pending controlled outcome option differs')
    if controlled_ko:
        from djtt_native_pending_controlled import POLICY as CONTROLLED
        require(policy in(CONTROLLED,'djtt-native-controlled-required75-win-native-save-1','djtt-native-controlled-required70-75-hub-save-1')and not player and not assisted and not startup_check
            and saved['identity']['environment'].get('RECOMP_DJTT_TEST_KO')=='1',
            'pending controlled outcome policy differs')
    else:
        require_natural_outcome_environment(saved.get('identity',{}).get('environment',{}))
        if saved.get('log'):require_natural_outcome_log(saved['log'])
    cp,plan,packed,origin=verifier(Path(source['pending_source']))
    if controlled_ko and policy=='djtt-native-controlled-required75-win-native-save-1':require(cp.sequence==75,'controlled return requires the original required75 checkpoint')
    if controlled_ko and policy=='djtt-native-controlled-required70-75-hub-save-1':require(cp.sequence==70,'controlled two-win chain requires the original required70 checkpoint')
    require(saved['schema']==policy and saved['phase']=='done'and saved['save_ok']and not saved['runtime_faults']
        and not saved['controller_error']and saved['source_slot_unchanged']and saved['stock_unchanged'],
        'pending native startup did not close/restored')
    require(source['schema']==ENTRY_POLICY and source['binding_base_sha256']==digest((root/'binding-base-source.json').read_bytes())
        and digest((root/'binding-base-hub.json').read_bytes())==origin['protected_source']['checkpoint_sha256'],
        'pending native binding-base provenance differs')
    base=json.loads((root/'binding-base-source.json').read_text())
    require(all(base[k]==origin['protected_source'][k]for k in('library','slot','commit','fighter')),
        'pending original profile binding belongs to another protected source')
    asset=json.loads((root/'asset-proof.json').read_text())
    require(digest((root/'data/extracted/screens/screens.viv').read_bytes())==asset['patched_archive_sha256']
        and digest(Path(base['original_archive_path']).read_bytes())==asset['original_archive_sha256'],
        'pending original resource archive differs')
    who=origin['protected_source']['fighter'];profile=who['native_profile_index'];proof=json_bytes(origin)
    wire=entry_builder(profile,cp.sequence,digest(__import__('djtt_story_checkpoint').encode(cp)),digest(packed),digest(proof))
    token=wire.splitlines()[1].decode()
    require((root/'entry.txt').read_bytes()==wire and(root/'entry-proof.json').read_bytes()==proof
        and(root/'session/plan-0001.txt').read_bytes()==packed,'pending native entry binding differs')
    require((root/'entry-ready.txt').read_bytes()==wire.splitlines()[1]+b'\n'and saved['crib_loading']['actual_native_background'],
        'pending native Crib loading release differs')
    init=read_initial((root/'session/match-0001-initial.bin').read_bytes(),plan)
    require(init==saved['initialization'],'pending physical initialization differs')
    raw=lambda stage,kind:(root/f'native-appearance-0001-{stage}-{kind}.bin').read_bytes()
    character=bound_profile(raw('typed','setup'),raw('actor','setup'),raw('typed','profile'),raw('actor','profile'),profile,who['name'])
    ids=controller_ids(raw('before-controller-ids','setup'),raw('controller-ids','setup'),raw('before-controller-ids','profile'),raw('controller-ids','profile'),who)
    require(raw('pending-shell','profile')[0xc:]==raw('actor','profile')[0xc:],
        'pending original profile shell changed selected body before actor startup')
    refresh=native_cache_refresh(raw('pending-refresh-before','profile'),raw('pending-shell','profile'))
    charisma_before=refresh['charisma_before'];charisma_after=refresh['charisma_after']
    wanted=[f'[DJTT-NATIVE-ENTRY] loaded token={token} profile={profile} event={cp.sequence} checkpoint={plan["checkpoint_sha256"]} plan={digest(packed)} proof={digest(proof)}; profile shell only source-hub=0',
        f'[DJTT-NATIVE-ENTRY] SHELL profile={profile}; original Crib.Enter loading surface source-hub=0',
        f'[DJTT-NATIVE-ENTRY] PROFILE profile={profile} original=00014c20 charisma={charisma_before}->{charisma_after}; native derived cache refresh',
        f'[DJTT-NATIVE-ENTRY] LAUNCH serial=1 event={cp.sequence} token={token} profile={profile} checkpoint={plan["checkpoint_sha256"]} plan={digest(packed)} proof={digest(proof)}; no Map or source hub']
    tags=[];direct=[];bound=[];kept=[];stock_starts=0
    offset=0;last_line=None
    require(log_end is None or type(log_end)is int and log_end>0,'pending entry prefix bound differs')
    with Path(saved['log']).open('rb')as stream:
        for line in stream:
            if log_end is not None and offset==log_end:break
            offset+=len(line)
            require(log_end is None or offset<=log_end,'pending entry prefix cuts a trace line')
            line=line.decode('ascii','replace').strip();last_line=line
            if line.startswith('[DJTT-NATIVE-ENTRY] '):tags.append(line)
            require(not line.startswith(('[DJTT-NATIVE-HUB] SELECT ','[DJTT-NATIVE-HUB] LAUNCH ',
                '[DJTT-NATIVE-HUB] RETURN ','[DJTT-NATIVE-HUB] loaded ','[DJTT-NATIVE-HUB-REFUSE]')),
                'pending entry fabricated an ordinary hub/Map/return or refused')
            if line.startswith('[FE-INJECT-DIRECT] '):direct.append(line[len('[FE-INJECT-DIRECT] '):])
            if line.startswith('[DJTT-NATIVE-HUB] INPUT-BOUND '):bound.append(line)
            if line.startswith('[DJTT-NATIVE-HUB] KEEP-BATTLE-SETUP '):kept.append(line)
            stock_starts+=line.startswith('[FUNCCALL] Game.StartGame(')
            require(not line.startswith('[FUNCCALL] MemCard.Save('),'pending startup unexpectedly saved')
    require(log_end is None or offset==log_end and len(bound)==1 and last_line==bound[0],'pending prefix is not the actual input-bound observation')
    require(tags==wanted and stock_starts==0 and len(bound)==1,'pending original launch/input observation differs')
    device=re.fullmatch(r'\[DJTT-NATIVE-HUB\] INPUT-BOUND serial=1 port=0 device=([0-9a-f]{8}) original=0001fc10 rebuilt=[01] metadata-restored=1',bound[0])
    require(device is not None and int(device[1],16),'pending original input factory did not bind a nonnull P1 device')
    commands=with_input_bootstrap(['Game.StartBattleMode()','Game.ResetMatchData()','Game.SetMatchRules(0)',
        f'MemCard.SetBMCurrentUserIndex(0,{profile})','Game.StartGame()',f'Game.ChooseVenue({plan["venue"]})',
        'Game.SetMatchType(0)','Controller.ControllerSetup(0,0,99,0)',f'Controller.ControllerSetup(1,-1,{plan["opponent"]},1)']+
        ([f'Controller.ControllerSetup(1,-1,{plan["opponent"]},1)']if cp.sequence==75 else[]))+list(CONTROLLER_RETURN)
    from struct import unpack_from
    departed=unpack_from('<I',raw('pending-shell','setup'),0x38c)[0]
    current=unpack_from('<I',raw('typed','setup'),0x38c)[0]
    require(departed and current and departed!=current,'pending entry did not cross the original Crib/Battle flow')
    expected_cleanup=[f'[DJTT-NATIVE-HUB] KEEP-BATTLE-SETUP serial=1 reset={code:08x} departed={departed:08x} current={current:08x} profile={profile} mask={mask}; old Crib cleanup cannot reset typed Battle state'
        for code,mask in((0x1e840,1),(0x1ec50,3))]
    require(direct==commands and kept==expected_cleanup,'pending original startup command/cleanup ledger differs')
    env=saved['identity']['environment'];runtime=root/'runtime'
    needed=dict(RECOMP_DJTT_NATIVE_ENTRY=str(root/'entry.txt'),RECOMP_DJTT_NATIVE_ENTRY_READY=str(root/'entry-ready.txt'),RECOMP_DJTT_NATIVE_ENTRY_PROOF=str(root/'entry-proof.json'),
        RECOMP_DJTT_NATIVE_APPEARANCE_PROBE=str(root),RECOMP_DJTT_NATIVE_CONTROLLER_RETURN='1',
        RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR=str(root/'session'),RECOMP_DJTT_CAMPAIGN_V2='1',
        RECOMP_DJTT_FULL_CAMPAIGN='1',RECOMP_DJTT_CAMPAIGN_LIMBS='1',RECOMP_RECORD='0',RECOMP_TEST_OBSERVATIONS='1')
    require(all(env.get(k)==v for k,v in needed.items())and env.get('RECOMP_DJTT_NATIVE_HUB')is None
        and saved['identity']['working_directory']==str(runtime.resolve())
        and(runtime/'game').resolve()==(root/'data/extracted').resolve(),'pending environment/isolated mount differs')
    from djtt_campaign_prototype_native import native_input_environment,assistance_environment
    if player:
        from djtt_native_pending_player import validate_input
        (player_input_validator or validate_input)(env,policy=policy,assisted=assisted,startup_check=startup_check)
    else:
        unattended=native_input_environment(False,menu_guard=True);unattended.pop('RECOMP_PAD_SCRIPT_VIRTUAL',None)
        require(all(env.get(k)==v for k,v in unattended.items())and all(env.get(k)in(None,'0','off')for k in assistance_environment(True)),
            'pending startup input/assistance differs')
    require(saved['identity']['input_schedule']['stages']==NativeCribSetup(who,fast=True).stages()[:2]
        and not saved['identity']['input_schedule']['tail'],
        'pending startup contains another frontend/combat input')
    return dict(source_fork_sha256=digest(proof),native_character=character,controller_ids=ids,
        physical_initialization=init,native_entry=entry(root,who),
        original_native_cache_refresh=refresh,original_entry_tags=tags,original_commands=direct)
