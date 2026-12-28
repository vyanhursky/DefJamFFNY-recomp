"""Independent full replay of labelled induced native campaign outcomes."""
import json,re
from pathlib import Path
from native_runtime_errors import require_healthy_graphics
from campaign_native_pending import verify_source
from djtt_native_pending_binding import entry_binding
from djtt_native_pending_controlled import POLICY,configured_arguments,configuration
from djtt_native_pending_handoff_audit import winning_handoff
from djtt_test_ko import POLICY as KO_POLICY,request
from djtt_native_automatic import require
from djtt_story_campaign import digest,json_bytes
from djtt_story_capture import read_capture


def audit(root):
    root=Path(root);load=lambda n:json.loads((root/n).read_text());s=load('session.json')
    require(s['schema']==POLICY and s['outcome_policy']==KO_POLICY and s['human_playtest']is False
        and s['combat_scoring_qualified']is False and s['campaign_published']is False,
        'controlled win declaration differs')
    require_healthy_graphics(s['log'])
    boundary=load('startup-boundary.json');source=load('source.json')
    binding=entry_binding(root,s,source,policy=POLICY,log_end=boundary['log_end'],verifier=verify_source,controlled_ko=True)
    require(s['startup_boundary']==boundary and boundary['zero_results_at_boundary']is True
        and boundary['input_bound_elapsed']+3<=boundary['elapsed']<=s['elapsed']
        and s['initializations']['1']==binding['physical_initialization'], 'controlled startup boundary differs')
    cp,plan,packed,origin=verify_source(Path(source['pending_source']));who=origin['protected_source']['fighter']
    args=configured_arguments(origin,root)
    import djtt_campaign_prototype_native as native
    services=native.services_for(args)
    require(load('configuration.json')==configuration(root,cp,services,args,origin),'controlled source configuration differs')
    expected={'plan-0001.txt','plan-0002.txt','match-0001-initial.bin','match-0002-initial.bin','match-0001-result.bin','match-0001-summary.bin'}
    require({p.name for p in(root/'session').iterdir()}==expected and not(root/'hub-before.json').exists()
        and not(root/'capsule.txt').exists()and not(root/'live-pad.txt').read_bytes(),'controlled capture/input frontier differs')
    env=s['identity']['environment']
    require(env.get('RECOMP_DJTT_TEST_KO')=='1'and env.get('RECOMP_DJTT_TEST_KO_REQUEST')==str(root/'ko-request.txt')
        and env.get('RECOMP_DJTT_TEST_KO_EVIDENCE')==str(root)and env.get('RECOMP_DJTT_TEST_KO_STOCK')is None,
        'controlled hook environment differs')
    wire=request(1,0,180,plan['presentation']['native_match_type'],plan['opponent_core'],
        digest((root/'session/match-0001-initial.bin').read_bytes()),digest(packed))
    require((root/'ko-request.txt').read_bytes()==wire,'controlled request does not bind actual initial/plan')
    receipt=load('test-ko-0001.json');capture=read_capture((root/'session/match-0001-result.bin').read_bytes())
    require({p.name for p in root.glob('test-ko-*.json')}=={'test-ko-0001.json'}
        and receipt['policy']==KO_POLICY and receipt['serial']==1 and receipt['winner']==0 and receipt['loser']==1
        and receipt['request']==digest(wire)and receipt['initial']==digest((root/'session/match-0001-initial.bin').read_bytes())
        and receipt['plan']==digest(packed)and receipt['mode']==plan['presentation']['native_match_type']
        and receipt['opponent_core']==plan['opponent_core']and receipt['fighting_steps']>=180
        and receipt['human_win']is False and receipt['combat_scoring_qualified']is False
        and capture['code']==33 and capture['winners']==1 and capture['losers']==2
        and binding['physical_initialization']['step']<receipt['step']<=capture['step'],
        'controlled original KO/result identity differs')
    observed=[];offset=0;result_offset=None
    with open(s['log'],'rb')as stream:
        for raw in stream:
            offset+=len(raw);line=raw.decode('ascii','replace').strip()
            require(not line.startswith('[DJTT-TEST-KO-REFUSE]'),'controlled KO was refused')
            if line.startswith('[DJTT-TEST-KO] '):observed.append((offset,line))
            if line.startswith('[DJTT-STORY-CAPTURE] '):result_offset=offset
    prefix=f'[DJTT-TEST-KO] APPLY serial=1 winner=0 loser=1 step={receipt["step"]} request={digest(wire)}; TEST ONLY original health/state24, not human combat'
    require(len(observed)==2 and observed[0][1]==prefix
        and observed[1][1]=='[DJTT-TEST-KO] APPLIED serial=1 health=00000000 state=24 results=0; original simulation must decide result'
        and boundary['log_end']<observed[0][0]<observed[1][0]<result_offset,
        'controlled intervention/result timeline differs')
    handoff=winning_handoff(root,s,binding,boundary,who,services,scripted_ui=True)
    return dict(schema=POLICY,outcome_policy=KO_POLICY,startup=binding,intervention=receipt,
        simulated_native_wins=1,human_wins=0,combat_scoring_qualified=False,**handoff,
        scope='Induced original-game KO/result/summary and source scene/automatic transport only. No natural combat, human win, permanent credit or campaign save is qualified.')
