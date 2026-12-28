#!/usr/bin/env python3
"""Original-code checks and bounded move crosswalk for active opening losses."""
import argparse
import json
from pathlib import Path
import struct
import random
from types import SimpleNamespace
from djtt_assets import chunks,archive_entries,unpack_refpack
from djtt_combat_counter_probe import PSPCounterOracle,XboxCounterOracle
from djtt_combat_counters import psp_history
from djtt_combat_score_probe import MoveScoreOracle,NativeMoveScoreOracle
from djtt_host_pair_probe import HostPairOracle,DATA_SHA as HOST_DATA_SHA
from djtt_move_metadata import tables,decode_waza
from djtt_motion_tables import named_record
from djtt_move_probe import PSPMoveOracle,CODE_BASE,GLOBAL_BASE,INPUT,FIGHTERS,TABLE,STACK,DATA_SHA
from djtt_story_campaign import digest,json_bytes,CampaignStore,drive,read_checkpoint,write_once
from djtt_story_rewards import read,write
from djtt_story_checkpoint import encode
from djtt_xbox_oracle import XboxOracle


class NativeHistoryResetOracle(XboxOracle):
    def __init__(self,host):
        super().__init__(host)
        from unicorn import UC_PROT_READ,UC_PROT_WRITE,UC_PROT_EXEC,UC_HOOK_BLOCK
        for at,end,_ in self.cpu.mem_regions():self.cpu.mem_protect(at,end-at+1,UC_PROT_READ|UC_PROT_EXEC)
        self.cpu.mem_protect(0x1000000,0x2000,UC_PROT_READ|UC_PROT_WRITE)
        self.cpu.mem_protect(self.sp-0x2000,0x3000,UC_PROT_READ|UC_PROT_WRITE)
        def block(cpu,address,size,user):
            if not 0x1bca50<=address or address+size>0x1bcad2:
                raise AssertionError('native history clear escaped original closure')
        self.cpu.hook_add(UC_HOOK_BLOCK,block)

    def check(self,before,after):
        actor=before.actor;expected=bytearray(actor)
        for i in range(10):write(expected,0x49c+4*i,0);write(expected,0x4c4+4*i,-1)
        page=actor+b'\xa5'*(0x2000-len(actor));self.cpu.mem_write(0x1000000,page)
        self.cpu.mem_write(self.sp-0x2000,b'\x5a'*0x2000)
        self.words(self.sp,self.stop,0x1000000);self.cpu.reg_write(self.esp,self.sp)
        self.cpu.emu_start(0x1bca50,self.stop,count=1000)
        actual=bytes(self.cpu.mem_read(0x1000000,0x2000))
        if (self.cpu.reg_read(self.eip)!=self.stop or self.cpu.reg_read(self.esp)!=self.sp+4 or
                actual!=expected+page[len(actor):] or after.actor!=expected or before.counters!=after.counters or
                bytes(self.cpu.mem_read(self.sp-0x2000,64))!=b'\x5a'*64):
            raise ValueError('complete original native history clear differs')
        return digest(actual)


class ActiveCounterOracle(PSPCounterOracle):
    def _block(self,cpu,address,size,user):
        if CODE_BASE+0x236360<=address and address+size<=CODE_BASE+0x2363b4:
            self.blocks.add(address-CODE_BASE);return
        super()._block(cpu,address,size,user)


class ActiveCombatOracles:
    def __init__(self,elf,assets,host):
        self.native_counter=XboxCounterOracle(host/'default.xbe')
        self.native_reset=NativeHistoryResetOracle(host/'default.xbe')
        self.psp_counter=ActiveCounterOracle(elf);self.psp_counter.history_allowed=True
        from unicorn import UC_PROT_READ
        self.psp_counter.cpu.mem_protect(INPUT+0x3000,4096,UC_PROT_READ)
        self.scorer=MoveScoreOracle(elf);self.native_scorer=NativeMoveScoreOracle(host/'default.xbe')
        self.percentages=self.scorer.percentages;self.default_caption=CODE_BASE+0x2c6250
        self.native_percentages=self.native_scorer.percentages;self.native_scale=self.native_scorer.scale
        data=(assets/'main_all.dat').read_bytes();native=(host/'motion/main_all.dat').read_bytes()
        if digest(data)!=DATA_SHA or digest(native)!=HOST_DATA_SHA:raise ValueError('move table version differs')
        parts,groups,profiles=tables(data);host_parts=list(chunks(native))
        decoder=HostPairOracle(host/'default.xbe');decoder.allow_decoders=True
        decoder.extra_writes=[(0x1200000,0x1200050),(0x3be104,0x3be10c)]
        decoder.cpu.mem_write(0x1000000,native)
        psp=PSPMoveOracle(elf);psp.cpu.mem_write(INPUT,data);psp.put(CODE_BASE+0x2cc264,INPUT)
        psp.allowed_writes=[(TABLE,TABLE+0x9c+36*len(profiles))];psp.call(0x2122f4,[])
        psp.allowed_writes=[(FIGHTERS,FIGHTERS+2*0x15f0)]
        names={}
        for file in sorted((host/'motion').glob('*.viv')):
            for name,blob in archive_entries(file.read_bytes()):
                if name.lower() not in ('base00.mnl','wres098.mnl'):continue
                if int.from_bytes(blob[:2],'big')&0x3eff==0x10fb:blob=unpack_refpack(blob)
                names[name.lower()]=[part.rstrip(b'\0').decode('ascii') for part in blob[8:].split(b'.') if part.rstrip(b'\0')]
        self.moves={};self.metadata=[]
        # Handler-backed weak-kick bases: Xbox 1C879A=71, PSP 21E018=72.
        # Both add the same facing branch offsets 0,1,2. Style providers are
        # native core97 and donor core107 (CP K__), not campaign core86 (B).
        for native_move,donor_move in [(71+i,72+i) for i in range(3)]+[(10051+i,10051+i) for i in range(4)]:
            special=native_move>=10000
            if special:
                ordinal=native_move-10000;donor_ordinal=donor_move-10000
                native_motion=10666+2*(native_move-10051)
                label=names['base00.mnl'][native_motion-10000]
                donor_matches=[i for i,(_,record) in enumerate(groups[1]['motions']) if named_record(record)[0]==label]
                if len(donor_matches)!=1:raise ValueError('ambiguous special motion name')
                donor_motion=10000+donor_matches[0];group=1
            else:
                packed,native_motion,fzui=struct.unpack_from('<3H',host_parts[7+2*97][2],6*native_move)
                ordinal=packed&0xfff;donor_ordinal=read(profiles[107],donor_move*2,'H')&0xfff
                selector=profiles[107][300+donor_move]
                donor_motion=read(profiles[107],600+2*selector,'h');group=0
                label=names['wres098.mnl'][native_motion]
                if named_record(groups[0]['motions'][donor_motion][1])[0]!=label:
                    raise ValueError('style-matched motion labels differ')
                if ordinal!=84 or donor_ordinal!=84 or native_motion!=47 or fzui!=824 or donor_motion!=84:
                    raise ValueError('weak strike crosswalk changed')
            offset,_,payload=host_parts[group*3];stride,count,aux=struct.unpack_from('<3I',payload)
            if ordinal>=count:raise ValueError('native WAZA ordinal outside table')
            pointer=0x1000000+offset+8+12+4*aux+stride*ordinal
            decoder.cpu.mem_write(0x1200000,b'\xa5'*80);decoder.cdecl(0x1a3630,[0x1200000,pointer])
            native_decoded=bytes(decoder.cpu.mem_read(0x1200000,64))
            if bytes(decoder.cpu.mem_read(0x1200040,16))!=b'\xa5'*16:raise AssertionError('native decoder guard changed')
            psp.cpu.mem_write(FIGHTERS,bytes(2*0x15f0));psp.put(FIGHTERS+0x18,0,107)
            psp.call(0x24cac0,[FIGHTERS,FIGHTERS,donor_move])
            descriptor=bytes(psp.cpu.mem_read(FIGHTERS+0x1380,0x60))
            decoded,_=decode_waza(groups[group]['moves'][donor_ordinal][1])
            # Ignore source-relative tail pointers only; all decoded scalar
            # fields must match the original installer/decoder result.
            if descriptor[0x18:0x54]!=decoded[:0x3c] or read(descriptor,0)!=donor_move:
                raise AssertionError('original PSP installed descriptor differs')
            if psp.duration_calls:raise AssertionError('crosswalk unexpectedly required a duration adapter')
            metadata=dict(native_move=native_move,donor_move=donor_move,native_motion=native_motion,
                donor_motion=donor_motion,motion_name=label,native_waza=ordinal,donor_waza=donor_ordinal,
                native_weight=read(native_decoded,0x36,'h'),donor_weight=read(descriptor,0x46,'h'),
                native_descriptor_sha256=digest(native_decoded),donor_descriptor_sha256=digest(descriptor),
                provider='Shared catch family' if special else 'CP K__: native core97 / donor core107',
                duration_adapters=0)
            self.moves[native_move]=(descriptor,native_decoded,metadata);self.metadata.append(metadata)

    def descriptor(self,before):
        move=read(before.descriptor,0)
        if move not in self.moves:raise ValueError('unmapped scored/history move')
        descriptor,native,metadata=self.moves[move]
        # Xbox decoded WAZA is descriptor+1C, all 64 bytes are captured. Its
        # scalar tail differs from PSP's source-relative tail pointers.
        if before.descriptor[0x1c:0x5c]!=native:raise ValueError('live descriptor differs from original WAZA')
        if read(before.actor,0x80)!=metadata['native_motion']:raise ValueError('live motion differs from crosswalk')
        return descriptor,metadata

    def counter(self,actor,counters,event,world):return self.native_counter.check(actor,counters,0,event,world)
    def donor_counter(self,actors,counters,event):return self.psp_counter.check(actors,counters,0,event,(0,0))
    def score(self,actor,opponent,descriptor):return self.scorer.check(actor,opponent,descriptor)
    def native_history_clear(self,before,after):return self.native_reset.check(before,after)

    def native_award(self,before,after,points):
        """Run full original award with live financial inputs, UI caption fallback.

        Only the descriptor's caption index is normalized to -1. Caption text
        is excluded from settlement; every scoring/history field is retained.
        """
        from unicorn.x86_const import UC_X86_REG_EAX,UC_X86_REG_FPTAG
        oracle=self.native_scorer;a=bytearray(before.actor);b=bytearray(0x12e8)
        for off in (4,8):
            if read(a,off,'I')==before.header[7]:write(a,off,0x1002000)
        write(b,0x932,before.header[15],'H');d=bytearray(before.descriptor);write(d,0xc,-1)
        expected=bytearray(a)
        if points:
            write(expected,0x480,min(9999999,max(0,read(a,0x480)+points)))
            write(expected,0x484,read(a,0x484,'I')+points);expected[0x47c]|=1
            write(expected,0x488,0x2ca5e0)
        page=bytes(a)+b'\xa5'*(0x2000-len(a));other=bytes(b)+b'\x96'*(0x2000-len(b))
        desc=bytes(d)+b'\x9a'*(4096-len(d))
        for at,blob in ((0x1000000,page),(0x1002000,other),(0x1004000,desc)):oracle.cpu.mem_write(at,blob)
        oracle.cpu.mem_write(oracle.sp-0x2000,b'\x5a'*0x2000)
        oracle.words(oracle.sp,oracle.stop,0x1000000,0x1002000,0x1004000)
        oracle.cpu.reg_write(oracle.esp,oracle.sp);oracle.cpu.reg_write(UC_X86_REG_FPTAG,0xffff)
        oracle.cpu.emu_start(0x1bcdd0,oracle.stop,count=20000)
        actual=bytes(oracle.cpu.mem_read(0x1000000,0x2000))
        if (oracle.cpu.reg_read(oracle.eip)!=oracle.stop or oracle.cpu.reg_read(oracle.esp)!=oracle.sp+4 or
                oracle.cpu.reg_read(UC_X86_REG_EAX)!=points or actual!=expected+page[len(a):] or
                bytes(oracle.cpu.mem_read(0x1002000,len(other)))!=other or
                bytes(oracle.cpu.mem_read(0x1004000,len(desc)))!=desc or
                bytes(oracle.cpu.mem_read(oracle.sp-0x2000,64))!=b'\x5a'*64):
            raise AssertionError('complete native award differs from live financial context')
        live=bytearray(before.actor)
        live[0x47c:0x480]=expected[0x47c:0x480];live[0x480:0x488]=expected[0x480:0x488]
        live[0x488:0x48c]=after.actor[0x488:0x48c]
        if after.actor!=live or after.counters!=before.counters:raise ValueError('live award writes differ')
        return digest(actual)

    def history(self,actors,counters,descriptor):
        oracle=self.psp_counter;expected_actors,expected=psp_history(actors,counters,0,descriptor)
        page=bytearray(b'\xa5'*4096);page[0xf20:0xfd4]=counters
        after=bytearray(page);after[0xf20:0xfd4]=expected
        actor_page=b''.join(actors)+b'\x9a'*(0x3000-2*0x15f0)
        oracle.cpu.mem_write(INPUT,actor_page);oracle.cpu.mem_write(INPUT+0x3000,descriptor)
        oracle.cpu.mem_write(GLOBAL_BASE+0x1b000,bytes(page));oracle.cpu.mem_write(STACK-0x2000,b'\x5a'*0x2000)
        oracle.call(0x2363b4,[INPUT,INPUT+0x3000])
        actual=bytes(oracle.cpu.mem_read(INPUT,0x3000));output=bytes(oracle.cpu.mem_read(GLOBAL_BASE+0x1b000,4096))
        if (actual!=b''.join(expected_actors)+actor_page[2*0x15f0:] or output!=after or
                bytes(oracle.cpu.mem_read(INPUT+0x3000,0x60))!=descriptor or
                bytes(oracle.cpu.mem_read(STACK-0x2000,64))!=b'\x5a'*64):
            raise AssertionError('original donor history differs')
        return digest(actual+output)

    def reset_history(self,actors):
        oracle=self.psp_counter;page=b''.join(actors)+b'\x9a'*(0x3000-2*0x15f0);expected=bytearray(page)
        for i in range(10):write(expected,0xd28+4*i,0);write(expected,0xd50+4*i,-1)
        oracle.cpu.mem_write(INPUT,page);oracle.cpu.mem_write(STACK-0x2000,b'\x5a'*0x2000)
        oracle.call(0x236360,[INPUT]);actual=bytes(oracle.cpu.mem_read(INPUT,0x3000))
        if actual!=expected or bytes(oracle.cpu.mem_read(STACK-0x2000,64))!=b'\x5a'*64:
            raise AssertionError('original donor history reset differs')
        return digest(actual)


def qualify_resets(oracle,count=128):
    """Whole-page reset contrast; random retained fields must survive intact."""
    rng=random.Random(20261116);cases=[]
    for n in range(count):
        native=bytearray(rng.randbytes(0x12e8));actors=[bytearray(rng.randbytes(0x15f0)) for _ in range(2)]
        for i in range(10):
            write(native,0x49c+4*i,0 if n%4==0 else n+i);write(native,0x4c4+4*i,-1 if n%4==0 else i-5)
            write(actors[0],0xd28+4*i,0 if n%4==0 else n+i);write(actors[0],0xd50+4*i,-1 if n%4==0 else i-5)
        after=bytearray(native)
        for i in range(10):write(after,0x49c+4*i,0);write(after,0x4c4+4*i,-1)
        counters=rng.randbytes(1216)
        cases.append((SimpleNamespace(actor=bytes(native),counters=counters),
            SimpleNamespace(actor=bytes(after),counters=counters),tuple(map(bytes,actors))))
    def check(case):
        before,after,actors=case
        return (oracle.native_history_clear(before,after),oracle.reset_history(actors))
    hashes=[check(case) for case in cases]
    for i in reversed(range(count)):
        if check(cases[i])!=hashes[i]:raise AssertionError('reset reverse repeat differs')
    return dict(cases=count,original_calls=count*4,proof_sha256=digest(json_bytes(hashes)),
        limits=['Original Xbox1BCA50 and PSP236360, full actor/page/stack guards.',
                'Move-use/repetition maxima, score and unrelated actor fields retained.',
                'Does not establish reset timing; that requires the live kind6 boundaries.'])


def run(args):
    if getattr(args,'counter_role_clash',False):
        raise ValueError('counter-role policy retired: native72 is dash; historical files remain read-only evidence')
    from djtt_animation import private_output
    from djtt_story_bonus_probe import BonusOracle
    from djtt_story_earnings_probe import EarningsOracle
    from djtt_story_settlement import EarningsSettler
    from djtt_active_earnings import ActiveLossProjector,RepeatedLossProjector,BoundedClashLossProjector
    from djtt_story_opening_probe import Verifier
    out=private_output(args.work);out.mkdir(parents=True,exist_ok=False)
    front=getattr(args,'front_getup',False)
    counter=getattr(args,'counter_getup',False)
    if sum(map(bool,(front,counter,getattr(args,'paired_getup',False))))>1:raise ValueError('choose one get-up policy')
    getups=getattr(args,'paired_getup',False) or front or counter
    if getups:
        from djtt_getup_combat_probe import GetupCombatOracles
        if counter:
            from djtt_counter_combat_probe import CounterGetupCombatOracles
            oracle=CounterGetupCombatOracles(args.elf,args.assets,args.host)
        elif front:
            from djtt_front_getup_combat_probe import FrontGetupCombatOracles
            oracle=FrontGetupCombatOracles(args.elf,args.assets,args.host)
        else:oracle=GetupCombatOracles(args.elf,args.assets,args.host)
    else:oracle=ActiveCombatOracles(args.elf,args.assets,args.host)
    bonuses=BonusOracle(args.elf)
    bounded=getattr(args,'bounded_weak_clash',False)
    if getups and bounded:raise ValueError('paired get-up and clash policies are separate')
    resets=qualify_resets(oracle) if getattr(args,'explicit_resets',False) or bounded or getups else None
    if resets:write_once(out/'reset-corpus.json',json_bytes(resets))
    if getups:
        from djtt_active_earnings import GetupLossProjector,FrontGetupLossProjector,CounterGetupLossProjector
        projector=CounterGetupLossProjector if counter else FrontGetupLossProjector if front else GetupLossProjector
    else:projector=BoundedClashLossProjector if bounded else RepeatedLossProjector if getattr(args,'explicit_resets',False) else ActiveLossProjector
    project=projector(oracle,bonuses,lambda r:(args.capture/'summary.bin').read_bytes(),
        lambda r:(args.capture/'combat.bin').read_bytes())
    settle=EarningsSettler(project,bonuses,EarningsOracle(args.elf));verifier=Verifier(args.elf,args.assets)
    source=read_checkpoint(args.checkpoint);capture=(args.capture/'result.bin').read_bytes()
    report=json.loads((args.capture/'run.json').read_text())
    projection=project(source,capture,report)
    (out/'move-crosswalk.json').write_bytes(json_bytes(oracle.metadata))
    (out/'projection.json').write_bytes(json_bytes(dict(combat_score=projection.combat_score,
        summary_hex=projection.summary.hex(),qualification=projection.qualification)))
    calls=[]
    def launch(cp,current,parent,destination):
        if encode(cp)!=args.checkpoint.read_bytes():raise ValueError('replay checkpoint differs')
        calls.append(cp.sequence);destination.mkdir(parents=True,exist_ok=True)
        for name in ('summary.bin','combat.bin'):write_once(destination/name,(args.capture/name).read_bytes())
        return capture,report
    completed,progression=verifier.complete(source,capture)
    def complete(cp,raw):
        if cp!=source or raw!=capture:raise ValueError('progression proof input changed')
        return completed,progression
    store=CampaignStore(out/'campaign',args.checkpoint,limits=['One actual active opening loss; no next event.'])
    value=drive(store,launch,complete,lambda done:(None,{}),steps=1,settle=settle)
    journal=store.path.read_bytes();done=read_checkpoint(store.root/value['current'])
    def forbidden(*_):raise AssertionError('completed resume must not launch or settle again')
    resumed=CampaignStore(store.root,args.checkpoint,resume=True,limits=value['limits'])
    drive(resumed,forbidden,forbidden,forbidden,steps=1,settle=settle)
    if resumed.path.read_bytes()!=journal or calls!=[1]:raise AssertionError('completed campaign changed on resume')
    duplicate=False
    try:settle(source,done,capture,report)
    except ValueError:duplicate=True
    if not duplicate:raise AssertionError('duplicate credit accepted')
    refusals=[]
    if bounded:
        strict=RepeatedLossProjector(oracle,bonuses,lambda r:(args.capture/'summary.bin').read_bytes(),lambda r:(args.capture/'combat.bin').read_bytes())
        try:strict(source,capture,report)
        except ValueError as error:refusals.append(dict(case='strict-exact-contact-policy',refused=True,reason=str(error)))
        else:raise AssertionError('strict policy unexpectedly accepted the recursive contact')
    for case in ('missing-contact-coverage','unmapped-award','unmapped-contact-caller'):
        data=bytearray((args.capture/'combat.bin').read_bytes())
        from djtt_combat_capture import read_combat
        stride=read_combat(data)['record_bytes']
        if case=='missing-contact-coverage':write(data,13*4,0)
        else:
            for at in range(0,len(data),stride):
                kind=read(data,at+8)
                if case=='unmapped-award' and kind==1:write(data,at+64+0x12e8,999)
                if case=='unmapped-contact-caller' and kind==5:write(data,at+9*4,1)
        altered=json.loads(json.dumps(report));altered['combat_trace']['sha256']=digest(data)
        reject=projector(oracle,bonuses,lambda r:(args.capture/'summary.bin').read_bytes(),lambda r:bytes(data))
        try:reject(source,capture,altered)
        except ValueError as error:refusals.append(dict(case=case,refused=True,reason=str(error),mutated_sha256=digest(data)))
        else:raise AssertionError('unsupported active evidence accepted: '+case)
    artifact=store.root/'combat/0001.bin';original=artifact.read_bytes()
    try:
        damaged=bytearray(original);damaged[-1]^=1;artifact.write_bytes(damaged)
        try:CampaignStore(store.root,args.checkpoint,resume=True,limits=value['limits'])
        except ValueError as error:refusals.append(dict(case='changed-committed-combat-artifact',refused=True,reason=str(error)))
        else:raise AssertionError('changed committed combat evidence accepted')
    finally:artifact.write_bytes(original)
    CampaignStore(store.root,args.checkpoint,resume=True,limits=value['limits'])
    faults=[]
    for boundary in ('before-publication','after-publication'):
        trial=CampaignStore(out/boundary,args.checkpoint,limits=value['limits'])
        flush=trial.flush
        def fail_after():
            flush()
            if trial.value['events']:raise RuntimeError('injected after publication')
        def fail_before(_):raise RuntimeError('injected before publication')
        if boundary=='after-publication':trial.flush=fail_after
        try:drive(trial,launch,complete,fail_before if boundary=='before-publication' else lambda done:(None,{}),steps=1,settle=settle)
        except RuntimeError as error:
            if not str(error).startswith('injected '):raise
        else:raise AssertionError('publication fault was not reached')
        trial.flush=flush
        retry=CampaignStore(trial.root,args.checkpoint,resume=True,limits=value['limits'])
        drive(retry,launch,complete,lambda done:(None,{}),steps=1,settle=settle)
        recovered=read_checkpoint(retry.root/retry.value['current'])
        if encode(recovered)!=encode(done):raise AssertionError('fault retry changed active credited checkpoint')
        faults.append(dict(boundary=boundary,checkpoint_identical=True,cash=read(recovered.profile,0x18,'I')))
    result=dict(campaign_sha256=digest(journal),cash=read(done.profile,0x18,'I'),
        economic_receipt=done.earnings_receipt,duplicate_refused=duplicate,resume_byte_identical=True,
        native_launches=0,replayed_actual_capture=str(args.capture),events=len(value['events']),
        economics=value['events'][0]['earnings'],publication_faults=faults,refusals=refusals,reset_corpus=resets)
    (out/'result.json').write_bytes(json_bytes(result));return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--explicit-resets',action='store_true',help='Require observed history resets and use the separate repeated-combat policy')
    p.add_argument('--bounded-weak-clash',action='store_true',help='Separate payout-equivalence policy for one observed recursive weak clash, with explicit contact-count uncertainty')
    p.add_argument('--counter-role-clash',action='store_true',help='Retired policy; refuses new credit because native state72 is dash, not counter')
    p.add_argument('--paired-getup',action='store_true',help='Separate DCX2 policy for original-verified rear get-up contacts, configured repetition and blocked counter return')
    p.add_argument('--front-getup',action='store_true',help='Separate DCX2 policy adding qualified normal front get-ups; old rear-only receipts stay fixed')
    p.add_argument('--counter-getup',action='store_true',help='Separate DCX2 policy adding the qualified normal rear counter-foot financial counterpart')
    for name in ('elf','assets','host','capture','checkpoint','work'):p.add_argument('--'+name,type=Path,required=True)
    result=run(p.parse_args());print(json.dumps({k:v for k,v in result.items() if k!='economics'},indent=2))
