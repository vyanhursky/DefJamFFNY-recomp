"""Authored DJTT phone records and profile read state; exports stay private."""
import struct
from djtt_story_campaign import digest

COUNT,STRIDE,QUEUE,FLAGS=171,928,0x13c2,0x1317


def text(raw):
    if b'\0'not in raw:raise ValueError('unterminated phone text')
    value,padding=raw.split(b'\0',1)
    if any(padding)or any(c<32 or c>126 for c in value):raise ValueError('invalid phone text/padding')
    return value.decode('ascii')


def records(blob):
    if len(blob)!=COUNT*STRIDE:raise ValueError('phone table requires171 complete928-byte records')
    result=[]
    for index in range(COUNT):
        raw=blob[index*STRIDE:(index+1)*STRIDE];identifier,sender,count=struct.unpack_from('<3i',raw)
        if identifier!=index or not 0<=sender<=83 or not 0<=count<=12:raise ValueError('phone record identity/sender/count differs')
        attachment=text(raw[12:32]);subject=text(raw[32:64]);lines=[text(raw[64+72*n:136+72*n])for n in range(12)]
        # Some authored records contain a nonempty line beyond the declared
        # count. Preserve it as metadata rather than changing what is shown.
        result.append(dict(id=index,sender=sender,subject=subject,lines=lines[:count],
            attachment=attachment,declared_lines=count,unused_nonempty_lines=[n for n in range(count,12)if lines[n]],record_sha256=digest(raw)))
    return result


def queue(profile):
    if len(profile)!=8192:raise ValueError('phone requires the complete campaign profile page')
    result=[]
    for index in range(COUNT):
        identifier=struct.unpack_from('<h',profile,QUEUE+2*index)[0]
        if identifier==-1:continue
        if not 0<=identifier<COUNT:raise ValueError('phone queue identifier outside authored table')
        result.append(dict(queue_index=index,id=identifier,flag=profile[FLAGS+identifier],read=profile[FLAGS+identifier]==3))
    return result


def mark_read(profile,identifier):
    if type(identifier)is not int or identifier not in {row['id']for row in queue(profile)}or profile[FLAGS+identifier]not in(1,2,3):
        raise ValueError('only a received queued message can be marked read')
    result=bytearray(profile);result[FLAGS+identifier]=3;return bytes(result)


def sender_name(identifier,names):
    if 0<=identifier<len(names):return names[identifier]
    if identifier==82:return 'Angel'
    if identifier==83:return 'O.G.'
    raise ValueError('unqualified phone sender identity')
