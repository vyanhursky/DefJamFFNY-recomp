"""Opening-loss earnings from ordered original combat boundaries.

This first active policy admits catch-grapple awards and the observed weak
strike contact caller. Attempts are evidence, never donor
contacts. Unknown scored moves or other counter families refuse settlement.
"""
import hashlib
import struct
from djtt_combat_capture import read_combat
from djtt_combat_counters import xbox_event,xbox_history,psp_event,psp_history
from djtt_combat_score import award_move,native_ordinary_award,repetition_factor
from djtt_story_campaign import digest,encode,json_bytes
from djtt_story_capture import read_capture
from djtt_story_native_summary import read_summary
from djtt_story_rewards import read,write
from djtt_story_bonuses import summary_bonuses
from djtt_story_settlement import DonorProjection


def contact_events(state,kind,flags):
    """Counter calls immediately after original 222338's shared flag tests."""
    if (state,kind)!=(69,1):
        raise ValueError('unmapped native contact caller')
    if not flags&4:return ()
    return (19,)


def pristine_history(actor):
    return (all(read(actor,0x49c+4*i)==0 for i in range(10)) and
            all(read(actor,0x4c4+4*i)==-1 for i in range(10)) and
            not any(actor[0x1030:0x10ca]) and
            all(read(actor,at)==0 for at in (0x1024,0x1028,0x102c)))


def replay(trace,oracles,*,observed_resets=False,bounded_clashes=False,paired_getups=False,front_contacts=False,normal_counters=False):
    """Reconcile every P1 score/counter edge, then replay donor semantics."""
    if paired_getups and (not observed_resets or bounded_clashes):
        raise ValueError('paired get-up policy requires explicit resets without recursive clashes')
    if front_contacts and not paired_getups:raise ValueError('front contacts require the paired get-up policy')
    if normal_counters and not front_contacts:raise ValueError('normal counters require the front get-up policy')
    required=0xfe if paired_getups else 0x7e if observed_resets else 0x3e
    if trace['initial'].header[13]!=required:raise ValueError('required combat observer coverage is absent')
    initial=trace['initial'];final=trace['final']
    initial_fields=struct.unpack('<76I',initial.counters[:304])
    if (read(initial.actor,0x480) or read(initial.actor,0x484) or
            any(v for i,v in enumerate(initial_fields) if i!=58) or initial_fields[58]!=100 or
            not pristine_history(initial.actor)):
        raise ValueError('active trace needs pristine opening score/counters/history')
    actors=[bytearray(0x15f0),bytearray(0x15f0)]
    for slot,a in enumerate(actors):
        write(a,0x18,slot)
        for i in range(10):write(a,0xd50+4*i,-1)
    actors=tuple(map(bytes,actors));counters=bytes(180);proofs=[];awards=[];contacts=[];reset_details=[];reactions=[]
    # Only leaf score-adder returns may change the tracked financial fields;
    # only original counter/history returns may change the P1 counter row.
    previous=initial
    if paired_getups and any(row.other_actor is None or read(row.other_actor,0x2c)!=74 or
            not row.other_actor[0x937]&1 for row in trace['records']):
        raise ValueError('paired opening opponent identity changed')
    for row in trace['records'][1:]:
        score=lambda r:(read(r.actor,0x480,'I'),read(r.actor,0x484,'I'))
        caption_clear=(score(row)[0]==score(previous)[0] and score(row)[1]==0 and read(row.actor,0x47c,'H')==0)
        # Original 1BC8E0 consumes the caption accumulator/dirty word while
        # preserving total480. It does not reverse combat earnings.
        if score(row)!=score(previous) and not (row.kind==2 and row.phase==1) and not caption_clear:
            raise ValueError('unobserved native score mutation')
        # 1A6A10 also writes native timer60 directly. It is excluded from the
        # donor summary (which uses the captured match clock), never aliased.
        financial=lambda r:r.counters[:240]+r.counters[244:304]
        if financial(row)!=financial(previous) and not (row.kind in (3,4) and row.phase==1):
            raise ValueError('unobserved native counter mutation')
        if read(row.actor,0x28)!=0 or read(row.actor,0x2c)!=97 or row.actor[0x937]&1:
            raise ValueError('native player identity changed during combat')
        previous=row
    history_ranges=[(a.serial,b.serial) for a,b in trace['pairs'] if a.kind in ((4,6) if observed_resets else (4,))]
    def history_bytes(a):return a[0x49c:0x4ec]+a[0x1024:0x10ca]
    clears=[]
    for previous,row in zip(trace['records'],trace['records'][1:]):
        if history_bytes(previous.actor)!=history_bytes(row.actor) and not any(lo<row.serial<=hi for lo,hi in history_ranges):
            if observed_resets:raise ValueError('unobserved native history mutation')
            expected=bytearray(previous.actor)
            for i in range(10):write(expected,0x49c+4*i,0);write(expected,0x4c4+4*i,-1)
            if history_bytes(expected)!=history_bytes(row.actor):raise ValueError('unobserved native history mutation')
            clears.append(row.serial)
    # 1BCA50 clears history separately from retained per-match use counts.
    # Observed array resets are unambiguous here because no later award can
    # consume an uncertain history state within an observation gap.
    if not observed_resets and clears and any(a.kind==1 and a.serial>=min(clears) for a,b in trace['pairs']):
        raise ValueError('award after uninstrumented history reset needs a fuller trace')
    for before,after in sorted(trace['pairs'],key=lambda pair:pair[1].serial if pair[0].kind==5 else pair[0].serial):
        kind=before.kind;argument=before.header[13]
        if kind==6:
            if not observed_resets:raise ValueError('history reset requires the explicit-reset policy')
            if before.header[9]!=0x1a62c1:raise ValueError('unmapped history-reset caller')
            proofs.append(oracles.native_history_clear(before,after))
            old=actors[0]
            proofs.append(oracles.reset_history(actors));a=bytearray(actors[0])
            for i in range(10):write(a,0xd28+4*i,0);write(a,0xd50+4*i,-1)
            actors=(bytes(a),actors[1]);clears.append(before.serial)
            reset_details.append(dict(serial=before.serial,caller=before.header[9],state=read(before.actor,0x30),
                effective=before.actor[0x49c:0x4ec]!=after.actor[0x49c:0x4ec],
                native_use_count=read(before.actor,0x102c),donor_use_count=read(old,0x1460),
                donor_score=read(old,0xd0c)))
        elif kind==3:
            world=struct.unpack('<f',struct.pack('<I',before.header[14]))[0]
            expected=xbox_event(before.actor,before.counters,0,argument,world)
            if after.actor!=before.actor or after.counters!=expected:
                raise ValueError('native counter boundary differs from complete writer')
            proofs.append(oracles.counter(before.actor,before.counters,argument,world))
            if argument==53:
                reactions.append((read(before.actor,0x30),before.header[9]))
        elif kind==4:
            expected_actor,expected=xbox_history(before.actor,before.counters,0,before.descriptor)
            if after.actor!=expected_actor or after.counters!=expected:
                raise ValueError('native history boundary differs')
            if paired_getups:proofs.append(oracles.native_history(before,after))
            descriptor,metadata=oracles.descriptor(before)
            a=bytearray(actors[0]);write(a,0x70,metadata['donor_motion']);actors=(bytes(a),actors[1])
            proofs.append(oracles.history(actors,counters,descriptor))
            actors,counters=psp_history(actors,counters,0,descriptor)
        elif kind==2:
            if not before.header[5]:raise ValueError('unmapped direct native score adder')
            expected=bytearray(before.actor)
            write(expected,0x480,min(9999999,max(0,read(before.actor,0x480)+argument)))
            write(expected,0x484,read(before.actor,0x484,'I')+argument);expected[0x47c]|=1
            # UI caption pointer is deliberately outside the financial bridge.
            expected[0x488:0x48c]=after.actor[0x488:0x48c]
            if after.actor!=expected or after.counters!=before.counters:
                raise ValueError('native score-adder boundary differs')
        elif kind==1:
            state=read(before.actor,0x30)
            states=(48,69,71,73) if normal_counters else (48,69,71) if paired_getups else (48,69)
            if (state not in states or before.header[9]!=0x1a627d or
                    before.header[7]!=0x3ba5c8 or (state==48 and before.header[14]!=49) or
                    before.header[15]&0x200 or read(before.actor,0x932,'H')&0x200):
                raise ValueError('unmapped native award context')
            if state==69 and not any(a.kind==5 and a.serial==before.header[5] and a.header[13]==1
                    for a,b in trace['pairs']):raise ValueError('strike award lacks observed contact parent')
            if state==71 and not any(a.kind==5 and a.serial==before.header[5] and
                    read(a.actor,0x30)==71 and a.header[13]==8 for a,b in trace['pairs']):
                raise ValueError('get-up award lacks observed normal contact parent')
            if state==73 and not any(a.kind==5 and a.serial==before.header[5] and
                    read(a.actor,0x30)==73 and a.header[13]==2 for a,b in trace['pairs']):
                raise ValueError('counter award lacks observed normal contact parent')
            descriptor,metadata=oracles.descriptor(before)
            native_points=native_ordinary_award(before.actor,before.header[7],before.descriptor,
                oracles.native_percentages,oracles.native_scale)
            if after.header[13]!=native_points:raise ValueError('native original award amount differs')
            proofs.append(oracles.native_award(before,after,native_points))
            children=[(a,b) for a,b in trace['pairs'] if a.kind==2 and a.header[5]==before.serial]
            if len(children)!=1 or children[0][0].header[13]!=native_points:
                raise ValueError('native award/adder nesting differs')
            # NPC already earned first attack. A catch entry counter does not
            # establish DJTT first-hit semantics; this bounded case needs none.
            if read(before.counters,304+72*4)!=1 or read(before.counters,72*4):
                raise ValueError('first-attack ordering is not qualified')
            a=bytearray(actors[0]);write(a,0x70,metadata['donor_motion']);actors=(bytes(a),actors[1])
            proofs.append(oracles.score(actors[0],actors[1],descriptor))
            factor=repetition_factor(actors[0],descriptor,oracles.percentages)
            recent_moves=[read(actors[0],0xd28+4*i) for i in range(5)]
            recent_keys=[read(actors[0],0xd50+4*i) for i in range(5)]
            points,actor=award_move(actors[0],actors[1],descriptor,oracles.percentages,oracles.default_caption)
            actors=(actor,actors[1])
            item=dict(serial=before.serial,native_points=native_points,donor_points=points,**metadata)
            if paired_getups:item['native_state']=state
            if observed_resets:item.update(history_reset_serial=clears[-1] if clears else None,
                donor_repetition_factor=factor,donor_recent_moves=recent_moves,donor_recent_keys=recent_keys)
            awards.append(item)
        elif kind==5:
            state=read(before.actor,0x30);flags=read(after.actor,0x41c,'I')
            if paired_getups:
                callers={69:(0x1c8616,1),71:(0x1c8b41,8),73:(0x1c8dbc,2)}
                if ((before.header[9],argument)!=callers.get(state) or before.header[7]!=0x3ba5c8 or before.header[5]):
                    raise ValueError('unmapped paired contact target/call site')
                if state==73:
                    children=[a for a,b in trace['pairs']if a.kind in (1,4) and a.header[5]==before.serial]
                    if children:
                        if not normal_counters:raise ValueError('scored counter contact requires separate qualification')
                        hp0=read(before.other_actor,0x350,'f');hp1=read(after.other_actor,0x350,'f')
                        if sorted(a.kind for a in children)!=[1,4] or not 0<hp1<hp0:
                            raise ValueError('normal counter damage/award/history nesting differs')
                        actors,physical=oracles.normal_counter(before,after,actors,counters)
                    else:actors,physical=oracles.blocked_counter(before,after,actors,counters)
                    events=()
                else:
                    from djtt_contact_flags import qualified_contact_flags
                    descriptor,metadata=oracles.descriptor(before)
                    if state==71:
                        move=read(before.descriptor,0)
                        if (not 106<=move<=109 or read(before.actor,0x41c,'H')&3!=(1 if move%2==0 else 2)):
                            raise ValueError('get-up descriptor and hand/foot identity differ')
                    if not qualified_contact_flags(state,flags):
                        raise ValueError('unqualified paired contact flags')
                    children=[a for a,b in trace['pairs'] if a.kind==1 and a.header[5]==before.serial]
                    hp0=read(before.other_actor,0x350,'f');hp1=read(after.other_actor,0x350,'f')
                    if (flags&0x10 and (children or hp1!=hp0)) or (not flags&0x10 and (len(children)!=1 or not 0<hp1<hp0)):
                        raise ValueError('paired contact damage/award outcome differs')
                    mapper=oracles.front_contact if front_contacts else oracles.rear_contact
                    physical=mapper(before,after,actors,counters)
                    events=(14,) if physical['donor_extra_front_contact'] else ()
                    if state==69:events+=contact_events(state,argument,flags)
                proofs.append(physical)
                for event in events:
                    proofs.append(oracles.donor_counter(actors,counters,event))
                    actors,counters=psp_event(actors,counters,0,event)
                contacts.append(dict(serial=before.serial,state=state,type=argument,flags=flags,
                    donor_events=list(events),physical=physical,route='direct'))
                continue
            callers={69:0x1c8616}
            recursive=(bounded_clashes and state==69 and before.header[9]==0x1c6f8d and
                before.header[14]==72 and argument==1 and flags==0x2000e and not before.header[5])
            if (before.header[9]!=callers.get(state) and not recursive) or before.header[7]!=0x3ba5c8:
                raise ValueError('unmapped contact target/call site')
            if recursive:oracles.descriptor(before)  # same qualified weak move, not an arbitrary reversal
            events=() if recursive else contact_events(state,argument,flags)
            for event in events:
                proofs.append(oracles.donor_counter(actors,counters,event))
                actors,counters=psp_event(actors,counters,0,event)
            item=dict(serial=before.serial,state=state,type=argument,flags=flags,donor_events=list(events))
            if bounded_clashes:item['route']='bounded-recursive-weak' if recursive else 'direct'
            contacts.append(item)
    allowed={6,14,15,20,21,22,23,26,37,38,53,58,59,60,61,63,75}
    if paired_getups:allowed.add(56)
    fields=struct.unpack('<76I',final.counters[:304])
    reaction_limit=2 if bounded_clashes or paired_getups else 1
    if any(value for i,value in enumerate(fields) if i not in allowed) or fields[53]>reaction_limit:
        raise ValueError('unmapped active native counter family')
    if (bounded_clashes or paired_getups) and (len(reactions)!=fields[53] or any(r not in ((17,0x1c5854),(18,0x1c5a76)) for r in reactions)):
        raise ValueError('unmapped reaction counter caller')
    if fields[58]!=0:raise ValueError('loss final-health counter differs')
    attempts={69:fields[14],71:fields[20],73:fields[22]}
    # Original callers emit successful-contact increments under these tests.
    for state,event in ((69,15),(71,21),(73,23)):
        successes=sum(c.get('route','direct')=='direct' and c['state']==state and c['flags']&4 and not c['flags']&0x70 for c in contacts)
        if successes!=fields[event]:raise ValueError('native contact/counter reconciliation differs')
    for event,bit in ((37,1),(38,0)):
        successes=sum(c.get('route','direct')=='direct' and c['state'] in ((69,71,73) if paired_getups else (69,)) and c['flags']&4 and not c['flags']&0x70 and bool(c['flags']&1)==bool(bit) for c in contacts)
        if successes!=fields[event]:raise ValueError('native punch/kick contact breakdown differs')
    if not awards or fields[6]!=sum(a['native_move']>=10000 for a in awards):
        raise ValueError('active award/attempt evidence is incomplete')
    clashes=[c['serial'] for c in contacts if c.get('route')=='bounded-recursive-weak']
    if len(clashes)>1 or any(not any(a.kind==1 and a.header[5]==serial for a,b in trace['pairs'])for serial in clashes):
        raise ValueError('recursive weak contact exceeds qualified domain')
    if clears and not observed_resets:
        proofs.append(oracles.reset_history(actors));a=bytearray(actors[0])
        for i in range(10):write(a,0xd28+4*i,0);write(a,0xd50+4*i,-1)
        actors=(bytes(a),actors[1])
    return dict(actors=actors,counters=counters,awards=awards,contacts=contacts,attempts=attempts,
        history_clears=clears,reset_details=reset_details,clashes=clashes,reactions=reactions,
        proofs_sha256=digest(json_bytes(proofs)),original_checks=len(proofs),fields=fields)


class ActiveLossProjector:
    policy='djtt-opening-catch-and-strike-contact-loss-1'
    observed_resets=False
    bounded_clashes=False
    paired_getups=False
    front_contacts=False
    normal_counters=False
    def __init__(self,oracles,bonuses,summary_bytes,trace_bytes):
        self.oracles=oracles;self.bonuses=bonuses;self.summary_bytes=summary_bytes;self.trace_bytes=trace_bytes

    def __call__(self,before,capture,run):
        if not run.get('save_ok'):
            raise ValueError('active earnings are opening ordinary loss only; save restoration required')
        return self._project(before,capture,run)

    def provisional(self,before,capture,run):
        """Read-only carry witness; never sufficient for campaign publication."""
        if run.get('save_ok') is not None or run.get('guard_status')!='pending-complete-session-restoration':
            raise ValueError('provisional projection requires explicitly pending session restoration')
        return self._project(before,capture,run)

    def _project(self,before,capture,run):
        result=read_capture(capture)
        if (before.sequence!=1 or result['winners']!=2 or result['losers']!=1 or result['code']!=33 or
                result['match_type']!=5 or len(result['fighters'])!=2):
            raise ValueError('active earnings are opening ordinary loss only')
        p,npc=result['fighters']
        if (p['slot'],p['character'],p['cpu'],p['health'],npc['slot'],npc['character'],npc['cpu'])!=(0,97,False,0,1,74,True):
            raise ValueError('active opening native actor identity differs')
        raw=self.summary_bytes(run);summary=read_summary(raw,capture)
        trace=read_combat(self.trace_bytes(run))
        if (digest(raw)!=run.get('summary_capture_sha256') or summary!=run.get('native_summary') or
                trace['sha256']!=run.get('combat_trace',{}).get('sha256')):
            raise ValueError('active combat/summary identity differs')
        if trace['final'].counters!=raw[64:64+1216]:raise ValueError('trace final counters differ from summary')
        native=summary['fighters'][0]
        if (not native['score_stable'] or read(trace['final'].actor,0x480)!=native['score_at_summary'] or
                read(trace['final'].actor,0x484)!=read(capture,64+0x3e0+0x484)):
            raise ValueError('active trace/result/summary score differs')
        observed=replay(trace,self.oracles,observed_resets=self.observed_resets,bounded_clashes=self.bounded_clashes,
            paired_getups=self.paired_getups,front_contacts=self.front_contacts,normal_counters=self.normal_counters);fields=observed['fields']
        if self.paired_getups and not any(a['native_state']==71 for a in observed['awards']):
            raise ValueError('paired get-up policy requires a successful get-up award')
        if self.normal_counters and not any(a['native_state']==73 for a in observed['awards']):
            raise ValueError('normal counter policy requires a successful counter award')
        if fields[75]!=1 or any(read(trace['final'].counters,slot*304+75*4) for slot in (1,2,3)):
            raise ValueError('first-to-fall participant domain differs')
        if not 0<=fields[61]<=38:raise ValueError('comeback threshold requires health-event replay')
        seconds=result['clock'][0]*60+result['clock'][1]
        if not 0<seconds<=32767:raise ValueError('elapsed donor counter outside bounded domain')
        witness=bytearray(observed['counters'][:90]);write(witness,58,fields[61],'H')
        write(witness,62,seconds,'H');write(witness,88,1,'H')
        expected=summary_bonuses(witness,1,0);hashes=[];counter_proofs=[]
        # The bounded historical policy retains its unresolved 0..1 weak-hit
        # contribution. The retired exact-role policy cannot project or credit.
        max_extra=len(observed['clashes']);members=[bytes(witness)]
        if max_extra:
            counter_proofs.append(self.oracles.donor_counter(observed['actors'],observed['counters'],19))
            _,extra=psp_event(observed['actors'],observed['counters'],0,19)
            member=bytearray(witness);member[38:40]=extra[38:40];members.append(bytes(member))
        for base in members:
            for comeback in (fields[61],fields[61]+1):
                for crowd in range(-100,101):
                    member=bytearray(base);write(member,58,comeback,'H');write(member,60,crowd,'H')
                    if summary_bonuses(member,1,0)!=expected:raise ValueError('active payout class is not invariant')
                    hashes.append(self.bonuses.check(bytes(member),1,0))
        qualification=dict(policy=self.policy,combat_trace_sha256=trace['sha256'],
            native_summary_sha256=digest(raw),awards=observed['awards'],contacts=observed['contacts'],
            native_attempts=observed['attempts'],original_combat_checks=observed['original_checks'],
            observed_history_clears=observed['history_clears'],
            original_combat_proofs_sha256=observed['proofs_sha256'],original_bonus_cases=len(hashes),
            bonus_class_sha256=hashlib.sha256(''.join(hashes).encode()).hexdigest(),
            donor_comeback_interval=[fields[61],fields[61]+1],donor_crowd_interval=[-100,100],
            scope='P1 payout-equivalent opening loss; catch awards plus observed strike contacts.',
            limits=['Native DJFFNY CAP stats/styles retained; donor campaign character remains separate.',
                    'Unknown crowd/comeback precision is financially invariant in this loss class.',
                    'Wins, other move families and later events refuse this policy.'])
        if self.observed_resets:qualification['history_reset_boundaries']=observed['reset_details']
        if self.paired_getups:
            qualification.update(scope='P1 payout-equivalent opening loss; original-verified rear get-up/weak contacts, catch awards and blocked counter return.',
                native_getup_successes=fields[21],native_punch_kick_counts=[fields[37],fields[38]],
                donor_weak_contacts=read(witness,38,'H'),donor_repetition_max=read(witness,54,'H'),
                donor_move_variety=read(witness,36,'H'),native_reactions=observed['reactions'],
                physical_contract='native918 direction classifier -> PSP10BC; rear bit short-circuits counter14',
                actor_dispatch='native69/70/71/72/73/74 -> PSP73/74/75/76/77/78',
                repetition_configuration=self.oracles.repetition_context,
                limits=['Native CAP stats/styles and native wallet remain separate from donor campaign.',
                    'Rear contacts only; other target predicate masks are not assumed equivalent.',
                    'Blocked counter tail has no financial event; counter move/animation equality is not asserted.',
                    'Accepted-contact financial conversion, not initiating PSP geometry or complete combat physics.',
                    'Wins, front contacts, recursive clashes, scored counters and other move families refuse.'])
        if self.front_contacts:
            qualification.update(scope='Direction-mapped normal weak/get-up contacts with qualified front post-damage predicates.',
                donor_front_contacts=read(witness,28,'H'),
                physical_contract='Original native918 direction plus typed native914/91E normal get-up predicates -> PSP10BC/10B8/10C2 counter14',
                limits=['Native CAP/stats/wallet and donor campaign remain separate.',
                    'Front get-ups require target state17/type8; front weak contacts require state14/type1; E0 phase predicates must be clear.',
                    'Blocked front contacts, other target contexts, recursive clashes, scored counters and wins refuse.',
                    'Accepted-contact financial conversion; complete cross-game physics and initiating acquisition remain unqualified.'])
        if self.normal_counters:
            qualification.update(scope='Normal weak/get-up contacts and a rear counter-foot financial counterpart.',
                native_counter_successes=fields[23],
                limits=['Native CAP/stats/wallet and donor campaign remain separate.',
                    'Scored counter: native99 foot, rear direction, normal unblocked state17/type2 target and clear E0 phase only.',
                    'Original donor98 counter counterpart has a different animation; no motion or physics equivalence is asserted.',
                    'Counter history/score contribute independently; counter and get-up kicks are not donor weak contacts.',
                    'Front scored counters, blocked front contacts, recursive clashes, wins and unknown contexts refuse.'])
        if self.bounded_clashes:
            qualification.update(recursive_weak_contacts=observed['clashes'],
                donor_weak_contact_interval=[read(witness,38,'H'),read(witness,38,'H')+max_extra],
                recursive_counter_proofs=counter_proofs,native_reactions=observed['reactions'],
                unresolved='Recursive native weak contact has no asserted exact PSP resolver/counter replay; both 0/1 contributions must pay identically.')
        return DonorProjection(digest(encode(before)),digest(capture),bytes(witness),
            read(observed['actors'][0],0xd0c),1,qualification)


class RepeatedLossProjector(ActiveLossProjector):
    """A separate policy; old journals and inferred-reset acceptance stay fixed."""
    policy='djtt-opening-catch-and-strike-explicit-resets-loss-1'
    observed_resets=True


class GetupLossProjector(RepeatedLossProjector):
    """Separately pinned DCX2 rear-get-up policy; legacy receipts stay fixed."""
    policy='djtt-opening-paired-rear-getup-contact-loss-1'
    paired_getups=True

    def __call__(self,before,capture,run):
        if run.get('save_ok') is not True:
            raise ValueError('paired get-up credit requires completed save restoration')
        return self._project(before,capture,run)


class BoundedClashLossProjector(RepeatedLossProjector):
    """Financial equivalence for one specific recursive native weak contact."""
    policy='djtt-opening-explicit-resets-bounded-weak-clash-loss-1'
    bounded_clashes=True


class FrontGetupLossProjector(GetupLossProjector):
    """New policy ID; never widens the immutable rear-only contract."""
    policy='djtt-opening-normal-front-getup-contact-loss-1'
    front_contacts=True


class CounterGetupLossProjector(FrontGetupLossProjector):
    """Separate normal rear-counter counterpart; old front receipts stay fixed."""
    policy='djtt-opening-normal-rear-counter-getup-loss-1'
    normal_counters=True


class CounterRoleLossProjector(BoundedClashLossProjector):
    """Retired: original native dispatch identifies state72 as dash, not counter.

    Preserve the policy ID for historical records; never issue a new projection
    from the counter77 controls that were incorrectly attached to native72.
    The older bounded-clash payout class remains separately identified.
    """
    policy='djtt-opening-explicit-resets-counter-role-loss-1'

    def _project(self,*args):
        raise ValueError('counter-role policy retired: native72 is dash; PSP counter77 controls do not qualify that role')
