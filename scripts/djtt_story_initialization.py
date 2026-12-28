"""Independent reading of the donor profile and story constructors.

Default asset/name strings are supplied from the player's audited executable.
This is the state before character creation, not a ready-to-fight CAP profile.
"""
import struct

PROFILE_BYTES = 0x229ec
STRING_SLOTS = (4, 0x264, 0x26d, 0x294, 0x29d, 0x2f4, 0x2fd,
                0x334, 0x33d, 0x358, 0x361, 0x380, 0x389, 0x3a4,
                0x3ad, 0x3c8, 0x3d1, 0x3ec, 0x3f5, 0x410, 0x419,
                0x434, 0x43d, 0x45c, 0x465, 0x480, 0x489,
                *range(0x4f4, 0x4f4+9*17, 17))
SHORT_STRING_SLOTS = (4, 0x264, 0x294, 0x2f4, 0x334, 0x358, 0x380,
                      0x3a4, 0x3c8, 0x3ec, 0x410, 0x434, 0x45c, 0x480)


def initialize_profile(strings):
    if set(strings) != set(STRING_SLOTS):
        raise ValueError('requires every audited constructor string slot')
    out = bytearray(PROFILE_BYTES)
    for at, value in strings.items():
        if not isinstance(value, bytes) or b'\0' in value or len(value) > (8 if at in SHORT_STRING_SLOTS else 16):
            raise ValueError('invalid bounded constructor string')
        out[at:at+len(value)] = value
    def put(at, value, fmt='I'): struct.pack_into('<'+fmt, out, at, value)
    out[0x24] = 255
    out[0x46] = 1
    for at in (0x54, 0x58, 0x5c): put(at, -1, 'i')
    put(0x24c, 1)
    put(0x25c, 81, 'H')
    out[0x25e], out[0x25f] = 2, 1
    for at in (0x27e, 0x280, 0x281, 0x282, 0x283, 0x287, 0x288,
               0x2e3, 0x2e4, 0x2e5, 0x2e7, 0x328, 0x329): out[at] = 1
    put(0x590+81*2, 1 << 2, 'H')
    put(0x68a, 1, 'H')
    put(0x2ec, 25, 'H')
    put(0x6fa+25*2, 1, 'H')
    for at in (0x32c, 0x350, 0x378, 0x39c, 0x3c0, 0x3e4, 0x408, 0x42c, 0x454, 0x478, 0x4a0):
        put(at, -1, 'h')
    out[0x4c4:0x4cd] = b'\xff'*9
    for at in (0x922, 0x924, 0x926): put(at, 1, 'H')
    out[0x92a] = 1
    out[0xe21:0x1317] = b'\xff'*1270
    out[0x13c2:0x1518] = b'\xff'*342
    for at in range(0x94, 0xa8, 4): put(at, 50., 'f')
    out[0x15af:0x15d7] = b'\xff'*40
    return bytes(out)


def initialize_area(profile, area, groups):
    """Character-setup area setter and venue unlock routine, before style setup."""
    if len(profile) != PROFILE_BYTES or len(groups) != 5 or type(area) is not int or not 0 <= area < 5:
        raise ValueError('requires complete profile and a valid starting area')
    out = bytearray(profile)
    out[0xd] = area
    for index, (venue, base) in enumerate(groups[area].members):
        if index != groups[area].shop_index and base == 1:
            out[0x1518+venue] = 1
            if venue == 12: out[0x1518+13] = 1
    return bytes(out)


def choose_initial_style(profile, menu_index):
    """First-style confirmation and initial stats, before trainer UI transitions."""
    from djtt_story_identity import PSP_MENU_TO_STYLE
    from djtt_story_rewards import f32
    if len(profile) != PROFILE_BYTES or type(menu_index) is not int or not 0 <= menu_index < 5:
        raise ValueError('requires complete profile and first-style menu choice')
    if struct.unpack_from('<3i', profile, 0x54) != (-1, -1, -1):
        raise ValueError('initial style boundary requires an unstyled profile')
    style = PSP_MENU_TO_STYLE[menu_index]
    out = bytearray(profile)
    struct.pack_into('<i', out, 0x54, style)
    move = (47, 48, 56, 50, 51)[style]
    out[0x1544+move] = 2
    struct.pack_into('<4i', out, 0x7c, *([move]*4))
    out[0x60:0x7c] = bytes(28)
    stat = (0, 1, 3, 4, 2)[style]
    struct.pack_into('<i', out, 0x60+4*stat, 10)
    endurance = struct.unpack_from('<i', out, 0x70)[0]//10
    capacity = f32(f32(f32(endurance)*f32(12.8))+176.)
    struct.pack_into('<7f', out, 0x8c, capacity, capacity, *([50.]*5))
    return bytes(out)


def initialize_story(before):
    """The constructor clears its exact 0x324-byte object, preserving its tail."""
    if len(before) != 4096:
        raise ValueError('requires a complete story page')
    out = bytearray(before)
    out[:0x324] = bytes(0x324)
    def put(at, value, fmt='i'): struct.pack_into('<'+fmt, out, at, value)
    for at in range(0, 0x1e4, 4): put(at, -1)
    put(0x1ec, -1)
    out[0x210:0x212] = b'\xff\xff'
    out[0x219] = 1
    for base in range(0x21c, 0x2d0, 60):
        for at in (4, 0x14, 0x1c, 0x24, 0x28, 0x30): put(base+at, 1)
        out[base+8], out[base+12], out[base+16] = 255, 255, 1
        put(base+10, -1, 'h')
    out[0x2e4:0x2f0] = b'\xff'*12
    out[0x2fc:0x2fe] = b'\xff\xff'
    put(0x31c, -1)
    put(0x320, -1)
    return bytes(out)


def initialize_crew(profile, roster_cores, wpar_stats):
    """30d98: install the initial three crew IDs and their donor health.

    The caller supplies tables decoded from the user's executable/main data.
    This does not decide when the campaign should invoke the initializer.
    """
    from djtt_xbox_animation import f32
    if len(profile) < 8192 or len(roster_cores) != 68:
        raise ValueError('requires the campaign profile and full roster mapping')
    out = bytearray(profile)
    identifiers = (27, 46, 57)
    out[0x1535:0x1544] = bytes(identifiers)+b'\xff'*12
    for slot, identifier in enumerate(identifiers):
        core = roster_cores[identifier]
        if type(core) is not int or not 0 <= core < len(wpar_stats):
            raise ValueError('crew core outside WPAR table')
        endurance = wpar_stats[core][7] if core < 86 else 5
        capacity = f32(f32(f32(endurance)*f32(12.8))+176)
        struct.pack_into('<7f', out, 0xa8+28*slot, capacity, capacity, 50, 50, 50, 50, 50)
    return bytes(out)
