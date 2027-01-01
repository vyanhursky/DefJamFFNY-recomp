"""Read private DJR1 evidence; this does not manufacture donor result records."""
import hashlib
import math
import struct


def read_capture(data):
    if len(data) != 20416:
        raise ValueError('DJR1 result must be exactly 20416 bytes')
    header = struct.unpack_from('<16I', data)
    if header[:8] != (0x31524a44, 1, 64, 0x3b8f00, 0x3e0, 0x3b92e0, 0x12e8, 4):
        raise ValueError('unsupported DJR1 header')
    code, wins, losses, low, high, match, minutes, seconds = header[8:]
    if not code & 1 or code > 65535 or not (low or high):
        raise ValueError('requires a decisive result after fight start')
    if (wins | losses) & ~15 or wins & losses or not wins or not losses:
        raise ValueError('requires disjoint nonempty result masks')
    if seconds >= 60:
        raise ValueError('invalid match clock')
    globals_ = data[64:64+0x3e0]
    if tuple(struct.unpack_from('<I', globals_, at)[0] for at in (0x184, 0x130, 0x134)) != (match, minutes, seconds):
        raise ValueError('header disagrees with captured globals')
    fighters = []
    for slot in range(4):
        raw = data[64+0x3e0+slot*0x12e8:64+0x3e0+(slot+1)*0x12e8]
        index = struct.unpack_from('<I', raw, 0x28)[0]
        if index == 0xffffffff:
            if (wins | losses) & (1 << slot):
                raise ValueError('result names an inactive fighter')
            continue
        if index != slot:
            raise ValueError('fighter slot mismatch')
        health = struct.unpack_from('<2f', raw, 0x350)
        limbs = struct.unpack_from('<5f', raw, 0x820)
        if health[1] <= 0 or not all(map(math.isfinite, (*health, *limbs))):
            raise ValueError('requires finite health and positive capacity')
        fighters.append(dict(slot=slot, character=struct.unpack_from('<I', raw, 0x2c)[0],
                             state=struct.unpack_from('<I', raw, 0x30)[0],
                             cpu=bool(raw[0x937] & 1), health=health[0], capacity=health[1],
                             limb_values=list(limbs),
                             health_words=list(struct.unpack_from('<2I', raw, 0x350)),
                             limb_words=list(struct.unpack_from('<5I', raw, 0x820)),
                             native_score=struct.unpack_from('<i', raw, 0x480)[0],
                             won=bool(wins & (1 << slot)), lost=bool(losses & (1 << slot))))
    return dict(sha256=hashlib.sha256(data).hexdigest(), code=code, step=low+(high << 32),
                match_type=match, clock=[minutes, seconds], winners=wins, losers=losses,
                fighters=fighters,
                limits=['Host-domain result, combat score and raw limb values only.',
                        'No PSP summary, limb-index translation, reward or campaign write.'])
