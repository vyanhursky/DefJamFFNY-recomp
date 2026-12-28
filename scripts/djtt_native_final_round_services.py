"""Explicit final-round loss/recruitment context; older providers stay frozen."""
from djtt_native_tournament_services import SecondRoundTournamentServices
from djtt_native_automatic import require


class FinalRoundTournamentServices(SecondRoundTournamentServices):
    def __init__(self,args):
        require(getattr(args,'native_tournament_final_round',False)is True,
            'final-round tournament provider requires explicit context')
        super().__init__(args)

    def project_losing_health(self,cp,actual,health_words):
        import djtt_campaign_expanded as expanded
        if cp.sequence==635 and expanded.validate(cp)==(2,3)and actual['code']==33 and actual['fighters'][0]['health']>0:
            from djtt_native_final_round_recovery import project
            return project(cp,actual,self.verifier,health_words)
        return super().project_losing_health(cp,actual,health_words)
