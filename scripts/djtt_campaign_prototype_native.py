#!/usr/bin/env python3
"""Human-playtest campaign prototype with dynamic original offered events.

Default operation prepares files only. A live session requires an explicit
human-playtest, passive-chain or initialization-only mode. No scripted combat/winning input
is supplied. Campaign publication follows save restoration and exact replay.
"""
import argparse
from dataclasses import replace
from decimal import Decimal
import json
import os
from pathlib import Path
import shutil

from djtt_animation import private_output
from djtt_campaign_flow import POLICY, campaign_start
from djtt_campaign_native import next_route, screenshot_route
from djtt_campaign_plan import plan_bytes, read_initial
from djtt_campaign_prototype_services import PrototypeServices,prototype_result
from djtt_story import event_dialogue, information_message
from djtt_story_campaign import digest, json_bytes, write_once
from djtt_story_campaign_continuous import GuardedPoll, RuntimeFaultGate, RecordingSpaceGate, publish
from djtt_story_campaign_native import validate_sources, native_processes
from djtt_story_checkpoint import encode
from djtt_story_rewards import read
import djtt_campaign_limb as limb
import djtt_campaign_presentation as presentation
import djtt_campaign_stages as compound_stages
import djtt_campaign_mixed as mixed_stages
import djtt_campaign_frontend as frontend
import djtt_campaign_either_scene as either_scene_policy
import djtt_campaign_ordinary as ordinary_policy
import djtt_campaign_scene_only as phase_policy
import djtt_campaign_expanded as expanded_policy
import djtt_campaign_recruitment as recruitment_policy
import djtt_campaign_actor as actor_policy

ASSISTANCE = 'player-only-health-and-blazin-1'


def plan_packet(services,plan,receipt='0'*64):
    """Explicit provider producer; old services keep their exact old packet."""
    producer=getattr(services,'native_plan_packet',None)
    return producer(plan,receipt)if producer is not None else plan_bytes(plan,receipt)


def full_requested(args):
    value=getattr(args,'full_campaign',False)
    if type(value)is not bool:raise ValueError('full campaign option must be boolean')
    return value


def services_for(args):
    if full_requested(args):
        if getattr(args,'native_tournament_retry',False) and getattr(args,'native_tournament_final_round',False):
            from djtt_native_final_round_services import FinalRoundTournamentServices
            return FinalRoundTournamentServices(args)
        if getattr(args,'native_tournament_retry',False):
            from djtt_native_tournament_services import TournamentServices,SecondRoundTournamentServices
            return (SecondRoundTournamentServices if getattr(args,'native_tournament_second_round',False) else TournamentServices)(args)
        if getattr(args,'return_to_hub',False):
            from djtt_campaign_hub_services import HubBoundaryServices
            return HubBoundaryServices(args)
        from djtt_campaign_full import FullCampaignServices
        return FullCampaignServices(args)
    return PrototypeServices(args)


def action_key(action):
    transaction=action.get('transaction_id')
    return (action['after_match'],transaction)if transaction else(action['after_match'],action.get('scene_only',False),action.get('crew_selection',False),action.get('actor_selection',False))


def assisted_start(initial, enabled=False,*,mapped_limbs=False,automatic_story=False,temporary_arena=None,compound_story=False,mixed_story=False,either_scene=False,loss_scene=False,ordinary_fights=False,scene_only_events=False,expanded_story=False,crew_recruitment=False,crew_actors=False,full_campaign=False):
    cp=limb.start(prototype_start(initial,full_campaign=full_campaign),mapped_limbs)
    cp=presentation.start(cp,automatic_story,temporary_arena=temporary_arena)
    cp=compound_stages.start(cp,compound_story)
    cp=mixed_stages.start(cp,mixed_story)
    cp=either_scene_policy.start(cp,either_scene)
    cp=either_scene_policy.start_loss(cp,loss_scene)
    cp=ordinary_policy.start(cp,ordinary_fights)
    if scene_only_events and not (mixed_story and automatic_story):raise ValueError('scene-only events require mixed and automatic story')
    cp=phase_policy.start(cp,scene_only_events)
    if expanded_story and not (mapped_limbs and automatic_story and compound_story and mixed_story and scene_only_events):raise ValueError("expanded story requires mapped, automatic, compound, mixed and scene-only policies")
    cp=expanded_policy.start(cp,expanded_story)
    cp=recruitment_policy.start(cp,crew_recruitment)
    cp=actor_policy.start(cp,crew_actors)
    if not enabled:return cp
    if read(cp.profile,0x8c,'f')!=read(cp.profile,0x90,'f'):
        raise ValueError('health assistance currently requires a full-health starting checkpoint')
    return replace(cp,sources={**cp.sources,'prototype_playtest_assistance':digest(ASSISTANCE.encode('ascii'))})


def assistance_environment(enabled):
    return (dict(RECOMP_CHEAT_INFINITE_HEALTH='player 1',RECOMP_CHEAT_MAX_BLAZIN='player 1')
            if enabled else {})


def audit_assistance(configuration, saved):
    enabled=configuration.get('assisted',False)
    if type(enabled) is not bool or saved.get('assisted',False)!=enabled:
        raise ValueError('playtest assistance label differs')
    actual=saved.get('identity',{}).get('environment',{})
    if enabled:
        if (configuration.get('assistance')!=ASSISTANCE or saved.get('assistance')!=ASSISTANCE
                or any(actual.get(k)!=v for k,v in assistance_environment(True).items())):
            raise ValueError('assisted playtest environment or provenance differs')
    elif any(actual.get(k) not in (None,'off','0') for k in assistance_environment(True)):
        raise ValueError('unassisted session contains playtest assistance')
    return enabled


def prototype_start(initial,*,full_campaign=False):
    """Start an opening fork or a previously prepared, unconsumed prototype event.

    --resume audits a closed process. Continuing a prepared checkpoint instead
    starts a new process/serial without applying the preceding result again.
    """
    initial.validate()
    if type(full_campaign)is not bool:
        raise ValueError('full campaign start option must be boolean')
    area=initial.profile[0xd]
    if initial.phase!='awaiting_result' or area not in(range(5)if full_campaign else(0,)):
        raise ValueError('prototype start requires an unconsumed supported-area checkpoint')
    if area:
        from djtt_campaign_full import enabled
        if not enabled(initial):raise ValueError('later-area entry requires the bound full campaign policy')
    return campaign_start(initial)


def compact_menu_script(script):
    """Use existing periodic pad entries without changing menu pulse intervals.

    The native seconds parser has a 4095-byte/256-token limit. Expanding every
    repeated A press exceeds it after three events; periodic entries retain
    the same anchors, start/end times and holds for the longer prototype.
    """
    tokens, output, index = script.split(','), [], 0
    def pulse(token):
        fields = token.split(':')
        if token.startswith('@') or len(fields) != 3:
            return None
        return fields[0], Decimal(fields[1]), Decimal(fields[2])
    while index < len(tokens):
        first = pulse(tokens[index])
        end = index+1
        if first is not None and end < len(tokens):
            second = pulse(tokens[end])
            hold = first[2]-first[1]
            if second is not None and second[0] == first[0] and second[2]-second[1] == hold:
                period = second[1]-first[1]
                if period > hold > 0:
                    end += 1
                    while end < len(tokens):
                        row = pulse(tokens[end])
                        if row != (first[0], first[1]+period*(end-index), first[2]+period*(end-index)):
                            break
                        end += 1
                    if end-index >= 3:
                        last = pulse(tokens[end-1])
                        output.append(f'{first[0]}:{first[1]}:{last[2]}:{period}:{hold}')
                        index = end
                        continue
        output.append(tokens[index]);index += 1
    value = ','.join(output)
    if len(value.encode('ascii')) >= 4096 or len(output) > 256:
        raise ValueError('menu schedule exceeds native script bounds')
    return value


def after_scene(services,done,receipt,serial,limit,phase=False):
    if getattr(services,'full_campaign',False):
        following,selection=services.following(done,receipt,min(serial,100))
        if limit and 'frontend_action'not in selection and not selection.get('campaign_complete'):
            return None,dict(frontier='event limit after mandatory frontend action')
        return following,selection
    if receipt.get('awaiting_crew_selection'):return services.following(done,receipt,serial)
    if limit and not phase:return None,dict(frontier='event limit after mandatory frontend action')
    following,selection=services.following(done,receipt,serial)
    if limit and not selection.get('scene_only',False):
        return None,dict(frontier='event limit after mandatory frontend action')
    return following,selection


def event_record(number, cp, done, receipt, raw, initialization):
    value=dict(number=number, sequence=cp.sequence, capture_sha256=digest(raw),
        initialization=initialization, cash=read(done.profile,0x18),
        dp=read(done.profile,0x1c), won=receipt['won'])
    if 'compound' in receipt.get('native_plan',{}):value['stage']=receipt['stage']
    return value


def recording_environment(args):
    """Keep evidence journals independent from optional rolling audio/video."""
    enabled=bool(args.human_playtest and not getattr(args,'no_record',False))
    return dict(RECOMP_RECORD='1'if enabled else'0',RECOMP_RECORD_FPS='20',
        RECOMP_RECORD_SECONDS='30',RECOMP_DJTT_STORY_RECORD_WIN='1'if enabled else'0')


def native_input_environment(human, *, menu_guard=False):
    if human:
        # Retain the successful owner's keyboard/physical-controller path.
        env=dict(RECOMP_INPUT_HOST='1',RECOMP_INPUT_IGNORE_FOCUS='0',RECOMP_PAD_HOST='1',
            RECOMP_KEYBOARD_PLAYER='merge',RECOMP_USB_PADS='1')
        # Guarded menus accept raw scripted report pulses even when host input
        # is captured by the noninteractive setup card. Combat remains live.
        if not menu_guard:env['RECOMP_PAD_SCRIPT_KEYS']='1'
        return env
    return dict(RECOMP_INPUT_HOST='1',RECOMP_INPUT_IGNORE_FOCUS='1',RECOMP_PAD_HOST='1',
        RECOMP_INPUT_NO_PADS='1',RECOMP_INPUT_VIRTUAL_PADS='1',RECOMP_PAD_SCRIPT_VIRTUAL='1')


def audit_session(root, args, *, candidate=None, _allow_pending=False, checkpoint_out=None, _recover_blocked=False):
    """Read-only replay of published actual results; never launch or credit anew."""
    initial, _ = validate_sources(args,opening_only=False)
    if getattr(args,'return_to_hub',False):
        from djtt_hub_venue_policy import require_saved_policy
        require_saved_policy(initial,getattr(args,'retail_hub_offers',False))
    saved = json.loads((root/'session.json').read_text())
    configuration=json.loads((root/'configuration.json').read_text())
    if configuration.get('hub_cycle_policy')is not None or saved.get('schema')in('djtt-two-hub-cycle-native-route-1','djtt-three-hub-cycle-native-route-1'):
        raise ValueError('hub-cycle sessions require the explicit hub-visit auditor; linear publication is refused')
    if _recover_blocked:
        from djtt_campaign_prefix import recovery_report
        saved=recovery_report(root,saved,configuration)
    full=configuration.get('full_campaign',False)
    if full!=full_requested(args):raise ValueError('full campaign session option differs')
    if full:
        from djtt_campaign_full import POLICY_HASH as FULL_POLICY
        if configuration.get('full_campaign_policy')!=FULL_POLICY or saved.get('identity',{}).get('environment',{}).get('RECOMP_DJTT_FULL_CAMPAIGN')!='1':raise ValueError('full campaign policy/environment differs')
    prefights=configuration.get('full_prefights',False)
    if prefights!=getattr(args,'full_prefights',False):raise ValueError('pre-fight session option differs')
    if prefights:
        from djtt_full_prefight import POLICY_HASH as PREFIGHT_POLICY
        if not full or configuration.get('prefight_policy')!=PREFIGHT_POLICY or saved['identity']['environment'].get('RECOMP_DJTT_FULL_PREFIGHTS')!='1':raise ValueError('pre-fight session binding differs')
    native_entry=configuration.get('native_frontend');native_entry_proof=None
    live_menus=configuration.get('full_live_menus',False)
    if live_menus!=getattr(args,'full_live_menus',False):raise ValueError('campaign menu option differs')
    if live_menus:
        from djtt_campaign_menus import POLICY as MENU_POLICY,LEGACY_POLICY
        from djtt_native_frontend_audit import POLICY as NATIVE_MENU_POLICY,RETURN_POLICY as NATIVE_RETURN_POLICY
        if (native_entry is not None)!=(configuration.get('menu_policy')in(NATIVE_MENU_POLICY,NATIVE_RETURN_POLICY)):raise ValueError('native frontend menu policy differs')
        if not full or configuration.get('menu_policy')not in(MENU_POLICY,LEGACY_POLICY,NATIVE_MENU_POLICY,NATIVE_RETURN_POLICY) or saved['identity']['environment'].get('RECOMP_DJTT_FULL_LIVE_MENUS')!='1':raise ValueError('campaign menu binding differs')
        if configuration['menu_policy']==MENU_POLICY and saved['identity']['environment'].get('RECOMP_PAD_SCRIPT_FORMAT')!='milliseconds':raise ValueError('dynamic menus require millisecond live input')
    index=configuration.get('native_profile_index',2)
    if type(index)is not int or not 0<=index<=3 or index!=getattr(args,'native_profile_index',2):raise ValueError('native character binding index differs')
    if native_entry is not None and (not full or not live_menus):raise ValueError('native frontend requires the typed full campaign provider')
    if native_entry is None and 'native_profile_index'in configuration and saved.get('identity',{}).get('environment',{}).get('RECOMP_FE_INJECT')!=f'setbmcurrentuserindex#*=>MemCard.SetBMCurrentUserIndex(0,{index})':raise ValueError('native character selection environment differs')
    if configuration.get('takeover_ui',False)!=getattr(args,'takeover_ui',False):raise ValueError('campaign presentation option differs')
    if (saved.get('identity',{}).get('environment',{}).get('RECOMP_DJTT_UI_STYLE')=='takeover')!=configuration.get('takeover_ui',False):raise ValueError('campaign presentation environment differs')
    hub=configuration.get('return_to_hub',False)
    if hub!=getattr(args,'return_to_hub',False):raise ValueError('campaign hub boundary option differs')
    retail=configuration.get('retail_hub_offers',False)
    if type(retail)is not bool or retail!=getattr(args,'retail_hub_offers',False)or retail and not hub:raise ValueError('campaign original venue-policy option differs')
    if hub:
        from djtt_hub_venue_policy import require_saved_policy
        require_saved_policy(initial,retail)
        from djtt_campaign_hub_services import boundary_policy
        if not full or configuration.get('hub_boundary_policy')!=boundary_policy(args):raise ValueError('campaign hub boundary policy differs')
    assisted=audit_assistance(configuration,saved)
    mapped=configuration.get('mapped_limbs',False)
    if type(mapped) is not bool or mapped and configuration.get('limb_policy')!=limb.POLICY:
        raise ValueError('mapped-limb session policy differs')
    if mapped and saved.get('identity',{}).get('environment',{}).get('RECOMP_DJTT_CAMPAIGN_LIMBS')!='1':
        raise ValueError('mapped-limb session environment differs')
    automatic=configuration.get('automatic_story',False)
    if (type(automatic) is not bool or automatic and
            (not mapped or configuration.get('presentation_policy') not in {v[0]for v in presentation.ARENAS.values()})):
        raise ValueError('automatic story presentation label differs')
    if (not saved.get('save_ok') or saved.get('runtime_faults') or saved.get('verification_error')
            or saved.get('stop_reason') is None):
        raise ValueError('native prototype session was not fully restored and fault-free')
    journal = candidate if candidate is not None else json.loads((root/'campaign.json').read_text())
    if journal['policy'] != POLICY or journal['parent_checkpoint_sha256'] != digest(encode(initial)):
        raise ValueError('prototype journal input/policy differs')
    if journal.get('full_campaign',False)!=full or full and journal.get('full_campaign_policy')!=configuration.get('full_campaign_policy'):raise ValueError('full campaign journal differs')
    if journal.get('full_prefights',False)!=prefights or prefights and journal.get('prefight_policy')!=configuration.get('prefight_policy'):raise ValueError('pre-fight journal binding differs')
    if journal.get('full_live_menus',False)!=live_menus or live_menus and journal.get('menu_policy')!=configuration.get('menu_policy'):raise ValueError('campaign menu journal binding differs')
    if journal.get('takeover_ui',False)!=configuration.get('takeover_ui',False):raise ValueError('campaign presentation journal differs')
    if journal.get('retail_hub_offers',False)!=retail:raise ValueError('campaign original venue-policy journal differs')
    if journal.get('return_to_hub',False)!=hub or hub and journal.get('hub_boundary_policy')!=configuration.get('hub_boundary_policy'):raise ValueError('campaign hub journal binding differs')
    if journal['events'] != saved['events'] or journal['stop_reason'] != saved['stop_reason']:
        raise ValueError('prototype journal differs from the restored native session')
    if (journal.get('assisted',False)!=assisted
            or assisted and journal.get('assistance')!=ASSISTANCE):
        raise ValueError('campaign journal assistance label differs')
    if (journal.get('automatic_story',False)!=automatic or automatic and
            journal.get('presentation_policy')!=configuration.get('presentation_policy')):
        raise ValueError('campaign journal automatic story label differs')
    compound=configuration.get('compound_story',False)
    if journal.get('compound_story',False)!=compound or compound and (
            journal.get('compound_policy')!=compound_stages.POLICY
            or configuration.get('compound_policy')!=compound_stages.POLICY):
        raise ValueError('campaign journal compound policy differs')
    mixed=configuration.get('mixed_story',False)
    if (type(mixed) is not bool or journal.get('mixed_story',False)!=mixed or mixed and (
            not compound or configuration.get('mixed_policy')!=mixed_stages.POLICY
            or journal.get('mixed_policy')!=mixed_stages.POLICY
            or journal.get('schema')!=('djtt-native-prototype-journal-6'if full else 'djtt-native-prototype-journal-5' if configuration.get('crew_actors',False) else 'djtt-native-prototype-journal-4' if configuration.get('crew_recruitment',False) else 'djtt-native-prototype-journal-3' if configuration.get('scene_only_events',False) else 'djtt-native-prototype-journal-2')
            or saved['identity']['environment'].get('RECOMP_DJTT_MIXED_STORY')!='1'
            or saved['identity']['environment'].get('RECOMP_DJTT_SCENE_ACK_DIR')!=str(root/'scene-acks'))):
        raise ValueError('campaign journal mixed frontend policy differs')
    actions=journal.get('actions',[])
    either=configuration.get('either_scene',False)
    if (type(either) is not bool or journal.get('either_scene',False)!=either or either and (
            not mixed or configuration.get('either_scene_policy')!=either_scene_policy.POLICY
            or journal.get('either_scene_policy')!=either_scene_policy.POLICY
            or saved['identity']['environment'].get('RECOMP_DJTT_EITHER_SCENE')!='1')):
        raise ValueError('campaign journal either-outcome scene policy differs')
    loss=configuration.get('loss_scene',False)
    if (type(loss) is not bool or journal.get('loss_scene',False)!=loss or loss and (
            not either or configuration.get('loss_scene_policy')!=either_scene_policy.LOSS_POLICY
            or journal.get('loss_scene_policy')!=either_scene_policy.LOSS_POLICY
            or saved['identity']['environment'].get('RECOMP_DJTT_LOSS_SCENE')!='1')):
        raise ValueError('campaign journal loss-only scene policy differs')
    phase=configuration.get('scene_only_events',False)
    if (type(phase) is not bool or journal.get('scene_only_events',False)!=phase or phase and (
            not mixed or not automatic or configuration.get('scene_only_policy')!=phase_policy.POLICY
            or journal.get('scene_only_policy')!=phase_policy.POLICY)):
        raise ValueError('campaign scene-only session policy differs')
    if (not isinstance(actions,list) or actions!=saved.get('actions',[]) or actions and not mixed
            or len({action_key(a)for a in actions})!=len(actions)
            or any(type(a.get('scene_only',False)) is not bool or a.get('scene_only',False) and not phase for a in actions)
            or any(type(a['after_match']) is not int or not (0 if prefights else 1)<=a['after_match']<=len(journal['events']) for a in actions)):
        raise ValueError('campaign frontend action order differs')
    expanded=configuration.get('expanded_story',False)
    if (type(expanded) is not bool or journal.get('expanded_story',False)!=expanded or expanded and (
            configuration.get('expanded_policy')!=expanded_policy.POLICY_HASH
            or journal.get('expanded_policy')!=expanded_policy.POLICY_HASH
            or saved['identity']['environment'].get('RECOMP_DJTT_EXPANDED_STORY')!='1')):
        raise ValueError('expanded-story session policy differs')
    crew=configuration.get('crew_recruitment',False)
    if (type(crew) is not bool or journal.get('crew_recruitment',False)!=crew or crew and (
            not expanded or configuration.get('crew_policy')!=recruitment_policy.POLICY_HASH
            or journal.get('crew_policy')!=recruitment_policy.POLICY_HASH)):
        raise ValueError('crew recruitment session policy differs')
    if any(type(a.get('crew_selection',False)) is not bool or a.get('crew_selection',False) and not crew for a in actions):
        raise ValueError('unregistered crew action in journal')
    actors=configuration.get('crew_actors',False)
    if (type(actors)is not bool or journal.get('crew_actors',False)!=actors or actors and (
            not crew or configuration.get('actor_policy')!=actor_policy.POLICY_HASH or journal.get('actor_policy')!=actor_policy.POLICY_HASH
            or saved['identity']['environment'].get('RECOMP_DJTT_CREW_ACTORS')!='1')):
        raise ValueError('crew actor session policy differs')
    if actors:
        from djtt_crew_health import mounted_source
        import harness
        stock=mounted_source(Path(harness.REPO)/'game')
        if configuration.get('crew_runtime_source')!=stock or saved['identity'].get('crew_runtime_source')!=stock:
            raise ValueError('native crew mounted source attestation differs')
    if any(type(a.get('actor_selection',False))is not bool or a.get('actor_selection',False)and not actors for a in actions):
        raise ValueError('unregistered actor action in journal')
    ordinary=configuration.get('ordinary_fights',False)
    if (type(ordinary) is not bool or journal.get('ordinary_fights',False)!=ordinary or ordinary and (
            not mapped or configuration.get('ordinary_policy')!=ordinary_policy.POLICY
            or journal.get('ordinary_policy')!=ordinary_policy.POLICY
            or saved['identity']['environment'].get('RECOMP_DJTT_ORDINARY_EVENTS')!='1')):
        raise ValueError('campaign journal ordinary-event policy differs')
    tutorial_entry=None
    if configuration.get('tutorial_entry_policy')is not None:
        from djtt_full_campaign_entry import audit_entry,POLICY as ENTRY_POLICY
        if not(full and prefights and live_menus)or journal.get('tutorial_entry_policy')!=ENTRY_POLICY:raise ValueError('tutorial entry journal binding differs')
        tutorial_entry=audit_entry(root,args,saved,configuration,initial)
    elif journal.get('tutorial_entry_policy')is not None:raise ValueError('unexpected tutorial entry journal')
    auto=configuration.get('frontend_automation')
    if journal.get('frontend_automation')!=auto or auto and (
            auto!=('confirm-visible-page-empty-crew-cap-3'if actors else 'confirm-visible-page-empty-crew-2') or configuration['mode']not in ('passive-chain','initialization-only')
            or saved['identity']['environment'].get('RECOMP_DJTT_UI_INPUT_DIR')!=str(root/'ui-input')):
        raise ValueError('passive frontend input policy differs')
    if configuration.get('source_results')is not None and not(full and live_menus and configuration.get('takeover_ui',False)):raise ValueError('summary requires the verified dynamic campaign menu path')
    result_records=journal.get('results',[])
    if journal.get('source_results')!=configuration.get('source_results')or result_records!=saved.get('results',[])or configuration.get('source_results')is None and result_records:raise ValueError('summary journal differs')
    if configuration.get('source_results')is not None and (len(result_records)!=len(journal['events'])or journal.get('source_results')!=configuration['source_results']):raise ValueError('summary acknowledgments missing or source differs')
    if auto:
        tokens=[token for a in actions for token in a['accepted']]
        if tutorial_entry:tokens+=tutorial_entry['input_tokens']
        tokens+=[item['token']for item in result_records]
        presses=root/'ui-input';navigation={}
        if configuration.get('source_dialogue_scroll',False):
            from djtt_comic_presentation import scroll_requests
            for record in actions:
                folder=frontend.directory(root,record['after_match'],scene_only=record.get('scene_only',False),crew_selection=record.get('crew_selection',False),actor_selection=record.get('actor_selection',False),transaction_id=record.get('transaction_id'))
                for page in json.loads((folder/'action.json').read_text())['pages']:navigation.update(scroll_requests(page))
        if ({p.name for p in presses.iterdir()}!={token+'.press' for token in tokens}|set(navigation)
                or any((presses/name).read_bytes()!=raw for name,raw in navigation.items())
                or any((presses/(token+'.press')).read_bytes()!=f'DJTI1\n{token}\n'.encode('ascii')for token in tokens)
                or any(a.get('selected_mask',0)!=0 for a in actions if a.get('crew_selection'))
                or any(a.get('selected_row',0)!=0 for a in actions if a.get('actor_selection'))):
            raise ValueError('passive frontend input contains extra requests or crew selection')
    if args is not None:
        args.source_results=configuration.get('source_results')is not None
        args.source_dialogue=configuration.get('source_dialogue')is not None
        args.source_dialogue_scroll=configuration.get('source_dialogue_scroll',False)
    elif configuration.get('source_dialogue')is not None:raise ValueError('source dialogue replay requires source arguments')
    if type(configuration.get('source_dialogue_scroll',False))is not bool or configuration.get('source_dialogue_scroll',False)!=journal.get('source_dialogue_scroll',False):raise ValueError('campaign source scroll policy differs')
    services=services_for(args)
    if native_entry is not None:
        from djtt_native_frontend_audit import replay as replay_native_entry
        native_entry_proof=replay_native_entry(root,configuration,saved,services,initial)
    from djtt_results_presentation import service as results_service
    results=results_service(services)
    if configuration.get('source_results')!=(results.source if results else None):raise ValueError('summary source binding differs')
    binding=configuration.get('media_binding')
    if binding not in (None,frontend.MEDIA_BINDING)or journal.get('media_binding')!=binding:raise ValueError('media byte-binding policy differs')
    services.media_binding=binding==frontend.MEDIA_BINDING
    voices=frontend.voice_service(services)
    if (journal.get('narration_voices')!=configuration.get('narration_voices')or
            configuration.get('narration_voices')!=(voices.source if voices else None)or voices and
            saved['identity']['environment'].get('RECOMP_DJTT_NARRATION_AUDIO')!='1'):
        raise ValueError('campaign narration voice source differs')
    portraits=frontend.portrait_service(services)
    comic=frontend.comic_service(services)
    if configuration.get('source_dialogue')!=(comic.source if comic else None)or journal.get('source_dialogue')!=configuration.get('source_dialogue'):raise ValueError('campaign source paper presentation differs')
    if(journal.get('story_portraits')!=configuration.get('story_portraits')or configuration.get('story_portraits')!=(portraits.source if portraits else None)):
        raise ValueError('campaign story portrait source differs')
    consumed_actions=set();action_order=[];pending_proof=None
    from djtt_campaign_frontend import picture_service
    pictures=picture_service(services)
    if (journal.get('narration_pictures')!=configuration.get('narration_pictures') or
            configuration.get('narration_pictures')!=(pictures.source if pictures else None)):
        raise ValueError('campaign narration source/presentation differs')
    scenes=frontend.scene_service(services)
    if (journal.get('narration_scenes')!=configuration.get('narration_scenes') or
            configuration.get('narration_scenes')!=(scenes.source if scenes else None)):
        raise ValueError('campaign narration animation source differs')
    cp, seen = assisted_start(initial,assisted,mapped_limbs=mapped,automatic_story=automatic,
        temporary_arena=configuration.get('temporary_arena'),compound_story=compound,mixed_story=mixed,either_scene=either,loss_scene=loss,ordinary_fights=ordinary,scene_only_events=phase,expanded_story=expanded,crew_recruitment=crew,crew_actors=actors,full_campaign=full_requested(args)), set()
    if expanded_policy.registered(cp):cp,_=expanded_policy.prepare(cp,services.match)
    if mixed and cp.sequence==11 and not(full_requested(args)and f'full_resolved_{cp.sequence}'in cp.sources):cp,_=mixed_stages.prepare(cp,services.match)
    if either and cp.sequence==16 and not(full_requested(args)and f'full_resolved_{cp.sequence}'in cp.sources):cp,_=either_scene_policy.bind(cp,services.match)
    if loss and cp.sequence==26 and not(full_requested(args)and f'full_resolved_{cp.sequence}'in cp.sources):cp,_=either_scene_policy.bind(cp,services.match)
    if full_requested(args):cp=services.prepare_initial(cp)
    if automatic and presentation.policy(cp)!=configuration['presentation_policy']:
        raise ValueError('checkpoint presentation policy differs from session')
    gate=None
    if prefights:
        cp,prefix=services.initial_frontend(cp)
        if prefix is not None:
            if encode(cp)!=(root/'initial-prefix-before.json').read_bytes()or json_bytes(prefix)!=(root/'initial-prefix-parent.json').read_bytes():raise ValueError('initial pre-fight context differs')
            candidates=[a for a in actions if a['after_match']==0]
            if len(candidates)!=1:raise ValueError('initial pre-fight acknowledgement is missing or duplicated')
            action=candidates[0];cp,receipt=frontend.replay(root,cp,prefix,services,saved['log'],action)
            consumed_actions.add(action_key(action));action_order.append(action['action'])
            following,selection=services.following(cp,receipt,1)
            if following!=cp or json_bytes(selection)!=(frontend.directory(root,0,transaction_id=action.get('transaction_id'))/'following.json').read_bytes():raise ValueError('initial pre-fight release differs')
    for number, event in enumerate(journal['events'], 1):
        stem = f'{number:04d}'
        if encode(cp) != (root/f'provisional/{stem}-before.json').read_bytes():
            raise ValueError('prototype native chain parent differs')
        plan = services.plan(cp, number)
        physical=(root/f'session/plan-{stem}.txt').read_bytes()
        expected_packet=plan_packet(services,plan,gate)if gate is not None else plan_packet(services,plan)
        if physical!=expected_packet:
            raise ValueError('first physical native match gate differs'if number==1 else 'physical native match gate differs')
        initial_raw = (root/f'session/match-{stem}-initial.bin').read_bytes()
        initialization = read_initial(initial_raw, plan)
        if initialization != event['initialization']:
            raise ValueError('native initialization identity differs')
        raw = (root/f'session/match-{stem}-result.bin').read_bytes()
        summary = (root/f'session/match-{stem}-summary.bin').read_bytes()
        done, receipt = services.complete(cp, raw, summary, plan)
        if (event != event_record(number, cp, done, receipt, raw, initialization)
                or digest(raw) in seen or encode(done) != (root/f'provisional/{stem}-complete.json').read_bytes()
                or json_bytes(receipt) != (root/f'provisional/{stem}-receipt.json').read_bytes()):
            raise ValueError('native prototype result/receipt replay differs')
        if results is not None:
            from djtt_results_presentation import replay as replay_result
            replay_result(root,cp,done,receipt,results,number,raw,saved['log'],result_records[number-1])
        seen.add(digest(raw))
        try:
            services.complete(done, raw, summary, plan)
        except ValueError:
            pass
        else:
            raise AssertionError('duplicate native prototype result accepted')
        following_path = root/f'provisional/{number+1:04d}-before.json'
        selection_path = root/f'provisional/{stem}-selection.json'
        if selection_path.exists():
            following, selection = services.following(done, receipt, number+1)
            if json_bytes(selection) != selection_path.read_bytes():
                raise ValueError('native next-event selection differs')
            first_action=True;had_action=False
            while 'frontend_action' in selection:
                had_action=True
                is_phase=selection.get('scene_only',False)
                is_crew=selection.get('crew_selection',False)
                is_pre=selection.get('pre_fight',False)
                is_actor=selection['frontend_action'].get('actor_selection',False)
                action_cp,action_parent=(following,selection['preparation']) if is_phase or is_pre else (done,receipt)
                expected_id=selection['frontend_action'].get('transaction_id')
                action=next((a for a in actions if a['after_match']==number and (a.get('transaction_id')==expected_id if expected_id else a.get('transaction_id')is None and a.get('scene_only',False)==is_phase and a.get('crew_selection',False)==is_crew and a.get('actor_selection',False)==is_actor)),None)
                if action is None:
                    pending=saved.get('pending_action')
                    if (not _allow_pending or is_phase or number!=len(journal['events']) or pending is None
                            or pending['after_match']!=number or saved.get('campaign_committed')):
                        raise ValueError('mandatory scene remains unconfirmed; fight receipts are provisional')
                    pending_proof=frontend.replay_pending(root,action_cp,action_parent,services,saved['log'],pending,parent_capture=raw)
                    following=None
                    break
                if action_key(action)in consumed_actions:raise ValueError('frontend action cannot be consumed twice')
                action_order.append(action['action'])
                scene_done,scene_receipt=frontend.replay(root,action_cp,action_parent,services,saved['log'],action,
                    parent_capture=raw if first_action else None)
                first_action=False;consumed_actions.add(action_key(action))
                following,selection=after_scene(services,scene_done,scene_receipt,number+1,
                    number>=configuration['max_events'],phase)
                if json_bytes(selection)!=(frontend.directory(root,number,scene_only=is_phase,crew_selection=is_crew,actor_selection=is_actor,transaction_id=action.get('transaction_id'))/'following.json').read_bytes():
                    raise ValueError('post-scene event selection differs')
                if following is not None and 'frontend_action' not in selection and (root/f'session/plan-{number+1:04d}.txt').read_bytes()!=plan_packet(services,services.plan(following,number+1),digest(json_bytes(scene_receipt))):
                    raise ValueError('post-scene physical match gate differs')
                done,receipt=scene_done,scene_receipt
            if following is not None and (not following_path.exists() or encode(following) != following_path.read_bytes()):
                raise ValueError('native next-event preparation differs')
            if following is None and following_path.exists():
                raise ValueError('native chain prepared an event past its frontier')
            if following is not None:gate=digest(json_bytes(receipt))if had_action else digest(raw)
            cp = following if following is not None else done
        else:
            if following_path.exists() or number != len(journal['events']):
                raise ValueError('native chain is missing its next-event selection')
            cp = done
    if (action_order!=[a['action']for a in actions]
            or consumed_actions!={action_key(a)for a in actions}):
        raise ValueError('orphaned campaign frontend action')
    stop_start=configuration.get('stop_after_start')
    if stop_start is not None and (type(stop_start)is not int or not 2<=stop_start<=configuration['max_events']
            or saved['stop_reason']!='next-fight-initialized' or len(journal['events'])+1!=stop_start):
        raise ValueError('configured initialization stop boundary differs')
    if saved['stop_reason'] in ('next-fight-initialized','initialization-verified','blocked-result-uncredited'):
        number = len(journal['events'])+1
        next_plan=services.plan(cp,number)
        if (root/f'session/plan-{number:04d}.txt').read_bytes()!=(plan_packet(services,next_plan,gate)if gate is not None else plan_packet(services,next_plan)):raise ValueError('next physical native match gate differs')
        expected = read_initial((root/f'session/match-{number:04d}-initial.bin').read_bytes(), next_plan)
        if saved['initializations'].get(str(number), saved['initializations'].get(number)) != expected:
            raise ValueError('next-fight initialization differs from the restored session')
    if full and cp.phase=='awaiting_result'and pending_proof is None:
        number=len(journal['events'])+1;packet=root/f'session/plan-{number:04d}.txt'
        if packet.exists():
            plan=services.plan(cp,number)
            expected=plan_packet(services,plan,gate)if gate is not None else plan_packet(services,plan)
            if packet.read_bytes()!=expected:raise ValueError('unconsumed campaign boundary packet differs')
    audit=dict(events=len(seen), original_replay_identical=True, duplicates_refused=True,
                new_credits=0, native_launches=0)
    if full:
        audit.update(boundary_checkpoint_sha256=digest(encode(cp)),boundary_phase=cp.phase,boundary_sequence=cp.sequence)
    if native_entry_proof is not None:audit['native_frontend']=native_entry_proof
    if checkpoint_out is not None:checkpoint_out.append(cp)
    if tutorial_entry:audit['tutorial_entry']=tutorial_entry
    if mixed:audit['frontend_actions']=len(actions)
    if results is not None:audit['match_summaries']=len(result_records)
    if _allow_pending:
        if pending_proof is None:raise ValueError('session has no unconfirmed frontend action')
        audit['pending_frontend']=pending_proof
    return audit


def session_candidate(root,*,allow_pending=False,initialization=False,recover_blocked=False):
    """Construct the unchanged journal, without publishing it."""
    configuration=json.loads((root/'configuration.json').read_text())
    if configuration['mode'] not in ('human-playtest','passive-chain') and not(initialization and configuration['mode']=='initialization-only'):
        raise ValueError('only a restored actual fight session can publish a campaign')
    report=json.loads((root/'session.json').read_text())
    if recover_blocked:
        from djtt_campaign_prefix import recovery_report
        report=recovery_report(root,report,configuration)
    journal=dict(schema='djtt-native-prototype-journal-1',policy=POLICY,
        parent_checkpoint_sha256=configuration['parent_checkpoint_sha256'],events=report['events'],
        stop_reason=report['stop_reason'],accuracy='provisional earnings')
    if configuration.get('assisted',False):
        journal.update(assisted=True,assistance=configuration['assistance'])
    if configuration.get('automatic_story',False):
        journal.update(automatic_story=True,presentation_policy=configuration['presentation_policy'])
    if configuration.get('compound_story',False):
        journal.update(compound_story=True,compound_policy=compound_stages.POLICY)
    if configuration.get('mixed_story',False):
        journal.update(schema='djtt-native-prototype-journal-2',mixed_story=True,
            mixed_policy=mixed_stages.POLICY,actions=report['actions'])
        if report.get('pending_action') is not None and not allow_pending:
            raise ValueError('mandatory scene remains unconfirmed; native saves restored, fight receipts remain provisional')
    if configuration.get('either_scene',False):
        journal.update(either_scene=True,either_scene_policy=either_scene_policy.POLICY)
    if configuration.get('loss_scene',False):
        journal.update(loss_scene=True,loss_scene_policy=either_scene_policy.LOSS_POLICY)
    if configuration.get('ordinary_fights',False):
        journal.update(ordinary_fights=True,ordinary_policy=ordinary_policy.POLICY)
    if configuration.get('expanded_story',False):journal.update(expanded_story=True,expanded_policy=expanded_policy.POLICY_HASH)
    if configuration.get('scene_only_events',False):
        journal.update(schema='djtt-native-prototype-journal-3',scene_only_events=True,scene_only_policy=phase_policy.POLICY)
    if configuration.get('crew_recruitment',False):journal.update(schema='djtt-native-prototype-journal-4',crew_recruitment=True,crew_policy=recruitment_policy.POLICY_HASH)
    if configuration.get('crew_actors',False):journal.update(schema='djtt-native-prototype-journal-5',crew_actors=True,actor_policy=actor_policy.POLICY_HASH)
    if configuration.get('frontend_automation'):journal['frontend_automation']=configuration['frontend_automation']
    if configuration.get('narration_pictures'):journal['narration_pictures']=configuration['narration_pictures']
    if configuration.get('narration_scenes'):journal['narration_scenes']=configuration['narration_scenes']
    if configuration.get('narration_voices'):journal['narration_voices']=configuration['narration_voices']
    if configuration.get('story_portraits'):journal['story_portraits']=configuration['story_portraits']
    if configuration.get('media_binding'):journal['media_binding']=configuration['media_binding']
    if configuration.get('source_dialogue'):journal['source_dialogue']=configuration['source_dialogue']
    if configuration.get('source_dialogue_scroll'):journal['source_dialogue_scroll']=True
    if configuration.get('source_results'):
        if report.get('pending_result')is not None:raise ValueError('match summary remains unconfirmed; fight receipt stays provisional')
        journal.update(source_results=configuration['source_results'],results=report['results'])
    if configuration.get('full_campaign'):journal.update(schema='djtt-native-prototype-journal-6',full_campaign=True,full_campaign_policy=configuration['full_campaign_policy'])
    if configuration.get('full_prefights'):journal.update(full_prefights=True,prefight_policy=configuration['prefight_policy'])
    if configuration.get('full_live_menus'):journal.update(full_live_menus=True,menu_policy=configuration['menu_policy'])
    if configuration.get('tutorial_entry_policy'):journal['tutorial_entry_policy']=configuration['tutorial_entry_policy']
    if configuration.get('takeover_ui'):journal['takeover_ui']=True
    if configuration.get('retail_hub_offers'):journal['retail_hub_offers']=True
    if configuration.get('return_to_hub'):journal.update(return_to_hub=True,hub_boundary_policy=configuration['hub_boundary_policy'])
    return configuration,report,journal


def publish_session(root, args):
    """Recover either publication boundary without launching or crediting again."""
    configuration,report,journal=session_candidate(root)
    # Verify before publication: a rejected candidate remains provisional.
    boundary=[]
    audit=audit_session(root,args,candidate=journal,checkpoint_out=boundary)
    write_once(root/'campaign.json',json_bytes(journal))
    if configuration.get('full_campaign'):
        checkpoint=boundary[0]
        write_once(root/'continuation.json',encode(checkpoint))
        write_once(root/'continuation-receipt.json',json_bytes(dict(schema='djtt-full-native-continuation-1',
            campaign_sha256=digest(json_bytes(journal)),checkpoint_sha256=digest(encode(checkpoint)),
            phase=checkpoint.phase,sequence=checkpoint.sequence,unconsumed=checkpoint.phase=='awaiting_result',
            authored_finale=bool(checkpoint.sources.get('full_campaign_authored_finale')),
            native_saves_restored=True,new_result_on_resume=False)))
    report.update(campaign_committed=True,audit=audit)
    publish(root/'session.json',json_bytes(report))
    return report


def controller_for(args,services,cp,first,out,space,*,prefix=None,menu=None,subsequent_menus=None,initial_log_start=0):
    """Reusable native campaign runtime; caller owns setup, save guard and audit.

    The tutorial entry can hand over after its confirmed exit message without
    starting a legacy fight or duplicating the opening pre-fight conversation.
    """
    ipc,staged,card,live=out/'session',out/'provisional',out/'card.txt',out/'live-pad.txt'
    assisted=getattr(args,'assist',False);confirm_frontend=getattr(args,'confirm_frontend',False)
    stop_start=getattr(args,'stop_after_start',None);phase=getattr(args,'scene_only_events',False)
    mixed=getattr(args,'mixed_story',False);either=getattr(args,'either_scene',False)
    loss=getattr(args,'loss_scene',False);actors=getattr(args,'crew_actors',False)
    guard_menus=bool((args.human_playtest or getattr(args,'human_menu_check',False)) and getattr(args,'full_live_menus',False))
    def show(subtitle, body,*,compact=False,guard=False):
        title='THE TAKEOVER - ASSISTED PLAYTEST' if assisted else 'THE TAKEOVER - CAMPAIGN PROTOTYPE'
        data = (('DJTG1\n' if guard and guard_menus else 'DJTB1\n' if compact else 'DJTV1\n')+title+'\n'+subtitle+'\n'+body+'\n').encode('ascii')
        if len(data) >= 4488:
            raise ValueError('prototype story card exceeds renderer bounds')
        publish(card, data)
    def show_notice(plan):
        item=presentation.notice(plan,assisted=assisted)
        if item:show(*item,compact=True)
        else:publish(card,b'')
    class Controller(GuardedPoll):
        def __init__(self):
            super().__init__();self.cp=cp;self.plan=first;self.events=[];self.runtime=RuntimeFaultGate()
            self.finished=None;self.stop_reason=None;self.intro=None;self.page=-1;self.started=set();self.initial_seen={}
            self.actions=[];self.pending=None;self.results=[];self.pending_result=None;self.result_context=None;self.confirm_wait={};self.confirm_sent=set();self.blocked=None
            if prefix is not None:
                self.pending=frontend.PendingScene(out,cp,prefix,services,initial_log_start,0)
                self.pending.show(card)
            elif guard_menus and menu is not None:
                show('Resuming the selected fight','Controls resume when combat is ready. Please wait.',guard=True)
        def dispatch_result(self,done,receipt,raw,number,tail,elapsed,*,log_start=None):
            stem=f'{number:04d}';start=tail.pos-len(tail.rest)if log_start is None else log_start
            scene_due=(full_requested(args)and not receipt['terminal']and(receipt.get('pending_notification')is not None or read(done.state,0x21c+60*read(done.state,0x1f4))==0)or expanded_policy.pending(done,receipt) or mixed and done.sequence==11 and read(done.state,0x1f4)==2 or
                either and done.sequence==16 and read(done.state,0x1f4)==1 or
                loss and done.sequence==26 and read(done.state,0x1f4)==1 or
                actors and done.sequence==640 and read(done.state,0x1f4)==1)
            if scene_due and not receipt['terminal']:
                following,selection=services.following(done,receipt,min(number+1,100))
                if following is not None or 'frontend_action' not in selection:
                    raise ValueError('mixed fight did not reach its mandatory frontend action')
                write_once(staged/f'{stem}-selection.json',json_bytes(selection))
                self.cp=done
                self.pending=frontend.PendingScene(out,done,receipt,services,
                    start,number,parent_capture=raw)
                self.pending.show(card)
            else:
                limit=len(self.events)>=args.events
                following,selection=(services.following(done,receipt,min(number+1,100)) if phase or not limit else (None,{}))
                if limit and not selection.get('scene_only',False):
                    self.finished=elapsed;self.stop_reason='event-limit'
                else:
                    write_once(staged/f'{stem}-selection.json',json_bytes(selection))
                    if selection.get('scene_only',False)or selection.get('pre_fight',False):
                        self.cp=following
                        self.pending=frontend.PendingScene(out,following,selection['preparation'],services,
                            start,number,parent_capture=raw)
                        self.pending.show(card)
                    elif following is None:
                        self.finished=elapsed;self.stop_reason=selection
                    else:
                        self.cp=following;self.plan=services.plan(following,number+1)
                        write_once(staged/f'{number+1:04d}-before.json',encode(following))
                        publish(ipc/f'plan-{number+1:04d}.txt',plan_packet(services,self.plan,digest(raw)))
                        if guard_menus:show('Setting up the next fight','Controls resume when combat is ready. Please wait.',guard=True)
                        if subsequent_menus is not None:subsequent_menus.arm(number+1,elapsed,self.plan['checkpoint_sha256'])
        def advance(self, tail, elapsed):
            self.runtime.check(tail.path);space.check(elapsed)
            if self.blocked is not None:
                since,message=self.blocked
                if elapsed-since<12:return False
                raise ValueError(message)
            if menu is not None:menu.poll(tail,elapsed,live)
            if subsequent_menus is not None:subsequent_menus.poll(tail,elapsed,live)
            if (out/'stop.request').exists() and self.finished is None:
                # Full-campaign saves wait for mandatory UI and any already
                # captured result. An unfinished fight is kept unconsumed.
                result_waiting=(ipc/f'match-{len(self.events)+1:04d}-result.bin').exists()
                if not full_requested(args)or self.pending is None and self.pending_result is None and not result_waiting:
                    self.finished=elapsed;self.stop_reason='requested-stop'
            if self.finished is not None:
                from campaign_handoffs import hub_guard
                guard=hub_guard(self.stop_reason,requested=bool(getattr(args,'source_results',False)))
                if guard is not None and not getattr(self,'handoff_shown',False):
                    publish(card,guard);self.handoff_shown=True
                return elapsed-self.finished >= (3 if args.initialization_only or args.stop_after_next_start or stop_start is not None else 12)
            if self.pending_result is not None:
                item=self.pending_result
                if item.poll(tail.path):
                    self.results.append(item.record);self.pending_result=None
                    done,receipt,raw,number=self.result_context;self.result_context=None
                    self.dispatch_result(done,receipt,raw,number,tail,elapsed,log_start=item.record['log_end'])
                    publish(out/'live-state.json',json_bytes(dict(events=self.events,actions=self.actions,results=self.results,provisional=True)))
                elif confirm_frontend:
                    token=item.view['token']
                    if token in item.trace.pages:
                        self.confirm_wait.setdefault(token,elapsed)
                        if token not in self.confirm_sent and elapsed-self.confirm_wait[token]>=2:
                            write_once(out/'ui-input'/f'{token}.press',f'DJTI1\n{token}\n'.encode('ascii'));self.confirm_sent.add(token)
                return False
            if self.pending is not None:
                if self.pending.poll(tail.path,card):
                    done,receipt,record=self.pending.done,self.pending.receipt,self.pending.record
                    if confirm_frontend and self.pending.action.get('crew_selection') and record.get('selected_mask')!=0:
                        raise ValueError('passive frontend control expected empty crew choice')
                    action_path=self.pending.path
                    self.actions.append(record);self.pending=None;number=len(self.events)
                    if receipt.get('ready_fight'):
                        show('Pre-fight dialogue confirmed','Setting up the fight automatically. Controls resume when combat is ready. Please wait.',guard=True)
                    elif receipt.get('awaiting_crew_selection'):
                        show('Crew recruitment pending',f'Cash: ${read(done.profile,0x18)}   Skill points: {read(done.profile,0x1c)}\nOriginal recruitment UI is not implemented. Terminal rewards remain pending.')
                    else:
                        show('Story complete',f'Cash: ${read(done.profile,0x18)}   Skill points: {read(done.profile,0x1c)}\nAuthored event rewards applied once.')
                    following,selection=after_scene(services,done,receipt,number+1,number>=args.events,phase)
                    write_once(action_path/'following.json',json_bytes(selection))
                    if 'frontend_action' in selection:
                        self.cp=following if selection.get('scene_only')or selection.get('pre_fight')else done
                        action_parent=selection['preparation'] if selection.get('scene_only')or selection.get('pre_fight')else receipt
                        self.pending=frontend.PendingScene(out,self.cp,action_parent,services,tail.pos-len(tail.rest),number)
                        self.pending.show(card)
                    elif following is None:
                        self.cp=done;self.finished=elapsed
                        self.stop_reason=selection if selection.get('campaign_complete')else'event-limit-after-scene'if number>=args.events and not receipt.get('awaiting_crew_selection')else selection
                        if selection.get('campaign_complete'):
                            show('Campaign complete',f'THE TAKEOVER\n\nCash: ${read(done.profile,0x18)}   Skill points: {read(done.profile,0x1c)}\nThe story is complete.')
                    else:
                        self.cp=following;self.plan=services.plan(following,number+1)
                        write_once(staged/f'{number+1:04d}-before.json',encode(following))
                        publish(ipc/f'plan-{number+1:04d}.txt',plan_packet(services,self.plan)if number==0 else plan_packet(services,self.plan,digest(json_bytes(receipt))))
                        if guard_menus:show('Setting up the next fight','Controls resume when combat is ready. Please wait.',guard=True)
                        if number==0:menu.release(elapsed)
                        elif subsequent_menus is not None:subsequent_menus.arm(number+1,elapsed,self.plan['checkpoint_sha256'])
                    publish(out/'live-state.json',json_bytes(dict(events=self.events,actions=self.actions,provisional=True)))
                elif confirm_frontend:
                    token=self.pending.action['pages'][len(self.pending.accepted)]['token']
                    if token in self.pending.trace.pages:
                        self.confirm_wait.setdefault(token,elapsed)
                        if token not in self.confirm_sent and elapsed-self.confirm_wait[token]>=1:
                            if getattr(args,'source_dialogue_scroll',False):
                                from djtt_comic_presentation import scroll_requests
                                for name,raw in scroll_requests(self.pending.action['pages'][len(self.pending.accepted)]).items():write_once(out/'ui-input'/name,raw)
                            write_once(out/'ui-input'/f'{token}.press',f'DJTI1\n{token}\n'.encode('ascii'))
                            self.confirm_sent.add(token)
                return False
            number=len(self.events)+1;stem=f'{number:04d}'
            initial_path=ipc/f'match-{stem}-initial.bin'
            if initial_path.exists() and initial_path.stat().st_size==10960 and number not in self.initial_seen:
                self.initial_seen[number]=read_initial(initial_path.read_bytes(),self.plan)
                self.started.add(number);self.intro=None;show_notice(self.plan)
                if args.human_playtest and getattr(args,'pause_on_initialization',True) and (number==1 or getattr(args,'pause_each_fight',False)):
                    with live.open('a') as stream:stream.write('start:180\n')
                    publish(out/'ready.json',json_bytes(dict(initialization=self.initial_seen[number],
                        serial=number,status='Combat verified; pause requested. Resume with Start/Enter.')))
                if args.initialization_only or args.stop_after_next_start and number==2 or stop_start is not None and number==stop_start:
                    self.finished=elapsed;self.stop_reason='initialization-verified' if number==1 else 'next-fight-initialized'
                    show_notice(self.plan)
                    return False
            anchor='game.startgame('+('' if number==1 else f'#{number}')
            if number not in self.started and tail.saw(anchor):
                self.started.add(number)
                # Mandatory prototype intros are omitted. Show its compact
                # notice only after typed initialization confirms the fight.
                self.intro=None if presentation.notice(self.plan) else elapsed
                self.page=-1
            if self.intro is not None:
                page=int((elapsed-self.intro)//6)
                if page != self.page:
                    self.page=page
                    identifier=read(self.cp.state,0x22a+60*read(self.cp.state,0x1f4),'h')
                    path=args.assets/f'maestro/eventdata/EV{identifier:04d}.bin'
                    pages=event_dialogue(path.read_bytes())['pages'] if identifier>=0 and path.exists() else []
                    if page<len(pages):
                        item=pages[page]
                        notice=presentation.notice(self.plan)
                        show('Story', '\n'.join(item['lines'][:item['declared_line_count']])+
                            ('\n\n'+notice[1] if notice else ''))
                    else:
                        show_notice(self.plan)
            result, summary=ipc/f'match-{stem}-result.bin',ipc/f'match-{stem}-summary.bin'
            if result.exists() and result.stat().st_size==20416:
                # Unsupported result classes may deliberately produce no
                # summary capture. Refuse promptly instead of waiting out the
                # session timer; the save guard still restores on this error.
                from djtt_campaign_prototype_services import UnqualifiedResult
                try:prototype_result(result.read_bytes(),mapped_limbs=limb.enabled(self.cp))
                except UnqualifiedResult as error:
                    self.blocked=(elapsed,str(error))
                    show('Unsupported outcome - test stopping',
                        'This fight result cannot be applied yet.\n\n'
                        'No result or earnings will be invented.\n'
                        'Earlier completed fights remain in the evidence.\n'
                        'The research test will close and restore native saves.\n\n'+str(error))
                    return False
            if not(result.exists() and summary.exists() and result.stat().st_size==20416 and summary.stat().st_size==2640):
                return False
            if number not in self.initial_seen:
                raise ValueError('native result arrived without verified initialization')
            raw=result.read_bytes();done,receipt=services.complete(self.cp,raw,summary.read_bytes(),self.plan)
            for kind,data in (('complete',encode(done)),('receipt',json_bytes(receipt))):
                write_once(staged/f'{stem}-{kind}.json',data)
            self.events.append(event_record(number,self.cp,done,receipt,raw,self.initial_seen[number]))
            self.intro=None
            message=receipt['result_dialogue']
            path=args.assets/f'maestro/infomation/DE{message:04d}.bin'
            lines=information_message(path.read_bytes())['lines'] if message>=0 and path.exists() else []
            notice=presentation.notice(self.plan)
            show('Event complete' if receipt['terminal'] else 'Fight complete', '\n'.join(lines)+f'\n\nCash: ${read(done.profile,0x18)}   Skill points: {read(done.profile,0x1c)}\nPerformance earnings are provisional.'+
                ('\n\n'+notice[1] if notice else ''))
            if getattr(args,'source_results',False):
                from djtt_results_presentation import PendingResult,service
                self.pending_result=PendingResult(out,self.cp,done,receipt,service(services),number,tail.pos-len(tail.rest),raw)
                self.result_context=(done,receipt,raw,number)
                self.pending_result.show(card)
                publish(out/'live-state.json',json_bytes(dict(events=self.events,actions=self.actions,results=self.results,pending_result=self.pending_result.view,provisional=True)))
                return False
            self.dispatch_result(done,receipt,raw,number,tail,elapsed)
            publish(out/'live-state.json',json_bytes(dict(events=self.events,provisional=True)))
            return False
    return Controller()


def configuration_for(args,initial,cp,services,stock=None):
    """Source-bound configuration shared by checkpoint and fresh-tutorial entry."""
    assisted=getattr(args,'assist',False);passive=getattr(args,'passive_chain',False)
    prefights=getattr(args,'full_prefights',False);live_menus=getattr(args,'full_live_menus',False)
    mapped=getattr(args,'mapped_limbs',False);automatic=getattr(args,'automatic_story',False)
    temporary=getattr(args,'temporary_arena',None);compound=getattr(args,'compound_story',False)
    mixed=getattr(args,'mixed_story',False);either=getattr(args,'either_scene',False)
    loss=getattr(args,'loss_scene',False);ordinary=getattr(args,'ordinary_fights',False)
    phase=getattr(args,'scene_only_events',False);expanded=getattr(args,'expanded_story',False)
    crew=getattr(args,'crew_recruitment',False);actors=getattr(args,'crew_actors',False)
    stop_start=getattr(args,'stop_after_start',None);confirm_frontend=getattr(args,'confirm_frontend',False)
    configuration = dict(schema='djtt-native-campaign-prototype-1', policy=POLICY,
        parent_checkpoint_sha256=digest(encode(initial)), max_events=args.events,
        mode='human-playtest' if args.human_playtest else 'passive-chain' if passive else 'initialization-only' if args.initialization_only else 'prepared-only',
        health='Original recovery; requires permutation-invariant native limb persistence.',
        earnings='Authored rewards/purse plus provisional native final score / 100.',
        character='Retained native CAP97; donor stats/styles/appearance/wallet remain separate.',
        frontend='Research selection/menu controller; queued phone UI and special dispatches are not implemented.',
        assisted=assisted,assistance=ASSISTANCE if assisted else None,
        native_combat_script=False, data_root=str(args.data_root.resolve()))
    if getattr(args,'source_results',False):
        from djtt_results_presentation import service
        configuration['source_results']=service(services).source
    if getattr(args,'takeover_ui',False):configuration['takeover_ui']=True
    if getattr(args,'return_to_hub',False):
        from djtt_campaign_hub_services import boundary_policy
        configuration.update(return_to_hub=True,hub_boundary_policy=boundary_policy(args))
        if getattr(args,'retail_hub_offers',False):configuration['retail_hub_offers']=True
    if getattr(args,'native_profile_index',2)!=2:configuration['native_profile_index']=args.native_profile_index
    if getattr(args,'pause_each_fight',False):configuration['pause_each_fight']=True
    if full_requested(args):
        from djtt_campaign_full import POLICY_HASH as FULL_POLICY
        configuration.update(full_campaign=True,full_campaign_policy=FULL_POLICY,frontend='Original-checked full campaign research frontend; DJFFNY combat and labelled placeholders; native family qualification remains required.')
    if prefights:
        from djtt_full_prefight import POLICY_HASH as PREFIGHT_POLICY
        configuration.update(full_prefights=True,prefight_policy=PREFIGHT_POLICY)
    if live_menus:
        from djtt_campaign_menus import POLICY as MENU_POLICY
        configuration.update(full_live_menus=True,menu_policy=MENU_POLICY)
    native_entry=getattr(args,'native_frontend_probe',None)
    if native_entry is not None:
        from djtt_native_frontend_audit import POLICY as NATIVE_MENU_POLICY
        if not(full_requested(args)and live_menus):raise ValueError('native frontend requires full campaign/live transport')
        configuration.update(native_frontend=native_entry,menu_policy=native_entry['policy'],frontend='Original DJFFNY Crib/Map selection, source prelude and direct native match constructor; bounded one-fight investigation.')
    if stock is not None:configuration['crew_runtime_source']=stock
    if mapped:configuration.update(mapped_limbs=True,limb_policy=limb.POLICY,
        health='Original recovery and original-verified five-index limb mapping; starting limbs25..50.')
    if automatic:configuration.update(automatic_story=True,presentation_policy=presentation.policy(cp),
        frontend=f'Original-checked mandatory SE70/75/148; temporary {presentation.arena_label(presentation.ARENAS[presentation.arena_key(cp)][1])} arena, donor intros omitted. Research menus; phone UI pending.')
    if temporary is not None:configuration['temporary_arena']=temporary
    if compound:configuration.update(compound_story=True,compound_policy=compound_stages.POLICY,
        stage_limit='SE6 only; three fights; retained health and resolved opponents; caller-gated statistics.')
    if mixed:configuration.update(mixed_story=True,mixed_policy=mixed_stages.POLICY,
        mixed_scope='SE11 two fights and a separately confirmed story scene; host combat/AI, donor tuning omitted.')
    if either:configuration.update(either_scene=True,either_scene_policy=either_scene_policy.POLICY,
        either_scene_scope='SE16 fight then two-page scene, retaining either actual outcome; no notification4.')
    if loss:configuration.update(loss_scene=True,loss_scene_policy=either_scene_policy.LOSS_POLICY,
        loss_scene_scope='SE26 Trick at matched Foundation; only a loss enters eight-page EV0891.')
    if ordinary:configuration.update(ordinary_fights=True,ordinary_policy=ordinary_policy.POLICY)
    if phase:configuration.update(scene_only_events=True,scene_only_policy=phase_policy.POLICY)
    if expanded:configuration.update(expanded_story=True,expanded_policy=expanded_policy.POLICY_HASH,expanded_scope="SE635 automatic three-fight chain and SE172 phase boundary; temporary Terrordome, donor intros and field0d behavior omitted.")
    if crew:configuration.update(crew_recruitment=True,crew_policy=recruitment_policy.POLICY_HASH)
    if getattr(args,'human_menu_check',False):configuration['human_menu_check']=True
    if stop_start is not None:configuration['stop_after_start']=stop_start
    if actors:configuration.update(crew_actors=True,actor_policy=actor_policy.POLICY_HASH,character='Original native selected fighter; donor health normalized by capacity for stock crew actors.')
    if confirm_frontend:configuration['frontend_automation']='confirm-visible-page-empty-crew-cap-3'if actors else 'confirm-visible-page-empty-crew-2'
    if full_requested(args):
        configuration.update(frontend='Original-checked full campaign research controller; DJFFNY combat, source dialogue and labelled placeholder arenas. Native family qualification remains required.',
            stage_limit='Original offered/mandatory events through authored finale; source reachability and native playtest coverage are separate.',
            mixed_scope='General source stages and confirmation-gated frontend actions.',
            either_scene_scope='Original event outcome gates; source-bound dialogue confirmations.',
            loss_scene_scope='Original losing and winning branches remain distinct.',
            expanded_scope='All source stages admitted under full policy; donor battle intros and special combat behavior omitted.')
    pictures=frontend.picture_service(services)
    if pictures:configuration['narration_pictures']=pictures.source
    scenes=frontend.scene_service(services)
    if scenes:configuration['narration_scenes']=scenes.source
    voices=frontend.voice_service(services)
    if voices:configuration['narration_voices']=voices.source
    portraits=frontend.portrait_service(services)
    if portraits:configuration['story_portraits']=portraits.source
    comic=frontend.comic_service(services)
    if comic:configuration['source_dialogue']=comic.source
    if getattr(args,'source_dialogue_scroll',False):configuration['source_dialogue_scroll']=True
    if pictures or scenes or voices or portraits or comic:configuration['media_binding']=frontend.MEDIA_BINDING
    return configuration,pictures,scenes,voices,portraits


def run(args):
    index=getattr(args,'native_profile_index',2)
    if type(index)is not int or not 0<=index<=3:raise ValueError('native profile index must be0..3')
    if getattr(args,'human_menu_check',False) and not(args.initialization_only and getattr(args,'full_live_menus',False)):
        raise ValueError('human-menu-check requires initialization-only and full-live-menus; no fight outcomes may be consumed')
    if getattr(args,'pause_each_fight',False) and not args.human_playtest:
        raise ValueError('pause-each-fight requires human playtest mode')
    if getattr(args,'source_results',False)and not(full_requested(args)and getattr(args,'takeover_ui',False)and getattr(args,'full_live_menus',False)):raise ValueError('source match summary requires full campaign, Takeover UI and dynamic menus')
    prefights=getattr(args,'full_prefights',False)
    live_menus=getattr(args,'full_live_menus',False)
    if getattr(args,'retail_hub_offers',False)and not getattr(args,'return_to_hub',False):raise ValueError('original hub venues require return-to-hub')
    if getattr(args,'return_to_hub',False)and not full_requested(args):raise ValueError('return-to-hub requires the full campaign provider')
    if live_menus and not full_requested(args):raise ValueError('dynamic campaign menus require full campaign')
    if getattr(args,'events',3)>10 and not live_menus:raise ValueError('more than10 fights requires dynamic campaign menus')
    if prefights and not full_requested(args):raise ValueError('pre-fight confirmations require explicit full campaign')
    if getattr(args,'source_dialogue',False)and not(getattr(args,'full_story_art',False)and getattr(args,'takeover_ui',False)and full_requested(args)):raise ValueError('source dialogue requires full story art, full campaign and Takeover UI')
    if getattr(args,'full_story_art',False)and not full_requested(args):raise ValueError('full story art requires explicit full campaign')
    if full_requested(args):
        for option in('mapped_limbs','automatic_story','compound_story','mixed_story','either_scene','loss_scene','ordinary_fights','scene_only_events','expanded_story','crew_recruitment','crew_actors'):setattr(args,option,True)
    passive=getattr(args,'passive_chain',False)
    stop_start=getattr(args,'stop_after_start',None)
    if stop_start is not None and (type(stop_start)is not int or not 2<=stop_start<=args.events):raise ValueError('stop-after-start requires a serial from2 through max events')
    if stop_start is not None and args.stop_after_next_start and stop_start!=2:raise ValueError('conflicting initialization stop serials')
    confirm_frontend=getattr(args,'confirm_frontend',False)
    if confirm_frontend and not(passive or args.initialization_only and prefights):raise ValueError('frontend automation is only a passive-loss test control')
    if passive and getattr(args,'assist',False):
        raise ValueError('passive campaign checks cannot enable player assistance')
    if not 1 <= args.seconds_per_event <= 3600:
        raise ValueError('seconds per event must be 1..3600')
    if args.stop_after_next_start and not args.resume and (not (args.human_playtest or passive) or args.events < 2):
        raise ValueError('next-start test requires a fight-session mode and at least two events')
    initial, _ = validate_sources(args,opening_only=False)
    if getattr(args,'return_to_hub',False):
        from djtt_hub_venue_policy import require_saved_policy
        require_saved_policy(initial,getattr(args,'retail_hub_offers',False))
    out = private_output(args.work)
    if getattr(args,'recover_blocked_prefix',False):
        from djtt_campaign_prefix import recover_prefix
        return recover_prefix(out,args)
    if args.resume:
        return publish_session(out, args)
    if (args.human_playtest or args.initialization_only or passive) and native_processes():
        raise RuntimeError('another native game is running')
    services = services_for(args)
    assisted=getattr(args,'assist',False)
    mapped=getattr(args,'mapped_limbs',False)
    automatic=getattr(args,'automatic_story',False)
    temporary=getattr(args,'temporary_arena',None)
    compound=getattr(args,'compound_story',False)
    mixed=getattr(args,'mixed_story',False)
    either=getattr(args,'either_scene',False)
    loss=getattr(args,'loss_scene',False)
    ordinary=getattr(args,'ordinary_fights',False)
    phase=getattr(args,'scene_only_events',False)
    expanded=getattr(args,'expanded_story',False)
    crew=getattr(args,'crew_recruitment',False)
    actors=getattr(args,'crew_actors',False)
    cp = assisted_start(initial,assisted,mapped_limbs=mapped,automatic_story=automatic,temporary_arena=temporary,compound_story=compound,mixed_story=mixed,either_scene=either,loss_scene=loss,ordinary_fights=ordinary,scene_only_events=phase,expanded_story=expanded,crew_recruitment=crew,crew_actors=actors,full_campaign=full_requested(args))
    if expanded_policy.registered(cp):cp,_=expanded_policy.prepare(cp,services.match)
    if mixed and cp.sequence==11 and not(full_requested(args)and f'full_resolved_{cp.sequence}'in cp.sources):cp,_=mixed_stages.prepare(cp,services.match)
    if either and cp.sequence==16 and not(full_requested(args)and f'full_resolved_{cp.sequence}'in cp.sources):cp,_=either_scene_policy.bind(cp,services.match)
    if loss and cp.sequence==26 and not(full_requested(args)and f'full_resolved_{cp.sequence}'in cp.sources):cp,_=either_scene_policy.bind(cp,services.match)
    if full_requested(args):cp=services.prepare_initial(cp)
    stock=None
    if actors:
        from djtt_crew_health import mounted_source
        import harness
        stock=mounted_source(Path(harness.REPO)/'game')
    prefix=None
    if prefights:cp,prefix=services.initial_frontend(cp)
    first=services.preview_plan(cp,1)if prefix is not None else services.plan(cp,1)
    out.mkdir(parents=True, exist_ok=False)
    ipc, staged = out/'session', out/'provisional'
    ipc.mkdir();staged.mkdir()
    if prefix is None:
        write_once(staged/'0001-before.json',encode(cp))
        publish(ipc/'plan-0001.txt',plan_packet(services,first))
    else:
        write_once(out/'initial-prefix-before.json',encode(cp))
        write_once(out/'initial-prefix-parent.json',json_bytes(prefix))
    configuration,pictures,scenes,voices,portraits=configuration_for(args,initial,cp,services,stock)
    write_once(out/'configuration.json', json_bytes(configuration))
    if not args.human_playtest and not args.initialization_only and not passive:
        return dict(prepared=True, plan=first, native_launches=0, configuration=configuration)
    if not (args.data_root/'save/UserData/45410049').is_dir():
        raise ValueError('native prototype requires the retained CAP save fixture, not an empty save root')
    import harness
    if native_processes():
        raise RuntimeError('another native game is running')
    harness.pipeline_state.verify_build(Path(harness.REPO), harness.RELEASE_PRESET,
                                        python=harness.pipeline_state.RECORDED)
    space = RecordingSpaceGate(out);space.check(0, starting=True)
    card = out/'card.txt'
    publish(card, b'')
    live=out/'live-pad.txt'
    if args.human_playtest or prefix is not None or live_menus:publish(live,b'')
    stages=harness.ONE_ON_ONE_SETUP+['controllersetup(1,=a@24+4x6']
    menu=None
    if prefix is not None or live_menus:
        from djtt_tutorial_native import TutorialMenu
        menu=TutorialMenu(harness.build_pad_script(stages),harness.TITLE_ANCHOR)
        if prefix is None:menu.release(0)
    subsequent_menus=None
    if live_menus:
        from djtt_campaign_menus import CampaignMenus
        subsequent_menus=CampaignMenus(harness)
    if confirm_frontend:(out/'ui-input').mkdir()
    controller=controller_for(args,services,cp,first,out,space,prefix=prefix,menu=menu,subsequent_menus=subsequent_menus)
    os.environ['DEFJAM_DATA']=str(args.data_root)
    env=dict(RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR=str(ipc),RECOMP_DJTT_CAMPAIGN_V2='1',
        RECOMP_DJTT_CAMPAIGN_PROTOTYPE='1',RECOMP_DJTT_STORY_PREVIEW=str(card),
        RECOMP_FE_INJECT=f'setbmcurrentuserindex#*=>MemCard.SetBMCurrentUserIndex(0,{getattr(args,"native_profile_index",2)})',
        RECOMP_START_LOG='1',RECOMP_TEST_OBSERVATIONS='1',RECOMP_TEST_RNG_SEED='1')
    if getattr(args,'takeover_ui',False):env['RECOMP_DJTT_UI_STYLE']='takeover'
    if full_requested(args):env['RECOMP_DJTT_FULL_CAMPAIGN']='1'
    if prefights:env['RECOMP_DJTT_FULL_PREFIGHTS']='1'
    if live_menus:env['RECOMP_DJTT_FULL_LIVE_MENUS']='1'
    env.update(recording_environment(args))
    human_input=args.human_playtest or getattr(args,'human_menu_check',False)
    env.update(native_input_environment(human_input,menu_guard=bool(human_input and live_menus)))
    env.update(assistance_environment(assisted))
    if voices:env['RECOMP_DJTT_NARRATION_AUDIO']='1'
    if mapped:env['RECOMP_DJTT_CAMPAIGN_LIMBS']='1'
    if ordinary:env['RECOMP_DJTT_ORDINARY_EVENTS']='1'
    if expanded:env['RECOMP_DJTT_EXPANDED_STORY']='1'
    if actors:env['RECOMP_DJTT_CREW_ACTORS']='1'
    if mixed:env.update(RECOMP_DJTT_MIXED_STORY='1',RECOMP_DJTT_SCENE_ACK_DIR=str(out/'scene-acks'))
    if either:env['RECOMP_DJTT_EITHER_SCENE']='1'
    if loss:env['RECOMP_DJTT_LOSS_SCENE']='1'
    if presentation.notice(first) or getattr(args,'takeover_ui',False):
        # Back-buffer shots exclude the host overlay. Capture one real window
        # frame after the first verified mandatory encounter notice is drawn.
        env.update(RECOMP_WINDOW_SHOT=str(out/'prototype-window.bmp'),RECOMP_WINDOW_SHOT_FRAME='120')
    if args.human_playtest or prefix is not None or live_menus:env['RECOMP_PAD_LIVE']=str(live)
    if confirm_frontend:env['RECOMP_DJTT_UI_INPUT_DIR']=str(out/'ui-input')
    if initial.sequence==1 and not full_requested(args):
        env['RECOMP_DJTT_OPENING_RULES']='normal'
    tail='@game.startgame('
    if not live_menus:
        for number in range(2,args.events+1):tail+=','+next_route(harness,number)
    stages=harness.ONE_ON_ONE_SETUP+['controllersetup(1,=a@24+4x6']
    env['RECOMP_PAD_SCRIPT']=''if live_menus else compact_menu_script(tail if prefix is not None else harness.build_pad_script(stages,tail))
    if live_menus:env['RECOMP_PAD_SCRIPT_FORMAT']='milliseconds'
    native=harness.run_game('djtt-prototype',stages=stages,
        tail=tail,shots='@game.startgame(,1' if args.initialization_only else screenshot_route(args.events),
        secs=240 if args.initialization_only and prefix is not None else 150 if args.initialization_only else args.seconds_per_event*args.events,
        controller=controller,inherit_recomp=False,env=env)
    if stock is not None:
        if mounted_source(Path(harness.REPO)/'game')!=stock:raise ValueError('mounted native crew sources changed during run')
        native.identity['crew_runtime_source']=stock
    faults=harness.run_faults(native)
    report=dict(policy=POLICY,log=native.log,identity=native.identity,summary=native.summary,
        assisted=assisted,assistance=ASSISTANCE if assisted else None,
        save_ok=native.save_ok,runtime_faults=faults,
        verification_error=controller.error,events=controller.events,initializations=controller.initial_seen,
        stop_reason=controller.stop_reason,elapsed=native.elapsed,campaign_committed=False)
    if getattr(args,'source_results',False):report.update(results=controller.results,pending_result=controller.pending_result.view if controller.pending_result is not None else None)
    if mixed:report.update(actions=controller.actions,pending_action=(dict(after_match=len(controller.events),accepted=list(controller.pending.accepted),log_start=controller.pending.start,**(dict(selected_row=controller.pending.selected_row)if controller.pending.action.get('actor_selection')and controller.pending.accepted else {})) if controller.pending is not None else None))
    publish(out/'session.json',json_bytes(report))
    for shot in native.shots():
        shutil.copy2(harness.bmp_to_png(shot),out/Path(shot).with_suffix('.png').name)
    window=out/'prototype-window.bmp'
    if window.exists():harness.bmp_to_png(window)
    if not native.save_ok or faults or controller.error or controller.stop_reason is None:
        raise ValueError('prototype native session did not close with a verified restored boundary')
    if args.initialization_only:
        if prefights:
            _,_,candidate=session_candidate(out,initialization=True)
            report['audit']=audit_session(out,args,candidate=candidate)
            publish(out/'session.json',json_bytes(report))
        return report
    return publish_session(out,args)


def argument_parser():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','assets','host','checkpoint','data-root','work'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--takeover-ui',action='store_true',help='Opt-in comic dialogue and campaign presentation')
    parser.add_argument('--source-results',action='store_true',help='Source-art match summary; receipt values remain provisional and Continue never credits')
    parser.add_argument('--source-dialogue',action='store_true',help='Source paper, paired portraits, venue backdrop and bitmap fonts; opt-in reconstructed layout')
    parser.add_argument('--retail-hub-offers',action='store_true',help='Original executable venue exclusions for new ordinary hubs; migrate legacy cached hubs explicitly')
    parser.add_argument('--source-dialogue-scroll',action='store_true',help='Original five-line scroll window and final-window Continue gate; requires source dialogue')
    parser.add_argument('--return-to-hub',action='store_true',help='Stop at an ordinary source-checked hub boundary, retaining mandatory event priority')
    parser.add_argument('--native-profile-index',type=int,choices=range(4),default=2,help='Native existing-character slot; campaign story state is separate')
    parser.add_argument('--events',type=int,choices=range(1,101),default=3)
    parser.add_argument('--seconds-per-event',type=int,default=900)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--human-playtest',action='store_true')
    mode.add_argument('--passive-chain',action='store_true',help='Automate menus and record actual passive outcomes; no player attacks or pause')
    mode.add_argument('--initialization-only',action='store_true')
    parser.add_argument('--human-menu-check',action='store_true',help='Initialization only: use physical-controller input configuration and guarded scripted menus; no result or credit')
    mode.add_argument('--resume',action='store_true')
    mode.add_argument('--recover-blocked-prefix',action='store_true',help='Read-only replay of prior completed fights after an unsupported result; export separately, without crediting that result')
    parser.add_argument('--recovery-output',type=Path,help='New private directory for a verified blocked-result prefix')
    parser.add_argument('--pause-each-fight',action='store_true',help='Human test only: request pause after each verified startup; resume with Start/Enter')
    parser.add_argument('--stop-after-next-start',action='store_true')
    parser.add_argument('--stop-after-start',type=int,help='Stop after verified startup of this later serial; e.g.4 after three played compound rounds')
    parser.add_argument('--no-record',action='store_true',help='Disable rolling audio/video and per-win bundles; retain typed results, checkpoints and fixed screenshots')
    parser.add_argument('--assist',action='store_true',help='Player-only infinite health/full Blazin; label and bind this assisted research branch')
    parser.add_argument('--full-live-menus',action='store_true',help='Schedule one existing native menu route per released fight; supports up to100 fights without static script overflow')
    parser.add_argument('--full-prefights',action='store_true',help='Withhold each native fight packet until all original source pre-fight pages are acknowledged; requires full campaign')
    parser.add_argument('--full-story-art',action='store_true',help='Source-bound portraits for full campaign dialogue, including original right variants; unqualified character83 remains text-only')
    parser.add_argument('--full-campaign',action='store_true',help='Opt-in generalized original campaign; DJFFNY combat with labelled placeholder arenas; retains separate Windows combat work')
    parser.add_argument('--expanded-story',action='store_true',help='Source-pinned SE635 compound and SE172 phase boundary; labelled temporary Terrordome, donor intros/rule0d omitted')
    parser.add_argument('--cap-portrait-profile',type=Path,help='Full original donor profile matching the checkpoint source hash; optional dynamic CAP photo')
    parser.add_argument('--story-portraits',type=Path,help='Private source-bound active-speaker portrait pack; CAP photo requires its optional full source profile')
    parser.add_argument('--narration-voices',type=Path,help='Private source-bound reference PCM16 voice pack; requires narration scenes')
    parser.add_argument('--narration-scenes',type=Path,help='Private source-key2D animation pack for qualified narration resources')
    parser.add_argument('--narration-assets',type=Path,help='Private source-bound RGBA pack for illustrated notifications4/6/7')
    parser.add_argument('--confirm-frontend',action='store_true',help='Passive-loss test only: actual UI Start confirms each rendered scene and chooses no recruits; no combat input')
    parser.add_argument('--crew-actors',action='store_true',help='Original SE640 CAP/crew choice and prelude, stock native selected fighter; requires recruitment')
    parser.add_argument('--crew-recruitment',action='store_true',help='Original-checked SE635 Bronx crew selection and deferred rewards; requires expanded story')
    parser.add_argument('--mapped-limbs',action='store_true',help='Versioned five-index carry and result9 policy; starts with limbs25..50')
    parser.add_argument('--automatic-story',action='store_true',help='Explicit SE70/75/148 prototype: labelled temporary arena and omitted donor intros; requires --mapped-limbs')
    parser.add_argument('--temporary-arena',choices=tuple(presentation.ARENAS),help='Explicit presentation fork; legacy foundation option selects Dragon House (native FE8); retain earlier journals unchanged')
    parser.add_argument('--compound-story',action='store_true',help='Opt-in original-checked SE6 three-fight continuation, retained health and caller-gated statistics')
    parser.add_argument('--mixed-story',action='store_true',help='Opt-in SE11 fight/fight/scene policy; requires compound story and mapped limbs')
    parser.add_argument('--either-scene',action='store_true',help='Additional SE16 fight/scene policy retaining win or loss; requires mixed and automatic story')
    parser.add_argument('--loss-scene',action='store_true',help='Additional SE26 loss-only scene policy; requires either-outcome scene support')
    parser.add_argument('--ordinary-fights',action='store_true',help='Source-pinned ordinary registrations with omitted intros; requires mapped limbs')
    parser.add_argument('--scene-only-events',action='store_true',help='Original-selected SE21..25 phase/crew transitions through the separate scene ledger; requires mixed and automatic story')
    return parser


if __name__=='__main__':
    print(json.dumps(run(argument_parser().parse_args()),indent=2))
