"""Translate donor identity domains without treating PSP IDs as Xbox IDs.

Inputs come from the player's two dumps. Matching names/profiles establishes
declaration correspondence, not animation, stat, geometry or combat equivalence.
"""
from dataclasses import dataclass
import re


# Original PSP menu labels -> stored styles, at 2cf624 / 2cf6d8. This is
# a UI permutation, not a PSP-to-Xbox stored-style conversion. The original
# Xbox lookup agrees with donor profile names when stored style IDs are kept.
PSP_MENU_TO_STYLE = (1, 0, 4, 3, 2)


def declarations(data, root, item, fields):
    """Read only the first real root, excluding trailing example declarations.

    These game files are XML-like: an unescaped ampersand and a malformed
    display tag prohibit using a strict XML parser. Required scalar tags must
    nevertheless occur exactly once inside each bounded record.
    """
    text = data.decode('latin1')
    start = text.find('<' + root + '>')
    end = text.find('</' + root + '>', start)
    if start < 0 or end < start:
        raise ValueError('missing declaration root')
    blocks = re.findall('<' + item + '>(.*?)</' + item + '>', text[start:end], re.S)
    if not blocks:
        raise ValueError('empty declaration list')
    result = []
    for block in blocks:
        row = {}
        for name in fields:
            values = re.findall('<' + name + '>(.*?)</' + name + '>', block, re.S)
            if len(values) != 1:
                raise ValueError('missing or duplicate field: ' + name)
            row[name] = values[0].strip()
        result.append(row)
    return result


def host_styles(styles):
    """Translate labels only; duplicate-style DJTT profiles need new host data."""
    if len(styles) != 3 or not 0 <= styles[0] < 5 or any(not -1 <= x < 5 for x in styles[1:]):
        raise ValueError('invalid CAP style tuple')
    if styles[1] == -1 and styles[2] != -1:
        raise ValueError('third style without second')
    chosen = [x for x in styles if x != -1]
    if len(set(chosen)) != len(chosen):
        raise ValueError('donor repeated-style profile has no existing host equivalent')
    return tuple(styles)


@dataclass(frozen=True)
class FighterIdentity:
    donor_roster: int
    core: int
    model: str
    donor_name: str
    host_name: str
    host_frontend_id: int


@dataclass(frozen=True)
class VenueIdentity:
    donor_id: int
    donor_descriptor: int
    filename: str
    host_frontend_id: int | None
    host_descriptor_id: int | None


def fighter_identities(donor, host, roster_cores):
    if len(set(roster_cores)) != len(roster_cores):
        raise ValueError('duplicate donor roster core')
    out = []
    for roster, core in enumerate(roster_cores):
        matches = [r for r in donor if int(r['coreID']) - 1 == core and r['model'] not in ('NULL', 'EMPTY')]
        if len(matches) != 1:
            raise ValueError('missing or ambiguous donor fighter')
        source = matches[0]
        matches = [r for r in host if int(r['coreID']) - 1 == core and r['model'] == source['model']]
        if len(matches) != 1:
            raise ValueError('missing or ambiguous host fighter')
        target = matches[0]
        out.append(FighterIdentity(roster, core, source['model'], source['name'],
                                   target['name'], int(target['ID'])))
    return tuple(out)


def venue_identities(donor, host, descriptor_indices):
    out = []
    for identifier, index in enumerate(descriptor_indices):
        if not 0 <= index < len(donor):
            raise ValueError('venue descriptor outside real root')
        filename = donor[index]['filename']
        matches = [r for r in host if r['filename'] == filename]
        if len(matches) > 1:
            raise ValueError('ambiguous host venue filename')
        row = matches[0] if matches else None
        out.append(VenueIdentity(identifier, index, filename,
                                 int(row['feID']) if row else None,
                                 int(row['ID']) if row else None))
    return tuple(out)
