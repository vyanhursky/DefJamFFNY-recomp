"""Replay one loaded native phone/Map visit through its actual choice boundary.

No native process, file publication, offer refresh or result is performed.
Candidate source views are reconstructed at their exact capture/send boundaries;
only acknowledged actual read flags can change the loaded source checkpoint.
"""
import json
import re
from pathlib import Path
from djtt_native_phone_span import ReadState
from djtt_native_hub_data import source_phone_capsule,refresh_request
from djtt_story_campaign import digest,json_bytes


def require(value,message):
    if not value:raise ValueError(message)


def replay_visit(hub,services,source,log,start,end,updates,*,require_map=True,return_entry=False,result_cleanup=False):
    require(type(start)is int and type(end)is int and 0<=start<end<=Path(log).stat().st_size,'native visit extent differs')
    require(not result_cleanup or return_entry,'native cleanup requires a returned visit')
    entry=[];wanted_entry=[f'MemCard.SetCurrentUserIndex({source["native_profile_index"]},0)','Controller.ControllerSetup(-1,0,99,0)','Controller.ControllerSetup(0,0,99,0)','Game.StartStoryMode(0,0)']if return_entry else[]
    if result_cleanup:wanted_entry.insert(0,'Battle.EndUserIDThumbCtrl()')
    reader=ReadState(hub,services,source);accepted=hub;accepted_at=start;pending=None;rows=[];capture_at={};send_at={}
    folders=sorted(Path(updates).iterdir())
    require([p.name for p in folders]==[f'{i:04d}'for i in range(1,len(folders)+1)],'native visit update frontier differs')
    for folder in folders:
        captured=json.loads((folder/'capture.json').read_text());sent=json.loads((folder/'sent.json').read_text());request=(folder/'request.txt').read_bytes()
        row=dict(folder=folder,capture=captured,sent=sent,request=request,hash=digest(request),captured=False,published=False,stale=False,acked=False)
        require(captured['request_sha256']==sent['request_sha256']==row['hash']and start<captured['captured_log_end']<=sent['sent_log_end']<end,'native visit capture/send binding differs')
        capture_at.setdefault(captured['captured_log_end'],[]).append(row);send_at.setdefault(sent['sent_log_end'],[]).append(row);rows.append(row)
    tags=[];selections=[];selection=None;selection_token=None;retained=[];acks=[];stales=[];changed=[];position=start
    with Path(log).open('rb')as stream:
        stream.seek(start)
        while position<end:
            raw=stream.readline(min(65537,end-position));position+=len(raw)
            require(raw.endswith(b'\n')and len(raw)<=65536,'native visit cuts a physical trace line')
            text=raw.decode('ascii','replace').rstrip('\r\n');special=False
            if text.startswith('[FE-INJECT-DIRECT] '):
                command=text[len('[FE-INJECT-DIRECT] '):]
                require(len(entry)<len(wanted_entry)and command==wanted_entry[len(entry)],'native returned visit has another direct frontend command')
                entry.append(command);continue
            if return_entry and text.startswith(('[DJTT-NATIVE-HUB] RESET','[DJTT-NATIVE-HUB] NEXT ','[DJTT-NATIVE-HUB] READ ')):require(entry==wanted_entry,'native returned phone appeared before its typed frontend return')
            if text.startswith(('[DJTT-NATIVE-HUB-REFUSE]','[DJTT-STORY-CAPTURE]','[DJTT-PLAN-INITIAL]')):raise ValueError('native visit crossed a refusal or fight boundary')
            if text=='[DJTT-NATIVE-HUB] MAP-RESET':selection=None;selection_token=None
            if text.startswith('[DJTT-NATIVE-HUB] SELECT '):
                match=re.fullmatch(r'\[DJTT-NATIVE-HUB\] SELECT source=([0-9]+) pin=([0-9]+) token=([0-9a-f]{64})',text)
                require(match is not None and match[3]==digest(accepted.encode()),'native visit choice has another accepted source token')
                venue=next((v for v in source['native_venues']if v['source_id']==int(match[1])and v['fe_id']==int(match[2])),None)
                require(venue is not None,'native visit choice is outside cached offered pins')
                selection=dict(source=venue['source_id'],pin=venue['fe_id'],token=match[3],log_end=position,text=text);selection_token=match[3];selections.append(selection);special=True
            if text.startswith('[DJTT-NATIVE-HUB] REFRESH-STALE '):
                count=sum(r['log_end']>accepted_at for r in changed)
                require(pending is not None and pending['published']and not pending['stale']and not pending['acked'],'native visit stale update has no outstanding candidate')
                p=pending;wanted=f'[DJTT-NATIVE-HUB] REFRESH-STALE request={p["hash"]} published={p["capture"]["reads"]} observed={count}; waiting for observed reads'
                require(text==wanted and count>p['capture']['reads'],'native visit stale disposition lacks its actual overtaking reads')
                stale=dict(request_sha256=p['hash'],log_end=position,published=p['capture']['reads'],observed=count)
                require((p['folder']/'stale.json').read_bytes()==json_bytes(stale),'native visit stale artifact differs');p['stale']=True;stales.append(stale);special=True
            if text.startswith('[DJTT-NATIVE-HUB] REFRESH '):
                count=sum(r['log_end']>accepted_at for r in changed)
                require(pending is not None and pending['published']and not pending['stale']and not pending['acked'],'native visit acknowledged a stale or unsent update')
                p=pending;lines=p['request'].decode('ascii').splitlines();wanted=f'[DJTT-NATIVE-HUB] REFRESH from={lines[1]} to={lines[2]} capsule={lines[3]} reads={count} request={p["hash"]}; observed native reads only'
                require(text==wanted and reader.pending is None and reader.hub.encode()==(p['folder']/'hub.json').read_bytes(),'native visit acknowledgment differs from actual complete reads')
                ack=dict(request_sha256=p['hash'],log_end=position,from_token=digest(accepted.encode()),to_token=digest(reader.hub.encode()),text=text)
                require((p['folder']/'ack.json').read_bytes()==json_bytes(ack),'native visit acknowledgment artifact differs');acks.append(ack);accepted=reader.hub;accepted_at=position;p['acked']=True;pending=None;special=True
            if text.startswith('[DJTT-NATIVE-HUB] REFRESH-SELECTION '):
                require(acks and selection is not None,'native visit retained choice lacks its read acknowledgment')
                a=acks[-1];wanted=f'[DJTT-NATIVE-HUB] REFRESH-SELECTION source={selection["source"]} from={a["from_token"]} to={a["to_token"]}; cached offer unchanged'
                require(text==wanted and selection_token==a['from_token'],'native visit retained an unrelated Map choice');selection_token=a['to_token'];retained.append(dict(text=text,log_end=position));special=True
            if special:tags.append(dict(text=text,log_end=position))
            else:
                prior=len(reader.reads);reader.feed(raw,position)
                if len(reader.reads)>prior and reader.reads[-1]['previous']!=3:changed.append(dict(reader.reads[-1]))
            for row in capture_at.get(position,[]):
                require(pending is None or pending['stale'],'native visit replaced an unresolved candidate')
                require(reader.pending is None and reader.cycle==reader.ids,'native visit captured an incomplete phone view')
                count=sum(r['log_end']>accepted_at for r in changed);cap,record=source_phone_capsule(reader.hub,services,source['native_profile_index'],source['native_venues'],source['phone_asset']);request=refresh_request(digest(accepted.encode()),digest(reader.hub.encode()),digest(cap),count)
                require(row['request']==request and row['capture']['reads']==count and(row['folder']/'hub.json').read_bytes()==reader.hub.encode()and(row['folder']/'source.json').read_bytes()==json_bytes(record)and(row['folder']/'capsule.txt').read_bytes()==cap,'native visit candidate differs from callbacks at capture boundary')
                require(row['capture']['supersedes']==(pending['hash']if pending else None),'native visit replacement has no stale predecessor');row['captured']=True;pending=row
            for row in send_at.get(position,[]):
                require(row is pending and row['captured']and not row['published'],'native visit sent an uncaptured or unrelated candidate');row['published']=True
    require(entry==wanted_entry,'native returned visit lacks its complete typed entry')
    following,phone=reader.finish()
    require(pending is None and following.encode()==accepted.encode(),'native visit has unresolved observed read changes')
    if require_map:require(len(selections)==1 and selection is not None,'native visit is not closed at one actual Map choice')
    require(selection is None or selection_token==digest(following.encode()),'native visit Map choice lacks its current source token')
    for row in rows:
        names={'hub.json','source.json','capsule.txt','request.txt','capture.json','sent.json'}|({'ack.json'}if row['acked']else{'stale.json'})
        require(row['captured']and row['published']and(row['acked']or row['stale'])and{p.name for p in row['folder'].iterdir()}==names,'native visit orphaned update artifacts')
    sync=dict(schema='djtt-native-live-phone-sync-1',checkpoint_sha256=digest(following.encode()),synced=True,acks=acks,stales=stales,retained=retained,actual_read_flags=len(changed),offer_refreshes=0,new_fights=0,new_credits=0)
    proof=dict(schema='djtt-native-visit-replay-1',log_start=start,log_end=end,initial_hub_sha256=digest(hub.encode()),final_hub_sha256=digest(following.encode()),phone=phone,sync=sync,selection=None if selection is None else dict(text=selection['text'],log_end=selection['log_end']),venue=None if selection is None else next(dict(v)for v in source['native_venues']if v['source_id']==selection['source']),runtime_tags=tags)
    if return_entry:proof['entry_commands']=entry
    return following,proof
