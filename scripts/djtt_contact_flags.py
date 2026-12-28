"""Typed contact-direction conversion; actor flags and state IDs stay distinct."""
import math


def direction_flags(angle):
    """Native918 and PSP10BC classifier outputs for one wrapped degree angle."""
    if not math.isfinite(angle) or not -180<=angle<=180:
        raise ValueError('finite wrapped contact angle required')
    absolute=abs(angle)
    native,donor=(8,1) if absolute<90 else (0,0)
    if absolute<45:tail=(0x20,4)
    elif absolute>135:tail=(0x10,2)
    elif angle<0:tail=(0x40,8)
    else:tail=(0x80,16)
    return native|tail[0],donor|tail[1]


def donor_direction(native):
    """Extract only the proven direction bits, never native91E state flags."""
    if type(native) is not int or not 0<=native<=0xffff:
        raise ValueError('native direction word required')
    bits=native&0xf8
    mapping={0x28:5,0x48:9,0x88:17,0x10:2,0x40:8,0x80:16}
    if bits not in mapping:raise ValueError('ambiguous native contact direction')
    return mapping[bits]


def counter_return(actor,flags):
    """PSP21FE10..21FE58; blocked accepted counter, no financial writer."""
    from djtt_story_rewards import read,write
    if len(actor)!=0x15f0 or flags not in (0x15,0x16):
        raise ValueError('only blocked normal counter return is qualified')
    out=bytearray(actor)
    # 21DE54 calls the original251B10: per-body hit cache, not score history.
    out[0xd7c:0xf88]=bytes(0x20c)
    write(out,0x24,read(out,0x24)+1)
    return bytes(out)


def qualified_contact_flags(state,flags):
    """Get-up initializes only a halfword; old upper20000 can be absent.

    Both native and PSP return accounting tests the low halfword. Keep other
    upper flags outside the qualified family instead of dropping them.
    """
    if flags&0xffff not in (0xd,0xe,0x15,0x16):return False
    upper=flags&0xffff0000
    return upper in (0,0x20000) if state==71 else upper==0x20000
