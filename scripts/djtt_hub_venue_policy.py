"""Read the original executable's two random-area venue exclusions.

These filter area-generated fight venues. Direct/mandatory authored venues keep
original selector behavior. Existing controlled experiments remain opt-in data.
"""
from io import BytesIO
from pathlib import Path
import struct
from djtt_move_probe import BOOT_SHA
from djtt_story_campaign import digest

POLICY='djtt-original-hub-venue-exclusions-1'
RVA=0x2d1690
SOURCE_MARKER='hub_venue_policy'
POLICY_HASH=digest(POLICY.encode('ascii'))


def source_exclusions(elf):
    raw=Path(elf).read_bytes()
    if digest(raw)!=BOOT_SHA:raise ValueError('hub venue policy requires the audited PSP executable')
    from elftools.elf.elffile import ELFFile
    segments=[s for s in ELFFile(BytesIO(raw)).iter_segments()if s['p_type']=='PT_LOAD']
    if len(segments)!=2 or segments[0]['p_vaddr']!=0 or RVA+8>len(segments[0].data()):raise ValueError('source venue-exclusion extent differs')
    selected=segments[0].data()[RVA:RVA+8];values=struct.unpack('<2i',selected)
    if len(set(values))!=2 or any(not 0<=v<29 for v in values):raise ValueError('source venue-exclusion identity differs')
    return values,dict(policy=POLICY,boot_sha256=BOOT_SHA,rva=RVA,values=list(values),source_words_sha256=digest(selected),scope='Area-generated venues only; direct authored venues retain source behavior.')


def require_saved_policy(checkpoint,enabled):
    value=checkpoint.sources.get(SOURCE_MARKER)
    if value is not None and(value!=POLICY_HASH or not enabled):
        raise ValueError('saved original-venue checkpoint requires its matching hub policy before launch or replay')
