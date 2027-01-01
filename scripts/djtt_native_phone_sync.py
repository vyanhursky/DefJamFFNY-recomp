"""Live native phone reads with one acknowledged source view at a time.

The runtime can acknowledge an update or explicitly report that more native
reads overtook it. Never overwrite an unacknowledged request on a guess: its
old token/capsule could already have been consumed. No event selection, RNG,
combat result, wallet or campaign publication is performed here.
"""
from dataclasses import dataclass
from pathlib import Path
import re
from djtt_native_phone_span import ReadState
from djtt_native_hub_data import source_phone_capsule,refresh_request
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_campaign_continuous import publish


@dataclass
class Update:
    hub:object
    source:dict
    capsule:bytes
    request:bytes
    folder:Path
    captured_end:int
    reads:int
    sent:bool=False
    stale:bool=False
    @property
    def hash(self):return digest(self.request)
    def ack(self):
        lines=self.request.decode().splitlines()
        return f'[DJTT-NATIVE-HUB] REFRESH from={lines[1]} to={lines[2]} capsule={lines[3]} reads={self.reads} request={self.hash}; observed native reads only'


class PhoneSync:
    def __init__(self,hub,services,source,root,request_path,capsule_path,*,builder=source_phone_capsule):
        self.accepted=hub;self.services=services;self.source=source;self.reader=ReadState(hub,services,source);self.root=Path(root);self.root.mkdir(parents=True,exist_ok=False);self.request_path=Path(request_path);self.capsule_path=Path(capsule_path);self.builder=builder;self.pending=None;self.updates=[];self.acks=[];self.stales=[];self.selection=None;self.selection_token=None;self.retained=[];self.last_ack=None;self.position=0
    @property
    def synced(self):return self.pending is None and self.reader.hub.encode()==self.accepted.encode()
    def feed(self,raw,end):
        if not raw.endswith(b'\n')or len(raw)>65536:raise ValueError('native sync trace line is incomplete or excessive')
        if type(end)is not int or end<=self.position:raise ValueError('native sync trace did not advance')
        self.position=end
        line=raw.decode('ascii','replace').rstrip('\r\n')
        if line=='[DJTT-NATIVE-HUB] MAP-RESET':self.selection=None;self.selection_token=None
        if line.startswith('[DJTT-NATIVE-HUB] SELECT '):
            match=re.fullmatch(r'\[DJTT-NATIVE-HUB\] SELECT source=([0-9]+) pin=([0-9]+) token=([0-9a-f]{64})',line)
            if not match:raise ValueError('native sync malformed Map selection')
            identifier,pin,token=int(match[1]),int(match[2]),match[3]
            if token!=digest(self.accepted.encode())or not any(v['source_id']==identifier and v['fe_id']==pin for v in self.source['native_venues']):raise ValueError('native sync selection is outside its accepted cached offer view')
            self.selection=dict(source=identifier,pin=pin,token=token,log_end=end,text=line);self.selection_token=token;return
        if line.startswith('[DJTT-NATIVE-HUB] REFRESH-STALE '):
            match=re.fullmatch(r'\[DJTT-NATIVE-HUB\] REFRESH-STALE request=([0-9a-f]{64}) published=([0-9]+) observed=([0-9]+); waiting for observed reads',line);p=self.pending
            observed=sum(r['previous']!=3 for r in self.reader.reads)
            if not match or p is None or not p.sent or p.stale or match[1]!=p.hash or int(match[2])!=p.reads or not p.reads<int(match[3])==observed:raise ValueError('native stale refresh lacks its overtaking read callbacks')
            p.stale=True;row=dict(request_sha256=p.hash,log_end=end,published=p.reads,observed=observed);self.stales.append(row);write_once(p.folder/'stale.json',json_bytes(row));return
        if line.startswith('[DJTT-NATIVE-HUB] REFRESH '):
            p=self.pending
            if p is None or not p.sent or p.stale or line!=p.ack()or self.reader.pending is not None or self.reader.hub.encode()!=p.hub.encode():raise ValueError('native sync acknowledgment differs from actual source reads')
            old=digest(self.accepted.encode());self.accepted=p.hub;row=dict(request_sha256=p.hash,log_end=end,from_token=old,to_token=digest(p.hub.encode()),text=line);self.acks.append(row);write_once(p.folder/'ack.json',json_bytes(row));self.last_ack=row
            self.reader.initial=p.hub;self.reader.source=p.source;self.reader.reads=[];self.pending=None;return
        if line.startswith('[DJTT-NATIVE-HUB] REFRESH-SELECTION '):
            a=self.last_ack;s=self.selection
            expected=None if a is None or s is None else f'[DJTT-NATIVE-HUB] REFRESH-SELECTION source={s["source"]} from={a["from_token"]} to={a["to_token"]}; cached offer unchanged'
            if line!=expected or self.selection_token!=a['from_token']:raise ValueError('native read refresh retained an unrelated Map choice')
            self.selection_token=a['to_token'];self.retained.append(dict(text=line,log_end=end));return
        self.reader.feed(raw,end)
    def prepare(self):
        if self.pending is not None and not self.pending.stale:return None
        if self.reader.pending is not None or self.reader.cycle!=self.reader.ids:return None
        count=sum(r['previous']!=3 for r in self.reader.reads)
        if not count:return None
        cap,source=self.builder(self.reader.hub,self.services,self.source['native_profile_index'],self.source['native_venues'],self.source['phone_asset']);request=refresh_request(digest(self.accepted.encode()),digest(self.reader.hub.encode()),digest(cap),count);folder=self.root/f'{len(self.updates)+1:04d}';folder.mkdir();p=Update(self.reader.hub,source,cap,request,folder,self.position,count)
        write_once(folder/'hub.json',p.hub.encode());write_once(folder/'source.json',json_bytes(source));write_once(folder/'capsule.txt',cap);write_once(folder/'request.txt',request);write_once(folder/'capture.json',json_bytes(dict(captured_log_end=p.captured_end,reads=count,request_sha256=p.hash,supersedes=self.pending.hash if self.pending else None)))
        self.pending=p;self.updates.append(p);return p
    def send(self,update):
        if update is not self.pending or update.sent or update.stale:raise ValueError('native sync request is not its next unsent view')
        # Prior bytes are absent, acknowledged (consumed), or explicitly stale.
        # In every case the runtime cannot read their old capsule after this.
        publish(self.capsule_path,update.capsule);publish(self.request_path,update.request);update.sent=True;write_once(update.folder/'sent.json',json_bytes(dict(sent_log_end=self.position,request_sha256=update.hash)))
    def report(self):
        return dict(schema='djtt-native-live-phone-sync-1',checkpoint_sha256=digest(self.accepted.encode()),synced=self.synced,acks=self.acks,stales=self.stales,retained=self.retained,actual_read_flags=sum(p.reads for p in self.updates if(p.folder/'ack.json').exists()),offer_refreshes=0,new_fights=0,new_credits=0)
