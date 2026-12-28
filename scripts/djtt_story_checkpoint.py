"""Private research checkpoint, separate from both games' retail save formats.

Contains donor data and must never be distributed with source. Digests detect
corruption and mismatched input versions; they are not an authentication scheme.
"""
import base64
from dataclasses import dataclass, replace
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import tempfile

from djtt_animation import private_output

SIZES = dict(state=4096, profile=8192, unlocks=4096, frontend=4096)


@dataclass(frozen=True)
class Checkpoint:
    sequence: int
    phase: str
    state: bytes
    profile: bytes
    unlocks: bytes
    frontend: bytes
    rng_words: tuple
    rng_front: int
    rng_rear: int
    rng_draws: int
    sources: dict
    receipts: tuple = ()
    earnings_receipt: str | None = None

    def validate(self):
        if type(self.sequence) is not int or not 0 <= self.sequence < 1270 or self.phase not in ('awaiting_result', 'complete'):
            raise ValueError('unsupported checkpoint sequence or phase')
        for name, size in SIZES.items():
            if not isinstance(getattr(self, name), bytes) or len(getattr(self, name)) != size:
                raise ValueError('checkpoint page shape mismatch')
        if struct.unpack_from('<i', self.state)[0] != self.sequence or any(self.state[0x204:0x210]):
            raise ValueError('checkpoint has a mismatched sequence or live resource pointers')
        if len(self.rng_words) != 4 or any(type(x) is not int or not 0 <= x <= 0xffffffff for x in self.rng_words):
            raise ValueError('invalid checkpoint RNG words')
        if (any(type(x) is not int for x in (self.rng_front, self.rng_rear, self.rng_draws))
                or not 0 <= self.rng_front < 4 or not 0 <= self.rng_rear < 4
                or self.rng_front == self.rng_rear or self.rng_draws < 0):
            raise ValueError('invalid checkpoint RNG cursors')
        if not isinstance(self.sources, dict) or not self.sources or any(not isinstance(k, str) or not k or not isinstance(v, str) or not re.fullmatch('[0-9a-f]{64}', v) for k, v in self.sources.items()):
            raise ValueError('checkpoint requires source hashes')
        if any(not isinstance(value, str) or not re.fullmatch('[0-9a-f]{64}', value) for value in self.receipts) or len(set(self.receipts)) != len(self.receipts):
            raise ValueError('invalid or duplicate result receipt')
        if (self.phase == 'awaiting_result' and self.receipts) or (self.phase == 'complete' and len(self.receipts) != 1):
            raise ValueError('checkpoint phase and receipt disagree')
        if self.earnings_receipt is not None and (self.phase!='complete' or
                not isinstance(self.earnings_receipt,str) or not re.fullmatch('[0-9a-f]{64}',self.earnings_receipt)):
            raise ValueError('invalid earnings receipt or checkpoint phase')


def encode(checkpoint):
    checkpoint.validate()
    value = dict(schema='djtt-research-checkpoint-1', sequence=checkpoint.sequence, phase=checkpoint.phase,
                 pages={name: base64.b64encode(getattr(checkpoint, name)).decode('ascii') for name in SIZES},
                 rng=dict(words=list(checkpoint.rng_words), front=checkpoint.rng_front,
                          rear=checkpoint.rng_rear, draws=checkpoint.rng_draws),
                 sources=checkpoint.sources, receipts=list(checkpoint.receipts))
    # Omit the extension when absent, preserving earlier checkpoint bytes.
    if checkpoint.earnings_receipt is not None:value['earnings_receipt']=checkpoint.earnings_receipt
    payload = json.dumps(value, sort_keys=True, separators=(',', ':')).encode('ascii')
    return json.dumps(dict(sha256=hashlib.sha256(payload).hexdigest(), checkpoint=value),
                      sort_keys=True, indent=2).encode('ascii')+b'\n'


def decode(data, expected_sources):
    # Full-campaign provenance accumulates across many confirmed stages.
    # Preserve legacy bounds and bytes; only the explicit full policy gets a
    # bounded128KiB envelope (the checked67-fight route ends around70KiB).
    from djtt_campaign_full_policy import SOURCE as FULL_SOURCE,POLICY_HASH as FULL_POLICY
    limit=131072 if isinstance(expected_sources,dict)and expected_sources.get(FULL_SOURCE)==FULL_POLICY else 65536
    if len(data)>limit:
        raise ValueError('checkpoint exceeds research size bound')
    try:
        outer = json.loads(data)
        value = outer['checkpoint']
        payload = json.dumps(value, sort_keys=True, separators=(',', ':')).encode('ascii')
        if outer['sha256'] != hashlib.sha256(payload).hexdigest() or value['schema'] != 'djtt-research-checkpoint-1':
            raise ValueError('checkpoint digest or schema mismatch')
        if value['sources'] != expected_sources:
            raise ValueError('checkpoint source versions differ')
        pages = {name: base64.b64decode(value['pages'][name], validate=True) for name in SIZES}
        rng = value['rng']
        checkpoint = Checkpoint(value['sequence'], value['phase'], **pages,
                                rng_words=tuple(rng['words']), rng_front=rng['front'], rng_rear=rng['rear'],
                                rng_draws=rng['draws'], sources=value['sources'], receipts=tuple(value['receipts']),
                                earnings_receipt=value.get('earnings_receipt'))
        checkpoint.validate()
        return checkpoint
    except (KeyError, TypeError, OverflowError) as error:
        raise ValueError('malformed checkpoint') from error


def save(path, checkpoint):
    """Atomically create a new private checkpoint; never overwrite evidence."""
    path = private_output(Path(path))
    data = encode(checkpoint)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix='.djtt-checkpoint-', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path)  # Atomic and refuses an existing destination.
    finally:
        os.unlink(temporary)
    return hashlib.sha256(data).hexdigest()


def complete_loss(checkpoint, capture, reward_tables):
    """SE0003 research slice only: real normal-host loss, one stage, full recovery.

    The event's full recovery discards provisional limb values. This boundary
    does not authorize a general cross-game limb-index or combat-stat mapping.
    """
    return _complete_normal_result(checkpoint, capture, reward_tables, False)


def complete_win(checkpoint, capture, reward_tables):
    """Same SE0003 slice, restricted to a first normal one-on-one KO win."""
    return _complete_normal_result(checkpoint, capture, reward_tables, True)


def _complete_normal_result(checkpoint, capture, reward_tables, won):
    from djtt_story_capture import read_capture
    from djtt_story_live_result import losing_statistics_input, winning_statistics_input
    from djtt_story_result import result_dialogue, retain_health, result_statistics
    from djtt_story_rewards import apply_rewards, read
    from djtt_story import advance_story_pages
    checkpoint.validate()
    if checkpoint.phase != 'awaiting_result' or checkpoint.sequence != 3:
        raise ValueError('requires an unconsumed SE0003 checkpoint')
    state, profile, frontend = checkpoint.state, checkpoint.profile, checkpoint.frontend
    if (state[0x219] != 1 or read(state, 0x1f4) != 0 or read(state, 0x21c) != 1
            or read(state, 0x224, 'b') != -1 or state[0x228] != 10 or state[0x22c] != 4
            or state[0x234] != 0 or read(state, 0x30c) != 1 or state[0x1f0] != 0
            or read(frontend, 0x18) != 107 or frontend[0x80] != 1
            or struct.unpack_from('<3i', profile, 0x54) != (1, -1, -1)):
        raise ValueError('unsupported event/checkpoint configuration')
    result = read_capture(capture)
    actors = {actor['slot']: actor for actor in result['fighters']}
    if actors.get(0, {}).get('character') != 97 or actors.get(1, {}).get('character') != 65:
        raise ValueError('capture fighters do not match the audited CAP/Chiang fixture')
    # Native CPU initialization raises this fixture's CAP capacity. The win
    # experiment retains that host behavior. This event's mandatory full
    # recovery later discards the provisional host health and restores the
    # donor profile's own 176 capacity; no general health scaling is claimed.
    host_capacity = struct.unpack('<f', struct.pack('<f', 316.8))[0] if won else 176
    if actors[0]['capacity'] != host_capacity or read(profile, 0x90, 'f') != 176:
        raise ValueError('capture/campaign capacity differs from the audited fixture')
    flags = int(won)
    summary = (winning_statistics_input if won else losing_statistics_input)(result)
    message, frontend = result_dialogue(state, frontend, flags)
    health = struct.pack('<7I', *actors[0]['health_words'], *actors[0]['limb_words'])
    profile = retain_health(state, profile, frontend, health, flags)
    profile = result_statistics(state, profile, summary, flags)
    status, state, profile = advance_story_pages(state, profile, flags)
    if status != 3: raise ValueError('event did not complete')
    state, profile, unlocks, frontend = apply_rewards(state, profile, checkpoint.unlocks, frontend, flags, reward_tables)
    finished = replace(checkpoint, phase='complete', state=state, profile=profile, unlocks=unlocks,
                       frontend=frontend, receipts=(result['sha256'],))
    finished.validate()
    return finished, dict(message=message, capture_sha256=result['sha256'], elapsed_seconds=result['clock'][0]*60+result['clock'][1])
