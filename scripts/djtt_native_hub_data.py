"""Build read-only native frontend text capsules from source-checked DJTT data.

This module does not choose events, mark messages read, launch games or publish
campaign slots. Capsules and original movie metadata stay outside Git.
"""
import importlib.util
from pathlib import Path
import re
from djtt_story_campaign import digest

SCHEMA='djtt-native-hub-read-only-capsule-1'


def field(value,capacity):
    if not isinstance(value,str)or any((ord(c)<32 and c!='\n')or ord(c)>126 or c in'^#'for c in value):
        raise ValueError('native text contains an unqualified literal/control character')
    result='@'+value.replace('&','^').replace('\n','#')
    if len(result)>=capacity:raise ValueError('native text field exceeds capacity')
    return result


def capsule(token,profile,messages,*,venues=None):
    if not isinstance(token,str)or not re.fullmatch('[0-9a-f]{64}',token):raise ValueError('native capsule requires a checkpoint token')
    if type(profile)is not int or not 0<=profile<=3:raise ValueError('native profile index differs')
    if not isinstance(messages,list)or len(messages)>171:raise ValueError('native message count differs')
    lines=[token,str(profile),str(len(messages))];seen=set()
    for row in messages:
        if set(row)!={'id','flag','from','subject','body'}:raise ValueError('native message fields differ')
        identifier,flag=row['id'],row['flag']
        if type(identifier)is not int or not 0<=identifier<=170 or identifier in seen or type(flag)is not int or flag not in(1,2,3):raise ValueError('native message identity/read flag differs')
        seen.add(identifier);lines.extend([str(identifier),str(flag),field(row['from'],65),field(row['subject'],129),field(row['body'],1200)])
    version=1
    if venues is not None:
        if not isinstance(venues,list)or len(venues)>34:raise ValueError('native venue count differs')
        version=2;lines.append(str(len(venues)));source_seen=set();front_seen=set()
        for row in venues:
            if set(row)!={'source_id','fe_id','description'}:raise ValueError('native venue fields differ')
            source,front=row['source_id'],row['fe_id']
            if type(source)is not int or not 0<=source<=28 or source in source_seen:raise ValueError('source venue identity differs')
            if type(front)is not int or not 0<=front<=33 or front in front_seen:raise ValueError('native venue pin identity collides')
            source_seen.add(source);front_seen.add(front);lines.extend([str(source),str(front),field(row['description'],257)])
    payload=('\n'.join(lines)+'\n').encode('ascii')
    result=f'DJNH{version}\n'.encode('ascii')+digest(payload).encode('ascii')+b'\n'+payload
    if len(result)>262144:raise ValueError('native capsule exceeds bound')
    return result


def host_sender_labels(host):
    spec=importlib.util.spec_from_file_location('native_hub_apt',Path(__file__).with_name('apt-dump.py'));apt=importlib.util.module_from_spec(spec);spec.loader.exec_module(apt)
    archive=Path(host)/'screens/screens.viv'
    raw,const,movie,characters,name=apt.load_movie(str(archive),'screens/story/msgCentr.big')
    references={v['character']for c in characters if c is not None for frame in c.get('frames',[])for kind,v in frame if kind=='PlaceObject'and v.get('name')=='senderThumbs'}
    if len(references)!=1:raise ValueError('native sender thumbnail binding differs')
    sprite=characters[next(iter(references))]
    if sprite is None or sprite['type']!='Sprite':raise ValueError('native sender thumbnail sprite differs')
    labels=[v['name']for frame in sprite['frames']for kind,v in frame if kind=='FrameLabel']
    if len(labels)!=len(set(labels))or not labels:raise ValueError('native portrait labels missing or duplicated')
    return labels,dict(movie='screens/story/msgCentr.big',apt_sha256=digest(raw),sprite=next(iter(references)),labels=labels)


def sender_label(name,labels):
    def key(s):return re.sub('[^A-Z0-9]','',s.upper())
    exact=[s for s in labels if key(s)==key(name)]
    if len(exact)==1:return exact[0]
    # Original host labels may omit the first name, e.g. Henry Rollins -> ROLLINS.
    suffix=[s for s in labels if name.upper().endswith(' '+s.upper())]
    if len(suffix)!=1:raise ValueError('sender has no unique native portrait label: '+name)
    return suffix[0]


def launch_request(token,venue,serial,checkpoint,plan_hash):
    """Bind one verified prelude's typed plan to the actual native Map choice."""
    for value in(token,checkpoint,plan_hash):
        if not isinstance(value,str)or not re.fullmatch('[0-9a-f]{64}',value):raise ValueError('native launch digest differs')
    if type(venue)is not int or not 0<=venue<=28 or type(serial)is not int or serial!=1:raise ValueError('native startup request identity differs')
    return f'DJNL1\n{token}\n{venue}\n{serial}\n{checkpoint}\n{plan_hash}\n'.encode('ascii')


def return_request(token,serial,plan_hash,result_hash,summary_hash,capsule_hash):
    """Release a checked native return only after a physical result and summary."""
    for value in(token,plan_hash,result_hash,summary_hash,capsule_hash):
        if not isinstance(value,str)or not re.fullmatch('[0-9a-f]{64}',value):raise ValueError('native return digest differs')
    if type(serial)is not int or serial!=1:raise ValueError('native return serial differs')
    return f'DJNR1\n{token}\n{serial}\n{plan_hash}\n{result_hash}\n{summary_hash}\n{capsule_hash}\n'.encode('ascii')


def source_capsule(hub,services,profile,venues,message_ids):
    """Export an explicit received/read subset and offered destinations only."""
    from djtt_hub import messages,destinations
    mail=messages(hub,services);labels,portraits=host_sender_labels(services.args.host)
    selected=[r for r in mail if r['id']in message_ids]
    if {r['id']for r in selected}!=set(message_ids)or any(r['flag']!=3 for r in selected):raise ValueError('native capsule requires its declared already-read received messages')
    offered={r['venue']for r in destinations(hub,services)if r['supported']}
    if any(r['source_id']not in offered for r in venues):raise ValueError('native capsule destination is not currently source-offered')
    rows=[dict(id=r['id'],flag=r['flag'],**{'from':sender_label(r['sender_name'],labels)},subject=r['subject'],body='\n'.join(r['lines']))for r in selected]
    token=digest(hub.encode());raw=capsule(token,profile,rows,venues=venues)
    record=dict(schema='djtt-native-source-hub-capsule-1',hub_sha256=token,native_profile_index=profile,capsule_sha256=digest(raw),selected_messages=rows,original_queued_messages=len(mail),native_venues=venues,native_portraits=portraits)
    return raw,record



def text_field(value,capacity):
    """Native CSimpleParam processes escapes only with a leading @ marker."""
    if not isinstance(value,str)or any((ord(c)<32 and c!='\n')or ord(c)>126 for c in value):raise ValueError('native source text contains an unqualified control/non-ASCII character')
    if '&'not in value and not value.startswith('@'):result=value
    else:
        if '^'in value or '#'in value:raise ValueError('native processed text has ambiguous literal markup')
        result='@'+value.replace('&','^').replace('\n','#')
    if len(result)>=capacity:raise ValueError('native source text exceeds capacity')
    return result


def phone_capsule(token,profile,messages,venues,archive_hash):
    """V3: complete display names, independent portrait labels, lossless text."""
    for value in(token,archive_hash):
        if not isinstance(value,str)or not re.fullmatch('[0-9a-f]{64}',value):raise ValueError('native source/asset digest differs')
    if type(profile)is not int or not 0<=profile<=3:raise ValueError('native profile identity differs')
    if not isinstance(messages,list)or len(messages)>171:raise ValueError('native inbox count differs')
    lines=[token,str(profile),archive_hash,str(len(messages))];seen=set()
    for r in messages:
        if set(r)!={'id','flag','from','portrait','subject','body'}:raise ValueError('native inbox fields differ')
        if type(r['id'])is not int or not 0<=r['id']<=170 or r['id']in seen or type(r['flag'])is not int or r['flag']not in(1,2,3):raise ValueError('native message identity differs')
        portrait=r['portrait']
        if not isinstance(portrait,str)or not re.fullmatch('[A-Z0-9 ._-]{1,64}',portrait):raise ValueError('native portrait label differs')
        seen.add(r['id']);lines.extend([str(r['id']),str(r['flag']),*[text_field(r[k],c).encode('ascii').hex()for k,c in [('from',65),('subject',129),('body',1200)]],portrait])
    # Reuse V2's exact destination validation without changing its old codec.
    legacy=capsule(token,profile,[],venues=venues).split(b'\n',2)[2].decode('ascii').splitlines()[3:]
    lines+=legacy
    payload=('\n'.join(lines)+'\n').encode('ascii');raw=b'DJNH3\n'+digest(payload).encode()+b'\n'+payload
    if len(raw)>262144:raise ValueError('native complete inbox capsule exceeds bound')
    return raw


def source_phone_capsule(hub,services,profile,venues,asset_proof):
    from djtt_hub import messages,destinations
    from djtt_native_phone_assets import NEUTRAL,ORIGINAL_APT
    transition=asset_proof.get('native_map_transition')
    if transition is not None:
        from djtt_native_map_transition import require_projection
        require_projection(transition['policy'],venues)
    labels,original=host_sender_labels(services.args.host)
    if asset_proof['original_apt_sha256']!=ORIGINAL_APT or asset_proof['original_portraits']!=labels or asset_proof['neutral_label']!=NEUTRAL:raise ValueError('patched native phone asset provenance differs')
    offered={r['venue']for r in destinations(hub,services)if r['supported']}
    if any(r['source_id']not in offered for r in venues):raise ValueError('native inbox destination is not source-offered')
    rows=[];missing=[]
    for r in messages(hub,services):
        if r.get('sender')==83 and asset_proof.get('og_portrait_label'):
            portrait=asset_proof['og_portrait_label']
        else:
            try:portrait=sender_label(r['sender_name'],labels)
            except ValueError:portrait=NEUTRAL;missing.append(dict(id=r['id'],sender=r['sender_name']))
        body=' '.join(' '.join(r['lines']).split()) if asset_proof.get('native_wrap') else '\n'.join(r['lines'])
        rows.append(dict(id=r['id'],flag=r['flag'],**{'from':r['sender_name']},portrait=portrait,subject=r['subject'],body=body))
    token=digest(hub.encode());raw=phone_capsule(token,profile,rows,venues,asset_proof['patched_archive_sha256'])
    record=dict(schema='djtt-native-complete-source-inbox-1',hub_sha256=token,native_profile_index=profile,capsule_sha256=digest(raw),selected_messages=rows,original_queued_messages=len(rows),native_venues=venues,native_portraits=original,phone_asset=asset_proof,neutral_portraits=missing,read_publication=False)
    return raw,record



def required_match_request(bank,menu,profile,nonce,token,source,pin,event):
    """Bind a required encounter to its current owned profile and Crib scope."""
    from djtt_native_session_data import hexfield
    from djtt_native_named_map_data import FRONTENDS
    if not hexfield(bank,16) or not all(hexfield(value,64) for value in (nonce,token)):
        raise ValueError('native required match session identity differs')
    for value,low,high in ((menu,1,0xffffffff),(profile,0,3),(source,0,23),(pin,0,38),(event,1,1269)):
        if type(value) is not int or not low<=value<=high:
            raise ValueError('native required match context differs')
    if FRONTENDS.get(source)!=pin:raise ValueError('native required match venue differs')
    return f'DJMQ2\n{bank}\n{menu}\n{profile}\n{nonce}\n{token}\n{source}\n{pin}\n{event}\n'.encode('ascii')


def launch_epoch_request(token,venue,serial,checkpoint,plan_hash):
    """Explicit V2; preserve the frozen V1 single-fight admission contract."""
    if type(serial)is not int or not 1<=serial<=100:raise ValueError('native epoch serial differs')
    lines=launch_request(token,venue,1,checkpoint,plan_hash).decode('ascii').splitlines();lines[0]='DJNL2';lines[3]=str(serial)
    return ('\n'.join(lines)+'\n').encode('ascii')


def return_epoch_request(token,serial,plan_hash,result_hash,summary_hash,capsule_hash):
    if type(serial)is not int or not 1<=serial<=100:raise ValueError('native return epoch serial differs')
    lines=return_request(token,1,plan_hash,result_hash,summary_hash,capsule_hash).decode('ascii').splitlines();lines[0]='DJNR2';lines[2]=str(serial)
    return ('\n'.join(lines)+'\n').encode('ascii')



def refresh_request(token,next_token,capsule_hash,reads):
    """No offer refresh: a new source token for actual observed phone reads."""
    for value in(token,next_token,capsule_hash):
        if not isinstance(value,str)or not re.fullmatch('[0-9a-f]{64}',value):raise ValueError('native read-refresh digest differs')
    if token==next_token or type(reads)is not int or not 1<=reads<=171:raise ValueError('native read-refresh change/count differs')
    return f'DJNU1\n{token}\n{next_token}\n{capsule_hash}\n{reads}\n'.encode('ascii')
