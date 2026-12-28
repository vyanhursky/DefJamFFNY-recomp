#!/usr/bin/env python3
"""Separate actual native Map admission from a bounded QA navigation adapter.

The base controller emits no Map input and accepts any offered qualified pin.
The QA subclass chooses Dragon House rather than the former preferred Limit.
Default prepares; actual runs use a passive loss, native return and Save/Quit.
This is a research controller, not a finished normal-user campaign app.
"""
import json
from pathlib import Path
from djtt_native_full_hub_cycles import Controller as FullController,parser,run
from djtt_native_phone_sync import PhoneSync
from djtt_native_map_choice import MapChoice
from djtt_native_map_navigation import Navigator
from djtt_story_campaign import digest,json_bytes,write_once

POLICY='djtt-native-actual-map-choice-cycles-1'


class Controller(FullController):
    policy=POLICY
    final_serial=1
    def reset_navigation(self,start):
        super().reset_navigation(start)
        source=json.loads((self.folder()/'source.json').read_text())
        self.visit=PhoneSync(self.hub,self.services,source,self.root/'visits'/f'{self.serial:04d}',self.root/'refresh.txt',self.root/'refresh-capsule.txt')
        self.choice=MapChoice(self.visit);self.visit_position=start;self.visit_rest=b'';self.visit_start=start;self.visit_initial=self.hub;self.visit_source=source
    def map_advance(self,tail,elapsed):
        with Path(tail.path).open('rb')as f:
            f.seek(self.visit_position)
            while block:=f.read(65536):
                at=self.visit_position-len(self.visit_rest);self.visit_position+=len(block);lines=(self.visit_rest+block).split(b'\n');self.visit_rest=lines.pop()
                for raw in lines:at+=len(raw)+1;self.visit.feed(raw+b'\n',at)
        update=self.visit.prepare()
        if update is not None:self.visit.send(update)
        if self.choice.ready()is not None:
            proof=self.choice.claim();self.hub=self.visit.accepted;self.venue=proof['venue']
            if getattr(self,'live_visit_replay',False):
                from djtt_native_visit_audit import replay_visit
                proof.update(visit_log_start=self.visit_start,visit_log_end=self.visit.position)
                checked,receipt=replay_visit(self.visit_initial,self.services,self.visit_source,tail.path,self.visit_start,self.visit.position,self.root/'visits'/f'{self.serial:04d}',return_entry=getattr(self,'returned_visit_entry',False)and self.serial>1,result_cleanup=getattr(self,'native_result_cleanup',False)and self.serial>1)
                if checked.encode()!=self.hub.encode()or receipt['sync']!=proof['read_sync']:raise ValueError('live native visit differs from independent source replay')
                write_once(self.folder()/'visit-replay.json',json_bytes(receipt))
            write_once(self.folder()/'map-admission.json',json_bytes(proof))
            self.prepare_fight(tail,elapsed,proof['selection'])


class QAController(Controller):
    """Only this adapter knows a preferred test target or emits Map input."""
    target=4
    def reset_navigation(self,start):
        super().reset_navigation(start)
        self.nav=Navigator([v['source_id']for v in self.venues],self.target)
    def map_advance(self,tail,elapsed):
        super().map_advance(tail,elapsed)
        if self.phase=='combat':return
        if self.map_at is None:
            if not any('getscreeninfo(battle/chsvenue'in c for c in tail.calls[self.call_start:]):return
            self.map_at=elapsed
            resets=[r for r in self.trace.events if r['log_end']>self.map_start and r['text']=='[DJTT-NATIVE-HUB] MAP-RESET']
            if resets:self.info_seen=resets[-1]['log_end']
        for event in self.trace.events:
            if event['log_end']<=self.info_seen or not event['text'].startswith('[DJTT-NATIVE-HUB] MAP-PHOTO source='):continue
            bits=event['text'].split();identifier=int(bits[2].split('=')[1]);pin=int(bits[3].split('=')[1]);self.info_seen=event['log_end']
            if identifier==-1:continue
            venue=next((v for v in self.venues if v['source_id']==identifier),None)
            if venue is None or venue['fe_id']!=pin or bits[-1]!='token='+digest(self.visit.accepted.encode()):raise ValueError('QA Map photo differs from the accepted source view')
            self.nav.observe(identifier,event['log_end'])
        if elapsed-self.map_at>=12:
            move=self.nav.step(elapsed)
            if move:
                self.pulse(f'map-move-{len(self.nav.moves)}',move['key'],elapsed,elapsed)
                self.navigation.append(dict(serial=self.serial,**move))



class LiveQAController(QAController):
    policy='djtt-native-live-phone-actual-map-cycles-1'
    manual_map_selection=True
    live_visit_replay=True
    def reset_navigation(self,start):
        super().reset_navigation(start)
        self.qa_page=None;self.qa_page_at=None;self.qa_room=None;self.qa_room_at=0;self.qa_read_ids=set();self.qa_seen_reads=set();self.qa_inbox_exit=False
    def map_advance(self,tail,elapsed):
        super().map_advance(tail,elapsed)
        if self.phase=='combat':return
        screens=[(i,c)for i,c in enumerate(tail.calls)if c.startswith('control.getscreeninfo(')];last=screens[-1]if screens else(-1,'')
        if last[0]!=self.qa_room:self.qa_room=last[0];self.qa_room_at=elapsed
        for row in self.visit.reader.reads:
            if row['previous']==2 and row['log_end']not in self.qa_seen_reads:
                self.qa_page=row['log_end'];self.qa_page_at=elapsed;self.qa_read_ids.add(row['id']);self.qa_seen_reads.add(row['log_end'])
        if 'getscreeninfo(story/msgcentr'in last[1]and self.qa_page_at is not None:
            self.pulse(f'qa-continue-initial-{self.qa_page}','a',self.qa_page_at+8,elapsed)
        forced={r['id']for r in self.visit_source['selected_messages']if r['flag']==2}
        if 'getscreeninfo(story/msgcentr'in last[1]and forced<=self.qa_read_ids and self.visit.synced and f'{self.serial}:qa-open-initial-map'in self.sent:
            self.qa_inbox_exit=True
            self.pulse('qa-leave-ordinary-inbox','b',self.qa_room_at+8,elapsed)
        if 'getscreeninfo(story/crib'in last[1]and forced<=self.qa_read_ids and self.visit.synced:
            self.pulse('qa-open-map-after-inbox'if self.qa_inbox_exit else'qa-open-initial-map','a',self.qa_room_at+12,elapsed)

from djtt_native_human_hub import Controller as HumanBase


class HumanController(Controller,HumanBase):
    # Reuse the already labelled health/Blazin fork and actual-human input
    # policy; only Map admission changes. No QA Map or combat pulses.
    policy='djtt-native-human-actual-map-choice-1'
    manual_map_selection=True


def human_audit(root,argument_file):
    from djtt_native_full_hub_audit import audit as replay
    return replay(root,argument_file,policy=HumanController.policy,count=1,human=True,assisted=True,actual_map_choice=True)



def live_audit(root,argument_file):
    from djtt_native_full_hub_audit import audit as replay
    return replay(root,argument_file,policy=LiveQAController.policy,count=1,actual_map_choice=True,live_visit=True,manual_map_selection=True)

class LiveHumanController(HumanController):
    policy='djtt-native-human-live-phone-actual-map-1'
    live_visit_replay=True


def live_human_audit(root,argument_file):
    from djtt_native_full_hub_audit import audit as replay
    return replay(root,argument_file,policy=LiveHumanController.policy,count=1,human=True,assisted=True,actual_map_choice=True,live_visit=True,manual_map_selection=True)


def audit(root,argument_file):
    from djtt_native_full_hub_audit import audit as replay
    accepted=replay(root,argument_file,policy=POLICY,count=1,actual_map_choice=True)
    choice=json.loads((Path(root)/'epochs/0001/map-admission.json').read_text())
    source=json.loads((Path(root)/'epochs/0001/source.json').read_text())
    if choice['venue']['source_id']!=4 or not any(v['source_id']==16 for v in source['native_venues']):raise ValueError('choice QA did not exercise Dragon House while the former preferred Limit was offered')
    return accepted


if __name__=='__main__':
    p=parser();p.description=__doc__;p.add_argument('--live-phone',action='store_true',help='Synchronize actual initial phone reads and replay the complete loaded visit before admitting a Map choice');p.add_argument('--human-playtest',action='store_true',help='Owner chooses an offered native Map venue and wins once; no QA Map input');opts=p.parse_args()
    if opts.commit_copy and not opts.run:raise SystemExit('--commit-copy requires --run')
    human=opts.human_playtest
    kind=LiveHumanController if human and opts.live_phone else HumanController if human else LiveQAController if opts.live_phone else QAController
    print(json.dumps(run(opts,controller_type=kind,policy=kind.policy,human=human,assisted=human,auditor=live_human_audit if human and opts.live_phone else human_audit if human else live_audit if opts.live_phone else audit,isolated_workdir=True),indent=2))
