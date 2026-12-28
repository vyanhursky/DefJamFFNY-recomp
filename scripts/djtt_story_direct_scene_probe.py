"""Original SE16/SE26 callers through direct reward closure to the next UI queue.

The queue is a stop boundary, not an emulated frontend or allocator. Crew data
and all reward callees execute through the existing guarded reward oracle.
"""
from djtt_story_crew_probe import CrewRewardOracle
from djtt_story_scene_probe import SceneCloseOracle
from djtt_move_probe import CODE_BASE,STOP
from djtt_story import advance_story_pages
from djtt_story_milestones import milestone_notifications
from djtt_story_rewards import apply_rewards,read


class DirectSceneOracle(CrewRewardOracle,SceneCloseOracle):
    def _block(self,cpu,address,size,user):
        if address==self.boundary:return
        r=address-CODE_BASE
        if 0x7fe20<=r and r+size<=0x8002c:return
        super()._block(cpu,address,size,user)

    def close(self,pages,flags,*,sequence=16):
        s,p,u,f=pages
        if (sequence not in (16,26) or flags not in (0,1) or sequence==26 and flags!=0
                or read(s,0)!=sequence or read(s,0x1f4)!=1 or s[0x219]!=2
                or read(s,0x258)!=0 or read(s,0x2f4,'h')!=-1 or p[0x46]!=1):
            raise ValueError('direct scene caller requires a registered final stage and inherited outcome')
        status,s,p=advance_story_pages(s,p,flags);milestone,s,p=milestone_notifications(s,p)
        if status!=3 or milestone!=-1:raise ValueError('direct scene has another terminal dispatch')
        self._begin(pages,flags);self.boundary=CODE_BASE+0x133ff4
        self.cpu.emu_start(CODE_BASE+0x7fe20,STOP,count=200000)
        if self.cpu.reg_read(self.reg.UC_MIPS_REG_PC)!=self.boundary:
            raise AssertionError('scene did not reach direct reward entry')
        dispatch=self._check((s,p,u,f),flags)
        expected=apply_rewards(s,p,u,f,flags,self.tables)
        self.boundary=CODE_BASE+0x47c14
        self.cpu.emu_start(CODE_BASE+0x133ff4,STOP,count=self.instruction_limit)
        if self.cpu.reg_read(self.reg.UC_MIPS_REG_PC)!=self.boundary:
            raise AssertionError('scene reward caller did not reach next UI queue')
        args=tuple(self.cpu.reg_read(v) for v in (self.reg.UC_MIPS_REG_A0,self.reg.UC_MIPS_REG_A1,self.reg.UC_MIPS_REG_A2))
        if args!=(CODE_BASE+0x125a64,CODE_BASE+0x125b4c,0):raise AssertionError('post-reward queue callbacks differ')
        self.guard_cursor()
        return dict(dispatch=dispatch,rewards=self._check(expected,flags),notification=-1,
            callbacks=['0x125a64','0x125b4c'],queue_argument=0)
