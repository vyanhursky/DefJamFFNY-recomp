"""Verify a passive native shop callback capture before source wallet replay.

The active runtime must independently supply bank/episode/profile and the exact
native log line. Captures carry no permission to enter a shop, change prices or
accept unobserved inventory edits. All native bytes stay in private evidence.
"""
from pathlib import Path
import json
import struct
from djtt_story_campaign import digest,json_bytes
from djtt_native_shop_wallet import operation,apply,require

SCHEMA='djtt-native-shop-callback-observation-2'
LEGACY='djtt-native-shop-callback-observation-1'
PROFILE_BYTES=0x5910
SHOP_VISITS=0x188
EQUIPPED=0x5564
EQUIPPED_END=0x5622
OUTFIT=EQUIPPED+12*4
OUTFIT_END=OUTFIT+3*4
FIELDS={'schema','ordinal','index','shop','action','arguments','native_before','native_after','before','after'}
TRAINING_PRICES=(5,25,50,100,225,500,1000,1500,2500,5000)


def training_cost(level,amount):
    require(0<=level<=50 and 0<=amount<=50-level,'native Gym selection exceeds the original training level bound')
    return sum(TRAINING_PRICES[value//5] for value in range(level,level+amount))


def _read(path,limit):
    require(not path.is_symlink(),'native shop capture traverses a symlink')
    with path.open('rb')as f:raw=f.read(limit+1)
    require(len(raw)<=limit,'native shop capture exceeds bound');return raw


def _profile(raw,name):
    require(len(raw)==PROFILE_BYTES and raw[8]==1,'native shop captured profile shape/loaded flag differs')
    actual=raw[12:44].split(b'\0',1)[0]
    require(isinstance(name,str)and 1<=len(name)<=8 and actual==name.encode('ascii'),'native shop captured character differs')
    return dict(cash=struct.unpack_from('<I',raw,0x20)[0],dp=struct.unpack_from('<I',raw,0x28)[0])


def observation(directory,ordinal,*,index,name,line,owner=None):
    require(type(ordinal)is int and 1<=ordinal<=4096 and type(index)is int and 0<=index<4,'native shop capture ordinal/profile differs')
    root=Path(directory);require(root.is_dir()and not root.is_symlink(),'native shop capture directory differs')
    stem=f'shop-{ordinal:04d}-';row=json.loads(_read(root/(stem+'receipt.json'),4096))
    legacy=type(row)is dict and row.get('schema')==LEGACY
    fields=(FIELDS-{'arguments'})|{'item','quantity'}if legacy else FIELDS
    require(type(row)is dict and set(row)==fields and row['schema']in(SCHEMA,LEGACY) and type(row['ordinal'])is int and row['ordinal']==ordinal and type(row['index'])is int and row['index']==index,'native shop capture identity differs')
    require(type(row['shop'])is int and 1<=row['shop']<=5 and row['action']in('purchase','refund'),'native shop capture callback differs')
    arguments=[row['item'],row['quantity']]if legacy else row['arguments']
    require(type(arguments)is list and 1<=len(arguments)<=2 and all(type(v)is int and -0x80000000<=v<=0x7fffffff for v in arguments),'native shop captured arguments differ')
    for kind in('before','after'):
        raw=_read(root/(stem+kind+'.bin'),PROFILE_BYTES)
        require(digest(raw)==row['native_'+kind]and _profile(raw,name)==row[kind],'native shop capture bytes/wallet differ')
    call=(f"item={row['item']} quantity={row['quantity']}"if legacy else'arguments='+','.join(map(str,arguments)))
    prefix='[DJTT-NATIVE-SHOP] CAPTURED' if owner is None else ('[DJTT-NATIVE-GYM] OWNED' if row['shop']==5 else '[DJTT-NATIVE-STORE] OWNED')
    expected=(f"{prefix} serial={ordinal} profile={index} place={row['shop']} action={row['action']} {call} "
        f"before={row['native_before']} after={row['native_after']} cash={row['before']['cash']}:{row['after']['cash']} dp={row['before']['dp']}:{row['after']['dp']}; original callback executed once, no source credit")
    if owner is not None:
        bank,menu,nonce=owner
        expected+=f'; bank={bank} menu={menu} nonce={nonce}'
    require(line.rstrip('\r\n')==expected,'native shop capture differs from observed callback log')
    return {**row,'arguments':arguments}


def replay(hub,directory,ordinal,*,bank,episode,index,name,line,refund_of=None):
    row=observation(directory,ordinal,index=index,name=name,line=line)
    unchanged=row['before']==row['after']
    if unchanged:
        from djtt_native_shop_wallet import balances
        require(balances(hub.checkpoint.profile)==row['before']and refund_of is None,'unchanged native shop wallet differs from source')
        result=hub;op=None
    else:
        op=operation(hub,bank=bank,episode=episode,index=index,ordinal=ordinal,shop=row['shop'],action=row['action'],arguments=row['arguments'],
            before=row['before'],after=row['after'],native_before=row['native_before'],native_after=row['native_after'],refund_of=refund_of)
        result=apply(hub,op)
    return result,dict(schema='djtt-native-shop-observation-replay-1',observation=digest(json_bytes(row)),operation=op,
        before_hub=digest(hub.encode()),after_hub=digest(result.encode()),wallet_unchanged=unchanged,new_credits=0,offer_refreshes=0)


def checked_shop_visits(previous, current, visited_shops):
    """The original profile routine (0x59880) adds bit 1 << place."""
    return (previous & ~current)==0 and ((previous ^ current) & ~visited_shops)==0


def same_shop_profile(previous, current, *, signed=False, visited_shops=0, outfit_refresh=False):
    """Allow observed shop visits and snapshots of the equipped slots."""
    from djtt_native_cap_photo import FILE_DELTA
    from djtt_owned_wallet import logical_profile
    expected=logical_profile(previous,signed=signed)
    if signed:
        previous=previous[FILE_DELTA:]
    restored=bytearray(current)
    # Cold Continue sets this separate runtime bit before the first callback.
    if signed and previous[0x3c]==0 and current[0x3c]==0x04:
        restored[0x3c]=0
    # Only accept added bits for original travel witnessed in this episode.
    if checked_shop_visits(previous[SHOP_VISITS],current[SHOP_VISITS],visited_shops):
        restored[SHOP_VISITS]=previous[SHOP_VISITS]
    # The original model refresh recomputes Charisma from the equipped items.
    if outfit_refresh and struct.unpack_from('<I',current,0x110)[0]<=50:
        restored[0x110:0x114]=previous[0x110:0x114]
    for equipped, backup, count in ((0x5564,0x5624,29*4),(0x55fc,0x5698,29)):
        end=backup+count
        if current[backup:end]==current[equipped:equipped+count]:
            restored[backup:end]=previous[backup:end]
    return expected==logical_profile(bytes(restored))


def _purchase_preview(previous, current, arguments, preview, *, signed, shop=1):
    """Restore the one equipped slot the original purchase already previewed."""
    from djtt_native_cap_photo import FILE_DELTA
    if preview is None or len(arguments)!=2:
        return current
    slot,item,variant=preview[:3]
    color=preview[3] if len(preview)==4 else variant
    # The jeweller buys the displayed SetPartOption value. SelectPart still
    # supplies the mesh variant used in the equipped item word.
    if shop==4:
        if len(preview)!=4 or arguments!=[item,color]:
            return current
    elif arguments!=[item,variant]:
        return current
    if not 0<=slot<38 or item==-1 or not 0<=variant<=255 or not 0<=color<=255:
        return current
    part=0x5564+slot*4
    option=0x55fc+slot
    packed=(item&0xff00ffff)|(variant<<16)
    equipped=struct.unpack_from('<I',current,part)[0]
    if (equipped!=packed and (len(preview)==4 or equipped!=item&0xffffffff)) or current[option]!=color:
        return current
    if signed:
        previous=previous[FILE_DELTA:]
    restored=bytearray(current)
    restored[part:part+4]=previous[part:part+4]
    restored[option]=previous[option]
    for equipped,backup,count in ((0x5564,0x5624,29*4),(0x55fc,0x5698,29)):
        if current[backup:backup+count]==current[equipped:equipped+count]:
            restored[backup:backup+count]=previous[backup:backup+count]
    # Native outfit previews update derived Charisma (14C20). The purchase
    # proves the previewed equipment, and the remaining profile stays covered.
    charisma=struct.unpack_from('<I',current,0x110)[0]
    if charisma<=50 and current[part:part+4]!=previous[part:part+4]:
        restored[0x110:0x114]=previous[0x110:0x114]
    return bytes(restored)


def _checkout_equipment(row, before, after, checkout=None):
    """The barber and tattoo checkout can apply the paid item directly."""
    unchanged=before[EQUIPPED:EQUIPPED_END]
    if after[EQUIPPED:EQUIPPED_END]==unchanged:
        return True
    if row['action']!='purchase' or checkout is None:
        return False
    args=row['arguments']
    slot,selected_item=checkout
    if row['shop']==3 and slot in (20,21) and args==[selected_item] and args[0]>=0:
        item=args[0]
    elif row['shop']==2 and slot in range(29,38) and args[-1]>>24==0x04:
        item=args[-1]
    else:
        return False
    expected=bytearray(unchanged)
    struct.pack_into('<I',expected,4*slot,item)
    return after[EQUIPPED:EQUIPPED_END]==expected


def _restore_tattoo_outfit(previous, before, after, *, signed):
    """Manny's hides clothing after recording the equipped parts for Back."""
    from djtt_native_cap_photo import FILE_DELTA
    if signed:
        previous=previous[FILE_DELTA:]
    clothes=previous[OUTFIT:OUTFIT_END]
    hidden=b'\xff'*(OUTFIT_END-OUTFIT)
    if (before[OUTFIT:OUTFIT_END]!=hidden or clothes==hidden or
            before[0x5624:0x5698]!=previous[EQUIPPED:EQUIPPED+29*4] or
            before[0x5698:0x56b5]!=previous[0x55fc:0x55fc+29]):
        return before,after
    return (before[:OUTFIT]+clothes+before[OUTFIT_END:],
            after[:OUTFIT]+clothes+after[OUTFIT_END:])


def store_purchase(directory, ordinal, *, index, name, line, native, prior, owner, visited_shops=0,
                   preview=None, checkout=None, outfit_refresh=False):
    row=observation(directory,ordinal,index=index,name=name,line=line,owner=owner)
    require(1<=row['shop']<=4,'original store identity differs')
    root=Path(directory);stem=f'shop-{ordinal:04d}-'
    before,after=(_read(root/(stem+kind+'.bin'),PROFILE_BYTES) for kind in ('before','after'))
    require(digest(before)==row['native_before'] and digest(after)==row['native_after'],
            'native store cache changed after observation')
    signed=prior is None
    previous=native if signed else prior
    require(before[SHOP_VISITS]==after[SHOP_VISITS],'original store callback changed shop visit flags')
    require(_checkout_equipment(row,before,after,checkout),'original store callback changed equipped items or options outside its purchase')
    if row['shop']==2:
        before,after=_restore_tattoo_outfit(previous,before,after,signed=signed)
    normalized=(_purchase_preview(previous,before,row['arguments'],preview,signed=signed,shop=row['shop'])
                if row['action']=='purchase' else before)
    require(same_shop_profile(previous,normalized,signed=signed,visited_shops=visited_shops,outfit_refresh=outfit_refresh),
            'original store before-profile differs from its signed purchase chain')
    return row,after


def gym_attribute_purchase(directory, ordinal, *, index, name, line, native, prior=None, owner=None,
                           upper_strength_only=False, visited_shops=1<<5, outfit_refresh=False):
    """Check the original attribute purchase against the signed parent."""
    from djtt_native_cap_photo import FILE_DELTA
    row = observation(directory, ordinal, index=index, name=name, line=line, owner=owner)
    arguments = row['arguments']
    allowed_attributes=(0,) if upper_strength_only else range(6)
    maximum=5 if upper_strength_only else 50
    label='Upper Strength' if upper_strength_only else 'Gym attribute'
    require(row['shop']==5 and row['action']=='purchase' and len(arguments)==2 and
            arguments[0] in allowed_attributes and 1<=arguments[1]<=maximum,
            f'only a qualified {label} training row is supported')
    root = Path(directory)
    stem = f'shop-{ordinal:04d}-'
    before, after = (_read(root / (stem + kind + '.bin'), PROFILE_BYTES)
                     for kind in ('before', 'after'))
    require(digest(before) == row['native_before'] and digest(after) == row['native_after'],
            'native Gym capture changed during verification')
    entry = SHOP_VISITS
    require(same_shop_profile(native if prior is None else prior,before,signed=prior is None,
                              visited_shops=visited_shops,outfit_refresh=outfit_refresh),
            'native Gym before-profile differs from the signed parent')
    entry_bit_set = prior is None and (native[FILE_DELTA+entry],before[entry])==(0,0x20)
    # Original 4EB60, category 2, increments the selected word at
    # profile+FC+4*item and debits the original price from profile+28.
    offset = 0xfc + 4 * arguments[0]
    old_level = struct.unpack_from('<I', before, offset)[0]
    new_level = struct.unpack_from('<I', after, offset)[0]
    required=training_cost(old_level,arguments[1])
    require(new_level == old_level + arguments[1] and row['before']['cash'] == row['after']['cash'],
            f'original Gym callback did not buy the selected {label} levels')
    require(row['before']['dp']-row['after']['dp']==required,
            'native Gym debit differs from the original training price')
    allowed = {*range(0x28, 0x2c), *range(offset, offset + 4)}
    require(all(i in allowed for i, (left, right) in enumerate(zip(before, after)) if left != right),
            f'native Gym callback changed fields outside {label} and DP')
    return row, after, dict(before=old_level, after=new_level), entry_bit_set


def gym_strength_purchase(directory, ordinal, *, index, name, line, native, prior=None, owner=None):
    """Preserve the exact Upper Strength contract used by historical audits."""
    return gym_attribute_purchase(directory, ordinal, index=index, name=name, line=line, native=native,
                                  prior=prior, owner=owner, upper_strength_only=True)
