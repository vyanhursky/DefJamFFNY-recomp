"""Checked tutorial bootstrap/exit and first ordinary offer, without a fight result.

The new profile uses original constructors/area/style routines. Appearance and
native CAP combat remain independent. The process-global unlock/frontend pages
are explicit research defaults, not a replica of every retail account setting.
"""
from dataclasses import asdict
from pathlib import Path
import base64
import struct

from djtt_story_campaign import digest, json_bytes
from djtt_story_checkpoint import Checkpoint
from djtt_story_initialization import PROFILE_BYTES
from djtt_story_initialization_probe import InitializationOracle
from djtt_story_training_dialogue_probe import TrainingDialogueOracle
from djtt_story_crew_probe import CrewRewardOracle
from djtt_story_advance_probe import AdvanceOracle
from djtt_story_milestone_probe import MilestoneOracle
from djtt_story_selection_probe import SelectionOracle, TABLE
from djtt_story_notification_probe import NotificationOracle
from djtt_story_conditions import ConditionRandom, condition_table, select_conditions
from djtt_story_notifications import update_notifications, profile_conditions
from djtt_campaign_automatic import selected_story_page
from djtt_story_match_probe import MatchOracle
from djtt_story_match import match_plan
from djtt_story_opponents import resolve_opponents
from djtt_story import event_dialogue, advance_story_pages
from djtt_story_result import training_dialogue
from djtt_story_milestones import milestone_notifications
from djtt_story_rewards import apply_rewards, read, write
from djtt_tutorial import POLICY, require, session_binding, HEX
from djtt_tutorial_source import catalog_file, instruction_pages

SE0_SHA = '78eaa9609c93e0ffdaa51d2b09f4e627c468aa1e7982ebdfde7c69f42970c52d'
EV0_SHA = '73ad57bcf40a410a97060c7199be7afe5f63c354a85728b72ee247874e7147f9'


def rng_from(value):
    require(set(value) == {'words', 'front', 'rear', 'draws'} and type(value['draws']) is int and value['draws'] >= 0,
            'tutorial RNG state differs')
    require(isinstance(value['words'], (list,tuple)) and len(value['words'])==4
            and all(type(v)is int and 0<=v<=0xffffffff for v in value['words'])
            and type(value['front'])is int and type(value['rear'])is int
            and 0<=value['front']<4 and 0<=value['rear']<4 and value['front']!=value['rear'], 'invalid tutorial RNG words/cursors')
    random = ConditionRandom(tuple(value['words']), value['front'], value['rear'])
    random.draws = value['draws']
    return random


def rng_record(random):
    return dict(words=list(random.words), front=random.front, rear=random.rear, draws=random.draws)


def seed_bytes(seed):
    return json_bytes({**seed, 'pages': {k: base64.b64encode(v).decode('ascii') for k, v in seed['pages'].items()}})


def read_seed(raw):
    import json
    require(len(raw) <= 240000, 'tutorial seed exceeds bound')
    value = json.loads(raw)
    require(set(value) == {'schema', 'pages', 'rng', 'sources', 'profile_origin', 'qualification'}
            and value['schema'] == 'djtt-tutorial-seed-1', 'tutorial seed schema differs')
    require(set(value['pages']) == {'state', 'profile', 'frontend', 'unlocks'}, 'tutorial seed inventory differs')
    value['pages'] = {k: base64.b64decode(v, validate=True) for k, v in value['pages'].items()}
    require({k: len(v) for k, v in value['pages'].items()} == dict(state=4096, profile=PROFILE_BYTES, frontend=4096, unlocks=4096),
            'tutorial seed page extent differs')
    require(seed_bytes(value) == raw, 'tutorial seed encoding differs')
    rng_from(value['rng'])
    return value


class TutorialServices:
    def __init__(self, elf, assets, host):
        self.elf, self.assets, self.host = Path(elf), Path(assets), Path(host)
        a, m = self.assets, self.assets/'maestro'
        self.paths = dict(elf=self.elf, host=self.host/'default.xbe', names=m/'fightername.xml',
                          main=a/'main_all.dat', common=m/'fe_common/FE_COMMON.gz', groups=m/'venue_id.xml',
                          conditions=m/'arisedata/evt0.bin', messages=m/'arisedata/msg0.bin',
                          first_sequence=m/'arisedata/se0001.bin', second_sequence=m/'arisedata/se1169.bin',
                          fighters=a/'fighter.xml', venues=a/'venue.xml',
                          host_fighters=self.host/'fighter.xml', host_venues=self.host/'venue.xml',
                          tutorial_xml=m/'FE_SSHOP/tutorial.xml', tutorial_sequence=m/'arisedata/se0000.bin',
                          tutorial_dialogue=m/'eventdata/EV0000.bin')
        for area in range(5):
            self.paths[f'area_conditions_{area}'] = m/f'arisedata/evt{area}.bin'
            self.paths[f'area_messages_{area}'] = m/f'arisedata/msg{area}.bin'
        self.sources = {k: digest(p.read_bytes()) for k, p in self.paths.items()}
        from djtt_xbox_oracle import XBE_SHA
        require(self.sources['host'] == XBE_SHA and self.sources['tutorial_sequence'] == SE0_SHA
                and self.sources['tutorial_dialogue'] == EV0_SHA, 'tutorial game/source version differs')
        names, venues = self.paths['names'].read_bytes(), self.paths['groups'].read_bytes()
        self.catalog = catalog_file(a)
        self.intro = event_dialogue(self.paths['tutorial_dialogue'].read_bytes())
        self.initialize = InitializationOracle(self.elf, venues)
        self.match = MatchOracle(self.elf, self.paths['common'], self.paths['fighters'].read_bytes(), self.paths['venues'].read_bytes())
        self.dialogue = TrainingDialogueOracle(self.elf, names)
        self.advance = AdvanceOracle(self.elf, names)
        self.milestone = MilestoneOracle(self.elf, names)
        self.rewards = CrewRewardOracle(self.elf, names, self.paths['main'].read_bytes())
        self.selector, self.notifier = SelectionOracle(self.elf, venues), NotificationOracle(self.elf, venues)

    def validate(self, seed):
        require(seed['schema'] == 'djtt-tutorial-seed-1' and seed['sources'] == self.sources, 'tutorial source binding changed')
        pages = seed['pages']
        require({k: len(v) for k, v in pages.items()} == dict(state=4096, profile=PROFILE_BYTES, frontend=4096, unlocks=4096),
                'tutorial seed shape differs')
        s, p = pages['state'], pages['profile']
        require(read(s, 0) == 0 and read(s, 0x1f4) == 0 and s[0x210:0x228]+bytes((0,))+s[0x229:0x324] == self.paths['tutorial_sequence'].read_bytes()
                and s[0x228] == 26
                and read(p, 0x14, 'H') == read(p, 0x16, 'H') == 0 and p[0x46] == 1,
                'tutorial bootstrap is not a fresh uncounted SE0000')
        require(not any(s[0x204:0x210]), 'tutorial seed retains live resource pointers')
        require(seed['qualification'] in ('native-pending','psp-reference-completion','contract-fixture'), 'unknown tutorial qualification')
        rng_from(seed['rng'])

    def fresh(self, area=0, style=1, *, profile=None, rng_words=(1,2,3,4)):
        require(type(area) is int and 0 <= area < 5 and type(style) is int and 0 <= style < 5, 'invalid fresh setup choices')
        p, s = self.initialize.initialize(0)
        p = self.initialize.first_style(self.initialize.area(p, area), style)
        origin = dict(kind='original-default-constructor', area=area, style_menu=style)
        if profile is not None:
            require(len(profile) == PROFILE_BYTES and not any(profile[0x1596:0x15af])
                    and read(profile, 0x14, 'H') == read(profile, 0x16, 'H') == 0
                    and profile[0xd] == area and profile[0x46] == 1
                    and profile[0x54:0x60] == p[0x54:0x60], 'captured fresh character does not match setup')
            p = bytes(profile)
            origin = dict(kind='captured-fresh-character', sha256=digest(p), area=area, style_menu=style)
        require(len(rng_words)==4 and all(type(v)is int and 0<=v<=0xffffffff for v in rng_words), 'tutorial research RNG requires four unsigned words')
        random = ConditionRandom(tuple(rng_words), 1, 3)
        data = (self.assets/f'maestro/arisedata/evt{area}.bin').read_bytes()
        selection = self.selector.select(data, profile_conditions(p[:8192], self.selector.groups), tuple(random.words), -1,
                                         exclusions=(-1, -1), story_page=s)
        chosen = select_conditions(condition_table(data), profile_conditions(p[:8192], self.selector.groups), random, -1)
        require(selection['selection'] == chosen and chosen['automatic'] and chosen['sequence_id'] == 0
                and random.draws == 0, 'original fresh selector did not dispatch SE0000 without RNG')
        s = bytearray(selected_story_page(s, chosen));s[0x210:0x324] = self.paths['tutorial_sequence'].read_bytes()
        write(s, 0x1f4, 0)
        # Fixed Rollins/arena IDs are already in SE0000; resolve/configure them
        # through the same original checked boundary used by the campaign.
        opponents = self.match.resolve(bytes(s), p[:8192], tuple(random.words), front=random.front, rear=random.rear)
        s = bytearray(resolve_opponents(bytes(s), p[:8192], self.match.pools, random, self.match.bases))
        proof = self.match.configure_pages(bytes(s), p[:8192], tuple(random.words), selected_venue=9,
                                           front=random.front, rear=random.rear)
        s = bytearray(self.match.fill_venue(bytes(s), 9));s[0x204:0x210] = bytes(12)
        plan = match_plan(bytes(s), p[:8192], self.match.roster)
        require(plan.mode == 5 and plan.roster_ids == (-1, 26) and plan.core_ids[1] == 71 and plan.venue_id == 9,
                'original Rollins training configuration differs')
        front = bytearray(4096)
        for at, value in ((0, 1), (4, 8), (0x18, plan.core_ids[0]), (0x1c, 26), (0x28, 1), (0x70, -1)):
            write(front, at, value)
        front[0x80] = 1
        seed = dict(schema='djtt-tutorial-seed-1', pages=dict(state=bytes(s), profile=p,
                    frontend=bytes(front), unlocks=bytes(4096)), rng=rng_record(random), sources=self.sources,
                    profile_origin=origin, qualification='native-pending')
        self.validate(seed)
        return seed, dict(selection=selection, opponents=opponents, configuration=proof, plan=asdict(plan),
                          limits=['Original constructor/setup or source-bound captured fresh profile; no native CAP appearance/stat conversion.',
                                  'Global unlock/frontend pages and RNG are explicit research defaults.'])

    def bootstrap(self, seed, *, intro=True, session=None, detector_policy=None):
        self.validate(seed)
        import secrets
        session = secrets.token_hex(32) if session is None else session
        require(detector_policy is None or isinstance(detector_policy,str) and HEX.fullmatch(detector_policy), 'invalid tutorial detector policy')
        return dict(detector_policy=detector_policy, schema=POLICY, binding=session_binding(digest(seed_bytes(seed)), session), session=session, flags=list(seed['pages']['profile'][0x1596:0x15af]),
                    intro_pages=self.intro['declared_page_count'] if intro else 0,
                    lesson_pages=[len(instruction_pages(r)) for r in self.catalog['lessons']],
                    sources={**seed['sources'], 'seed': digest(seed_bytes(seed))}, qualification=seed['qualification'])

    def close(self, seed, receipt):
        self.validate(seed)
        require(receipt['schema'] == 'djtt-tutorial-exit-1' and receipt.get('seed_sha256') == digest(seed_bytes(seed))
                and receipt['binding'] == session_binding(digest(seed_bytes(seed)), receipt.get('session'))
                and receipt['qualification'] == seed['qualification']
                and receipt['new_fights'] == receipt['new_wins'] == receipt['new_earnings'] == 0,
                'tutorial exit receipt does not match source seed')
        require(set(receipt) == {'schema','binding','journal_tip','seed_sha256','session','flags','learned_count','reason','qualification','new_fights','new_wins','new_earnings','detector_policy'}, 'tutorial exit receipt inventory differs')
        require(isinstance(receipt['journal_tip'], str) and HEX.fullmatch(receipt['journal_tip'])
                and (receipt['detector_policy'] is None or isinstance(receipt['detector_policy'], str) and HEX.fullmatch(receipt['detector_policy'])), 'invalid tutorial journal/detector identity')
        flags = receipt['flags']
        require(len(flags) == 25 and all(type(v) is int and 0 <= v <= 255 for v in flags)
                and type(receipt['learned_count']) is int and receipt['learned_count'] == flags.count(1)
                and receipt['reason'] == ('complete' if all(flags) else 'skip'), 'tutorial exit flags/reason differ')
        require(seed['qualification'] != 'native-pending' or receipt['detector_policy'] is not None
                or flags == list(seed['pages']['profile'][0x1596:0x15af]), 'unregistered native detector cannot export new learned flags')
        s, full, u, f = (seed['pages'][k] for k in ('state', 'profile', 'unlocks', 'frontend'))
        profile = bytearray(full[:8192]);profile[0x1596:0x15af] = bytes(flags);p = bytes(profile)
        front = bytearray(f);write(front, 0x28, 2);f = bytes(front)
        random = rng_from(seed['rng'])
        message_proof = self.dialogue.select_training(s, p, u, f, tuple(random.words), random.front, random.rear)
        message, u, f = training_dialogue(s, p, u, f, self.dialogue.messages, random)
        advance_proof = self.advance.advance(s, p, 0)
        status, s, p = advance_story_pages(s, p, 0)
        require(status == 3, 'tutorial stage did not close')
        milestone_proof = self.milestone.check(s, p)
        notification, s, p = milestone_notifications(s, p)
        require(notification == -1, 'fresh tutorial unexpectedly queued a milestone')
        reward_proof = self.rewards.compare((s, p, u, f), 0)
        s, p, u, f = apply_rewards(s, p, u, f, 0, self.rewards.tables)
        require(read(p, 0x14, 'H') == read(p, 0x16, 'H') == 0 and read(p, 0x18) == read(full, 0x18),
                'tutorial exit counted a fight, win or money')
        result = dict(state=s, profile=p+full[8192:], unlocks=u, frontend=f)
        proof = dict(seed_sha256=digest(seed_bytes(seed)), receipt_sha256=digest(json_bytes(receipt)),
                     closed_sha256={k:digest(v) for k,v in result.items()}, message=message, message_selection=message_proof, advance=advance_proof,
                     milestone=milestone_proof, rewards=reward_proof, rng=rng_record(random),
                     journal_tip=receipt['journal_tip'], qualification=receipt['qualification'],
                     new_fights=0, new_wins=0, new_earnings=0,
                     limits=['Complete original boundary checks, composed with the observed mode5 exit lifecycle.',
                             'No ordinary result/statistics/summary or native combat completion was supplied.'])
        return result, proof

    def close_journal(self, seed, store):
        require(store.bootstrap['sources'].get('seed') == digest(seed_bytes(seed))
                and {k:v for k,v in store.bootstrap['sources'].items() if k != 'seed' and k != 'reference_tutorial'} == self.sources,
                'tutorial journal source binding differs')
        if seed['qualification'] == 'native-pending':
            require(store.bootstrap['flags'] == list(seed['pages']['profile'][0x1596:0x15af]), 'native journal initial learning flags differ')
        if seed['qualification'] == 'psp-reference-completion':
            require(store.bootstrap['sources'].get('reference_tutorial') == 'f3f7186cd95bbc4c9e082a393d0c53144f5d15e2403c789adc07181a8c64f1f0'
                    and store.bootstrap['flags'] == [1]*25, 'reference learning flags are not the retained PSP completion')
        receipt = store.exit_receipt()
        closed, proof = self.close(seed, receipt)
        return receipt, closed, proof

    def first_offer(self, seed, closed, proof, receipt, *, venue=None):
        """One original offer refresh; an explicit research map choice, not a walkthrough."""
        self.validate(seed)
        require(proof['seed_sha256'] == digest(seed_bytes(seed)) and proof['receipt_sha256'] == digest(json_bytes(receipt))
                and proof['closed_sha256'] == {k:digest(v) for k,v in closed.items()}
                and proof['qualification'] == seed['qualification'] == receipt['qualification'], 'tutorial offer is not bound to this verified exit')
        s, full, u, f = (closed[k] for k in ('state', 'profile', 'unlocks', 'frontend'))
        p, area = full[:8192], full[0xd]
        random = rng_from(proof['rng']);m = self.assets/'maestro'
        messages, table = (m/f'arisedata/msg{area}.bin').read_bytes(), (m/f'arisedata/evt{area}.bin').read_bytes()
        notice = self.notifier.update(s, p, messages, tuple(random.words), front=random.front, rear=random.rear)
        s, p = update_notifications(s, p, messages, self.notifier.groups, random)
        selection = self.selector.select(table, profile_conditions(p, self.selector.groups), tuple(random.words), 0,
                                         exclusions=(-1, -1), front=random.front, rear=random.rear, story_page=s)
        chosen = select_conditions(condition_table(table), profile_conditions(p, self.selector.groups), random, 0)
        require(chosen == selection['selection'] and not chosen['automatic'], 'first ordinary offer differs')
        s = selected_story_page(s, chosen)
        checked = bytearray(s);write(checked, 0x204, TABLE)
        require(digest(bytes(checked)) == selection['state_sha256'], 'first selector story page differs')
        target = area+1
        require(target in chosen['candidates'], 'area opening event was not actually offered')
        index = chosen['candidates'].index(target)
        available = [v for v in chosen['venues'][index] if v != -1]
        selected_venue = available[0] if venue is None else venue
        require(selected_venue in available, 'opening venue is not actually offered')
        record = (m/f'arisedata/se{target:04d}.bin').read_bytes()
        s = bytearray(s);write(s, 0, target);write(s, 0x1f4, 0);s[0x210:0x324] = record;s = bytes(s)
        opponents = self.match.resolve(s, p, tuple(random.words), front=random.front, rear=random.rear)
        s = resolve_opponents(s, p, self.match.pools, random, self.match.bases)
        s = self.match.fill_venue(s, selected_venue)
        setup = self.match.configure_pages(s, p, tuple(random.words), selected_venue=selected_venue,
                                           front=random.front, rear=random.rear)
        plan = match_plan(s, p, self.match.roster)
        front = bytearray(f);write(front, 0x18, plan.core_ids[0]);write(front, 0x1c, plan.roster_ids[1]);write(front, 0x28, 1);write(front, 0x70, -1)
        sources = {**self.sources, 'tutorial_seed': digest(seed_bytes(seed)), 'tutorial_exit_receipt': digest(json_bytes(receipt)),
                   'tutorial_exit_proof': digest(json_bytes(proof)), 'tutorial_qualification': digest(seed['qualification'].encode('ascii')), 'profile': digest(p+full[8192:]),
                   f'offered_sequence_{target}': digest(record)}
        cp = Checkpoint(target, 'awaiting_result', s, p, u, bytes(front), tuple(random.words),
                        random.front, random.rear, random.draws, sources)
        cp.validate()
        return cp, dict(notifications=notice, selection=selection, opponents=opponents, configuration=setup,
                        plan=asdict(plan), chosen_venue=selected_venue, offered_venues=available,
                        new_fights=0, new_wins=0, new_earnings=0)
