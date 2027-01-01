"""Named venue correspondence for the next native Story Map.

This is an offline admission review, not a combat-plan provider. The frozen
filename projection remains readable for old captures. A matching PSP resource
stem alone never admits a native venue, photo, ruleset or geometry.
"""
from pathlib import Path
from io import BytesIO
import struct

from djtt_story_identity import declarations, venue_identities
from djtt_hub import venue_labels
from djtt_story_campaign import digest

POLICY = 'djtt-native-named-map-review-1'
# Source arena -> original named FFNY declaration. FE IDs are checked against
# the user's dump below. Da Office is the deliberate campaign name alias.
STOCK = {
    0: ('V2BG_01A', 14), 1: ('V2BG_02A', 1), 2: ('V2BG_03A', 7),
    3: ('V2BG_04A', 11), 4: ('V2BG_05A', 8), 5: ('V2BG_06A', 18),
    7: ('V2BG_09A', 4), 8: ('V2BG_10A', 21), 9: ('V2BG_11A', 0),
    10: ('V2BG_12A', 13), 11: ('V2BG_13A', 19), 12: ('V2BG_14A', 10),
    13: ('V2BG_15A', 26), 14: ('V2BG_17A', 17), 15: ('V2BG_19A', 6),
    16: ('V2BG_20A', 2), 17: ('V2BG_21A', 12), 18: ('V2BG_22A', 16),
    19: ('V2BG_23A', 9),
}
IMPORTS = {
    6: ('djtt.red_hook', 34, 'V2BG_07R'),
    20: ('djtt.terminal_offload', 35, 'V2BG_21R'),
    21: ('djtt.barge', 36, 'V2BG_22R'),
    22: ('djtt.bunker', 37, 'V2BG_23R'),
    23: ('djtt.dead_end', 38, 'V2BG_24R'),
}
# Different namespaces: these are native Go2Place backend IDs and native Map
# widget IDs, never PSP fight IDs. Values come from original createShopArray.
SHOPS = (
    ('clothing', 1, 29), ('tattoo', 2, 31), ('barber', 3, 28),
    ('jeweller', 4, 30), ('gym', 5, 33),
)


def correspondence(donor, host, mapping, labels, pins):
    """Return candidates without enabling them or changing any source offers."""
    if len(mapping) != 29 or set(STOCK) | set(IMPORTS) != set(range(24)):
        raise ValueError('venue identity domain differs')
    identities = venue_identities(donor, host, mapping)
    result = []
    for source in range(24):
        v = identities[source]
        if source not in labels or not labels[source]:
            raise ValueError('source venue has no authored Map name')
        row = dict(source_id=source, source_name=labels[source], source_scene=v.filename,
                   legacy_filename_fe_id=v.host_frontend_id, runtime_admitted=False)
        if source in STOCK:
            stem, fe = STOCK[source]
            matches = [h for h in host if h['filename'] == stem]
            if len(matches) != 1 or int(matches[0]['feID']) != fe:
                raise ValueError('named native venue declaration differs')
            native = matches[0]
            row.update(native_scene=stem, native_fe_id=fe, native_declaration=native['dispname'],
                       original_widget=fe in pins, photo=f'screens/portrait/vp{fe+1}.big',
                       filename_candidate_differs=v.host_frontend_id != fe,
                       review='named-stock-candidate')
            if source == 0:
                row['review'] = 'scrapyard-time-of-day-variant-review'
            elif source == 9:
                row['review'] = 'native-story-pin0-shop-district-conflict'
            elif source == 13:
                row['review'] = 'da-office-crows-office-explicit-name-alias'
        else:
            key, fe, stem = IMPORTS[source]
            row.update(native_fe_id=fe, native_scene=stem, venue_key=key,
                       original_widget=False, review='import-campaign-admission-and-map-composition-pending')
        result.append(row)
    return result


def census(assets, elf, host):
    from elftools.elf.elffile import ELFFile
    from hd_assets import archive_entries, unpack_refpack
    from djtt_native_map_geometry import scene
    fields = ('filename', 'dispname', 'ID', 'feID')
    paths = [assets / 'venue.xml', assets / 'maestro/venue_id.xml', elf,
             host / 'venue.xml', host / 'screens/screens.viv']
    raw = [p.read_bytes() for p in paths]
    donor = declarations(raw[0], 'venuelist', 'venue', fields)
    native = declarations(raw[3], 'venuelist', 'venue', fields)
    program = next(s for s in ELFFile(BytesIO(raw[2])).iter_segments() if s['p_type'] == 'PT_LOAD')
    mapping = struct.unpack_from('<29i', program.data(), 0x2cc9d4)
    outer = dict(archive_entries(raw[4]))
    parts = dict(archive_entries(unpack_refpack(outer['screens/battle/chsVenue.big'])))
    _, _, pins = scene(parts['chsVenue.apt'], parts['chsVenue.const'])
    rows = correspondence(donor, native, mapping, venue_labels(assets), pins)
    for row in rows:
        if 'photo' in row:
            photo = outer.get(row['photo'])
            row['photo_archive_present'] = photo is not None
            row['photo_sha256'] = digest(photo) if photo is not None else None
    return dict(schema=POLICY, inputs=[dict(path=str(p), sha256=digest(b)) for p,b in zip(paths,raw)],
                venues=rows, shops=[dict(key=k, native_place_id=b, native_pin=p,
                    original_widget=p in pins, position=pins[p]['matrix'][4:]) for k,b,p in SHOPS],
                filename_mismatches=[r['source_id'] for r in rows if r.get('filename_candidate_differs')],
                source_offers_changed=False, game_launches=0,
                scope='Offline named correspondence and original widget/photo availability. No new arena, rules, shop transaction or campaign runtime admission is qualified.')


if __name__ == '__main__':
    import argparse
    from djtt_animation import private_output
    from djtt_story_campaign import write_once, json_bytes
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('assets','elf','host','out'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();out=private_output(a.out);out.parent.mkdir(parents=True,exist_ok=True)
    report=census(a.assets,a.elf,a.host);write_once(out,json_bytes(report))
    print('Named stock candidates:',len(STOCK),'imports:',len(IMPORTS),
          'filename mismatches:',report['filename_mismatches'],'native shops:',len(report['shops']))
