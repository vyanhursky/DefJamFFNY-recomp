"""Replay observed FFNY shop debits into a source campaign hub.

This ledger is a persistence contract, not a price oracle or purchase admission.
Its caller must bind real native callbacks/snapshots to the active bank/episode.
Legacy hubs remain byte-identical. Original offer selection and RNG never rerun.
"""
from dataclasses import replace
import json,re
from djtt_story_campaign import digest,json_bytes
from djtt_story_checkpoint import encode
from djtt_story_rewards import read,write

SCHEMA='djtt-native-shop-wallet-1'
HUB_SCHEMA='djtt-source-hub-native-wallet-1'
SOURCE='native_shop_wallet'
LIMITS=dict(cash=99999999,dp=9999999)
FIELDS={'schema','operation','bank','episode','index','ordinal','parent','offer','shop','action','arguments','before','after','native_before','native_after','refund_of'}


def require(ok,message):
    if not ok:raise ValueError(message)


def hexfield(value,length=64):
    return isinstance(value,str)and re.fullmatch('[0-9a-f]{'+str(length)+'}',value)is not None


def balances(profile):
    return dict(cash=read(profile,0x18,'I'),dp=read(profile,0x1c,'I'))


def validate(row):
    require(type(row)is dict and set(row)==FIELDS,'native shop operation fields differ')
    value={k:v for k,v in row.items()if k!='operation'}
    require(row['schema']==SCHEMA and hexfield(row['operation'])and digest(json_bytes(value))==row['operation'],'native shop operation identity differs')
    require(hexfield(row['bank'],16)and all(hexfield(row[k])for k in('episode','parent','offer','native_before','native_after')),'native shop operation binding differs')
    for key,low,high in(('index',0,3),('ordinal',1,65535),('shop',1,5)):
        require(type(row[key])is int and low<=row[key]<=high,'native shop operation '+key+' differs')
    require(type(row['arguments'])is list and 1<=len(row['arguments'])<=2 and all(type(v)is int and -0x80000000<=v<=0x7fffffff for v in row['arguments']),'native shop original arguments differ')
    require(row['action']in('purchase','refund')and(row['refund_of']is None or hexfield(row['refund_of'])),'native shop operation action differs')
    for name in('before','after'):
        b=row[name]
        require(type(b)is dict and set(b)==set(LIMITS)and all(type(b[k])is int and 0<=b[k]<=LIMITS[k]for k in LIMITS),'native shop operation balance differs')
    delta={k:row['after'][k]-row['before'][k]for k in LIMITS}
    require(any(delta.values()),'native shop operation has no wallet change')
    if row['action']=='purchase':require(row['refund_of']is None and all(v<=0 for v in delta.values()),'native shop purchase must only debit the wallet')
    else:require(row['refund_of']is not None and all(v>=0 for v in delta.values()),'native shop refund must reference a purchase')
    require(row['native_before']!=row['native_after'],'native shop changed wallet without changed native bytes')
    return delta


def operation(hub,*,bank,episode,index,ordinal,shop,action,arguments,before,after,native_before,native_after,refund_of=None):
    value=dict(schema=SCHEMA,bank=bank,episode=episode,index=index,ordinal=ordinal,
        parent=digest(encode(hub.parent)),offer=digest(json_bytes(hub.proof)),shop=shop,action=action,arguments=list(arguments),
        before=dict(before),after=dict(after),native_before=native_before,native_after=native_after,refund_of=refund_of)
    row=dict(value,operation=digest(json_bytes(value)));validate(row);return row


def apply(hub,row):
    delta=validate(row)
    require(row['parent']==digest(encode(hub.parent))and row['offer']==digest(json_bytes(hub.proof)),'native shop operation belongs to another source offer')
    for previous in hub.wallet:
        if previous['operation']==row['operation']:
            require(previous==row,'native shop duplicate operation bytes differ');return hub
        require((previous['bank'],previous['index'])==(row['bank'],row['index']),'native shop operation changed character or bank')
        require((previous['episode'],previous['ordinal'])!=(row['episode'],row['ordinal']),'native shop operation ordinal conflicts')
    require(len(hub.wallet)<1024,'native shop operation count exceeds bound')
    same=[p for p in hub.wallet if p['episode']==row['episode']]
    if same:
        require(hub.wallet[-1]['episode']==row['episode']and row['ordinal']>same[-1]['ordinal'],'native shop operation is out of episode order')
    require(balances(hub.checkpoint.profile)==row['before'],'native shop before-wallet differs from source')
    if row['action']=='refund':
        original=next((p for p in hub.wallet if p['operation']==row['refund_of']),None)
        require(original is not None and original['action']=='purchase','native shop refund has no admitted purchase')
        require(original['episode']==row['episode'],'native shop refund belongs to another episode')
        require(not any(p['refund_of']==row['refund_of']for p in hub.wallet),'native shop purchase was already refunded')
        require(all(original[k]==row[k]for k in('shop','arguments')),'native shop refund item differs')
        require(all(delta[k]==original['before'][k]-original['after'][k]for k in LIMITS),'native shop refund differs from original debit')
    row=json.loads(json_bytes(row))
    wallet=(*hub.wallet,row);profile=bytearray(hub.checkpoint.profile)
    write(profile,0x18,row['after']['cash']);write(profile,0x1c,row['after']['dp'])
    cp=replace(hub.checkpoint,profile=bytes(profile),sources={**hub.checkpoint.sources,SOURCE:digest(json_bytes(list(wallet)))})
    cp.validate();return replace(hub,checkpoint=cp,wallet=wallet)


def native_saved_balances(native):
    from djtt_native_cap_photo import validate,FILE_DELTA
    validate(native)
    return dict(cash=read(native,FILE_DELTA+0x20,'I'),dp=read(native,FILE_DELTA+0x28,'I'))


def require_saved_wallet(hub,native):
    require(native_saved_balances(native)==balances(hub.checkpoint.profile),'signed native wallet differs from source campaign wallet')
