"""Exercise Crib saves with synthetic profiles and interrupted writes."""

import struct, json, sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from test_djtt_native_save_journal import store, publish
from djtt_native_save_journal import NativeSaveJournal
from djtt_native_cap_photo import _save
from djtt_story_campaign import digest, json_bytes
from djtt_owned_crib_save import CribSaves, packet, dispatch_receipt


@pytest.fixture
def staged(store):
    data, j, who, before, target = store
    first = publish(j, who, before)
    s = CribSaves(j)
    p = dict(bank=j.bank, menu=1, nonce="a" * 64, profile=0, ordinal=1, token=digest(b"displayed fixture"))
    runtime = j.root / "runtime" / ("d" * 64)
    runtime.mkdir(parents=True)
    dispatch = runtime / "crib-save-1-1-dispatched.json"
    cache = bytearray(before[0x80:])
    cache[8] = 1
    cache[0xFC] = 7
    struct.pack_into("<I", cache, 0x20, 45)
    cache = bytes(cache)
    op = s.stage(
        b"following fixture",
        who,
        slot="character-one",
        parent=first["commit"],
        request=p,
        cache=cache,
        evidence=dict(fixture=True),
        dispatch=dispatch,
    )
    after = bytearray(before)
    after[0x80:] = cache
    after[0x80:0x8C] = bytes(12)
    after = _save.resign(after, _save.PORT_KEY)
    return data, j, s, who, before, target, cache, after, p, op, dispatch, first


def test_only_original_signed_after_file_publishes_and_repeats_once(staged):
    data, j, s, who, before, target, cache, after, p, op, dispatch, first = staged
    with pytest.raises(ValueError):
        s.finish(op)
    target.write_bytes(after)
    r = s.finish(op)
    assert (
        r["publication"]["revision"] == 2
        and r["publication"]["parent"] == first["commit"]
        and not r["dispatch_observed"]
    )
    assert (
        s.finish(op) == r
        and s.recover() == []
        and j.load(0)["source"]["checkpoint"] == b"following fixture"
    )


def test_before_native_save_crash_preserves_old_parent_and_file(staged):
    data, j, s, who, before, target, cache, after, p, op, dispatch, first = staged
    rows = CribSaves(NativeSaveJournal(data, j.bank)).recover()
    assert (
        rows[0]["status"] == "abandoned-before-native-save"
        and target.read_bytes() == before
        and j.load(0)["registry"]["commit"] == first["commit"]
    )


def test_after_native_write_recovers_pair_without_touching_native(staged):
    data, j, s, who, before, target, cache, after, p, op, dispatch, first = staged
    target.write_bytes(after)
    rows = CribSaves(NativeSaveJournal(data, j.bank)).recover()
    assert rows[0]["publication"]["revision"] == 2 and target.read_bytes() == after and s.recover() == []


@pytest.mark.parametrize("point", ("after-intent", "after-source-commit", "after-registry"))
def test_interrupted_source_publication_recovers_same_next_revision(staged, point):
    data, j, s, who, before, target, cache, after, p, op, dispatch, first = staged
    target.write_bytes(after)

    def crash(where):
        if where == point:
            raise RuntimeError("worker exit")

    j.fault = crash
    with pytest.raises(RuntimeError):
        s.finish(op)
    fresh = CribSaves(NativeSaveJournal(data, j.bank))
    assert (
        fresh.recover()[0]["publication"]["revision"] == 2
        and fresh.journal.load(0)["source"]["record"]["revision"] == 2
        and fresh.recover() == []
    )


@pytest.mark.parametrize(
    "fault", ("signature", "style", "name", "wallet", "stale-parent", "blob", "witness")
)
def test_unrelated_after_bytes_source_or_witness_never_publish(staged, fault):
    data, j, s, who, before, target, cache, after, p, op, dispatch, first = staged
    v = bytearray(after)
    if fault == "signature":
        v[-1] ^= 1
    if fault == "style":
        v[0x80 + 0x140] ^= 1
    if fault == "name":
        v[0x8C] = ord("X")
    if fault == "wallet":
        struct.pack_into("<I", v, 0xA0, 999)
    if fault in ("style", "name", "wallet"):
        v = _save.resign(v, _save.PORT_KEY)
    if fault == "stale-parent":
        publish(j, who, before, parent=first["commit"], payload=b"unrelated source")
    if fault == "blob":
        (s.root / "blobs" / digest(cache)).write_bytes(b"bad")
    if fault == "witness":
        dispatch.write_bytes(json_bytes({**dispatch_receipt(p, cache, op), "request": "0" * 64}))
    target.write_bytes(v)
    with pytest.raises(ValueError):
        s.finish(op)
    assert target.read_bytes() == v and j.load(0, check_native=False)["source"]["record"]["revision"] == (
        2 if fault == "stale-parent" else 1
    )


@pytest.mark.parametrize("witness", (False, True))
def test_byte_identical_save_requires_real_dispatch_witness(store, witness):
    data, j, who, before, target = store
    first = publish(j, who, before)
    s = CribSaves(j)
    p = dict(bank=j.bank, menu=1, nonce="a" * 64, profile=0, ordinal=1, token=digest(b"display"))
    dispatch = j.root / "runtime" / ("d" * 64) / "crib-save-1-1-dispatched.json"
    dispatch.parent.mkdir(parents=True)
    cache = bytearray(before[0x80:])
    cache[8] = 1
    cache = bytes(cache)
    op = s.stage(
        b"phone-only fixture",
        who,
        slot="character-one",
        parent=first["commit"],
        request=p,
        cache=cache,
        evidence={},
        dispatch=dispatch,
    )
    if witness:
        dispatch.write_bytes(json_bytes(dispatch_receipt(p, cache, op)))
    else:
        with pytest.raises(ValueError):
            s.finish(op)
    result = s.recover()[0]
    assert (
        result["status"] == ("published" if witness else "abandoned-before-native-save")
        and target.read_bytes() == before
    )
    assert j.load(0)["source"]["record"]["revision"] == (2 if witness else 1)


@pytest.mark.parametrize(
    "key,value",
    (
        ("menu", True),
        ("profile", 4),
        ("profile", False),
        ("ordinal", 0),
        ("ordinal", 4097),
        ("nonce", "A" * 64),
        ("token", "?"),
    ),
)
def test_final_save_wire_refuses_cross_scope_or_noncanonical_fields(key, value):
    p = dict(bank="b" * 16, menu=1, nonce="a" * 64, profile=0, ordinal=1, token="c" * 64)
    p[key] = value
    with pytest.raises(ValueError):
        packet(p)


@pytest.mark.parametrize("identical", (False, True))
def test_v2_completed_save_moves_bank_and_recovers_exactly_once(store, tmp_path, identical):
    from djtt_owned_crib_save import completion_receipt, DURABLE_SCHEMA

    data, j, who, before, target = store
    first = publish(j, who, before)
    cache = bytearray(before[0x80:])
    cache[8] = 1
    if not identical:
        cache[0xFC] = 7
    cache = bytes(cache)
    p = dict(bank=j.bank, menu=1, nonce="a" * 64, profile=0, ordinal=1, token=digest(b"display"))
    s = CribSaves(j)
    op = s.stage(
        b"v2 following",
        who,
        slot="character-one",
        parent=first["commit"],
        request=p,
        cache=cache,
        evidence={},
    )
    for suffix, row in (
        ("dispatched", dispatch_receipt(p, cache, op)),
        ("native-complete", completion_receipt(p, cache, op)),
    ):
        (s.root / "witnesses" / f"{op}-{suffix}.json").write_bytes(json_bytes(row))
    if not identical:
        target.write_bytes(_save.resign(before[:0x80] + cache, _save.PORT_KEY))
    moved = data.rename(tmp_path / "moved data")
    reopened = CribSaves(NativeSaveJournal(moved, j.bank))
    (receipt,) = reopened.recover()
    assert receipt["schema"] == DURABLE_SCHEMA and receipt["byte_identical_native"] == identical
    assert receipt["publication"]["revision"] == 2 and reopened.recover() == []
    assert reopened.journal.load(0)["source"]["checkpoint"] == b"v2 following"


@pytest.mark.parametrize("case", ("no-dispatch", "dispatch-only", "bad-completion", "duplicate-field"))
def test_v2_byte_identical_needs_completed_queue_and_preserves_old_pair(store, case):
    from djtt_owned_crib_save import completion_receipt

    data, j, who, before, target = store
    first = publish(j, who, before)
    s = CribSaves(j)
    p = dict(bank=j.bank, menu=1, nonce="a" * 64, profile=0, ordinal=1, token=digest(b"display"))
    cache = bytearray(before[0x80:])
    cache[8] = 1
    cache = bytes(cache)
    op = s.stage(
        b"v2 source only",
        who,
        slot="character-one",
        parent=first["commit"],
        request=p,
        cache=cache,
        evidence={},
    )
    if case != "no-dispatch":
        (s.root / "witnesses" / f"{op}-dispatched.json").write_bytes(
            json_bytes(dispatch_receipt(p, cache, op))
        )
    if case in ("bad-completion", "duplicate-field"):
        proof = completion_receipt(p, cache, op)
        raw = (
            json_bytes(dict(proof, native_queue_idle=False))
            if case == "bad-completion"
            else json_bytes(proof).replace(
                b'"native_queue_idle":', b'"native_queue_idle": false, "native_queue_idle":'
            )
        )
        (s.root / "witnesses" / f"{op}-native-complete.json").write_bytes(raw)
    if case == "no-dispatch":
        assert s.recover()[0]["status"] == "abandoned-before-native-save"
        assert s.recover() == []
    else:
        for _ in range(2):
            with pytest.raises(ValueError):
                s.recover()
    assert target.read_bytes() == before and j.load(0)["source"]["commit"] == first["commit"]


@pytest.mark.parametrize("damage", (b"", b"{}"))
def test_crib_recovery_reports_corrupt_terminal_receipt(staged, damage):
    _, journal, saves, who, before, _, _, _, _, operation, _, first = staged
    (saves.root / "receipts" / f"{operation}.json").write_bytes(damage)
    with pytest.raises(ValueError, match="receipt"):
        saves.recover()
    assert journal.load(who["native_profile_index"])["registry"]["commit"] == first["commit"]
    assert journal.native_path(who).read_bytes() == before


def test_current_runtime_requires_bound_witness_for_pending_legacy_save(staged):
    _, journal, _, who, before, _, _, _, _, _, _, first = staged
    with pytest.raises(ValueError, match="pending legacy Crib save"):
        CribSaves(journal, require_bound_io=True).recover()
    assert journal.load(who["native_profile_index"])["registry"]["commit"] == first["commit"]
    assert journal.native_path(who).read_bytes() == before


def test_current_runtime_accepts_completed_legacy_receipt_after_data_root_move(staged, tmp_path):
    data, journal, saves, who, _, target, _, after, _, operation, _, _ = staged
    target.write_bytes(after)
    completed = saves.finish(operation)
    moved = data.rename(tmp_path / "moved")
    current = CribSaves(NativeSaveJournal(moved, journal.bank), require_bound_io=True)
    assert current.recover() == []
    assert current.finish(operation) == completed
