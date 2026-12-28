"""Actual native phone reads inside an independently verified frontend epoch.

The caller binds the starting capsule/return and span offsets. Unlike the
closed phone-tour replay, this does not invent a second loaded/profile event or
require Save/Quit before a read can affect the next actual Map choice.
"""
import hashlib
from pathlib import Path
import re
from djtt_hub import messages,read_message
from djtt_native_phone_reads import verify_source
from djtt_story_campaign import digest


class ReadState:
    def __init__(self,hub,services,source):
        verify_source(hub,services,source);self.initial=hub;self.hub=hub;self.source=source
        rows=messages(hub,services);self.ids=[r['id']for r in rows];self.flags={r['id']:r['flag']for r in rows};self.cycle=None;self.pending=None;self.reads=[]
    def feed(self,raw,log_end):
        if not raw.endswith(b'\n')or len(raw)>65536:raise ValueError('native read span line is incomplete or excessive')
        line=raw.decode('ascii','replace').strip()
        forbidden=('[DJTT-NATIVE-HUB-REFUSE]','[DJTT-NATIVE-HUB] SELECT ','[DJTT-NATIVE-HUB] LAUNCH ','[DJTT-NATIVE-HUB] RETURN ','[DJTT-STORY-CAPTURE]','[DJTT-PLAN-INITIAL]')
        if line.startswith(forbidden):raise ValueError('native phone read span crossed a result, selection or refusal boundary')
        if line.startswith('[FUNCCALL] '):
            call=line[11:].lower().replace(' ','')
            if call.startswith('game.startgame('):raise ValueError('native phone read span entered combat')
            if call.startswith('memcard.setcurrentuserindex(')and call!=f"memcard.setcurrentuserindex({self.source['native_profile_index']},0)":raise ValueError('native phone read span selected another profile')
            match=re.fullmatch(r'crib.setmessageread\(([0-9]+)\)',call)
            if match:
                if self.pending is not None:raise ValueError('native read callback was not consumed')
                self.pending=int(match[1])
        if not line.startswith('[DJTT-NATIVE-HUB] '):return
        value=line[len('[DJTT-NATIVE-HUB] '):]
        if value=='RESET':
            if self.cycle is not None and self.cycle!=self.ids:raise ValueError('native phone queue was incomplete before reset')
            self.cycle=[]
        elif value.startswith('NEXT '):
            match=re.fullmatch(r'NEXT id=([0-9]+) flag=([123])',value)
            if not match or self.cycle is None:raise ValueError('native phone queue outside reset')
            identifier,flag=map(int,match.groups())
            if len(self.cycle)>=len(self.ids)or identifier!=self.ids[len(self.cycle)]or flag!=self.flags[identifier]:raise ValueError('native phone queue differs from source/observed reads')
            self.cycle.append(identifier)
        elif value.startswith('READ '):
            match=re.fullmatch(r'READ id=([0-9]+) previous=([123]) volatile-only=1',value)
            if not match:raise ValueError('malformed native read record')
            identifier,previous=map(int,match.groups())
            if self.pending!=identifier or identifier not in self.flags or self.flags[identifier]!=previous:raise ValueError('native phone read lacks its matching received callback')
            self.pending=None;self.flags[identifier]=3;self.hub=read_message(self.hub,identifier);self.reads.append(dict(id=identifier,previous=previous,log_end=log_end))
    def finish(self):
        if self.pending is not None or self.cycle!=self.ids:raise ValueError('native phone read span lacks its complete source queue')
        return self.hub,dict(before_sha256=digest(self.initial.encode()),after_sha256=digest(self.hub.encode()),read_callbacks=self.reads,new_flags=sum(r['previous']!=3 for r in self.reads),received_ids=self.ids,offer_refreshes=0,new_fights=0,new_credits=0)


def replay_span(hub,services,source,log,start,end):
    if type(start)is not int or type(end)is not int or not 0<=start<end<=Path(log).stat().st_size:raise ValueError('invalid native phone read span')
    state=ReadState(hub,services,source);hashed=hashlib.sha256()
    with Path(log).open('rb')as f:
        if start:
            f.seek(start-1)
            if f.read(1)!=b'\n':raise ValueError('native phone span starts inside a line')
        f.seek(start);position=start
        while position<end:
            raw=f.readline(min(65537,end-position));position+=len(raw);hashed.update(raw);state.feed(raw,position)
    following,proof=state.finish();proof.update(schema='djtt-native-phone-epoch-read-span-1',log_start=start,log_end=end,log_window_sha256=hashed.hexdigest());return following,proof
