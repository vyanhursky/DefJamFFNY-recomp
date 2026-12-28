"""Self-contained required-fight saves, independent of native DJFFNY progress.

The ordinary hub embedded here is a profile/resource loading base only. It is
never offered as the pending campaign's current hub. Actual source settlement
is already in the checkpoint; decoding/resuming cannot credit it again.
"""
import base64
from dataclasses import dataclass
import json
from campaign_slots import binding,HASH
from djtt_story_campaign import digest,json_bytes

SCHEMA='djtt-required-fight-save-1'
FLAGS={'native_map_projection','native_profile_policy','native_direct_map'}
ORIGIN_HASHES={'source_parent_commit','source_parent_checkpoint_sha256','win_acceptance_sha256',
    'win_result_sha256','win_receipt_sha256','admission_sha256','pending_checkpoint_sha256'}
ORIGIN_FIELDS=ORIGIN_HASHES|{'parent_event','pending_event','actual_parent_wins','assisted','cash','dp'}


def require(ok,message):
    if not ok:raise ValueError(message)


@dataclass(frozen=True)
class Pending:
    checkpoint:bytes
    loading_base:bytes
    fighter:dict
    native_flags:dict
    origin:dict

    def validate_format(self):
        binding(self.fighter)
        require(isinstance(self.checkpoint,bytes)and 0<len(self.checkpoint)<=131072
            and isinstance(self.loading_base,bytes)and 0<len(self.loading_base)<=1048576,'pending save page bounds differ')
        require(isinstance(self.origin,dict)and set(self.origin)==ORIGIN_FIELDS,'pending save origin fields differ')
        require(all(isinstance(self.origin[k],str)and HASH.fullmatch(self.origin[k])for k in ORIGIN_HASHES),'pending save origin digest differs')
        require(type(self.origin['parent_event'])is int and self.origin['parent_event']==1178
            and type(self.origin['pending_event'])is int and self.origin['pending_event']==70
            and type(self.origin['actual_parent_wins'])is int and self.origin['actual_parent_wins']==1
            and type(self.origin['assisted'])is bool,'pending save observed win/family differs')
        require(all(type(self.origin[k])is int and 0<=self.origin[k]<=0x7fffffff for k in('cash','dp')),'pending save economy metadata differs')
        require(self.origin['pending_checkpoint_sha256']==digest(self.checkpoint)
            and self.origin['source_parent_checkpoint_sha256']==digest(self.loading_base),'pending save page/origin binding differs')
        require(isinstance(self.native_flags,dict)and set(self.native_flags)<=FLAGS,'pending save native flags differ')
        from djtt_native_player_session import controller_type
        controller_type(self.native_flags,qa_fights=0)

    def encode(self):
        self.validate_format()
        value=dict(schema=SCHEMA,kind='required-fight',checkpoint=base64.b64encode(self.checkpoint).decode(),
            loading_base=base64.b64encode(self.loading_base).decode(),fighter=self.fighter,
            native_flags=self.native_flags,origin=self.origin)
        return json_bytes(dict(sha256=digest(json_bytes(value)),pending=value))

    def validate_source(self,services):
        from djtt_story_checkpoint import decode,encode
        from djtt_hub import decode_hub
        from djtt_campaign_plan import plan_bytes
        from djtt_story_rewards import read
        self.validate_format();value=json.loads(self.checkpoint)
        cp=decode(self.checkpoint,value['checkpoint']['sources'])
        require(encode(cp)==self.checkpoint and cp.phase=='awaiting_result'and cp.sequence==70,'pending save is not the unconsumed required fight')
        require(read(cp.profile,0x18)==self.origin['cash']and read(cp.profile,0x1c)==self.origin['dp'],
            'pending save changed settled campaign earnings')
        services.validate_record(cp)
        plan=services.plan(cp,1);require(plan['sequence']==70,'pending native plan family differs')
        base=decode_hub(self.loading_base,services)
        return cp,plan,plan_bytes(plan),base


def is_pending(raw):
    try:return json.loads(raw).get('pending',{}).get('schema')==SCHEMA
    except (ValueError,AttributeError,TypeError):return False


def decode(raw):
    require(isinstance(raw,bytes)and 0<len(raw)<=2*1024*1024,'pending save envelope bound differs')
    try:
        outer=json.loads(raw);value=outer['pending']
        require(set(outer)=={'sha256','pending'}and outer['sha256']==digest(json_bytes(value)),'pending save envelope digest differs')
        require(set(value)=={'schema','kind','checkpoint','loading_base','fighter','native_flags','origin'}
            and value['schema']==SCHEMA and value['kind']=='required-fight','pending save envelope schema differs')
        saved=Pending(base64.b64decode(value['checkpoint'],validate=True),base64.b64decode(value['loading_base'],validate=True),
            value['fighter'],value['native_flags'],value['origin'])
        saved.validate_format();require(saved.encode()==raw,'pending save is not canonically encoded');return saved
    except (KeyError,TypeError,AttributeError)as error:raise ValueError('malformed pending save')from error
