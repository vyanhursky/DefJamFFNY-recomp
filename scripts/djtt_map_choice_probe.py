"""Execute the complete original13038c venue selector without adapted callees."""
from djtt_story_condition_probe import ConditionOracle,RNG
from djtt_story_selection_probe import STATE
from djtt_move_probe import CODE_BASE,GLOBAL_BASE,STACK
from djtt_map_choice import select_venue
from djtt_story_campaign import digest
from djtt_story_rewards import read


class VenueChoiceOracle(ConditionOracle):
    def __init__(self,elf):
        super().__init__(elf)
        from unicorn import UC_PROT_READ,UC_PROT_WRITE
        self.cpu.mem_protect(STATE,4096,UC_PROT_READ|UC_PROT_WRITE)
        self.put(GLOBAL_BASE+0xfac,STATE)

    def _block(self,cpu,address,size,user):
        if not CODE_BASE+0x13038c<=address or address+size>CODE_BASE+0x130408:
            raise AssertionError(f'outside original venue click:{address-CODE_BASE:#x}+{size}')

    def select(self,state,venue):
        expected=select_venue(state,venue);self.cpu.mem_write(STATE,state);self.cpu.mem_write(STACK-4096,b'\x5a'*4096)
        rng=bytes(self.cpu.mem_read(RNG,4096));self.call(0x13038c,[venue]);actual=bytes(self.cpu.mem_read(STATE,4096))
        if actual!=expected or self.cpu.reg_read(self.reg.UC_MIPS_REG_V0)!=expected[0x1e8]or bytes(self.cpu.mem_read(RNG,4096))!=rng or bytes(self.cpu.mem_read(STACK-4096,4096))!=b'\x5a'*4096:
            raise AssertionError('original venue choice/state/RNG/stack differs')
        return dict(entry='0x13038c',before_sha256=digest(state),after_sha256=digest(actual),selected=bool(actual[0x1e8]),sequence=read(actual,0),venue=venue,rng_unchanged=True)
