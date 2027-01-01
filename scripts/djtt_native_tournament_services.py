"""Opt-in native tournament source provider; defaults retain legacy loss refusal."""
from djtt_campaign_hub_services import HubBoundaryServices
from djtt_native_automatic import require


class TournamentServices(HubBoundaryServices):
    def __init__(self,args):
        require(getattr(args,'native_tournament_retry',False)is True
            and getattr(args,'return_to_hub',False)is True,
            'native tournament source requires explicit retry/hub context')
        super().__init__(args)

    def project_losing_health(self,cp,actual,health_words):
        if cp.sequence==635 and actual['code']==33 and actual['fighters'][0]['health']>0:
            from djtt_native_phase_recovery import project
            return project(cp,actual,self.verifier,health_words)
        return super().project_losing_health(cp,actual,health_words)


class SecondRoundTournamentServices(TournamentServices):
    """Explicit additional context; the original tournament provider stays frozen."""
    def __init__(self,args):
        require(getattr(args,'native_tournament_second_round',False)is True,
            'second-round tournament provider requires explicit context')
        super().__init__(args)

    def project_losing_health(self,cp,actual,health_words):
        import djtt_campaign_expanded as expanded
        if cp.sequence==635 and expanded.validate(cp)==(1,3)and actual['code']==33 and actual['fighters'][0]['health']>0:
            from djtt_native_second_round_recovery import project
            return project(cp,actual,self.verifier,health_words)
        return super().project_losing_health(cp,actual,health_words)
