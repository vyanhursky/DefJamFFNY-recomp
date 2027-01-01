"""Prepare a private pending-fight fork from an actual parent and prelude.

This is not an ordinary hub or a new winning result. The current source gate
accepts only the retained two-loss Jervis experiment and its unconsumed event70
checkpoint. It never changes/publishes the protected campaign slot.
"""
import json
from pathlib import Path
from types import SimpleNamespace
from djtt_native_automatic import admission,require
from djtt_native_automatic_loss import audit as retained_audit
from djtt_native_full_hub_cycles import arguments
from djtt_campaign_prototype_native import services_for
from djtt_campaign_plan import plan_bytes
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_checkpoint import encode

POLICY='djtt-native-observed-pending-fight-fork-1'


ENTRY_POLICY='djtt-native-pending-fight-startup-1'



def native_cache_refresh(before,after):
    """Bound the qualified native VY2 cache refresh, preserving all other bytes.

    The original14C20 call refreshes Charisma20→21 in this retained profile.
    This fixture gate does not authorize another profile, arbitrary attributes,
    cosmetics, currency, Story progress or changes during actor creation.
    """
    from struct import unpack_from
    require(len(before)==len(after)==0x5950,'pending cache profile extent differs')
    require(before[:0x110]==after[:0x110]and before[0x114:]==after[0x114:],
        'pending original cache refresh changed another native profile field')
    prior=unpack_from('<I',before,0x110)[0];current=unpack_from('<I',after,0x110)[0]
    require((prior,current)==(20,21),'pending qualified VY2 Charisma refresh differs')
    return dict(function='00014c20',charisma_before=prior,charisma_after=current,
        before_sha256=digest(before),after_sha256=digest(after),other_profile_bytes_identical=True)


def entry_request(profile,event,checkpoint,plan,proof):
    import re
    require(type(profile)is int and 0<=profile<=3 and type(event)is int and event==70,
        'pending native entry profile/event is not qualified')
    require(all(isinstance(x,str)and re.fullmatch('[0-9a-f]{64}',x)for x in(checkpoint,plan,proof)),
        'pending native entry digest differs')
    token=digest(json_bytes(dict(policy=ENTRY_POLICY,profile=profile,event=event,
        checkpoint=checkpoint,plan=plan,proof=proof)))
    return f'DJNE1\n{token}\n{profile}\n{event}\n{checkpoint}\n{plan}\n{proof}\n'.encode('ascii')


def original(retained,argument_file):
    retained=Path(retained)
    accepted=retained_audit(retained,argument_file)
    require((retained/'acceptance.json').read_bytes()==json_bytes(accepted),
        'pending entry requires unchanged accepted physical ancestry')
    saved=json.loads((retained/'session.json').read_text())
    slot=json.loads((retained/'source-slot.json').read_text())
    args=arguments(SimpleNamespace(arguments=argument_file),retained)
    services=services_for(args)
    cp,old_plan,proof=admission(retained,services,1,saved['actions'],saved['results'][:1],
        saved['events'][:1],saved['log'],slot['fighter']['native_profile_index'])
    require(cp.sequence==70 and cp.phase=='awaiting_result','pending entry family is not qualified')
    plan=services.plan(cp,1);packed=plan_bytes(plan)
    record=dict(schema=POLICY,retained_session=str(retained.resolve()),arguments=str(Path(argument_file).resolve()),
        retained_acceptance_sha256=digest(json_bytes(accepted)),protected_source=slot,
        original_parent_serial=1,pending_sequence=cp.sequence,pending_checkpoint_sha256=digest(encode(cp)),
        first_plan_sha256=digest(packed),source_admission_sha256=digest(json_bytes(proof)),
        original_serial=2,new_native_serial=1,unconsumed_checkpoint_fork=True,
        original_parent_played=True,required_prelude_actually_confirmed=True,
        original_following_fight_was_observed_later=True,new_native_launches=0,new_results=0,new_credits=0,
        scope='A private fork of the retained BEFORE-Jervis checkpoint, reconstructed from the actual preceding Map result and confirmed source prelude. This is a pending-entry fixture; no ordinary hub, new outcome, canonical resume or saved campaign is claimed.')
    return cp,plan,packed,proof,record


def prepare(retained,argument_file,out):
    from djtt_animation import private_output
    out=private_output(out)
    if out.exists():raise ValueError('pending fork requires a new private output')
    cp,plan,packed,proof,record=original(retained,argument_file)
    out.mkdir(parents=True)
    for name,data in [('checkpoint.json',encode(cp)),('plan.txt',packed),('source-admission.json',json_bytes(proof)),
        ('first-plan.json',json_bytes(plan)),('source.json',json_bytes(record))]:write_once(out/name,data)
    return record


def verify(out):
    out=Path(out);saved=json.loads((out/'source.json').read_text())
    cp,plan,packed,proof,record=original(Path(saved['retained_session']),Path(saved['arguments']))
    for name,data in [('checkpoint.json',encode(cp)),('plan.txt',packed),('source-admission.json',json_bytes(proof)),
        ('first-plan.json',json_bytes(plan)),('source.json',json_bytes(record))]:
        require((out/name).read_bytes()==data,'pending fork differs from actual source ancestry: '+name)
    return cp,plan,packed,record


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--retained',type=Path,required=True);p.add_argument('--arguments',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();print(json.dumps(prepare(a.retained,a.arguments,a.out),indent=2))
