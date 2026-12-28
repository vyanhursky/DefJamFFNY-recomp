"""Execute the original result caller's stage-statistics branch, read-only.

Stop before either statistics dispatch or advancement. The routines behind
those boundaries have separate whole-page oracles; this checks their caller.
"""
import hashlib

from djtt_move_probe import PSPMoveOracle,CODE_BASE,GLOBAL_BASE,INPUT,STACK,STOP
from djtt_story_rewards import read


class StatisticsGateOracle(PSPMoveOracle):
    def __init__(self,elf):
        super().__init__(elf)
        from unicorn import UC_PROT_NONE,UC_PROT_READ,UC_PROT_WRITE,UC_PROT_EXEC,UC_HOOK_CODE
        self.cpu.hook_del(self.input_read_hook)
        for at,end,_ in self.cpu.mem_regions():
            self.cpu.mem_protect(at,end-at+1,UC_PROT_READ|(UC_PROT_EXEC if at in (CODE_BASE,STOP) else 0))
        self.cpu.mem_protect(INPUT,0x200000,UC_PROT_NONE)
        self.cpu.mem_protect(INPUT,4096,UC_PROT_READ)
        self.cpu.mem_protect(0x4000000,0x10000,UC_PROT_NONE)
        self.cpu.mem_protect(STACK-4096,4096,UC_PROT_READ|UC_PROT_WRITE)
        self.put(GLOBAL_BASE+0xfac,INPUT)
        self.allowed_writes=[(STACK-4096,STACK)]
        self.cpu.hook_add(UC_HOOK_CODE,self._stop,begin=CODE_BASE+0x80da4,end=CODE_BASE+0x80dac)

    def _stop(self,cpu,address,size,user):
        if address in (CODE_BASE+0x80da4,CODE_BASE+0x80dac):cpu.emu_stop()

    def _block(self,cpu,address,size,user):
        rva=address-CODE_BASE
        if rva in (0x80da4,0x80dac):return
        if not any(a<=rva and rva+size<=b for a,b in
                   ((0x80d54,0x80d74),(0x130a5c,0x130a80),(0x130aa0,0x130ab0))):
            raise AssertionError(f'outside statistics caller gate: {rva:#x}+{size}')

    def check(self,state):
        if len(state)!=4096 or not 0<=read(state,0x1f4)<state[0x219]<=3:
            raise ValueError('requires a complete valid current-stage story page')
        self.cpu.mem_write(INPUT,state);self.cpu.mem_write(STACK-4096,b'\x5a'*4096)
        r=self.reg
        for i in range(1,32):self.cpu.reg_write(r.UC_MIPS_REG_0+i,0)
        self.cpu.reg_write(r.UC_MIPS_REG_SP,STACK)
        self.cpu.reg_write(r.UC_MIPS_REG_S0,1)
        self.cpu.emu_start(CODE_BASE+0x80d54,STOP,count=200)
        pc=self.cpu.reg_read(r.UC_MIPS_REG_PC)-CODE_BASE
        applied=read(state,0x254+60*read(state,0x1f4))!=0
        if pc!=(0x80da4 if applied else 0x80dac):raise AssertionError('original statistics dispatch differs')
        if bytes(self.cpu.mem_read(INPUT,4096))!=state or bytes(self.cpu.mem_read(STACK-4096,4096))!=b'\x5a'*4096:
            raise AssertionError('statistics caller changed its input or stack')
        return dict(applied=applied,boundary=hex(pc),state_sha256=hashlib.sha256(state).hexdigest())
