#!/usr/bin/env python3
"""Replay a closed passive-return probe; optionally save its disposable copy.

Default previews only. --commit-copy targets ROOT/library exclusively, after
replaying the actual fight, summary, both hub menus and consumed input domains.
The source campaign library and original DJFFNY saves are never written here.
"""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace
from campaign_slots import CampaignSlots, identifier
from campaign_menu_runtime import replay, result_record, unpacked_slot
from djtt_animation import private_output
from djtt_story_campaign import digest, json_bytes, write_once
from djtt_story_checkpoint import encode
from djtt_story_capture import read_capture
from djtt_scene_ui import UiTrace
from djtt_inprocess_hub_return import verify_retired_requests

POLICY='djtt-closed-inprocess-return-copy-publication-1'


def require(value,message):
    if not value:raise ValueError(message)


def arguments(value):
    return SimpleNamespace(**{k:Path(v['path'])if isinstance(v,dict)and set(v)=={'path'}else v for k,v in value.items()})


def menu_trace(root,log):
    bootstrap=json.loads((root/'bootstrap.json').read_text())
    ends=[json.loads(p.read_text())['log_end']for p in root.glob('[0-9][0-9][0-9][0-9].json')]
    require(bool(ends),'closed hub menu has no confirmed actions')
    trace=UiTrace(bootstrap['log_start']);trace.poll(log,limit=max(ends));return trace


def verify(root):
    import djtt_campaign_prototype_native as native
    from djtt_hub import snapshot
    root=private_output(root)
    acceptance=json.loads((root/'acceptance.json').read_text())
    report=json.loads((root/'session.json').read_text());route=json.loads((root/'route.json').read_text())
    require(acceptance.get('schema')=='djtt-one-process-ordinary-loss-crib-return-acceptance-1'and
        acceptance.get('native_saves_restored')is True and acceptance.get('native_launches')==1 and
        acceptance.get('physical_fights_completed')==1 and acceptance.get('campaign_published')is False and
        report.get('save_ok')is True and not report.get('runtime_faults')and not report.get('verification_error')and
        report.get('campaign_committed')is False,'return probe is not a restored unpublished single-fight boundary')
    require(acceptance.get('route')==route and route.get('source_slot_unchanged')is True and
        route.get('copy_slot_unchanged')is True,'return probe slot/route attestation differs')
    raw=json.loads((root/'probe-arguments.json').read_text())
    require(raw.get('schema')=='djtt-inprocess-opening-arguments-1','return probe arguments are unavailable')
    opts,args=arguments(raw['options']),arguments(raw['native'])
    require(getattr(opts,'passive_return',False)is True and opts.run is True and args.passive_chain is True and
        args.human_playtest is False and args.initialization_only is False and args.assist is False,
        'copy publication requires an actual passive-return probe')
    require(opts.work.resolve()==root and args.work.resolve()==root and
        args.checkpoint.resolve()==root/'selected-before.json','return probe work binding differs')
    slot=identifier(opts.slot);require(args.probe_slot==slot,'return probe slot differs')
    target=root/'library';source=opts.library.resolve()
    require(target.is_dir()and source!=target and not target.is_relative_to(source)and
        not source.is_relative_to(target),'source and disposable copy libraries must be separate')
    b=json.loads((root/'menu/bootstrap.json').read_text())
    rows=[unpacked_slot(row)for row in b['slots']]
    require(len(rows)==1 and rows[0]['record']['slot']==slot and rows[0]['record']['campaign']=='djtt',
        'probe must retain exactly its selected DJTT slot')
    baseline=rows[0];original=CampaignSlots(source)
    require(original.load('djtt',slot)==baseline,'source campaign changed since the closed probe')
    services=native.services_for(args)
    first,first_proof=replay(root/'menu',services,report['log'],root/'scene-acks')
    returned,returned_proof=replay(root/'returned-menu',services,report['log'],root/'scene-acks')
    require(first_proof==acceptance['initial_menu']and returned_proof==acceptance['returned_menu']and
        result_record(first)==route['result']and result_record(returned)==route['returned_result'],
        'closed return menu replay differs')
    require(first['kind']=='start-djtt-fight'and first['slot']==slot and
        encode(first['checkpoint'])==(root/'selected-before.json').read_bytes()and
        returned['kind']=='save-djtt-hub'and returned['destination']=='exit'and returned['slot']==slot,
        'copy publication lacks the selected fight or actual Save/Quit boundary')
    domains=dict(initial_menu=verify_retired_requests(root/'initial-menu-retired-input',menu_trace(root/'menu',report['log'])),
        returned_menu=verify_retired_requests(root/'returned-menu-retired-input',menu_trace(root/'returned-menu',report['log'])))
    require(domains==acceptance.get('input_domains'),'closed return input-domain binding differs')
    _,_,candidate=native.session_candidate(root);boundary=[]
    audit=native.audit_session(root,args,candidate=candidate,checkpoint_out=boundary)
    require(audit==acceptance['campaign'],'closed return campaign replay differs')
    require(snapshot(boundary[0],services,retail_venues=True).encode()==(root/'returned-provisional-hub.json').read_bytes(),
        'closed return source hub differs')
    observed=read_capture((root/'session/match-0001-result.bin').read_bytes())
    require(observed['winners']==2 and observed['losers']==1 and len(report['events'])==1 and
        len(report['results'])==1 and not(root/'session/plan-0002.txt').exists(),
        'copy publication requires exactly one real loss and no second plan')
    payload=returned['hub'].encode();character=baseline['record']['fighter']
    require(returned['character']==character,'returned hub character binding differs')
    binding=dict(policy=POLICY,slot=slot,parent=baseline['commit'],payload_sha256=digest(payload),
        acceptance_sha256=digest((root/'acceptance.json').read_bytes()))
    operation=digest(json_bytes(binding))
    evidence=digest(json_bytes(dict(session_sha256=digest((root/'session.json').read_bytes()),
        campaign=audit,initial_menu=first_proof,returned_menu=returned_proof,input_domains=domains)))
    preview=dict(schema=POLICY,copy_library=str(target),source_library=str(source),slot=slot,
        expected_parent=baseline['commit'],proposed_revision=baseline['record']['revision']+1,
        checkpoint_sha256=digest(payload),operation=operation,evidence=evidence,character=character,
        source_slot_unchanged=True,new_native_launches=0,
        qualification='Closed source replay and actual Save/Quit; optional publication targets only the probe-owned disposable copy.')
    return dict(root=root,target=target,source=original,baseline=baseline,slot=slot,payload=payload,
        character=character,operation=operation,evidence=evidence,preview=preview)


def run(args):
    value=verify(args.work);root=value['root'];preview=value['preview']
    write_once(root/'copy-publication-preview.json',json_bytes(preview))
    if not args.commit_copy:return dict(prepared=True,published_copy=False,**preview)
    require(value['source'].load('djtt',value['slot'])==value['baseline'],
        'source campaign changed before copy publication')
    library=CampaignSlots(value['target'])
    saved=library.commit('djtt',value['slot'],value['payload'],value['character'],
        operation=value['operation'],evidence=value['evidence'],expected=value['baseline']['commit'])
    require(value['source'].load('djtt',value['slot'])==value['baseline'],
        'source campaign changed during copy publication')
    receipt=dict(schema=POLICY,preview_sha256=digest(json_bytes(preview)),copy_commit=saved['commit'],
        copy_revision=saved['record']['revision'],checkpoint_sha256=digest(saved['checkpoint']),
        source_slot_unchanged=True,new_native_launches=0,published_copy=True,
        qualification='Verified returned hub saved only to the probe-owned disposable library; original campaign/native saves unchanged.')
    write_once(root/'copy-publication.json',json_bytes(receipt));return receipt


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--work',type=Path,required=True,help='Closed accepted --passive-return probe directory')
    p.add_argument('--commit-copy',action='store_true',help='Save the verified returned hub only to this probe’s disposable library')
    return p


if __name__=='__main__':print(json.dumps(run(parser().parse_args()),indent=2))
