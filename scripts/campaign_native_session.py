"""Opt-in application adapter for one continuous native DJTT hub session.

An immutable copy of the selected campaign is the replay source. Only a
closed, independently verified native Save/Quit can update the application's
selected DJTT slot. Native DJFFNY saves retain their existing restoration guard.
"""
import json
from pathlib import Path
import shutil
from types import SimpleNamespace
from campaign_slots import CampaignSlots
from djtt_animation import private_output
from djtt_story_campaign import digest,json_bytes,write_once

SCHEMA='djtt-native-application-session-1'


def require(value,message):
    if not value:raise ValueError(message)


def prepare(args,root,library):
    from campaign_native_required import requested
    required_policy=requested(args)
    from campaign_app import arguments_record,fight_args
    from djtt_campaign_prototype_native import services_for
    from djtt_hub import decode_hub
    from djtt_native_full_hub_cycles import qualified_venues,arguments
    require(args.resume_slot is not None,'continuous native entry requires an existing DJTT hub slot')
    require(not args.qa_route,'continuous native entry does not use the restarting menu QA route')
    from djtt_native_player_session import MAX_QA_FIGHTS
    goal=getattr(args,'native_session_qa_fights',None)
    require((args.human_playtest and goal is None)or(args.passive_chain and type(goal)is int and 0<=goal<=MAX_QA_FIGHTS),
        'continuous native entry requires a player or an explicit passive QA fight count')
    require(root!=library.root and not root.is_relative_to(library.root)and not library.root.is_relative_to(root),
        'native session work and campaign library must be separate')
    require(getattr(args,'native_direct_map',False)or getattr(args,'native_direct_map_policy',None)is None,'native Map policy requires its direct-Map opt-in')
    current=library.load('djtt',args.resume_slot);who=current['record']['fighter']
    profile_policy=None
    if getattr(args,'native_bound_profile',False):
        from djtt_native_profile import POLICY_HASH as PROFILE_HASH,require_qualified_battle
        require_qualified_battle(who,human=args.human_playtest,qa_fights=goal)
        profile_policy=PROFILE_HASH
    else:require(who['native_profile_index']==2,'continuous native entry currently qualifies native profile2 only')
    live=fight_args(args,root/'native',root/'native/selected-before.json',who['native_profile_index'])
    write_once(root/'native-arguments.json',json_bytes(dict(args=arguments_record(live))))
    configured=arguments(SimpleNamespace(arguments=root/'native-arguments.json'),root/'native')
    services=services_for(configured);hub=decode_hub(current['checkpoint'],services)
    projection=None
    if getattr(args,'native_all_destinations',False):
        from djtt_native_map_projection import POLICY_HASH,projected_venues
        projection=POLICY_HASH;venues=projected_venues(hub,services)
    else:venues=qualified_venues(hub,services)
    require(bool(venues),'this hub has no qualified native Map destination')
    source=CampaignSlots(root/'source-library')
    shutil.copytree(library.directory('djtt',args.resume_slot),source.directory('djtt',args.resume_slot))
    require(source.load('djtt',args.resume_slot)==current,'native application source snapshot differs')
    source_record=dict(library=str(source.root),slot=args.resume_slot,commit=current['commit'],native_venues=venues)
    if getattr(args,'native_direct_map',False):
        from djtt_native_map_transition import CURRENT_POLICY
        source_record['native_direct_map']=getattr(args,'native_direct_map_policy',None)or CURRENT_POLICY
    if projection is not None:source_record['native_map_projection']=projection
    if profile_policy is not None:source_record['native_profile_policy']=profile_policy
    write_once(root/'native-source.json',json_bytes(source_record))
    binding=dict(schema=SCHEMA,library=str(library.root),slot=args.resume_slot,parent=current['commit'],
        fighter=who,checkpoint_sha256=digest(current['checkpoint']),human=args.human_playtest,
        assisted=args.assist,qa_fights=goal,source_sha256=digest((root/'native-source.json').read_bytes()),
        arguments_sha256=digest((root/'native-arguments.json').read_bytes()))
    if 'native_direct_map'in source_record:binding['native_direct_map']=source_record['native_direct_map']
    if projection is not None:binding['native_map_projection']=projection
    if profile_policy is not None:binding['native_profile_policy']=profile_policy
    if required_policy is not None:binding['native_required_events']=required_policy
    write_once(root/'native-session-binding.json',json_bytes(binding))
    return binding


def finalize(root,library):
    """Replay physical evidence again; commit exactly once or refuse a stale slot."""
    from djtt_native_player_session_audit import audit
    from djtt_native_player_session import POLICY,PlayerController
    root=private_output(Path(root));b=json.loads((root/'native-session-binding.json').read_text())
    require(b['schema']==SCHEMA and b['library']==str(library.root),'native application publication library differs')
    require(digest((root/'native-source.json').read_bytes())==b['source_sha256']and
        digest((root/'native-arguments.json').read_bytes())==b['arguments_sha256'],'native application source/arguments binding differs')
    source=json.loads((root/'native-source.json').read_text());snapshot=CampaignSlots(root/'source-library')
    require(source['library']==str(snapshot.root)and source['slot']==b['slot']and source['commit']==b['parent'],
        'native application replay source is not its immutable snapshot')
    before=snapshot.load('djtt',b['slot'])
    require(before['commit']==b['parent']and before['record']['fighter']==b['fighter']and
        digest(before['checkpoint'])==b['checkpoint_sha256'],'native application initial checkpoint differs')
    native=root/'native';declaration=json.loads((native/'hub-session.json').read_text())
    require(declaration['live_player']==b['human']and declaration['assisted']==b['assisted']and
        declaration['qa_fights']==b['qa_fights'],'native application input ownership differs')
    require(declaration.get('native_direct_map')==b.get('native_direct_map')==source.get('native_direct_map'),'native application Map transition differs')
    require(declaration.get('native_map_projection')==b.get('native_map_projection')==source.get('native_map_projection'),
        'native application Map projection differs')
    require(declaration.get('native_profile_policy')==b.get('native_profile_policy')==source.get('native_profile_policy'),
        'native application CAP profile policy differs')
    slot=json.loads((native/'source-slot.json').read_text())
    require(slot==dict(library=str(snapshot.root),slot=b['slot'],commit=b['parent'],
        checkpoint_sha256=b['checkpoint_sha256'],fighter=b['fighter']),'native application used another source slot')
    required_policy=b.get('native_required_events')
    if required_policy is not None:
        from campaign_native_required import POLICY as REQUIRED_POLICY,EXPANDED_POLICY,CAP_POLICY,audit as required_audit
        from djtt_native_player_session import MAX_QA_FIGHTS
        require(required_policy in(REQUIRED_POLICY,EXPANDED_POLICY,CAP_POLICY)and declaration['policy']==required_policy and not b['human']and not b['assisted']
            and type(b['qa_fights'])is int and (2 if required_policy==CAP_POLICY else 3)<=b['qa_fights']<=MAX_QA_FIGHTS,
            'native application required-event ownership/policy differs')
        audit=required_audit
    accepted=audit(native,root/'native-arguments.json')
    require(accepted['policy']==(required_policy or(PlayerController.policy if b['human']else POLICY))and accepted['native_save_quit']and
        accepted['native_saves_restored']and accepted['source_slot_unchanged'],'native application session did not close safely')
    if required_policy is not None:
        require(accepted['physical_fights']==accepted['actual_losses']==accepted['actual_map_selections']+accepted['automatic_encounters']
            and accepted['new_wins']==accepted['new_permanent_credits']==0,
            'native required application physical/loss frontier differs')
    payload=(native/'final-hub.json').read_bytes()
    require(digest(payload)==accepted['final_hub_sha256'],'native application final checkpoint differs')
    # Acceptance is derived evidence: a crash may precede its first write.
    # Full physical replay above must pass; an existing different file refuses.
    write_once(native/'acceptance.json',json_bytes(accepted))
    evidence=digest(json_bytes(dict(binding=digest((root/'native-session-binding.json').read_bytes()),
        acceptance=digest(json_bytes(accepted)),session=digest((native/'session.json').read_bytes()))))
    operation=digest(json_bytes(dict(schema=SCHEMA,parent=b['parent'],checkpoint_sha256=digest(payload),evidence=evidence)))
    saved=library.commit('djtt',b['slot'],payload,b['fighter'],operation=operation,evidence=evidence,expected=b['parent'])
    receipt=dict(schema=SCHEMA,library=str(library.root),slot=b['slot'],parent=b['parent'],commit=saved['commit'],
        revision=saved['record']['revision'],checkpoint_sha256=digest(payload),operation=operation,evidence=evidence,
        actual_fights=accepted['physical_fights']if required_policy else accepted['actual_map_selections'],
        actual_wins=accepted['new_wins']if required_policy else accepted['actual_wins'],
        actual_losses=accepted['actual_losses'],native_launches=1,native_save_quit=True,native_saves_restored=True,
        original_story_implementation_changed=False,process_reload_seam=False,human=b['human'],assisted=b['assisted'])
    if b.get('native_map_projection')is not None:receipt['native_map_projection']=b['native_map_projection']
    if b.get('native_profile_policy')is not None:receipt['native_profile_policy']=b['native_profile_policy']
    if required_policy is not None:
        receipt.update(native_required_events=required_policy,actual_map_selections=accepted['actual_map_selections'],
            automatic_encounters=accepted['automatic_encounters'])
    write_once(root/'native-publication.json',json_bytes(receipt))
    return receipt


def run(args,root,library):
    from djtt_native_player_session import controller_type,audit
    from djtt_native_full_hub_cycles import run as session_run
    binding=prepare(args,root,library)
    kind=controller_type(json.loads((root/'native-source.json').read_text()),player=binding['human'],qa_fights=binding['qa_fights'])
    opts=SimpleNamespace(source=root/'native-source.json',arguments=root/'native-arguments.json',work=root/'native',
        run=True,commit_copy=False,record_returns=not args.no_record)
    if binding.get('native_required_events')is not None:
        from campaign_native_required import context_for,audit
        overrides=dict(deadline_seconds=900+360*binding['qa_fights'])
        from campaign_native_required import EXPANDED_POLICY
        if binding['native_required_events']==EXPANDED_POLICY:
            overrides['shot_schedule']=f"@djtt.native.input-bound({binding['qa_fights']}),2.001"
        kind=type('ApplicationRequiredEvents',(context_for(binding['native_required_events']),kind),overrides)
    session_run(opts,controller_type=kind,policy=kind.policy,human=binding['human'],assisted=binding['assisted'],
        auditor=audit,isolated_workdir=True)
    return finalize(root,library)
