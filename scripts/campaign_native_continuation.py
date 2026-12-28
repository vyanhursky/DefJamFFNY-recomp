"""Application resume of a persisted, already-settled required encounter.

The pending slot is authoritative. A separate old hub is used only to load
native profile/resources; neither its Map nor its campaign state is resumed.
This explicit second adapter admits the persisted70win->75 family; the old
DJNE1/Jervis adapter remains unchanged. It requires one passive75 QA outcome
and native Save/Quit. Natural runtime qualification is tracked separately.
"""
import json
from pathlib import Path
import shutil
from types import SimpleNamespace
from campaign_slots import CampaignSlots
from campaign_pending import FLAGS
from campaign_pending_continuation import decode
from djtt_native_entry75 import entry_request
from djtt_animation import private_output
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_native_automatic import require

SCHEMA='djtt-native-continued75-application-session-2'
POLICY='djtt-native-saved-required75-loss-native-save-2'


def verify_source(path):
    path=Path(path);source=json.loads(path.read_text());root=path.parent
    require(source['schema']==SCHEMA and source['library']==str((root/'source-library').resolve())
        and source['binding_source']==str((root/'binding-source.json').resolve())
        and source['arguments']==str((root/'native-arguments.json').resolve()),'pending application source layout differs')
    before=CampaignSlots(source['library']).load('djtt',source['slot'])
    require(before['commit']==source['commit']and digest(before['checkpoint'])==source['checkpoint_sha256']
        and before['record']['fighter']==source['fighter'],'pending application snapshot differs')
    require(digest(Path(source['arguments']).read_bytes())==source['arguments_sha256'],'pending application arguments differ')
    pending=decode(before['checkpoint']);require(pending.fighter==source['fighter'],'pending application fighter differs')
    from djtt_native_hub_cycles import arguments
    from djtt_campaign_prototype_native import services_for
    args=arguments(SimpleNamespace(arguments=Path(source['arguments'])),root/'native')
    cp,plan,packed,hub=pending.validate_source(services_for(args))
    base=json.loads(Path(source['binding_source']).read_text())
    require(base['library']==str((root/'binding-library').resolve())and base['slot']==source['slot'],
        'pending native loading base escaped its separate library')
    old=CampaignSlots(base['library']).load('djtt',base['slot'])
    require(old['commit']==base['commit']and old['checkpoint']==pending.loading_base
        and old['record']['fighter']==pending.fighter,'pending native loading base differs')
    require({k:base[k]for k in FLAGS if k in base}==pending.native_flags,'pending native policy differs')
    origin=dict(schema=SCHEMA,arguments=source['arguments'],binding_source=source['binding_source'],
        protected_source=dict(library=base['library'],slot=base['slot'],commit=old['commit'],
            checkpoint_sha256=digest(old['checkpoint']),fighter=pending.fighter),
        canonical_source=dict(library=source['library'],slot=source['slot'],commit=before['commit'],
            checkpoint_sha256=digest(before['checkpoint']),fighter=pending.fighter),
        observed_win=pending.origin,scope='Persisted actual win; pending checkpoint is authoritative, old hub is profile/resource loading only.')
    return cp,plan,packed,origin


def prepare(args,root,library):
    from campaign_app import arguments_record,fight_args,inherit_hub_policy
    from djtt_native_hub_cycles import arguments
    from djtt_campaign_prototype_native import services_for
    from djtt_native_map_projection import projected_venues
    require(args.resume_slot is not None and args.passive_chain and not args.human_playtest and not args.assist
        and args.native_session_qa_fights==1 and not args.qa_route and not args.native_required_events,
        'saved pending entry currently requires exactly one unassisted passive QA fight')
    require(root!=library.root and not root.is_relative_to(library.root)and not library.root.is_relative_to(root),
        'pending application work and library must be separate')
    before=library.load('djtt',args.resume_slot);pending=decode(before['checkpoint'])
    require(pending.fighter==before['record']['fighter']and pending.fighter['native_profile_index']==2,
        'pending application native fighter binding differs')
    inherit_hub_policy(args,json.loads(pending.loading_base))
    live=fight_args(args,root/'native',root/'native/unused-loading-checkpoint.json',pending.fighter['native_profile_index'])
    write_once(root/'native-arguments.json',json_bytes(dict(args=arguments_record(live))))
    configured=arguments(SimpleNamespace(arguments=root/'native-arguments.json'),root/'native')
    services=services_for(configured);cp,plan,packed,hub=pending.validate_source(services)
    snapshot=CampaignSlots(root/'source-library')
    shutil.copytree(library.directory('djtt',args.resume_slot),snapshot.directory('djtt',args.resume_slot))
    require(snapshot.load('djtt',args.resume_slot)==before,'pending immutable source snapshot differs')
    # This hub never supplies campaign progress. It only lets the original
    # native Crib load the selected profile before DJNE2 takes the pending plan.
    loading=CampaignSlots(root/'binding-library')
    old=loading.commit('djtt',args.resume_slot,pending.loading_base,pending.fighter,
        operation=digest(json_bytes(dict(schema=SCHEMA,loading_base=digest(pending.loading_base)))),
        evidence=pending.origin['win_acceptance_sha256'],expected=None)
    base=dict(library=str(loading.root),slot=args.resume_slot,commit=old['commit'],
        native_venues=projected_venues(hub,services),**pending.native_flags)
    write_once(root/'binding-source.json',json_bytes(base))
    source=dict(schema=SCHEMA,library=str(snapshot.root),slot=args.resume_slot,commit=before['commit'],
        fighter=pending.fighter,checkpoint_sha256=digest(before['checkpoint']),
        binding_source=str((root/'binding-source.json').resolve()),arguments=str((root/'native-arguments.json').resolve()),
        arguments_sha256=digest((root/'native-arguments.json').read_bytes()))
    write_once(root/'pending-source.json',json_bytes(source));verify_source(root/'pending-source.json')
    binding=dict(schema=SCHEMA,library=str(library.root),slot=args.resume_slot,parent=before['commit'],
        fighter=pending.fighter,checkpoint_sha256=digest(before['checkpoint']),
        source_sha256=digest((root/'pending-source.json').read_bytes()),
        arguments_sha256=digest((root/'native-arguments.json').read_bytes()),human=False,assisted=False,qa_fights=1)
    write_once(root/'continued-native-session-binding.json',json_bytes(binding));return binding


def audit(root):
    from djtt_native_pending_loss_audit import audit as physical_audit
    root=Path(root);accepted=physical_audit(root,policy=POLICY,verifier=verify_source,entry_builder=entry_request)
    source=json.loads((root/'source.json').read_text());cp,plan,packed,origin=verify_source(Path(source['pending_source']))
    accepted.update(persisted_pending_source=origin['canonical_source'],carried_actual_parent_wins=2,
        carried_parent_cash=origin['observed_win']['cash'],carried_parent_dp=origin['observed_win']['dp'],
        scope='One actual passive N.O.R.E. loss resumed from saved Manny and Jervis wins; first genuine source hub and native Save/Quit replayed. No new win, repeated Manny/Jervis results, initial Map or invented hub.')
    return accepted


def finalize(root,library):
    root=private_output(Path(root));b=json.loads((root/'continued-native-session-binding.json').read_text())
    require(b['schema']==SCHEMA and b['library']==str(library.root)and b['human']is False
        and b['assisted']is False and b['qa_fights']==1,'pending application publication binding differs')
    require(digest((root/'pending-source.json').read_bytes())==b['source_sha256']
        and digest((root/'native-arguments.json').read_bytes())==b['arguments_sha256'],
        'pending application publication source/arguments changed')
    cp,plan,packed,origin=verify_source(root/'pending-source.json');src=origin['canonical_source']
    require(src==dict(library=str((root/'source-library').resolve()),slot=b['slot'],commit=b['parent'],
        checkpoint_sha256=b['checkpoint_sha256'],fighter=b['fighter']),'pending publication belongs to another saved fight')
    native=root/'native';require(json.loads((native/'source.json').read_text())['pending_source']==str((root/'pending-source.json').resolve()),
        'pending native session resumed another source')
    accepted=audit(native)
    require(accepted['actual_losses']==accepted['source_results']==1 and accepted['new_wins']==accepted['new_credits']==0
        and accepted['native_save_quit']and accepted['native_saves_restored'],'pending actual loss/save did not close')
    payload=(native/'final-hub.json').read_bytes();require(digest(payload)==accepted['final_hub_sha256'],'pending returned hub differs')
    write_once(native/'acceptance.json',json_bytes(accepted))
    evidence=digest(json_bytes(dict(binding=digest((root/'continued-native-session-binding.json').read_bytes()),
        acceptance=digest(json_bytes(accepted)),session=digest((native/'session.json').read_bytes()))))
    operation=digest(json_bytes(dict(schema=SCHEMA,parent=b['parent'],checkpoint_sha256=digest(payload),evidence=evidence)))
    saved=library.commit('djtt',b['slot'],payload,b['fighter'],operation=operation,evidence=evidence,expected=b['parent'])
    receipt=dict(schema=SCHEMA,library=str(library.root),slot=b['slot'],parent=b['parent'],commit=saved['commit'],
        revision=saved['record']['revision'],checkpoint_sha256=digest(payload),operation=operation,evidence=evidence,
        actual_fights=1,actual_wins=0,actual_losses=1,carried_actual_parent_wins=2,native_launches=1,
        native_save_quit=True,native_saves_restored=True,original_story_implementation_changed=False,
        scope='Saved pending fight consumed once; carried Manny and Jervis wins and provisional earnings retained in the returned campaign hub.')
    write_once(root/'continued-native-save-receipt.json',json_bytes(receipt));return receipt


def run(args,root,library):
    from djtt_native_pending_runtime import prepare as prepare_runtime
    from djtt_native_pending_loss import Controller,run as pending_run
    prepare(args,root,library)
    opts=SimpleNamespace(work=root/'native',pending=root/'pending-source.json',run=True)
    kind=type('SavedPendingController',(Controller,),dict(policy=POLICY))
    def prepare_native(options):
        context=prepare_runtime(options,verifier=verify_source,entry_builder=entry_request)
        context.env['RECOMP_DJTT_NATIVE_ENTRY_V2']='1'
        return context
    pending_run(opts,preparer=prepare_native,controller_type=kind,auditor=audit)
    return finalize(root,library)
