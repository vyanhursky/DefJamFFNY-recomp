"""Tutorial campaign lifecycle, independent of the native combat detector.

Only an explicitly registered adapter can assert a successful practice attempt.
UI confirmations, input recipes and timers cannot mark lessons learned. The
append-only private journal replays every transition before accepting a write.
"""
from copy import deepcopy
from pathlib import Path
import json
import re
import struct
import os
import tempfile

from djtt_animation import private_output
from djtt_story_campaign import campaign_lock, digest, json_bytes, write_once
from djtt_story_training_flags import FLAG_OFFSETS, TUTORIAL_BYTES, complete_lesson

POLICY = 'djtt-tutorial-campaign-2'
GROUPS = ((1, 11), (12, 17), (18, 25))
GROUP_NAMES = ('Attack', 'Defense', 'Special')
HEX = re.compile(r'[0-9a-f]{64}')


def require(value, message):
    if not value:
        raise ValueError(message)


def initial_state(flags, *, intro_pages=3, lesson_pages=None):
    require(len(flags) == 25 and all(type(v) is int and 0 <= v <= 255 for v in flags), 'invalid learning bytes')
    require(type(intro_pages) is int and 0 <= intro_pages <= 20, 'invalid tutorial introduction')
    lesson_pages = [1]*25 if lesson_pages is None else lesson_pages
    require(len(lesson_pages) == 25 and all(type(v) is int and 1 <= v <= 8 for v in lesson_pages), 'invalid instruction page counts')
    return dict(lesson_pages=list(lesson_pages), instruction_page=0, revision=0, phase='intro' if intro_pages else 'menu', intro_page=0, intro_pages=intro_pages,
                group=None, lesson=None, attempt=None, flags=list(flags),
                count=list(flags).count(1), exit_reason=None, successes=[])


def session_binding(seed_sha256, session):
    require(isinstance(seed_sha256, str) and HEX.fullmatch(seed_sha256)
            and isinstance(session, str) and HEX.fullmatch(session), 'invalid tutorial session identity')
    return digest(json_bytes(dict(policy=POLICY, seed=seed_sha256, session=session)))


def state_token(state, binding):
    return digest(json_bytes(dict(policy=POLICY, binding=binding, state=state)))


def transition(state, action, *, binding, adapter=None):
    """Deterministic campaign transition; adapter verifies *live* combat evidence.

    Adapter must expose a pinned ``policy`` and ``verify(request, evidence)``.
    It receives only a copy of the exact active request. Verification must be
    replayable against retained immutable observations, without side effects.
    Returning True accepts
    that observation. No production adapter is supplied by this campaign stream.
    """
    require(isinstance(action, dict) and set(action) <= {'token', 'kind', 'value', 'evidence'}, 'unknown tutorial action fields')
    require(action.get('token') == state_token(state, binding), 'stale tutorial view or attempt')
    out = deepcopy(state)
    phase, kind = state['phase'], action.get('kind')
    allowed = {
        'intro': ('confirm',), 'menu': ('group', 'exit'),
        'lessons': ('lesson', 'back', 'exit'), 'instruction': ('practice', 'back', 'exit', 'next', 'previous'),
        'practice': ('success', 'cancel'), 'success': ('confirm',),
        'exit_prompt': ('confirm', 'back'), 'exited': (),
    }
    require(kind in allowed.get(phase, ()), 'action is unavailable in the current tutorial phase')
    require(('value' in action) == (kind in ('group', 'lesson')), 'unexpected or missing tutorial action value')
    require(('evidence' in action) == (kind == 'success'), 'unexpected or missing tutorial combat evidence')
    if kind == 'confirm':
        if phase == 'intro':
            out['intro_page'] += 1
            if out['intro_page'] == state['intro_pages']:
                out['phase'] = 'menu'
        elif phase == 'success':
            out.update(phase='lessons', lesson=None, attempt=None)
        else:
            out.update(phase='exited', exit_reason='complete' if all(state['flags']) else 'skip',
                       lesson=None, attempt=None)
    elif kind == 'group':
        group = action['value']
        require(type(group) is int and 0 <= group < 3, 'invalid lesson group')
        out.update(phase='lessons', group=group, lesson=None)
    elif kind == 'lesson':
        lesson = action['value']
        low, high = GROUPS[state['group']]
        require(type(lesson) is int and low <= lesson <= high, 'lesson is outside the selected group')
        out.update(phase='instruction', lesson=lesson, instruction_page=0)
    elif kind in ('next', 'previous'):
        page = state['instruction_page'] + (1 if kind == 'next' else -1)
        require(0 <= page < state['lesson_pages'][state['lesson']-1], 'instruction page outside lesson')
        out['instruction_page'] = page
    elif kind == 'practice':
        # A request is not a completed action and grants no learning/campaign credit.
        request = dict(schema='djtt-tutorial-attempt-1', binding=binding,
                       view=action['token'], revision=state['revision'], lesson=state['lesson'],
                       actor_slot=0, opponent_roster=26, opponent_core=71,
                       training_sequence=0, donor_venue=9,
                       detector_policy=getattr(adapter, 'policy', None))
        request['attempt'] = digest(json_bytes(request))
        out.update(phase='practice', attempt=request)
    elif kind == 'success':
        require(adapter is not None and isinstance(getattr(adapter, 'policy', None), str)
                and HEX.fullmatch(adapter.policy), 'native tutorial detector is not registered')
        request = state['attempt']
        require(request['detector_policy'] == adapter.policy, 'tutorial detector changed during an attempt')
        evidence = action['evidence']
        require(isinstance(evidence, dict) and len(json_bytes(evidence)) <= 4096, 'oversized tutorial detector observation')
        require(adapter.verify(deepcopy(request), deepcopy(evidence)) is True,
                'combat observation does not prove the active lesson')
        require(digest(json_bytes(evidence)) not in state['successes'], 'combat observation was already consumed')
        # Use the separately qualified original-writer model, including nonbinary
        # replacement and count wrap. No profile export until confirmed exit.
        tutorial = bytearray(TUTORIAL_BYTES)
        for at, flag in zip(FLAG_OFFSETS, state['flags']):
            tutorial[at] = flag
        struct.pack_into('<I', tutorial, 0x38, state['count'])
        tutorial = complete_lesson(bytes(tutorial), state['lesson'])
        out.update(phase='success', flags=[tutorial[at] for at in FLAG_OFFSETS],
                   count=struct.unpack_from('<I', tutorial, 0x38)[0],
                   successes=state['successes'] + [digest(json_bytes(evidence))])
    elif kind == 'cancel':
        out.update(phase='instruction', attempt=None)
    elif kind == 'exit':
        out.update(phase='exit_prompt', lesson=None, attempt=None)
    elif kind == 'back':
        out.update(phase='menu' if phase in ('lessons', 'exit_prompt') else 'lessons',
                   lesson=None, attempt=None)
    out['revision'] += 1
    return out


class TutorialStore:
    """Immutable ordered journal; interruption resumes the exact outstanding view.

    Digests detect accidental corruption, not malicious forgery. Adapter policy
    equality is necessary but not a substitute for its observation verifier.
    """
    def __init__(self, root, bootstrap, *, resume=False, adapter=None):
        self.root = private_output(Path(root))
        self.root.mkdir(parents=True, exist_ok=True)
        self.adapter = adapter
        require(isinstance(bootstrap, dict) and set(bootstrap) - {'detector_policy'} == {'schema', 'binding', 'session', 'flags', 'intro_pages', 'lesson_pages', 'sources', 'qualification'},
                'invalid tutorial bootstrap fields')
        require(bootstrap['schema'] == POLICY and isinstance(bootstrap['binding'], str)
                and HEX.fullmatch(bootstrap['binding']), 'invalid tutorial bootstrap binding')
        require(isinstance(bootstrap['sources'], dict) and bootstrap['sources']
                and all(isinstance(k, str) and k and isinstance(v, str) and HEX.fullmatch(v)
                        for k, v in bootstrap['sources'].items()), 'tutorial source digests required')
        require(bootstrap['binding'] == session_binding(bootstrap['sources'].get('seed'), bootstrap['session']),
                'tutorial session/source binding differs')
        require(bootstrap['qualification'] in ('native-pending', 'psp-reference-completion', 'contract-fixture'),
                'tutorial qualification is not declared')
        declared = bootstrap.get('detector_policy')
        require((declared is None or isinstance(declared, str) and HEX.fullmatch(declared))
                and declared == getattr(adapter, 'policy', None), 'tutorial detector policy differs from prepared session')
        initial_state(bootstrap['flags'], intro_pages=bootstrap['intro_pages'], lesson_pages=bootstrap['lesson_pages'])
        self.bootstrap = deepcopy(bootstrap)
        path = self.root/'bootstrap.json'
        if path.exists():
            require(resume, 'tutorial journal exists; resume explicitly')
            require(path.read_bytes() == json_bytes(bootstrap), 'tutorial bootstrap changed')
        else:
            require(not resume and all(p.is_file() and not p.is_symlink() and p.name.startswith('.djtt-') for p in self.root.iterdir()), 'new tutorial requires an empty directory')
            write_once(path, json_bytes(bootstrap))
        self.reload()

    def reload(self):
        require(self.bootstrap.get('detector_policy') == getattr(self.adapter, 'policy', None), 'tutorial detector policy changed')
        require((self.root/'bootstrap.json').read_bytes() == json_bytes(self.bootstrap), 'tutorial bootstrap changed on disk')
        state = initial_state(self.bootstrap['flags'], intro_pages=self.bootstrap['intro_pages'], lesson_pages=self.bootstrap['lesson_pages'])
        parent = digest(json_bytes(self.bootstrap))
        events = self.root/'events'
        files = sorted(events.iterdir()) if events.exists() else []
        require(len(files) <= 10000, 'tutorial journal exceeds action bound')
        rows = []
        for index, path in enumerate(files, 1):
            require(path.is_file() and not path.is_symlink() and path.name == f'{index:08d}.json', 'tutorial journal has a gap or unknown file')
            raw = path.read_bytes()
            require(len(raw) <= 16384, 'tutorial journal action exceeds bound')
            row = json.loads(raw)
            require(set(row) == {'schema', 'index', 'parent', 'action', 'after'}, 'unexpected tutorial journal fields')
            require(row['schema'] == POLICY and type(row['index']) is int and row['index'] == index
                    and row['parent'] == parent, 'tutorial journal chain differs')
            after = transition(state, row['action'], binding=self.bootstrap['binding'], adapter=self.adapter)
            require(row['after'] == digest(json_bytes(after)), 'tutorial transition replay differs')
            require(raw == json_bytes(row), 'tutorial journal encoding differs')
            state, parent = after, digest(raw)
            rows.append(row)
        self.state, self.parent, self.rows = state, parent, rows
        return deepcopy(state)

    def action(self, kind, **fields):
        return dict(token=state_token(self.state, self.bootstrap['binding']), kind=kind, **fields)

    def apply(self, action):
        with campaign_lock(self.root):
            self.reload()
            # Exact immutable retry is safe after a lost response/crash. It does
            # not rewind the current view or apply a second lesson success.
            for row in self.rows:
                if row['action'] == action:
                    return dict(index=row['index'], replay=True, after=row['after'])
            after = transition(self.state, action, binding=self.bootstrap['binding'], adapter=self.adapter)
            row = dict(schema=POLICY, index=len(self.rows)+1, parent=self.parent,
                       action=action, after=digest(json_bytes(after)))
            self.append_event(row)
            self.reload()
            return dict(index=row['index'], replay=False, after=row['after'])

    def append_event(self, row):
        # Incomplete writes never enter the committed event namespace. A hard
        # kill can leave only a harmless root staging file, not a journal gap.
        events = self.root/'events'
        events.mkdir(exist_ok=True)
        path = events/f'{row["index"]:08d}.json'
        fd, temporary = tempfile.mkstemp(prefix='.djtt-event-', dir=self.root)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(json_bytes(row)); stream.flush(); os.fsync(stream.fileno())
            os.link(temporary, path)
            from djtt_story_campaign import sync_directory
            sync_directory(events)
        finally:
            os.unlink(temporary)

    def exit_receipt(self):
        self.reload()
        require(self.state['phase'] == 'exited', 'tutorial exit is not confirmed')
        return dict(schema='djtt-tutorial-exit-1', binding=self.bootstrap['binding'],
                    journal_tip=self.parent, seed_sha256=self.bootstrap['sources']['seed'], session=self.bootstrap['session'], flags=self.state['flags'], learned_count=self.state['count'],
                    reason=self.state['exit_reason'], qualification=self.bootstrap['qualification'],
                    new_fights=0, new_wins=0, new_earnings=0,
                    detector_policy=self.bootstrap.get('detector_policy'))
