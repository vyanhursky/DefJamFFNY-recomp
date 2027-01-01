"""Back every logical DJTT destination with a distinct original native Map widget.

Private recipe only. Native shop positions supply explicitly temporary Map
positions; source offers, IDs, selection, RNG and physical arenas do not change.
"""
import importlib.util
from pathlib import Path
import struct
from djtt_story_campaign import digest,json_bytes
from djtt_native_map_projection import PINS

POLICY='djtt-native-map-backed-distinct-pins-1'
RENAME={28:3,29:20,30:25,31:15,32:26}
DROP=frozenset((15,26))
_apt=None


def parser():
    global _apt
    if _apt is None:
        spec=importlib.util.spec_from_file_location('djtt_native_map_apt',Path(__file__).with_name('apt-dump.py'))
        _apt=importlib.util.module_from_spec(spec);spec.loader.exec_module(_apt)
    return _apt


def scene(raw,const):
    m=parser();entry,_=m.parse_const(const);main=m.parse_character(raw,entry)
    chars=m.read_characters_list(raw,main)
    if len(chars)<=137 or chars[137]['type']!='Sprite':raise ValueError('native Map pin sprite differs')
    at=chars[137]['offset']+8;count,frames=struct.unpack_from('<2I',raw,at)
    if count!=1:raise ValueError('native Map pin sprite frame count differs')
    size,items=struct.unpack_from('<2I',raw,frames);pointers=struct.unpack_from('<'+'I'*size,raw,items);pins={}
    for pointer in pointers:
        kind,row=m.parse_frame_item(raw,pointer)
        if kind!='PlaceObject' or not(row.get('name')or'').startswith('pin'):continue
        name=row['name']
        if not name[3:].isdigit():continue
        identifier=int(name[3:])
        if identifier in pins:raise ValueError('native Map has duplicate widget names')
        if row['flags']!=0x26 or row['character']!=132 or row['matrix']is None or row['clip_events']:
            raise ValueError('native Map generic pin placement differs')
        name_at=struct.unpack_from('<I',raw,pointer+52)[0]
        if raw[name_at:name_at+len(name)+1]!=name.encode()+b'\0':raise ValueError('native Map placement name extent differs')
        pins[identifier]=dict(pointer=pointer,depth=row['depth'],matrix=list(row['matrix']),name=name)
    return frames,pointers,pins


def backed_pins(raw,const):
    _,_,pins=scene(raw,const)
    missing=sorted(set(PINS)-set(pins))
    if missing:raise ValueError('logical Map pin lacks a real widget: '+str(missing))
    positions=[tuple(pins[i]['matrix'][4:])for i in PINS]
    if len(set(positions))!=len(PINS):raise ValueError('logical Map pin coordinates overlap')
    return [dict(source=i,pin=p,position=list(pins[p]['matrix'][4:]),depth=pins[p]['depth'])for i,p in enumerate(PINS)]


def copy_pin_record(raw,at,name_at):
    if(type(raw)is not bytes or type(at)is not int or at<0 or at+64>len(raw)
            or type(name_at)is not int or not 0<name_at<0x8000000):
        raise ValueError('native Map placement requires a complete64-byte record')
    record=bytearray(raw[at:at+64])
    if struct.unpack_from('<2I',record)!=(3,0x26)or struct.unpack_from('<I',record,12)[0]!=132:
        raise ValueError('native generic Map placement record differs')
    # Original17DD70 relocates +34(name) AND +3C(clip-action header)
    # unconditionally. A clear event flag does not make the latter word absent.
    if struct.unpack_from('<I',record,60)[0]!=0:
        raise ValueError('native Map placement contains an unexpected clip-action pointer')
    struct.pack_into('<I',record,52,name_at)
    return record


def patch(raw,const):
    from djtt_native_map_transition_v2 import PATCHED_APT,PATCHED_CONST
    if digest(raw)!=PATCHED_APT or digest(const)!=PATCHED_CONST:
        raise ValueError('Map geometry recipe requires exact generation2 input')
    header,pointers,pins=scene(raw,const)
    if sorted(set(PINS)-set(pins))!=[3,20,25]or not(set(RENAME)|DROP)<=set(pins):
        raise ValueError('original missing/spare native Map widgets differ')
    changed=bytearray(raw);replacements={};rows=[]
    def align():
        changed.extend(bytes((-len(changed))%4))
    for old,new in RENAME.items():
        old_at=pins[old]['pointer'];name=f'pin{new}'.encode()+b'\0';align();name_at=len(changed);changed.extend(name);align()
        at=len(changed);record=copy_pin_record(raw,old_at,name_at)
        changed.extend(record);replacements[old_at]=at
        rows.append(dict(original_spare=old,logical_pin=new,position=pins[old]['matrix'][4:],depth=pins[old]['depth']))
    dropped={pins[i]['pointer']for i in DROP};new_pointers=[replacements.get(p,p)for p in pointers if p not in dropped]
    align();list_at=len(changed);changed.extend(struct.pack('<'+'I'*len(new_pointers),*new_pointers))
    struct.pack_into('<2I',changed,header,len(new_pointers),list_at)
    # Story-only native twins would hide another logical source destination.
    # Current pin is already shown and the stack is balanced at E542; omit
    # only the hide-twin block, then retain original data insertion at E550.
    begin,end=0xe542,0xe550;operand=(begin+4)&~3
    if raw[begin]!=0xa2 or raw[end]!=0xae:raise ValueError('native Story twin hide boundary differs')
    changed[begin]=0x99;struct.pack_into('<i',changed,operand,end-(operand+4))
    result=bytes(changed)
    allowed=((header,header+8),(begin,operand+4))
    if any(a!=b and not any(start<=i<stop for start,stop in allowed)for i,(a,b)in enumerate(zip(raw,result))):
        raise ValueError('Map geometry changed unrelated original data')
    mapping=backed_pins(result,const)
    proof=dict(policy=POLICY,input_apt_sha256=digest(raw),output_apt_sha256=digest(result),
        original_bytes=len(raw),patched_bytes=len(result),parent_sprite=137,copied_record_bytes=64,
        native_relocated_pointer_offsets=[52,60],renamed_spare_placements=rows,
        removed_overlapping_placements=sorted(DROP),story_twin_hide_omitted=True,
        logical_pins=mapping,logical_pins_sha256=digest(json_bytes(mapping)),
        source_selection_changed=False,physical_arenas_changed=False,
        scope='Private DJTT native Map; real original venue widgets at distinct positions, five explicit temporary Map positions.')
    return result,proof
