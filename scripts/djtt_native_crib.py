"""Guard the borrowed native Crib backdrop before exposing DJTT hub actions."""
from campaign_slots import binding


class NativeCribSetup:
    def __init__(self,character,*,fast=False,aspect="4:3"):
        if type(fast)is not bool:raise ValueError('native Crib timing option must be boolean')
        if type(aspect)is not str or aspect not in('4:3','16:9'):raise ValueError('native Crib aspect must be4:3 or16:9')
        self.aspect=aspect
        self.fast=fast;self.character=binding(character);self.crib_at=None;self.ready=False
        self.proof=dict(policy='djtt-borrowed-native-crib-backdrop-1',character=self.character,native_profile_confirmed=False,
            native_crib_reached=False,settle_seconds=9,actual_native_background=False,stock_save_restoration_required=True)
        if fast:self.proof.update(policy='djtt-borrowed-native-crib-backdrop-2',scripted_stages=self.stages(),stage_observations={},timing_scope='Shorter opt-in menu waits; same profile guard and nine-second Crib settlement.')

        if aspect!='4:3':self.proof['aspect']=aspect

    def stages(self):
        # Existing profile rows follow New User in the stock user-ID screen.
        if self.fast:
            index=self.character['native_profile_index'];downs=';'.join(f'down@{4+.8*i:g}'for i in range(index+1))
            return ['getscreeninfo(intmain/mainmenu=a@3',f'getscreeninfo(options/userid={downs};a@{5.3+.8*index:g}',
                    'getscreeninfo(story/crib=down@1.5;a@2.8']
        index=self.character['native_profile_index'];downs=';'.join(f'down@{4+2*i}'for i in range(index+1))
        return ['getscreeninfo(intmain/mainmenu=a@6',f'getscreeninfo(options/userid={downs};a@{7+2*index}',
                'getscreeninfo(story/crib=down@4;a@6']

    def poll(self,tail,elapsed):
        if self.ready:return True
        index=self.character['native_profile_index']
        if self.fast:
            for label,anchor in(('main_menu','getscreeninfo(intmain/mainmenu'),('user_id','getscreeninfo(options/userid'),('crib','getscreeninfo(story/crib')):
                if tail.saw(anchor):self.proof['stage_observations'].setdefault(label,elapsed)
        selected=[c for c in tail.calls if c.startswith('memcard.setcurrentuserindex(')]
        expected=f'memcard.setcurrentuserindex({index},0)'
        if selected:
            if any(c!=expected for c in selected):raise ValueError('native Crib selected a different character')
            self.proof['native_profile_confirmed']=True
            if self.fast:self.proof['stage_observations'].setdefault('bound_profile',elapsed)
        if tail.saw('game.startgame('):raise ValueError('native Crib setup unexpectedly started a fight')
        if tail.saw('getscreeninfo(story/crib'):
            if not self.proof['native_profile_confirmed']:raise ValueError('native Crib appeared without the bound profile selection')
            self.proof['native_crib_reached']=True
            if self.crib_at is None:self.crib_at=elapsed
            if elapsed-self.crib_at>=9:
                self.ready=True;self.proof['actual_native_background']=True;self.proof['ready_seconds']=elapsed;return True
        if elapsed>=180:raise ValueError('native Crib setup deadline expired')
        return False


def guard_card():
    return b'DJTG1\nTHE TAKEOVER\nOpening your Crib\nLoading the shared fighter. Please wait.\n'


def requested_aspect(args):
    aspect=getattr(args,'crib_aspect','4:3')
    if type(aspect)is not str or aspect not in('4:3','16:9'):
        raise ValueError('native Crib aspect must be4:3 or16:9')
    if aspect!='4:3'and not getattr(args,'native_crib',False):
        raise ValueError('widescreen Crib aspect requires native Crib mode')
    return aspect
