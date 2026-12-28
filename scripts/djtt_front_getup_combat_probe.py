"""Separate normal front-get-up adapter; historical rear policy stays fixed."""
from djtt_getup_combat_probe import GetupCombatOracles
from djtt_front_contact_probe import FrontContactOracle
from djtt_front_contact import normal_contact_type,transient_predicates,front_hit
from djtt_story_rewards import read


class FrontGetupCombatOracles(GetupCombatOracles):
    def __init__(self,elf,assets,host):
        super().__init__(elf,assets,host)
        self.front_physical=FrontContactOracle(elf)

    def front_contact(self,before,after,actors,counters):
        direction=self.native_physical.observed(before,after)
        if direction['donor']==2:return self.rear_contact(before,after,actors,counters)
        if not direction['donor']&1:
            # Side-angle negative controls execute this same short circuit.
            # Deliberately poison the unread masks instead of inferring them.
            proof=self.front_physical.counter14(actors,counters,direction['donor'],0xffffffff,0xffff)
            return dict(native_direction=direction['native'],donor_direction=direction['donor'],
                original_native_proof=direction['proof'],original_donor_predicate=proof,
                donor_extra_front_contact=0,
                scope='Original-verified nonfront direction short-circuits counter14; target masks are not consumed.')
        # Full original normal get-up and weak controls qualify these accepted
        # nonclashing post-damage branches. Other masks/reactions/blocked front
        # contacts still require their own resolver qualification.
        state=read(before.actor,0x30);argument=before.header[13]
        expected={69:(1,14),71:(8,17)}.get(state)
        if (expected is None or argument!=expected[0] or
                read(after.actor,0x41c,'H')&0x70 or
                read(after.other_actor,0x30)!=expected[1] or
                read(after.other_actor,0x914,'I')!=argument or
                read(after.other_actor,0x91e,'H')&0xe0):
            raise ValueError('unqualified normal front-get-up target context')
        kind=normal_contact_type(state,argument)
        transient=transient_predicates(read(after.other_actor,0x91e,'H'))
        proof=self.front_physical.counter14(actors,counters,direction['donor'],kind,transient)
        return dict(native_direction=direction['native'],donor_direction=direction['donor'],
            original_native_proof=direction['proof'],original_donor_predicate=proof,
            native_type=argument,donor_type=kind,native_transient_mask=0,donor_transient_mask=transient,
            donor_extra_front_contact=int(front_hit(direction['donor'],kind,transient)),
            phase_writer_controls_sha256='9250c5d9067eaeafbfd64a9b0edcd61862e48f2160e61b656d7353ef8ff514ce',
            predicate_controls_sha256='c2fbb6c998dd9d8667f45a30c4addd2d0006ed3e9f5a6cfc1382f35d98bb09b3',
            original_getup_controls_sha256='93cbba53421c3e6919807b0a678c7ba98b07f3ef15d2e62838a82f62f22ddb90',
            original_weak_controls_sha256='a2afb7baa929d75daa998dcbd09d1fc267e91e973bd13089515404bcc64b2c7e',
            scope='Accepted normal weak/get-up front contact, qualified native reaction/clear phase predicates; typed original PSP counter14 input, not whole physics.')
