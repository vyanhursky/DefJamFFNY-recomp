"""Bounded tutorial flag transfers and success marking; no campaign exit policy."""
import struct

TUTORIAL_BYTES = 0x9cdc
LEARNING_START = 0x1596
FLAG_OFFSETS = tuple((0x4518 if i < 11 else 0x6a99 if i < 17 else 0x9c9b) + i for i in range(25))


def transfer_flags(profile, tutorial, *, into_profile):
    if len(profile) < LEARNING_START + 25 or len(tutorial) != TUTORIAL_BYTES:
        raise ValueError('requires learning profile fields and complete tutorial object')
    p, t = bytearray(profile), bytearray(tutorial)
    if into_profile:
        p[LEARNING_START:LEARNING_START+25] = bytes(t[i] for i in FLAG_OFFSETS)
    else:
        values = p[LEARNING_START:LEARNING_START+25]
        for offset, value in zip(FLAG_OFFSETS, values):
            t[offset] = value
        # The original adds to the existing counter; it does not reset it.
        count = struct.unpack_from('<I', t, 0x38)[0]
        struct.pack_into('<I', t, 0x38, (count + values.count(1)) & 0xffffffff)
    return bytes(p), bytes(t)


def complete_lesson(tutorial, lesson_id):
    """10437c: one-based success marking, including original counter wrap."""
    if len(tutorial) != TUTORIAL_BYTES or type(lesson_id) is not int or not -(1 << 31) <= lesson_id < (1 << 31):
        raise ValueError('requires complete tutorial object and signed 32-bit lesson ID')
    out = bytearray(tutorial)
    if 1 <= lesson_id <= 25:
        at = FLAG_OFFSETS[lesson_id-1]
        if out[at] != 1:
            out[at] = 1
            count = struct.unpack_from('<I', out, 0x38)[0]
            struct.pack_into('<I', out, 0x38, (count+1) & 0xffffffff)
    return bytes(out)
