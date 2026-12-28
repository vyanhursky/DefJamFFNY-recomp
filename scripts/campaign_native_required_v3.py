"""Application CAP source graph with actual passive losses; no winning shortcut."""
import json
from pathlib import Path
from djtt_native_automatic_probe import Probe
from djtt_native_cap_chain_mux import CapChainMux
from djtt_native_cap_chain import POLICY as NEXT
from djtt_native_cap_return import POLICY as RETURN
from djtt_native_cap_graph_replay import CapGraphReplay
from djtt_native_automatic import require
from djtt_native_startup_deadline import check
from djtt_test_ko import require_natural_outcome_environment,require_natural_outcome_log
POLICY='djtt-native-application-source-cap-loss-session-3'


class PassiveMux(CapChainMux):
    def check_parent(self,proof):
        require(type(proof.get('winner'))is int and proof['winner']==1,
            'passive CAP application cannot release after an undeclared player win')


class Controller(Probe):
    policy=POLICY
    startup_only=False
    native_return_completion=RETURN
    allowed_outcomes=frozenset({(2,1)})
    deadline_seconds=3600
    shot_schedule='@djtt.native.input-bound(1),1.001,@djtt.native.input-bound(2),1.002'
    @staticmethod
    def configure_arguments(args):
        args.pause_on_initialization=False;args.stop_after_start=None;return args
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.mux=PassiveMux(self)
    def configuration_context(self,config):
        from djtt_native_covered_loop import COVER
        config=super().configuration_context(config)
        config.update(native_automatic_policy=NEXT,native_application_required_events=POLICY,
            native_transition_cover=COVER,native_startup_deadline_seconds=180,
            native_passive_cap_source=True,qa_combat_inputs=0);return config
    def environment_context(self,env):
        env=super().environment_context(env)
        env.update(RECOMP_DJTT_NATIVE_CAP_CHAIN='1',RECOMP_DJTT_NATIVE_TRANSITION_COVER='1',RECOMP_DJTT_UI_SHOT_ANCHORS='1')
        return env
    def advance(self,tail,elapsed):
        done=super().advance(tail,elapsed)
        self.startup_status=check(self.root,self.mux.releases,self.trace.events,elapsed);return done
    def report_context(self,report):
        report=super().report_context(report)
        report.update(native_passive_cap_source=True,qa_combat_inputs=0,native_startup_status=getattr(self,'startup_status',None))
        return report


class PassiveReplay(CapGraphReplay):
    def __init__(self,root,argument_file,minimum):
        super().__init__(root,argument_file,Controller,minimum);s=self.saved;env=s['identity']['environment']
        require_natural_outcome_environment(env);require_natural_outcome_log(s['log'])
        require(s.get('native_passive_cap_source')is True and s.get('qa_combat_inputs')==0
            and env.get('RECOMP_DJTT_NATIVE_CAP_CHAIN')=='1'
            and all(env.get(k)in(None,'0')for k in('RECOMP_DJTT_NATIVE_SOURCE_NEXT','RECOMP_DJTT_NATIVE_SOURCE_COMPOUND',
                'RECOMP_DJTT_NATIVE_COMPOUND_NEXT','RECOMP_DJTT_NATIVE_STORY_NEXT','RECOMP_DJTT_NATIVE_AUTOMATIC_V2')),
            'passive CAP source runtime classification differs')
        require(not list(self.root.glob('test-ko-*'))and not(self.root/'ko-request.txt').exists()
            and 'controlled_requests'not in s and 'outcome_policy'not in s,
            'passive CAP source contains an intervention frontier')
    def verify_outcome(self,n,physical,cp,plan,initial):
        super().verify_outcome(n,physical,cp,plan,initial)
        require([f['cpu']for f in physical['fighters']]==[False,True],
            'passive CAP source actor control roles differ')
    def run(self):
        value=super().run();value['native_cap_edges']=self.require_native_edges();value['automatic_policy']=NEXT
        from djtt_native_covered_loop import cover_observations
        value['native_transition_cover']=cover_observations(self.root,self.saved,allow_empty=True)
        value['scope']='Actual passive native losses through source-selected CAP fights/scenes/Map, original native inputs/character/results and first declared Hub/phone/SaveQuit. No combat input, KO intervention, winning policy or human play qualification.'
        return value


def audit(root,argument_file):
    from djtt_native_player_session import MAX_QA_FIGHTS
    root=Path(root);d=json.loads((root/'hub-session.json').read_text());goal=d['qa_fights']
    require(d['policy']==POLICY and type(goal)is int and 2<=goal<=MAX_QA_FIGHTS,
        'passive CAP source application goal differs')
    return PassiveReplay(root,argument_file,goal).run()
