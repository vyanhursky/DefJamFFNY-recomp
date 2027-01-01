"""Opt-in SE635 crew choice, original appends, then deferred event rewards.

This research frontend replaces presentation only. Candidates and append health
are read from the audited donor. No native fight result or performance credit
is produced by selecting recruits, including the legal empty selection.
"""
from dataclasses import replace
import struct

import djtt_campaign_expanded as expanded
from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_story_rewards import read,apply_rewards,f32

POLICY='djtt-se635-bronx-recruitment-1'
POLICY_HASH=digest(POLICY.encode('ascii'))
SOURCE='prototype_crew_recruitment_policy'
CANDIDATES=(21,13,18,52,54,55,58,63)
LABELS=('Crack','Crazy Legs','Elephant Man','Sean Paul','Skull','Slick Rick','Solo','Trejo')
INITIAL=(27,46,57)


def enabled(cp):
    value=cp.sources.get(SOURCE)
    if value is not None and (value!=POLICY_HASH or not expanded.enabled(cp)):
        raise ValueError('crew policy or expanded prerequisites differ')
    return value is not None


def start(cp,requested=False):
    if enabled(cp) and not requested:raise ValueError('crew checkpoint requires its explicit policy')
    if requested and not expanded.enabled(cp):raise ValueError('crew recruitment requires expanded story')
    return replace(cp,sources={**cp.sources,SOURCE:POLICY_HASH}) if requested else cp


def crew(profile):
    values=profile[0x1535:0x1544]
    count=next((i for i,v in enumerate(values) if v==255),15)
    if any(v!=255 for v in values[count:]) or any(v>=68 for v in values[:count]):
        raise ValueError('crew must be a contiguous valid roster prefix')
    return tuple(values[:count])


def selected(mask,count=8,maximum=8):
    if type(mask) is not int or not 0<=mask<(1<<count) or mask.bit_count()>maximum:
        raise ValueError('crew selection is outside the offered rows/capacity')
    return tuple(i for i in range(count) if mask&(1<<i))


def append(profile,identifiers,roster_cores,wpar_stats):
    """Model30c48 for bounded valid IDs; caller checks offer membership/count.

    Deliberately retain original first-free-slot behavior, including its lack
    of duplicate detection. The admitted SE635 frontend has unique offers.
    """
    out=bytearray(profile)
    if len(out)!=8192 or len(roster_cores)!=68:raise ValueError('crew append tables/profile differ')
    for identifier in identifiers:
        if type(identifier) is not int or not 0<=identifier<68:raise ValueError('invalid recruit ID')
        try:slot=out[0x1535:0x1544].index(255)
        except ValueError:continue
        core=roster_cores[identifier]
        if type(core) is not int or not 0<=core<len(wpar_stats):raise ValueError('recruit core outside WPAR')
        endurance=wpar_stats[core][7] if core<86 else 5
        hp=f32(f32(f32(endurance)*f32(12.8))+176)
        out[0x1535+slot]=identifier
        struct.pack_into('<7f',out,0xa8+28*slot,hp,hp,50,50,50,50,50)
    return bytes(out)


def validate(cp,parent):
    cp.validate()
    if (not enabled(cp) or cp.phase!='complete' or cp.sequence!=635 or cp.profile[0xd]!=0
            or cp.profile[0x46]!=0 or cp.state[0x202]!=1 or read(cp.state,0x1f4)!=2
            or crew(cp.profile)[:3]!=INITIAL or len(crew(cp.profile))>14
            or any(i not in CANDIDATES for i in crew(cp.profile)[3:]) or digest(expanded.authored(cp.state,3))!=expanded.SE635_SHA
            or cp.earnings_receipt!=digest(json_bytes(parent))
            or parent.get('policy')!=expanded.POLICY or parent.get('awaiting_crew_selection') is not True
            or parent.get('rewards_applied') is not False or parent.get('terminal') is not False
            or parent.get('output_pages_sha256')!=digest(cp.state+cp.profile+cp.unlocks+cp.frontend)
            or type(parent.get('inherited_won')) is not bool
            or parent.get('original_checks',{}).get('dispatch',{}).get('queue')!=['0xb1bc0','0xb1ca4',7]):
        raise ValueError('crew choice requires its verified unrewarded SE635 notification')


def manifest(cp,parent):
    validate(cp,parent)
    identifier=digest(json_bytes(dict(policy=POLICY,before=digest(encode(cp)),parent=digest(json_bytes(parent)))))
    page=dict(number=0,kind='crew',subtitle='Crew recruitment / The Bronx',
        body='Choose any recruits to join your crew. Keeping your current crew is allowed.\nConfirm the selection to finish this event.',
        candidates=[dict(roster=i,label=n) for i,n in zip(CANDIDATES,LABELS)],maximum=min(8,14-len(crew(cp.profile))))
    page['token']=digest(json_bytes(dict(action=identifier,number=0,page=page)))
    return dict(schema='djtt-crew-selection-action-1',policy=POLICY,id=identifier,
        before_sha256=digest(encode(cp)),parent_receipt_sha256=digest(json_bytes(parent)),
        event=-1,notification=-1,pages=[page],crew_selection=True,inherited_won=parent['inherited_won'],
        new_fight_result=False,parent_evidence='actual-native-result' if parent.get('parent_evidence')=='actual-native-result' else 'supplied-outcome')


def complete(cp,parent,accepted,mask,oracle):
    action=manifest(cp,parent);page=action['pages'][0]
    if tuple(accepted)!=(page['token'],):raise ValueError('crew choice remains unconfirmed')
    indices=selected(mask,len(page['candidates']),page['maximum']);ids=tuple(CANDIDATES[i] for i in indices)
    pages=(cp.state,cp.profile,cp.unlocks,cp.frontend);flags=int(parent['inherited_won'])
    offer=oracle.offer(cp.state,cp.profile)
    recruited=append(cp.profile,ids,oracle.roster_cores,oracle.wpar_stats)
    added=(cp.state,recruited,cp.unlocks,cp.frontend)
    persistence=oracle.persist(pages,flags,mask,added)
    dispatch,_=oracle.dispatch_family(added,flags,entry=0xb4974,expected=added)
    if dispatch['boundary']!='0x133ff4':raise ValueError('recruitment reward dispatch differs')
    proof=oracle.finish_notification(added,flags)
    if proof['queue']!=['0x125a64','0x125b4c',0]:raise ValueError('crew completion callback queue differs')
    after=apply_rewards(*added,flags,oracle.tables)
    confirmation=digest(json_bytes(dict(action=action['id'],accepted=list(accepted),selected_mask=mask)))
    receipt=dict(schema='djtt-crew-selection-receipt-1',policy=POLICY,sequence=635,stage=2,
        before_sha256=digest(encode(cp)),parent_receipt_sha256=digest(json_bytes(parent)),
        action_sha256=digest(json_bytes(action)),confirmation_sha256=confirmation,
        selected_mask=mask,recruited_ids=list(ids),crew_before=list(crew(cp.profile)),crew_after=list(crew(after[1])),
        inherited_won=bool(flags),parent_evidence=action['parent_evidence'],
        terminal=True,rewards_applied=True,new_fight_result=False,performance_credit=0,
        authored_cash_delta=read(after[1],0x18)-read(cp.profile,0x18),
        authored_dp_delta=read(after[1],0x1c)-read(cp.profile,0x1c),milestone_dispatch=-1,
        original_checks=dict(offer=offer,persistence=persistence,dispatch=dispatch,complete_callback=proof),
        output_pages_sha256=digest(b''.join(after)))
    sources={k:v for k,v in cp.sources.items() if k!='expanded_pending_notification'}
    sources['crew_recruitment_completed_635']=confirmation
    done=replace(cp,phase='complete',state=after[0],profile=after[1],unlocks=after[2],frontend=after[3],
        sources=sources,receipts=(confirmation,),earnings_receipt=digest(json_bytes(receipt)))
    done.validate();return done,receipt
