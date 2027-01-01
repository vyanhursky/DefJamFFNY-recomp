#!/usr/bin/env python3
"""Distinct DJNA2 research context for source-selected Jervis and pooled SE148.

The resolved pool opponent comes from original source replay, never a hardcoded
Ghostface/Ludacris identity. Physical/native-save qualification is separate.
"""
import json
from pathlib import Path
from djtt_native_campaign_loop import Controller as Loop
from djtt_native_automatic import EXPANDED_POLICY
from djtt_native_startup_deadline import check

POLICY='djtt-native-map-automatic-pool148-loop-2'


class Controller(Loop):
    policy=POLICY
    automatic_source_policy=EXPANDED_POLICY
    from djtt_native_return_completion import EXPANDED_POLICY as native_return_completion
    shot_schedule='@djtt.native.input-bound(11),2.001'
    def configuration_context(self,config):
        config=super().configuration_context(config)
        config.update(native_automatic_policy=EXPANDED_POLICY,native_automatic_wire='DJNA2',native_startup_deadline_seconds=180,
            native_loader_probe=dict(policy='original-two-context-io-read-only-2',early_seconds=1,stalled_seconds=[30,60]))
        return config
    def environment_context(self,env):
        env=super().environment_context(env);env.update(RECOMP_DJTT_NATIVE_AUTOMATIC_V2='1',RECOMP_DJTT_NATIVE_IO_PROBE=str(self.root));return env
    def advance(self,tail,elapsed):
        done=super().advance(tail,elapsed)
        self.startup_status=check(self.root,self.mux.releases,self.trace.events,elapsed)
        return done
    def report_context(self,report):
        report=super().report_context(report);report['native_startup_status']=getattr(self,'startup_status',None);return report


def audit(root,argument_file):
    from djtt_native_campaign_replay import audit as replay
    from djtt_native_automatic import require
    from djtt_native_player_session import MAX_QA_FIGHTS
    root=Path(root);saved=json.loads((root/'session.json').read_text());d=json.loads((root/'hub-session.json').read_text())
    require(saved['identity']['environment'].get('RECOMP_DJTT_NATIVE_AUTOMATIC_V2')=='1'
        and saved['identity']['environment'].get('RECOMP_DJTT_NATIVE_IO_PROBE')==str(root),'native pooled automatic transport/probe opt-in differs')
    require(d['policy']==POLICY and type(d['qa_fights'])is int and 3<=d['qa_fights']<=MAX_QA_FIGHTS,'native pooled automatic frontier differs')
    return replay(root,argument_file,context_class=Controller,minimum=d['qa_fights'])


def run(opts):
    from djtt_native_full_hub_cycles import run as native_run
    from djtt_native_player_session import controller_type,MAX_QA_FIGHTS
    from djtt_native_automatic import require
    require(type(opts.qa_fights)is int and 3<=opts.qa_fights<=MAX_QA_FIGHTS,'pooled automatic research requires3..32 actual fights')
    require(not opts.commit_copy or opts.run,'pooled automatic publication requires actual native replay')
    base=controller_type(json.loads(opts.source.read_text()),qa_fights=opts.qa_fights)
    kind=type('PooledAutomaticNative',(Controller,base),dict(deadline_seconds=900+360*opts.qa_fights,
        shot_schedule=f'@djtt.native.input-bound({opts.qa_fights}),2.001'))
    return native_run(opts,controller_type=kind,policy=POLICY,auditor=audit,isolated_workdir=True)


if __name__=='__main__':
    from djtt_native_full_hub_cycles import parser
    p=parser();p.add_argument('--qa-fights',type=int,default=11);print(json.dumps(run(p.parse_args()),indent=2))
