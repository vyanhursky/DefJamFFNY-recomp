"""Original scene-completion and terminal-notification dispatch boundaries.

The UI queue is observed at entry, never executed. A separate notification
object is synthetic. Complete advancement, milestone and reward routines have
their existing whole-page oracles; these fragments check the surrounding order.
"""
import hashlib
import struct

from djtt_move_probe import CODE_BASE,GLOBAL_BASE,INPUT,STACK,STOP
from djtt_story_milestone_probe import MilestoneOracle
from djtt_story_reward_probe import PAGES
from djtt_story import advance_story_pages
from djtt_story_milestones import milestone_notifications
from djtt_story_rewards import read,write

OBJECT=INPUT+0xd000


class SceneCloseOracle(MilestoneOracle):
    def __init__(self,elf,names):
        super().__init__(elf,names)
        from unicorn import UC_PROT_READ,UC_PROT_WRITE,UC_HOOK_CODE
        self.cpu.mem_protect(OBJECT,4096,UC_PROT_READ|UC_PROT_WRITE)
        self.put(CODE_BASE+0x2cff40,OBJECT)
        self.boundary=None
        self.cpu.hook_add(UC_HOOK_CODE,self._stop)

    def _stop(self,cpu,address,size,user):
        if address==self.boundary:cpu.emu_stop()

    def _block(self,cpu,address,size,user):
        r=address-CODE_BASE
        if address==self.boundary:return
        if any(a<=r and r+size<=b for a,b in
               ((0x7fe20,0x7febc),(0xb7a74,0xb7b7c),(0xb7b7c,0xb7cf8),
                (0x130afc,0x130b0c),(0x130c38,0x130c5c),
                (0x130e54,0x130e78),(0x130eb8,0x130f80))):return
        super()._block(cpu,address,size,user)

    def _begin(self,pages,flags):
        for (at,_),page in zip(PAGES,pages):self.cpu.mem_write(at,page)
        self.cpu.mem_write(GLOBAL_BASE+0x1bdf8,struct.pack('<H',flags))
        self.cpu.mem_write(STACK-0x3000,b'\x5a'*0x3000)
        for i in range(1,32):self.cpu.reg_write(self.reg.UC_MIPS_REG_0+i,0)
        self.cpu.reg_write(self.reg.UC_MIPS_REG_SP,STACK)
        self.cpu.reg_write(self.reg.UC_MIPS_REG_S0,1)

    def _check(self,expected,flags):
        actual=tuple(bytes(self.cpu.mem_read(at,size)) for at,size in PAGES)
        if actual!=expected:raise AssertionError('scene caller whole pages differ')
        if bytes(self.cpu.mem_read(GLOBAL_BASE+0x1bdf8,2))!=struct.pack('<H',flags):
            raise AssertionError('scene caller changed inherited result flags')
        if bytes(self.cpu.mem_read(STACK-0x3000,64))!=b'\x5a'*64:
            raise AssertionError('scene caller stack canary changed')
        return dict(pages_sha256=hashlib.sha256(b''.join(actual)).hexdigest(),inherited_flags=flags)

    def dispatch(self,pages,flags):
        s,p,u,f=pages
        if (read(s,0)!=11 or read(s,0x1f4)!=2 or s[0x219]!=3 or read(s,0x294)!=0
                or p[0x46]!=1 or read(s,0x2f4,'h')!=4):
            raise ValueError('scene dispatch requires the bounded SE11 final stage')
        status,s,p=advance_story_pages(s,p,flags)
        milestone,s,p=milestone_notifications(s,p)
        if status!=3 or milestone!=-1:raise ValueError('scene needs another terminal dispatch branch')
        self._begin(pages,flags);self.boundary=CODE_BASE+0x47c14
        self.cpu.emu_start(CODE_BASE+0x7fe20,STOP,count=200000)
        if self.cpu.reg_read(self.reg.UC_MIPS_REG_PC)!=self.boundary:
            raise AssertionError('scene did not reach notification queue')
        args=tuple(self.cpu.reg_read(v) for v in (self.reg.UC_MIPS_REG_A0,self.reg.UC_MIPS_REG_A1,self.reg.UC_MIPS_REG_A2))
        if args!=(CODE_BASE+0xb775c,CODE_BASE+0xb7824,5):raise AssertionError('scene notification callbacks differ')
        return dict(notification=4,callbacks=['0xb775c','0xb7824'],**self._check((s,p,u,f),flags))

    def notification(self,pages,flags):
        s,p,u,f=pages
        expected=bytearray(s);expected[0x202]=1
        obj=bytearray(b'\xa5'*4096);self.cpu.mem_write(OBJECT,bytes(obj));write(obj,4,4)
        self.boundary=None
        proof=self.compare(pages,flags,0xb7a74,(bytes(expected),p,u,f))
        if bytes(self.cpu.mem_read(OBJECT,4096))!=obj:raise AssertionError('notification object differs')
        return dict(identifier=4,**proof)

    def reward_dispatch(self,pages,flags):
        self._begin(pages,flags);self.put(OBJECT+4,4);self.boundary=CODE_BASE+0x133ff4
        self.cpu.emu_start(CODE_BASE+0xb7b7c,STOP,count=20000)
        if self.cpu.reg_read(self.reg.UC_MIPS_REG_PC)!=self.boundary:
            raise AssertionError('notification did not reach original reward entry')
        return dict(reward_entry='0x133ff4',**self._check(pages,flags))
