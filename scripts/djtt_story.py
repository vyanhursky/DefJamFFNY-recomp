"""Bounded reader for the audited DJTT EV dialogue records.

This is dialogue storage, not an event VM or a campaign-condition interpreter.
Text and parsed records are donor data; keep exports in private directories.
"""
import hashlib
import struct

EVENT_BYTES = 6596
PAGE_OFFSET, PAGE_BYTES, PAGE_CAPACITY = 36, 328, 20
LINE_BYTES, LINE_CAPACITY = 40, 8
SEQUENCE_BYTES = 276
STAGE_OFFSET, STAGE_BYTES, STAGE_CAPACITY = 12, 60, 3


def information_message(data):
    """TI/DE storage used by 8147c: count followed by six 64-byte lines."""
    if len(data) != 388:
        raise ValueError('information message must be exactly 388 bytes')
    count = struct.unpack_from('<i', data)[0]
    if not 0 <= count <= 6:
        raise ValueError('invalid information line count')
    lines = []
    for index in range(6):
        raw = data[4+64*index:4+64*(index+1)]
        if b'\0' not in raw:
            raise ValueError('unterminated information line')
        text, padding = raw.split(b'\0', 1)
        if any(padding) or (index >= count and text) or any(byte < 32 or byte > 126 for byte in text):
            raise ValueError('unsupported information padding/text')
        if index < count: lines.append(text.decode('ascii'))
    return dict(sha256=hashlib.sha256(data).hexdigest(), lines=lines)


def event_dialogue(data):
    if len(data) != EVENT_BYTES:
        raise ValueError('EV record must be exactly 6596 bytes')
    header = struct.unpack_from('<9i', data)
    count = header[2]
    if not 1 <= count <= PAGE_CAPACITY:
        raise ValueError('invalid declared page count')
    pages = []
    for index in range(PAGE_CAPACITY):
        record = data[PAGE_OFFSET + index * PAGE_BYTES:PAGE_OFFSET + (index + 1) * PAGE_BYTES]
        if index >= count:
            if any(record):
                raise ValueError('nonzero unused page')
            continue
        speaker, lines = struct.unpack_from('<2i', record)
        if not 0 <= speaker < 4 or not 1 <= lines <= LINE_CAPACITY:
            raise ValueError('invalid speaker slot or line count')
        text = []
        for row in range(LINE_CAPACITY):
            raw = record[8 + row * LINE_BYTES:8 + (row + 1) * LINE_BYTES]
            if b'\0' not in raw:
                raise ValueError('unterminated dialogue line')
            content, padding = raw.split(b'\0', 1)
            if any(padding) or (row >= lines and content):
                raise ValueError('nonzero dialogue padding or unused line')
            if any(byte < 32 or byte > 126 for byte in content):
                raise ValueError('unsupported dialogue text encoding')
            text.append(content.decode('ascii'))
        pages.append(dict(speaker_slot=speaker, declared_line_count=lines, lines=text))
    return dict(sha256=hashlib.sha256(data).hexdigest(), header_words=list(header),
                declared_page_count=count, pages=pages)


def event_sequence(data):
    """Read SE stage storage; unknown fields retain offset-based names.

    The original loader copies 276 bytes, and its accessors use three 60-byte
    stage slots at +12. The signed halfword at stage+14 selects an EV record.
    This reader deliberately does not infer fight rules or reward semantics.
    """
    if len(data) != SEQUENCE_BYTES:
        raise ValueError('SE record must be exactly 276 bytes')
    count = struct.unpack_from('<b', data, 9)[0]
    if not 1 <= count <= STAGE_CAPACITY:
        raise ValueError('invalid declared stage count')
    stages = []
    for index in range(count):
        at = STAGE_OFFSET + index * STAGE_BYTES
        stages.append(dict(
            field_00=struct.unpack_from('<i',data,at)[0],
            dialogue_id=struct.unpack_from('<h',data,at+14)[0],
            field_30=struct.unpack_from('<i',data,at+48)[0],
            field_34=struct.unpack_from('<i',data,at+52)[0]))
    return dict(sha256=hashlib.sha256(data).hexdigest(), declared_stage_count=count,
                stages=stages, completion_delta=struct.unpack_from('<b',data,0xe6)[0])


def advance_sequence(sequence, index, result_bit, profile_value):
    """Independent reading of 0x130634; names do not imply campaign semantics.

    Returns the observed status, next index, two state flags and two profile
    bytes. Callers initialize those flags to zero and the prior byte to 0xa5.
    Neither serialization nor fight-result production is modeled here.
    """
    stages=sequence['stages']
    if not 0 <= index < len(stages) or result_bit not in (0,1) or not 0 <= profile_value <= 100:
        raise ValueError('invalid sequence transition inputs')
    current=stages[index]
    end=index==len(stages)-1
    stop=(current['field_00']==1 and current['field_30' if result_bit else 'field_34']==0)
    reward=result_bit and (end or stop)
    value=max(0,min(100,profile_value+sequence['completion_delta'])) if reward else profile_value
    previous=profile_value if reward else 0xa5
    if end:
        return (3,index,0,1,value,previous)
    if stop:
        return (2,index,1,0,value,previous)
    next_stage=stages[index+1]
    status=(1 if next_stage['field_00']==1 else -1) if next_stage['dialogue_id']==-1 else 0
    return (status,index+1,0,0,value,previous)


def advance_story_pages(state, profile, result_flags):
    """Apply 130634 while preserving pre-existing flags and profile bytes."""
    if len(state) != 4096 or len(profile) != 8192:
        raise ValueError('stage advancement requires complete guarded pages')
    sequence = event_sequence(state[0x210:0x324])
    index = struct.unpack_from('<i', state, 0x1f4)[0]
    status, following, stop, end, value, previous = advance_sequence(sequence, index, result_flags & 1, profile[0x44])
    state_out, profile_out = bytearray(state), bytearray(profile)
    struct.pack_into('<i', state_out, 0x1f4, following)
    if end: state_out[0x201] = 1
    elif stop: state_out[0x200] = 1
    if result_flags & 1 and (stop or end):
        profile_out[0x44:0x46] = bytes((value, previous))
    return status, bytes(state_out), bytes(profile_out)
