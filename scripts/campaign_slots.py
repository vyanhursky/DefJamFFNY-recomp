"""Campaign-owned persistence and shared fighter references.

The stock DJFFNY campaign retains its native save route. Extension campaigns
own independent slots beneath a separate library root. Checkpoints are opaque
private bytes; no retail save/profile blob is aliased or rewritten here.
"""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

SCHEMA='defjam-campaign-slot-1'
IDS=re.compile(r'[a-z][a-z0-9_-]{0,47}\Z')
HASH=re.compile(r'[0-9a-f]{64}\Z')
CAMPAIGNS=(dict(id='djffny',title='Fight for NY',route='native-story',owns_slots=False),
           dict(id='djtt',title='The Takeover',route='campaign-controller',owns_slots=True))


def data(value):return (json.dumps(value,sort_keys=True,indent=2)+'\n').encode('utf-8')
def sha(value):return hashlib.sha256(value).hexdigest()


def identifier(value):
    if not isinstance(value,str)or not IDS.fullmatch(value):raise ValueError('invalid campaign/slot identifier')
    return value


def binding(value):
    if (not isinstance(value,dict)or set(value)!={'id','name','native_profile_index','native_profile_id'}
            or not isinstance(value['id'],str)or not HASH.fullmatch(value['id'])
            or not isinstance(value['name'],str)or not 1<=len(value['name'])<=32
            or any(ord(c)<32 or ord(c)>126 for c in value['name'])
            or type(value['native_profile_index'])is not int or not 0<=value['native_profile_index']<=3
            or not isinstance(value['native_profile_id'],str)or not re.fullmatch('[A-Fa-f0-9]{12}',value['native_profile_id'])):
        raise ValueError('invalid native fighter binding')
    return dict(value)


def fighter(name,profile_id,index):
    # Native folder IDs are derived from the profile name and survive save
    # updates. The reference identifies a character; it is not its story state.
    return binding(dict(id=sha(('djffny-character-1:'+profile_id.upper()).encode('ascii')),
                        name=name,native_profile_id=profile_id.upper(),native_profile_index=index))


def sync_directory(path):
    if os.name != 'nt':
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _staged(path, payload):
    fd, name = tempfile.mkstemp(prefix='.pending-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            if f.write(payload) != len(payload):
                raise OSError('short write of campaign artifact')
            f.flush()
            os.fsync(f.fileno())
        return name
    except BaseException:
        os.unlink(name)
        raise


def exclusive(path, payload):
    """Publish complete immutable bytes (including under competing writers)."""
    name = _staged(path, payload)
    try:
        try:
            # Linking a closed same-directory temp is atomic and never
            # replaces an existing destination. Fail closed if unsupported.
            os.link(name, path)
        except FileExistsError:
            st = path.lstat()
            if (not stat.S_ISREG(st.st_mode)
                    or getattr(st, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)
                    or st.st_size != len(payload) or path.read_bytes() != payload):
                raise ValueError('immutable campaign artifact differs')
        sync_directory(path.parent)
    finally:
        os.unlink(name)


def atomic(path, payload):
    name = _staged(path, payload)
    try:
        os.replace(name, path)
        sync_directory(path.parent)
    finally:
        if os.path.exists(name):
            os.unlink(name)


@contextmanager
def locked(path):
    # OS locks release on process exit, including a crash. The lock file holds
    # no state and is not a stale PID that can block future recovery.
    with path.open('a+b')as f:
        if os.name=='nt':
            import msvcrt
            if f.tell()==0:f.write(b'\0');f.flush()
            f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:yield
        finally:
            if os.name=='nt':f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(f,fcntl.LOCK_UN)


class CampaignSlots:
    def __init__(self,root):
        from djtt_animation import private_output
        self.root=private_output(Path(root))
        # Never place extension journals inside the original game's save tree.
        if any(p.name.lower()in('save','udata','userdata','45410049')for p in (self.root,*self.root.parents)):
            raise ValueError('campaign library must be separate from native saves')
        self.root.mkdir(parents=True,exist_ok=True)

    def directory(self,campaign,slot):
        campaign,slot=identifier(campaign),identifier(slot)
        if campaign=='djffny':raise ValueError('DJFFNY keeps its original native save route')
        path=self.root/'campaigns'/campaign/slot
        # Existing symlinks must not redirect a slot into another namespace.
        if path.resolve()!=path:raise ValueError('campaign slot path must not traverse symlinks')
        return path

    def load(self,campaign,slot):
        path=self.directory(campaign,slot);pointer=json.loads((path/'current.json').read_text())
        if set(pointer)!={'schema','commit'}or pointer['schema']!=SCHEMA or not HASH.fullmatch(pointer['commit']):raise ValueError('invalid campaign pointer')
        raw=(path/'commits'/(pointer['commit']+'.json')).read_bytes()
        if sha(raw)!=pointer['commit']:raise ValueError('campaign commit hash differs')
        commit=json.loads(raw)
        if (set(commit)!={'schema','campaign','slot','revision','parent','fighter','checkpoint','operation','evidence'}
                or commit['schema']!=SCHEMA or commit['campaign']!=campaign or commit['slot']!=slot
                or type(commit['revision'])is not int or commit['revision']<1
                or not HASH.fullmatch(commit['checkpoint'])or not HASH.fullmatch(commit['operation'])
                or not HASH.fullmatch(commit['evidence'])or commit['parent']is not None and not HASH.fullmatch(commit['parent'])):
            raise ValueError('campaign commit identity differs')
        binding(commit['fighter']);payload=(path/'checkpoints'/(commit['checkpoint']+'.bin')).read_bytes()
        if sha(payload)!=commit['checkpoint']:raise ValueError('campaign checkpoint hash differs')
        return dict(commit=pointer['commit'],record=commit,checkpoint=payload)

    def commit(self,campaign,slot,payload,character,*,operation,evidence,expected):
        path=self.directory(campaign,slot);character=binding(character)
        if not isinstance(payload,bytes)or not 1<=len(payload)<=4*1024*1024:raise ValueError('checkpoint must be bounded private bytes')
        if any(not isinstance(v,str)or not HASH.fullmatch(v)for v in(operation,evidence)):raise ValueError('operation and evidence must be SHA256 identifiers')
        path.mkdir(parents=True,exist_ok=True)
        with locked(path/'.lock'):
            current=self.load(campaign,slot)if(path/'current.json').exists()else None
            if current and current['record']['operation']==operation:
                old=current['record']
                if old['checkpoint']!=sha(payload)or old['fighter']!=character or old['evidence']!=evidence:raise ValueError('duplicate campaign operation changed its contents')
                return current
            if (current['commit']if current else None)!=expected:raise ValueError('campaign slot changed; reload before committing')
            if current and current['record']['fighter']!=character:raise ValueError('campaign slot belongs to a different fighter binding')
            for name in('commits','checkpoints','operations'):(path/name).mkdir(exist_ok=True)
            record=dict(schema=SCHEMA,campaign=campaign,slot=slot,revision=current['record']['revision']+1 if current else 1,
                parent=expected,fighter=character,checkpoint=sha(payload),operation=operation,evidence=evidence)
            raw=data(record);key=sha(raw)
            exclusive(path/'checkpoints'/(record['checkpoint']+'.bin'),payload)
            exclusive(path/'commits'/(key+'.json'),raw)
            exclusive(path/'operations'/(operation+'.json'),data(dict(commit=key)))
            atomic(path/'current.json',data(dict(schema=SCHEMA,commit=key)))
            return self.load(campaign,slot)

    def slots(self,campaign):
        identifier(campaign)
        if campaign=='djffny':return []
        root=self.root/'campaigns'/campaign
        return [self.load(campaign,p.name)for p in sorted(root.iterdir())if p.is_dir()and IDS.fullmatch(p.name)and(p/'current.json').is_file()]if root.exists()else[]
