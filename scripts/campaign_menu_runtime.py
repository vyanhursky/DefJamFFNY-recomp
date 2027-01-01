"""Native campaign menu journal, actual row acknowledgements and cold replay."""
import base64
from pathlib import Path
import json
from campaign_slots import data
from campaign_frontend import CampaignFrontend,card,accepted_action
from djtt_scene_ui import UiTrace
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_campaign_continuous import publish
from djtt_story_checkpoint import encode
from campaign_handoffs import POLICY as HANDOFF_POLICY,menu_guard


def packed_slot(slot):return {**slot,'checkpoint':base64.b64encode(slot['checkpoint']).decode('ascii')}
def unpacked_slot(slot):return {**slot,'checkpoint':base64.b64decode(slot['checkpoint'],validate=True)}


class FrozenLibrary:
    def __init__(self,rows):self.rows=[unpacked_slot(row)for row in rows]
    def slots(self,campaign):return [r for r in self.rows if r['record']['campaign']==campaign]
    def load(self,campaign,slot):
        matches=[r for r in self.rows if r['record']['campaign']==campaign and r['record']['slot']==slot]
        if len(matches)!=1:raise ValueError('menu slot is missing or duplicated')
        return matches[0]


def result_record(result):
    if result is None:return None
    value={k:v for k,v in result.items()if k not in('hub','checkpoint')}
    if 'hub'in result:value['hub_sha256']=digest(result['hub'].encode())
    if 'checkpoint'in result:value['checkpoint_sha256']=digest(encode(result['checkpoint']))
    return json.loads(json_bytes(value))


class MenuRuntime:
    def __init__(self,root,frontend,*,position=0,start_slot=None,guard_handoff=False):
        if type(guard_handoff)is not bool:raise ValueError('invalid menu handoff option')
        self.guard_handoff=guard_handoff
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=False);(self.root/'views').mkdir()
        self.frontend=frontend;self.trace=UiTrace(position);self.events=[];self.shown={};self.queued={};self.finished=None
        initial=dict(schema='defjam-campaign-menu-bootstrap-1',nonce=frontend.nonce,characters=frontend.characters,
            slots=[packed_slot(s)for s in frontend.library.slots('djtt')],log_start=position,start_slot=start_slot)
        if guard_handoff:initial['handoff_policy']=HANDOFF_POLICY
        if frontend.presentation is not None:initial['presentation']=frontend.presentation.record
        if frontend.defer_native_crib:initial['defer_native_crib']=True
        write_once(self.root/'bootstrap.json',json_bytes(initial));self.current=None

    def show(self,path):
        if Path(path).parent.resolve()!=self.root.parent.resolve():
            raise ValueError('menu card/media directory must match the journal parent used by replay')
        self.current=self.frontend.view();token=self.current['token']
        if self.frontend.presentation is not None:
            pixels=self.frontend.presentation.image(self.current)
            if pixels is not None:write_once(Path(path).parent/(token+'.rgba'),pixels)
            typeface=self.frontend.presentation.typeface(self.current)
            if typeface is not None:write_once(Path(path).parent/(token+'.typeface'),typeface)
        raw=card(self.current);write_once(self.root/'views'/(token+'.json'),json_bytes(self.current));write_once(self.root/'views'/(token+'.card'),raw);publish(path,raw)

    def poll(self,log,path,acks,elapsed):
        self.trace.poll(log);value=self.current;token=value['token']
        if token in self.trace.pages:self.shown.setdefault(token,elapsed)
        ack=Path(acks)/(token+'.ack')
        if token not in self.trace.acks:return None
        action=accepted_action(value,self.trace,ack.read_bytes());self.frontend.apply(value,action)
        end=self.trace.position-len(self.trace.rest)
        record=dict(view=token,action=action,log_end=end,result=result_record(self.frontend.result))
        write_once(self.root/f'{len(self.events)+1:04d}.json',json_bytes(record));self.events.append(record)
        if self.frontend.result is not None:
            closing=menu_guard(self.frontend.result)if self.guard_handoff else b''
            if self.guard_handoff:write_once(self.root/'handoff.card',closing)
            publish(path,closing);write_once(self.root/'result.json',json_bytes(result_record(self.frontend.result)));self.finished=elapsed
            return self.frontend.result
        self.show(path);return None

    def qa(self,elapsed,path,inputs,route,*,venue=None):
        value=self.current;token=value['token'];since=self.shown.get(token)
        if since is None or elapsed-since<1:return
        state=self.queued.setdefault(token,dict(index=0,next=elapsed))
        if route=='completed-exit':
            if value['phase']!='complete' or self.frontend.hub is not None:
                raise ValueError('completed-exit QA requires a terminal campaign view')
            wanted=lambda a:a['kind']=='exit'
        elif route=='legacy':wanted=lambda a:a['kind']=='campaign'and a['id']=='djffny'
        elif route in('hub-tour','hub-fight','new-hub','opening-fight','map-fight','source-map-tour'):
            phase=value['phase'];past=[e['action']['kind']for e in self.events]
            if phase=='campaigns':wanted=lambda a:a['kind']=='campaign'and a['id']=='djtt'
            elif phase=='slots':wanted=lambda a:a['kind']==('new'if route=='new-hub'else'slot')
            elif phase=='characters':wanted=lambda a:a['kind']=='character'and next(c for c in self.frontend.characters if c['id']==a['id'])['native_profile_index']==2
            elif phase=='crib':
                target='map'if route in('hub-fight','opening-fight','map-fight')or(route=='source-map-tour'and len({e['action']['venue']for e in self.events if e['action']['kind']=='shop'})<5 and'message'in past)else'messages'if'message'not in past else'map'if'map'not in past else'save'
                wanted=lambda a:a['kind']==target and(target!='save'or a['destination']=='exit')
            elif phase=='messages':
                if value.get('presentation')and not any(o['action']['kind']=='crib'for o in value['options']):
                    required=[o['action']for o,r in zip(value['options'],value['presentation']['rows'])if r['required']]
                    if required:wanted=lambda a:a==required[0]
                    else:
                        pages=[o['action']for o in value['options']if o['action']['kind']=='page']
                        if not pages:raise ValueError('phone exit is blocked without a reachable required message')
                        wanted=lambda a:a==pages[-1]
                else:wanted=lambda a:a['kind']==('crib'if'message'in past else'message')
            elif phase=='message':
                wanted=lambda a:a['kind']==('message_page'if any(o['action']['kind']=='message_page'for o in value['options'])else'messages')
            elif phase=='shop':wanted=lambda a:a['kind']=='map'
            elif phase=='map':
                if route=='source-map-tour':
                    visited={e['action']['venue']for e in self.events if e['action']['kind']=='shop'}
                    next_shop=next((o['action']for o in value['options']if o['action']['kind']=='shop'and o['action']['venue']not in visited),None)
                    wanted=(lambda a:a==next_shop)if next_shop else(lambda a:a['kind']=='crib')
                else:wanted=(lambda a:a['kind']=='venue'and a['venue']==(venue if route=='map-fight'else 6 if route=='opening-fight'else 1))if route in('hub-fight','opening-fight','map-fight')else(lambda a:a['kind']=='crib')
            else:raise ValueError('QA route reached an unexpected menu')
        else:raise ValueError('unknown menu-only QA route')
        choices=[i for i,o in enumerate(value['options'])if wanted(o['action'])]
        if not choices:raise ValueError('QA route has no displayed action')
        selected=choices[0]
        if elapsed<state['next']:return
        if value.get('presentation',{}).get('schema')in('djtt-source-map-presentation-2','djtt-source-map-presentation-3'):
            from djtt_map_presentation import navigation_steps
            steps=state.setdefault('steps',navigation_steps(value['presentation'],selected))
            if state['index']<len(steps):
                sequence=state['index']+1;key=steps[state['index']]
                write_once(Path(inputs)/f'{token}-{sequence:04d}.key',f'DJTI2\n{token}\n{sequence}\n{key}\n'.encode('ascii'))
                state['index']+=1;state['next']=elapsed+.5
            elif state['index']==len(steps)and(not steps or steps[-1]!='Back'):
                write_once(Path(inputs)/(token+'.press'),f'DJTI1\n{token}\n'.encode('ascii'));state['index']+=1
            return
        if state['index']<selected:
            if getattr(self.frontend.presentation,'crib',None)is not None:
                sequence=state['index']+1
                write_once(Path(inputs)/f'{token}-{sequence:04d}.key',f'DJTI2\n{token}\n{sequence}\nDown\n'.encode('ascii'))
            else:
                with Path(path).open('a')as f:f.write('down:160\n')
            state['index']+=1;state['next']=elapsed+.45
        elif state['index']==selected:
            write_once(Path(inputs)/(token+'.press'),f'DJTI1\n{token}\n'.encode('ascii'));state['index']+=1


def replay(root,services,log,acks):
    root=Path(root);b=json.loads((root/'bootstrap.json').read_text());presentation=None
    if 'handoff_policy'in b and b['handoff_policy']!=HANDOFF_POLICY:raise ValueError('campaign handoff policy differs')
    if 'presentation'in b:
        from djtt_phone_presentation import PhonePresentation
        if b['presentation']['schema']=='djtt-source-hub-presentation-1':
            from djtt_map_presentation import HubPresentation
            presentation=HubPresentation(services.args.assets,elf=services.args.elf if b['presentation']['phone']['schema']=='djtt-source-phone-presentation-2'else None,native_crib=bool(b['presentation'].get('native_crib')),source_typeface='typeface'in b['presentation']['phone'],map_navigation=b['presentation']['map']['schema']in('djtt-source-map-presentation-2','djtt-source-map-presentation-3'),map_markers=b['presentation']['map']['schema']=='djtt-source-map-presentation-3')
        else:presentation=PhonePresentation(services.args.assets,source_typeface='typeface'in b['presentation'],elf=services.args.elf if b['presentation']['schema']=='djtt-source-phone-presentation-2'else None)
        if presentation.record!=b['presentation']:raise ValueError('phone source/layout differs from saved presentation')
    front=CampaignFrontend(FrozenLibrary(b['slots']),b['characters'],services,nonce=b['nonce'],start_slot=b.get('start_slot'),presentation=presentation,defer_native_crib=b.get('defer_native_crib',False));trace=UiTrace(b['log_start']);count=0
    for file in sorted(root.glob('[0-9][0-9][0-9][0-9].json')):
        row=json.loads(file.read_text());value=front.view();token=value['token']
        if row['view']!=token or(root/'views'/(token+'.json')).read_bytes()!=json_bytes(value)or(root/'views'/(token+'.card')).read_bytes()!=card(value):raise ValueError('campaign menu view replay differs')
        if presentation is not None and value.get('presentation')is not None:
            pixels=presentation.image(value);path=root.parent/(token+'.rgba')
            if path.read_bytes()!=pixels:raise ValueError('phone atlas bytes differ from source reconstruction')
            typeface=presentation.typeface(value)
            if typeface is not None and(root.parent/(token+'.typeface')).read_bytes()!=typeface:raise ValueError('typeface bytes differ from source reconstruction')
        trace.poll(log,limit=row['log_end'])
        if value.get('presentation')is not None:
            expected=value['presentation']['atlas_sha256']
            blobs=[(h,n)for t,k,h,n in trace.blobs if t==token and k=='rgba']
            w=value['presentation']['width'];h=value['presentation']['height']
            if blobs!=[(expected,w*h*4)]or(token,'rgba')not in trace.page_blobs.get(token,set())or(token,w,h)not in trace.pictures:
                raise ValueError('phone atlas was not source-verified and drawn before its acknowledgment')
            if value['presentation'].get('typeface_sha256'):
                font_blobs=[(h,n)for t,k,h,n in trace.blobs if t==token and k=='typeface']
                if font_blobs!=[(value['presentation']['typeface_sha256'],len(typeface))]or(token,'typeface')not in trace.page_blobs.get(token,set())or token not in trace.typefaces:raise ValueError('source typeface was not verified and drawn before acknowledgment')
        action=accepted_action(value,trace,(Path(acks)/(token+'.ack')).read_bytes())
        if action!=row['action']:raise ValueError('campaign menu selected action differs')
        front.apply(value,action)
        if result_record(front.result)!=row['result']:raise ValueError('campaign menu transition differs')
        count+=1
    if front.result is None or(root/'result.json').read_bytes()!=json_bytes(result_record(front.result)):raise ValueError('campaign menu has no complete verified result')
    if 'handoff_policy'in b and(root/'handoff.card').read_bytes()!=menu_guard(front.result):raise ValueError('campaign handoff card differs from its selected result')
    return front.result,dict(policy='defjam-campaign-menu-bootstrap-1',actions=count,actual_renderer_acknowledgements=True,original_hub_replay_identical=True,new_fights=0,new_credits=0)
