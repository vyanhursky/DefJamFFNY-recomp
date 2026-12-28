"""Explicit source adapter into the original pinned post-phase CAP tournament.

Uses the unchanged DJNA7 physical stage/lineup wire. Existing full-CAP source
admission remains separate and does not accept the older expanded controller.
"""
from djtt_native_cap_chain import scope as full_scope,edge as cap_edge
from djtt_native_automatic import require
from djtt_story_campaign import digest
from djtt_story_rewards import read
POLICY='djtt-native-source-pinned-expanded-cap-scene-next-1'


def scope(cp,plan):
    if cp.sequence!=635:return full_scope(cp,plan)
    import djtt_campaign_expanded as expanded
    stage,count=expanded.validate(cp)
    require(stage==0 and count==3 and plan.get('sequence')==635
        and plan.get('venue')==6 and plan['presentation'].get('native_match_type')==21
        and 'limb_words'in plan and not any(k in plan for k in('native_player','physical_venue','mixed','unreleased_prefight'))
        and plan['compound']['stage']==stage and plan['compound']['stage_count']==count
        and all(read(cp.state,0x21c+60*i)==1 and read(cp.state,0x224+60*i,'b')==-1 for i in range(count)),
        'expanded CAP phase adapter requires pinned first round and original CAP actors')
    lineup=cp.sources.get('expanded_resolved_635')
    require(lineup==digest(cp.state[0x210:0x324]),'expanded CAP resolved lineup differs')
    return dict(event=635,stage=stage,count=count,lineup=lineup,kinds=[1]*count)


def edge(cp,following,plan,next_plan):
    require(cp.sequence==172 and following.sequence==635,
        'expanded CAP phase adapter is limited to source172 into635')
    return cap_edge(cp,following,plan,next_plan,scope_check=scope)


def admission(root,services,parent,actions,results,events,log,profile):
    from djtt_native_source_admission import replay
    return replay(root,services,parent,actions,results,events,log,profile,policy=POLICY,
        allowed_events=frozenset(range(1270)),cap_chain=True,expanded_cap=True)
