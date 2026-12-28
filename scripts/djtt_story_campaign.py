"""Reusable checkpoint orchestration for the qualified two-event native pilot.

Scheduling and persistence are independent of the native launcher. Backends
support separate fights or one continuous session. Economic receipts default
to pending; a pinned settlement service must supply a qualified projection.
"""
from dataclasses import replace
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import tempfile

from djtt_animation import private_output
from djtt_story_checkpoint import decode,encode
from djtt_story_conditions import ConditionRandom,condition_table,select_conditions
from djtt_story_match import match_plan
from djtt_story_notifications import profile_conditions,update_notifications
from djtt_story_opponents import resolve_opponents
from djtt_story_rewards import read,write


def digest(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value,sort_keys=True,indent=2)+'\n').encode()


def sync_directory(path):
    if os.name=='nt':return
    fd=os.open(path,os.O_RDONLY)
    try:os.fsync(fd)
    finally:os.close(fd)


@contextmanager
def campaign_lock(root):
    """A persistent lock inode avoids stale-owner and unlink/reopen races."""
    file=open(root/'.campaign.lock','a+b')
    locked=False
    try:
        if os.name=='nt':
            import msvcrt
            if not file.tell():file.write(b'\0');file.flush()
            file.seek(0);msvcrt.locking(file.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(file.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        locked=True
        yield
    except (BlockingIOError,PermissionError) as error:
        if not locked:raise ValueError('campaign already has an active writer') from error
        raise
    finally:
        if locked:
            if os.name=='nt':
                file.seek(0);msvcrt.locking(file.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(file.fileno(),fcntl.LOCK_UN)
        file.close()


def read_checkpoint(path):
    raw=Path(path).read_bytes()
    return decode(raw,json.loads(raw)['checkpoint']['sources'])


def write_once(path,data):
    """Publish immutable evidence, allowing only an identical crash retry."""
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        if path.read_bytes()!=data:raise ValueError('existing campaign evidence differs: '+path.name)
        return digest(data)
    fd,tmp=tempfile.mkstemp(prefix='.djtt-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        try:os.link(tmp,path)
        except FileExistsError:
            if path.read_bytes()!=data:raise ValueError('conflicting campaign writer')
        sync_directory(path.parent)
    finally:os.unlink(tmp)
    return digest(data)


class CampaignStore:
    def __init__(self,root,initial,resume=False,limits=None):
        self.root=private_output(Path(root));self.root.mkdir(parents=True,exist_ok=True)
        self.path=self.root/'campaign.json';raw=Path(initial).read_bytes()
        cp=read_checkpoint(initial)
        if cp.phase!='awaiting_result':raise ValueError('campaign starts at an awaiting checkpoint')
        if self.path.exists():
            if not resume:raise ValueError('campaign already exists; use --resume')
            self.value=json.loads(self.path.read_text())
            if self.value.get('schema')!='djtt-native-campaign-pilot-1' or self.value.get('initial_sha256')!=digest(raw):
                raise ValueError('campaign source checkpoint differs')
            if limits is not None and self.value.get('limits')!=list(limits):raise ValueError('campaign backend limits differ')
            for name,sha in self.value['artifacts'].items():
                if Path(name).is_absolute() or '..' in Path(name).parts or digest((self.root/name).read_bytes())!=sha:
                    raise ValueError('campaign artifact path/hash differs')
        else:
            if resume:raise ValueError('no campaign to resume')
            if any(self.root.iterdir()):raise ValueError('new campaign requires an empty output directory')
            sha=write_once(self.root/'checkpoints/0001-before.json',raw)
            self.value=dict(schema='djtt-native-campaign-pilot-1',initial_sha256=digest(raw),
                current='checkpoints/0001-before.json',parent=None,events=[],
                artifacts={'checkpoints/0001-before.json':sha},phase='awaiting_result',
                limits=list(limits) if limits is not None else ['Two qualified opening losses, native DJFFNY CAP/combat.',
                        'One native process per fight; no continuous native frontend yet.',
                        'Native score recorded; summary earnings pending, not silently credited.',
                        'Explicit research RNG/scheduler; not complete retail map/UI execution.'])
            self.flush()

    def flush(self):
        fd,tmp=tempfile.mkstemp(prefix='.djtt-journal-',dir=self.root)
        try:
            with os.fdopen(fd,'wb') as f:f.write(json_bytes(self.value));f.flush();os.fsync(f.fileno())
            os.replace(tmp,self.path)
            sync_directory(self.root)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)

    def artifact(self,name,data):
        self.value['artifacts'][name]=write_once(self.root/name,data)
        return self.root/name

    def reload(self):
        value=json.loads(self.path.read_text())
        if value['schema']!=self.value['schema'] or value['initial_sha256']!=self.value['initial_sha256']:
            raise ValueError('campaign identity changed')
        for name,sha in value['artifacts'].items():
            if Path(name).is_absolute() or '..' in Path(name).parts or digest((self.root/name).read_bytes())!=sha:
                raise ValueError('campaign artifact path/hash differs')
        for n,event in enumerate(value['events'],1):
            checkpoint=read_checkpoint(self.root/event['completed'])
            if checkpoint.earnings_receipt is not None:
                raw=(self.root/f'earnings/{n:04d}.json').read_bytes()
                if checkpoint.earnings_receipt!=digest(raw) or json.loads(raw)!=event['earnings']:
                    raise ValueError('checkpoint economic receipt differs')
        self.value=value


def prepare_manny(completed,assets,match,notifier,selector):
    """Continue real eligibility/RNG, choosing the supported offered pilot bout.

    Eight refreshes are an explicit bounded research scheduling policy, not the
    original asynchronous map UI. Every original boundary is checked.
    """
    if completed.sequence!=1 or completed.phase!='complete':raise ValueError('requires a completed opening parent')
    m=assets/'maestro';rng=ConditionRandom(completed.rng_words,completed.rng_front,completed.rng_rear)
    rng.draws=completed.rng_draws;s,p=completed.state,completed.profile
    messages=(m/'arisedata/msg0.bin').read_bytes();table=(m/'arisedata/evt0.bin').read_bytes()
    seed,front,rear=tuple(rng.words),rng.front,rng.rear
    notification=notifier.update(s,p,messages,seed,front=front,rear=rear)
    s,p=update_notifications(s,p,messages,notifier.groups,rng)
    conditions=profile_conditions(p,selector.groups);refreshes=[]
    for _ in range(8):
        seed,front,rear=tuple(rng.words),rng.front,rng.rear
        proof=selector.select(table,conditions,seed,1,exclusions=(-1,-1),front=front,rear=rear)
        selected=select_conditions(condition_table(table),conditions,rng,1)
        if selected!=proof['selection']:raise AssertionError('native campaign candidate selection differs')
        refreshes.append(proof)
        if 1169 in selected['candidates']:break
    else:raise ValueError('supported next fight not offered within bounded refresh policy')
    index=selected['candidates'].index(1169)
    if 4 not in selected['venues'][index]:raise ValueError('next venue not eligible')
    sequence=(m/'arisedata/se1169.bin').read_bytes()
    if completed.sources.get('second_sequence')!=digest(sequence):raise ValueError('next sequence version differs')
    s=bytearray(s);write(s,0,1169);write(s,0x1f4,0);s[0x210:0x324]=sequence;s=bytes(s)
    proof=match.resolve(s,p,tuple(rng.words),front=rng.front,rear=rng.rear)
    s=resolve_opponents(s,p,match.pools,rng,match.bases);s=match.fill_venue(s,4)
    setup=match.configure_pages(s,p,tuple(rng.words),selected_venue=4,front=rng.front,rear=rng.rear)
    plan=match_plan(s,p,match.roster)
    if plan.roster_ids!=(-1,38) or plan.venue_id!=4 or plan.mode!=2:raise ValueError('unsupported next match plan')
    f=bytearray(completed.frontend);write(f,0x18,plan.core_ids[0]);write(f,0x1c,38);write(f,0x70,-1)
    following=replace(completed,sequence=1169,phase='awaiting_result',state=s,profile=p,frontend=bytes(f),
        rng_words=tuple(rng.words),rng_front=rng.front,rng_rear=rng.rear,rng_draws=rng.draws,
        sources={**completed.sources,'parent_checkpoint':digest(encode(completed))},receipts=(),earnings_receipt=None)
    following.validate()
    return following,dict(notifications=notification,refreshes=refreshes,opponents=proof,setup=setup)


def drive(store,launch,complete,select_next,steps=2,settle=None):
    """Advance a journal using injected combat and verified progression services."""
    if type(steps) is not int or not 1<=steps<=100:raise ValueError('step budget must be one to 100')
    with campaign_lock(store.root):
        store.reload()
        policy=None if settle is None else getattr(settle,'policy',None)
        if settle is not None and not policy:raise ValueError('settlement needs a pinned policy identity')
        if store.value.get('settlement_policy')!=policy:
            if store.value['events'] or 'settlement_policy' in store.value:
                raise ValueError('campaign settlement policy differs')
            store.value['settlement_policy']=policy;store.flush()
        while len(store.value['events'])<steps:
            if store.value['phase']=='complete':break
            try:_advance_one(store,launch,complete,select_next,settle)
            except Exception:
                # This may have failed after publication; disk is authoritative.
                store.reload()
                raise
    return store.value


def _advance_one(store,launch,complete,select_next,settle=None):
    number=len(store.value['events'])+1
    current=store.root/store.value['current'];cp=read_checkpoint(current)
    parent=store.root/store.value['parent'] if store.value['parent'] else None
    capture,run=launch(cp,current,parent,store.root/f'native/{number:04d}')
    if not run.get('save_ok') or not run.get('captured') or run.get('checkpoint_sha256')!=digest(current.read_bytes()):
        raise ValueError('native run lacks capture, input identity or complete save restoration')
    sha=digest(capture)
    if sha in [e['capture_sha256'] for e in store.value['events']]:
        raise ValueError('duplicate campaign result')
    finished,proof=complete(cp,capture)
    finished.validate()
    if (finished.phase!='complete' or finished.sequence!=cp.sequence or
        finished.sources!=cp.sources or finished.receipts!=(sha,) or finished.earnings_receipt is not None):
        raise ValueError('progression service returned a mismatched completion checkpoint')
    parsed=proof['receipt']
    if sha!=parsed['capture_sha256']:
        raise ValueError('mismatched or duplicate campaign result')
    stem=f'{number:04d}';name=f'checkpoints/{stem}-complete.json'
    from djtt_story_capture import read_capture
    result=read_capture(capture)
    if run.get('plan')or run.get('initialization'):
        from djtt_campaign_plan import read_initial,plan_bytes
        plan=run['plan'];initial=Path(run['initial_path']).read_bytes()
        if (plan['serial']!=number or plan['sequence']!=cp.sequence
            or plan['checkpoint_sha256']!=digest(current.read_bytes())
            or read_initial(initial,plan)!=run['initialization']):
            raise ValueError('native event plan/initialization identity differs')
        store.artifact(f'initializations/{stem}.bin',initial)
        store.artifact(f'initializations/{stem}.json',json_bytes(run['initialization']))
        store.artifact(f'plans/{stem}.json',json_bytes(plan))
        prior=store.value['events'][-1]['capture_sha256']if store.value['events']else'0'*64
        store.artifact(f'plans/{stem}.txt',plan_bytes(plan,prior))
    if run.get('combat_trace'):
        from djtt_combat_capture import read_combat
        combat=(store.root/f'native/{number:04d}/combat.bin').read_bytes()
        observed=read_combat(combat)
        if run['combat_trace']!=dict(sha256=observed['sha256'],records=len(observed['records']),
                pairs=len(observed['pairs']),unchanged_setters=observed['unchanged_setters']):
            raise ValueError('native combat trace metadata differs')
        store.artifact(f'combat/{stem}.bin',combat)
        store.artifact(f'combat/{stem}.json',json_bytes(run['combat_trace']))
    economy=dict(status='pending-native-counter-conversion',native_score=result['fighters'][0]['native_score'],
                 capture_sha256=sha,scope='Summary purse/points/bonuses have not been credited.')
    if result['winners'] in (1,2) and result['losers']==(3^result['winners']):
        from djtt_story_earnings import stage_purse
        economy['stage_purse']=stage_purse(cp.state,result['winners']==1)
    if run.get('native_summary'):
        from djtt_story_native_summary import read_summary
        raw_summary=(store.root/f'native/{number:04d}/summary.bin').read_bytes()
        if digest(raw_summary)!=run['summary_capture_sha256']:raise ValueError('native summary hash differs')
        verified_summary=read_summary(raw_summary,capture)
        if verified_summary!=run['native_summary']:raise ValueError('native summary metadata differs from capture')
        store.artifact(f'summaries/{stem}.bin',raw_summary)
        store.artifact(f'summaries/{stem}.json',json_bytes(verified_summary))
        economy['native_final_score']=verified_summary['fighters'][0]['score_at_summary']
    if settle is not None:
        uncredited=finished
        finished,economy=settle(cp,uncredited,capture,run)
        if (replace(finished,profile=uncredited.profile,earnings_receipt=None)!=uncredited or
                finished.earnings_receipt!=digest(json_bytes(economy)) or
                finished.profile[:0x18]+finished.profile[0x1c:]!=uncredited.profile[:0x18]+uncredited.profile[0x1c:] or
                economy.get('capture_sha256')!=sha or economy.get('status')!='credited'):
            raise ValueError('settlement changed unrelated state or lacks a bound credit receipt')
        finished.validate()
    store.artifact(f'results/{stem}.bin',capture)
    store.artifact(f'proofs/{stem}.json',json_bytes(proof))
    store.artifact(name,encode(finished))
    store.artifact(f'earnings/{stem}.json',json_bytes(economy))
    event=dict(sequence=cp.sequence,capture_sha256=sha,completed=name,log=run.get('log'),
               fights=read(finished.profile,0x14,'H'),wins=read(finished.profile,0x16,'H'),
               progress=finished.profile[0xe],earnings=economy)
    store.value['events'].append(event)
    following,selection=select_next(finished)
    store.artifact(f'proofs/{stem}-next-selection.json',json_bytes(selection))
    if following is not None:
        next_name=f'checkpoints/{number+1:04d}-before.json'
        if following.phase!='awaiting_result' or following.sources.get('parent_checkpoint')!=digest(encode(finished)):
            raise ValueError('next checkpoint does not link its completed parent')
        store.artifact(next_name,encode(following))
        store.value.update(current=next_name,parent=name,phase='awaiting_result')
    else:store.value.update(current=name,parent=None,phase='complete')
    store.flush()
    print(json.dumps(dict(event=number,**event)),flush=True)
