"""Application opt-in for qualified Map/required-event passive loss sessions.

No human combat, pending checkpoint entry or winning branch is admitted here.
The ordinary application adapter remains the default and retains its replay.
"""
import json
from pathlib import Path
from djtt_native_automatic import require
from djtt_native_campaign_loop import Controller as Loop
from djtt_native_player_session import MAX_QA_FIGHTS
from djtt_native_startup_deadline import check

POLICY='djtt-native-application-required-loss-session-1'
EXPANDED_POLICY='djtt-native-application-required-loss-session-2'
CAP_POLICY='djtt-native-application-source-cap-loss-session-3'


def context_for(policy):
    if policy==POLICY:return Controller
    if policy==EXPANDED_POLICY:
        from campaign_native_required_v2 import Controller as Expanded
        return Expanded
    if policy==CAP_POLICY:
        from campaign_native_required_v3 import Controller as SourceCap
        return SourceCap
    raise ValueError('native application required-event policy is unknown')


def requested(args):
    version=getattr(args,'native_required_policy',None)
    if not getattr(args,'native_required_events',False):
        require(version is None,'native required policy requires native required events')
        return None
    require(getattr(args,'continuous_native_session',False),
        'native required events requires continuous native entry')
    goal=getattr(args,'native_session_qa_fights',None)
    minimum=2 if version=='source-cap-3'else 3
    require(getattr(args,'passive_chain',False)and not getattr(args,'human_playtest',False)
        and not getattr(args,'assist',False)and type(goal)is int and minimum<=goal<=MAX_QA_FIGHTS,
        f'native required events currently requires passive QA of{minimum}..32 fights; human wins are a separate gate')
    require(version in(None,'jervis-1','pool148-2','source-cap-3'),'native required application version differs')
    if version=='source-cap-3':
        from djtt_native_map_transition import GEOMETRY_POLICY
        require(getattr(args,'native_all_destinations',False)and getattr(args,'native_direct_map',False)
            and getattr(args,'native_direct_map_policy',None)==GEOMETRY_POLICY,
            'CAP source application requires explicit backed native Map geometry')
        return CAP_POLICY
    return EXPANDED_POLICY if version=='pool148-2'else POLICY


class Controller(Loop):
    policy=POLICY
    def configuration_context(self,config):
        config=super().configuration_context(config)
        config['native_application_required_events']=POLICY
        config['native_startup_deadline_seconds']=180
        return config
    def advance(self,tail,elapsed):
        done=super().advance(tail,elapsed)
        self.startup_status=check(self.root,self.mux.releases,self.trace.events,elapsed)
        return done
    def report_context(self,report):
        report=super().report_context(report)
        report['native_startup_status']=getattr(self,'startup_status',None)
        return report


def audit(root,argument_file):
    from djtt_native_campaign_replay import audit as replay
    root=Path(root);declared=json.loads((root/'hub-session.json').read_text())
    if declared['policy']==CAP_POLICY:
        from campaign_native_required_v3 import audit as cap_audit
        return cap_audit(root,argument_file)
    goal=declared['qa_fights'];kind=context_for(declared['policy'])
    saved=json.loads((root/'session.json').read_text())
    require(saved['schema']==kind.policy and type(goal)is int and 3<=goal<=MAX_QA_FIGHTS,
        'native required application declaration differs')
    if kind.policy==EXPANDED_POLICY:
        env=saved['identity']['environment']
        require(env.get('RECOMP_DJTT_NATIVE_AUTOMATIC_V2')=='1'and env.get('RECOMP_DJTT_NATIVE_IO_PROBE')==str(root),
            'native required application V2 transport/probe differs')
    return replay(root,argument_file,context_class=kind,minimum=goal)
