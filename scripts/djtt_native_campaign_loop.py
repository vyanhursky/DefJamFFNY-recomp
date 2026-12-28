#!/usr/bin/env python3
"""Exercise real Map and mandatory DJTT fights in one native frontend session.

Research-only loss route. Source selection decides whether a physical epoch
comes from the Map or an automatic event. No winning outcome is supplied.
Generalized replay must qualify before any acceptance/publication is written.
"""
import json
from pathlib import Path
from djtt_native_automatic_probe import Probe
from djtt_native_player_session import controller_type,MAX_QA_FIGHTS
from djtt_native_automatic import require

POLICY='djtt-native-map-automatic-campaign-loop-1'


class Controller(Probe):
    policy=POLICY
    startup_only=False
    deadline_seconds=1800
    shot_schedule=('@djtt.native.input-bound(1),3.001,@djtt.native.input-bound(2),2.002,'
        '@djtt.native.input-bound(3),2.003')
    @staticmethod
    def configure_arguments(args):
        args.pause_on_initialization=False
        args.stop_after_start=None
        return args
    def configuration_context(self,config):
        config=super().configuration_context(config)
        config['native_automatic_qa_minimum']=self.qa_fights
        return config


def audit(root,argument_file):
    from djtt_native_campaign_replay import audit as replay
    declared=json.loads((Path(root)/'hub-session.json').read_text())
    minimum=declared['qa_fights']
    require(type(minimum)is int and 3<=minimum<=MAX_QA_FIGHTS,'campaign loop QA declaration differs')
    return replay(root,argument_file,context_class=Controller,minimum=minimum)


def run(opts):
    from djtt_native_full_hub_cycles import run as run_native
    require(type(opts.qa_fights)is int and 3<=opts.qa_fights<=MAX_QA_FIGHTS,f'campaign loop requires3..{MAX_QA_FIGHTS} QA fights')
    require(not opts.commit_copy or opts.run,'copied publication requires an actual run')
    source=json.loads(opts.source.read_text());base=controller_type(source,qa_fights=opts.qa_fights)
    kind=type('NativeMapAutomaticLoop',(Controller,base),dict(deadline_seconds=900+360*opts.qa_fights))
    return run_native(opts,controller_type=kind,policy=POLICY,auditor=audit,isolated_workdir=True)


if __name__=='__main__':
    from djtt_native_full_hub_cycles import parser
    p=parser();p.add_argument('--qa-fights',type=int,default=3)
    print(json.dumps(run(p.parse_args()),indent=2))
