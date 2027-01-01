"""Keep the installed ring-out result reader limited to matched mode-5 evidence."""

from pathlib import Path
import struct
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from djtt_story_native_summary import _read_summary

RING_OUT = 2049


def result_capture(*, mode=5, code=RING_OUT, clock=(4, 11), winner=1):
    result = bytearray(20416)
    minutes, seconds = clock
    struct.pack_into(
        "<16I",
        result,
        0,
        0x31524A44,
        1,
        64,
        0x3B8F00,
        0x3E0,
        0x3B92E0,
        0x12E8,
        4,
        code,
        1 << winner,
        1 << (1 - winner),
        12832,
        0,
        mode,
        minutes,
        seconds,
    )
    for offset, value in ((0x184, mode), (0x130, minutes), (0x134, seconds)):
        struct.pack_into("<I", result, 64 + offset, value)
    for slot in range(4):
        actor = 64 + 0x3E0 + slot * 0x12E8
        struct.pack_into("<I", result, actor + 0x28, slot if slot < 2 else 0xFFFFFFFF)
        if slot < 2:
            struct.pack_into("<2f", result, actor + 0x350, 176, 176)
            struct.pack_into("<i", result, actor + 0x480, 400 + slot)
    return bytes(result)


def summary_capture(*, mode=5, code=RING_OUT, clock=(4, 11), winner=1):
    summary = bytearray(2640)
    struct.pack_into(
        "<16I",
        summary,
        0,
        0x31534A44,
        1,
        64,
        0x3BE160,
        0x130,
        4,
        0x340D58,
        0x550,
        mode,
        *clock,
        1,
        code,
        0x21 if winner == 0 else 0x12,
        3,
        0
    )
    for slot in range(2):
        struct.pack_into("<i", summary, 64 + 4 * 0x130 + 0xB0 + slot * 0xC8, 400 + slot)
    return bytes(summary)


def test_installed_mode_5_ring_out_matches_native_result():
    report = _read_summary(
        summary_capture(),
        result_capture(),
        allow_result9=False,
        match_type=5,
        allow_ringout=True,
    )
    assert [
        (row["slot"], row["score_at_summary"], row["score_stable"])
        for row in report["fighters"]
    ] == [
        (0, 400, True),
        (1, 401, True),
    ]


def test_ring_out_requires_explicit_admission():
    with pytest.raises(ValueError, match="unsupported native summary layout or result"):
        _read_summary(
            summary_capture(), result_capture(), allow_result9=True, match_type=5
        )


@pytest.mark.parametrize("mode", (4, 6, 9, 19, 21))
def test_ring_out_is_refused_in_other_native_modes(mode):
    with pytest.raises(ValueError, match="unsupported native summary layout or result"):
        _read_summary(
            summary_capture(mode=mode),
            result_capture(mode=mode),
            allow_result9=True,
            match_type=mode,
            allow_ringout=True,
        )


@pytest.mark.parametrize(
    "change", ({"mode": 6}, {"code": 33}, {"clock": (4, 10)}, {"winner": 0})
)
def test_ring_out_still_requires_matching_native_evidence(change):
    with pytest.raises(
        ValueError, match="native summary does not match decisive result"
    ):
        _read_summary(
            summary_capture(),
            result_capture(**change),
            allow_result9=True,
            match_type=5,
            allow_ringout=True,
        )


def test_regular_ko_still_passes_without_ring_out_admission():
    report = _read_summary(
        summary_capture(code=33),
        result_capture(code=33),
        allow_result9=False,
        match_type=5,
    )
    assert len(report["fighters"]) == 2


def test_native_direct_finish_requires_current_dragon_evidence(tmp_path):
    """Run the native eligibility check against an isolated synthetic match."""
    import os
    import shutil
    import subprocess

    compiler = shutil.which("cl" if os.name == "nt" else "cc")
    if not compiler:
        pytest.skip("C compiler unavailable")

    path = Path(__file__).resolve().parents[2] / "src/hooks/djtt_native_hub.c"
    source = path.read_text(encoding="utf-8")
    start = source.index("int djtt_native_hub_owned_match(")
    check = source[start : source.index("\n}", start) + 2]
    data = path.with_name("djtt_native_hub_data.c").read_text(encoding="utf-8")
    cleanup = data[
        data.index("static int staged_epoch(") : data.index(
            "int djtt_native_automatic_cache_retained("
        )
    ]
    header = path.with_name("djtt_native_hub.h").read_text(encoding="utf-8")
    layout = header[
        header.index("typedef struct DjttNativeCleanup") : header.index(
            "} DjttNativeCleanup;"
        )
        + len("} DjttNativeCleanup;")
    ]
    harness = r"""
#include <stdint.h>
#include <string.h>
#include <assert.h>
typedef struct { unsigned match, profile, users; char token[65], plan[65]; } DjttNativeOwnedMatch;
typedef struct { unsigned venue; } DjttCampaignPlan;
typedef int DjttNativeSessionContext;
static struct { unsigned version,profile; char token[65]; } hub = {4,0,"hub"};
static char active_plan_hash[65] = "current";
static unsigned direct_finish_serial,active_serial=1,selected_users=1,complete=1,bound=1,combat=1,venue=8;
static unsigned phase=2,mode=5,count=1,history=0x08010012u;
#define MEM32(a) ((a)==0x3b8f30 ? phase : (a)==0x3b9084 ? mode : (a)==0x3be624 ? count : (a)==0x3be13c ? history : 0)
#define djtt_native_session_owned() 1
#define ready() 1
#define djtt_native_session_combat() combat
#define djtt_native_hub_input_is_bound(serial) bound
#define djtt_story_campaign_complete(serial) complete
#define djtt_campaign_v2_peek(serial,p,h) ((p)->venue=venue,strcpy(h,"current"),1)
#define djtt_campaign_owned_plan(p) 1
#define djtt_native_session_context(i,u,s) (*(s)=1)
@CHECK@
@CLEANUP@
int main(void) {
    DjttNativeCleanup v={0};
    v.active=v.typed=2; v.returned=1; v.phase=2; v.mode=1;
    v.departing=v.destructor=10; v.current=11; v.frontend=99; v.custom=1;
    v.entry=0x1e840; v.caller=0xc1db1;
    assert(!djtt_native_cleanup_preserves_staged_battle(&v));
    v.phase=1; assert(!djtt_native_cleanup_preserves_staged_battle(&v)); v.phase=2;
    v.direct_finish=2; assert(!djtt_native_cleanup_preserves_staged_battle(&v));
    v.direct_finish=1; assert(djtt_native_cleanup_preserves_staged_battle(&v));
    v.destructor=11; assert(!djtt_native_cleanup_preserves_staged_battle(&v));
    v.destructor=10; v.preserved=1; assert(!djtt_native_cleanup_preserves_staged_battle(&v));
    v.preserved=0; v.entry=0x156a0; v.caller=0xc1daa;
    assert(djtt_native_profile_cache_retained(&v,1));
    assert(!djtt_native_profile_cache_retained(&v,0));
    v.direct_finish=0; assert(!djtt_native_profile_cache_retained(&v,1));
    v.phase=3; assert(djtt_native_profile_cache_retained(&v,1));
    DjttNativeOwnedMatch out;
    assert(djtt_native_hub_owned_match(&out) && out.match==1);
    assert(direct_finish_serial==1);
    history=0x08010021u; assert(djtt_native_hub_owned_match(&out));
    history=0x08010011u; assert(!djtt_native_hub_owned_match(&out));
    history=0x00210012u; assert(!djtt_native_hub_owned_match(&out));
    history=0x08010012u;
    complete=0; assert(!djtt_native_hub_owned_match(&out)); complete=1;
    bound=0; assert(!djtt_native_hub_owned_match(&out)); bound=1;
    combat=0; assert(!djtt_native_hub_owned_match(&out)); combat=1;
    count=2; assert(!djtt_native_hub_owned_match(&out)); count=1;
    mode=4; assert(!djtt_native_hub_owned_match(&out)); mode=5;
    venue=38; assert(!djtt_native_hub_owned_match(&out));
    phase=3; history=0x00210012u; assert(djtt_native_hub_owned_match(&out));
    return 0;
}
"""
    driver = tmp_path / "direct.c"
    driver.write_text(
        harness.replace("@CHECK@", check).replace("@CLEANUP@", layout + "\n" + cleanup),
        encoding="ascii",
    )
    exe = tmp_path / ("direct.exe" if os.name == "nt" else "direct")
    options = (
        ["/nologo", "/D_CRT_SECURE_NO_WARNINGS", "/Fe:" + str(exe)]
        if os.name == "nt"
        else ["-std=c11", "-o", str(exe)]
    )
    subprocess.run([compiler, *options, str(driver)], cwd=tmp_path, check=True)
    subprocess.run([str(exe)], cwd=tmp_path, check=True)
