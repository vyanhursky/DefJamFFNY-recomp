"""Guarded original notification initializer, including milestone2/phase-end5.

No PSP UI queue runs. The milestone2 initializer clears story+1f8, whereas an
ordinary authored notification sets+202. Whole campaign/UI-object pages and
inherited result flags are checked. New original blocks stay bounded.
"""
from djtt_scene_family_probe import CompleteFamilyOracle
from djtt_story_scene_probe import OBJECT
from djtt_move_probe import CODE_BASE
from djtt_story_rewards import read,write


class FullFrontendOracle(CompleteFamilyOracle):
    def _block(self,cpu,address,size,user):
        relative=address-CODE_BASE
        # Inspected previous-progress getter used by original130eb8.
        if 0x2f4b4<=relative and relative+size<=0x2f4c4:
            self.seen.add(relative);return
        super()._block(cpu,address,size,user)

    def initialize_full_notification(self,pages,flags,identifier):
        s,p,u,f=pages;expected=bytearray(s)
        if identifier==2:
            if p[0x46]!=1 or s[0x1f8]!=1:raise ValueError('milestone2 lacks its dispatch flag')
            expected[0x1f8]=0
        elif identifier==5:
            if p[0x46]!=1 or s[0x1f8] or not(read(p,0x14,'H')==40 or p[0x44]==100 and p[0x45]!=100):
                raise ValueError('phase-end5 lacks original progress/fight predicate')
        else:
            if s[0x1f8] or read(s,0x2f4,'h')!=identifier or s[0x202]:raise ValueError('authored notification lacks original unshown state')
            expected[0x202]=1
        obj=bytearray(b'\xa5'*4096);self.cpu.mem_write(OBJECT,bytes(obj));write(obj,4,identifier)
        self.targets=set();self.reached=None
        proof=self.compare(pages,flags,0xb7a74,(bytes(expected),p,u,f))
        if bytes(self.cpu.mem_read(OBJECT,4096))!=obj:raise AssertionError('full notification object differs')
        return proof,(bytes(expected),p,u,f)
