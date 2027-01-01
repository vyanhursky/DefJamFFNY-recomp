"""Source-bound automatic native launch proof; V1 qualifies Jervis70 only.

No Map selection, supplied outcome or save publication is manufactured here.
The physical parent, source summary and every required scene acknowledgement
must replay before its next typed plan can be admitted.
"""
import json
import re
from pathlib import Path
import djtt_campaign_frontend as frontend
import djtt_campaign_prototype_native as native
from djtt_campaign_plan import plan_bytes, read_initial
from djtt_results_presentation import replay as replay_result, service as results_service
from djtt_story_campaign import digest, json_bytes, read_checkpoint
from djtt_story_checkpoint import encode

POLICY = 'djtt-native-automatic-jervis-admission-1'
EXPANDED_POLICY = 'djtt-native-automatic-pool148-admission-2'
FAMILIES={POLICY:frozenset({70}),EXPANDED_POLICY:frozenset({70,148})}
HASH_KEYS = ('token', 'parent_plan', 'result', 'summary', 'proof', 'receipt', 'checkpoint', 'plan')


def require(value, message):
    if not value:
        raise ValueError(message)


def request(*, profile, parent, **hashes):
    require(type(profile) is int and 0 <= profile <= 3, 'automatic native profile differs')
    require(type(parent) is int and 1 <= parent < 100, 'automatic native parent differs')
    require(set(hashes) == set(HASH_KEYS), 'automatic native digest fields differ')
    require(all(isinstance(v, str) and re.fullmatch('[0-9a-f]{64}', v) for v in hashes.values()),
            'automatic native digest differs')
    lines = ['DJNA1', hashes['token'], str(profile), str(parent), str(parent + 1)]
    lines.extend(hashes[k] for k in HASH_KEYS[1:])
    return ('\n'.join(lines) + '\n').encode('ascii')


def transport_request(policy,event,*,profile,parent,**hashes):
    require(policy in FAMILIES and type(event)is int and event in FAMILIES[policy],
        'automatic transport event/policy is not qualified')
    raw=request(profile=profile,parent=parent,**hashes)
    if policy==POLICY:return raw
    lines=raw.decode('ascii').splitlines();lines[0]='DJNA2';lines.insert(5,str(event))
    return('\n'.join(lines)+'\n').encode('ascii')

def automatic_selected(value):
    """Read the original source inspection, not a presentation label or guess."""
    if not isinstance(value, dict):
        return False
    checked = value.get('inspection', {}).get('original', {}).get('selection', {})
    return checked.get('automatic') is True or automatic_selected(value.get('prior_selection'))


def admission(root, services, parent, actions, results, events, log, profile, *, policy=POLICY):
    require(policy in FAMILIES,'automatic source admission policy is unknown')
    from djtt_native_source_admission import replay
    return replay(root,services,parent,actions,results,events,log,profile,
        policy=policy,allowed_events=FAMILIES[policy])
