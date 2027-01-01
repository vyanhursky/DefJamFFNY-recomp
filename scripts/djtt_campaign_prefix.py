"""Recover already completed fights before an unqualified native result.

The failed session is immutable. Recovery replays its completed prefix and
confirmed UI, exports the next unconsumed checkpoint separately, and never
settles or translates the blocked result. Engine faults cannot use this path.
"""
import json
from djtt_animation import private_output
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_capture import read_capture
from djtt_story_checkpoint import encode

POLICY='djtt-restored-blocked-result-prefix-1'


def recovery_report(root,saved,configuration):
    """Validate the narrow failure class; make an in-memory audit view only."""
    events=saved.get('events',[])
    if (not configuration.get('full_campaign') or configuration.get('mode') not in ('human-playtest','passive-chain')
            or not events or not saved.get('save_ok') or saved.get('runtime_faults')
            or saved.get('campaign_committed') or saved.get('pending_action') is not None
            or saved.get('stop_reason') is not None):
        raise ValueError('blocked-prefix recovery requires restored completed fights and no runtime or pending-UI fault')
    serial=len(events)+1;ipc=root/'session'
    expected={f'match-{n:04d}-result.bin'for n in range(1,serial+1)}
    summaries={f'match-{n:04d}-summary.bin'for n in range(1,serial)}
    if ({p.name for p in ipc.glob('match-*-result.bin')}!=expected
            or {p.name for p in ipc.glob('match-*-summary.bin')}!=summaries
            or [e.get('number')for e in events]!=list(range(1,serial))
            or {str(n)for n in saved.get('initializations',{})}!={str(n)for n in range(1,serial+1)}):
        raise ValueError('blocked-prefix capture frontier differs')
    raw=(ipc/f'match-{serial:04d}-result.bin').read_bytes();actual=read_capture(raw)
    from djtt_campaign_prototype_services import prototype_result
    try:prototype_result(raw,mapped_limbs=configuration.get('mapped_limbs',False))
    except ValueError as error:
        expected_error=f'ValueError: {error}'
    else:raise ValueError('a qualified result must use ordinary settlement, not prefix recovery')
    if (saved.get('verification_error')!=expected_error
            or actual['sha256']in {e['capture_sha256']for e in events}):
        raise ValueError('blocked-prefix error/result binding differs')
    return {**saved,'verification_error':None,'stop_reason':'blocked-result-uncredited'}


def recover_prefix(root,args):
    """Audit before writing a separate, explicitly limited recovery package."""
    from djtt_campaign_prototype_native import session_candidate,audit_session
    target=getattr(args,'recovery_output',None)
    if target is None:raise ValueError('blocked-prefix recovery requires a new recovery-output directory')
    target=private_output(target)
    if target.exists()or target.resolve()==root.resolve():raise ValueError('recovery output must be new; failed evidence is immutable')
    config,report,journal=session_candidate(root,recover_blocked=True)
    boundary=[]
    audit=audit_session(root,args,candidate=journal,checkpoint_out=boundary,_recover_blocked=True)
    cp=boundary[0];serial=len(report['events'])+1
    if (cp.phase!='awaiting_result' or encode(cp)!=(root/f'provisional/{serial:04d}-before.json').read_bytes()):
        raise ValueError('recovery must reproduce the existing unconsumed next-fight checkpoint')
    result=root/f'session/match-{serial:04d}-result.bin';actual=read_capture(result.read_bytes())
    receipt=dict(schema=POLICY,failed_session=str(root.resolve()),
        source_session_sha256=digest((root/'session.json').read_bytes()),
        source_configuration_sha256=digest((root/'configuration.json').read_bytes()),
        prefix_journal_sha256=digest(json_bytes(journal)),checkpoint_sha256=digest(encode(cp)),
        completed_fights=len(report['events']),confirmed_actions=len(report.get('actions',[])),
        blocked_serial=serial,blocked_code=actual['code'],blocked_capture_sha256=actual['sha256'],
        blocked_result_credited=False,failed_session_published=False,native_saves_restored=True,
        original_replay_identical=True,duplicates_refused=True,new_credits=0,native_launches=0,
        phase=cp.phase,sequence=cp.sequence,audit=audit)
    target.mkdir(parents=True,exist_ok=False)
    write_once(target/'prefix-journal.json',json_bytes(journal))
    write_once(target/'continuation.json',encode(cp))
    write_once(target/'recovery-receipt.json',json_bytes(receipt))
    return receipt
