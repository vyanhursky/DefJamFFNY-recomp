"""Separately qualified normal rear counter-kick financial conversion.

The native and donor animations differ. Only the accepted handler/foot role and
original financial routines are mapped; this does not replace native physics.
"""
import struct
from djtt_front_getup_combat_probe import FrontGetupCombatOracles
from djtt_contact_flag_probe import DonorContactOracle
from djtt_move_probe import PSPMoveOracle,CODE_BASE,INPUT,FIGHTERS,TABLE,STACK
from djtt_move_metadata import tables,decode_waza
from djtt_motion_tables import named_record
from djtt_story_rewards import read,write
from djtt_story_campaign import digest


class SuccessfulCounterReturnOracle(DonorContactOracle):
    def check(self,actors,counters):
        a=list(map(bytearray,actors));write(a[0],0xc64,0xe,'H')
        expected=bytearray(a[0]);write(expected,0x24,read(expected,0x24,'I')+1)
        page,count=self.banks(tuple(map(bytes,a)),counters);r=self.reg
        sp=STACK-0x100
        self.cpu.mem_write(sp+0x10,struct.pack('<I',INPUT))
        self.cpu.reg_write(r.UC_MIPS_REG_SP,sp);self.cpu.reg_write(r.UC_MIPS_REG_S0,INPUT)
        self.execute(0x21fe10,0x21fe58)
        if self.cpu.reg_read(r.UC_MIPS_REG_SP)!=sp:raise ValueError('normal counter return stack differs')
        proof=self.check_banks((bytes(expected),bytes(a[1])),counters,page,count)
        return (bytes(expected),bytes(a[1])),proof


class CounterGetupCombatOracles(FrontGetupCombatOracles):
    def __init__(self,elf,assets,host):
        super().__init__(elf,assets,host)
        self.counter_return=SuccessfulCounterReturnOracle(elf)
        data=(assets/'main_all.dat').read_bytes();_,groups,profiles=tables(data)
        psp=PSPMoveOracle(elf);psp.cpu.mem_write(INPUT,data);psp.put(CODE_BASE+0x2cc264,INPUT)
        psp.allowed_writes=[(TABLE,TABLE+0x9c+36*len(profiles))];psp.call(0x2122f4,[])
        psp.allowed_writes=[(FIGHTERS,FIGHTERS+2*0x15f0)]
        psp.cpu.mem_write(FIGHTERS,bytes(2*0x15f0));psp.put(FIGHTERS+0x18,0,107)
        psp.call(0x24cac0,[FIGHTERS,FIGHTERS,98])
        descriptor=bytes(psp.cpu.mem_read(FIGHTERS+0x1380,96))
        ordinal=read(profiles[107],98*2,'H')&0xfff
        decoded,_=decode_waza(groups[0]['moves'][ordinal][1])
        motion=read(profiles[107],600+2*profiles[107][398],'h')
        native_motion,native=self.blocked_native
        if (read(descriptor,0)!=98 or descriptor[0x18:0x54]!=decoded[:0x3c] or psp.duration_calls or
                (native_motion,motion)!=(59,273) or named_record(groups[0]['motions'][motion][1])[0]!='N11F1AA' or
                read(native,0x36,'h')!=5 or read(descriptor,0x46,'h')!=5):
            raise ValueError('normal counter counterpart descriptor differs')
        metadata=dict(native_move=99,donor_move=98,native_motion=native_motion,donor_motion=motion,
            native_weight=5,donor_weight=5,native_descriptor_sha256=digest(native),
            donor_descriptor_sha256=digest(descriptor),provider='CP K__: native97 / donor107',duration_adapters=0,
            native_motion_name='N0147AA1',donor_motion_name='N11F1AA',motion_equivalence=False,
            conversion='Original normal counter-foot handler counterpart; financial semantics only')
        self.moves[99]=(descriptor,native,metadata);self.metadata.append(metadata)

    def normal_counter(self,before,after,actors,counters):
        self.descriptor(before)
        if (read(before.actor,0x30)!=73 or before.header[13]!=2 or
                read(before.descriptor,0)!=99 or before.descriptor!=after.descriptor or
                read(before.actor,0x41c,'I')!=0x20002 or read(after.actor,0x41c,'I')!=0x2000e or
                read(after.other_actor,0x30)!=17 or read(after.other_actor,0x914,'I')!=2 or
                read(after.other_actor,0x91e,'H')&0xe0):
            raise ValueError('unqualified normal rear counter-foot context')
        physical=self.rear_contact(before,after,actors,counters)
        updated,proof=self.counter_return.check(actors,counters)
        return updated,dict(physical,original_counter_return=proof,
            original_counter_controls_sha256='0444535b769f0cca711e40de76427e644320b949c3628161623669466b721444',
            native_type=2,donor_type=8,donor_financial_events=[],motion_equivalence=False,
            scope='Normal rear counter-foot accepted contact; original history/score, no weak-hit count or animation equivalence')
