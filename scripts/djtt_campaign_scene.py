"""Source-bound story confirmation, separate from native fight results.

The first admitted action is SE11's final EV scene and notification. The prior
fight supplies its winning result bit. Confirming pages never creates a fight
capture, performance bonus, health transfer or new match statistic.
"""
from dataclasses import replace

import djtt_campaign_stages as stages
from djtt_story import event_dialogue,advance_story_pages
from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_story_milestones import milestone_notifications
from djtt_story_rewards import apply_rewards,read

POLICY='djtt-se11-scene-confirmation-1'
POLICY_HASH=digest(POLICY.encode('ascii'))
SOURCE='prototype_frontend_scene_policy'
SE11_SHA='37505323bee364658729f4ed5b3ce1f66c228184ff2bf9c66fb6da5e21865341'


def enabled(cp):
    value=cp.sources.get(SOURCE)
    if value is not None and (value!=POLICY_HASH or not stages.enabled(cp)):
        raise ValueError('frontend scene policy or compound prerequisite differs')
    return value is not None


def start(cp,requested=False):
    if enabled(cp) and not requested:raise ValueError('scene checkpoint requires its explicit policy')
    if requested and not stages.enabled(cp):raise ValueError('scene policy requires compound story')
    return replace(cp,sources={**cp.sources,SOURCE:POLICY_HASH}) if requested else cp


def validate(cp,parent):
    cp.validate()
    raw=bytearray(cp.state[0x210:0x324])
    for at in (24,84):raw[at]=0
    if (not enabled(cp) or cp.phase!='awaiting_result' or cp.sequence!=11
            or cp.state[0x219]!=3 or read(cp.state,0x1f4)!=2 or read(cp.state,0x294)!=0
            or cp.profile[0x46]!=1 or cp.state[0x202]!=0
            or cp.sources.get('offered_sequence_11')!=SE11_SHA or digest(raw)!=SE11_SHA
            or read(cp.state,0x2a2,'h')!=963 or read(cp.state,0x2f4,'h')!=4):
        raise ValueError('requires the original-prepared SE11 final scene')
    if (parent.get('schema') not in ('djtt-native-prototype-stage-receipt-1','djtt-prototype-stage-receipt-1')
            or parent.get('original_progression_checked') is not True
            or parent.get('sequence')!=11 or parent.get('stage')!=1 or parent.get('stage_kind')!=1
            or parent.get('won') is not True or parent.get('terminal') is not False
            or parent.get('next_stage')!=2 or parent.get('status')!=0
            or parent.get('output_pages_sha256')!=digest(cp.state+cp.profile+cp.unlocks+cp.frontend)):
        raise ValueError('scene does not follow its verified winning fight receipt')


def terminal_pages(cp,tables):
    status,s,p=advance_story_pages(cp.state,cp.profile,1)
    milestone,s,p=milestone_notifications(s,p)
    if status!=3 or milestone!=-1 or s[0x1f8]:raise ValueError('scene needs an unqualified terminal dispatch')
    before_notification=(s,p,cp.unlocks,cp.frontend)
    s=bytearray(s);s[0x202]=1
    before_reward=(bytes(s),p,cp.unlocks,cp.frontend)
    return before_notification,before_reward,apply_rewards(*before_reward,1,tables)


def manifest(cp,parent,ev,tables):
    validate(cp,parent)
    parsed=event_dialogue(ev)
    if len(parsed['pages'])!=8:raise ValueError('SE11 scene page count differs')
    _,_,after=terminal_pages(cp,tables)
    identifier=digest(json_bytes(dict(policy=POLICY,before=digest(encode(cp)),
        parent_receipt=digest(json_bytes(parent)),ev_sha256=digest(ev))))
    pages=[dict(kind='dialogue',speaker=p['speaker_slot'],body='\n'.join(p['lines'][:p['declared_line_count']]))
           for p in parsed['pages']]
    pages.append(dict(kind='notification',notification=4,
        body=f'Event complete.\nCash reward: ${read(after[1],0x18)-read(cp.profile,0x18)}\nSkill points: {read(after[1],0x1c)-read(cp.profile,0x1c)}\nContinue to apply the event rewards.'))
    for number,page in enumerate(pages):
        page.update(number=number,token=digest(json_bytes(dict(action=identifier,number=number,page=page))))
    return dict(schema='djtt-scene-confirmation-action-1',policy=POLICY,id=identifier,
        before_sha256=digest(encode(cp)),parent_receipt_sha256=digest(json_bytes(parent)),
        event=963,notification=4,pages=pages,inherited_won=True,new_fight_result=False,
        parent_evidence='actual-native-result' if parent.get('played_fight') is True else 'supplied-outcome')


def confirm(action,accepted,token):
    if len(accepted)>=len(action['pages']) or token!=action['pages'][len(accepted)]['token']:
        raise ValueError('scene confirmation is stale, duplicated or out of order')
    return (*accepted,token)


def complete(cp,parent,ev,accepted,tables,*,verifier=None,oracle=None):
    action=manifest(cp,parent,ev,tables)
    if tuple(accepted)!=tuple(p['token'] for p in action['pages']):
        raise ValueError('scene pages and notification have not all been confirmed')
    before_notification,before_reward,after=terminal_pages(cp,tables)
    proof={}
    if oracle:
        proof['scene_dispatch']=oracle.dispatch((cp.state,cp.profile,cp.unlocks,cp.frontend),1)
        proof['notification']=oracle.notification(before_notification,1)
        proof['reward_dispatch']=oracle.reward_dispatch(before_reward,1)
    if verifier:proof['rewards']=verifier.rewards.compare(before_reward,1,expected=after)
    confirmations=digest(json_bytes(dict(action=action['id'],accepted=list(accepted))))
    receipt=dict(schema='djtt-frontend-action-receipt-1',policy=POLICY,sequence=11,stage=2,
        action_sha256=digest(json_bytes(action)),confirmation_sha256=confirmations,
        before_sha256=action['before_sha256'],parent_receipt_sha256=action['parent_receipt_sha256'],
        confirmed_pages=8,notification=4,inherited_won=True,new_fight_result=False,
        authored_cash_delta=read(after[1],0x18)-read(cp.profile,0x18),performance_credit=0,
        milestone_dispatch=-1,terminal=True,original_checks=proof,
        output_pages_sha256=digest(b''.join(after)))
    done=replace(cp,phase='complete',state=after[0],profile=after[1],unlocks=after[2],frontend=after[3],
        receipts=(confirmations,),earnings_receipt=digest(json_bytes(receipt)))
    done.validate()
    return done,receipt


def card(action,number,*,supplied_parent=False,picture=None,takeover=False):
    page=action['pages'][number]
    label='SUPPLIED PRIOR WINS / scene preview' if supplied_parent or action['parent_evidence']=='supplied-outcome' else 'THE TAKEOVER / Story'
    if action.get('dialogue_pages') is not None and label.startswith('SUPPLIED'):
        label='SUPPLIED PRIOR OUTCOME / scene preview'
    if action.get('scene_only') and not label.startswith('SUPPLIED'):label='THE TAKEOVER / Phase transition'
    subtitle=f'Story / page {page.get("dialogue_number",number+1)} of {action.get("dialogue_pages",8)}' if page['kind']=='dialogue' else page.get('subtitle','Event rewards')
    if takeover and page['kind']=='dialogue'and picture is not None and 'comic'in picture:
        from djtt_comic_presentation import card as paper_card
        return paper_card(action,page,picture,label,subtitle)
    if takeover and page['kind']=='dialogue':
        speaker=page['speaker']
        if type(speaker)is not int or not 0<=speaker<=3:raise ValueError('dialogue speaker must be an authored slot')
        if picture is not None and (picture.get('portrait')is not True or(picture['width'],picture['height'])!=(128,135)):raise ValueError('dialogue requires a qualified source portrait')
        subtitle=picture['evidence']['name']if picture else subtitle
        media=('128 135\nSHA256 '+digest(picture['pixels'])+'\n')if picture else''
        return (f'DJTD1\n{page["token"]}\n{speaker//2} {int(picture is not None)}\n{action["id"]}\n{media}{label}\n{subtitle}\n{page["body"]}\n').encode('ascii')
    if picture is not None:
        if page['kind']!='notification'and not(picture.get('portrait')is True and page['kind']=='dialogue'):raise ValueError('illustration requires a notification or source portrait page')
        w,h=picture['width'],picture['height']
        if type(w)is not int or type(h)is not int or not 1<=w<=1024 or not 1<=h<=1024:raise ValueError('invalid picture extent')
        magic='DJTS5'if picture.get('portrait')is True else 'DJTS4'if 'voice'in picture else 'DJTS3' if 'scene'in picture else 'DJTS2'
        if 'voice'in picture and 'scene'not in picture:raise ValueError('narration voice requires an animated scene')
        subtitle=picture['evidence']['name']if picture.get('portrait')is True else 'Story animation preview' if 'scene'in picture else 'Story illustration preview'
        binding=('SHA256 '+digest(picture.get('scene',picture.get('pixels')))+(' '+digest(picture['voice'])if 'voice'in picture else '')+'\n')if picture.get('bind_hashes')else ''
        return (f'{magic}\n{page["token"]}\n{w} {h}\n{binding}{label}\n{subtitle}\n'
            +(page['body']+'\n'if picture.get('portrait')is True else 'Continue when you are ready.\n')).encode('ascii')
    if page['kind']=='fighter':
        labels=''.join(row['label']+'\n'for row in page['candidates'])
        return (f'DJTF1\n{page["token"]}\n{len(page["candidates"])}\n'+labels+
            f'{label}\n{page["subtitle"]}\n{page["body"]}\n').encode('ascii')
    if page['kind']=='crew':
        labels=''.join(row['label']+'\n' for row in page['candidates'])
        magic='DJTC2'if len(page['candidates'])==9 else'DJTC1'
        return (f'{magic}\n{page["token"]}\n{len(page["candidates"])} {page["maximum"]}\n'+labels+
            f'{label}\n{page["subtitle"]}\n{page["body"]}\n').encode('ascii')
    return f'DJTS1\n{page["token"]}\n{label}\n{subtitle}\n{page["body"]}\n'.encode('ascii')
