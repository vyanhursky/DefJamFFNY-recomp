"""Independent model of the complete audited 134ad4 milestone/notification check.

Returned numbers belong to this routine's notification/dispatch domain, not
SE sequence IDs. Some original branches deliberately pass -1 to the unchecked
notification writer; preserve its adjacent-byte write instead of sanitizing it.
The caller owns UI dispatch, rewards and subsequent event selection.
"""
import struct


def milestone_notifications(state, profile):
    if len(state) != 4096 or len(profile) != 8192:
        raise ValueError('milestone boundary shape mismatch')
    out_state, out_profile = bytearray(state), bytearray(profile)
    selected = -1

    def finish(clear=False, record=False):
        if clear:
            out_state[0x1f8] = 0
        struct.pack_into('<i', out_state, 0x1fc, selected)
        if record:
            # Original30994 has no range check. -1 writes the final byte of
            # the preceding event-history array; its queue store is still -1.
            out_profile[0x1317+selected] = 1
            for index in range(171):
                at = 0x13c2+2*index
                if struct.unpack_from('<h', out_profile, at)[0] == -1:
                    struct.pack_into('<h', out_profile, at, selected)
                    break
        return selected, bytes(out_state), bytes(out_profile)

    if profile[0x46] == 0 or state[0x200] == 1:
        return finish(clear=True)
    fights = struct.unpack_from('<H', profile, 0x14)[0]
    current, previous = profile[0x44:0x46]

    def tier(value):
        return sum(value >= threshold for threshold in (21, 41, 61, 81))

    prior_tier, current_tier = tier(previous), tier(current)
    if prior_tier == 4:
        return finish(clear=True)
    if prior_tier != current_tier:
        if current_tier == 0:
            return finish(record=True)
        flag = (4, 3, 2, 1)[current_tier-1]
        if not profile[0x48+flag]:
            quotient = fights//8
            selected = ({0: 18, 1: 19, 2: 20, 3: 21, 4: 28}.get(quotient, -1)
                        if current_tier == 1 else
                        {1: 22, 2: 23, 3: 24, 4: 29}.get(quotient, -1)
                        if current_tier == 2 else
                        {2: 25, 3: 26, 4: 30}.get(quotient, -1)
                        if current_tier == 3 else 2)
            out_state[0x1f8] = 1
            out_profile[0x47], out_profile[0x48+flag] = 0, 1
        # The original treats return2 specially and skips notification30994.
        return finish(record=selected != 2)

    out_profile[0x47] = (profile[0x47]+1) & 255
    signed_count = struct.unpack_from('<b', out_profile, 0x47)[0]
    if fights % 8 or signed_count < 3 or current-previous == 8 or fights == 40:
        return finish(clear=True)
    flag = (8, 7, 6, 5)[current_tier]
    if profile[0x48+flag]:
        return finish(clear=True)
    out_state[0x1f8] = 1
    selected = ({8: 8, 16: 9, 24: 10, 32: 11}.get(fights, -1)
                if current_tier == 0 else
                {16: 12, 24: 13, 32: 14}.get(fights, -1)
                if current_tier == 1 else
                {24: 15, 32: 16}.get(fights, -1)
                if current_tier == 2 else
                {32: 17}.get(fights, -1))
    return finish(record=True)
