"""Generate a private DJTT-only native phone movie from the owner's host dump.

No assets are bundled. This recipe separates display names from portrait labels
and appends a blank portrait frame; it must never replace the stock installation.
"""
import importlib.util
from pathlib import Path
import struct
from hd_assets import archive_entries,unpack_refpack
from djtt_story_campaign import digest

ORIGINAL_APT='b5e06297fe110e483ebd59cc689282cf5c75988f71b29ade544b36d6f02d3d34'
NEUTRAL='DJTT_NO_PORTRAIT'
MOVIE='screens/story/msgCentr.big'


def big(entries,magic=b'BIG4',*,alignment=1):
    entries=list(entries)
    if magic not in(b'BIG4',b'BIGF')or len({n for n,b in entries})!=len(entries):raise ValueError('archive identity differs')
    names=[]
    for name,blob in entries:
        raw=name.encode('ascii')
        if not raw or b'\0'in raw or not isinstance(blob,bytes):raise ValueError('archive entry differs')
        names.append(raw+b'\0')
    if type(alignment)is not int or not 1<=alignment<=64 or alignment&(alignment-1):
        raise ValueError('archive member alignment differs')
    size=16+sum(8+len(n)for n in names);offset=size;table=bytearray();chunks=[]
    for name,(_,blob)in zip(names,entries):
        padding=-offset%alignment
        if padding:chunks.append(bytes(padding))
        offset+=padding
        table+=struct.pack('>II',offset,len(blob))+name
        chunks.append(blob);offset+=len(blob)
    if offset>=2**32:raise ValueError('archive exceeds32-bit extent')
    return magic+struct.pack('<I',offset)+struct.pack('>II',len(entries),size)+table+b''.join(chunks)


def refpack_literals(blob):
    if len(blob)>=2**24:raise ValueError('literal RefPack extent exceeds24bits')
    out=bytearray(b'\x10\xfb'+len(blob).to_bytes(3,'big'));at=0
    while len(blob)-at>=4:
        count=min(112,(len(blob)-at)//4*4);out.append(0xe0+(count-4)//4);out+=blob[at:at+count];at+=count
    out.append(0xfc+len(blob)-at);out+=blob[at:];return bytes(out)


def append_blank_frame(raw,sprite,action,label):
    """Extend an APT sprite without moving any original object or instruction."""
    if not label or not label.isascii()or '\0'in label:raise ValueError('frame label differs')
    result=bytearray(raw)
    def add(blob):
        result.extend(b'\0'*(-len(result)%4));offset=len(result);result.extend(blob);return offset
    count,old=struct.unpack_from('<iI',raw,sprite+8)
    if not 1<=count<=1000 or old+8*count>len(raw)or action+2>len(raw):raise ValueError('sprite extent differs')
    text=add(label.encode()+b'\0');stop=add(struct.pack('<II',1,action));name=add(struct.pack('<4I',2,text,0x70000,count));remove=add(struct.pack('<Ii',4,1));items=add(struct.pack('<3I',stop,name,remove));frames=add(raw[old:old+8*count]+struct.pack('<iI',3,items))
    struct.pack_into('<iI',result,sprite+8,count+1,frames);return bytes(result)


def patch_movie(raw,const):
    if digest(raw)!=ORIGINAL_APT:raise ValueError('unqualified original native phone movie')
    spec=importlib.util.spec_from_file_location('phone_patch_apt',Path(__file__).with_name('apt-dump.py'));apt=importlib.util.module_from_spec(spec);spec.loader.exec_module(apt)
    entry,constants=apt.parse_const(const);movie=apt.parse_character(raw,entry);chars=apt.read_characters_list(raw,movie)
    sprite=chars[89];frames=sprite['frames'];labels=[v['name']for frame in frames for k,v in frame if k=='FrameLabel']
    if len(frames)!=19 or len(labels)!=19 or raw[0x30d9:0x30db]!=bytes((0xa2,43)):raise ValueError('phone portrait binding differs')
    changed=bytearray(raw);changed[0x30da]=85
    result=append_blank_frame(changed,sprite['offset'],frames[0][0][1]['instructions_at'],NEUTRAL)
    parsed=apt.parse_character(result,sprite['offset']);expected=frames+[[('Action',frames[0][0][1]),('FrameLabel',dict(name=NEUTRAL,flags=0x70000,frame_id=19)),('RemoveObject',dict(depth=1))]]
    if parsed['frames']!=expected:raise ValueError('phone frame extension differs')
    return result,dict(original_apt_sha256=digest(raw),patched_apt_sha256=digest(result),original_portraits=labels,neutral_label=NEUTRAL,changed_instruction_operand=0x30da,original_sender_function='getTypeFrom',portrait_function='getID',scope='DJTT-only private shadow archive; original Message Center and host dump unchanged')


def patch_archive(blob):
    outer=list(archive_entries(blob));matches=[i for i,(n,b)in enumerate(outer)if n==MOVIE]
    if len(matches)!=1:raise ValueError('phone movie archive binding differs')
    index=matches[0];name,packed=outer[index];original=unpack_refpack(packed);inner=list(archive_entries(original));parts=dict(inner)
    patched,proof=patch_movie(parts['msgCentr.apt'],parts['msgCentr.const'])
    rebuilt=big([(n,patched if n=='msgCentr.apt'else b)for n,b in inner],original[:4]);outer[index]=(name,refpack_literals(rebuilt));result=big(outer,blob[:4])
    if list(archive_entries(unpack_refpack(dict(archive_entries(result))[MOVIE])))!=[(n,patched if n=='msgCentr.apt'else b)for n,b in inner]:raise ValueError('patched archive round-trip differs')
    # Every other compressed movie and every other inner asset must be identical.
    if [(n,digest(b))for n,b in archive_entries(result)if n!=MOVIE]!=[(n,digest(b))for n,b in archive_entries(blob)if n!=MOVIE]:raise ValueError('unrelated archive entry changed')
    return result,dict(**proof,original_archive_sha256=digest(blob),patched_archive_sha256=digest(result),unchanged_outer_movies=len(outer)-1,unchanged_inner_assets=[n for n,b in inner if n!='msgCentr.apt'])
