"""Campaign picker and the first player-driven DJTT hub view model.

Every menu action binds a per-session nonce, revision and complete displayed
view. The native renderer supplies the actual selected-row acknowledgement;
this model never manufactures a confirmation, fight outcome or reward.
"""
import json
import secrets
from campaign_slots import CAMPAIGNS
from djtt_story_campaign import digest,json_bytes
from djtt_phone_presentation import card,accepted_action
from djtt_hub import decode_hub,messages,destinations,read_message,choose_venue
from djtt_story_rewards import read


class CampaignFrontend:
    def __init__(self,library,characters,services,*,nonce=None,start_slot=None,presentation=None,defer_native_crib=False):
        self.presentation=presentation;self.defer_native_crib=defer_native_crib
        self.library=library;self.characters=characters;self.services=services;self.nonce=nonce or secrets.token_hex(32)
        self.phase='campaigns';self.revision=0;self.page=0;self.result=None;self.hub=None;self.slot=None;self.slot_commit=None;self.character=None;self.message=None
        if start_slot is not None:self.open_slot(start_slot)

    def open_slot(self,slot,expected=None):
        record=self.library.load('djtt',slot)
        if expected is not None and record['commit']!=expected:raise ValueError('campaign save changed while selecting; refresh the list')
        character=record['record']['fighter']
        current=next((c for c in self.characters if c['id']==character['id']),None)
        if current is None or current!=character:raise ValueError('saved fighter binding is unavailable or changed; explicit rebinding is required')
        from campaign_pending import is_pending
        from campaign_pending_continuation import is_continued
        if is_pending(record['checkpoint'])or is_continued(record['checkpoint']):
            raise ValueError('saved required fight needs --continuous-native-session; ordinary hub entry cannot resume it')
        if json.loads(record['checkpoint']).get('hub')is not None:
            self.hub=decode_hub(record['checkpoint'],self.services)
            if getattr(self.services.args,'retail_hub_offers',False)and self.hub.proof.get('policy')!='djtt-source-hub-snapshot-2':raise ValueError('legacy cached hub requires explicit original-venue migration before opening with the new policy')
            self.slot=slot;self.slot_commit=record['commit'];self.character=character;self.phase='crib'
            if self.presentation is not None and any(r['flag']==2 for r in messages(self.hub,self.services)):self.phase='messages'
        elif json.loads(record['checkpoint'])['checkpoint']['sources'].get('full_campaign_authored_finale'):
            self.hub=None;self.message=None
            self.slot=slot;self.slot_commit=record['commit'];self.character=character;self.phase='complete'
        else:self.result=dict(kind='resume-djtt-campaign',slot=slot,commit=record['commit'],character=character)

    def options_page(self,rows,options):
        start=self.page*12;options.extend(rows[start:start+12])
        if self.page:options.append(dict(label='Previous page',action=dict(kind='page',value=self.page-1)))
        if start+12<len(rows):options.append(dict(label='Next page',action=dict(kind='page',value=self.page+1)))

    def view(self):
        options=[];title='STORY MODE';subtitle='Choose your campaign';body='Continue an existing story or begin a new one.'
        def option(label,kind,**fields):return dict(label=label[:63],action=dict(kind=kind,**fields))
        if self.phase=='campaigns':
            options=[option(row['title'],'campaign',id=row['id'])for row in CAMPAIGNS]+[option('Exit','exit')]
        elif self.phase=='slots':
            title='THE TAKEOVER';subtitle='Campaign saves';body='Your Fight for NY story progress is kept separately.'
            options.append(option('New campaign','new'))
            rows=[option(v['record']['slot']+' / '+v['record']['fighter']['name'],'slot',slot=v['record']['slot'],commit=v['commit'])for v in self.library.slots('djtt')]
            self.options_page(rows,options);options.append(option('Back','campaigns'))
        elif self.phase=='complete':
            title='THE TAKEOVER';subtitle='Story complete';body=self.character['name']+' / The campaign ending is saved.'
            options=[option('Back to campaigns','campaigns'),option('Quit','exit')]
        elif self.phase=='characters':
            title='THE TAKEOVER';subtitle='Choose your fighter';body='Use an existing fighter. This campaign keeps its own story progress and wallet.'
            options=[option(who['name'],'character',id=who['id'])for who in self.characters]+[option('Back','slots')]
        elif self.phase=='crib':
            title='THE TAKEOVER / CRIB';subtitle=self.character['name'];mail=messages(self.hub,self.services);unread=sum(not r['read']for r in mail)
            body=f'Cash: ${read(self.hub.checkpoint.profile,0x18):,}\nSkill points: {read(self.hub.checkpoint.profile,0x1c):,}'
            options=[option(f'Messages ({unread} unread)','messages'),option('Map','map'),option('Save and return to campaigns','save',destination='campaigns'),option('Save and quit','save',destination='exit')]
        elif self.phase=='messages':
            title='MESSAGE CENTER';subtitle=self.character['name'];body='Choose a message to read.'
            mail=messages(self.hub,self.services)
            if self.presentation is not None:mail=list(reversed(mail))
            rows=[option(('Read / 'if r['read']else'New / ')+r['sender_name']+': '+r['subject'],'message',id=r['id'])for r in mail]
            self.options_page(rows,options)
            if self.presentation is None or not any(r['flag']==2 for r in mail):options.append(option('Back to Crib','crib'))
        elif self.phase=='message':
            title='MESSAGE CENTER';row=next(r for r in messages(self.hub,self.services)if r['id']==self.message)
            subtitle=row['sender_name']+' / '+row['subject'];body='\n'.join(row['lines']);options=[]
            if self.presentation is not None:
                pages=max(1,(len(row['lines'])+3)//4)
                if not 0<=self.page<pages:raise ValueError('phone message page is outside the authored lines')
                body='\n'.join(row['lines'][self.page*4:(self.page+1)*4])or' '
                if self.page+1<pages:options.append(option('Continue','message_page',value=self.page+1))
            if self.presentation is None or self.page+1==pages:options.append(option('Back to messages','messages'))
        elif self.phase=='shop':
            from djtt_hub import venue_labels
            title=venue_labels(self.services.args.assets)[self.shop];subtitle='Shop preview'
            body='This location is available. Shopping and training are not available in this build.'
            options=[option('Back to Map','map')]
        elif self.phase=='map':
            title='NEW YORK / MAP';subtitle='Choose your destination';body='Choose a venue to view its available fight.'
            if self.hub.selection['automatic']:
                body='A story event is waiting.';options=[option('Continue story','automatic')]
            else:
                rows=[option(r['venue_name']+(' / unavailable'if not r['supported']else''),'venue',venue=r['venue'])for r in destinations(self.hub,self.services)]
                if getattr(getattr(self.presentation,'map',None),'navigation',False):
                    routes=self.presentation.map.routes
                    from djtt_hub import venue_labels
                    labels=venue_labels(self.services.args.assets)
                    options.extend(r for r in rows if r['action']['venue']not in routes.shops);options.extend(option(labels[v],'shop',venue=v)for v in routes.shops)
                    if {o['action']['venue']for o in options}!=routes.visible(self.hub.checkpoint.state):raise ValueError('displayed Map destinations differ from original visibility')
                else:self.options_page(rows,options)
            options.append(option('Back to Crib','crib'))
        else:raise ValueError('frontend has no outstanding view')
        if not 1<=len(options)<=(32 if self.phase=='map'and getattr(getattr(self.presentation,'map',None),'navigation',False)else 16):raise ValueError('campaign view exceeds native menu capacity')
        value=dict(schema='defjam-campaign-view-1',revision=self.revision,phase=self.phase,title=title,subtitle=subtitle,body=body or' ',options=options)
        if self.presentation is not None and self.phase in('messages','message','map','crib'):
            value=self.presentation.decorate(value,list(reversed(messages(self.hub,self.services))),message=self.message,page=self.page,**(dict(area=read(self.hub.checkpoint.profile,0xd,'B'))if getattr(getattr(self.presentation,'map',None),'navigation',False)else {}))
        value['token']=digest(json_bytes(dict(nonce=self.nonce,view=value,slot=self.slot,hub=digest(self.hub.encode())if self.hub else None)))
        return value

    def apply(self,value,action):
        if self.result is not None or value!=self.view()or action not in [o['action']for o in value['options']]:raise ValueError('stale or unavailable campaign menu action')
        kind=action['kind'];self.page=action['value']if kind in('page','message_page')else 0
        if kind=='campaign':
            if action['id']=='djffny':self.result=dict(kind='legacy-native-story')
            else:self.phase='slots'
        elif kind in('campaigns','slots','crib','messages','map'):self.phase=kind
        elif kind=='new':self.phase='characters'
        elif kind=='character':self.result=dict(kind='new-djtt-campaign',character=next(c for c in self.characters if c['id']==action['id']))
        elif kind=='slot':
            self.open_slot(action['slot'],action['commit'])
            if self.defer_native_crib and self.hub is not None:self.result=dict(kind='open-djtt-hub',slot=self.slot,commit=self.slot_commit,character=self.character)
        elif kind=='message':self.hub=read_message(self.hub,action['id']);self.message=action['id'];self.phase='message'
        elif kind=='shop':self.shop=action['venue'];self.phase='shop'
        elif kind=='venue':
            selected,proof=choose_venue(self.hub,action['venue'],self.services)
            self.result=dict(kind='start-djtt-fight',slot=self.slot,character=self.character,checkpoint=selected,hub=self.hub,proof=proof)
        elif kind=='automatic':self.result=dict(kind='continue-required-story',slot=self.slot,hub=self.hub,character=self.character)
        elif kind=='save':self.result=dict(kind='save-djtt-hub',slot=self.slot,hub=self.hub,character=self.character,destination=action['destination'])
        elif kind=='exit':self.result=dict(kind='exit')
        elif kind not in('page','message_page'):raise ValueError('unknown campaign menu action')
        self.revision+=1
        return self.result
