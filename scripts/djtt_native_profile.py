"""Bind an observed native CAP profile to the selected campaign character.

This reads the original in-memory entry snapshot; it does not copy cosmetic
bytes, change a character, migrate native saves or claim rendered appearance.
"""
from pathlib import Path
from campaign_slots import binding
from djtt_story_campaign import digest

POLICY='djtt-bound-native-cap-profile-1'
POLICY_HASH=digest(POLICY.encode('ascii'))


def check_arguments(args,who):
    who=binding(who)
    asked=getattr(args,'native_profile_index',None)
    if type(asked)is not int or asked!=who['native_profile_index']:
        raise ValueError('native launch arguments select another bound CAP profile')
    return who['native_profile_index']


def entry(root,who):
    who=binding(who);path=Path(root)/'native-appearance-0000-entry-profile.bin'
    raw=path.read_bytes()
    if len(raw)!=0x5950:raise ValueError('native selected-profile entry snapshot is incomplete')
    name=raw[0xc:0x1c].split(b'\0',1)[0].decode('ascii')
    if name!=who['name']:raise ValueError('native entry loaded another character at the selected profile index')
    if raw[8]not in(0,1):raise ValueError('native entry profile loaded-cache flag is outside its domain')
    return dict(policy=POLICY,policy_sha256=POLICY_HASH,profile=who['native_profile_index'],
        name=name,native_profile_id=who['native_profile_id'],profile_body_sha256=digest(raw[0xc:]),
        snapshot_sha256=digest(raw),loaded_cache=raw[8],rendered_appearance_qualified=False)


def require_qualified_battle(who,*,human,qa_fights):
    """Only VY2/index2 has the current core97/176HP combat contract.

    Other indices can be physically bound at Crib entry, but must qualify their
    original CAP core/health before being exposed as playable app sessions.
    """
    who=binding(who)
    if who['native_profile_index']!=2 and(human or qa_fights!=0):
        raise ValueError('this native profile is entry-only: its original CAP core/health battle contract is not qualified; use profile2 for combat')
