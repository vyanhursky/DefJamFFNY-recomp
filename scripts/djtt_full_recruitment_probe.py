"""General source recruitment table copy and persistence; no UI allocator.

The first authored venue selects its original venue-map region. Starting area2
uses the separate original candidate table; all other areas use the common
rows. Original b4bd8..b4cb4 copies candidates into a synthetic ready UI object.
Original b49a0/30c48 performs the selected appends. No fight or win is supplied.
"""
import struct
from djtt_full_frontend_probe import FullFrontendOracle
from djtt_recruitment_probe import RecruitmentOracle
from djtt_story_scene_probe import OBJECT
from djtt_move_probe import CODE_BASE,STOP
from djtt_story_rewards import read,write
from djtt_campaign_recruitment import selected


class FullRecruitmentOracle(RecruitmentOracle,FullFrontendOracle):
    def _block(self,cpu,address,size,user):
        relative=address-CODE_BASE
        if 0xb4bd8<=relative and relative+size<=0xb4cb4:return
        super()._block(cpu,address,size,user)

    def offer_full(self,state,profile,groups):
        venue=read(state,0x22c,'b');area=profile[0xd]
        regions=[i for i,g in enumerate(groups)if venue in [n for n,flag in g.members]]
        if len(regions)!=1 or not 0<=area<=4:raise ValueError('recruit venue must have one original region')
        region=regions[0];base=0x2cfdf8 if area==2 else 0x2cfd30;row=0x2cfe0c if area==2 else 0x2cfd44
        count=self.word(CODE_BASE+base+region*4)
        if not 0<=count<=9:raise ValueError('recruit candidate count exceeds original UI')
        ids=tuple(struct.unpack('<'+str(count)+'I',self.cpu.mem_read(CODE_BASE+row+region*36,count*4)))
        if any(n>=68 for n in ids):raise ValueError('recruit candidate outside donor roster')
        obj=bytearray(b'\xa5'*4096);write(obj,0xc,OBJECT+0x400);expected=bytearray(obj)
        write(expected,0x24,count)
        for i,n in enumerate(ids):write(expected,0x400+i*4,n)
        self.cpu.mem_write(OBJECT,bytes(obj));self.put(CODE_BASE+0x2cfec0,OBJECT)
        pages=(state,profile,bytes(4096),bytes(4096));self._begin(pages,0)
        r=self.reg
        for register,value in((r.UC_MIPS_REG_V0,area),(r.UC_MIPS_REG_S0,region*4),(r.UC_MIPS_REG_S1,region),(r.UC_MIPS_REG_S2,OBJECT),(r.UC_MIPS_REG_S3,CODE_BASE+0x2d0000)):
            self.cpu.reg_write(register,value)
        # Area2 jumps over the common-row reset instruction after its loop.
        boundary=CODE_BASE+(0xb4cb8 if area==2 else 0xb4cb4)
        self.targets={boundary};self.reached=None
        self.cpu.emu_start(CODE_BASE+0xb4bd8,STOP,count=10000)
        if self.reached!=boundary or bytes(self.cpu.mem_read(OBJECT,4096))!=expected:
            raise AssertionError('original candidate table copy differs')
        proof=self._check(pages,0)
        return dict(starting_area=area,venue=venue,region=region,count=count,ids=list(ids),
            count_rva=hex(base+region*4),ids_rva=hex(row+region*36),original_copy=proof,
            scope='Independent venue-map region, original table-copy fragment; original XML parser covered by selector, allocator/UI not executed')

    def persist_full(self,pages,flags,ids,mask,expected):
        indices=selected(mask,len(ids),len(ids));obj=bytearray(b'\xa5'*4096)
        write(obj,0x24,len(ids)+1);write(obj,0xc,OBJECT+0x400);write(obj,0x18,OBJECT+0x500)
        struct.pack_into('<'+str(len(ids)+1)+'i',obj,0x400,*ids,0)
        obj[0x500:0x501+len(ids)]=bytes(int(i in indices)for i in range(len(ids)+1))
        self.cpu.mem_write(OBJECT,bytes(obj));self.put(CODE_BASE+0x2cfec0,OBJECT)
        self.targets=set();self.reached=None
        proof=self.compare(pages,flags,0xb49a0,expected)
        if bytes(self.cpu.mem_read(OBJECT,4096))!=obj:raise AssertionError('general recruitment UI guards differ')
        return proof
