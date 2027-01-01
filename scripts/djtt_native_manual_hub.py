#!/usr/bin/env python3
"""One ordinary native campaign round trip with player-owned hub controls.

The campaign controller supplies no phone/Map/Save-Quit input. A separate QA
adapter may navigate menus and observe one real passive loss. No fight outcome
is synthesized. Default prepares; the human winning gate requires the owner.
"""
import json
from pathlib import Path
from djtt_native_choice_cycles import Controller as ChoiceController,LiveQAController
from djtt_native_human_hub import Controller as HumanBase
from djtt_native_phone_sync import PhoneSync
from djtt_native_visit_audit import replay_visit
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_campaign_continuous import publish
from djtt_native_full_hub_cycles import parser,run

POLICY='djtt-native-manual-hub-ordinary-roundtrip-1'


def native_save_quit_seen(calls):
    """Require actual ordered native calls, tolerating the logger's spacing."""
    normalized=[c.lower().replace(' ','')for c in calls];at=0
    for wanted in('memcard.save(story/crib.swf)','game.startmainmenu(3)','control.getscreeninfo(intmain/mainmenu'):
        while at<len(normalized)and wanted not in normalized[at]:at+=1
        if at==len(normalized):return False
        at+=1
    return True


class Controller(ChoiceController):
    policy=POLICY
    manual_map_selection=True
    live_visit_replay=True
    final_serial=1
    allowed_outcomes=frozenset({(1,2),(2,1)})
    deadline_seconds=2700
    def configuration_context(self,config):
        config=super().configuration_context(config);config['manual_native_hub_controls']=True;return config
    def begin_return_visit(self,tail,elapsed,row):
        self.return_marker=row;self.return_visit_start=row['log_end'];self.return_position=self.return_visit_start;self.return_rest=b'';self.return_at=elapsed
        self.return_phone=PhoneSync(self.next_hub,self.services,self.return_source,self.root/'return-visits'/f'{self.serial:04d}',self.root/'refresh.txt',self.root/'refresh-capsule.txt')
        self.phase='returned-hub';self.manual_return=dict(return_marker=row,log_start=self.return_visit_start,start_elapsed=elapsed,call_start=self.call_start,native_crib=None,closed_elapsed=None)
        publish(self.root/'card.txt',b'')
    def return_menu_adapter(self,tail,elapsed):
        pass
    def feed_return(self,tail,elapsed):
        with Path(tail.path).open('rb')as stream:
            stream.seek(self.return_position)
            while block:=stream.read(65536):
                at=self.return_position-len(self.return_rest);self.return_position+=len(block);lines=(self.return_rest+block).split(b'\n');self.return_rest=lines.pop()
                for raw in lines:at+=len(raw)+1;self.return_phone.feed(raw+b'\n',at)
        update=self.return_phone.prepare()
        if update is not None:self.return_phone.send(update)
        calls=[c.replace(' ','')for c in tail.calls[self.call_start:]]
        if self.manual_return['native_crib']is None and any('getscreeninfo(story/crib'in c for c in calls):
            self.manual_return['native_crib']=elapsed;self.returns[-1]['native_crib']=elapsed
        self.return_menu_adapter(tail,elapsed)
        closed=native_save_quit_seen(calls)and self.return_phone.synced and self.return_phone.reader.pending is None and self.return_phone.reader.cycle==self.return_phone.reader.ids
        if not closed:return False
        if self.manual_return['native_crib']is None:raise ValueError('manual native Save/Quit lacks its returned Crib')
        if self.manual_return['closed_elapsed']is None:self.manual_return['closed_elapsed']=elapsed
        if elapsed-self.manual_return['closed_elapsed']<3:return False
        end=self.return_position-len(self.return_rest)
        following,proof=replay_visit(self.next_hub,self.services,self.return_source,tail.path,self.return_visit_start,end,self.root/'return-visits'/f'{self.serial:04d}',require_map=False,return_entry=True,result_cleanup=getattr(self,'native_result_cleanup',False))
        if following.encode()!=self.return_phone.accepted.encode()or proof['sync']!=self.return_phone.report():raise ValueError('manual native returned phone state differs from independent replay')
        write_once(self.folder()/'manual-return-replay.json',json_bytes(proof));self.manual_return.update(log_end=end,finish_elapsed=elapsed,phone_sync=self.return_phone.report());self.hub=following;self.phase='done';return True
    def advance(self,tail,elapsed):
        if self.phase not in('returning','returned-hub'):return super().advance(tail,elapsed)
        self.faults.check(tail.path);self.trace.poll(tail.path)
        if self.phase=='returning':
            rows=[r for r in self.trace.events if r['log_end']>self.return_log_start and r['text'].startswith(f'[DJTT-NATIVE-HUB] RETURN serial={self.serial} ')]
            if rows:
                if len(rows)!=1:raise ValueError('manual hub has duplicate native return')
                self.begin_return_visit(tail,elapsed,rows[0])
        if self.phase=='returned-hub'and self.feed_return(tail,elapsed):return True
        if elapsed>self.deadline_seconds:raise ValueError('manual native hub round-trip bound exceeded')
        publish(self.root/'progress.json',json_bytes(dict(serial=self.serial,phase=self.phase,elapsed=elapsed,returns=self.returns,pulses=self.pulses,phone_sync=self.return_phone.report()if hasattr(self,'return_phone')else None)));return False
    def report_context(self,report):
        report['manual_native_return']=getattr(self,'manual_return',None)
        if hasattr(self,'return_qa'):
            report['return_qa']=dict(phase=self.return_qa.phase,pulses=[dict(row,elapsed=row['elapsed']+self.return_at)for row in self.return_qa.pulses])
        return report


class HumanController(Controller,HumanBase):
    policy='djtt-native-human-manual-hub-roundtrip-1'


class QAController(LiveQAController,Controller):
    """All scripted hub input lives here, outside campaign admission/settlement."""
    policy=POLICY
    deadline_seconds=700
    def return_menu_adapter(self,tail,elapsed):
        from djtt_native_phone_probe import Controller as PhoneQA
        from types import SimpleNamespace
        if not hasattr(self,'return_qa'):self.return_qa=PhoneQA(self.root,self.return_source)
        # The reused frontend QA sees only this returned visit and its clock;
        # it cannot observe/press the preceding combat or choose its outcome.
        epoch=SimpleNamespace(calls=[c.replace(' ','')for c in tail.calls[self.call_start:]],path=tail.path)
        self.return_qa.advance(epoch,elapsed-self.return_at)
        if self.return_qa.error:raise ValueError(self.return_qa.error)


def audit(root,argument_file,*,human=False):
    from djtt_native_full_hub_audit import audit as replay
    return replay(root,argument_file,policy=HumanController.policy if human else POLICY,count=1,human=human,assisted=human,actual_map_choice=True,live_visit=True,manual_map_selection=True,manual_return=True)


def human_audit(root,argument_file):return audit(root,argument_file,human=True)


if __name__=='__main__':
    p=parser();p.description=__doc__;p.add_argument('--human-playtest',action='store_true');opts=p.parse_args()
    if opts.commit_copy and not opts.run:raise SystemExit('--commit-copy requires --run')
    human=opts.human_playtest;kind=HumanController if human else QAController
    print(json.dumps(run(opts,controller_type=kind,policy=kind.policy,human=human,assisted=human,auditor=human_audit if human else audit,isolated_workdir=True),indent=2))
