"""Tutorial view model over the shared native story overlay.

Menu row confirmations only navigate. Practice success is exclusively a combat
adapter event. Original instructions retain PSP control names until the combat
stream supplies a verified native control mapping.
"""
from djtt_story_campaign import digest, json_bytes
from djtt_tutorial import GROUPS, GROUP_NAMES, require
from djtt_tutorial_source import instruction_pages, display_text


def view(store, catalog, intro):
    s=store.state;phase=s['phase'];options=[];body='';picture_actor=None
    title='THE TAKEOVER / ROLLINS TRAINING'
    subtitle=f'Training / {s["count"]}/25 learned'
    if store.bootstrap['qualification']!='native-pending':
        title='THE TAKEOVER / PSP REFERENCE TUTORIAL'
    def option(label,kind,**kwargs):options.append(dict(label=label,action=store.action(kind,**kwargs)))
    if phase=='intro':
        page=intro['pages'][s['intro_page']]
        body='\n'.join(page['lines'][:page['declared_line_count']]);subtitle='Rollins' if page['speaker_slot']==2 else 'Created fighter'
        picture_actor=26 if page['speaker_slot']==2 else None
        option('Continue','confirm')
    elif phase=='menu':
        body='Choose lessons in any order. Learned lessons can be practised again.'
        for i,label in enumerate(GROUP_NAMES):option(label,'group',value=i)
        option('Leave training','exit')
    elif phase=='lessons':
        subtitle=f'{GROUP_NAMES[s["group"]]} / {s["count"]}/25 learned'
        body='Choose a lesson to review its instructions.'
        low,high=GROUPS[s['group']]
        for i in range(low,high+1):
            row=catalog['lessons'][i-1]
            option(('[LEARNED] ' if s['flags'][i-1]==1 else '')+display_text(row['title']).strip(),'lesson',value=i)
        option('Back to groups','back');option('Leave training','exit')
    elif phase=='instruction':
        row=catalog['lessons'][s['lesson']-1];pages=instruction_pages(row);number=s['instruction_page']
        subtitle=f'{display_text(row["title"]).strip()} / Instructions {number+1}/{len(pages)}'
        body=pages[number]
        if number+1<len(pages):option('Next page','next')
        if number:option('Previous page','previous')
        option('Begin practice','practice');option('Back to lessons','back');option('Leave training','exit')
    elif phase=='practice':
        row=catalog['lessons'][s['lesson']-1];subtitle=display_text(row['title']).strip()
        body=('Practice setup is waiting for the combat adapter.\n'
              'This lesson has not been marked learned.\n\n'
              'Review another lesson or leave training to continue the campaign.')
        if s['attempt']['detector_policy'] is not None:
            body='Practice is active. Complete the lesson objective, or return to its instructions.'
        option('Return to instructions','cancel')
    elif phase=='success':
        row=catalog['lessons'][s['lesson']-1];subtitle=display_text(row['title']).strip()+' / Learned'
        body='Lesson complete. Your learning progress will be retained when you leave training.'
        option('Return to lessons','confirm')
    elif phase=='exit_prompt':
        body=('All 25 lessons are learned. Return to the campaign?' if all(s['flags']) else
              f'Leave training with {s["count"]}/25 lessons learned?\nYour learned lessons will be kept.')
        option('Return to campaign','confirm');option('Keep training','back')
    else:raise ValueError('exited tutorial has no outstanding training view')
    value=dict(schema='djtt-tutorial-view-1',revision=s['revision'],phase=phase,title=title,
               subtitle=subtitle,body=body,picture_actor=picture_actor,options=options)
    value['token']=digest(json_bytes(dict(binding=store.bootstrap['binding'],view=value)))
    return value


def card(value, *, picture=None):
    token=value['token'];options=value['options']
    require(1<=len(options)<=16,'tutorial view exceeds native menu capacity')
    if len(options)>1:
        # A dedicated generic menu/ACK domain prevents confusion with crew picks.
        require(picture is None,'tutorial menu pictures are not a supported card format')
        header=f'DJTM1\n{token}\n{len(options)}\n'+''.join(o['label']+'\n'for o in options)
    elif picture:
        require(len(picture)==128*135*4,'tutorial portrait extent differs')
        header=f'DJTS5\n{token}\n128 135\nSHA256 {digest(picture)}\n'
    else:header=f'DJTS1\n{token}\n'
    return (header+value['title']+'\n'+value['subtitle']+'\n'+value['body']+'\n').encode('ascii')


def accepted_action(value, trace, ack):
    """Bind disk ACK to an actually drawn/confirmed renderer row, never a lesson."""
    token=value['token'];options=value['options']
    require(trace.pages and trace.pages[-1]==token and trace.acks and trace.acks[-1]==token,
            'tutorial view was not drawn and confirmed')
    if len(options)==1:
        require(ack==f'DJTA1\n{token}\n'.encode('ascii'), 'tutorial page ACK differs')
        index=0
    else:
        rows=[row for t,row in trace.menus if t==token]
        require(len(rows)==1 and 0<=rows[0]<len(options),'tutorial renderer menu row differs')
        index=rows[0]
        require(ack==f'DJTA4\n{token}\n{index}\n'.encode('ascii'),'tutorial menu ACK differs')
    return options[index]['action']
