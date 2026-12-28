#!/usr/bin/env python3
"""Two player-owned native hub visits in one process, with actual Map choices.

Research gate: no controller-owned phone, Map, fight or Save/Quit input. The
separate QA adapter navigates and observes real passive losses. A new launch
requires a fresh native Map callback after the preceding source-confirmed
return. Default prepares only; publication remains a separate campaign copy.
"""
import json
from djtt_native_manual_hub import Controller as ManualController,QAController as ReturnQA
from djtt_native_choice_cycles import LiveQAController
from djtt_native_full_hub_cycles import parser,run
from djtt_story_campaign_continuous import publish

POLICY='djtt-native-continuous-owned-cap-hub-3'


class Controller(ManualController):
    policy=POLICY
    final_serial=2
    deadline_seconds=5400
    returned_visit_entry=True
    native_result_cleanup=True

    def environment_context(self,env):
        env['RECOMP_DJTT_NATIVE_APPEARANCE_PROBE']=str(self.root)
        env['RECOMP_DJTT_NATIVE_RESULT_CLEANUP']='1'
        return env

    def configuration_context(self,config):
        config=super().configuration_context(config)
        config['native_chained_visits']=True
        config['native_result_cleanup']='original-user-id-controller-end-1'
        return config

    def begin_return_visit(self,tail,elapsed,row):
        if self.serial==self.final_serial:
            return super().begin_return_visit(tail,elapsed,row)
        # Export the exact returned capsule now. Phone callbacks can occur in
        # this same polling interval, so replay starts at the physical RETURN,
        # never at the later host observation or a guessed screen time.
        previous=self.serial
        if not hasattr(self,'chained_returns'):self.chained_returns=[]
        self.chained_returns.append(dict(serial=previous,return_marker=row,next_serial=previous+1))
        self.hub=self.next_hub;self.serial+=1;self.folder().mkdir();self.export_hub()
        self.phase='initial-map';self.at=elapsed;self.reset_navigation(row['log_end'])
        publish(self.root/'card.txt',b'')

    def map_advance(self,tail,elapsed):
        if self.serial>1 and self.returns[-1].get('native_crib')is None:
            if any('getscreeninfo(story/crib'in c.replace(' ','')for c in tail.calls[self.call_start:]):
                self.returns[-1]['native_crib']=elapsed
        # Returning menus/phone are part of this next player-owned visit.
        # The base admission waits for complete acknowledged read state and
        # an actual offered Map callback; it supplies no selection input.
        super().map_advance(tail,elapsed)
        if self.phase=='combat'and self.serial>1 and self.returns[-1].get('native_crib')is None:
            raise ValueError('next native Map launch preceded the returned Crib')

    def report_context(self,report):
        report=super().report_context(report)
        report['native_chained_returns']=getattr(self,'chained_returns',[])
        return report


class QAController(LiveQAController,Controller):
    policy=POLICY
    deadline_seconds=1000
    return_menu_adapter=ReturnQA.return_menu_adapter


def require_owned_input(identity):
    # Frontend QA is already accounted for byte-for-byte by the source audit.
    # A second mutation channel would invalidate that ownership claim.
    if identity['environment'].get('RECOMP_FE_INJECT')or identity['input_schedule']['tail']:
        raise ValueError('continuous native hub contains undeclared frontend/combat input')


def audit(root,argument_file):
    from pathlib import Path
    import re,struct
    from djtt_native_full_hub_audit import audit as replay
    from djtt_native_appearance_audit import bound_profile,returned_profile,require
    root=Path(root).resolve()
    accepted=replay(root,argument_file,policy=POLICY,count=2,
        actual_map_choice=True,live_visit=True,manual_map_selection=True,
        manual_return=True,chained_visits=True,result_cleanup=True)
    saved=json.loads((root/'session.json').read_text());require_owned_input(saved['identity']);who=json.loads((root/'source-slot.json').read_text())['fighter']
    require(saved['identity']['environment'].get('RECOMP_DJTT_NATIVE_APPEARANCE_PROBE')==str(root),'continuous appearance evidence belongs to another run')
    from djtt_native_appearance_audit import audit_cap_epochs
    proofs=audit_cap_epochs(root,saved,who,2)
    accepted['selected_native_cap_epochs']=proofs
    accepted['rendered_appearance_qualified']=False
    return accepted


if __name__=='__main__':
    opts=parser().parse_args()
    if opts.commit_copy and not opts.run:raise SystemExit('--commit-copy requires --run')
    print(json.dumps(run(opts,controller_type=QAController,policy=POLICY,
        auditor=audit,isolated_workdir=True),indent=2))
