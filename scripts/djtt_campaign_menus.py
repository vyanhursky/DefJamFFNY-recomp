"""Bounded, serial menu input for a full campaign; no combat buttons are issued.

Only one next-fight menu route is scheduled at a time, after its physical plan
has been published. This avoids the native4096-byte static schedule limit.
"""
import re
from pathlib import Path
from djtt_prefight_start_native import LiveMenu
from djtt_campaign_native import next_route

POLICY='djtt-full-campaign-one-menu-at-a-time-2'
LEGACY_POLICY='djtt-full-campaign-one-menu-at-a-time-1'


class CampaignMenus:
    def __init__(self,harness):
        self.harness=harness;self.serial=1;self.active=None;self.armed=[];self.position=0;self.readiness={};self.expected=None

    def arm(self,serial,elapsed,checkpoint):
        if type(serial)is not int or serial!=self.serial+1 or not 2<=serial<=100:
            raise ValueError('campaign menu serial must advance exactly once')
        if self.active is not None:raise ValueError('preceding campaign menu has not initialized combat')
        if not isinstance(checkpoint,str)or re.fullmatch('[0-9a-f]{64}',checkpoint)is None:raise ValueError('campaign menu requires the published checkpoint hash')
        script=next_route(self.harness,serial)
        self.active=LiveMenu(script,'djtt-unused-anchor(')
        self.active.release(elapsed);self.serial=serial;self.armed.append(serial);self.expected=checkpoint

    def poll(self,tail,elapsed,path):
        # NoteAnchorEvent feeds the native script clock but is not a FUNCCALL.
        # Consume its explicit typed-plan evidence rather than waiting for a
        # nonexistent frontend call. Bound reads and retain an incomplete line.
        log=Path(tail.path)
        if log.exists():
            with log.open('rb')as stream:
                stream.seek(self.position)
                for _ in range(4096):
                    start=stream.tell();line=stream.readline(65537)
                    if not line or not line.endswith(b'\n'):break
                    if len(line)>65536:raise ValueError('campaign menu log line exceeds bound')
                    self.position=stream.tell()
                    match=re.fullmatch(rb'\[DJTT-PLAN\] verified next event=([0-9]+) serial=([0-9]+) checkpoint=([0-9a-f]{64})\r?\n',line)
                    if match:
                        serial=int(match[2]);checkpoint=match[3].decode('ascii')
                        if serial in self.readiness:raise ValueError('campaign next-plan readiness duplicated')
                        self.readiness[serial]=checkpoint
        menu=self.active
        if menu is None:return
        if tail.saw(f'game.startgame(#{self.serial}'):
            menu.stopped=True;self.active=None;return
        if elapsed-menu.gate>180:
            raise ValueError('campaign next-fight menu did not reach combat within180 seconds; unfinished fight remains uncredited')
        # LiveMenu's first-fight-only stop is deliberately not used here.
        # Keep its parser, bounds and pulse selection, with the current serial.
        for index,anchor in enumerate(menu.anchors):
            if index in menu.started:continue
            if anchor==f'djtt.campaign.ready({self.serial-1})':
                actual=self.readiness.get(self.serial)
                if actual is not None:
                    if actual!=self.expected:raise ValueError('native readiness checkpoint differs from published plan')
                    menu.started[index]=elapsed
            elif tail.saw(anchor):menu.started[index]=elapsed
        latest=max(menu.started,default=-1);pending=[]
        for index,(group,key,begin,end)in enumerate(menu.steps):
            if group!=latest or index in menu.sent:continue
            age=elapsed-menu.started[group]
            if begin<=age<=end:
                pending.append(f'{key}:{round((end-begin)*1000)}\n');menu.sent.add(index)
        if pending:
            with path.open('a')as stream:stream.write(''.join(pending))


class ReturnedMainMenu:
    """First-fight route after a proved native Crib Exit/Save, with fresh anchors.

    Earlier Story/user-ID calls cannot satisfy the resumed Battle route. The
    native Crib already proves boot completion, so no title wake input is sent.
    This is a bounded first-start adapter, not a general hub-return controller.
    """
    POLICY='djtt-returned-native-main-menu-1'

    def __init__(self,harness,tail,crib_proof,*,settled_roster=False):
        if not all(crib_proof.get(k)is True for k in('native_profile_confirmed','native_crib_reached','actual_native_background')):
            raise ValueError('returned menu requires a verified native Crib')
        compact=[c.replace(' ','').lower()for c in tail.calls]
        rooms=[i for i,c in enumerate(compact)if 'getscreeninfo(story/crib'in c]
        exits=[i for i,c in enumerate(compact)if c=='game.startmainmenu(3)'and rooms and i>rooms[-1]]
        menus=[i for i,c in enumerate(compact)if 'getscreeninfo(intmain/mainmenu'in c and exits and i>exits[-1]]
        if not menus or any('game.startgame('in c for c in compact[rooms[-1]:]):
            raise ValueError('returned menu requires the original Crib exit before any combat')
        self.start=menus[-1];self.first=tail.calls[self.start]
        if type(settled_roster)is not bool:raise ValueError('returned roster timing option must be boolean')
        stages=list(harness.ONE_ON_ONE_SETUP)+['controllersetup(1,=a@24+4x6']
        if settled_roster:
            stages=[('controllersetup(0,0=right@8;a@12;right@18;a@22;a@26;a@30;a@34;a@38'
                     if step.startswith('controllersetup(0,0=')else step)for step in stages]
        self.inner=LiveMenu(harness.build_pad_script(stages),'djtt-unused-returned-title(')
        self.proof=dict(policy=self.POLICY,call_index=self.start,first_call=self.first,already_booted_native_crib=True)
        if settled_roster:self.proof.update(policy='djtt-returned-native-main-menu-2',roster_settle_seconds=8,scripted_stages=stages)

    def release(self,elapsed):self.inner.release(elapsed)

    def poll(self,tail,elapsed,path):
        if len(tail.calls)<=self.start or tail.calls[self.start]!=self.first:
            raise ValueError('returned menu event boundary changed')
        if self.inner.gate is not None and not self.inner.stopped and elapsed-self.inner.gate>180:
            raise ValueError('returned menu did not initialize combat within180 seconds')
        calls=tail.calls[self.start:]
        class Window:
            def saw(self,anchor):
                text,_,nth=anchor.lower().partition('#')
                return sum(text in c for c in calls)>=(int(nth)if nth else 1)
        self.inner.poll(Window(),elapsed,path)
