#!/usr/bin/env python3
"""Cold-start an observed pending Jervis checkpoint without a source hub/Map.

A copied native profile supplies the original loading surface and actor. Stops
at verified startup; no result, win, credit, SaveQuit or publication is allowed.
"""
import json
from native_runtime_errors import require_healthy_graphics
import os
from pathlib import Path
from djtt_native_pending import ENTRY_POLICY
from djtt_native_automatic import require
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_campaign_continuous import GuardedPoll,RuntimeFaultGate,publish
from djtt_campaign_plan import read_initial
from djtt_native_hub_cycles import Trace
from djtt_native_crib import NativeCribSetup
from djtt_crew_health import mounted_source


class Controller(GuardedPoll):
    def __init__(self,root,plan,who,token):
        super().__init__();self.root=root;self.plan=plan;self.faults=RuntimeFaultGate();self.trace=Trace()
        self.crib=NativeCribSetup(who,fast=True);self.token=token;self.released=False
        self.phase='profile-shell';self.initial=None;self.bound_at=None;self.next_process_check=0
    def advance(self,tail,elapsed):
        from djtt_story_campaign_native import native_processes
        if elapsed>=self.next_process_check:
            require(len(native_processes())<=1,'another native workstream started; stopping only this pending probe')
            self.next_process_check=elapsed+2
        self.faults.check(tail.path);self.trace.poll(tail.path)
        if not self.released and self.crib.poll(tail,elapsed):
            write_once(self.root/'entry-ready.txt',self.token+b'\n');self.released=True
        require(not list((self.root/'session').glob('match-*-result.bin'))
            and not list((self.root/'session').glob('match-*-summary.bin')),'pending startup crossed a physical result boundary')
        path=self.root/'session/match-0001-initial.bin'
        if self.initial is None and path.exists()and path.stat().st_size==64+2*0x12e8+1216:
            self.initial=read_initial(path.read_bytes(),self.plan);self.phase='actor-startup'
        bound=[x for x in self.trace.events if x['text'].startswith('[DJTT-NATIVE-HUB] INPUT-BOUND serial=1 ')]
        if bound and self.initial is not None:
            require(len(bound)==1,'pending input bound more than once')
            if self.bound_at is None:self.bound_at=elapsed;publish(self.root/'card.txt',b'')
            if elapsed-self.bound_at>=3:self.phase='done';return True
        require(elapsed<300,'pending native startup deadline exceeded')
        publish(self.root/'progress.json',json_bytes(dict(phase=self.phase,elapsed=elapsed,initialization=self.initial,bound_at=self.bound_at)))
        return False


def audit(root):
    from djtt_native_pending_binding import entry_binding
    root=Path(root);saved=json.loads((root/'session.json').read_text());source=json.loads((root/'source.json').read_text())
    require_healthy_graphics(saved['log'])
    require({p.name for p in(root/'session').iterdir()}=={'plan-0001.txt','match-0001-initial.bin'},
        'pending native startup imported another plan/outcome')
    require(saved['identity']['environment'].get('RECOMP_DJTT_NATIVE_RETURN')is None
        and not(root/'live-pad.txt').read_bytes(),'pending startup contains a result return or extra input')
    binding=entry_binding(root,saved,source,policy=ENTRY_POLICY)
    return dict(schema=ENTRY_POLICY,**binding,
        actual_map_selections=0,ordinary_source_hubs=0,new_results=0,new_wins=0,new_credits=0,
        native_save_quit=False,campaign_published=False,native_saves_restored=True,
        scope='Cold startup from an independently reconstructed unconsumed Jervis checkpoint. Original Crib is only a profile loading surface. No ordinary source hub, Map selection, result, win, saved campaign or canonical resume is claimed.')


def run(opts):
    from djtt_native_pending_runtime import prepare
    from djtt_native_full_hub_cycles import finish_mount
    from djtt_story_campaign_native import native_processes
    import harness
    prepared=prepare(opts)
    root=prepared.root;plan=prepared.plan;who=prepared.who
    library=prepared.library;base=prepared.base;before=prepared.before
    runtime=prepared.runtime;game=prepared.game;old=prepared.old;stock=prepared.stock;env=prepared.env
    ctl=Controller(root,plan,who,(root/'entry.txt').read_bytes().splitlines()[1])
    try:
        result=harness.run_game('djtt-'+root.name,stages=NativeCribSetup(who,fast=True).stages()[:2],
            shots='@djtt.native.pending-shell,0.001,@djtt.native.input-bound(1),1.002',secs=320,
            story=True,controller=ctl,env=env,inherit_recomp=False,working_directory=runtime)
        report=dict(schema=ENTRY_POLICY,phase=ctl.phase,log=result.log,identity=result.identity,elapsed=result.elapsed,
            save_ok=result.save_ok,runtime_faults=harness.run_faults(result),controller_error=ctl.error,
            initialization=ctl.initial,crib_loading=ctl.crib.proof,source_slot_unchanged=library.load('djtt',base['slot'])==before,
            stock_unchanged=mounted_source(root/'data/extracted')==stock and os.readlink(game)==old,captures=[])
        write_once(root/'run-evidence.json',json_bytes(report))
    finally:finish_mount(game,old,root/'data/extracted',isolated=True,processes=native_processes)
    from PIL import Image
    for i,path in enumerate(result.shots()):
        target=root/f'native-capture-{i:02d}.png';im=Image.open(path);im.save(target)
        report['captures'].append(dict(path=str(target),rgba_sha256=digest(im.convert('RGBA').tobytes())))
    write_once(root/'session.json',json_bytes(report))
    accepted=audit(root);write_once(root/'acceptance.json',json_bytes(accepted));return accepted


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--pending',type=Path,required=True)
    p.add_argument('--work',type=Path,required=True);p.add_argument('--run',action='store_true')
    a=p.parse_args();print(json.dumps(run(a),indent=2))
