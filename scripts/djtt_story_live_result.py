"""PSP result-record prefix; inputs are donor fields, never host actor bytes.

The routine's later timers, effects and match-state flags are not represented.
The summary model covers the writes performed at result recording, preserving
the combat counters already present in the supplied 180-byte summary.
"""
import math
import struct
from djtt_story_rewards import read, write, f32


def produce_result(actors, summary, clock, winner, code):
    if len(actors) != 2 or any(len(actor) != 0x15f0 for actor in actors) or len(summary) != 180:
        raise ValueError('requires two donor actors and two 90-byte summaries')
    if winner not in (0, 1) or not 0 <= code <= 65535 or len(clock) != 2:
        raise ValueError('invalid result inputs')
    if any(not 0 <= value <= 0x7fffffff for value in clock) or clock[1] >= 60:
        raise ValueError('invalid clock')
    out = [bytearray(actor) for actor in actors]
    stats, health = bytearray(summary), bytearray(56)
    for index, actor in enumerate(out):
        if read(actor, 0x18) != index:
            raise ValueError('donor slot mismatch')
        flags = read(actor, 0x10d2, 'H') & ~0x200
        write(actor, 0x10d2, flags | (0x200 if index == winner else 0x400), 'H')
        current, capacity = struct.unpack_from('<2f', actor, 0xb9c)
        value = read(actor, 0x1064, 'f')
        if not all(map(math.isfinite, (current, capacity, value))) or capacity <= 0:
            raise ValueError('finite health/stat and positive capacity required')
        percent = f32(f32(current/capacity)*100)
        if not -(1 << 31) <= percent < (1 << 31) or not -(1 << 31) <= value < (1 << 31):
            raise ValueError('float conversion outside signed word')
        write(stats, 90*index+0x38, math.trunc(percent), 'H')
        write(stats, 90*index+0x3c, math.trunc(value), 'H')
        write(stats, 90*index+0x3e, (clock[0]*60+clock[1]) & 0xffffffff, 'H')
        health[28*index:28*index+8] = actor[0xb9c:0xba4]
        health[28*index+8:28*(index+1)] = actor[0xf8c:0xfa0]
    defeated = out[winner ^ 1]
    reason = read(defeated, 0xc14)
    method = None
    if code & 8: method = 0x21
    elif code & 0x100:
        if not code & 0x1000: method = 0x28
    elif code & 0x20:
        method = (0x24 if reason == 0x7b else 0x23 if 0x15 <= reason < 0x1f else
                  0x22 if reason == 0x2720 else 0x20)
    elif code & 0x200: method = 0x26
    elif code & 0x80: method = 0x25
    elif code & 0x400: method = 0x27
    if method is not None: write(stats, 90*winner+2*method, 1, 'H')
    record = struct.pack('<4I2H', *clock, read(defeated, 0xc10, 'I'),
                         read(defeated, 0xc14, 'I'), (1 << winner) | (0x10 << (winner ^ 1)), code)
    return tuple(map(bytes, out)), bytes(stats), bytes(health), record


def losing_statistics_input(capture, player_slot=0):
    """Minimal projection used by 15b0a4, for a first, two-player host loss.

    Other summary counters are intentionally not translated. A losing actor
    receives no method flag from the PSP result prefix. Prior match-result
    events, wins, draws, time-up and other host modes require separate mapping.
    """
    actors = {actor['slot']: actor for actor in capture['fighters']}
    if (capture['match_type'] != 5 or capture['code'] != 33 or set(actors) != {0, 1}
            or player_slot not in (0, 1) or capture['losers'] != 1 << player_slot
            or capture['winners'] != 1 << (player_slot ^ 1) or actors[player_slot]['health'] != 0):
        raise ValueError('requires the qualified normal one-on-one health-zero loss')
    seconds = capture['clock'][0]*60+capture['clock'][1]
    if not 0 <= seconds <= 32767:
        raise ValueError('elapsed time outside positive donor summary halfword')
    summary = bytearray(90)
    write(summary, 0x3e, seconds, 'H')
    return bytes(summary)


def winning_statistics_input(capture, player_slot=0):
    """Projection for 15b0a4 after a first normal one-on-one KO win.

    This is not a complete PSP summary. For result code33, every donor defeat
    class selects one of offsets40/44/46/48; none contributes to the four method
    counters consumed by 15b0a4. Its profile output therefore needs only elapsed
    time and the separately supplied winning bit. Prior result events and other
    victory codes are excluded. No host attack-class ID is copied to the donor.
    """
    actors = {actor['slot']: actor for actor in capture['fighters']}
    if (capture['match_type'] != 5 or capture['code'] != 33 or set(actors) != {0, 1}
            or player_slot not in (0, 1) or capture['winners'] != 1 << player_slot
            or capture['losers'] != 1 << (player_slot ^ 1)
            or actors[player_slot ^ 1]['health'] != 0 or actors[player_slot]['health'] <= 0):
        raise ValueError('requires the qualified first normal one-on-one KO win')
    seconds = capture['clock'][0]*60+capture['clock'][1]
    if not 0 <= seconds <= 32767:
        raise ValueError('elapsed time outside positive donor summary halfword')
    summary = bytearray(90)
    write(summary, 0x3e, seconds, 'H')
    return bytes(summary)
