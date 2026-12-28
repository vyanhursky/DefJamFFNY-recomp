"""Source-bound pre-fight confirmations; zero fight/results/progression effects.

The original event getter, retained-opponent header patch and after-dialogue
queue are checked. Authored battle intros and DJTT combat remain separate.
"""
from dataclasses import replace
import struct
from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_story import event_dialogue
from djtt_prefight_source import event_id,patch_opponent
from djtt_story_rewards import read,write

POLICY='djtt-full-source-prefight-confirmations-1'
POLICY_HASH=digest(POLICY.encode('ascii'))
SOURCE='prototype_full_prefight_policy'


def enabled(cp):
    value=cp.sources.get(SOURCE)
    if value is not None and value!=POLICY_HASH:raise ValueError('prefight policy differs')
    return value is not None


def start(cp,requested=False):
    if enabled(cp)and not requested:raise ValueError('prefight checkpoint requires explicit option')
    return replace(cp,sources={**cp.sources,SOURCE:POLICY_HASH})if requested else cp


def key(cp,kind):return f'full_prefight_{kind}_{cp.sequence}_{read(cp.state,0x1f4)}'


def binding(cp):
    return digest(json_bytes(dict(sequence=cp.sequence,stage=read(cp.state,0x1f4),
        pages=digest(cp.state+cp.profile+cp.unlocks+cp.frontend),rng=list(cp.rng_words),
        front=cp.rng_front,rear=cp.rng_rear,draws=cp.rng_draws,
        parent=cp.sources.get('parent_checkpoint',cp.sources.get('prototype_parent')))))


def ready(cp):
    if not enabled(cp)or event_id(cp.state)<0:return True
    # The existing actor-choice action already includes this exact prelude.
    if cp.sequence==640 and'crew_actor_ready_640'in cp.sources:return True
    return cp.sources.get(key(cp,'ready'))==binding(cp)and key(cp,'confirmation')in cp.sources


def prepare(services,cp,parent=None):
    if ready(cp):return cp,None
    if cp.phase!='awaiting_result'or read(cp.state,0x21c+60*read(cp.state,0x1f4))!=1:
        raise ValueError('prefight requires an awaiting physical fight')
    event=event_id(cp.state);raw=(services.args.assets/f'maestro/eventdata/EV{event:04d}.bin').read_bytes()
    working=patch_opponent(raw,cp.state);event_dialogue(working)
    proof=services.prefight_oracle().inspect(cp.state,raw)
    context=dict(schema=POLICY,policy=POLICY,sequence=cp.sequence,stage=read(cp.state,0x1f4),event=event,
        before_sha256=digest(encode(cp)),binding=binding(cp),source_event_sha256=digest(raw),working_event_sha256=digest(working),
        parent_receipt_sha256=digest(json_bytes(parent))if parent is not None else'0'*64,
        parent_evidence='actual-native-result'if parent and(parent.get('played_fight')is True or parent.get('parent_evidence')=='actual-native-result')else'native-map-selection'if parent is None and cp.sources.get('native_campaign_menu')else'supplied-outcome',
        original_checks=proof,new_fight_result=False,performance_credit=0)
    pending=replace(cp,sources={**cp.sources,key(cp,'pending'):digest(json_bytes(context))})
    return pending,context


def manifest(services,cp,parent):
    if(not enabled(cp)or cp.phase!='awaiting_result'or parent.get('policy')!=POLICY
        or cp.sources.get(key(cp,'pending'))!=digest(json_bytes(parent))or ready(cp)
        or parent.get('binding')!=binding(cp)or parent.get('event')!=event_id(cp.state)):
        raise ValueError('prefight context is stale or already confirmed')
    event=parent['event'];raw=(services.args.assets/f'maestro/eventdata/EV{event:04d}.bin').read_bytes();working=patch_opponent(raw,cp.state)
    if digest(raw)!=parent['source_event_sha256']or digest(working)!=parent['working_event_sha256']:raise ValueError('prefight source changed')
    parsed=event_dialogue(working);identifier=digest(json_bytes(dict(policy=POLICY,before=digest(encode(cp)),parent=digest(json_bytes(parent)))))
    pages=[]
    for number,p in enumerate(parsed['pages']):
        row=dict(number=number,kind='dialogue',source_page=number,dialogue_number=number+1,speaker=p['speaker_slot'],body='\n'.join(p['lines'][:p['declared_line_count']]))
        row['token']=digest(json_bytes(dict(action=identifier,number=number,page=row)));pages.append(row)
    return dict(schema='djtt-scene-confirmation-action-1',policy=POLICY,id=identifier,transaction_id=identifier,
        before_sha256=digest(encode(cp)),parent_receipt_sha256=digest(json_bytes(parent)),
        event=event,notification=-1,pages=pages,dialogue_pages=len(pages),pre_fight=True,new_fight_result=False,
        source_event_sha256=digest(raw),working_event_sha256=digest(working),parent_evidence=parent['parent_evidence'])


def complete(services,cp,parent,accepted):
    action=manifest(services,cp,parent)
    if tuple(accepted)!=tuple(p['token']for p in action['pages']):raise ValueError('prefight remains unconfirmed')
    queue=services.prefight_oracle().after_dialogue(cp.state)
    confirmation=digest(json_bytes(dict(action=action['id'],accepted=list(accepted))))
    sources={k:v for k,v in cp.sources.items()if k!=key(cp,'pending')}
    sources.update({key(cp,'ready'):binding(cp),key(cp,'confirmation'):confirmation})
    done=replace(cp,sources=sources)
    receipt=dict(schema='djtt-full-prefight-receipt-1',policy=POLICY,sequence=cp.sequence,stage=read(cp.state,0x1f4),
        before_sha256=digest(encode(cp)),parent_receipt_sha256=digest(json_bytes(parent)),confirmation_sha256=confirmation,
        confirmed_pages=len(action['pages']),ready_fight=True,terminal=False,milestone_dispatch=-1,
        new_fight_result=False,performance_credit=0,authored_cash_delta=0,authored_dp_delta=0,rng_draws=0,
        original_checks=dict(after_dialogue_queue=queue),parent_evidence=action['parent_evidence'],
        output_pages_sha256=digest(done.state+done.profile+done.unlocks+done.frontend))
    return done,receipt


class PrefightOracle:
    def __init__(self,elf):
        from djtt_move_probe import PSPMoveOracle,CODE_BASE,INPUT,GLOBAL_BASE
        from unicorn import UC_HOOK_CODE
        class Original(PSPMoveOracle):
            def _block(self,cpu,address,size,user):
                r=address-CODE_BASE
                if address==CODE_BASE+0x47c14:return
                if any(a<=r and r+size<=b for a,b in((0x7cddc,0x7ce64),(0x7ced8,0x7cf14),(0x130838,0x130848),
                    (0x130aa0,0x130ab0),(0x130a1c,0x130a3c),(0x130a80,0x130aa0),(0x7fdbc,0x7fdd4))):return
                super()._block(cpu,address,size,user)
        self.original=Original(elf);o=self.original;o.cpu.hook_del(o.input_read_hook)
        self.state,self.obj,self.event=INPUT,INPUT+0x2000,INPUT+0x3000
        o.put(GLOBAL_BASE+0xfac,self.state);o.put(CODE_BASE+0x2cecb8,self.obj)
        o.cpu.hook_add(UC_HOOK_CODE,lambda cpu,*_:cpu.emu_stop(),begin=CODE_BASE+0x47c14,end=CODE_BASE+0x47c14)

    def inspect(self,state,event):
        o=self.original;obj=bytearray(b'\xa5'*256);obj[0x34]=0;write(obj,0x58,self.event)
        o.cpu.mem_write(self.state,state);o.cpu.mem_write(self.obj,bytes(obj));o.cpu.mem_write(self.event,event+b'\x69'*32)
        o.allowed_writes=[];o.call(0x7ced8,[])
        if o.cpu.reg_read(o.reg.UC_MIPS_REG_V0)!=(event_id(state)&0xffffffff):raise AssertionError('original prefight event differs')
        o.allowed_writes=[(self.event+12,self.event+28)];o.call(0x7cddc,[])
        working=patch_opponent(event,state)
        if(bytes(o.cpu.mem_read(self.state,4096))!=state or bytes(o.cpu.mem_read(self.obj,256))!=obj
            or bytes(o.cpu.mem_read(self.event,len(event)+32))!=working+b'\x69'*32):raise AssertionError('original prefight header/pages/guards differ')
        return dict(event=event_id(state),source_event_sha256=digest(event),working_event_sha256=digest(working),state_preserved=True)

    def after_dialogue(self,state):
        from djtt_move_probe import CODE_BASE,STACK,STOP
        o=self.original;o.cpu.mem_write(self.state,state);o.allowed_writes=[];r=o.reg
        for i in range(1,32):o.cpu.reg_write(r.UC_MIPS_REG_0+i,0)
        o.cpu.reg_write(r.UC_MIPS_REG_SP,STACK)
        o.cpu.emu_start(CODE_BASE+0x7fdbc,STOP,count=10000)
        queue=tuple(o.cpu.reg_read(reg)for reg in(r.UC_MIPS_REG_A0,r.UC_MIPS_REG_A1,r.UC_MIPS_REG_A2))
        if(queue!=(CODE_BASE+0x1300fc,CODE_BASE+0x130194,1)or o.cpu.reg_read(r.UC_MIPS_REG_PC)!=CODE_BASE+0x47c14
            or o.cpu.reg_read(r.UC_MIPS_REG_SP)!=STACK or bytes(o.cpu.mem_read(self.state,4096))!=state):raise AssertionError('original after-dialogue queue differs')
        return dict(queue_rvas=['0x1300fc','0x130194',1],state_preserved=True,queue_not_executed=True)
