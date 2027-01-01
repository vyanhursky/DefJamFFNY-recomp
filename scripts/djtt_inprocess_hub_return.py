"""Bounded native postfight return and consumed menu transport for QA probes.

No library commit, direct guest writes or combat input occurs here. Candidate
hub presentation uses a frozen replay fixture until whole-session restoration.
"""
from pathlib import Path
class CallEpoch:
    def __init__(self,tail,start):
        if type(start)is not int or not 0<=start<=len(tail.calls):raise ValueError('invalid native menu call epoch')
        self.calls=tail.calls[start:];self.path=tail.path;self.pos=tail.pos;self.rest=tail.rest
    def saw(self,anchor):
        text,_,nth=anchor.lower().partition('#')
        return sum(text in call for call in self.calls)>=(int(nth)if nth else 1)


def return_after_result(ctl,tail,elapsed,root,args,services,presentation,library,character,setup):
    import harness
    from djtt_native_crib import NativeCribSetup,guard_card
    from djtt_prefight_start_native import LiveMenu
    from djtt_story_campaign_continuous import publish
    from djtt_story_campaign import read_checkpoint,digest,write_once,json_bytes
    from djtt_hub import snapshot
    from campaign_frontend import CampaignFrontend
    from campaign_menu_runtime import MenuRuntime,FrozenLibrary,packed_slot,result_record
    ctl.faults.check(tail.path)
    if not hasattr(ctl,'return_phase'):
        ctl.child.advance(tail,elapsed)
        if ctl.child.error:raise ValueError(ctl.child.error)
        if ctl.child.finished is None:return False
        from djtt_story_capture import read_capture
        observed=read_capture((root/'session/match-0001-result.bin').read_bytes())
        if observed['winners']!=2 or observed['losers']!=1:raise ValueError('passive return probe requires an actual player loss')
        stop=ctl.child.stop_reason
        if not isinstance(stop,dict)or not stop.get('hub_ready')or len(ctl.child.events)!=1 or len(ctl.child.results)!=1 or ctl.child.pending is not None or ctl.child.pending_result is not None:
            raise ValueError('one-process return requires exactly one acknowledged ordinary hub result')
        if any((root/'session').glob('match-0002-*'))or(root/'session/plan-0002.txt').exists():raise ValueError('return spike unexpectedly prepared a second fight')
        ctl.campaign_input_names={p.name for p in(root/'ui-input').iterdir()};ctl.return_phase='summary-exit';ctl.return_at=elapsed;ctl.return_call_start=len(tail.calls);ctl.return_sent=set();ctl.times['source_summary_confirmed']=elapsed
        publish(root/'card.txt',guard_card());return False
    age=elapsed-ctl.return_at;window=CallEpoch(tail,ctl.return_call_start)
    if any('game.startgame('in c for c in window.calls):raise ValueError('return-to-Crib unexpectedly started another fight')
    if ctl.return_phase=='summary-exit':
        if not window.saw('getscreeninfo(battle/cmtype'):
            for number in range(12):
                label=f'summary-continue-{number}'
                if age>=4+3*number and label not in ctl.return_sent:
                    ctl.pulse('a');ctl.return_sent.add(label);break
        if window.saw('getscreeninfo(battle/cmtype'):
            ctl.times.setdefault('native_postfight_battle_menu',elapsed)
            if elapsed-ctl.times['native_postfight_battle_menu']>=1 and 'battle-back'not in ctl.return_sent:ctl.pulse('b');ctl.return_sent.add('battle-back')
        main=[i for i,c in enumerate(window.calls)if 'getscreeninfo(intmain/mainmenu'in c]
        if main:
            ctl.return_main_start=ctl.return_call_start+main[-1];ctl.times['postfight_main_menu']=elapsed
            ctl.return_setup=NativeCribSetup(character,fast=args.probe_fast_crib)
            ctl.return_menu=LiveMenu(harness.raw_stages(ctl.return_setup.stages()),'djtt-unused-postfight-title(');ctl.return_menu.release(elapsed)
            ctl.return_phase='crib-setup'
        if age>100:raise ValueError('postfight summary exit did not reach the main menu within100 seconds')
        return False
    if ctl.return_phase=='crib-setup':
        epoch=CallEpoch(tail,ctl.return_main_start);ctl.return_menu.poll(epoch,elapsed,root/'live-pad.txt')
        if ctl.return_setup.poll(epoch,elapsed-ctl.times['postfight_main_menu']):
            ctl.times['returned_native_crib_ready']=elapsed
            done=read_checkpoint(root/'provisional/0001-complete.json');hub=snapshot(done,services,retail_venues=True)
            if digest(hub.encode())!=ctl.child.stop_reason['snapshot_sha256']:raise ValueError('returned candidate hub differs from verified ordinary boundary')
            ctl.return_hub=hub;write_once(root/'returned-provisional-hub.json',hub.encode())
            # Freeze the unchanged source slot identity around a provisional
            # checkpoint. This is a menu replay fixture, never a stored commit.
            row=dict(library.load('djtt',args.probe_slot));row['checkpoint']=hub.encode()
            frozen=FrozenLibrary([packed_slot(row)])
            front=CampaignFrontend(frozen,[character],services,start_slot=args.probe_slot,presentation=presentation)
            ctl.return_runtime=MenuRuntime(root/'returned-menu',front,position=tail.pos-len(tail.rest),start_slot=args.probe_slot,guard_handoff=True)
            write_once(root/'returned-menu-parent.json',json_bytes(dict(status='provisional-replay-fixture-no-publication',source_slot_commit=row['commit'],hub_sha256=digest(hub.encode()))))
            ctl.return_runtime.show(root/'card.txt');ctl.return_phase='hub';return False
        return False
    if ctl.return_phase=='hub':
        result=ctl.return_runtime.poll(tail.path,root/'card.txt',root/'scene-acks',elapsed)
        if result is not None:
            if result['kind']!='save-djtt-hub'or result['destination']!='exit':raise ValueError('return spike must stop at the displayed Save/Quit action')
            retire_menu_requests(root,root/'returned-menu-retired-input',ctl.return_runtime.trace,keep=ctl.campaign_input_names)
            ctl.return_result=result;ctl.times['returned_save_quit_confirmed']=elapsed;ctl.return_phase='done'
            return False
        ctl.return_runtime.qa(elapsed,root/'live-pad.txt',root/'ui-input','hub-tour');return False
    return elapsed-ctl.times['returned_save_quit_confirmed']>=3


def retire_menu_requests(root,folder,trace,*,keep=()):
    import re
    from djtt_story_campaign import digest,json_bytes,write_once
    rows=[];pending=[]
    for path in sorted((root/'ui-input').iterdir()):
        if path.name in keep:continue
        raw=path.read_bytes();parts=raw.decode('ascii').splitlines()
        if len(parts)<2 or parts[1]not in trace.acks:raise ValueError('cannot retire an unconfirmed menu request')
        token=parts[1]
        valid=(path.name==token+'.press'and raw==f'DJTI1\n{token}\n'.encode('ascii'))or(re.fullmatch(token+r'-[0-9]{4}\.key',path.name)and len(parts)==4 and parts[0]=='DJTI2'and parts[2].isdigit()and 1<=int(parts[2])<=64 and raw==f'DJTI2\n{token}\n{int(parts[2])}\n{parts[3]}\n'.encode('ascii')and path.name==f'{token}-{int(parts[2]):04d}.key'and parts[3]in('Up','Down','Left','Right','PreviousArea','NextArea','Back'))
        if not valid:raise ValueError('retired menu input is malformed')
        rows.append(dict(name=path.name,sha256=digest(raw),bytes=len(raw)));pending.append(path)
    folder.mkdir()
    for path in pending:path.rename(folder/path.name)
    write_once(folder/'manifest.json',json_bytes(dict(schema='djtt-consumed-menu-transport-1',confirmed_tokens=trace.acks,files=rows,qualification='Consumed requests retired without changing bytes; original renderer and cold menu replay remain authoritative.')))


def verify_retired_requests(folder, trace):
    """The consumed transport remains byte-identical and bound to real menu ACKs."""
    import json
    from djtt_story_campaign import digest, json_bytes
    value=json.loads((folder/'manifest.json').read_text())
    if value.get('schema')!='djtt-consumed-menu-transport-1' or value.get('confirmed_tokens')!=trace.acks:
        raise ValueError('retired menu transport belongs to different confirmations')
    names=[row['name']for row in value['files']]
    if len(names)!=len(set(names)) or {p.name for p in folder.iterdir()}!=set(names)|{'manifest.json'}:
        raise ValueError('retired menu transport inventory differs')
    for row in value['files']:
        if Path(row['name']).name!=row['name']:raise ValueError('retired input path differs')
        raw=(folder/row['name']).read_bytes()
        if len(raw)!=row['bytes'] or digest(raw)!=row['sha256']:
            raise ValueError('retired menu transport bytes differ')
    return dict(manifest_sha256=digest((folder/'manifest.json').read_bytes()),requests=len(names),actual_confirmations=len(trace.acks),byte_identical=True)


def finish_return(root, opts, args, services, menu_services, native_run, ctl, setup,
                  stock, source_library, original_before, library, before, initial_runtime):
    """Publish QA evidence only, after whole-save restoration and independent replay."""
    import harness
    import djtt_campaign_prototype_native as native
    from djtt_crew_health import mounted_source
    from djtt_story_campaign import digest, json_bytes, write_once
    from campaign_menu_runtime import replay, result_record
    from djtt_hub import snapshot
    from djtt_story_capture import read_capture
    current_stock=mounted_source(Path(harness.REPO)/'game')
    native_run.identity['crew_runtime_source']=current_stock
    child=ctl.child
    report=dict(policy=native.POLICY,log=native_run.log,identity=native_run.identity,
        summary=native_run.summary,elapsed=native_run.elapsed,save_ok=native_run.save_ok,
        runtime_faults=harness.run_faults(native_run),verification_error=ctl.error,
        events=child.events if child else[],initializations=child.initial_seen if child else{},
        actions=child.actions if child else[],results=child.results if child else[],
        pending_action=None,pending_result=child.pending_result.view if child and child.pending_result else None,
        stop_reason=child.stop_reason if child else None,assisted=False,assistance=None,campaign_committed=False)
    write_once(root/'session.json',json_bytes(report))
    route=dict(schema='djtt-one-process-ordinary-loss-crib-return-spike-1',times=ctl.times,
        return_phase=getattr(ctl,'return_phase',None),initial_crib=setup.proof,
        returned_crib=ctl.return_setup.proof if hasattr(ctl,'return_setup')else None,
        result=result_record(ctl.result),returned_result=result_record(ctl.return_result)if hasattr(ctl,'return_result')else None,
        native_launches=1,source_slot_unchanged=source_library.load('djtt',opts.slot)==original_before,
        copy_slot_unchanged=library.load('djtt',opts.slot)==before,new_permanent_credit=0,campaign_published=False)
    write_once(root/'route.json',json_bytes(route))
    if(root/'route-window.bmp').exists():harness.bmp_to_png(root/'route-window.bmp')
    if(not native_run.save_ok or report['runtime_faults']or ctl.error or not hasattr(ctl,'return_result')
            or not route['source_slot_unchanged']or not route['copy_slot_unchanged']or current_stock!=stock):
        raise ValueError('same-process result/Crib loop did not close at a restored verified boundary')
    _,first_proof=replay(root/'menu',menu_services,native_run.log,root/'scene-acks')
    result,returned_proof=replay(root/'returned-menu',services,native_run.log,root/'scene-acks')
    if result_record(result)!=result_record(ctl.return_result):raise ValueError('returned hub result differs')
    domains=dict(initial_menu=verify_retired_requests(root/'initial-menu-retired-input',initial_runtime.trace),
                 returned_menu=verify_retired_requests(root/'returned-menu-retired-input',ctl.return_runtime.trace))
    _,_,candidate=native.session_candidate(root);boundary=[]
    audit=native.audit_session(root,args,candidate=candidate,checkpoint_out=boundary)
    if snapshot(boundary[0],services,retail_venues=True).encode()!=(root/'returned-provisional-hub.json').read_bytes():
        raise ValueError('replayed campaign boundary differs from the returned provisional hub')
    observed=read_capture((root/'session/match-0001-result.bin').read_bytes())
    if(len(report['events'])!=1 or len(report['results'])!=1 or len(report['initializations'])!=1
            or(root/'session/plan-0002.txt').exists()or observed['winners']!=2 or observed['losers']!=1):
        raise ValueError('bounded passive-return result frontier differs')
    acceptance=dict(schema='djtt-one-process-ordinary-loss-crib-return-acceptance-1',initial_menu=first_proof,
        campaign=audit,returned_menu=returned_proof,route=route,input_domains=domains,native_saves_restored=True,
        native_launches=1,physical_fights_completed=1,new_permanent_credit=0,campaign_published=False,
        qualification='Actual passive Meca loss, source summary and returned native Crib/phone/Map/Save-Quit in one process. Candidate hub remains a frozen replay fixture; no library commit or live autosave.')
    write_once(root/'acceptance.json',json_bytes(acceptance));return acceptance
