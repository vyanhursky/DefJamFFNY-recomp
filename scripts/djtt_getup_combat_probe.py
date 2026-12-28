"""Original-code references for the separate paired rear-get-up earnings policy."""
from pathlib import Path
import struct
import re
from djtt_active_combat_probe import ActiveCombatOracles
from djtt_assets import chunks,pak_walk
from djtt_contact_flag_probe import NativeContactOracle,DonorContactOracle
from djtt_contact_flags import counter_return
from djtt_host_pair_probe import HostPairOracle
from djtt_move_metadata import tables,decode_waza
from djtt_move_probe import PSPMoveOracle,CODE_BASE,INPUT,FIGHTERS,TABLE
from djtt_story_campaign import digest
from djtt_story_rewards import read,write


class GetupCombatOracles(ActiveCombatOracles):
    def __init__(self,elf,assets,host):
        super().__init__(elf,assets,host)
        # Executable defaults are not the table loaded by either retail game.
        # Keep this separately pinned policy tied to canonical gamecore data.
        config=(host/'assets/gamecore.xml').read_bytes()
        archive=(assets/'AI/gamecore.gz').read_bytes()
        if (digest(config)!='995336a6bed1f3a989e80972018013456475c9ce171416ecb163b143dbc2f2fa' or
                digest(archive)!='8f1c1b80168477c93e4d4a3396eb713159661be24b446b2be6673e3ebdd45c0f'):
            raise ValueError('paired get-up policy requires canonical gamecore configuration')
        members=[blob for name,blob in pak_walk(archive) if name.rsplit('::',1)[-1]=='gamecore.xml']
        if len(members)!=1 or digest(members[0])!='376a24098ee0cf422a7f1225136df5c9fa3ead03069882472be281f21a35eeb4':
            raise ValueError('donor gamecore member differs')
        curves=[]
        for raw in (config,members[0]):
            match=re.search(rb'<move repetition penalty>([^<]+)</move repetition penalty>',raw)
            if match is None:raise ValueError('missing configured repetition curve')
            curve=tuple(float(v.strip()) for v in match[1].split(b','))
            if curve!=(30.,60.,85.,90.,95.):raise ValueError('unqualified configured repetition curve')
            curves.append(curve)
        self.native_percentages,self.percentages=curves
        self.native_scorer.percentages=self.native_percentages;self.scorer.percentages=self.percentages
        self.native_scorer.cpu.mem_write(0x2f03b0,struct.pack('<5f',*self.native_percentages))
        self.scorer.cpu.mem_write(CODE_BASE+0x2dc32c,struct.pack('<5f',*self.percentages))
        self.repetition_context=dict(native_gamecore_sha256=digest(config),donor_archive_sha256=digest(archive),
            donor_member_sha256=digest(members[0]),native_percentages=list(self.native_percentages),
            donor_percentages=list(self.percentages),scope='Configured original data inputs; executable defaults are not used.')
        self.native_physical=NativeContactOracle(host/'default.xbe')
        self.donor_physical=DonorContactOracle(elf)
        self.native_counter.history_allowed=True
        data=(assets/'main_all.dat').read_bytes();native=(host/'motion/main_all.dat').read_bytes()
        _,groups,profiles=tables(data);parts=list(chunks(native))
        decoder=HostPairOracle(host/'default.xbe');decoder.allow_decoders=True
        decoder.extra_writes=[(0x1200000,0x1200050),(0x3be104,0x3be10c)]
        decoder.cpu.mem_write(0x1000000,native)
        psp=PSPMoveOracle(elf);psp.cpu.mem_write(INPUT,data);psp.put(CODE_BASE+0x2cc264,INPUT)
        psp.allowed_writes=[(TABLE,TABLE+0x9c+36*len(profiles))];psp.call(0x2122f4,[])
        psp.allowed_writes=[(FIGHTERS,FIGHTERS+2*0x15f0)]
        for move in (99,106,107,108,109):
            packed,motion,_=struct.unpack_from('<3H',parts[7+2*97][2],6*move)
            offset,_,payload=parts[0];stride,count,aux=struct.unpack_from('<3I',payload)
            ordinal=packed&0xfff
            if ordinal>=count:raise ValueError('get-up native WAZA index differs')
            pointer=0x1000000+offset+8+12+4*aux+stride*ordinal
            decoder.cpu.mem_write(0x1200000,b'\xa5'*80);decoder.cdecl(0x1a3630,[0x1200000,pointer])
            nd=bytes(decoder.cpu.mem_read(0x1200000,64))
            if bytes(decoder.cpu.mem_read(0x1200040,16))!=b'\xa5'*16:raise ValueError('native descriptor guard changed')
            if move==99:
                self.blocked_native=(motion,nd);continue
            donor=move+3
            psp.cpu.mem_write(FIGHTERS,bytes(2*0x15f0));psp.put(FIGHTERS+0x18,0,107)
            psp.call(0x24cac0,[FIGHTERS,FIGHTERS,donor])
            descriptor=bytes(psp.cpu.mem_read(FIGHTERS+0x1380,96))
            donor_ordinal=read(profiles[107],2*donor,'H')&0xfff
            independent,_=decode_waza(groups[0]['moves'][donor_ordinal][1])
            if read(descriptor,0)!=donor or descriptor[0x18:0x54]!=independent[:0x3c] or psp.duration_calls:
                raise ValueError('original get-up descriptor differs')
            selector=profiles[107][300+donor];donor_motion=read(profiles[107],600+2*selector,'h')
            meta=dict(native_move=move,donor_move=donor,native_motion=motion,donor_motion=donor_motion,
                native_waza=ordinal,donor_waza=donor_ordinal,native_weight=read(nd,0x36,'h'),
                donor_weight=read(descriptor,0x46,'h'),native_descriptor_sha256=digest(nd),
                donor_descriptor_sha256=digest(descriptor),provider='CP K__: native97 / donor107; shared normal get-up',
                duration_adapters=0)
            self.moves[move]=(descriptor,nd,meta);self.metadata.append(meta)

    def native_history(self,before,after):
        """Complete original history caller using the captured native inputs."""
        oracle=self.native_counter;actor=before.actor
        page=actor+b'\x9a'*(0x2000-len(actor));counts=bytearray(b'\xa5'*4096)
        counts[0x160:0x620]=before.counters;expected=bytearray(counts);expected[0x160:0x620]=after.counters
        descriptor=before.descriptor+b'\x96'*(4096-len(before.descriptor))
        oracle.cpu.mem_write(0x1000000,page);oracle.cpu.mem_write(0x1002000,descriptor)
        oracle.cpu.mem_write(0x3be000,bytes(counts));oracle.words(oracle.sp,oracle.stop,0x1000000,0x1002000)
        oracle.cpu.reg_write(oracle.esp,oracle.sp)
        oracle.cpu.emu_start(0x1bcae0,oracle.stop,count=20000)
        actual=bytes(oracle.cpu.mem_read(0x1000000,0x2000));output=bytes(oracle.cpu.mem_read(0x3be000,4096))
        if (oracle.cpu.reg_read(oracle.eip)!=oracle.stop or oracle.cpu.reg_read(oracle.esp)!=oracle.sp+4 or
                actual!=after.actor+page[len(actor):] or output!=expected or
                bytes(oracle.cpu.mem_read(0x1002000,4096))!=descriptor):
            raise ValueError('complete original native get-up history differs')
        return digest(actual+output)

    def rear_contact(self,before,after,actors,counters):
        direction=self.native_physical.observed(before,after)
        if direction['donor']!=2:raise ValueError('paired get-up policy requires original-verified rear contact')
        return dict(native_direction=direction['native'],donor_direction=2,
            original_native_proof=direction['proof'],
            original_donor_predicate=self.donor_physical.rear_counter14(actors,counters,2),
            donor_extra_front_contact=0,
            scope='Rear direction short-circuits counter14; other target predicate masks are not guessed.')

    def blocked_counter(self,before,after,actors,counters):
        motion,nd=self.blocked_native
        if (read(before.descriptor,0)!=99 or read(before.actor,0x80)!=motion or
                before.descriptor[0x1c:0x5c]!=nd or before.descriptor!=after.descriptor or
                read(after.actor,0x41c,'I')!=0x20016 or
                before.counters[:304]!=after.counters[:304] or
                before.other_actor[0x350:0x354]!=after.other_actor[0x350:0x354]):
            raise ValueError('unqualified blocked native counter contact')
        physical=self.native_physical.observed(before,after)
        if physical['donor']!=2:
            raise ValueError('blocked counter policy requires original-verified rear contact')
        proof=self.donor_physical.blocked_counter(actors,counters,0x16)
        a=bytearray(actors[0]);write(a,0xc64,0x16,'H');updated=counter_return(a,0x16)
        return (updated,actors[1]),dict(original_native_direction=physical['proof'],
            original_donor_counter_return=proof,native_state=73,donor_state=77,
            donor_financial_events=[],
            scope='Blocked counter tail only; native99 and donor98 animation/style equivalence is not asserted.')
