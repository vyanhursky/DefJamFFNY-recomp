"""Bounded story-mode post-fight statistics, original routine 15b0a4.

The supplied 90-byte summary is a donor-domain record, not an Xbox structure.
Unknown summary fields retain their offsets. Health, rewards, leaderboard UI
and native result translation are separate boundaries.
"""
import math
import struct
from djtt_story_rewards import read, write, f32


def result_dialogue(state, frontend, result_flags):
    """80a68's ordinary sequence branch (context[0] != 0, mode != 5).

    Returns the selected DE message ID and updated frontend page. Tutorial/random and
    non-sequence dialogue are outside this adapter's contract.
    """
    if len(state) != 4096 or len(frontend) != 4096:
        raise ValueError('dialogue boundary shape mismatch')
    if state[0x1f0] == 1:
        return -1, bytes(frontend)
    override = read(frontend, 0x70)
    if override != -1:
        out = bytearray(frontend)
        write(out, 0x70, -1)
        return override, bytes(out)
    stage, count = read(state, 0x1f4), read(state, 0x219, 'b')
    if not 1 <= count <= 3 or not 0 <= stage < count:
        raise ValueError('invalid result dialogue stage')
    won = bool(result_flags & 1)
    show = stage == count-1
    if not show:
        show = (read(state, 0x21c+60*(stage+1)) == 0 if won else
                read(state, 0x21c+60*stage+0x34) == 0)
    selected = read(state, 0x2f0 if won else 0x2f2, 'h') if show else -1
    return selected, bytes(frontend)


def training_dialogue(state, profile, unlocks, frontend, messages, random):
    """Complete 80a68 selection for sequence context with match mode 5.

    The 104 message IDs come from the user's executable. Learning flags and
    the roster unlock belong to DJTT's profile, not the host's save format.
    The caller supplies continued RNG state; no seed contract is implied.
    """
    if tuple(map(len, (state, profile, unlocks, frontend))) != (4096, 8192, 4096, 4096):
        raise ValueError('training dialogue boundary shape mismatch')
    if len(messages) != 104 or any(not isinstance(x, int) or not 0 <= x < 65536 for x in messages):
        raise ValueError('requires the 104 donor message IDs')
    front, flags = bytearray(frontend), bytearray(unlocks)
    if state[0x1f0] == 1:
        selected = -1
    elif read(front, 0x70) != -1:
        selected = read(front, 0x70)
        write(front, 0x70, -1)
    elif all(profile[0x1596:0x15af]) and flags[0x24] == 0:
        selected = 110
        flags[0x24] = 1
    else:
        selected = messages[random.next() % 104]
    return selected, bytes(flags), bytes(front)


def result_statistics(state, profile, summary, result_flags):
    if len(state) != 4096 or len(profile) != 8192 or len(summary) != 90:
        raise ValueError('result boundary shape mismatch')
    stage, count = read(state, 0x1f4), read(state, 0x219, 'b')
    if not 1 <= count <= 3 or not 0 <= stage < count:
        raise ValueError('invalid result stage')
    out = bytearray(profile)

    def increment(offset):
        # The original truncates the addition through a halfword store before
        # clamping. 65535 + 1 therefore becomes zero, not 999.
        write(out, offset, min((read(out, offset, 'H')+1) & 65535, 999), 'H')

    total = (read(out, 0x30, 'I') + read(summary, 0x3e, 'h')) & 0xffffffff
    write(out, 0x30, min(total, 359999))
    if read(state, 0x21c+60*stage+0x38) == 1:
        increment(0x14)
    if any(read(summary, at, 'h') == 1 for at in range(0x40, 0x52, 2)):
        for source, target in ((0x42, 0x34), (0x4c, 0x36), (0x50, 0x38), (0x4e, 0x3a)):
            if read(summary, source, 'h') == 1:
                increment(target)
                break
    if result_flags & 1:
        increment(0x16)
        if out[0x3c] == 1:
            increment(0x40)
        else:
            write(out, 0x40, 1, 'H')
        if read(out, 0x40, 'H') >= read(out, 0x3e, 'H'):
            write(out, 0x3e, min(read(out, 0x40, 'H'), 999), 'H')
        out[0x3c] = 1
    else:
        out[0x3c] = 0
    return bytes(out)


def retain_health(state, profile, frontend, health, result_flags):
    """Original 81c28: transfer fight health to the selected campaign slot.

    The donor's 28-byte health record includes capacity, but the transfer keeps
    the profile's existing capacity. The live-record producer is not modeled.
    """
    if tuple(map(len, (state, profile, frontend, health))) != (4096, 8192, 4096, 28):
        raise ValueError('health boundary shape mismatch')
    if read(frontend, 0x28) == 2 or state[0x1f0] == 1:
        return bytes(profile)
    stage, count = read(state, 0x1f4), read(state, 0x219, 'b')
    if not 1 <= count <= 3 or not 0 <= stage < count:
        raise ValueError('invalid health-transfer stage')
    slot = 0
    if read(frontend, 0x18) < 68:
        actor = read(state, 0x224+60*stage, 'b')
        for index, identifier in enumerate(struct.unpack_from('<15b', profile, 0x1535)):
            if identifier == actor:
                slot = index+1
                break
    at = 0x8c+28*slot
    capacity = read(profile, at+4, 'f')
    current = read(health, 0, 'f')
    limbs = struct.unpack_from('<5f', health, 8)
    if capacity <= 0 or not all(math.isfinite(x) for x in (capacity, current, *limbs)):
        raise ValueError('requires finite health and positive campaign capacity')
    if not result_flags & 1:
        difficulty = frontend[0x80]
        if difficulty == 0:
            current, limbs = capacity, (50.,)*5
        else:
            multiplier = .5 if difficulty == 1 else f32(.3)
            # Original hard-mode constant is 0x41700001, not exactly 15.
            floor = 25. if difficulty == 1 else struct.unpack('<f', struct.pack('<I', 0x41700001))[0]
            current = max(current, f32(capacity*multiplier))
            limbs = tuple(max(value, floor) for value in limbs)
    out = bytearray(profile)
    write(out, at, current, 'f')
    struct.pack_into('<5f', out, at+8, *limbs)
    return bytes(out)
