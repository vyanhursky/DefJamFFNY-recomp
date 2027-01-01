"""Explicit cold-resume wire for an already-settled70 -> pending75 family."""
import re
from djtt_story_campaign import digest,json_bytes
from djtt_native_automatic import require
POLICY='djtt-native-cold-required75-entry-2'

def entry_request(profile,event,checkpoint,plan,proof):
    require(type(profile)is int and 0<=profile<=3 and type(event)is int and event==75,
        'continued entry requires the qualified75 family')
    require(all(isinstance(v,str)and re.fullmatch('[0-9a-f]{64}',v)for v in(checkpoint,plan,proof)),
        'continued entry digest differs')
    token=digest(json_bytes(dict(policy=POLICY,profile=profile,event=event,checkpoint=checkpoint,plan=plan,proof=proof)))
    return f'DJNE2\n{token}\n{profile}\n{event}\n{checkpoint}\n{plan}\n{proof}\n'.encode('ascii')
