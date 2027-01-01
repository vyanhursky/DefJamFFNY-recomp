"""Independent mode-1 EVT condition semantics, with offset-based profile names.

These adapters cover the mode-1 candidate selector and its predicates.
Sequence loading, fight setup, rewards and campaign saves are separate boundaries.
"""
from dataclasses import dataclass
import struct

from djtt_xbox_animation import f32

CONDITION_BYTES = 68
PREDICATES = (0x1315ac, 0x131640, 0x131700, 0x131780, 0x1325e8,
              0x1318b0, 0x131a38, 0x131bc8, 0x131cb8, 0x131dbc,
              0x131e9c, 0x131f9c, 0x13209c, 0x1321ac, 0x132318,
              0x1323c4, 0x1324bc, 0x132634, 0x1326c4)


@dataclass(frozen=True)
class ConditionGroup:
    shop_index: int
    members: tuple  # (venue ID / profile+0x1518 index, BASE tag boolean)


@dataclass(frozen=True)
class ConditionState:
    value_44: int
    value_46: int
    value_0d: int
    value_14: int
    value_16: int
    value_24: int
    value_18: int
    value_28: int
    completed: tuple
    results: tuple
    flags_1317: tuple
    flags_1518: tuple
    equipped_ids: tuple
    groups: tuple


def i8(data, offset):
    return struct.unpack_from('<b', data, offset)[0]


def i16(data, offset):
    return struct.unpack_from('<h', data, offset)[0]


def i32(data, offset):
    return struct.unpack_from('<i', data, offset)[0]


def condition_table(data):
    if not data or len(data) % CONDITION_BYTES or len(data) > 340*CONDITION_BYTES:
        raise ValueError('EVT table requires 1..340 complete 68-byte rows')
    rows = [data[at:at+CONDITION_BYTES] for at in range(0, len(data), CONDITION_BYTES)]
    for row in rows:
        for offset, low, high, reader in ((4, -1, 1269, i16), (8, -1, 512, i16),
                (10, -1, 4, i8), (13, -1, 28, i8), (14, -1, 28, i8),
                (17, -1, 28, i8), (18, -1, 28, i8), (64, -1, 28, i8),
                (65, -1, 4, i8), (66, 0, 1269, i16)):
            if not low <= reader(row, offset) <= high:
                raise ValueError(f'unsupported EVT index at +{offset:#x}')
        if i32(row, 60) != 0 and i8(row, 64) == -1 and i8(row, 65) == -1:
            raise ValueError('automatic event requires a direct venue or area')
    return rows


def compare(value, threshold, mode):
    return value == threshold if mode == 0 else value < threshold if mode == 1 else value >= threshold


def condition_flags(row, state, random_value):
    """Evaluate all 19 predicates independently, regardless of short-circuiting.

    random_value is the original RNG's nonnegative integer result, before %100.
    Testing every predicate consumes a synthetic draw; campaign selection must
    only consume the draw if execution actually reaches that predicate.
    """
    if len(row) != CONDITION_BYTES or len(state.groups) != 5 or len(state.flags_1518) != 29:
        raise ValueError('condition/state shape mismatch')
    if not 0 <= random_value <= 0x7fffffff:
        raise ValueError('RNG result must be unsigned 31-bit')
    b, h, w = lambda at: i8(row, at), lambda at: i16(row, at), lambda at: i32(row, at)
    out = []
    out.append(b(0) <= state.value_44 <= b(1))
    out.append(b(2) == -1 or state.value_46 == (1 if b(2) == 0 else 0))
    out.append(b(3) == -1 or state.value_0d == b(3))
    prerequisite = h(4)
    out.append(prerequisite == -1 or (state.completed[prerequisite] == 1
        and (b(6) == -1 or state.results[prerequisite] == (1 if b(6) == 1 else 0))))
    out.append(h(8) == -1 or state.flags_1317[h(8)] != 0)
    group = b(10)
    out.append(group == -1 or any(index != state.groups[group].shop_index and flag != 0
        and state.flags_1518[identifier] == 0
        for index, (identifier, flag) in enumerate(state.groups[group].members)))
    complete_groups = sum(all(index == group.shop_index or flag != 1 or state.flags_1518[identifier] != 0
        for index, (identifier, flag) in enumerate(group.members)) for group in state.groups)
    out.append(b(11) == -1 or compare(complete_groups, b(11), b(12)))
    out.append(b(13) == -1 or (state.flags_1518[b(13)] == 1
        and (b(14) == -1 or state.flags_1518[b(14)] == 1)))
    count = sum(value == 1 for value in state.flags_1518)
    out.append(b(15) == -1 or (count < b(15) if b(16) == 1 else count >= b(15)))
    out.append(b(17) == -1 or (state.flags_1518[b(17)] == 0
        and (b(18) == -1 or state.flags_1518[b(18)] == 0)))
    out.append(b(22) == -1 or compare(state.value_14, h(20), b(22)))
    out.append(b(26) == -1 or compare(state.value_16, h(24), b(26)))
    out.append(b(30) == -1 or compare(state.value_14-state.value_16, h(28), b(30)))
    ratio = f32(f32(f32(state.value_16)*100)/f32(state.value_14)) if state.value_14 else 0.
    out.append(b(32) == -1 or compare(int(ratio) if b(32) == 0 else ratio, b(31), b(32)))
    out.append(b(33) == -1 or ((state.value_24 == -1) if b(33) == 0 else (state.value_24 != -1)))
    out.append(w(36) == -1 or compare(state.value_18, w(36), b(40)))
    out.append(random_value % 100 <= b(56))
    # Preserve the original's unusual second comparator read at +40, not +48.
    out.append(w(44) == -1 or (state.value_28 == w(44) if b(48) == 0
        else state.value_28 < w(44) if b(40) == 1 else state.value_28 >= w(44)))
    out.append(w(52) != 1 or any(identifier != -1 for identifier in state.equipped_ids))
    return tuple(map(bool, out))


def venue_groups(data):
    """Read the game's tag-delimited venue file, which is not strict XML.

    The audited file contains an unescaped ampersand. Its original tokenizer
    treats tag bodies as literal text; only numeric fields are needed here.
    """
    import re
    text = data.decode('ascii')
    areas = re.findall(r'<AREA>(.*?)</AREA>', text, re.S)
    if len(areas) != 5:
        raise ValueError('expected five venue areas')
    groups = []
    for area in areas:
        def values(tag):
            return [int(value.strip()) for value in re.findall(r'<'+tag+r'>(.*?)</'+tag+r'>', area, re.S)]
        count, shop = values('COUNT'), values('SHOPINDEX')
        identifiers, flags = values('ID'), values('BASE')
        if len(count) != 1 or len(shop) != 1 or not 1 <= count[0] <= 7 or not 0 <= shop[0] < count[0]:
            raise ValueError('unsupported venue-area shape')
        if len(identifiers) != count[0] or len(flags) != count[0] or any(not 0 <= v < 29 for v in identifiers):
            raise ValueError('venue member count/identifier mismatch')
        groups.append(ConditionGroup(shop[0], tuple(zip(identifiers, map(lambda value: int(value != 0), flags)))))
    return tuple(groups)


class ConditionRandom:
    """The bounded additive RNG state used by the original-code fixture.

    This expresses one RNG step, not the game's seed/initialization contract.
    """
    def __init__(self, words, front=1, rear=3):
        if not 0 <= front < len(words) or not 0 <= rear < len(words) or front == rear:
            raise ValueError('RNG pointers must be distinct valid indices')
        if any(not 0 <= word <= 0xffffffff for word in words):
            raise ValueError('RNG state requires unsigned 32-bit words')
        self.words, self.front, self.rear, self.draws = list(words), front, rear, 0

    def next(self):
        self.words[self.front] = (self.words[self.front]+self.words[self.rear]) & 0xffffffff
        value = self.words[self.front] >> 1
        self.front += 1
        if self.front >= len(self.words):
            self.front = 0
            self.rear += 1
        else:
            self.rear += 1
            if self.rear >= len(self.words):
                self.rear = 0
        self.draws += 1
        return value


def select_conditions(rows, state, random, current_sequence, excluded_venues=(-1, -1)):
    """Independent 0x133b64 selection, including early exits and RNG order.

    Returned IDs still need SE loading, eligibility UI and host fight mapping.
    A bootstrap selection deliberately leaves existing candidate arrays intact.
    """
    if not 1 <= len(rows) <= 340:
        raise ValueError('selector requires 1..340 rows')
    if current_sequence == -1 and state.completed[0] == 0:
        return dict(sequence_id=0, automatic=True, reset_candidates=False, candidates=[], venues=[])
    result = dict(sequence_id=current_sequence, automatic=False, reset_candidates=True,
                  candidates=[-1]*15, venues=[[-1]*7 for _ in range(15)])
    if state.value_46 == 1 and state.value_14 in (20, 21):
        result['candidates'][0] = state.value_0d+(6 if state.value_14 == 20 else 11)
        result['venues'][0][0] = 4
        return result
    def eligible_venues(row, automatic):
        direct, area = i8(row, 64), i8(row, 65)
        if direct != -1:
            return [direct]
        if area == -1 and not automatic:
            return []
        group = state.groups[area]
        return [identifier for index, (identifier, flag) in enumerate(group.members)
                if index != group.shop_index and flag == 1 and (automatic or identifier not in excluded_venues)]
    candidate = 0
    for row in [*rows, *([bytes(68)]*(340-len(rows)))]:
        sequence = i16(row, 66)
        if state.completed[sequence] == 1:
            continue
        flags = condition_flags(row, state, 0)
        if not all(flags[:16]):
            continue
        if random.next() % 100 > i8(row, 56) or not all(flags[17:]):
            continue
        automatic = i32(row, 60) != 0
        if automatic:
            result['sequence_id'], result['automatic'] = sequence, True
            result['venues'][0][:len(eligible_venues(row, True))] = eligible_venues(row, True)
            break
        result['candidates'][candidate] = sequence
        venues = eligible_venues(row, False)
        result['venues'][candidate][:len(venues)] = venues
        candidate += 1
        if candidate == 15:
            break
    return result
