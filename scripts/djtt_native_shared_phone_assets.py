"""Build a private shared Message Center from the owner's FFNY dump.

Only a read-only native source-version reply selects the four-field portrait
lookup. The original three-field stock lookup and other consumers stay intact.
Legacy source-only phone recipes remain frozen. Outputs are never shipped here.
"""
import struct,importlib.util
from pathlib import Path
from djtt_native_entry_assets import Code
from djtt_native_phone_assets import append_blank_frame,NEUTRAL,ORIGINAL_APT,big,refpack_literals,MOVIE
from hd_assets import archive_entries,unpack_refpack
from djtt_story_campaign import digest
POLICY='djtt-native-shared-phone-1'
ORIGINAL_CONST='b3aa53fb8969db7be63864a546b2b609cc990fec1dc32848e91a39419c2dc9dc'
PATCHED_APT='f4b6159ec3b3c971db1da3668d8b97900040b966ca9f6ac8c36337d0fbd7127b'
PATCHED_CONST='f079fc60977636b0726f0932508e3346aafd4db1d711275c41e283016b0f429e'
TAKEOVER_POLICY = 'djtt-native-takeover-phone-2'
TAKEOVER_APT = 'b334ad498f8f6ef1a25255ff17f5d10433bb74ca24e0594a8215ac852af4d8ac'
TAKEOVER_CONST = '78e06d6253796cd6308eea0971c142911b1c1a77451ea5765d34959c441c1a0f'
STORY_ELEMENT_CALLS = (0x31ec, 0x36c6)
INBOX_TRACE_CONSTANT = 36
FORCED_SCAN = 0x37c1
FORCED_SCAN_BODY = 0x37d4
FORCED_SCAN_END = 0x381c
FORCED_STEP = 0x3815
FORCED_LOOP_BACK = 0x3818


def _newest_first(raw, out):
    """Scan the newest-first inbox backward when collecting required pages."""
    if (raw[FORCED_SCAN:FORCED_SCAN_BODY] != bytes.fromhex(
            'a2 28 59 3c ae 28 ae 19 af 1a af 1b 48 12 9d 48 00 00 00')
            or raw[FORCED_STEP:FORCED_SCAN_END] != bytes.fromhex('50 1d 99 a9 ff ff ff')
            or any(raw[call:call + 2] != b'\xb0\x73' for call in STORY_ELEMENT_CALLS)):
        raise ValueError('original Takeover inbox or required pager scan differs')
    scan = Code(FORCED_SCAN, {})
    scan.emit(0xa2, 40, 0xae, 25, 0xaf, 26, 0xaf, 27, 0x51, 0x3c)  # var i = _root.aMessages.length - 1
    scan.label('loop')
    scan.emit(0xae, 40, 0x59, 0x48)  # i < 0
    scan.jump(0x9d, 'end')
    scan.labels['end'] = FORCED_SCAN_END
    replacement = scan.finish()
    if len(replacement) != FORCED_SCAN_BODY - FORCED_SCAN:
        raise ValueError('Takeover required pager scan extent differs')
    out[FORCED_SCAN:FORCED_SCAN_BODY] = replacement
    out[FORCED_STEP] = 0x51  # decrement i
    struct.pack_into('<i', out, FORCED_LOOP_BACK, scan.labels['loop'] - FORCED_SCAN_END)
    for call in STORY_ELEMENT_CALLS:
        out[call + 1] = INBOX_TRACE_CONSTANT
    return (set(range(FORCED_SCAN, FORCED_SCAN_BODY))
            | {FORCED_STEP, *(call + 1 for call in STORY_ELEMENT_CALLS)}
            | set(range(FORCED_LOOP_BACK, FORCED_SCAN_END)))


def _portrait(c):
    c.string('Campaign.PhoneV3()')
    c.method('FuncCall', 1, result=True)
    c.string('1')
    c.emit(0x49)
    c.jump(0x9d, 'source')
    c.var('message')
    c.number(1)
    c.string('getTypeFrom')
    c.emit(0x3d, 0x3e)
    c.label('source')
    c.var('message')
    c.number(1)
    c.string('getID')
    c.emit(0x3d, 0x3e)


def _inbox(c):
    # The retail loader publishes reset/next events in source order. Reverse
    # both parallel arrays after it loads, keeping ID/flag and content paired.
    c.number(0)
    c.string('getStoryElements')
    c.emit(0x3d, 0x17)
    for array in ('aMessages', 'messageContent'):
        c.var('_root')
        c.string(array)
        c.emit(0x4e)
        c.number(1)
        c.string('djttReverseRows')
        c.emit(0x3d, 0x17)
    c.ret()


def _reverse_rows(c):
    def get_row(index):
        c.var('rows')
        c.var(index)
        c.emit(0x4e)

    c.string('first')
    c.number(0)
    c.emit(0x3c)
    c.string('last')
    c.var('rows')
    c.string('length')
    c.emit(0x4e, 0x51, 0x3c)
    c.label('loop')
    c.var('first')
    c.var('last')
    c.emit(0x48, 0x12)
    c.jump(0x9d, 'done')
    c.string('row')
    get_row('first')
    c.emit(0x3c)
    c.var('rows')
    c.var('first')
    get_row('last')
    c.emit(0x4f)
    c.var('rows')
    c.var('last')
    c.var('row')
    c.emit(0x4f)
    for index, step in (('first', 0x50), ('last', 0x51)):
        c.string(index)
        c.var(index)
        c.emit(step, 0x1d)
    c.jump(0x99, 'loop')
    c.label('done')
    c.ret()

def patch_movie(raw, const, *, takeover=False):
    if digest(raw) != ORIGINAL_APT or digest(const) != ORIGINAL_CONST:
        raise ValueError('original phone APT/constants differ')
    spec = importlib.util.spec_from_file_location('shared_phone_apt', Path(__file__).with_name('apt-dump.py'))
    apt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(apt)
    entry, rows = apt.parse_const(const)
    movie = apt.parse_character(raw, entry)
    sprite = apt.read_characters_list(raw, movie)[89]
    if (rows[91].type != 1 or rows[91].value != 'getViewedSubject(_root.aMessages[messageIndex]) = '
            or raw[0x30d9:0x30db] != b'\xa2\x2b'):
        raise ValueError('phone trace/portrait call binding differs')

    constants = bytearray(const)
    struct.pack_into('<I', constants, 32 + 91 * 8 + 4, len(constants))
    constants += b'djttMessagePortrait\0'
    sprite_offset = sprite['offset']
    sprite_action = sprite['frames'][0][0][1]['instructions_at']
    out = bytearray(append_blank_frame(raw, sprite_offset, sprite_action, NEUTRAL))
    out[0x30da] = 91

    def append(blob):
        out.extend(bytes((-len(out)) % 4))
        pos = len(out)
        out.extend(blob)
        return pos

    texts = ('_root', 'message', 'FuncCall', 'Campaign.PhoneV3()', '1', 'getID',
             'getTypeFrom', 'djttMessagePortrait')
    functions = [('djttMessagePortrait', 'message', _portrait)]
    frames = struct.unpack_from('<I', raw, movie['offset'] + 12)[0]
    allowed = set(range(sprite_offset + 8, sprite_offset + 16)) | set(range(frames, frames + 8)) | {0x30da}
    used_constants = {91}
    if takeover:
        if rows[INBOX_TRACE_CONSTANT].value != '_root.aMessages.length = ':
            raise ValueError('original Takeover inbox trace constant differs')
        struct.pack_into('<I', constants, 32 + INBOX_TRACE_CONSTANT * 8 + 4, len(constants))
        constants += b'djttNewestFirst\0'
        texts += ('djttNewestFirst', 'getStoryElements', 'djttReverseRows', 'aMessages',
                  'messageContent', 'rows', 'first', 'last', 'row', 'length')
        functions += [('djttNewestFirst', None, _inbox), ('djttReverseRows', 'rows', _reverse_rows)]
        used_constants.add(INBOX_TRACE_CONSTANT)
        allowed |= _newest_first(raw, out)

    strings = {text: append(text.encode('ascii') + b'\0') for text in texts}
    parameters = {name: append(struct.pack('<I', strings[arg])) if arg else 0
                  for name, arg, _ in functions}
    action_at = append(b'')
    for name, arg, body in functions:
        out.append(0x9b)
        append(b'')
        code = Code(len(out) + 24, strings)
        body(code)
        instructions = code.finish()
        out += struct.pack('<6I', strings[name], int(arg is not None), parameters[name],
                           len(instructions), 0x98765432, 0x12345678)
        out += instructions
    out.append(0)
    item = append(struct.pack('<II', 1, action_at))
    count, items = struct.unpack_from('<II', raw, frames)
    old = struct.unpack_from(f'<{count}I', raw, items)
    # Frame one can open a required message synchronously. Install the helper
    # before any of the original actions execute in the Takeover movie.
    actions = (item, *old) if takeover else (*old, item)
    array = append(struct.pack(f'<{count + 1}I', *actions))
    struct.pack_into('<II', out, frames, count + 1, array)

    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(raw, out))):
        raise ValueError('unrelated phone APT byte changed')
    _, updated = apt.parse_const(bytes(constants))
    if [(x.type, x.value) for i, x in enumerate(updated) if i not in used_constants] != [
            (x.type, x.value) for i, x in enumerate(rows) if i not in used_constants]:
        raise ValueError('unrelated phone constant changed')
    expected = (TAKEOVER_APT, TAKEOVER_CONST) if takeover else (PATCHED_APT, PATCHED_CONST)
    apt_sha, const_sha = digest(out), digest(constants)
    if (apt_sha, const_sha) != expected:
        raise ValueError('phone recipe fingerprint differs')

    labels = [data['name'] for frame in sprite['frames']
              for kind, data in frame if kind == 'FrameLabel']
    proof = dict(policy=POLICY, original_portraits=labels, neutral_label=NEUTRAL,
                 original_apt_sha256=ORIGINAL_APT, patched_apt_sha256=apt_sha,
                 original_const_sha256=ORIGINAL_CONST, patched_const_sha256=const_sha,
                 stock_portrait_function='getTypeFrom', source_portrait_function='getID',
                 portrait_call_operand=0x30da, trace_constant_rebound=91, native_activation_qualified=False)
    if takeover:
        proof.update(policy=TAKEOVER_POLICY, inbox_order='newest-first', required_order='source-queue',
                     portrait_helper_before_initialization=True)
    return bytes(out), bytes(constants), proof


def patch_archive(blob, *, assets=None):
 rows=list(archive_entries(blob));matches=[i for i,(n,_)in enumerate(rows)if n==MOVIE]
 if len(matches)!=1:raise ValueError('shared phone archive entry differs')
 index=matches[0];original=unpack_refpack(rows[index][1]);parts=list(archive_entries(original));lookup=dict(parts)
 if len(lookup)!=len(parts):raise ValueError('shared phone duplicate member')
 apt,const,proof=patch_movie(lookup['msgCentr.apt'],lookup['msgCentr.const'])
 replacements={'msgCentr.apt':apt,'msgCentr.const':const}
 changed=[(n,replacements.get(n,b)) for n,b in parts]
 if assets is not None:
  from djtt_native_phone_og import LABEL, MOVIE as portrait_movie, replace_icon, texture
  takeover_apt, takeover_const, takeover_proof = patch_movie(
      lookup['msgCentr.apt'], lookup['msgCentr.const'], takeover=True)
  alternate={'apt':takeover_apt,'const':takeover_const,'o':lookup['msgCentr.o'],
             'xsh':replace_icon(lookup['msgCentr.xsh'],texture(assets))}
  changed.extend((f'{portrait_movie}.{extension}',data) for extension,data in alternate.items())
  proof.update(takeover_phone=takeover_proof, og_portrait_label=LABEL,phone_movie=portrait_movie,native_wrap=True,member_alignment=16)
 rebuilt=big(changed,original[:4],alignment=proof.get('member_alignment',1))
 if assets is not None:
  offset=16
  for name,_ in changed:
   start=struct.unpack_from('>I',rebuilt,offset)[0]
   if start%16:raise ValueError(f'phone archive member {name} lost native alignment')
   offset+=9+len(name)
 rows[index]=(MOVIE,refpack_literals(rebuilt));output=big(rows,blob[:4])
 if list(archive_entries(unpack_refpack(dict(archive_entries(output))[MOVIE])))!=changed:raise ValueError('shared phone archive round-trip differs')
 if [(n,digest(b))for n,b in archive_entries(output)if n!=MOVIE]!=[(n,digest(b))for n,b in archive_entries(blob)if n!=MOVIE]:raise ValueError('shared phone changed another movie')
 return output,dict(**proof,original_archive_sha256=digest(blob),patched_archive_sha256=digest(output),unchanged_outer_movies=len(rows)-1,unchanged_inner_assets=[n for n,b in parts if n not in replacements])
