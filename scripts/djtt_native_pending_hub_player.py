"""Natural physical-player pending70/75 session through first native Hub/SaveQuit.

No scripted combat, scene acknowledgements, KO trigger or campaign publication.
The application may publish only after a separately replayed natural closeout.
Existing bounded next-start and controlled adapters retain their old contracts.
"""
import json
from djtt_native_pending_player import Controller as Player,configured_arguments as player_arguments,configuration as player_configuration
from djtt_native_pending_player import validate_input as player_validate,POLICY as OLD,STARTUP as OLD_STARTUP
from djtt_native_full_hub_cycles import Controller as FullHub
from djtt_native_manual_hub import Controller as Manual
from djtt_native_map_projection import projected_venues
from djtt_native_return_completion import POLICY as RETURN
from djtt_native_automatic import require
from djtt_story_campaign import write_once
POLICY='djtt-native-pending-player-first-hub-save-2'
STARTUP='djtt-native-pending-player-first-hub-start-check-2'


def first_hub_frontier(events):
    """Only the original saved70 loss or winning70 -> required75 may close."""
    require(isinstance(events,list) and len(events)in(1,2)
        and all(isinstance(row,dict) and type(row.get('sequence'))is int
            and type(row.get('won'))is bool for row in events),
        'natural pending first-hub outcomes must be explicit source records')
    require(events[0]['sequence']==70 and
        (events[0]['won']is False if len(events)==1 else events[0]['won']is True and events[1]['sequence']==75),
        'natural pending first-hub outcome topology differs')
    return len(events)


def configured_arguments(origin,root,*,assisted,startup_check):
    args=player_arguments(origin,root,assisted=assisted,startup_check=startup_check)
    if not startup_check:args.stop_after_start=None
    return args


def configuration(root,cp,services,args,origin,policy):
    value=player_configuration(root,cp,services,args,origin,policy)
    value.update(native_pending_first_hub=policy,native_return_completion=RETURN,
        frontend='Original profile-only loading, natural pending70/75 results and first native Crib/phone/SaveQuit. No scripted outcome or application publication.')
    return value


def validate_input(env,*,policy,assisted,startup_check):
    require(type(startup_check)is bool and policy==(STARTUP if startup_check else POLICY),
        'natural pending first-hub input policy differs')
    player_validate(env,policy=OLD_STARTUP if startup_check else OLD,assisted=assisted,startup_check=startup_check)


class Controller(Player):
    native_return_completion=RETURN
    native_result_cleanup=True
    deadline_seconds=2400
    allowed_outcomes=frozenset({(1,2),(2,1)})
    def pending_session_policy(self,startup_check):return STARTUP if startup_check else POLICY
    def pending_session_arguments(self,context,*,assisted,startup_check):
        return configured_arguments(context.origin,self.root,assisted=assisted,startup_check=startup_check)
    def pending_session_configuration(self,unused):
        return configuration(self.root,self.context.cp,self.services,self.args,self.context.origin,self.policy)
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.asset=json.loads((self.root/'asset-proof.json').read_text())
        (self.root/'return-visits').mkdir();self.returns=[];self.pulses=[];self.at=0;self.call_start=0;self.manual_return=None
    def folder(self):return self.root/f'epochs/{self.serial:04d}'
    def return_parent_token(self):return self.context.token.decode()
    def map_venues(self,hub):return projected_venues(hub,self.services)
    def prepare_return(self,tail,elapsed):return FullHub.prepare_return(self,tail,elapsed)
    def begin_return_visit(self,tail,elapsed,row):return Manual.begin_return_visit(self,tail,elapsed,row)
    def feed_return(self,tail,elapsed):return Manual.feed_return(self,tail,elapsed)
    def return_menu_adapter(self,tail,elapsed):pass  # Actual player owns phone and Save/Quit.
    def environment_context(self,env):
        env.update(RECOMP_DJTT_NATIVE_RETURN=str(self.root/'return.txt'),RECOMP_DJTT_NATIVE_HUB_NEXT=str(self.root/'next-capsule.txt'),
            RECOMP_DJTT_NATIVE_REFRESH=str(self.root/'refresh.txt'),RECOMP_DJTT_NATIVE_REFRESH_CAPSULE=str(self.root/'refresh-capsule.txt'))
        return env
    def guard_frontier(self):
        require(not(self.root/'session/plan-0003.txt').exists() and not list((self.root/'session').glob('match-0003-*')),
            'natural pending session crossed its first-hub result frontier')
        if self.startup_check:require(not list((self.root/'session').glob('*-result.bin')),'natural first-start check crossed an outcome')
    def source_finished(self,tail,elapsed):
        c=self.child
        require(not self.startup_check and self.serial in(1,2) and len(c.events)==len(c.results)==self.serial
            and isinstance(c.stop_reason,dict) and c.stop_reason.get('hub_ready'),
            'natural pending result has not reached its first genuine source hub')
        require(first_hub_frontier(c.events)==self.serial,'natural pending source serial differs')
        self.prepare_return(tail,elapsed);return False
    def advance(self,tail,elapsed):
        if self.phase in('returning','returned-hub'):
            from djtt_story_campaign_native import native_processes
            require(len(native_processes())<=1,'another native game started; stopping only this natural pending session')
            self.faults.check(tail.path);self.trace.poll(tail.path)
            return Manual.advance(self,tail,elapsed)
        return super().advance(tail,elapsed)
    def report_context(self,report):
        report.update(natural_pending_first_hub=True,human_playtest=True,assisted=self.assisted,
            maximum_physical_results=2,returns=self.returns,pulses=self.pulses)
        Manual.report_context(self,report)
        if self.phase=='done' and not self.startup_check:write_once(self.root/'final-hub.json',self.hub.encode())
        return report


def run(opts):
    from djtt_native_pending_player import run as native_run
    from djtt_native_pending_hub_player_audit import audit
    return native_run(opts,controller_type=Controller,auditor=audit)
