"""Replay native phone read callbacks into a source hub without rolling offers.

Reads are provisional until the original Save/Quit boundary is observed and a
separate campaign slot transaction publishes them. No wallet/result conversion.
"""
from pathlib import Path
import hashlib
import re
from djtt_story_campaign import digest,json_bytes
from djtt_hub import messages,read_message


def verify_source(hub,services,source):
    from djtt_native_hub_data import source_phone_capsule
    if source.get('schema')=='djtt-native-complete-source-inbox-2':
        from djtt_native_named_map_data import source_named_capsule
        raw,expected=source_named_capsule(hub,services,source['native_profile_index'],source['native_venues'],source['phone_asset'])
    else:
        raw,expected=source_phone_capsule(hub,services,source['native_profile_index'],source['native_venues'],source['phone_asset'])
    if any(source.get(k)!=v for k,v in expected.items()):raise ValueError('native phone display source/portrait/text differs')
    if digest(raw)!=source['capsule_sha256']:raise ValueError('native phone source capsule bytes differ')


def replay(hub,services,source,log,*,require_save=True,require_reads=True):
    verify_source(hub,services,source)
    expected=messages(hub,services);ids=[r['id']for r in expected];flags={r['id']:r['flag']for r in expected}
    token=digest(hub.encode())
    if source.get('schema')not in('djtt-native-complete-source-inbox-1','djtt-native-complete-source-inbox-2'):raise ValueError('native phone source policy differs')
    version=4 if source['schema']=='djtt-native-complete-source-inbox-2'else 3
    if source['hub_sha256']!=token or source['original_queued_messages']!=len(ids):raise ValueError('native phone source snapshot differs')
    events=[];loaded=bound=False;asset_seen=False;cycle=None;pending=None;read_rows=[];saved=exited=False;byte_offset=0
    for raw in Path(log).open('rb'):
        byte_offset+=len(raw)
        if len(raw)>1048576:raise ValueError('native phone trace line exceeds bound')
        line=raw.decode('ascii','replace').strip()
        if line.startswith(('[DJTT-NATIVE-HUB-REFUSE]','[DJTT-NATIVE-HUB] LAUNCH','[DJTT-NATIVE-HUB] RETURN','[DJTT-STORY-CAPTURE]')):raise ValueError('native phone read interval crossed a fault or combat boundary')
        if line.startswith('[FUNCCALL] '):
            call=line[11:].lower().replace(' ','')
            if call.startswith('game.startgame('):raise ValueError('native phone interval started combat')
            if call.startswith('memcard.setcurrentuserindex(')and call!=f"memcard.setcurrentuserindex({source['native_profile_index']},0)":raise ValueError('native phone selected another profile')
            m=re.fullmatch(r'crib.setmessageread\(([0-9]+)\)',call)
            if m:
                if pending is not None:raise ValueError('unconsumed native phone read callback')
                pending=int(m[1])
            if call=='memcard.save(story/crib.swf)':
                if not bound or require_reads and not read_rows:raise ValueError('native Save preceded the phone read interval')
                saved=True;events.append(dict(kind='save',log_end=byte_offset))
            if call=='game.startmainmenu(3)':
                if not saved:raise ValueError('native phone exit preceded Save')
                exited=True;events.append(dict(kind='exit',log_end=byte_offset))
        if not line.startswith('[DJTT-NATIVE-HUB] '):continue
        value=line[len('[DJTT-NATIVE-HUB] '):]
        if value.startswith('loaded '):
            if loaded or value!=f"loaded token={token} profile={source['native_profile_index']} messages={len(ids)} read-only=1":raise ValueError('native phone loaded a different source')
            loaded=True
        elif value.startswith('PHONE '):
            if asset_seen or not loaded or value!=f"PHONE version={version} archive={source['phone_asset']['patched_archive_sha256']} sender-fields=4":raise ValueError('native phone asset/field binding differs')
            asset_seen=True
        elif value.startswith('bound '):
            if not loaded or value!=f"bound native profile={source['native_profile_index']}":raise ValueError('native phone profile binding differs')
            bound=True
        elif value=='RESET':
            if not bound or cycle is not None and cycle!=ids:raise ValueError('native inbox queue iteration differs')
            cycle=[]
        elif value.startswith('NEXT '):
            m=re.fullmatch(r'NEXT id=([0-9]+) flag=([123])',value)
            if not m or cycle is None:raise ValueError('native queue row outside reset')
            identifier,flag=map(int,m.groups())
            if len(cycle)>=len(ids)or identifier!=ids[len(cycle)]or flag!=flags[identifier]:raise ValueError('native queue row/flag differs from source')
            cycle.append(identifier)
        elif value.startswith('READ '):
            m=re.fullmatch(r'READ id=([0-9]+) previous=([123]) volatile-only=1',value)
            if not m or not bound or saved:raise ValueError('native phone read outside open source interval')
            identifier,previous=map(int,m.groups())
            if pending!=identifier or identifier not in flags or flags[identifier]!=previous:raise ValueError('native read callback/received flag differs')
            pending=None;flags[identifier]=3;hub=read_message(hub,identifier)
            row=dict(kind='read',id=identifier,previous=previous,log_end=byte_offset);read_rows.append(row);events.append(row)
    if not loaded or not bound or not asset_seen or pending is not None or(require_reads and not read_rows)or(cycle is not None and cycle!=ids)or(read_rows and cycle!=ids):raise ValueError('native phone trace lacks a complete received queue/read interval')
    if require_save and not(saved and exited):raise ValueError('native phone reads have no original Save/Quit boundary')
    with Path(log).open('rb')as f:log_hash=hashlib.file_digest(f,'sha256').hexdigest()
    return hub,dict(schema='djtt-native-source-phone-read-replay-2'if version==4 else'djtt-native-source-phone-read-replay-1',before_sha256=token,after_sha256=digest(hub.encode()),read_callbacks=read_rows,events=events,received_ids=ids,native_saved=saved,native_exited=exited,offer_refreshes=0,new_fights=0,new_credits=0,log_sha256=log_hash)
