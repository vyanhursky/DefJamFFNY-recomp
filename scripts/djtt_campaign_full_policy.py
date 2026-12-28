"""Small, data-free policy identity shared with bounded checkpoint decoding."""
import hashlib
import json

POLICY='djtt-full-campaign-host-combat-placeholder-arenas-1'
SOURCE='prototype_full_campaign_policy'
CORPUS_SHA='a6a3ade79a2ee66dd6010f8f971666ac86e8e3666d2084de13bcc88b0113d130'
_record=dict(policy=POLICY,corpus=CORPUS_SHA,temporary_arena=6)
POLICY_HASH=hashlib.sha256((json.dumps(_record,sort_keys=True,indent=2)+'\n').encode()).hexdigest()
