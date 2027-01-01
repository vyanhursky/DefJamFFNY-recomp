"""Payout-equivalent projection for the qualified no-action opening losses.

This deliberately has no offense conversion. It requires pristine move history,
use counts, score/accumulator and all action counters; admits at most one native
OUCH reaction; and refuses a comeback threshold boundary. The remaining unknown
crowd/comeback values are checked as an equivalence class by original DJTT bonus
code. The representative summary is a financial witness, not exact combat replay.
"""
import hashlib
import struct
from djtt_story_campaign import digest,encode
from djtt_story_capture import read_capture
from djtt_story_native_summary import read_summary
from djtt_story_settlement import DonorProjection
from djtt_story_rewards import read,write
from djtt_story_bonuses import summary_bonuses


class PassiveLossProjector:
    policy='djtt-no-action-loss-payout-class-1'
    opponents={1:74,1169:53}
    def __init__(self,bonus_oracle,summary_bytes):
        self.bonuses=bonus_oracle;self.summary_bytes=summary_bytes

    def __call__(self,before,capture,run):
        if before.sequence not in self.opponents:raise ValueError('unsupported passive-loss event')
        result=read_capture(capture)
        if (result['winners']!=2 or result['losers']!=1 or result['code']!=33 or result['match_type']!=5 or
                not 0<result['step']<=1000000 or len(result['fighters'])!=2):
            raise ValueError('requires the bounded ordinary two-player loss')
        player,opponent=result['fighters']
        if (player['slot']!=0 or opponent['slot']!=1 or player['cpu'] or not opponent['cpu'] or
                player['character']!=97 or opponent['character']!=self.opponents[before.sequence] or player['health']!=0):
            raise ValueError('passive native actor identity/control/health differs')
        raw=self.summary_bytes(run)
        summary=read_summary(raw,capture)
        if digest(raw)!=run.get('summary_capture_sha256') or summary!=run.get('native_summary'):
            raise ValueError('passive summary identity differs')
        native=summary['fighters'][0];fields=native['native_counter_words']
        if native['score_at_result'] or native['score_at_summary']:raise ValueError('native offense score requires semantic replay')
        actor=capture[64+0x3e0:64+0x3e0+0x12e8]
        if (read(actor,0x484,'I') or any(read(actor,0x49c+4*i) for i in range(10)) or
                any(read(actor,0x4c4+4*i)!=-1 for i in range(10)) or any(actor[0x1030:0x10ca]) or
                any(read(actor,at) for at in (0x1024,0x1028,0x102c))):
            raise ValueError('nonpristine native score/history/use evidence requires semantic replay')
        # 53: native OUCH/down-reaction accounting (not donor offense);
        # 60: native timer; 61: guarded comeback maximum; 63: native world
        # scalar used by Inferno; 75: first-to-fall flag. All action/first-attack/
        # first-Blazin/finish/use/repetition counters must remain zero.
        allowed={53,60,61,63,75}
        if any(value for i,value in enumerate(fields) if i not in allowed) or fields[53]>1:
            raise ValueError('unmapped native action counter requires semantic replay')
        if fields[75]!=1 or any(struct.unpack_from('<I',raw,64+slot*304+75*4)[0] for slot in (1,2,3)):
            raise ValueError('first-to-fall participant domain differs')
        if not 0<=fields[61]<=38:raise ValueError('comeback threshold requires health-event replay')
        seconds=result['clock'][0]*60+result['clock'][1]
        if seconds>32767:raise ValueError('donor elapsed counter would wrap')
        witness=bytearray(90);write(witness,58,fields[61],'H');write(witness,62,seconds,'H');write(witness,88,1,'H')
        expected=summary_bonuses(witness,1,0)
        if expected!=((38,-1000),):raise AssertionError('passive-loss witness has unexpected bonus')
        # Native x87 truncation versus donor float32 multiplication can differ
        # by one near an integer boundary. This is below the first positive
        # comeback tier (40). Crowd is deliberately unknown, in its qualified
        # -100..100 clamp. Execute every integer combination in the class.
        hashes=[]
        for comeback in (fields[61],fields[61]+1):
            for crowd in range(-100,101):
                member=bytearray(witness);write(member,58,comeback,'H');write(member,60,crowd,'H')
                if summary_bonuses(member,1,0)!=expected:raise AssertionError('passive payout is not invariant')
                hashes.append(self.bonuses.check(bytes(member),1,0))
        qualification=dict(policy=self.policy,
            scope='Complete player-zero payout equivalence; representative summary is not exact combat replay.',
            native_summary_sha256=summary['sha256'],native_counter_sha256=native['counters_sha256'],
            native_reaction_count=fields[53],native_comeback_maximum=fields[61],
            donor_comeback_interval=[fields[61],fields[61]+1],donor_crowd_interval=[-100,100],
            unknown_fields_affect_payout=False,original_bonus_cases=len(hashes),original_bonus_calls=2*len(hashes),
            class_digest=hashlib.sha256(''.join(hashes).encode()).hexdigest(),
            excluded=['Native Inferno world scalar/fire bonus','Native timer as donor elapsed',
                      'Native final score as donor combat score','Offensive/defensive actions or wins'])
        return DonorProjection(digest(encode(before)),digest(capture),bytes(witness),0,1,qualification)
