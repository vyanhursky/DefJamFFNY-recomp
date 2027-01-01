"""Source selection has its own original callback; Map information stays read-only.

The native Story Map also reserves Chopshop's position for its stock Shop
District. DJTT shops are not integrated yet: omit that unselectable borrowed
stock destination so the actual offered Chopshop remains reachable.
"""
import struct
from djtt_story_campaign import digest
from djtt_native_map_transition import patch_movie as legacy_movie,ORIGINAL_APT

POLICY='djtt-native-direct-map-selection-2'
PATCHED_APT='0f5bae13fa9869ad5aea13f107b7f26962ed638068bd931b02469bd39f462cac'
PATCHED_CONST='bb84646954a1f7f6e72e944e6634b89751c4ad510a5f1407796fe9ce3735b36a'
ORIGINAL_CONST='10e80301de78adedcc898ca871ea3503a5741feb7131e3a3c757e0e6fd7da580'
CALLER=0xe0aa
SHOP_START=0xe374
SHOP_END=0xe3e5
CONST_RECORD=1520
CALL='Crib.ResetMatchList('


def patch_movie(raw,const):
    if digest(const)!=ORIGINAL_CONST:raise ValueError('unqualified original native Map constants')
    if raw[CALLER:CALLER+2]!=bytes.fromhex('a2b3')or raw[SHOP_START:SHOP_START+8]!=bytes.fromhex('a235ae8747a2d347')or struct.unpack_from('<II',const,CONST_RECORD)!=(1,5824):raise ValueError('native Map confirmed-selection/shop boundary differs')
    changed=bytearray(legacy_movie(raw));changed[CALLER+1]=186
    # Local186's only original reference loads the now-skipped tournament
    # movie. Rebind that dead constant, leaving local179's two information
    # queries unchanged. Keep every original constant/string offset intact.
    constants=bytearray(const);struct.pack_into('<I',constants,CONST_RECORD+4,len(constants));constants+=CALL.encode('ascii')+b'\0'
    # The scope and shop-array helper are balanced by E374. nVenueCount and
    # aTotalData retain their original zero/empty initial values. Skip only
    # stock Shop District rendering/insertion, its forced pin0 hide, and the
    # nVenueCount=1 assignment. Preserve original Crib-scoped enumeration.
    changed[SHOP_START]=0x99;struct.pack_into('<i',changed,SHOP_START+4,SHOP_END-(SHOP_START+8))
    result,table=bytes(changed),bytes(constants)
    if digest(result)!=PATCHED_APT or digest(table)!=PATCHED_CONST:raise ValueError('native Map generation2 recipe fingerprint differs')
    return result,table
