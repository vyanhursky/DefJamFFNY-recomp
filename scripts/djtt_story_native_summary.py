"""Read original native post-result counters; their donor mapping is separate."""
import hashlib
import struct

from djtt_story_capture import read_capture


def read_summary(data,result_data,*,allow_result9=False,match_type=5):
    if match_type not in (2,5,19,21):raise ValueError('unsupported expected native match type')
    return _read_summary(data,result_data,allow_result9=allow_result9,match_type=match_type)


def _read_summary(data,result_data,*,allow_result9,match_type,allow_timeout=False,allow_subway=False,allow_ringout=False):
    # Internal layout reader. New callers must supply their separate admitted
    # initialization domain; the public legacy mode contract stays frozen.
    if len(data)!=2640:raise ValueError('native summary capture must be 2640 bytes')
    h=struct.unpack_from('<16I',data)
    allowed={33}
    if allow_result9:allowed.add(9)
    if allow_timeout:allowed.add(65)
    if allow_subway and match_type==4:allowed.add(257)
    if allow_ringout and match_type==5:allowed.add(2049)
    if (h[:9]!=(0x31534a44,1,64,0x3be160,0x130,4,0x340d58,0x550,match_type)
        or h[11]!=1 or h[12] not in allowed
        or h[13] not in (0x12,0x21) or h[14:]!=(3,0) or h[10]>=60):
        raise ValueError('unsupported native summary layout or result')
    result=read_capture(result_data)
    winner=0 if h[13]==0x21 else 1
    if result['code']!=h[12] or result['match_type']!=match_type or result['clock']!=list(h[9:11]) or result['winners']!=1<<winner:
        raise ValueError('native summary does not match decisive result')
    cache=data[64+4*0x130:];rows=[]
    actors={a['slot']:a for a in result['fighters']}
    if set(actors)!={0,1}:raise ValueError('requires two captured actors')
    for slot in range(2):
        # Original 1A3D50 copies actor+480 to snapshot+B0+slot*C8.
        score=struct.unpack_from('<i',cache,0xb0+slot*0xc8)[0]
        if not 0<=score<=9999999:raise ValueError('native final score outside original clamp')
        raw=data[64+slot*0x130:64+(slot+1)*0x130]
        rows.append(dict(slot=slot,score_at_result=actors[slot]['native_score'],score_at_summary=score,
            score_stable=score==actors[slot]['native_score'],counters_sha256=hashlib.sha256(raw).hexdigest(),
            native_counter_words=list(struct.unpack('<76I',raw))))
    return dict(sha256=hashlib.sha256(data).hexdigest(),result_sha256=result['sha256'],fighters=rows,
        limits=['Original native counter domains and final scores only.',
                'No automatic counter-number, width or bonus-ID translation to PSP.'])
