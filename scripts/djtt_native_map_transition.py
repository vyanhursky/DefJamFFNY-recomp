"""Private native Map recipe: select a source fight without the stock picker.

Only the DJTT shadow archive is rebuilt. The original native selection callback
and source offer remain authoritative; no stock opponents or outcomes are chosen.
"""
import json
import struct
import re
from pathlib import Path
from hd_assets import archive_entries,unpack_refpack
from djtt_native_phone_assets import big,refpack_literals
from djtt_story_campaign import digest

POLICY='djtt-native-direct-map-selection-1'
CURRENT_POLICY='djtt-native-direct-map-selection-2'
GEOMETRY_POLICY='djtt-native-direct-map-selection-3'
SUPPORTED_POLICIES=(POLICY,CURRENT_POLICY,GEOMETRY_POLICY)


def environment_value(policy):
    if policy not in SUPPORTED_POLICIES:raise ValueError('unknown direct native Map policy')
    return '1'if policy==POLICY else'2'


def require_projection(policy,venues):
    environment_value(policy)
    if policy==POLICY and any(v['fe_id']==13 for v in venues):
        raise ValueError('legacy direct Map cannot distinguish native pin13 information queries; use selection-specific generation2')

MOVIE='screens/battle/chsVenue.big'
PATCHED_APT='3360c98d39227cf247221af3f18788708e7bfc6f0c4c32a8513a4345d24a497d'
ORIGINAL_APT='ac722c4fb2b69d8dac3fa7e08d029816c06c5aacf1f947e934632a1cc8afb345'
# storyModeSelect has completed its original Crib.GetVenueInfo call and
# SetVariable at E0BF. Jump to the original function-end target at this balanced boundary,
# omitting only the stock tournament/opponent chooser and its overlay heading.
START=0xe0c0
END=0xe15f


def patch_movie(raw):
    if digest(raw)!=ORIGINAL_APT:raise ValueError('unqualified original native Map movie')
    if raw[START:START+5]!=bytes.fromhex('59aea5b2a7')or raw[END:END+1]!=b'\x9b':raise ValueError('native Map return boundary differs')
    # APT's aligned signed32 branch, not SWF's length-prefixed encoding.
    # Retain all other body bytes so native movie preprocessing and existing
    # instruction/branch boundaries outside this jump remain undisturbed.
    changed=bytearray(raw);changed[START]=0x99
    struct.pack_into('<i',changed,START+4,END-(START+8));patched=bytes(changed)
    if len(patched)!=len(raw)or patched[:START]!=raw[:START]or patched[START+8:]!=raw[START+8:]:raise ValueError('native Map recipe moved unrelated instructions')
    return patched


def patch_archive(blob,*,policy=POLICY):
    if policy not in SUPPORTED_POLICIES:raise ValueError('unknown direct native Map recipe')
    rows=list(archive_entries(blob));matches=[i for i,(name,_)in enumerate(rows)if name==MOVIE]
    if len(matches)!=1:raise ValueError('native Map archive binding differs')
    index=matches[0];name,packed=rows[index];inner_raw=unpack_refpack(packed);inner=list(archive_entries(inner_raw));parts=dict(inner)
    geometry=None
    if policy==POLICY:
        patched=patch_movie(parts['chsVenue.apt']);replacements={'chsVenue.apt':patched}
    elif policy==CURRENT_POLICY:
        from djtt_native_map_transition_v2 import patch_movie as patch_current
        patched,constants=patch_current(parts['chsVenue.apt'],parts['chsVenue.const']);replacements={'chsVenue.apt':patched,'chsVenue.const':constants}
    else:
        from djtt_native_map_transition_v3 import patch_movie as patch_current
        patched,constants,geometry=patch_current(parts['chsVenue.apt'],parts['chsVenue.const']);replacements={'chsVenue.apt':patched,'chsVenue.const':constants}
    changed=[(n,replacements.get(n,b))for n,b in inner]
    rows[index]=(name,refpack_literals(big(changed,inner_raw[:4])));result=big(rows,blob[:4])
    if list(archive_entries(unpack_refpack(dict(archive_entries(result))[MOVIE])))!=changed:raise ValueError('native Map archive round-trip differs')
    if [(n,digest(b))for n,b in archive_entries(result)if n!=MOVIE]!=[(n,digest(b))for n,b in archive_entries(blob)if n!=MOVIE]:raise ValueError('native Map changed another movie')
    proof=dict(policy=policy,original_apt_sha256=ORIGINAL_APT,patched_apt_sha256=digest(patched),
        return_boundary=START,omitted_body_end=END,input_archive_sha256=digest(blob),patched_archive_sha256=digest(result),
        unchanged_outer_movies=len(rows)-1,unchanged_inner_assets=[n for n,b in inner if n not in replacements])
    if policy!=POLICY:
        from djtt_native_map_transition_v2 import ORIGINAL_CONST
        proof.update(original_const_sha256=ORIGINAL_CONST,patched_const_sha256=digest(constants),selection_callback='Crib.ResetMatchList',stock_shop_district_omitted=True)
    if geometry is not None:proof['map_geometry']=geometry
    return result,proof


def validate(asset,env,enabled):
    proof=asset.get('native_map_transition')
    if not enabled:
        if proof is not None or env.get('RECOMP_DJTT_NATIVE_DIRECT_MAP')not in(None,'0','off'):raise ValueError('undeclared direct native Map transition')
        return
    policy=POLICY if enabled is True else enabled
    expected=PATCHED_APT
    if policy in(CURRENT_POLICY,GEOMETRY_POLICY):
        from djtt_native_map_transition_v2 import PATCHED_APT as expected,ORIGINAL_CONST,PATCHED_CONST
        if not isinstance(proof,dict)or proof.get('original_const_sha256')!=ORIGINAL_CONST or proof.get('patched_const_sha256')!=PATCHED_CONST or proof.get('selection_callback')!='Crib.ResetMatchList'or proof.get('stock_shop_district_omitted')is not True:raise ValueError('direct native Map selection/query recipe differs')
    if policy==GEOMETRY_POLICY:
        from djtt_native_map_transition_v3 import PATCHED_APT as expected,GEOMETRY_HASH
        from djtt_story_campaign import json_bytes
        if not isinstance(proof.get('map_geometry'),dict)or digest(json_bytes(proof['map_geometry']))!=GEOMETRY_HASH:
            raise ValueError('native Map backed-widget geometry differs')
    if not isinstance(proof,dict)or proof.get('policy')!=policy or proof.get('original_apt_sha256')!=ORIGINAL_APT or proof.get('patched_apt_sha256')!=expected or proof.get('return_boundary')!=START or proof.get('omitted_body_end')!=END or proof.get('patched_archive_sha256')!=asset['patched_archive_sha256']or env.get('RECOMP_DJTT_NATIVE_DIRECT_MAP')!=environment_value(policy):raise ValueError('direct native Map recipe/environment binding differs')


def physical(root,count,*,policy=POLICY):
    environment_value(policy)
    callback='Crib.GetVenueInfo'if policy==POLICY else'Crib.ResetMatchList'
    root=Path(root);saved=json.loads((root/'session.json').read_text());expected=[]
    for n in range(1,count+1):
        selected=json.loads((root/f'epochs/{n:04d}/native-selection.json').read_text())
        # The ordinary source replay owns the exact SELECT/token/byte position.
        text=selected['text'];expected.append(text.replace('[DJTT-NATIVE-HUB] SELECT ','[DJTT-NATIVE-MAP] DIRECT ',1)+'; observed '+callback)
    rows=[];pending=None;queries=0
    with Path(saved['log']).open()as stream:
        for line in stream:
            if line.startswith('[FUNCCALL] '):
                call=line[11:].lower().replace(' ','').strip()
                if any(v in call for v in('getscreeninfo(story/chooseop','getscreeninfo(story/tournament'))or call.startswith('crib.getnextmatch(')or(policy==POLICY and call.startswith('crib.resetmatchlist(')):raise ValueError('direct native Map entered the stock opponent picker')
                if call.startswith('crib.getvenueinfo('):queries+=1
                if call.startswith(callback.lower()+'('):
                    if pending is not None:raise ValueError('direct Map repeated an unresolved selection callback')
                    match=re.fullmatch(re.escape(callback.lower())+r'\(([0-9]+)\)',call)
                    if match is None:raise ValueError('direct Map callback arguments differ')
                    pending=int(match[1])
            if line.startswith('[DJTT-NATIVE-MAP] DIRECT '):
                if pending is None:raise ValueError('direct Map choice lacks its actual native callback')
                match=re.fullmatch(r'\[DJTT-NATIVE-MAP\] DIRECT source=([0-9]+) pin=[0-9]+ token=[0-9a-f]{64}; observed '+re.escape(callback),line.strip())
                if match is None or int(match[1])!=pending:raise ValueError('direct Map callback selects another source ID')
                rows.append(line.strip());pending=None
    if rows!=expected or pending is not None:raise ValueError('direct Map physical choice frontier differs')
    proof=dict(policy=policy,actual_native_choices=count,stock_picker_visits=0,source_selection_preserved=True)
    if policy!=POLICY:proof.update(information_queries=queries,stock_shop_district_omitted=True)
    return proof
