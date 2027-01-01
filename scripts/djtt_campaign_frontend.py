"""Ordered frontend-action ledger between physical native match serials.

Only renderer acknowledgements advance the scene. The caller controls the next
fight plan and final publication after the complete native save tree restores.
"""
import hashlib
import re
from pathlib import Path

import djtt_campaign_scene as scene
MEDIA_BINDING='sha256-before-display-1'
from djtt_scene_ui import UiTrace
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_checkpoint import encode
from djtt_story_campaign_continuous import publish
from djtt_story_capture import read_capture


def directory(root,after_match,*,scene_only=False,crew_selection=False,actor_selection=False,transaction_id=None):
    if type(after_match) is not int or not 0<=after_match<=100:raise ValueError('invalid parent match serial')
    if sum(bool(v)for v in (scene_only,crew_selection,actor_selection))>1:raise ValueError('frontend action has conflicting kinds')
    suffix='-actor' if actor_selection else '-crew' if crew_selection else '-phase-exit' if scene_only and after_match else ''
    if transaction_id is not None:
        if not isinstance(transaction_id,str)or not re.fullmatch('[0-9a-f]{64}',transaction_id):raise ValueError('invalid frontend transaction id')
        suffix='-txn-'+transaction_id
    return Path(root)/'provisional-actions'/f'after-{after_match:04d}{suffix}'


def capture_line(raw):
    if raw is None:return None
    value=read_capture(raw)
    return (f'[DJTT-STORY-CAPTURE] result={value["code"]} winners={value["winners"]} '
        f'losers={value["losers"]} step={value["step"]} bytes=20416 io_error=0; private raw evidence').encode('ascii')


def window_digest(path,start,end):
    if type(start) is not int or type(end) is not int or not 0<=start<=end:raise ValueError('invalid scene interval')
    sha=hashlib.sha256()
    with Path(path).open('rb') as f:
        f.seek(start);left=end-start
        while left:
            block=f.read(min(left,65536))
            if not block:raise ValueError('scene interval exceeds log')
            sha.update(block);left-=len(block)
    return sha.hexdigest()


def selection_mask(action,ack):
    if not action.get('crew_selection'):return None
    token=action['pages'][0]['token']
    match=re.fullmatch(rb'DJTA2\n'+token.encode('ascii')+rb'\n(0|[1-9][0-9]{0,2})\n',ack)
    if not match:raise ValueError('crew acknowledgment is malformed or belongs to another page')
    mask=int(match[1]);page=action['pages'][0]
    from djtt_campaign_recruitment import selected
    selected(mask,len(page['candidates']),page['maximum'])
    return mask


def fighter_row(action,ack):
    if not action.get('actor_selection'):return None
    token=action['pages'][0]['token']
    match=re.fullmatch(rb'DJTA3\n'+token.encode('ascii')+rb'\n(0|[1-9][0-9]?)\n',ack)
    if not match:raise ValueError('fighter acknowledgment is malformed or belongs to another page')
    row=int(match[1])
    if not 0<=row<len(action['pages'][0]['candidates']):raise ValueError('fighter row outside offered prefix')
    return row


def selection_evidence(action,trace,mask=None,row=None):
    token=action['pages'][0]['token']
    expected_row=[(token,row)]if action.get('actor_selection')and token in trace.acks else []
    expected_mask=[(token,mask)]if action.get('crew_selection')and token in trace.acks else []
    if trace.fighters!=expected_row or trace.crews!=expected_mask:
        raise ValueError('fighter/crew choice differs from renderer selection evidence')


def confirmations(action,accepted,row):
    result=dict(action=action['id'],accepted=accepted)
    if action.get('actor_selection')and accepted:result['selected_row']=row
    return result


def finish(services,cp,parent,accepted,action,mask,row=None):
    if action.get('actor_selection'):return services.complete_frontend(cp,parent,accepted,selected_row=row)
    return (services.complete_frontend(cp,parent,accepted,selected_mask=mask) if action.get('crew_selection')
        else services.complete_frontend(cp,parent,accepted))


def scene_service(services):
    value=getattr(services,'narration_scenes',None)
    args=getattr(services,'args',None);root=getattr(args,'narration_scenes',None)
    if value is None and root is not None:
        from djtt_narration_scene import ScenePacks
        value=ScenePacks(root,args.elf,args.assets);services.narration_scenes=value
    return value


def picture_service(services):
    value=getattr(services,'pictures',None)
    args=getattr(services,'args',None)
    root=getattr(args,'narration_assets',None)
    if value is None and root is not None:
        from djtt_narration_pictures import Pictures
        value=Pictures(root,args.elf,args.assets);services.pictures=value
    return value


def voice_service(services):
    value=getattr(services,'narration_voices',None);args=getattr(services,'args',None)
    root=getattr(args,'narration_voices',None)
    if value is None and root is not None:
        if getattr(args,'narration_scenes',None)is None:raise ValueError('narration voices require source animated scenes')
        from djtt_narration_voice import Voices
        value=Voices(root,args.elf,args.assets.parent)
        scenes=scene_service(services)
        if set(value.records)-set(scenes.records):raise ValueError('required voices need all matching source scenes')
        services.narration_voices=value
    return value


def portrait_service(services):
    value=getattr(services,'story_portraits',None);args=getattr(services,'args',None)
    root=getattr(args,'story_portraits',None)
    if getattr(services,'full_campaign',False)and getattr(args,'full_story_art',False):
        if value is None:
            from djtt_full_portraits import FullPortraits
            value=FullPortraits(args.elf,args.assets,cap_profile=getattr(args,'cap_portrait_profile',None),
                                native_cap=getattr(args,'native_cap_photo',None),
                                native_cap_cache=getattr(args,'native_cap_photo_cache',None));services.story_portraits=value
        return value
    if not root and getattr(args,'cap_portrait_profile',None):raise ValueError('CAP portrait requires story portraits')
    if value is None and root is not None:
        from djtt_story_portraits import Portraits
        value=Portraits(root,args.elf,args.assets,cap_profile=getattr(args,'cap_portrait_profile',None));services.story_portraits=value
    return value


def comic_service(services):
    args=getattr(services,'args',None)
    if getattr(args,'source_dialogue_scroll',False)and not getattr(args,'source_dialogue',False):raise ValueError('source dialogue scroll requires source dialogue')
    if not getattr(args,'source_dialogue',False):return None
    if not getattr(services,'full_campaign',False)or not getattr(args,'takeover_ui',False):raise ValueError('source paper dialogue requires full campaign and Takeover presentation')
    value=getattr(services,'source_comic',None)
    if value is None:
        portraits=portrait_service(services)
        if portraits is None:raise ValueError('source paper dialogue requires source portrait bindings')
        from djtt_comic_presentation import ComicPresentation
        value=ComicPresentation(args.assets,portraits,scroll=getattr(args,'source_dialogue_scroll',False));services.source_comic=value
    return value


def picture_for(services,page,*,cp=None,action=None,row=None):
    if page.get('kind')=='dialogue'and action is not None:
        comic=comic_service(services)
        if comic is not None:return comic.image(cp,action,page,row)
    portraits=portrait_service(services)
    if portraits is not None and action is not None:
        portrait=portraits.image(cp,action,page,row)
        if portrait is not None:return portrait

    scenes=scene_service(services)
    if scenes is not None:
        picture=scenes.image(page)
        if picture is not None:
            voices=voice_service(services)
            if voices is not None:
                voice=voices.voice(page)
                if voice is None:raise ValueError('animated voice page has no qualified source audio')
                picture={**picture,'voice':voice['voice'],'evidence':{**picture['evidence'],'voice':voice['evidence']}}
            return picture
    value=picture_service(services)
    return value.image(page) if value is not None else None


def picture_record(action,number,picture,*,binding=False,takeover=False):
    page=action['pages'][number];data=scene.card(action,number,picture={**picture,'bind_hashes':binding},takeover=takeover)
    evidence={**picture['evidence'],**(dict(media_binding=MEDIA_BINDING)if binding else {})}
    return data,dict(**evidence,token=page['token'],action=action['id'],card_sha256=digest(data))


def validate_pictures(root,path,action,services,trace,*,complete=True,cp=None,row=None):
    expected={};drawn=[];animations=[];voices=[];required_voices=[];blobs={};scroll_tokens=set()
    binding=getattr(services,'media_binding',False)
    takeover=getattr(getattr(services,'args',None),'takeover_ui',False)
    if trace.voice_failures&{p['token']for p in action['pages']}:raise ValueError('required narration has a renderer failure')
    allowed=set(trace.pages)
    if not complete and len(trace.acks)<len(action['pages']):allowed.add(action['pages'][len(trace.acks)]['token'])
    for number,page in enumerate(action['pages']):
        staged=path/(page['token']+'.picture.json')
        if not complete and staged.exists()and page['token']not in allowed:raise ValueError('pending frontend has media staged beyond its next page')
        if not complete and not(path/(page['token']+'.picture.json')).exists()and page['token']not in trace.pages:continue
        picture=picture_for(services,page,cp=cp,action=action,row=row)
        if picture is None:
            if takeover and page['token']in trace.pages and (path/(page['token']+'.card')).read_bytes()!=scene.card(action,number,takeover=True):raise ValueError('drawn text card differs from source')
            continue
        token=page['token'];data,record=picture_record(action,number,picture,binding=binding,takeover=getattr(getattr(services,'args',None),'takeover_ui',False))
        saved=path/(token+'.picture.json')
        suffix='.scene' if 'scene'in picture else '.rgba';raw=picture.get('scene',picture.get('pixels'))
        if complete or saved.exists()or token in trace.pages:
            if not(saved.is_file()and(path/(token+'.card')).is_file()and(Path(root)/(token+suffix)).is_file()):
                raise ValueError('drawn or staged media lacks immutable artifacts')
            if (saved.read_bytes()!=json_bytes(record) or (path/(token+'.card')).read_bytes()!=data
                    or (Path(root)/(token+suffix)).read_bytes()!=raw):
                raise ValueError('narration picture source/card/sidecar differs')
            expected[saved.name]=True
            if binding:blobs[(token,'scene'if 'scene'in picture else 'rgba')]=(digest(raw),len(raw))
            if 'typeface'in picture:
                if(Path(root)/(token+'.typeface')).read_bytes()!=picture['typeface']:raise ValueError('source typeface sidecar differs')
                blobs[(token,'typeface')]=(digest(picture['typeface']),len(picture['typeface']))
            if 'voice'in picture:
                if binding:blobs[(token,'voice')]=(digest(picture['voice']),len(picture['voice']))
                if(Path(root)/(token+'.voice')).read_bytes()!=picture['voice']:raise ValueError('narration voice sidecar differs')
                e=picture['evidence']['voice'];voices.append((token,e['frames'],e['rate'],e['channels']))
        if token in trace.pages:
            drawn.append((token,picture['width'],picture['height']))
            if picture.get('comic',{}).get('scroll'):
                scroll_tokens.add(token)
                views=[(offset,lines)for t,offset,lines in trace.dialogue_views if t==token]
                lines=len(page['body'].split('\n'))
                if not views or any(n!=lines for _,n in views)or(token in trace.acks and views[-1][0]!=max(0,lines-5)):
                    raise ValueError('source dialogue acknowledged before its final rendered window')
            if 'typeface'in picture and token not in trace.typefaces:raise ValueError('paper dialogue typeface was not drawn before acknowledgment')
            if 'voice'in picture:required_voices.append(token)
            if 'scene'in picture:
                e=picture['evidence'];animations.append((token,e['frames'],e['textures'],e['duration_ms']))
    if any(row[0]not in {token for token,_,_,_ in animations}for row in getattr(trace,'cinematic_views',[])):raise ValueError('cinematic viewport has no source animation')
    if {t for t,_,_ in getattr(trace,'dialogue_views',[])}!=scroll_tokens:raise ValueError('unexpected or missing source dialogue scroll evidence')
    if {p.name for p in path.glob('*.picture.json')}!=set(expected) or trace.pictures!=drawn or trace.animations!=animations:
        raise ValueError('narration picture renderer evidence differs')
    if (complete and trace.voices!=voices or not complete and (trace.voices!=voices[:len(trace.voices)]or
            any(t not in [v[0]for v in trace.voices]for t in required_voices))):
        raise ValueError('narration voice renderer evidence differs')
    if binding:
        seen={}
        for token,kind,sha,size in trace.blobs:
            if blobs.get((token,kind))!=(sha,size):raise ValueError('loaded media bytes differ from source-bound artifacts')
            seen[(token,kind)]=True
        for token in trace.pages:
            required={key for key in blobs if key[0]==token}
            if not required<=trace.page_blobs.get(token,set()):raise ValueError('PAGE precedes verified media buffers')
        if complete and set(seen)!=set(blobs):raise ValueError('source media was not loaded by renderer')
        if any(token not in trace.voice_confirms for token in trace.acks if token in [v[0]for v in voices]):
            raise ValueError('voiced ACK lacks its renderer confirmation boundary')



def acknowledgement_directory(root,configured=None):
    if configured is None:return Path(root)/'scene-acks'
    path=Path(configured)
    if path.is_symlink()or not path.resolve().is_relative_to(Path(root).resolve()):raise ValueError('configured scene acknowledgments leave their owned root')
    return path


class PendingScene:
    def __init__(self,root,cp,parent,services,log_start,after_match,*,parent_capture=None,ack_directory=None):
        self.root=Path(root);self.cp,self.parent,self.services=cp,parent,services
        self.action=services.frontend_action(cp,parent)
        self.path=directory(root,after_match,scene_only=self.action.get('scene_only',False),crew_selection=self.action.get('crew_selection',False),actor_selection=self.action.get('actor_selection',False),transaction_id=self.action.get('transaction_id'));self.path.mkdir(parents=True,exist_ok=False)
        self.preview=bool(getattr(services,'preview_only',False))
        if self.preview and(after_match!=0 or self.action.get('parent_evidence')!='supplied-outcome'):raise ValueError('frontend preview requires explicit supplied ancestry and zero local fights')
        if after_match==0 and not(self.action.get('scene_only')is True or self.action.get('pre_fight')is True or self.preview):
            raise ValueError('zero local fights requires an explicit scene-only action')
        self.start,self.after_match=log_start,after_match
        self.late_capture=capture_line(parent_capture)
        self.trace=UiTrace(log_start,self.late_capture)
        self.accepted=();self.done=self.receipt=self.record=None;self.selected_row=None
        self.ack=acknowledgement_directory(self.root,ack_directory);self.ack.mkdir(exist_ok=True)
        for name,value in (('before.json',encode(cp)),('parent-receipt.json',json_bytes(parent)),('action.json',json_bytes(self.action))):
            write_once(self.path/name,value)

    def show(self,card):
        number=len(self.accepted);page=self.action['pages'][number];picture=picture_for(self.services,page,cp=self.cp,action=self.action,row=self.selected_row)
        if picture is None:
            takeover=getattr(getattr(self.services,'args',None),'takeover_ui',False)
            raw=scene.card(self.action,number,takeover=takeover)
            if takeover:write_once(self.path/(page['token']+'.card'),raw)
            publish(card,raw);return
        data,record=picture_record(self.action,number,picture,binding=getattr(self.services,'media_binding',False),takeover=getattr(getattr(self.services,'args',None),'takeover_ui',False))
        # Immutable token sidecar is complete before the atomic card swap.
        suffix='.scene' if 'scene'in picture else '.rgba';raw=picture.get('scene',picture.get('pixels'))
        sidecar=Path(card).parent/(page['token']+suffix)
        if sidecar.exists():
            if sidecar.read_bytes()!=raw:raise ValueError('narration token sidecar already differs')
        else:write_once(sidecar,raw)
        if 'typeface'in picture:
            font_path=Path(card).parent/(page['token']+'.typeface')
            if font_path.exists():
                if font_path.read_bytes()!=picture['typeface']:raise ValueError('typeface token sidecar already differs')
            else:write_once(font_path,picture['typeface'])
        if 'voice'in picture:
            voice_path=Path(card).parent/(page['token']+'.voice')
            if voice_path.exists():
                if voice_path.read_bytes()!=picture['voice']:raise ValueError('narration voice token sidecar already differs')
            else:write_once(voice_path,picture['voice'])
        write_once(self.path/(page['token']+'.picture.json'),json_bytes(record))
        write_once(self.path/(page['token']+'.card'),data)
        publish(card,data)

    def poll(self,log,card):
        if self.record is not None:raise ValueError('completed frontend action cannot advance again')
        self.trace.poll(log)
        if any(t in self.trace.voice_failures for t in [p['token']for p in self.action['pages']]):raise ValueError('required narration audio failed')
        tokens=tuple(p['token'] for p in self.action['pages'])
        expected=tuple(item for token in tokens for item in (('page',token),('ack',token)))
        if (tuple(self.trace.pages)!=tokens[:len(self.trace.pages)] or len(self.trace.pages)>len(tokens)
                or len(self.trace.pages)>len(self.accepted)+1
                or tuple(self.trace.acks)!=tokens[:len(self.trace.acks)]
                or len(self.trace.acks)>len(self.accepted)+1
                or tuple(self.trace.events)!=expected[:len(self.trace.events)]):
            raise ValueError('scene renderer sequence skipped, duplicated or reordered a page')
        token=tokens[len(self.accepted)];ack=self.ack/f'{token}.ack'
        if len(self.trace.acks)==len(self.accepted):return False
        if token not in self.trace.pages or not ack.exists():
            raise ValueError('scene renderer acknowledgment has no matching page/file')
        mask=selection_mask(self.action,ack.read_bytes())
        selecting_actor=self.action.get('actor_selection')and not self.accepted
        if selecting_actor:self.selected_row=fighter_row(self.action,ack.read_bytes())
        selection_evidence(self.action,self.trace,mask,self.selected_row)
        if not self.action.get('crew_selection') and not selecting_actor and ack.read_bytes()!=f'DJTA1\n{token}\n'.encode('ascii'):
            raise ValueError('scene renderer acknowledgment has no matching page/file')
        self.accepted=scene.confirm(self.action,self.accepted,token)
        publish(self.path/'confirmations.json',json_bytes(confirmations(self.action,self.accepted,self.selected_row)))
        if len(self.accepted)!=len(tokens):self.show(card);return False
        if tuple(self.trace.pages)!=tokens:raise ValueError('scene has not displayed every confirmed page')
        validate_pictures(self.root,self.path,self.action,self.services,self.trace,cp=self.cp,row=self.selected_row)
        self.done,self.receipt=finish(self.services,self.cp,self.parent,self.accepted,self.action,mask,self.selected_row)
        write_once(self.path/'complete.json',encode(self.done));write_once(self.path/'receipt.json',json_bytes(self.receipt))
        self.record=dict(schema='djtt-native-frontend-action-1',after_match=self.after_match,
            action=self.action['id'],before_sha256=digest(encode(self.cp)),after_sha256=digest(encode(self.done)),
            receipt_sha256=digest(json_bytes(self.receipt)),accepted=list(self.accepted),
            log_start=self.start,log_end=self.trace.position,
            log_window_sha256=window_digest(log,self.start,self.trace.position),new_fight_result=False)
        if self.preview:self.record['preview_only']=True
        if self.action.get('transaction_id'):self.record['transaction_id']=self.action['transaction_id']
        if self.action.get('scene_only'):self.record['scene_only']=True
        if self.action.get('crew_selection'):self.record.update(crew_selection=True,selected_mask=mask)
        if self.action.get('actor_selection'):self.record.update(actor_selection=True,selected_row=self.selected_row)
        write_once(self.path/'record.json',json_bytes(self.record))
        return True


def replay(root,cp,parent,services,log,record,*,parent_capture=None,ack_directory=None):
    after=record['after_match'];path=directory(root,after,scene_only=record.get('scene_only',False),crew_selection=record.get('crew_selection',False),actor_selection=record.get('actor_selection',False),transaction_id=record.get('transaction_id'))
    action=services.frontend_action(cp,parent);tokens=tuple(p['token'] for p in action['pages'])
    if record.get('transaction_id')!=action.get('transaction_id'):raise ValueError('frontend transaction differs')
    if (record.get('scene_only',False)!=action.get('scene_only',False) or
            record.get('crew_selection',False)!=action.get('crew_selection',False) or
            record.get('actor_selection',False)!=action.get('actor_selection',False)):raise ValueError('frontend action kind differs')
    preview=bool(getattr(services,'preview_only',False))
    if record.get('preview_only',False)!=preview or preview and(after!=0 or action.get('parent_evidence')!='supplied-outcome'):raise ValueError('frontend preview provenance differs')
    if after==0 and not(action.get('scene_only')is True or action.get('pre_fight')is True or preview):raise ValueError('zero local fights requires a scene-only action')
    if (record.get('schema')!='djtt-native-frontend-action-1' or record.get('new_fight_result') is not False
            or record['action']!=action['id'] or record['before_sha256']!=digest(encode(cp))
            or tuple(record['accepted'])!=tokens
            or (path/'before.json').read_bytes()!=encode(cp)
            or (path/'parent-receipt.json').read_bytes()!=json_bytes(parent)
            or (path/'action.json').read_bytes()!=json_bytes(action)
            or (path/'record.json').read_bytes()!=json_bytes(record)):
        raise ValueError('frontend action parent, source or confirmations differ')
    if record['log_window_sha256']!=window_digest(log,record['log_start'],record['log_end']):
        raise ValueError('frontend action renderer interval differs')
    trace=UiTrace(record['log_start'],capture_line(parent_capture));trace.poll(log,record['log_end'])
    expected=tuple(item for token in tokens for item in (('page',token),('ack',token)))
    if tuple(trace.pages)!=tokens or tuple(trace.acks)!=tokens or tuple(trace.events)!=expected:
        raise ValueError('frontend action renderer evidence differs')
    mask=row=None
    for number,token in enumerate(tokens):
        ack=(acknowledgement_directory(root,ack_directory)/f'{token}.ack').read_bytes()
        if action.get('actor_selection')and number==0:
            row=fighter_row(action,ack)
            if row!=record.get('selected_row'):raise ValueError('fighter row differs from its acknowledgment')
        elif action.get('crew_selection'):
            mask=selection_mask(action,ack)
            if mask!=record.get('selected_mask'):raise ValueError('crew choice differs from its acknowledged mask')
        elif ack!=f'DJTA1\n{token}\n'.encode('ascii'):raise ValueError('frontend acknowledgment file differs')
    selection_evidence(action,trace,mask,row)
    validate_pictures(root,path,action,services,trace,cp=cp,row=row)
    done,receipt=finish(services,cp,parent,tokens,action,mask,row)
    if (record['after_sha256']!=digest(encode(done)) or record['receipt_sha256']!=digest(json_bytes(receipt))
            or (path/'complete.json').read_bytes()!=encode(done) or (path/'receipt.json').read_bytes()!=json_bytes(receipt)):
        raise ValueError('frontend action original replay differs')
    try:finish(services,done,parent,tokens,action,mask,row)
    except ValueError:pass
    else:raise AssertionError('frontend action accepted twice')
    return done,receipt


def replay_pending(root,cp,parent,services,log,pending,*,parent_capture):
    """Audit an interrupted action without confirming or publishing anything.

    Recovery must present every page again in a fresh renderer session. The
    old partial prefix provides history, never substitute reward evidence.
    """
    after=pending['after_match']
    action=services.frontend_action(cp,parent);tokens=tuple(p['token']for p in action['pages'])
    path=directory(root,after,scene_only=action.get('scene_only',False),crew_selection=action.get('crew_selection',False),actor_selection=action.get('actor_selection',False),transaction_id=action.get('transaction_id'))
    accepted=tuple(pending['accepted'])
    if (len(accepted)>=len(tokens) or accepted!=tokens[:len(accepted)]
            or (path/'before.json').read_bytes()!=encode(cp)
            or (path/'parent-receipt.json').read_bytes()!=json_bytes(parent)
            or (path/'action.json').read_bytes()!=json_bytes(action)
            or any((path/name).exists()for name in ('record.json','complete.json','receipt.json'))):
        raise ValueError('pending scene source, prefix or uncredited boundary differs')
    confirmations=path/'confirmations.json'
    pending_row=pending.get('selected_row')
    # Earlier local actor probes omitted the row in this prefix file; their
    # immutable renderer interval still binds it independently below.
    row_record=dict(action=action['id'],accepted=accepted)
    if action.get('actor_selection')and accepted and pending_row is not None:row_record['selected_row']=pending_row
    if accepted and (not confirmations.exists() or confirmations.read_bytes()!=json_bytes(row_record)):
        raise ValueError('pending scene confirmation prefix differs')
    start=pending.get('log_start')
    if start is None:
        # Earlier single-fight controls predate the saved offset. Accept only
        # their one unambiguous, exact parent-capture line; never guess among
        # repeated captures in a longer campaign.
        expected=capture_line(parent_capture)+b'\n';matches=[]
        with Path(log).open('rb')as f:
            while line:=f.readline(65537):
                if line==expected:matches.append(f.tell())
        if after!=1 or len(matches)!=1:raise ValueError('legacy pending scene has no unique parent log boundary')
        start=matches[0]
    trace=UiTrace(start,capture_line(parent_capture));trace.poll(log)
    expected=tuple(item for token in tokens for item in (('page',token),('ack',token)))
    if (tuple(trace.acks)!=accepted or tuple(trace.pages)!=tokens[:len(trace.pages)]
            or len(trace.pages)not in (len(accepted),len(accepted)+1)
            or tuple(trace.events)!=expected[:len(trace.events)]):
        raise ValueError('pending scene renderer prefix differs')
    row=mask=None
    for number,token in enumerate(tokens):
        ack=Path(root)/'scene-acks'/f'{token}.ack'
        if token in accepted:
            if not ack.exists():raise ValueError('pending scene acknowledgment file missing')
            if action.get('actor_selection')and number==0:
                row=fighter_row(action,ack.read_bytes())
                if pending_row is not None and pending_row!=row:raise ValueError('pending fighter row differs')
            elif action.get('crew_selection'):mask=selection_mask(action,ack.read_bytes())
            elif ack.read_bytes()!=f'DJTA1\n{token}\n'.encode('ascii'):
                raise ValueError('pending scene acknowledgment file differs')
        elif ack.exists():raise ValueError('pending scene has an unprocessed future acknowledgment')
    selection_evidence(action,trace,mask,row)
    validate_pictures(root,path,action,services,trace,complete=False,cp=cp,row=row)
    return dict(schema='djtt-pending-frontend-audit-1',after_match=after,action=action['id'],
        before_sha256=digest(encode(cp)),parent_receipt_sha256=digest(json_bytes(parent)),
        confirmed_prefix=list(accepted),restart_from_page=0,total_pages=len(tokens),
        log_start=start,log_end=trace.position,log_window_sha256=window_digest(log,start,trace.position),
        new_credits=0,native_launches=0,**(dict(selected_row=row)if action.get('actor_selection')and accepted else {}))
