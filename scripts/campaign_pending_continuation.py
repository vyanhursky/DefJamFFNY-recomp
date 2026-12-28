"""Prepared next-family save for an audited pending Jervis win -> required75.

Explicit recovery publishes only an independently audited human win to a
separate copied library. Default campaign_app dispatch is still unchanged.
The V1 parent envelope stays intact; its loading hub is not the new saved parent.
"""
import base64
from dataclasses import dataclass
import json
from campaign_pending import decode as decode_parent
from campaign_slots import HASH
from djtt_story_campaign import digest,json_bytes
from djtt_native_automatic import require

SCHEMA='djtt-required-fight-save-2'
FAMILY='djtt-pending70-win-required75-1'
HASHES={'parent_commit','parent_payload_sha256','parent_checkpoint_sha256','loading_base_sha256',
    'win_acceptance_sha256','win_result_sha256','win_receipt_sha256','admission_sha256','pending_checkpoint_sha256'}
FIELDS=HASHES|{'family','parent_event','pending_event','actual_new_wins','assisted','cash','dp'}


@dataclass(frozen=True)
class Continuation:
    parent:bytes
    checkpoint:bytes
    origin:dict

    @property
    def parent_save(self):return decode_parent(self.parent)
    @property
    def fighter(self):return self.parent_save.fighter
    @property
    def native_flags(self):return self.parent_save.native_flags
    @property
    def loading_base(self):return self.parent_save.loading_base

    def validate_format(self):
        require(isinstance(self.parent,bytes)and 0<len(self.parent)<=2*1024*1024
            and isinstance(self.checkpoint,bytes)and 0<len(self.checkpoint)<=131072,'continued pending page bounds differ')
        parent=self.parent_save  # V1 only: no recursive envelope chain.
        require(isinstance(self.origin,dict)and set(self.origin)==FIELDS,'continued pending origin fields differ')
        require(all(isinstance(self.origin[k],str)and HASH.fullmatch(self.origin[k])for k in HASHES),
            'continued pending origin digest differs')
        require(self.origin['family']==FAMILY and type(self.origin['parent_event'])is int and self.origin['parent_event']==70
            and type(self.origin['pending_event'])is int and self.origin['pending_event']==75
            and type(self.origin['actual_new_wins'])is int and self.origin['actual_new_wins']==1
            and type(self.origin['assisted'])is bool,'continued pending win/family differs')
        require(all(type(self.origin[k])is int and 0<=self.origin[k]<=0x7fffffff for k in('cash','dp')),
            'continued pending economy metadata differs')
        require(self.origin['parent_payload_sha256']==digest(self.parent)
            and self.origin['parent_checkpoint_sha256']==digest(parent.checkpoint)
            and self.origin['loading_base_sha256']==digest(parent.loading_base)
            and self.origin['pending_checkpoint_sha256']==digest(self.checkpoint),
            'continued pending parent/loading/next binding differs')

    def encode(self):
        self.validate_format()
        value=dict(schema=SCHEMA,kind='continued-required-fight',parent=base64.b64encode(self.parent).decode(),
            checkpoint=base64.b64encode(self.checkpoint).decode(),origin=self.origin)
        return json_bytes(dict(sha256=digest(json_bytes(value)),pending=value))

    def validate_source(self,services):
        from djtt_story_checkpoint import decode,encode
        from djtt_story_rewards import read
        from djtt_campaign_plan import plan_bytes
        self.validate_format();parent=self.parent_save
        before,_,_,base=parent.validate_source(services)
        value=json.loads(self.checkpoint);cp=decode(self.checkpoint,value['checkpoint']['sources'])
        require(encode(cp)==self.checkpoint and before.sequence==70 and cp.phase=='awaiting_result'and cp.sequence==75,
            'continued pending source is not the unconsumed75 family')
        require(read(cp.profile,0x18)==self.origin['cash']and read(cp.profile,0x1c)==self.origin['dp'],
            'continued pending source changed settled earnings')
        services.validate_record(cp);plan=services.plan(cp,1)
        require(plan['sequence']==75,'continued pending native plan family differs')
        return cp,plan,plan_bytes(plan),base


def decode(raw):
    require(isinstance(raw,bytes)and 0<len(raw)<=4*1024*1024,'continued pending envelope bound differs')
    try:
        outer=json.loads(raw);value=outer['pending']
        require(set(outer)=={'sha256','pending'}and outer['sha256']==digest(json_bytes(value)),
            'continued pending envelope digest differs')
        require(set(value)=={'schema','kind','parent','checkpoint','origin'}and value['schema']==SCHEMA
            and value['kind']=='continued-required-fight','continued pending envelope schema differs')
        saved=Continuation(base64.b64decode(value['parent'],validate=True),
            base64.b64decode(value['checkpoint'],validate=True),value['origin'])
        saved.validate_format();require(saved.encode()==raw,'continued pending envelope is not canonical');return saved
    except(KeyError,TypeError,AttributeError)as error:raise ValueError('malformed continued pending save')from error


def from_native(root):
    """Read-only builder: an actual independently audited win is mandatory."""
    from pathlib import Path
    from campaign_slots import CampaignSlots
    from campaign_native_pending import verify_source
    from djtt_native_pending_player import POLICY,configured_arguments
    from djtt_native_pending_player_audit import audit
    from djtt_campaign_prototype_native import services_for
    from djtt_story_campaign import read_checkpoint
    from djtt_story_rewards import read
    root=Path(root);accepted=audit(root)
    require(accepted.get('schema')==POLICY and type(accepted.get('actual_parent_wins'))is int and accepted.get('actual_parent_wins')==1
        and accepted.get('next_event')==75 and accepted.get('next_outcomes')==0
        and accepted.get('campaign_published')is False,'continued pending needs the actual player winning audit')
    require((root/'acceptance.json').is_file()and(root/'acceptance.json').read_bytes()==json_bytes(accepted),
        'continued pending frozen physical acceptance differs')
    source=json.loads((root/'source.json').read_text());_,_,_,origin=verify_source(Path(source['pending_source']))
    canonical=origin['canonical_source'];before=CampaignSlots(canonical['library']).load('djtt',canonical['slot'])
    require(before['commit']==canonical['commit']and digest(before['checkpoint'])==canonical['checkpoint_sha256'],
        'continued pending immutable parent snapshot differs')
    parent=decode_parent(before['checkpoint'])
    require(parent.checkpoint==(root/'provisional/0001-before.json').read_bytes(),
        'continued pending actual win belongs to another saved parent')
    declaration=json.loads((root/'player-session.json').read_text());child=(root/'provisional/0002-before.json').read_bytes()
    after=read_checkpoint(root/'provisional/0002-before.json')
    record=dict(family=FAMILY,parent_event=70,pending_event=75,actual_new_wins=1,assisted=declaration['assisted'],
        parent_commit=before['commit'],parent_payload_sha256=digest(before['checkpoint']),
        parent_checkpoint_sha256=digest(parent.checkpoint),loading_base_sha256=digest(parent.loading_base),
        win_acceptance_sha256=digest(json_bytes(accepted)),win_result_sha256=digest((root/'session/match-0001-result.bin').read_bytes()),
        win_receipt_sha256=digest((root/'provisional/0001-receipt.json').read_bytes()),
        admission_sha256=digest((root/'epochs/0002/automatic-proof.json').read_bytes()),pending_checkpoint_sha256=digest(child),
        cash=read(after.profile,0x18),dp=read(after.profile,0x1c))
    pending=Continuation(before['checkpoint'],child,record)
    args=configured_arguments(origin,root,assisted=declaration['assisted'],startup_check=False)
    pending.validate_source(services_for(args));return pending,canonical,accepted


PUBLICATION='djtt-native-required75-publication-1'

def recover(retained,root,library,slot):
    """Publish a fully audited HUMAN win to a separate copied extension library.

    Deterministic operation identity makes retrying recovery exact-once. No
    native launch/result is created here. Controlled KO audits are inadmissible.
    """
    from pathlib import Path
    import shutil
    from campaign_slots import CampaignSlots
    from djtt_story_campaign import write_once
    pending,canonical,accepted=from_native(retained)
    require(slot==canonical['slot'],'continued publication slot identifier differs')
    protected=Path(canonical['library']).resolve();root=Path(root).resolve()
    def disjoint(a,b):return a!=b and not a.is_relative_to(b)and not b.is_relative_to(a)
    require(disjoint(library.root,protected)and disjoint(root,protected)and disjoint(root,library.root),
        'continued publication needs separate source, work and copied library')
    source=CampaignSlots(protected);before=source.load('djtt',slot)
    require(before['commit']==pending.origin['parent_commit']and before['checkpoint']==pending.parent
        and before['record']['fighter']==pending.fighter,'continued publication immutable parent differs')
    payload=pending.encode()
    evidence=digest(json_bytes(dict(policy=PUBLICATION,acceptance=digest(json_bytes(accepted)),payload=digest(payload))))
    operation=digest(json_bytes(dict(policy=PUBLICATION,parent=before['commit'],payload=digest(payload),evidence=evidence)))
    record=dict(schema=PUBLICATION,library=str(library.root),slot=slot,parent=before['commit'],
        retained=str(Path(retained).resolve()),fighter=pending.fighter,checkpoint_sha256=digest(payload),operation=operation,evidence=evidence)
    target=library.directory('djtt',slot)
    if not(target/'current.json').exists():
        require(not target.exists(),'continued publication target is incomplete')
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copytree(source.directory('djtt',slot),target)
    root.mkdir(parents=True,exist_ok=True);write_once(root/'continued-publication.json',json_bytes(record))
    saved=library.commit('djtt',slot,payload,pending.fighter,operation=operation,evidence=evidence,expected=before['commit'])
    require(decode(saved['checkpoint'])==pending,'continued published bytes differ')
    receipt=dict(**record,commit=saved['commit'],revision=saved['record']['revision'],pending_event=75,
        actual_new_wins=1,carried_parent_wins=1,cash=pending.origin['cash'],dp=pending.origin['dp'],
        new_native_launches=0,new_results=0,new_settlements=0,source_unchanged=source.load('djtt',slot)==before,
        scope='One previously audited human Jervis win saved as unconsumed required75. Wallet is carried from source settlement; this publication applies no new outcome or earnings.')
    require(receipt['source_unchanged'],'continued publication changed protected source')
    write_once(root/'continued-receipt.json',json_bytes(receipt));return receipt


def is_continued(raw):
    try:return json.loads(raw).get('pending',{}).get('schema')==SCHEMA
    except(ValueError,AttributeError,TypeError):return False
