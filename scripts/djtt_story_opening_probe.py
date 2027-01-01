#!/usr/bin/env python3
"""Qualify captured native opening losses and prepare a linked second event.

The initial snapshot is an actual private PSP match-entry capture. The host CAP
remains separate. This tool checks original PSP routines, not live PSP returns.
"""
import argparse
from dataclasses import asdict,replace
import hashlib
import itertools
import json
from pathlib import Path
import struct

from djtt_animation import private_output
from djtt_story import advance_story_pages
from djtt_story_advance_probe import AdvanceOracle
from djtt_story_capture import read_capture
from djtt_story_checkpoint import Checkpoint,save,decode,encode
from djtt_story_crew_probe import CrewRewardOracle
from djtt_story_dialogue_probe import DialogueOracle
from djtt_story_identity import declarations,fighter_identities,venue_identities
from djtt_story_live_result import losing_statistics_input,winning_statistics_input
from djtt_story_match import match_plan
from djtt_story_match_probe import MatchOracle
from djtt_story_milestone_probe import MilestoneOracle
from djtt_story_milestones import milestone_notifications
from djtt_story_notification_probe import NotificationOracle
from djtt_story_notifications import profile_conditions,update_notifications
from djtt_story_opening import opening_loss
from djtt_story_opponents import resolve_opponents
from djtt_story_result import result_dialogue,retain_health,result_statistics
from djtt_story_result_probe import ResultOracle
from djtt_story_rewards import apply_rewards,read,write
from djtt_story_conditions import ConditionRandom,condition_table,select_conditions
from djtt_story_selection_probe import SelectionOracle


class Verifier:
    def __init__(self,elf,assets):
        names=(assets/'maestro/fightername.xml').read_bytes()
        self.result=ResultOracle(elf,names)
        self.dialogue=DialogueOracle(elf,names)
        self.advance=AdvanceOracle(elf,names)
        self.milestone=MilestoneOracle(elf,names)
        self.rewards=CrewRewardOracle(elf,names,(assets/'main_all.dat').read_bytes())

    def complete(self,cp,capture,*,completion=None,flags=0):
        if flags not in (0,1):raise ValueError('ordinary result flags must be zero or one')
        completion=opening_loss if completion is None else completion
        finished,receipt=completion(cp,capture,self.rewards.tables)
        result=read_capture(capture);actor=result['fighters'][0]
        proof={'dialogue':self.dialogue.select(cp.state,cp.frontend,flags),'permutations':[],
               'original_calls':1,'identical_input_reuses':0}
        checked={}
        def check(name,function,*args,**kwargs):
            # These bounded oracles restore their complete input pages on each
            # call. Reuse only a proof with byte-identical arguments/expected
            # pages, within this one result; never cache by final output alone.
            key=(name,args,tuple(sorted(kwargs.items())))
            if key not in checked:
                checked[key]=function(*args,**kwargs);proof['original_calls']+=1
            else:proof['identical_input_reuses']+=1
            return checked[key]
        _,front=result_dialogue(cp.state,cp.frontend,flags)
        for limbs in itertools.permutations(actor['limb_words']):
            health=struct.pack('<7I',*actor['health_words'],*limbs)
            s,p=cp.state,cp.profile
            row={'health':check('health',self.result.transfer_health,s,p,front,health,flags)}
            p=retain_health(s,p,front,health,flags)
            summary=(winning_statistics_input if flags else losing_statistics_input)(result)
            row['statistics']=check('statistics',self.result.transfer,s,p,summary,flags)
            p=result_statistics(s,p,summary,flags)
            row['advance']=check('advance',self.advance.advance,s,p,flags)
            _,s,p=advance_story_pages(s,p,flags)
            row['milestone']=check('milestone',self.milestone.check,s,p)
            _,s,p=milestone_notifications(s,p)
            row['rewards']=check('rewards',self.rewards.compare,(s,p,cp.unlocks,front),flags,
                expected=(finished.state,finished.profile,finished.unlocks,finished.frontend))
            proof['permutations'].append(row)
        try:completion(finished,capture,self.rewards.tables)
        except ValueError:pass
        else:raise AssertionError('duplicate result accepted')
        return finished,dict(receipt=receipt,proof=proof,duplicate_refused=True)


def run(args):
    out=private_output(args.work);out.mkdir(parents=True,exist_ok=False)
    a,m=args.assets,args.assets/'maestro'
    paths={'elf':args.elf,'host':args.host/'default.xbe','names':m/'fightername.xml',
        'main':a/'main_all.dat','common':m/'fe_common/FE_COMMON.gz','groups':m/'venue_id.xml',
        'conditions':m/'arisedata/evt0.bin','messages':m/'arisedata/msg0.bin',
        'first_sequence':m/'arisedata/se0001.bin','second_sequence':m/'arisedata/se1169.bin',
        'fighters':a/'fighter.xml','venues':a/'venue.xml',
        'host_fighters':args.host/'fighter.xml','host_venues':args.host/'venue.xml'}
    paths.update({name:args.snapshot/(name+'.bin') for name in ('story','profile','frontend','unlocks')})
    blobs={k:p.read_bytes() for k,p in paths.items()}
    sources={k:hashlib.sha256(v).hexdigest() for k,v in blobs.items()}
    from djtt_xbox_oracle import XBE_SHA
    if sources['host']!=XBE_SHA:raise ValueError('requires audited host executable')
    cp=Checkpoint(1,'awaiting_result',blobs['story'],blobs['profile'][:8192],blobs['unlocks'],
        blobs['frontend'],(1,2,3,4),1,3,0,sources)
    save(out/'first-before.json',cp);cp=decode((out/'first-before.json').read_bytes(),sources)
    verifier=Verifier(args.elf,a)
    first,report=verifier.complete(cp,args.capture.read_bytes())
    parent=save(out/'first-complete.json',first)
    assert decode((out/'first-complete.json').read_bytes(),sources)==first
    (out/'first-proof.json').write_text(json.dumps(report,indent=2)+'\n')
    groups=blobs['groups'];notifier=NotificationOracle(args.elf,groups)
    selector=SelectionOracle(args.elf,groups)
    rng=ConditionRandom(first.rng_words,first.rng_front,first.rng_rear);rng.draws=first.rng_draws
    s,p=first.state,first.profile
    notification=notifier.update(s,p,blobs['messages'],tuple(rng.words),front=rng.front,rear=rng.rear)
    s,p=update_notifications(s,p,blobs['messages'],notifier.groups,rng)
    condition=profile_conditions(p,selector.groups)
    selections=[]
    for refresh in range(8):
        selection=selector.select(blobs['conditions'],condition,tuple(rng.words),1,
                                  exclusions=(-1,-1),front=rng.front,rear=rng.rear)
        selected=select_conditions(condition_table(blobs['conditions']),condition,rng,1)
        if selection['selection']!=selected:raise AssertionError('next selection differs')
        selections.append(selection)
        if 1169 in selected['candidates']:break
    (out/'selection-refreshes.json').write_text(json.dumps(selections,indent=2)+'\n')
    if 1169 not in selected['candidates']:raise AssertionError('Manny was not offered within eight original selection refreshes')
    index=selected['candidates'].index(1169)
    if 4 not in selected['venues'][index]:raise AssertionError('Dragon House is not an admitted next venue')
    s=bytearray(s);write(s,0,1169);write(s,0x1f4,0);s[0x210:0x324]=blobs['second_sequence'];s=bytes(s)
    match=MatchOracle(args.elf,paths['common'],blobs['fighters'],blobs['venues'])
    opponents=match.resolve(s,p,tuple(rng.words),front=rng.front,rear=rng.rear)
    s=resolve_opponents(s,p,match.pools,rng,match.bases);s=match.fill_venue(s,4)
    setup=match.configure_pages(s,p,tuple(rng.words),selected_venue=4,front=rng.front,rear=rng.rear)
    plan=match_plan(s,p,match.roster)
    f=bytearray(first.frontend);write(f,0x18,plan.core_ids[0]);write(f,0x1c,38);write(f,0x70,-1)
    next_cp=replace(first,sequence=1169,phase='awaiting_result',state=s,profile=p,frontend=bytes(f),
        rng_words=tuple(rng.words),rng_front=rng.front,rng_rear=rng.rear,rng_draws=rng.draws,
        sources={**sources,'parent_checkpoint':parent},receipts=())
    save(out/'second-before.json',next_cp)
    assert decode((out/'second-before.json').read_bytes(),next_cp.sources)==next_cp
    fighters=fighter_identities(declarations(blobs['fighters'],'fighterlist','fighter',('name','coreID','model')),
        declarations(blobs['host_fighters'],'fighterlist','fighter',('name','coreID','model','ID')),match.roster)
    venues=venue_identities(declarations(blobs['venues'],'venuelist','venue',('filename',)),
        declarations(blobs['host_venues'],'venuelist','venue',('filename','ID','feID')),match.venue_map)
    second=dict(notification=notification,selections=selections,opponents=opponents,setup=setup,plan=asdict(plan),
        host_opponent=asdict(fighters[38]),host_venue=asdict(venues[4]),parent_checkpoint=parent,
        rng_contract='Explicit research RNG seed; not captured retail RNG initialization.')
    (out/'next-proof.json').write_text(json.dumps(second,indent=2)+'\n')
    if args.second_capture:
        final,second_report=verifier.complete(next_cp,args.second_capture.read_bytes())
        save(out/'second-complete.json',final)
        assert decode((out/'second-complete.json').read_bytes(),final.sources)==final
        (out/'second-proof.json').write_text(json.dumps(second_report,indent=2)+'\n')
    return dict(first=report['receipt'],next=second,second_completed=bool(args.second_capture),
        save_reload_identical=True,limits=['Separate research checkpoints, not either retail save format.',
        'Qualifying 8 KiB profile page only; original full PSP snapshots remain unchanged.',
        'Actual PSP opening profile plus host fights; CAP stats, appearance, moves and score not converted.',
        'Original boundary execution only; no uninterrupted native frontend or live PSP return claim.'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','assets','host','snapshot','capture','work'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--second-capture',type=Path)
    args=parser.parse_args();report=run(args)
    (args.work/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
