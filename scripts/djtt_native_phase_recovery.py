"""Narrow bridge for a residual-HP KO loss in the pinned expanded635 first round.

Legacy progression requires zero losing HP. Only byte-identical original
persistent recovery admits that projection; raw result and summary stay intact.
"""
import struct
from djtt_native_automatic import require
from djtt_story_campaign import digest
from djtt_story_result import result_dialogue,retain_health
POLICY='djtt-native-pinned635-ko-recovery-floor-1'


def project(cp,actual,verifier,health_words):
    import djtt_campaign_expanded as expanded
    from djtt_campaign_full import enabled
    stage,count=expanded.validate(cp)
    require(enabled(cp)and cp.sequence==635 and(stage,count)==(0,3)
        and actual['code']==33 and actual['match_type']==21 and(actual['winners'],actual['losers'])==(2,1),
        'pinned635 KO recovery requires its original first-round losing result')
    actors={a['slot']:a for a in actual['fighters']}
    require(set(actors)=={0,1}and actors[0]['character']==97 and actors[1]['character']==28,
        'pinned635 KO recovery actor identities differ')
    actor=actors[0];words=tuple(actor['health_words'])+tuple(actor['limb_words'])
    require(tuple(health_words)==tuple(actor['health_words'])and actor['state']==24
        and actor['capacity']==176.0 and not actor['cpu']and actors[1]['cpu']
        and 0<actor['health']<=actor['capacity'],
        'pinned635 residual health is outside its captured domain')
    raw=struct.pack('<7I',*words);canonical=struct.pack('<7I',0,*words[1:])
    _,front=result_dialogue(cp.state,cp.frontend,0)
    carried=retain_health(cp.state,cp.profile,front,raw,0)
    equivalent=retain_health(cp.state,cp.profile,front,canonical,0)
    require(carried==equivalent,'pinned635 KO health exceeds original recovery floor')
    proof_raw=verifier.result.transfer_health(cp.state,cp.profile,front,raw,0)
    proof_zero=verifier.result.transfer_health(cp.state,cp.profile,front,canonical,0)
    return(0,words[1]),dict(policy=POLICY,kind='pinned635-residual-ko-below-original-recovery-floor',
        native_current_word=words[0],projected_current_word=0,synthetic_zero_health=True,
        raw_health_sha256=digest(raw),canonical_health_sha256=digest(canonical),
        persistent_profile_sha256=digest(carried),original_raw=proof_raw,original_canonical=proof_zero,
        persistent_pages_identical=True,raw_capture_and_summary_preserved=True)
