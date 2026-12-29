from dataclasses import replace
from pathlib import Path
import json
import struct
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from djtt_story_checkpoint import Checkpoint, encode, decode, save, complete_loss


def fixture():
    state = bytearray(4096)
    struct.pack_into("<i", state, 0, 3)
    return Checkpoint(
        3,
        "awaiting_result",
        bytes(state),
        bytes(8192),
        bytes(4096),
        bytes(4096),
        (1, 6, 3, 4),
        2,
        0,
        1,
        {"input": "a" * 64},
    )


def test_roundtrip_keeps_complete_pages_rng_and_source_identity():
    value = fixture()
    assert decode(encode(value), value.sources) == value
    complete = replace(value, phase="complete", receipts=("b" * 64,))
    assert decode(encode(complete), value.sources) == complete
    with pytest.raises(ValueError, match="unconsumed"):
        complete_loss(complete, b"", None)


def test_corruption_truncation_and_changed_sources_refused():
    value = fixture()
    raw = encode(value)
    for data in (raw[:-10], raw.replace(b"awaiting_result", b"complete"), b"x" * 65537):
        with pytest.raises(ValueError):
            decode(data, value.sources)
    with pytest.raises(ValueError, match="versions"):
        decode(raw, {"input": "c" * 64})


@pytest.mark.parametrize(
    "changes",
    [
        dict(sequence=-1),
        dict(sequence=2),
        dict(phase="fighting"),
        dict(state=b""),
        dict(rng_words=(1, 2, 3)),
        dict(rng_front=2.5),
        dict(rng_rear=2),
        dict(rng_draws=-1),
        dict(receipts=("b" * 64,)),
        dict(phase="complete"),
        dict(sources={}),
    ],
)
def test_invalid_checkpoint_boundaries_refused(changes):
    with pytest.raises(ValueError):
        encode(replace(fixture(), **changes))


def test_live_guest_resource_pointers_cannot_be_serialized():
    value = fixture()
    for at in (0x204, 0x208, 0x20C):
        state = bytearray(value.state)
        struct.pack_into("<I", state, at, 0x12345678)
        with pytest.raises(ValueError, match="pointers"):
            encode(replace(value, state=bytes(state)))


def test_save_creates_exclusively_and_leaves_no_partial_temp(tmp_path):
    value = fixture()
    path = tmp_path / "checkpoint.json"
    save(path, value)
    assert decode(path.read_bytes(), value.sources) == value
    before = path.read_bytes()
    with pytest.raises(FileExistsError):
        save(path, replace(value, rng_draws=2))
    assert path.read_bytes() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["checkpoint.json"]


def test_full_campaign_provenance_has_an_explicit_bounded_extension():
    from djtt_campaign_full_policy import SOURCE, POLICY_HASH

    extra = {f"proof-{i}": "a" * 64 for i in range(500)}
    generic = replace(fixture(), sources={**fixture().sources, **extra})
    assert len(encode(generic)) > 65536
    with pytest.raises(ValueError, match="size bound"):
        decode(encode(generic), generic.sources)
    full = replace(generic, sources={**generic.sources, SOURCE: POLICY_HASH})
    assert 65536 < len(encode(full)) < 131072
    assert decode(encode(full), full.sources) == full
    wrong = replace(full, sources={**full.sources, SOURCE: "b" * 64})
    with pytest.raises(ValueError, match="size bound"):
        decode(encode(wrong), wrong.sources)
    huge = replace(
        full, sources={**full.sources, **{f"extra-{i}": "c" * 64 for i in range(1000)}}
    )
    with pytest.raises(ValueError, match="size bound"):
        decode(encode(huge), huge.sources)
