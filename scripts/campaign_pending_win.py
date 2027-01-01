"""Recover the owner's actual native win into an atomic pending campaign slot.

Read-only physical/source replay precedes publication. Only a separate copy of
the original extension slot may receive the recovered win; native saves and the
protected source library are never publication targets. No new result is made.
"""
import json
import shutil
from pathlib import Path
from types import SimpleNamespace
from campaign_slots import CampaignSlots
from campaign_pending import Pending,FLAGS,decode
from djtt_native_automatic import require
from djtt_story_campaign import digest,json_bytes,write_once

POLICY='djtt-native-win-pending-publication-1'


def reconstruct(retained):
    from djtt_native_live_transition import audit
    from djtt_native_full_hub_cycles import arguments
    from djtt_campaign_prototype_native import services_for
    retained=Path(retained).resolve();options=json.loads((retained/'probe-options.json').read_text());argfile=Path(options['arguments'])
    accepted=audit(retained,argfile)
    require((retained/'acceptance.json').read_bytes()==json_bytes(accepted),'winning import requires unchanged physical acceptance')
    slot=json.loads((retained/'source-slot.json').read_text());source=CampaignSlots(slot['library']);before=source.load('djtt',slot['slot'])
    require(before['commit']==slot['commit']and digest(before['checkpoint'])==slot['checkpoint_sha256'], 'winning import source slot changed')
    session=json.loads((retained/'session.json').read_text());event=session['events'][0]
    require(event['sequence']==1178 and event['won']is True and len(session['events'])==1 and accepted['next_event']==70,
        'winning import needs the actual Manny win and unconsumed Jervis startup')
    args=arguments(SimpleNamespace(arguments=argfile),retained);services=services_for(args)
    declaration=json.loads((retained/'hub-session.json').read_text())
    require(declaration['live_player']is True and type(declaration['assisted'])is bool,'winning import input ownership differs')
    checkpoint=(retained/'provisional/0002-before.json').read_bytes()
    # The declaration holds the validated controller policies. source.json is
    # a rendered phone/capsule view and does not retain these options.
    flags={k:declaration[k]for k in FLAGS if k in declaration}
    origin=dict(source_parent_commit=before['commit'],source_parent_checkpoint_sha256=digest(before['checkpoint']),
        win_acceptance_sha256=digest(json_bytes(accepted)),win_result_sha256=digest((retained/'session/match-0001-result.bin').read_bytes()),
        win_receipt_sha256=digest((retained/'provisional/0001-receipt.json').read_bytes()),
        admission_sha256=digest((retained/'epochs/0002/automatic-proof.json').read_bytes()),
        pending_checkpoint_sha256=digest(checkpoint),parent_event=1178,pending_event=70,actual_parent_wins=1,
        assisted=declaration['assisted'],cash=event['cash'],dp=event['dp'])
    pending=Pending(checkpoint,before['checkpoint'],before['record']['fighter'],flags,origin);pending.validate_source(services)
    return pending,before,slot,accepted


def recover(retained,root,library,slot):
    root=Path(root);pending,before,source,accepted=reconstruct(retained)
    require(slot==source['slot'],'winning recovery retains its bound campaign slot identifier')
    protected=Path(source['library']).resolve()
    require(library.root!=protected and not library.root.is_relative_to(protected)
        and not protected.is_relative_to(library.root),'winning recovery requires a separate copied campaign library')
    root=root.resolve()
    require(root!=protected and not root.is_relative_to(protected)and not protected.is_relative_to(root),
        'winning recovery work must be separate from protected source')
    require(root!=library.root and not root.is_relative_to(library.root)and not library.root.is_relative_to(root),
        'winning recovery work and campaign library must be separate')
    target=library.directory('djtt',slot)
    if not(target/'current.json').exists():
        require(not target.exists(),'winning recovery target already contains incomplete state')
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copytree(CampaignSlots(protected).directory('djtt',slot),target)
    payload=pending.encode();evidence=digest(json_bytes(dict(policy=POLICY,acceptance=digest(json_bytes(accepted)),pending=digest(payload))))
    operation=digest(json_bytes(dict(policy=POLICY,parent=before['commit'],pending=digest(payload),evidence=evidence)))
    record=dict(schema=POLICY,library=str(library.root),slot=slot,parent=before['commit'],fighter=pending.fighter,
        retained=str(Path(retained).resolve()),checkpoint_sha256=digest(payload),operation=operation,evidence=evidence)
    write_once(root/'pending-win-publication.json',json_bytes(record))
    saved=library.commit('djtt',slot,payload,pending.fighter,operation=operation,evidence=evidence,expected=before['commit'])
    require(decode(saved['checkpoint'])==pending,'published pending checkpoint differs')
    receipt=dict(**record,commit=saved['commit'],revision=saved['record']['revision'],actual_parent_wins=1,
        pending_event=70,cash=pending.origin['cash'],dp=pending.origin['dp'],new_native_launches=0,new_results=0,
        source_unchanged=CampaignSlots(protected).load('djtt',slot)==before,
        scope='Recovered actual owner win and unconsumed required-fight continuation; source earnings already settled, no new outcome or duplicate credit.')
    require(receipt['source_unchanged'],'winning recovery changed protected source')
    write_once(root/'pending-win-receipt.json',json_bytes(receipt));return receipt
