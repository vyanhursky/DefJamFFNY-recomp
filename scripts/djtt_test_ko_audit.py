"""Replay one labelled native intervention without treating it as natural combat."""
import json,re,struct,math
from pathlib import Path
from djtt_native_automatic import require
from djtt_story_campaign import digest
from djtt_test_ko import request,POLICY,protected_request,PROTECTED_POLICY
from djtt_story_capture import read_capture

def intervention(root,serial,plan,packed,log,*,winner=0,request_path=None,protected=False):
    require(type(protected)is bool and(not protected or winner==0),'protected KO audit context differs')
    producer=protected_request if protected else request;policy=PROTECTED_POLICY if protected else POLICY;steps=60 if protected else 180
    root=Path(root);initial=(root/f'session/match-{serial:04d}-initial.bin').read_bytes()
    wire=producer(serial,winner,steps,plan['presentation']['native_match_type'],plan['opponent_core'],digest(initial),digest(packed))
    path=Path(request_path)if request_path is not None else root/f'epochs/{serial:04d}/test-ko-request.txt'
    require(path.read_bytes()==wire,'controlled native request binding differs')
    receipt=json.loads((root/f'test-ko-{serial:04d}.json').read_text())
    capture=read_capture((root/f'session/match-{serial:04d}-result.bin').read_bytes())
    before=struct.unpack('<f',struct.pack('<I',receipt['health_before']))[0]
    require(receipt['policy']==policy and receipt['serial']==serial and receipt['winner']==winner and receipt['loser']==1-winner
        and receipt['request']==digest(wire)and receipt['initial']==digest(initial)and receipt['plan']==digest(packed)
        and receipt['mode']==plan['presentation']['native_match_type']and receipt['opponent_core']==plan['opponent_core']
        and receipt['fighting_steps']>=steps and receipt['human_win']is False and receipt['combat_scoring_qualified']is False
        and math.isfinite(before)and 0<before<=10000 and capture['code']==33
        and(capture['winners'],capture['losers'])==(1<<winner,1<<(1-winner))and receipt['step']<=capture['step'],
        'controlled native receipt/result differs')
    if protected:
        wh=struct.unpack('<f',struct.pack('<I',receipt['winner_health_word']))[0]
        wc=struct.unpack('<f',struct.pack('<I',receipt['winner_capacity_word']))[0]
        actor=next(a for a in capture['fighters']if a['slot']==winner)
        require(receipt.get('qa_health_protection')is True and math.isfinite(wh)and math.isfinite(wc)
            and 0<wh<=wc<=10000 and actor['health_words'][1]==receipt['winner_capacity_word']and actor['cpu']is False,
            'protected KO winner health receipt differs')
    else:require('qa_health_protection'not in receipt,'legacy KO borrowed protected evidence')
    apply=[];captures=[];bound=None;offset=0
    with open(log,'rb')as stream:
        for raw in stream:
            offset+=len(raw);line=raw.decode('ascii','replace').strip()
            require(not line.startswith('[DJTT-TEST-KO-REFUSE]'),'controlled native intervention refused')
            if line.startswith(f'[DJTT-TEST-KO] APPLY serial={serial} ')or line.startswith(f'[DJTT-TEST-KO] APPLIED serial={serial} '):apply.append((offset,line))
            if line.startswith('[DJTT-STORY-CAPTURE] '):captures.append((offset,line))
            if line.startswith(f'[DJTT-NATIVE-HUB] INPUT-BOUND serial={serial} '):
                require(bound is None,'controlled native input bound twice');bound=offset
    kind='protected player health and original loser health/state24'if protected else'original health/state24'
    expected=f'[DJTT-TEST-KO] APPLY serial={serial} winner={winner} loser={1-winner} step={receipt["step"]} request={digest(wire)}; TEST ONLY {kind}, not human combat'
    applied=f'[DJTT-TEST-KO] APPLIED serial={serial} health=00000000 state=24 results=0; original simulation must decide result'
    capture_tag=f'[DJTT-STORY-CAPTURE] result=33 winners={1<<winner} losers={1<<(1-winner)} step={capture["step"]} bytes=20416 io_error=0; private raw evidence'
    require(len(apply)==2 and apply[0][1]==expected and apply[1][1]==applied and bound is not None
        and len(captures)>=serial and captures[serial-1][1]==capture_tag
        and bound<apply[0][0]<apply[1][0]<captures[serial-1][0],'controlled native log/timeline differs')
    return receipt
