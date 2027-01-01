"""Bounded native result policies, retaining the real donor campaign profile.

Uses host combat, not a CAP/stat conversion. Health persistence is admitted only
when every permutation of the host limb record produces identical donor pages.
This does not translate score counters or implement the PSP frontend lifecycle.
"""
from dataclasses import replace
import hashlib
import itertools
import struct

from djtt_story import advance_story_pages
from djtt_story_capture import read_capture
from djtt_story_checkpoint import encode
from djtt_story_live_result import losing_statistics_input,winning_statistics_input
from djtt_story_milestones import milestone_notifications
from djtt_story_result import result_dialogue, retain_health, result_statistics
from djtt_story_rewards import apply_rewards, read, f32


def opening_loss(checkpoint, capture, tables):
    character,fights=_opening_configuration(checkpoint)
    return _complete_loss(checkpoint,capture,tables,character,fights)


def opening_win(checkpoint,capture,tables):
    """Opening Meca normal-KO win; authored rewards only, no summary credit.

    Retains the human native CAP and original donor profile independently.
    This does not enable winning earnings or later winning campaign events.
    """
    character,fights=_opening_configuration(checkpoint)
    if checkpoint.sequence!=1:raise ValueError('only the first opening win is supported')
    return _complete_result(checkpoint,capture,tables,character,fights,True)


def opening_cpu_win(checkpoint,capture,tables):
    """Separate competitive CPU opening control, never a human-win policy.

    Original native CPU initialization raises CAP capacity to 316.8. Mandatory
    donor full recovery makes persistence independent of that host capacity
    and limb order. Summary cash remains pending. Preserve earlier receipts.
    """
    character,fights=_opening_configuration(checkpoint)
    if checkpoint.sequence!=1:raise ValueError('CPU control requires the first opening event')
    done,receipt=_complete_result(checkpoint,capture,tables,character,fights,True,cpu_control=True)
    receipt.pop('final_health')
    receipt['limits']=['Actual competitive native CPU CAP/Meca control; NOT a human CAP win.',
        'Original CPU capacity316.8 retained; mandatory donor full recovery restores176. No general stat scaling.',
        'Authored rewards only; summary purse/score/bonus cash remains pending.']
    return done,receipt


def _opening_configuration(checkpoint):
    checkpoint.validate()
    if checkpoint.phase != 'awaiting_result' or checkpoint.sequence not in (1,1169):
        raise ValueError('requires an unconsumed opening-event checkpoint')
    first=checkpoint.sequence==1
    opponent,venue,character,fights=(40,6,74,0) if first else (38,4,53,1)
    s,p,f=checkpoint.state,checkpoint.profile,checkpoint.frontend
    if (s[0x219]!=1 or read(s,0x1f4)!=0 or read(s,0x21c)!=1
        or read(s,0x224,'b')!=-1 or s[0x228]!=opponent or s[0x22c]!=venue
        or s[0x234]!=(12 if first else 0) or read(s,0x254)!=1
        or read(s,0x308)!=1 or read(s,0x30c)!=int(first)
        or s[0x1f0]!=0 or p[0x46]!=1 or p[0xd]!=0
        or read(p,0x14,'H')!=fights or read(p,0x16,'H')!=0
        or struct.unpack_from('<3i',p,0x54)!=(0,-1,-1)
        or read(f,0x18)!=86 or read(f,8)!=0 or read(f,0x28)!=1 or f[0x80]!=1
        or read(p,0x90,'f')!=176):
        raise ValueError('unsupported opening campaign configuration')
    if not first and 'parent_checkpoint' not in checkpoint.sources:
        raise ValueError('second event requires a linked completed checkpoint')
    return character,fights


def offered_bless_loss(checkpoint,capture,tables):
    """Separate offered SE1170 loss policy; opening policies remain unchanged."""
    from djtt_story_health_carry import initialization_record
    initialization_record(checkpoint)
    p,f=checkpoint.profile,checkpoint.frontend
    if (checkpoint.state[0x1f0]!=0 or p[0x46]!=1 or p[0xd]!=0
        or read(f,8)!=0 or read(f,0x28)!=1 or f[0x80]!=1):
        raise ValueError('unsupported offered Bless campaign configuration')
    actors={a['slot']:a for a in read_capture(capture)['fighters']}
    if set(actors)!={0,1} or actors[0]['cpu'] or not actors[1]['cpu']:
        raise ValueError('offered Bless participant controls differ')
    return _complete_loss(checkpoint,capture,tables,38,2)


def _complete_loss(checkpoint,capture,tables,character,fights):
    return _complete_result(checkpoint,capture,tables,character,fights,False)


def _complete_result(checkpoint,capture,tables,character,fights,won,*,cpu_control=False):
    s,p,f=checkpoint.state,checkpoint.profile,checkpoint.frontend
    result=read_capture(capture)
    actors={a['slot']:a for a in result['fighters']}
    flags=int(won)
    summary=(winning_statistics_input if won else losing_statistics_input)(result)
    if (set(actors)!={0,1} or actors[0]['character']!=97
        or actors[1]['character']!=character or actors[0]['capacity']!=(f32(316.8)if cpu_control else 176)):
        raise ValueError('native actors differ from the retained CAP opening fixture')
    if won and (actors[0]['cpu']!=cpu_control or not actors[1]['cpu']):
        raise ValueError('opening win controls differ from the explicit human/CPU policy')
    # Exhaust the index uncertainty rather than asserting a cross-game limb
    # ordering. Only an invariant final persisted result can be accepted here.
    outputs=[]
    message,front=result_dialogue(s,f,flags)
    for limbs in itertools.permutations(actors[0]['limb_words']):
        health=struct.pack('<7I',*actors[0]['health_words'],*limbs)
        profile=retain_health(s,p,front,health,flags)
        profile=result_statistics(s,profile,summary,flags)
        status,state,profile=advance_story_pages(s,profile,flags)
        if status!=3: raise ValueError('opening event did not complete')
        notification,state,profile=milestone_notifications(state,profile)
        if notification!=-1: raise ValueError('unexpected opening milestone dispatch')
        outputs.append(apply_rewards(state,profile,checkpoint.unlocks,front,flags,tables))
    if any(value!=outputs[0] for value in outputs[1:]):
        raise ValueError('limb ordering affects persistence; conversion remains unqualified')
    state,profile,unlocks,front=outputs[0]
    if read(profile,0x14,'H')!=fights+1 or read(profile,0x16,'H')!=int(won):
        raise ValueError('opening result did not preserve expected fight/win counts')
    finished=replace(checkpoint,phase='complete',state=state,profile=profile,
                     unlocks=unlocks,frontend=front,receipts=(result['sha256'],))
    finished.validate()
    return finished,dict(message=message,capture_sha256=result['sha256'],limb_permutations=120,
        final_health=list(struct.unpack_from('<7f',profile,0x8c)),
        checkpoint_sha256=hashlib.sha256(encode(finished)).hexdigest(),
        limits=['Native DJFFNY CAP and combat; original donor profile retained separately.',
                'Win elapsed time and outcome only; summary earnings remain uncredited.' if won else
                'Loss elapsed time only; combat score counters are not translated.',
                'Permutation-invariant recovered health; no general limb-index mapping.'])
