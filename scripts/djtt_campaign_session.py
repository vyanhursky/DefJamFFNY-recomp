"""Publish a verified closed native campaign into its independent save slot.

Publication uses the original campaign replay and complete native-save restore
proof. A slot update cannot import unconfirmed scenes, unsupported outcomes or
an unrelated character/parent. The native retail save tree is never written.
"""
from pathlib import Path
import json
from campaign_slots import CampaignSlots,data,sha,binding
from djtt_story_campaign import read_checkpoint
from djtt_story_checkpoint import encode


def initialize(library,slot,checkpoint,character,*,evidence):
    cp=read_checkpoint(Path(checkpoint))
    if cp.phase!='awaiting_result':raise ValueError('new campaign slot requires an unconsumed checkpoint')
    payload=encode(cp);character=binding(character)
    operation=sha(data(dict(kind='campaign-initialize',checkpoint=sha(payload),fighter=character['id'])))
    return library.commit('djtt',slot,payload,character,operation=operation,evidence=evidence,expected=None)


def publish_closed(library,slot,work,args,*,expected):
    from djtt_campaign_prototype_native import audit_session
    current=library.load('djtt',slot)
    work=Path(work);configuration=json.loads((work/'configuration.json').read_text());report=json.loads((work/'session.json').read_text())
    journal=(work/'campaign.json').read_bytes();duplicate=current['record']['operation']==sha(journal)
    if not duplicate and current['commit']!=expected:raise ValueError('campaign slot changed before session publication')
    if (not configuration.get('full_campaign')or not report.get('campaign_committed')
            or configuration.get('native_profile_index',2)!=current['record']['fighter']['native_profile_index']
            or getattr(args,'native_profile_index',2)!=current['record']['fighter']['native_profile_index']):
        raise ValueError('native session is not a committed matching campaign/character')
    if not duplicate and configuration['parent_checkpoint_sha256']!=sha(current['checkpoint']):raise ValueError('native session belongs to a different campaign parent')
    boundary=[];audit=audit_session(work,args,checkpoint_out=boundary)
    payload=encode(boundary[0])
    if payload!=(work/'continuation.json').read_bytes():raise ValueError('native continuation differs from original replay')
    receipt=json.loads((work/'continuation-receipt.json').read_text())
    if (receipt.get('checkpoint_sha256')!=sha(payload)or not receipt.get('native_saves_restored')
            or receipt.get('new_result_on_resume')is not False):raise ValueError('native continuation restoration receipt differs')
    if payload==current['checkpoint']and not duplicate:return dict(saved=False,unchanged=True,slot=current,audit=audit)
    evidence=sha(data(dict(campaign=sha(journal),session=sha((work/'session.json').read_bytes()),audit=audit)))
    committed=library.commit('djtt',slot,payload,current['record']['fighter'],operation=sha(journal),evidence=evidence,expected=expected)
    return dict(saved=not duplicate,unchanged=duplicate,slot=committed,audit=audit)
