"""Bounded live application win -> automatically persisted required fight.

Uses the qualified physical-input Manny/Jervis bridge. After the intentional
second-start stop and full native save restoration, independent replay commits
the verified pending state directly to the selected campaign slot. This is not
an in-fight autosave or permission to publish an unclosed/crashed native run.
"""
import json
from pathlib import Path
from types import SimpleNamespace
from campaign_slots import CampaignSlots
from djtt_animation import private_output
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_native_automatic import require

SCHEMA='djtt-native-live-winning-save-1'


def requested(args):
    enabled=getattr(args,'native_winning_save',False)
    prepare_only=getattr(args,'prepare_native_winning_save',False)
    startup=getattr(args,'native_winning_startup_check',False)
    require(all(type(x)is bool for x in(enabled,prepare_only,startup)),'live winning-save options must be explicit booleans')
    require(enabled or not(prepare_only or startup),'winning preparation/startup check requires --native-winning-save')
    if not enabled:return False
    require(getattr(args,'continuous_native_session',False)and getattr(args,'human_playtest',False)
        and getattr(args,'assist',False)and not getattr(args,'passive_chain',False)
        and getattr(args,'native_session_qa_fights',None)is None and getattr(args,'resume_slot',None)is not None,
        'live winning save currently requires continuous assisted human entry and an existing hub slot')
    require(not getattr(args,'native_required_events',False)and not getattr(args,'qa_route',None)
        and not getattr(args,'recover_step',None)and not getattr(args,'recover_native_win',None),
        'live winning save cannot combine passive required-event QA, menu routes or recovery')
    require(not(prepare_only and startup),'select preparation or startup rehearsal, not both')
    return True


def prepare(args,root,library):
    from campaign_native_session import prepare as prepare_hub
    from djtt_native_live_transition import prepare as preflight
    require(requested(args),'live winning application policy is absent')
    base=prepare_hub(args,root,library)
    opts=SimpleNamespace(source=root/'native-source.json',arguments=root/'native-arguments.json',work=root/'preflight')
    planned=preflight(opts)
    require(planned['fighter']==base['fighter']and planned['source_commit']==base['parent']
        and planned['source_checkpoint_sha256']==base['checkpoint_sha256']and planned['source_unchanged']
        and planned['sequence']==1178,'live winning preflight differs from selected application slot')
    binding=dict(schema=SCHEMA,library=str(library.root),slot=base['slot'],parent=base['parent'],fighter=base['fighter'],
        checkpoint_sha256=base['checkpoint_sha256'],base_binding_sha256=digest((root/'native-session-binding.json').read_bytes()),
        preflight_sha256=digest((root/'preflight/preflight.json').read_bytes()),
        prepared_only=args.prepare_native_winning_save,startup_check=args.native_winning_startup_check,
        native_policy='djtt-native-live-map-automatic-startup-1')
    write_once(root/'winning-native-session-binding.json',json_bytes(binding))
    text=f'''One assisted Manny win; no second fight needed.

1. Let setup reach the native Map and select Dragon House.
2. Confirm the {planned['prelude_pages']} Manny setup story pages with A/Enter.
3. Click the game window and beat Manny. Player-only infinite health and full
   Blazin are labelled test assistance. Ring-outs can still cause a loss.
4. Confirm the results and the following story pages with A/Enter.
5. When Jervis starts, put the controller down. The bounded test intentionally
   closes after four seconds. It then verifies and saves the pending Jervis
   continuation automatically; do not launch another copy during verification.
6. Report any crash, stall, wrong character or unexpected menu. A loss or a
   failed closeout retains evidence but cannot publish this winning save.

The app uses an independent DJTT slot and restores native DJFFNY save files.
No manual recovery/import command or second win is needed for this test.
This gate qualifies saving after a clean bounded exit; mid-fight autosave,
crash-boundary recovery and arbitrary winning campaign continuation are later gates.
'''
    write_once(root/'instructions.txt',text.encode())
    # The generic probe's own instructions describe its non-publishing CLI.
    # This app owns publication; point the planning copy at its actual route.
    (root/'preflight/instructions.txt').write_text('Application instructions: '+str(root/'instructions.txt')+'\n')
    return binding


def finalize(root,library):
    from campaign_native_session import SCHEMA as HUB_SCHEMA
    from campaign_pending_win import reconstruct
    root=private_output(Path(root));b=json.loads((root/'winning-native-session-binding.json').read_text())
    require(b['schema']==SCHEMA and b['library']==str(library.root)and b['prepared_only']is False
        and b['startup_check']is False and b['native_policy']=='djtt-native-live-map-automatic-startup-1',
        'live winning save is not a completed application winning context')
    require(digest((root/'native-session-binding.json').read_bytes())==b['base_binding_sha256']
        and digest((root/'preflight/preflight.json').read_bytes())==b['preflight_sha256'],
        'live winning application binding/preflight changed')
    base=json.loads((root/'native-session-binding.json').read_text());source=json.loads((root/'native-source.json').read_text())
    require(base['schema']==HUB_SCHEMA and base['human']is True and base['assisted']is True and base['qa_fights']is None
        and all(base[k]==b[k]for k in('library','slot','parent','fighter','checkpoint_sha256')),
        'live winning application character/ownership differs')
    require(digest((root/'native-source.json').read_bytes())==base['source_sha256']
        and digest((root/'native-arguments.json').read_bytes())==base['arguments_sha256'],
        'live winning source/arguments changed')
    snapshot=CampaignSlots(root/'source-library');before=snapshot.load('djtt',b['slot'])
    require(source['library']==str(snapshot.root)and source['slot']==b['slot']and source['commit']==b['parent']
        and before['commit']==b['parent']and before['record']['fighter']==b['fighter']
        and digest(before['checkpoint'])==b['checkpoint_sha256'],'live winning immutable replay source differs')
    native=root/'native';pending,observed,slot,accepted=reconstruct(native)
    require(observed==before and slot==dict(library=str(snapshot.root),slot=b['slot'],commit=b['parent'],
        checkpoint_sha256=b['checkpoint_sha256'],fighter=b['fighter'])and pending.fighter==b['fighter']
        and json.loads((native/'probe-options.json').read_text())['arguments']==str(root/'native-arguments.json'),
        'live winning physical session belongs to another application source')
    require(pending.loading_base==before['checkpoint']and pending.origin['source_parent_commit']==b['parent']
        and pending.origin['source_parent_checkpoint_sha256']==b['checkpoint_sha256']
        and pending.origin['win_acceptance_sha256']==digest(json_bytes(accepted)),
        'live winning pending payload ancestry/physical acceptance differs')
    declaration=json.loads((native/'hub-session.json').read_text())
    require(declaration['policy']==b['native_policy']and all(declaration.get(k)==base.get(k)==source.get(k)
        for k in('native_map_projection','native_profile_policy','native_direct_map')),
        'live winning native controller policies differ')
    payload=pending.encode();evidence=digest(json_bytes(dict(schema=SCHEMA,
        binding=digest((root/'winning-native-session-binding.json').read_bytes()),
        acceptance=digest(json_bytes(accepted)),session=digest((native/'session.json').read_bytes()))))
    operation=digest(json_bytes(dict(schema=SCHEMA,parent=b['parent'],checkpoint_sha256=digest(payload),evidence=evidence)))
    saved=library.commit('djtt',b['slot'],payload,b['fighter'],operation=operation,evidence=evidence,expected=b['parent'])
    receipt=dict(schema=SCHEMA,library=str(library.root),slot=b['slot'],parent=b['parent'],commit=saved['commit'],
        revision=saved['record']['revision'],checkpoint_sha256=digest(payload),operation=operation,evidence=evidence,
        actual_wins=1,pending_event=70,cash=pending.origin['cash'],dp=pending.origin['dp'],native_launches=1,
        native_saves_restored=True,native_save_quit=False,bounded_startup_stop=True,automatic_application_publication=True,
        manual_recovery_command_required=False,in_fight_autosave=False,
        scope='Actual live Manny win automatically saved after verified Jervis startup and clean restored native exit. No second result or repeated parent credit.')
    write_once(root/'winning-native-save-receipt.json',json_bytes(receipt));return receipt


def run(args,root,library):
    from djtt_native_live_transition import run as live_run
    binding=prepare(args,root,library)
    if binding['prepared_only']:
        return dict(schema=SCHEMA,prepared=True,native_launches=0,new_results=0,new_credits=0,
            campaign_published=False,instructions=str(root/'instructions.txt'))
    opts=SimpleNamespace(source=root/'native-source.json',arguments=root/'native-arguments.json',work=root/'native',
        run=True,commit_copy=False,record_returns=False if binding['startup_check']else not args.no_record,
        initial_check=binding['startup_check'],allow_parallel=False)
    accepted=live_run(opts)
    if binding['startup_check']:
        before=CampaignSlots(root/'source-library').load('djtt',binding['slot'])
        require(library.load('djtt',binding['slot'])==before and accepted['actual_results']==accepted['actual_wins']==0,
            'live winning startup rehearsal changed progress or crossed a result')
        return dict(schema=SCHEMA,startup_check=True,campaign_published=False,native_launches=1,
            actual_results=0,actual_wins=0,native_saves_restored=True,fresh_live_win_verified=False)
    return finalize(root,library)
