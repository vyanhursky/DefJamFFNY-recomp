"""Donor message eligibility and profile notification queue, separate from UI."""
from djtt_story_conditions import ConditionState, condition_flags, i8, i16, i32
from djtt_story_rewards import read, write

MESSAGE_BYTES = 48


def notification_table(data):
    if not data or len(data) % MESSAGE_BYTES or len(data) > 128*MESSAGE_BYTES:
        raise ValueError('MSG table requires 1..128 complete 48-byte rows')
    rows = [data[at:at+MESSAGE_BYTES] for at in range(0, len(data), MESSAGE_BYTES)]
    for row in rows:
        for offset, low, high, reader in ((4, -1, 1269, i16), (7, -1, 4, i8),
                (10, -1, 28, i8), (11, -1, 28, i8), (14, -1, 28, i8),
                (15, -1, 28, i8), (46, 0, 170, i16)):
            if not low <= reader(row, offset) <= high:
                raise ValueError(f'unsupported MSG index at +{offset:#x}')
    return rows


def profile_conditions(profile, groups):
    return ConditionState(profile[0x44], profile[0x46], profile[0xd], read(profile, 0x14, 'H'),
        read(profile, 0x16, 'H'), read(profile, 0x24, 'b'), read(profile, 0x18), read(profile, 0x28),
        tuple(profile[0x92b:0xe21]), tuple(profile[0xe21:0x1317]), tuple(profile[0x1317:0x1518]),
        tuple(profile[0x1518:0x1535]), tuple(read(profile, at, 'h') for at in (0x408, 0x42c, 0x454, 0x478, 0x4a0)), groups)


def notification_flags(row, condition, level, random_value):
    """Mode-zero predicates, including its distinct field-24 and level tests."""
    if len(row) != MESSAGE_BYTES: raise ValueError('requires a 48-byte MSG row')
    projected = bytearray(68)
    projected[:7] = row[:7]
    write(projected, 8, -1, 'h')
    projected[10:19] = row[7:16]
    projected[20:34] = row[16:30]
    projected[36:41] = row[32:37]
    projected[56] = row[37]
    write(projected, 44, -1)
    flags = list(condition_flags(projected, condition, random_value))
    flags[14] = i8(row, 29) == -1 or condition.value_24 == i8(row, 29)
    # 132554 branches on the threshold itself ==1 in the non-equality path,
    # not on the comparator byte. Preserve the executable's behavior.
    threshold, mode = i8(row, 44), i8(row, 45)
    level_ok = threshold == -1 or (level == threshold if mode == 0
        else level < threshold if threshold == 1 else level >= threshold)
    return tuple(flags[:4]+flags[5:17]+[level_ok])


def set_notification(profile, identifier, value):
    if not 0 <= identifier < 171 or not 0 <= value <= 255:
        raise ValueError('notification ID/value out of bounds')
    profile[0x1317+identifier] = value
    if value in (1, 2):
        for index in range(171):
            at = 0x13c2+2*index
            if read(profile, at, 'h') == -1:
                write(profile, at, identifier, 'h')
                break


def update_notifications(state, profile, table, groups, random):
    """Complete 1345d8 result with caller-provided MSG data and RNG state.

    Returns full story/profile pages. Resource loading and message presentation
    are not included. The caller owns ordering relative to event selection.
    """
    rows = notification_table(table)
    rows += [bytes(MESSAGE_BYTES)]*(128-len(rows))  # original zeroed allocation
    if len(state) != 4096 or len(profile) != 8192:
        raise ValueError('unexpected research page shape')
    state, profile = bytearray(state), bytearray(profile)
    write(state, 0x1ec, -1)
    condition = profile_conditions(profile, groups)
    if condition.value_46 == 1 and condition.value_14 in (20, 21):
        identifier = 4 if condition.value_14 == 20 else 5
        if profile[0x1317+identifier]: return bytes(state), bytes(profile)
        write(state, 0x1ec, identifier)
        set_notification(profile, identifier, 2)
        if identifier == 5:
            for row in rows:
                identifier = i16(row, 46)
                if (not profile[0x1317+identifier] and 111 <= identifier < 148
                        and notification_flags(row, condition, profile[0x92a], 0)[-1]):
                    set_notification(profile, identifier, 1)
        return bytes(state), bytes(profile)
    category_seen = False
    for row in rows:
        identifier = i16(row, 46)
        if profile[0x1317+identifier]: continue
        flags = notification_flags(row, condition, profile[0x92a], 0)
        if not all(flags[:15]): continue
        if random.next() % 100 > i8(row, 37) or not flags[-1]: continue
        if 90 <= identifier < 102:
            if category_seen: continue
            category_seen = True
        if i32(row, 40):
            write(state, 0x1ec, identifier)
            set_notification(profile, identifier, 2)
        elif not profile[0x1317+identifier]:
            set_notification(profile, identifier, 1)
    if condition.value_46 == 1 and (condition.value_14 == 40 or condition.value_44 == 100):
        write(state, 0x1ec, 7)
        if not profile[0x131e]: set_notification(profile, 7, 2)
    return bytes(state), bytes(profile)
