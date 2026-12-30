"""Fresh, lossless cinematic graphs; offline reconstruction, not native admission.

Only the verified original archive supplies native control profiles and ELF
envelopes. Documents contain numeric curves, parent timing and palette indices.
Every name, pointer, wrapper, table and relocation is emitted from scratch.
"""
import copy
import hashlib
import re
import struct
import math

from fighter_animation import AnimationEnvelope, AnimationIndex, require
from fighter_animation_compile import rebuild
from fighter_animation_curves import CurveLayouts
from fighter_animation_graphs import Writer, fields, integer, array, matrix, floats, read_leaf, parent_profile, times
from fighter_animation_numeric import read_numeric, validate_numeric, write_numeric
from fighter_animation_quaternions import QuaternionCurve
from fighter_animation_vectors import VectorCurve
from fighter_animation_timed_quaternions import TimedQuaternionCurve
from fighter_animation_scalars import f32
from fighter_cinematic_samples import encode_samples
from fighter_archive import Archive
from fighter_assets import unpack, AssetError
from fighter_face import FacePalettes

FORMAT='fighter-cinematic-graph-1'
AUTHORED='fighter-cinematic-graph-2'
FORMATS=(FORMAT, AUTHORED)
AUTHORED_STANDALONE=3
AUTHORED_CAF=4


def record_token(token):
    scene, _, role = token.rpartition('_')
    if role not in ('EYE', 'TARGET'):
        return token
    camera = re.fullmatch(r'(?:CI_[A-Za-z0-9]{4}|FI[0-9]{5})([12])', scene)
    return 'CAM_' + role + ('p' + camera[1] if camera else '')


def member_roles(token):
    return {'.o':{'rotation':'_s','position':'_t'},'_f.o':{'pose':'_p'},'_h.o':{'pose':'_p'},
            **({s+'.o':{'rotation':'_s','position':'_t'} for s in
                ('1_EYE','1_TARGET','2_EYE','2_TARGET') if token.startswith(('CI_', 'FI'))}
               if token.startswith(('CI_', 'FI')) else
               {s+'.o':{'rotation':'_s','position':'_t'} for s in ('_EYE','_TARGET')})}


def member_graphs(index, token, roles, secondary):
    roles = dict(roles)
    if secondary and record_token(token)+'_s' in index.lookup:
        roles['rotation'] = '_s'
    return roles


def read_member(data,token,roles,*,secondary=False):
    index=AnimationIndex(AnimationEnvelope.from_model(data))
    return decode_member(index, token, member_graphs(index, token, roles, secondary))


def decode_member(index, token, roles):
    layout=CurveLayouts(index)
    token=record_token(token)
    require(set(index.names)=={token+suffix for suffix in roles.values()},'Unexpected cinematic graph names')
    result={}
    for role,suffix in roles.items():
        parent=index.records[index.lookup[token+suffix]]
        _,_,duration,scale=parent_profile(layout,parent)
        children=[read_leaf(layout,c) if index.record_types[c] in (13,25) else read_numeric(layout,c)
                  for c in index.children[parent]]
        result[role]={'duration_ticks':duration,'time_scale':scale,'children':children}
    return result


def read_cinematic(data,token,rig_sha256,bone_count,*,authored=False):
    archive=Archive(data);roles=member_roles(token)
    require({e.name for e in archive.entries}=={token+s for s in roles},'Unexpected cinematic bundle members')
    return {'format':AUTHORED if authored else FORMAT,'rig_sha256':rig_sha256,'bone_count':bone_count,
            'layout':'intro' if token.startswith(('CI_', 'FI')) else 'single-camera',
            'members':{suffix:read_member(unpack(archive.read(token+suffix)),
                       token if suffix in ('.o','_f.o','_h.o') else token+suffix[:-2],graphs,
                       secondary=authored and suffix in ('_f.o','_h.o'))
                       for suffix,graphs in roles.items()}}


class CinematicGraphs:
    def __init__(self,data,expected_sha256):
        require(type(data) is bytes and hashlib.sha256(data).hexdigest()==expected_sha256,
                'Cinematic graphs require the verified original archive')
        self.archive=Archive(data);self.sha256=expected_sha256
        self.controls={};self.attributes=set();self.headers={};self.envelopes={}
        # Derive role-specific opaque controls from the whole verified corpus.
        # No source control, native address or ELF header is accepted from JSON.
        for entry in self.archive.entries:
            if not re.fullmatch(r'(?:CI_|CE_|BT)[A-Za-z0-9_]+\.viv',entry.name):continue
            bundle=Archive(unpack(self.archive.read(entry.name)));token=entry.name[:-4]
            for suffix,roles in member_roles(token).items():
                if (token+suffix).lower() not in bundle.by_name:continue
                index=AnimationIndex(AnimationEnvelope.from_model(unpack(bundle.read(token+suffix))))
                try:layout=CurveLayouts(index)
                except AssetError:continue  # Unadmitted retail codecs are never a template.
                self.envelopes.setdefault(suffix,index.model)
                for role,ending in roles.items():
                    name=record_token(token if suffix in ('.o','_f.o','_h.o') else token+suffix[:-2])+ending
                    if name not in index.lookup:continue
                    parent=index.records[index.lookup[name]]
                    control,padding,_,scale=parent_profile(layout,parent)
                    self.attributes.add(padding|scale)
                    key=(suffix,role)
                    profile=self.controls.setdefault(key,{'parent':set(),'leaf':{},'padding':set()})
                    profile['parent'].add(control)
                    for child in index.children[parent]:
                        kind=index.record_types[child];profile['leaf'].setdefault(kind,set()).add(layout.values(child+2,1)[0])
                        if kind==25:profile['padding'].add(layout.values(child+7,1,'B')[0])
                        elif kind in (20,21):
                            self.headers.setdefault((suffix,role,kind),set()).add(layout.values(child+18,2,'B'))
        require(self.controls and self.attributes,'Original archive has no supported cinematic profiles')

    def convert(self,data,token,rig_sha256,bone_count):
        """Account for source controls before exporting its numeric document."""
        bundle=Archive(data)
        for suffix,roles in member_roles(token).items():
            index=AnimationIndex(AnimationEnvelope.from_model(unpack(bundle.read(token+suffix))))
            layout=CurveLayouts(index);model=index.model;root=model.export_offset(index.envelope.bank)
            bank=token if suffix in ('.o','_f.o','_h.o') else token+suffix[:-2]
            expected={index.envelope.bank,'__EAGL_TOOLLIB_VERSION:::EAGL_TOOLLIB_VERSION-4'}
            if 'EYE' in suffix or 'TARGET' in suffix:
                expected|={'__Model:::'+record_token(bank),'__BBOX:::'+record_token(bank)}
            require(index.envelope.bank=='__AnimationBank:::'+bank and model.exports==expected,
                    'Source cinematic has unaccounted exports')
            words=model.data_words(root,6)
            require((words[0],words[2],words[3])==(28,32 if 'EYE' in suffix or 'TARGET' in suffix else 0,0),
                    'Source cinematic bank controls differ from supported role')
            for role,ending in roles.items():
                parent=index.records[index.lookup[record_token(bank)+ending]]
                control,padding,_,scale=parent_profile(layout,parent);profile=self.controls[(suffix,role)]
                require(control in profile['parent'] and padding|scale in self.attributes,'Source parent controls are unsupported')
                for child in index.children[parent]:
                    kind=index.record_types[child]
                    require(kind in (18,20,21,25) and kind in profile['leaf']
                            and layout.values(child+2,1)[0] in profile['leaf'][kind],'Source leaf controls are unsupported')
                    if kind==25:
                        require(layout.values(child-20,5,'I')==(0,0,25,0,0)
                                and layout.values(child+7,1,'B')[0] in profile['padding'],'Source palette envelope is unsupported')
                    if kind==18:require(layout.values(child+17,1,'B')==(0,),'Source quaternion header is unsupported')
        return read_cinematic(data,token,rig_sha256,bone_count)

    def compose(self,value,assigned,rig_sha256,bone_count,hands,*,actors=(),created=False):
        fields(value,'format rig_sha256 bone_count layout members')
        authored=value['format']==AUTHORED
        require(value['format'] in FORMATS and value['rig_sha256']==rig_sha256
                and value['bone_count']==bone_count and type(bone_count) is int and 1<=bone_count<=256,
                'Cinematic graph differs from the actual rig')
        require(value['layout'] in ('intro','single-camera') and re.fullmatch(r'(?:FI|FV)[0-9]{5}|B[0-9]{5}',assigned),
                'Unsupported cinematic layout or assigned name')
        roles=member_roles('CI_0000' if value['layout']=='intro' else 'CE_0000')
        fields(value['members'],' '.join(roles))
        require(type(hands) is FacePalettes and hands.frame_counts==(32,32),'Cinematic requires verified shared hands')
        outputs={};checks=0
        needs={'_f.o':[0,0], '_h.o':[0,0]}
        if authored:
            rig_hashes=sorted({signature for signature,_ in actors})
            require(not assigned.startswith('B') and rig_sha256 in rig_hashes
                    and len(rig_hashes)==(2 if created else 1)
                    and all(len(face.frame_counts)==2 and face.bone_count==bone_count
                            for _,face in actors),'Cinematic needs verified actor palette contexts')
        for suffix,graphs in roles.items():
            member=value['members'][suffix]
            if authored:
                member=copy.deepcopy(member)
            secondary=authored and suffix in needs
            if secondary and type(member) is dict and 'rotation' in member:
                graphs={**graphs,'rotation':'_s'}
            fields(member,' '.join(graphs))
            name=assigned if suffix in ('.o','_f.o','_h.o') else assigned+suffix[:-2]
            payload=bytearray(struct.pack('<I',4)+bytes(12));writer=Writer(payload,{})
            root=writer.append(struct.pack('<6I',28,len(graphs),32 if 'EYE' in suffix or 'TARGET' in suffix else 0,0,0,0))
            records={}
            for role,ending in graphs.items():
                graph=member[role];fields(graph,'duration_ticks time_scale children')
                integer(graph['duration_ticks'],0,65535);integer(graph['time_scale'],1,255)
                attr=0x30303000|graph['time_scale']
                require(attr in self.attributes,'Unsupported cinematic timing profile')
                palette=role=='pose'
                camera='EYE' in suffix or 'TARGET' in suffix
                # Secondary _s is consumed by the same rotation evaluator as
                # body _s. Its parent/codec controls come from that verified role.
                control_role=('.o','rotation') if secondary and role=='rotation' else (suffix,role)
                profile=self.controls[control_role]
                require(len(profile['parent'])==1,'Ambiguous original cinematic parent control')
                children=array(graph['children'],0,16);emitted=[]
                if palette:
                    require(len(children)<=2 if authored else
                            (not children if suffix=='_f.o' else len(children) in (0,2)),
                            'Unsupported cinematic output-role shape')
                else:
                    require(bool(children),'Unsupported cinematic output-role shape')
                occupied=set()
                previous_selector=-1
                for ordinal,leaf in enumerate(children):
                    kind=leaf.get('kind') if type(leaf) is dict else None
                    if authored and kind in ('quaternion-samples','translation-samples'):
                        leaf=children[ordinal]=encode_samples(leaf,role,1 if camera else bone_count)
                        kind=leaf['kind']
                    require(type(kind) is int and kind in profile['leaf'] and len(profile['leaf'][kind])==1,'Unsupported cinematic codec control')
                    control=next(iter(profile['leaf'][kind]))
                    if palette:
                        fields(leaf,'kind selector samples times')
                        selector=integer(leaf['selector'],0,1)
                        require(kind==25 and selector>previous_selector and (authored or selector==ordinal),
                                'Cinematic palette selectors must be unique and ordered')
                        previous_selector=selector
                        samples=[integer(v,0,255) for v in array(leaf['samples'],1,4096)]
                        times(leaf['times'],len(samples),transitions=False)
                        for context in ([face for _,face in actors] if suffix=='_f.o' else [hands]):
                            context.require_samples(selector,tuple(samples))
                        needs[suffix][selector]=max(samples)+1
                        require(len(profile['padding'])==1,'Ambiguous cinematic palette padding')
                        emitted.append(writer.leaf(leaf,control,next(iter(profile['padding']))));continue
                    if authored and role=='rotation' and kind==13:
                        writes=validate_timed_rotation(leaf,1 if camera else bone_count)
                        leaf['coefficients']=[list(map(f32,row)) for row in leaf['coefficients']]
                        require(not occupied&writes,'Overlapping cinematic destinations')
                        occupied.update(writes)
                        emitted.append(writer.leaf(leaf,control))
                        continue
                    require(kind in ((18,) if role=='rotation' else (20,21)), 'Cinematic codec differs from output role')
                    validate_numeric(leaf,64 if camera else 12*bone_count)
                    if authored and kind in (20,21):
                        for row in leaf['coefficients']:
                            for field in ('base','extent'):
                                row[field]=list(map(f32,row[field]))
                        leaf['static']=[list(map(f32,row)) for row in leaf['static']]
                    destinations=leaf['destinations']+leaf['constant_destinations']
                    if role=='rotation':
                        require(all(d<(1 if camera else bone_count) for d in destinations),'Cinematic bone exceeds output')
                        writes={12*d+j for d in destinations for j in range(4,8)}
                    else:
                        allowed=({0,2,8,9,10} if 'EYE' in suffix else {8,9,10}) if kind==21 else ({0,8} if camera else {8})
                        positions={8,9,10} if kind==21 else {8}
                        require(all(d%12 in positions for d in destinations) if authored and not camera
                                else set(destinations)<=allowed,
                                'Cinematic vector/scalar escapes its semantic output')
                        require(tuple(leaf['unused_header']) in self.headers.get((suffix,role,kind),set()),
                                'Unsupported cinematic vector header profile')
                        writes={d+j for d in destinations for j in range(3 if kind==20 else 1)}
                    require(not occupied&writes,'Overlapping cinematic destinations');occupied.update(writes)
                    emitted.append(write_numeric(writer,leaf,control,64 if camera else 12*bone_count))
                attributes=writer.append(struct.pack('<3I',1,65537,attr))
                parent=writer.append(struct.pack('<HHIHH',15,next(iter(profile['parent'])),0,len(emitted),graph['duration_ticks'])+bytes(4*len(emitted)))
                writer.pointer(parent+4,attributes)
                for i,child in enumerate(emitted):writer.pointer(parent+12+4*i,child)
                records[record_token(name)+ending]=parent
            ordered=sorted(records)
            table=writer.append(bytes(4*len(ordered)));names=writer.append(bytes(4*len(ordered)))
            for i,label in enumerate(ordered):
                writer.pointer(table+4*i,records[label]);writer.pointer(names+4*i,writer.append(label.encode()+b'\0'))
            writer.pointer(root+16,table);writer.pointer(root+20,names)
            model=copy.copy(self.envelopes[suffix]);model.sections=copy.deepcopy(model.sections)
            model.sections[4]=list(model.sections[4]);model.sections[4][7]=1
            model.symbols=[('',0,0,0,0),('__AnimationBank:::'+name,root,24,0x10,1),
                           ('__EAGL_TOOLLIB_VERSION:::EAGL_TOOLLIB_VERSION-4',0,4,0x21,1)]
            model.imports=set();payload.extend(bytes(-len(payload)%4))
            parts=rebuild(model,payload,writer.pointers);data=b''.join(parts)
            actual=read_member(data,name,graphs)
            require(actual==member,'Fresh cinematic graph differs from authored values')
            layout=CurveLayouts(AnimationIndex(AnimationEnvelope(*parts)))
            for record,info in layout.records.items():
                if info['kind']==13:
                    curve=TimedQuaternionCurve(layout,record)
                    poses=(tuple(pose[i:i+4] for i in range(0,len(pose),4))
                           for pose in curve.scalar.poses())
                    for pose in poses:
                        require(all(.98<=sum(v*v for v in q)<=1.02 for q in pose),
                                'Decoded timed cinematic quaternion has invalid norm')
                        checks+=1
                    continue
                if info['kind'] not in (18,20,21):continue
                curve=(QuaternionCurve if info['kind']==18 else VectorCurve)(layout,record)
                for key in range(info['keys']):
                    for row in curve.pose(key):
                        require(all(math.isfinite(v) and abs(v)<=1_000_000 for v in row),'Decoded cinematic scalar is nonfinite or unbounded')
                        if info['kind']==18:require(0.000001<=sum(v*v for v in row)<=4,'Decoded cinematic quaternion has invalid norm')
                    checks+=1
            outputs[assigned+suffix]=data
        # Fresh BIG container: no inherited or unreferenced source members.
        directory=16+sum(9+len(name) for name in outputs)
        offset=(directory+127)&~127
        header=bytearray(b'BIGF'+bytes(4)+struct.pack('>II',len(outputs),directory))
        payloads=bytearray()
        for name,data in outputs.items():
            padding=-(offset+len(payloads))%128;payloads.extend(bytes(padding))
            header.extend(struct.pack('>II',offset+len(payloads),len(data))+name.encode()+b'\0')
            payloads.extend(data)
        header.extend(bytes(offset-len(header)));header.extend(payloads)
        struct.pack_into('<I',header,4,len(header));result=bytes(header);Archive(result)
        receipt={'schema':value['format'],'sha256':hashlib.sha256(result).hexdigest(),
                 'members':len(outputs),'decoded_key_checks':checks,'native_admission':False,
                 'full_graph':True,'rig_sha256':rig_sha256,'bone_count':bone_count,
                 'hand_frames':needs['_h.o']}
        if authored:
            receipt.update(caf_profile=AUTHORED_CAF if created else AUTHORED_STANDALONE,
                           rig_sha256=rig_hashes[0],rig_sha256s=rig_hashes,face_frames=needs['_f.o'])
        return result,receipt


def validate_timed_rotation(leaf,bone_count):
    fields(leaf,'kind destinations times bits coefficients deltas')
    destinations=array(leaf['destinations'],1,bone_count)
    require(all(integer(d,4,12*bone_count-8)%12==4 for d in destinations)
            and len(set(destinations))==len(destinations),'Timed rotation must address unique joint quaternions')
    size=4*len(destinations)
    bits=leaf['bits']
    require(type(bits) is int and (bits in (8,16) or bits==4 and size==4),
            'Unsupported timed cinematic quaternion delta width')
    for row in array(leaf['coefficients'],size,size):
        floats(row,3)
    keys=len(array(leaf['deltas'],1,4095))
    times(leaf['times'],keys)
    matrix(leaf['deltas'],keys,size,(1<<bits)-1)
    return {d+i for d in destinations for i in range(4)}
