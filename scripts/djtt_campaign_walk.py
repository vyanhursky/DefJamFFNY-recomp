#!/usr/bin/env python3
"""Walk actual offered DJTT events with supplied outcomes; launch no game.

Original routines check configuration, result processing, advancement, authored
rewards and prototype cash arithmetic. This is an offline progression test,
not a playthrough or native combat/result qualification.
"""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from djtt_animation import private_output
from djtt_campaign_flow import POLICY, SuppliedOutcome, campaign_start, advance_supplied
from djtt_campaign_plan import prepare_offer, identity_maps, normal_rule_record
from djtt_story import event_sequence
from djtt_story_campaign import digest, json_bytes, read_checkpoint, write_once
from djtt_story_checkpoint import encode
from djtt_story_conditions import ConditionRandom, condition_table, select_conditions
from djtt_story_earnings_probe import EarningsOracle
from djtt_story_match import match_plan
from djtt_story_match_probe import MatchOracle
from djtt_story_notification_probe import NotificationOracle
from djtt_story_notifications import update_notifications, profile_conditions
from djtt_story_opening_probe import Verifier
from djtt_story_rewards import read, f32
from djtt_story_selection_probe import SelectionOracle

# Original134AD4 writes these coaching notifications into the phone queue.
# Preserve that queue and continue selection; this does not render/read it.
# Return2 is a separate frontend path, not a queued notification or SE0002.
QUEUED_MILESTONES = frozenset((*range(8, 27), 28, 29, 30))


def choose_offer(completed, assets, notifier, selector, preferred=(), venue_supported=None, event_supported=None,*,allow_compound=False):
    """Inspect bounded real offers; choose an ordinary single-fight UI option.

    Preparation subsequently replays from the unchanged completed checkpoint.
    This is an explicit research selection strategy, not the asynchronous map.
    Automatic events are a frontier and cannot be silently skipped.
    """
    area = read(completed.profile, 0xd, 'B')
    if area > 4:
        raise ValueError('unsupported campaign area')
    m = assets/'maestro'
    messages = (m/f'arisedata/msg{area}.bin').read_bytes()
    table = (m/f'arisedata/evt{area}.bin').read_bytes()
    rng = ConditionRandom(completed.rng_words, completed.rng_front, completed.rng_rear)
    rng.draws = completed.rng_draws
    notifier.update(completed.state, completed.profile, messages, tuple(rng.words),
                    front=rng.front, rear=rng.rear)
    _, profile = update_notifications(completed.state, completed.profile, messages, notifier.groups, rng)
    condition = profile_conditions(profile, selector.groups)
    observed, fallback = [], None
    for refresh in range(8):
        original = selector.select(table, condition, tuple(rng.words), completed.sequence,
                                   exclusions=(-1, -1), front=rng.front, rear=rng.rear)
        selection = select_conditions(condition_table(table), condition, rng, completed.sequence)
        if original['selection'] != selection:
            raise AssertionError('original offer inspection differs')
        if selection['automatic']:
            return None, dict(reason='automatic-event frontend frontier', selection=selection,
                              refresh=refresh, original=original)
        choices, skipped = [], []
        for index, sequence in enumerate(selection['candidates']):
            if sequence < 0:
                continue
            data = (m/f'arisedata/se{sequence:04d}.bin').read_bytes()
            parsed = event_sequence(data)
            if (parsed['declared_stage_count'] == 1 or allow_compound) and parsed['stages'][0]['field_00'] == 1:
                if event_supported is not None and not event_supported(sequence, data):
                    skipped.append(dict(sequence=sequence, reason='unsupported prototype event rules'))
                    continue
                eligible = [v for v in selection['venues'][index] if v >= 0]
                authored_venue = read(data, 28, 'b')
                supported = [v for v in eligible if venue_supported is None
                             or venue_supported(authored_venue if authored_venue != -1 else v)]
                if supported:
                    choices.append((sequence, supported[0]))
                else:
                    skipped.append(dict(sequence=sequence, venues=eligible, reason='no mapped prototype venue'))
        observed.append(dict(refresh=refresh, choices=choices, skipped=skipped, original=original))
        for target in preferred[:1]:
            match = next((choice for choice in choices if choice[0] == target), None)
            if match:
                return match, dict(strategy='preferred eligible ordinary fight', inspections=observed)
        if choices:
            fallback = choices[0]
            if not preferred:
                break
    return fallback, dict(strategy='first eligible ordinary fight', inspections=observed,
                          reason=None if fallback else 'no ordinary fight offered within eight refreshes')


def outcome_for(cp, won, score, seconds, ratio):
    capacity = read(cp.profile, 0x90, 'f')
    health = (f32(capacity*f32(ratio)) if won else 0., capacity, 50., 50., 50., 50., 50.)
    return SuppliedOutcome(digest(encode(cp)), won, score, seconds, health)


def audit_saved(root, initial, verifier, cash, assets, match, notifier, selector,loader=None):
    """Recompute a completed stage ledger without writing or crediting again."""
    journal = json.loads((root/'journal.json').read_text())
    if journal.get('policy') != POLICY or journal.get('native_launches') != 0:
        raise ValueError('not a supplied-outcome prototype journal')
    seen, previous = set(), None
    for row in journal['stages']:
        before = read_checkpoint(root/row['before'])
        if previous is None:
            if encode(before) != encode(campaign_start(initial)):
                raise ValueError('campaign start differs from the supplied parent checkpoint')
        else:
            if previous.phase == 'complete':
                if before.state[0x1e8]:
                    if loader is None:raise ValueError('automatic preparation requires its explicit offline policy')
                    from djtt_campaign_automatic import prepare_automatic
                    expected,_=prepare_automatic(previous,assets,match,notifier,selector,loader)
                else:
                    selected_venue = read(before.state, 0x1e4)
                    expected, _ = prepare_offer(previous, before.sequence, selected_venue,
                                                assets, match, notifier, selector)
            else:
                expected = previous
            if encode(expected) != encode(before):
                raise ValueError('campaign checkpoint is not linked to the preceding original preparation')
        raw = json.loads((root/row['outcome']).read_text())
        supplied = SuppliedOutcome(raw['before_sha256'], raw['won'], raw['score'], raw['seconds'],
                                  tuple(raw['health']) if raw['health'] is not None else None,raw.get('result_code'))
        after, receipt = advance_supplied(before, supplied, verifier.rewards.tables,
                                         verifier=verifier, cash_oracle=cash)
        if (receipt['input_sha256'] in seen or encode(after) != (root/row['after']).read_bytes()
                or json_bytes(receipt) != (root/row['receipt']).read_bytes()):
            raise ValueError('prototype stage replay or duplicate identity differs')
        event = journal['events'][len(seen)]
        expected = dict(number=len(seen)+1, sequence=before.sequence, won=supplied.won,
            plan=asdict(match_plan(before.state, before.profile, match.roster)),
            cash=read(after.profile, 0x18), dp=read(after.profile, 0x1c),
            fights=read(after.profile, 0x14, 'H'), wins=read(after.profile, 0x16, 'H'),
            progress=after.profile[0x44], dialogue=receipt['result_dialogue'],
            milestone=receipt['milestone_dispatch'])
        if any(json_bytes(event.get(k)) != json_bytes(v) for k, v in expected.items()):
            raise ValueError('campaign event summary differs from replayed progression')
        seen.add(receipt['input_sha256'])
        try:
            advance_supplied(after, supplied, verifier.rewards.tables)
        except ValueError:
            pass
        else:
            raise AssertionError('duplicate prototype stage accepted')
        previous = after
    return dict(stages=len(seen), replay_identical=True, duplicate_inputs_refused=True,
                linked_preparations=max(0, len(seen)-1), new_credits=0, native_launches=0)


def run(args):
    from djtt_story_campaign_native import validate_sources
    initial, _ = validate_sources(args,opening_only=False)
    native_rules=getattr(args,'native_rules',False)
    if native_rules and not args.native_compatible:
        raise ValueError('native-rule filtering requires native-compatible venue filtering')
    root = private_output(args.work)
    assets, m = args.assets, args.assets/'maestro'
    verifier, cash = Verifier(args.elf, assets), EarningsOracle(args.elf)
    match = MatchOracle(args.elf, m/'fe_common/FE_COMMON.gz',
                        (assets/'fighter.xml').read_bytes(), (assets/'venue.xml').read_bytes())
    notifier = NotificationOracle(args.elf, (m/'venue_id.xml').read_bytes())
    selector = SelectionOracle(args.elf, (m/'venue_id.xml').read_bytes())
    automatic=getattr(args,'automatic_events',False)
    if automatic:
        from djtt_story_load_probe import SequenceLoadOracle
        loader=SequenceLoadOracle(args.elf)
    else:loader=None
    fighters, venues = identity_maps(assets, args.host, match)
    names = tuple(row.findtext('NAME') for row in ET.fromstring((m/'fightername.xml').read_bytes()))
    if len(names) != 68 or any(not name for name in names):
        raise ValueError('requires complete original fighter display names')
    def audit():
        return audit_saved(root, initial, verifier, cash, assets, match, notifier, selector,loader)
    if args.resume:
        configuration = json.loads((root/'configuration.json').read_text())
        expected = dict(parent_checkpoint_sha256=digest(encode(initial)), requested_events=args.events,
            outcome_pattern=args.outcomes, supplied_score=args.score, supplied_seconds=args.seconds,
            health_ratio=args.health_ratio, native_compatible=args.native_compatible)
        if configuration.get('native_rules',False)!=native_rules:
            raise ValueError('resume native-rule policy differs')
        if configuration.get('automatic_events',False)!=automatic:
            raise ValueError('resume automatic-event policy differs')
        if any(configuration.get(k) != v for k, v in expected.items()):
            raise ValueError('resume configuration differs from saved prototype')
        return dict(resume=audit(), evidence_mode='offline supplied outcomes')
    root.mkdir(parents=True, exist_ok=False)
    cp = campaign_start(initial)
    write_once(root/'checkpoints/0000-before.json', encode(cp))
    journal = dict(schema='djtt-campaign-offline-walk-1', policy=POLICY,
        evidence_mode='supplied outcomes; not played fights', native_launches=0,
        parent_checkpoint_sha256=digest(encode(initial)), requested_events=args.events,
        outcome_pattern=args.outcomes, supplied_score=args.score, supplied_seconds=args.seconds,
        health_ratio=args.health_ratio, native_compatible=args.native_compatible,
        native_rules=native_rules,automatic_events=automatic,
        stages=[], events=[], pending_phone_notifications=[])
    write_once(root/'configuration.json', json_bytes(journal))
    before_name = 'checkpoints/0000-before.json'
    for number in range(1, args.events+1):
        plan = match_plan(cp.state, cp.profile, match.roster)
        setup = match.configure_pages(cp.state, cp.profile, cp.rng_words,
            selected_venue=read(cp.state, 0x1e4), front=cp.rng_front, rear=cp.rng_rear)
        won = args.outcomes == 'wins' or args.outcomes == 'alternating' and number % 2 == 1
        outcome = outcome_for(cp, won, args.score, args.seconds, args.health_ratio)
        after, receipt = advance_supplied(cp, outcome, verifier.rewards.tables,
                                         verifier=verifier, cash_oracle=cash)
        stem = f'{number:04d}'
        paths = dict(before=before_name, outcome=f'outcomes/{stem}.json',
                     after=f'checkpoints/{stem}-after.json', receipt=f'receipts/{stem}.json')
        for key, data in (('outcome', json_bytes(outcome.record())), ('after', encode(after)),
                          ('receipt', json_bytes(receipt))):
            write_once(root/paths[key], data)
        journal['stages'].append(paths)
        fighter, venue = fighters[plan.roster_ids[1]], venues[plan.venue_id]
        journal['events'].append(dict(number=number, sequence=cp.sequence, won=won,
            plan=asdict(plan), opponent_internal_name=fighter.donor_name,
            opponent_display_name=names[plan.roster_ids[1]],
            native_opponent=fighter.host_frontend_id, native_venue=venue.host_frontend_id,
            setup_proof=setup, cash=read(after.profile, 0x18), dp=read(after.profile, 0x1c),
            fights=read(after.profile, 0x14, 'H'), wins=read(after.profile, 0x16, 'H'),
            progress=after.profile[0x44], dialogue=receipt['result_dialogue'],
            milestone=receipt['milestone_dispatch']))
        cp = after
        if not receipt['terminal']:
            journal['frontier'] = dict(reason='compound stage requires next-stage dispatch')
            break
        if receipt['milestone_dispatch'] in QUEUED_MILESTONES:
            journal['pending_phone_notifications'].append(dict(after_event=number,
                identifier=receipt['milestone_dispatch'], queue_retained=True, phone_ui_rendered=False))
        elif receipt['milestone_dispatch'] != -1:
            journal['frontier'] = dict(reason='milestone frontend dispatch',
                                       identifier=receipt['milestone_dispatch'])
            break
        if number == args.events:
            break
        remaining = tuple(v for v in (1169, 1170) if v not in [e['sequence'] for e in journal['events']])
        chosen, inspection = choose_offer(cp, assets, notifier, selector, remaining,
            (lambda venue: venues[venue].host_frontend_id is not None
             and (not native_rules or venues[venue].host_frontend_id!=24)) if args.native_compatible else None,
            normal_rule_record if native_rules else None)
        write_once(root/f'selections/{stem}-inspection.json', json_bytes(inspection))
        if chosen is None:
            if automatic and inspection.get('selection',{}).get('automatic'):
                target=inspection['selection']['sequence_id']
                data=(m/f'arisedata/se{target:04d}.bin').read_bytes()
                if len(data)!=276 or data[9]!=1 or read(data,12)!=1:
                    journal['frontier']=dict(reason='automatic event needs non-single-fight dispatch',sequence=target,inspection=inspection)
                    break
                from djtt_campaign_automatic import prepare_automatic
                cp,context=prepare_automatic(cp,assets,match,notifier,selector,loader)
            else:
                journal['frontier'] = inspection
                break
        else:cp, context = prepare_offer(cp, *chosen, assets, match, notifier, selector)
        before_name = f'checkpoints/{number+1:04d}-before.json'
        write_once(root/before_name, encode(cp))
        write_once(root/f'selections/{stem}-prepared.json', json_bytes(context))
    write_once(root/'journal.json', json_bytes(journal))
    result = dict(events=len(journal['events']), requested_events=args.events,
        sequences=[e['sequence'] for e in journal['events']],
        final_cash=read(after.profile, 0x18), final_dp=read(after.profile, 0x1c),
        frontier=journal.get('frontier'), audit=audit(),
        pending_phone_notifications=journal['pending_phone_notifications'],
        native_launches=0, evidence_mode='offline supplied outcomes; not a playthrough',
        scoring_accuracy='provisional; native-score-derived performance bonus',
        limits=['Original progression/configuration/reward boundaries with explicit supplied results and health.',
                'Ordinary offers; optional original-checked automatic preparation is offline only. Queued coaching notifications retain no phone UI claim; unknown special frontends stop.',
                'No native combat, native result mapping, rendering, retail save or complete campaign claim.'])
    write_once(root/'result.json', json_bytes(result))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('elf', 'assets', 'host', 'checkpoint', 'work'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--events', type=int, choices=range(1, 101), default=10)
    parser.add_argument('--outcomes', choices=('wins', 'losses', 'alternating'), default='wins')
    parser.add_argument('--score', type=int, default=10000)
    parser.add_argument('--seconds', type=int, default=90)
    parser.add_argument('--health-ratio', type=float, default=.75)
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--native-compatible', action='store_true',
                        help='choose only actually offered venues with existing native mappings')
    parser.add_argument('--native-rules',action='store_true',help='also filter optional offers to the supported normal rule tuple')
    parser.add_argument('--automatic-events',action='store_true',help='offline only: prepare mandatory automatic single-fight events through original-code checks; does not admit native intros or arenas')
    print(json.dumps(run(parser.parse_args()), indent=2))
