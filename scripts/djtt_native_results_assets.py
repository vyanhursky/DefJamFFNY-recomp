"""Route only a current-owned results Continue; retain the FFNY result movie.

Original stats animation, art, counters and stock Story/Battle key handler stay
in place. Unknown/unowned result scopes delegate to the original handler.
"""
import math
import struct
from djtt_native_apt_overrides import append_overrides,require
from djtt_native_phone_assets import big
from djtt_story_campaign import digest
from hd_assets import archive_entries,unpack_refpack
from langpack import big_alignment,big_entries,big_replace,refpack_store
MOVIE='screens/battle/matchSm1.big'
APT='11a1f03425804c0cdf3c47251181bccf81f44ceb22705c6bac49d77adfbfb53c'
CONST='e51193cfd19500e0cb1fcd58b96ca38add1b0d26fce401f9bc1f744cf37423ac'

# The single- and two-panel summaries both load the 44x44 retail _2p artwork.
# Their native CAF controller instead draws using the herothumb model bounds
# (36.5x36.5). Give the result branch dedicated child movies so the same
# controllers can still use the stock thumbnail movies elsewhere.
HERO_PREFIX = b'thumbs/herothumb\0'
RESULT_PREFIX = b'thumbs/djttthumb\0'
RESULT_EDGE = 44.0
HERO_BOUNDS = (-0.5, -0.5, 0.0, 36.0, 36.0, 0.0)
THUMB_APT = (
    '1a1e892c516ac2b7081bc70e540672cead2dd4b62710f83ffcfd74a3f3d3215c',
    '045fdac34eb5c81f07f5f17f9e10f104ce9590960a7bf4f0750f5c122f5d18ea',
    '9be1c05c0b39c2e768a2981cf49e4f92bcf6ee0a01fe728f1026579e2e44a815',
    'cec0aaa5a739dd42a9d39a7a970d210d449168f4f25c26c96dd871d13c5963e2',
)
THUMB_MODEL = (
    '46fe6baecc3d2d0c8758625c30a6a12b15abb2f274f42567e9cb1780e0c5b2a4',
    'efabfc4994d5563e257accc03b3f04f1edfeaf249364a7ae27362b251913b5c4',
    '4f16dd15b54d95f7bf3ebd0edb9bb91fb614011a628b014e554b95f9c123d06b',
    '4603bc28b639e2db3949ca521215ee2f556dfa05a4875c9c1ce94596e374e67b',
)
THUMB_CONST = 'a1ad3e00ac7bbddc09e024f79918f45b33879cfd9abc89c4da2b9ce0f88ce6dc'
HERO_PLACEMENT = 168
HERO_MODEL = 1932
HERO_BOX = 1520


def result_photo_const(raw):
    # patch_movie already qualifies the exact original constants for each
    # summary. The other branch still uses its own retail portrait URL.
    require(raw.count(HERO_PREFIX) == 1, 'native result CAF portrait path differs')
    return raw.replace(HERO_PREFIX, RESULT_PREFIX)


def result_photo_child(raw, index):
    source, target = f'herothumb{index}', f'djttthumb{index}'
    parts = dict(archive_entries(raw))
    require(set(parts) == {f'{source}.{ext}' for ext in ('apt', 'const', 'o')},
            'native CAF thumbnail archive differs')
    movie = bytearray(parts[f'{source}.apt'])
    const = parts[f'{source}.const']
    model = bytearray(parts[f'{source}.o'])
    require((digest(movie), digest(const), digest(model))
            == (THUMB_APT[index - 1], THUMB_CONST, THUMB_MODEL[index - 1]),
            'native CAF thumbnail inputs differ')

    # Use the original controller binding, clip event, and texture draw.
    # Place at the same result photo anchor as the retail tile.
    require(struct.unpack_from('<6f', movie, HERO_PLACEMENT + 16) == (1, 0, 0, 1, 0.5, 0.5),
            'native CAF thumbnail placement differs')
    struct.pack_into('<2f', movie, HERO_PLACEMENT + 32, 0.0, 0.0)

    # The controller reads the model's trailing min/max fields to size its
    # dynamic texture quad. Scale the model, culling bounds, and center with it.
    require(struct.unpack_from('<6f', model, HERO_BOX) == HERO_BOUNDS
            and struct.unpack_from('<8f', model, HERO_MODEL + 108) == (-0.5, -0.5, 0, 1, 36, 36, 0, 1),
            'native CAF thumbnail geometry differs')
    factor = RESULT_EDGE / (HERO_BOUNDS[3] - HERO_BOUNDS[0])
    scale = 144.0 * factor
    translation = (72.0 - HERO_BOUNDS[0]) * factor
    struct.pack_into('<2f', model, HERO_MODEL + 76, scale, scale)
    struct.pack_into('<2f', model, HERO_MODEL + 92, translation, translation)
    struct.pack_into('<6f', model, HERO_BOX, 0, 0, 0, RESULT_EDGE, RESULT_EDGE, 0)
    struct.pack_into('<8f', model, HERO_MODEL + 108, 0, 0, 0, 1, RESULT_EDGE, RESULT_EDGE, 0, 1)
    center = RESULT_EDGE / 2
    struct.pack_into('<4f', model, HERO_MODEL + 140, center, center, 0, math.hypot(center, center))

    output = bytearray(raw)
    updated = {source + '.apt': movie, source + '.o': model}
    for name, at, size, entry_at in big_entries(raw):
        if name in updated:
            output[at:at + size] = updated[name]
        start = entry_at + 8
        output[start:start + len(source)] = target.encode('ascii')
    return bytes(output)


def build_continue(c,original):
 # Preserve original first-A stats snap. Only a completed list may continue.
 c.var('playerContent1');c.string('building');c.emit(0x4e,0x74,0x49);c.jump(0x9d,'query');c.jump(0x99,'original')
 c.label('query');c.string('Campaign.ResultContinue()');c.method('FuncCall',1,result=True);c.string('1');c.emit(0x49);c.jump(0x9d,'accepted')
 c.label('original');original()
 c.label('accepted');c.ret()


def build_dual_continue(c,original):
 # Native two-fighter summary has a post-snap lock and per-controller list.
 c.var('xLocked');c.emit(0x73,0x49);c.jump(0x9d,'original')
 c.string('playerContent');c.var('nContrID');c.emit(0x47,0x1c);c.string('building');c.emit(0x4e,0x74,0x49);c.jump(0x9d,'query');c.jump(0x99,'original')
 c.label('query');c.string('Campaign.ResultContinue()');c.method('FuncCall',1,result=True);c.string('1');c.emit(0x49);c.jump(0x9d,'accepted')
 c.label('original');original()
 c.label('accepted');c.ret()


TEXTS=('playerContent1','building','Campaign.ResultContinue()','FuncCall','_root','1')


def patch_movie(raw,const,*,dual=False):
 expected_apt='7a747a5d2bf12b82f0d7f9f6605867c54dd48080137b983892632cfa77fd7ac1'if dual else APT
 expected_const='6ff6d8cafdc44deeceedbc2020a9a109707c6586dee4366b80680cbb91838b55'if dual else CONST
 definition=0x2f54 if dual else 0x26d0;pool=0x2d5c if dual else 0x259c
 require(digest(raw)==expected_apt and digest(const)==expected_const,'native original result input differs')
 renamed=bytearray(raw);renamed.extend(bytes(-len(renamed)%4));name_at=len(renamed);renamed+=b'djttOriginalResultKeyX\0'
 require(raw[definition]==0x9b,'native result keyX definition differs');struct.pack_into('<I',renamed,definition+4,name_at)
 out,proof=append_overrides(bytes(renamed),const,frame=1,pool_at=pool,definitions=[dict(name='keyX',original_name='djttOriginalResultKeyX',definition=definition,build=build_dual_continue if dual else build_continue)],texts=TEXTS+('xLocked','playerContent','nContrID'))
 allowed=lambda i:definition+4<=i<definition+8 or proof['frame_header']<=i<proof['frame_header']+8
 require(all(a==b or allowed(i)for i,(a,b)in enumerate(zip(raw,out))),'native result wrapper changed unrelated original bytes')
 return out,dict(schema='djtt-native-owned-results-continue-1',participants=2 if dual else 1,input_apt_sha256=expected_apt,input_const_sha256=expected_const,output_apt_sha256=digest(out),wrapper=proof,original_results_art_retained=True,original_statistics_animation_retained=True,original_unowned_handler_retained=True,rewards_changed=False)


def patch_archive(raw):
 rows=dict(archive_entries(raw));replacements={};proofs=[]
 for n in(1,2):
  movie=f'screens/battle/matchSm{n}.big'
  inner=unpack_refpack(rows[movie]);parts=dict(archive_entries(inner));key=f'matchSm{n}'
  changed,proof=patch_movie(parts[key+'.apt'],parts[key+'.const'],dual=n==2)
  const=result_photo_const(parts[key+'.const'])
  replacements[movie]=refpack_store(big_replace(inner,{key+'.apt':changed,key+'.const':const}))
  proofs.append(proof)
 children={}
 for index in range(1,5):
  name=f'screens/thumbs/djttthumb{index}.big'
  require(name not in rows, 'native result CAF portrait alias already exists')
  source=unpack_refpack(rows[f'screens/thumbs/herothumb{index}.big'])
  children[name]=refpack_store(result_photo_child(source,index))
 out=big(list((name,replacements.get(name,data)) for name,data in rows.items())+list(children.items()),
         raw[:4],alignment=big_alignment(big_entries(raw)))
 require(dict(archive_entries(out))=={**rows,**replacements,**children},
         'native result recipe changed unrelated movies')
 return out,dict(schema='djtt-native-owned-results-continue-2',movies=proofs,input_archive_sha256=digest(raw),
                 output_archive_sha256=digest(out),original_results_art_retained=True,
                 caf_portraits=dict(edge=RESULT_EDGE,movies={name:digest(data) for name,data in children.items()}))
