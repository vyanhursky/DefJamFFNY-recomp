"""Explicit private native Map geometry recipe; old direct-Map policies frozen."""
from djtt_native_map_transition_v2 import patch_movie as previous,ORIGINAL_CONST,PATCHED_CONST
from djtt_native_map_geometry import patch as patch_geometry
from djtt_story_campaign import digest,json_bytes
POLICY='djtt-native-direct-map-selection-3'
# Output fingerprint is pinned after the original-data geometry qualification.
PATCHED_APT='cbceff8b220854da493b4b43dba4806491ffb42ac134a5cd1ee9fa205ff9abfd'
GEOMETRY_HASH='caf6adf4c83c6458486745c440ae1473b67de5a39cf7abcf08df8c99b453af39'


def patch_movie(raw,const):
    prior,constants=previous(raw,const);patched,proof=patch_geometry(prior,constants)
    if digest(patched)!=PATCHED_APT or digest(constants)!=PATCHED_CONST or digest(json_bytes(proof))!=GEOMETRY_HASH:
        raise ValueError('native Map generation3 recipe fingerprint differs')
    return patched,constants,proof
