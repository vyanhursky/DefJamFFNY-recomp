#!/usr/bin/env python3
"""Inventory named PSP MAPP records and same-ordinal SE extents, without decoding mechanics.

Private input/output only. Record names, offsets, counts and hashes are evidence;
opaque MAPP/SE bytes are never emitted. A same-ordinal association is a structural
lead, not proof of event semantics or compatibility with Xbox FZUI records.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

from djtt_animation import private_output
from djtt_assets import chunks


def offset_records(payload):
    if len(payload)<4:raise ValueError('missing offset-table count')
    count=struct.unpack_from('<I',payload)[0]
    if not 0<count<=100000 or 4+4*count>=len(payload):raise ValueError('invalid offset-table count')
    offsets=list(struct.unpack_from('<'+'I'*count,payload,4));base=4+4*count
    if offsets[0]!=0 or any(a>=b for a,b in zip(offsets,offsets[1:])):
        raise ValueError('offsets must start at zero and strictly increase')
    if offsets[-1]>=len(payload)-base:raise ValueError('offset outside payload')
    offsets.append(len(payload)-base)
    return [(base+start,payload[base+start:base+end]) for start,end in zip(offsets,offsets[1:])]


def named_record(record):
    if not record:raise ValueError('missing name length')
    length=record[0]
    if not length or length+2>=len(record) or record[length+1]!=0:
        raise ValueError('invalid length-prefixed terminated name')
    name=record[1:length+1]
    if not re.fullmatch(rb'[A-Za-z0-9_]+',name):raise ValueError('invalid motion name')
    return name.decode('ascii'),record[length+2:]


def inventory(data,targets=()):
    parts=list(chunks(data));groups=[]
    for i,(offset,tag,payload) in enumerate(parts):
        if tag!=b'MAPP':continue
        if i+1>=len(parts) or parts[i+1][1]!=b'SE  ':raise ValueError('MAPP lacks adjacent SE table')
        se_offset,_,se_payload=parts[i+1]
        mappings=offset_records(payload);sounds=offset_records(se_payload)
        if len(mappings)!=len(sounds):raise ValueError('MAPP/SE ordinal counts differ')
        rows=[];names=[]
        for ordinal,((relative,record),(se_relative,se_record)) in enumerate(zip(mappings,sounds)):
            name,metadata=named_record(record);names.append(name)
            if not targets or name in targets:
                rows.append(dict(name=name,ordinal=ordinal,record_offset=offset+8+relative,
                    record_size=len(record),metadata_size=len(metadata),
                    record_sha256=hashlib.sha256(record).hexdigest(),
                    metadata_sha256=hashlib.sha256(metadata).hexdigest(),
                    adjacent_se_record_offset=se_offset+8+se_relative,adjacent_se_record_size=len(se_record),
                    adjacent_se_record_sha256=hashlib.sha256(se_record).hexdigest()))
        groups.append(dict(mapp_offset=offset,se_offset=se_offset,count=len(mappings),
                           unique_names=len(set(names)),records=rows))
    if not groups:raise ValueError('no PSP MAPP tables')
    return dict(source_sha256=hashlib.sha256(data).hexdigest(),groups=groups,
        limits=['MAPP packed fields and SE semantics remain undecoded.',
                'SE association is same-ordinal structure, not executed consumer proof.',
                'Names/ordinals are not Xbox motion IDs or proof of new playable moves.'])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path);parser.add_argument('--name',action='append',default=[])
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    output=private_output(args.output);report=inventory(args.input.read_bytes(),args.name)
    output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
