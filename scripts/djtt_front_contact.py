"""Typed inputs for the separately qualified normal front-get-up policy."""


def transient_predicates(native):
    """Only three shared phase predicates; unrelated flags are not copied.

    Native20/40/80 are PSP08/10/20. Original down-phase writers and the
    conditional get-up window writer establish these individual correspondences.
    """
    if type(native) is not int or not 0<=native<=0xffff:
        raise ValueError('native transient flag halfword required')
    return (native&0xe0)>>2


def normal_contact_type(state,kind):
    """Original caller arguments, not a bitwise copy of the type word."""
    values={(69,1):1,(71,8):16}
    if (state,kind) not in values:raise ValueError('unsupported normal contact type')
    return values[state,kind]


def front_hit(direction,kind,transient):
    """Original PSP222C80 predicate on its post-damage target fields."""
    return bool(direction&1) and not kind&0x10020 and not transient&0x38
