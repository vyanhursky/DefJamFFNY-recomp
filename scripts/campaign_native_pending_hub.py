"""Opt-in natural pending campaign through first native Hub/SaveQuit publication.

Preparation snapshots the authoritative pending slot. The old hub loads only
profile/resources. Actual natural results and human UI must independently replay
before a single idempotent CAS replaces the selected DJTT slot with its hub.
"""
import copy
import json
from pathlib import Path
from types import SimpleNamespace
from campaign_slots import CampaignSlots
from campaign_pending import is_pending
from djtt_animation import private_output
from djtt_native_automatic import require
from djtt_story_campaign import digest,json_bytes,write_once
SCHEMA='djtt-native-pending-first-hub-application-2'
BINDING='pending-hub-native-session-binding.json'


def requested(args):
    enabled=getattr(args,'native_pending_hub',False)
    prepare=getattr(args,'prepare_native_pending_hub',False)
    startup=getattr(args,'native_pending_hub_startup_check',False)
    require(all(type(value)is bool for value in(enabled,prepare,startup)),'natural pending application flags must be explicit')
    require(enabled or not(prepare or startup),'pending preparation/startup requires --native-pending-hub')
    if not enabled:return False
    require(all(type(getattr(args,name,False))is bool for name in('continuous_native_session','human_playtest','passive_chain','assist')),
        'natural pending player/assistance flags must be explicit')
    require(getattr(args,'continuous_native_session',False) and getattr(args,'human_playtest',False)
        and not getattr(args,'passive_chain',False) and getattr(args,'native_session_qa_fights',None)is None
        and getattr(args,'resume_slot',None)is not None,'natural pending first-hub requires continuous physical-player entry and saved pending slot')
    require(not(prepare and startup) and not any(getattr(args,name,None) for name in
        ('qa_route','native_required_events','native_winning_save','recover_native_win','recover_step')),
        'natural pending first-hub cannot combine another session/recovery policy')
    return True


def prepare(args,root,library):
    from campaign_native_pending import prepare as prepare_snapshot
    from djtt_native_pending_hub_player import POLICY,STARTUP
    require(requested(args),'natural pending application policy is absent')
    current=library.load('djtt',args.resume_slot)
    require(is_pending(current['checkpoint']) and not(library.root/'test-only-native-outcomes.json').exists(),
        'natural pending first-hub requires the actual saved70 parent, not a hub,75 or test envelope')
    # Reuse the existing immutable source/profile-loading preparation. Those
    # passive options describe snapshot creation only; the new runtime owns
    # physical controls and has its separate declaration/validator below.
    snapshot_args=copy.copy(args)
    snapshot_args.passive_chain=True;snapshot_args.human_playtest=False;snapshot_args.assist=False
    snapshot_args.native_session_qa_fights=1
    base=prepare_snapshot(snapshot_args,root,library)
    require(base['parent']==current['commit'],'pending parent changed during preparation')
    binding=dict(schema=SCHEMA,library=str(library.root),slot=base['slot'],parent=base['parent'],fighter=base['fighter'],
        checkpoint_sha256=base['checkpoint_sha256'],base_binding_sha256=digest((root/'pending-native-session-binding.json').read_bytes()),
        source_sha256=digest((root/'pending-source.json').read_bytes()),arguments_sha256=digest((root/'native-arguments.json').read_bytes()),
        human=True,assisted=args.assist,prepared_only=args.prepare_native_pending_hub,
        startup_check=args.native_pending_hub_startup_check,native_policy=STARTUP if args.native_pending_hub_startup_check else POLICY)
    write_once(root/BINDING,json_bytes(binding))
    instructions='Resume your saved Jervis fight, then return to the Crib and save.\n\n1. Let the native profile-loading screen finish. The saved required Jervis fight\n   starts directly; no Map selection or replay of Manny is needed.\n2. Click the game window and play Jervis. Assistance, when selected, is player-\n   only infinite health and full Blazin; the opponent remains normal.\n3. Confirm the results and any story pages normally. A Jervis win continues to\n   the source-selected required second fight (N.O.R.E. in the rehearsed fixture).\n   Finish that fight too. A Jervis loss returns directly to the Crib.\n4. In the native Crib, finish required Messages, then choose Save and Quit.\n   Do not select a third fight in this bounded test.\n5. Let the game close and the application verify and save the DJTT campaign.\n   Report a crash, stall, wrong character or unexpected menu.\n\nThe original DJFFNY save files are restored. DJTT uses its separate selected\ncampaign slot. This test retains provisional earnings; full authentic scoring\nis a separate gate. Interrupted/failed runs retain evidence without credit.\nA preparation or startup rehearsal publishes no campaign progress.\n'
    write_once(root/'instructions.txt',instructions.encode())
    return binding


def finalize(root,library):
    from djtt_native_pending_hub_player import POLICY
    from djtt_native_pending_hub_player_audit import audit
    from campaign_native_pending import verify_source
    root=private_output(Path(root));b=json.loads((root/BINDING).read_text())
    require(b['schema']==SCHEMA and b['library']==str(library.root) and b['human']is True
        and type(b['assisted'])is bool and b['prepared_only']is False and b['startup_check']is False
        and b['native_policy']==POLICY,'natural pending first-hub publication context differs')
    require(digest((root/'pending-native-session-binding.json').read_bytes())==b['base_binding_sha256']
        and digest((root/'pending-source.json').read_bytes())==b['source_sha256']
        and digest((root/'native-arguments.json').read_bytes())==b['arguments_sha256'],
        'natural pending first-hub source/arguments changed')
    _,_,_,origin=verify_source(root/'pending-source.json');canonical=origin['canonical_source']
    require(canonical==dict(library=str((root/'source-library').resolve()),slot=b['slot'],commit=b['parent'],
        checkpoint_sha256=b['checkpoint_sha256'],fighter=b['fighter']),
        'natural pending first-hub publication belongs to another saved parent')
    native=root/'native';source=json.loads((native/'source.json').read_text())
    require(source['pending_source']==str((root/'pending-source.json').resolve()),'natural pending resumed another immutable source')
    accepted=audit(native)
    require(accepted['schema']==POLICY and accepted['natural_physical_input']is True and accepted['assisted']==b['assisted']
        and accepted['simulated_native_wins']==0 and accepted['native_save_quit'] and accepted['native_saves_restored']
        and accepted['source_results']in(1,2) and accepted['actual_wins']+accepted['actual_losses']==accepted['source_results'],
        'natural pending first-hub lacks its natural physical/source/save frontier')
    payload=(native/'final-hub.json').read_bytes()
    require(digest(payload)==accepted['final_hub_sha256'],'natural pending returned hub differs')
    write_once(native/'acceptance.json',json_bytes(accepted))
    evidence=digest(json_bytes(dict(schema=SCHEMA,binding=digest((root/BINDING).read_bytes()),
        acceptance=digest(json_bytes(accepted)),session=digest((native/'session.json').read_bytes()))))
    operation=digest(json_bytes(dict(schema=SCHEMA,parent=b['parent'],checkpoint_sha256=digest(payload),evidence=evidence)))
    saved=library.commit('djtt',b['slot'],payload,b['fighter'],operation=operation,evidence=evidence,expected=b['parent'])
    receipt=dict(schema=SCHEMA,library=str(library.root),slot=b['slot'],parent=b['parent'],commit=saved['commit'],
        revision=saved['record']['revision'],checkpoint_sha256=digest(payload),operation=operation,evidence=evidence,
        actual_fights=accepted['source_results'],actual_wins=accepted['actual_wins'],actual_losses=accepted['actual_losses'],
        carried_actual_parent_wins=1,cash=accepted['source_cash'][-1],dp=accepted['source_dp'][-1],
        performance_policy='existing-provisional',native_launches=1,native_save_quit=True,native_saves_restored=True,
        original_story_implementation_changed=False,process_reload_seam=False,automatic_application_publication=True,
        human=True,assisted=b['assisted'],in_fight_autosave=False)
    write_once(root/'pending-hub-native-save-receipt.json',json_bytes(receipt));return receipt


def run(args,root,library):
    from djtt_native_pending_hub_player import run as player_run,STARTUP
    binding=prepare(args,root,library)
    if binding['prepared_only']:
        return dict(schema=SCHEMA,prepared=True,native_launches=0,new_results=0,new_credits=0,campaign_published=False,
            instructions=str(root/'instructions.txt'))
    opts=SimpleNamespace(pending=root/'pending-source.json',work=root/'native',run=True,assist=binding['assisted'],startup_check=binding['startup_check'])
    accepted=player_run(opts)
    if binding['startup_check']:
        current=library.load('djtt',binding['slot'])
        require(current['commit']==binding['parent'] and digest(current['checkpoint'])==binding['checkpoint_sha256']
            and accepted['schema']==STARTUP and accepted['new_results']==accepted['new_wins']==accepted['new_credits']==0,
            'natural pending startup changed source progress or crossed an outcome')
        return dict(schema=SCHEMA,startup_check=True,campaign_published=False,native_launches=1,new_results=0,new_credits=0,
            physical_player_input_ready=True,native_saves_restored=True)
    return finalize(root,library)
