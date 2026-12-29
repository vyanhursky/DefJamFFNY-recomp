"""Initial native Save publishes the actual creator once, never earned credit."""

import json, struct, sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from test_djtt_native_save_journal import store, publish
from djtt_native_cap_photo import _save
from djtt_owned_initial import (
    InitialSnapshots,
    packet,
    authorization,
    committed,
    dispatch_receipt,
    completion_receipt,
)
from djtt_native_save_journal import NativeSaveJournal
from djtt_story_campaign import digest, json_bytes


def request(bank):
    return dict(
        bank=bank, menu=1, nonce="a" * 64, profile=0, token=digest(b"completed actual tutorial fixture Hub")
    )


@pytest.mark.parametrize("boundary", ("staged", "dispatched", "completed"))
def test_bound_initial_save_requires_native_completion_even_for_matching_bytes(store, boundary):
    data, journal, who, raw, target = store
    initial = InitialSnapshots(journal, require_bound_io=True)
    p = request(journal.bank)
    cache = bytearray(raw[0x80:])
    cache[8] = 1
    cache = bytes(cache)
    operation = initial.stage(
        b"completed actual tutorial fixture Hub",
        who,
        slot="character-one",
        request=p,
        cache=cache,
        evidence={},
    )
    witnesses = initial.root / "witnesses"
    if boundary in ("dispatched", "completed"):
        (witnesses / (operation + "-dispatched.json")).write_bytes(
            json_bytes(dispatch_receipt(p, cache, operation))
        )
    if boundary == "completed":
        (witnesses / (operation + "-native-complete.json")).write_bytes(
            json_bytes(completion_receipt(p, cache, operation))
        )
    else:
        with pytest.raises(ValueError, match="completion"):
            initial.finish(operation)
    recovered = InitialSnapshots(NativeSaveJournal(data, journal.bank), require_bound_io=True)
    if boundary == "dispatched":
        with pytest.raises(ValueError, match="completion"):
            recovered.recover()
    elif boundary == "staged":
        assert recovered.recover()[0]["status"] == "abandoned-before-native-save"
        assert recovered.recover() == []
    else:
        assert recovered.recover()[0]["publication"]["revision"] == 1
        assert recovered.recover() == []
    assert (journal.load(0) is not None) == (boundary == "completed")
    assert target.read_bytes() == raw


@pytest.fixture
def initial(store):
    data, j, who, raw, target = store
    s = InitialSnapshots(j)
    p = request(j.bank)
    cache = bytearray(raw[0x80:])
    cache[8] = 1
    cache[0x140] = 2
    cache[0x143] = cache[0x4D93] = 109
    struct.pack_into("<I", cache, 0xFC, 5)
    cache = bytes(cache)

    def stage():
        return s.stage(
            b"completed actual tutorial fixture Hub",
            who,
            slot="character-one",
            request=p,
            cache=cache,
            evidence=dict(fixture_not_game_evidence=True, tutorial_completed=True),
        )

    op = stage()
    after = bytearray(raw)
    after[0x80:] = cache
    after[0x80:0x8C] = bytes(12)
    after[0x80 + 0x18A] = 13
    after = _save.resign(after, _save.PORT_KEY)
    return data, j, s, op, who, target, raw, cache, after, p, stage


def test_new_initial_pair_requires_the_original_post_style_signed_file(initial):
    data, j, s, op, who, target, raw, cache, after, p, stage = initial
    assert j.load(0) is None
    with pytest.raises(ValueError, match="post-creator"):
        s.finish(op)
    target.write_bytes(after)
    receipt = s.finish(op)
    assert (
        receipt["status"] == "published"
        and receipt["publication"]["revision"] == 1
        and receipt["publication"]["parent"] is None
    )
    assert (
        j.load(0)["source"]["checkpoint"] == b"completed actual tutorial fixture Hub"
        and s.finish(op) == receipt
        and s.recover() == []
    )
    assert b"DJIA1\n" in authorization(p, cache, op) and b"DJIC1\n" in committed(p, cache, op, receipt)


def test_before_native_save_preserves_orphan_and_never_registers_premature_style(initial):
    data, j, s, op, who, target, raw, cache, after, p, stage = initial
    rows = InitialSnapshots(NativeSaveJournal(data, j.bank)).recover()
    assert (
        len(rows) == 1
        and rows[0]["status"] == "abandoned-before-native-save"
        and rows[0]["orphan_native_file_preserved"]
    )
    assert j.load(0) is None and target.read_bytes() == raw and s.recover() == []


def test_after_original_save_recovers_without_rewriting_native_bytes(initial):
    data, j, s, op, who, target, raw, cache, after, p, stage = initial
    assert stage() == op
    target.write_bytes(after)
    rows = InitialSnapshots(NativeSaveJournal(data, j.bank)).recover()
    assert (
        len(rows) == 1
        and rows[0]["status"] == "published"
        and j.load(0)["source"]["record"]["revision"] == 1
        and target.read_bytes() == after
    )
    assert s.recover() == []


def test_abandoned_initial_must_match_the_durable_outcome(initial):
    data, journal, saves, operation, who, target, _, _, after, _, _ = initial
    assert saves.recover()[0]["status"] == "abandoned-before-native-save"
    target.write_bytes(after)
    with pytest.raises(ValueError, match="conflicts with the signed character"):
        saves.recover()
    assert journal.load(0) is None and target.read_bytes() == after
    publish(journal, who, after, payload=b"an independent valid initial save")
    assert saves.recover() == []


@pytest.mark.parametrize("earlier_hash_first", (False, True))
def test_later_initial_completion_recovers_before_abandonment_outcome(initial, earlier_hash_first):
    data, journal, saves, earlier, who, target, _, cache, after, p, _ = initial
    assert saves.recover()[0]["status"] == "abandoned-before-native-save"
    request = {**p, "menu": 2}
    earlier_intent = json.loads((saves.root / "intents" / (earlier + ".json")).read_bytes())
    for counter in range(256):
        evidence = {"retry": counter}
        candidate = {**earlier_intent, "request": request, "evidence": digest(json_bytes(evidence))}
        expected = digest(json_bytes(candidate))
        if (earlier < expected) == earlier_hash_first:
            break
    else:
        pytest.fail("could not construct both intent filename orders")
    retry = saves.stage(
        b"completed actual tutorial fixture Hub",
        who,
        slot="character-one",
        request=request,
        cache=cache,
        evidence=evidence,
    )
    assert retry == expected
    target.write_bytes(after)
    recovered = InitialSnapshots(NativeSaveJournal(data, journal.bank))
    assert recovered.recover()[0]["publication"]["revision"] == 1
    assert recovered.recover() == [] and journal.load(0)["registry"]["native_snapshot"] == digest(after)


@pytest.mark.parametrize("point", ("after-intent", "after-source-commit", "after-registry"))
def test_interrupted_initial_source_publication_recovers_one_revision(initial, point):
    data, j, s, op, who, target, raw, cache, after, p, stage = initial
    target.write_bytes(after)

    def crash(where):
        if where == point:
            raise RuntimeError("simulated worker exit")

    j.fault = crash
    with pytest.raises(RuntimeError):
        s.finish(op)
    recovered = InitialSnapshots(NativeSaveJournal(data, j.bank))
    assert (
        recovered.recover()[0]["status"] == "published"
        and recovered.journal.load(0)["source"]["record"]["revision"] == 1
        and recovered.recover() == []
    )


@pytest.mark.parametrize("fault", ("style", "wallet", "name", "signature", "stale-parent", "blob"))
def test_changed_native_or_source_cannot_replace_initial_character(initial, fault):
    data, j, s, op, who, target, raw, cache, after, p, stage = initial
    v = bytearray(after)
    if fault == "style":
        v[0x80 + 0x140] ^= 1
    if fault == "wallet":
        struct.pack_into("<I", v, 0xA0, 50)
    if fault == "name":
        v[0x8C] = ord("X")
    if fault in ("style", "wallet", "name"):
        v = _save.resign(v, _save.PORT_KEY)
    if fault == "signature":
        v[-1] ^= 1
    if fault == "stale-parent":
        publish(j, who, raw, payload=b"some other registered source")
    if fault == "blob":
        (s.root / "blobs" / digest(cache)).write_bytes(b"corrupt")
    target.write_bytes(v)
    with pytest.raises(ValueError):
        s.finish(op)
    assert target.read_bytes() == v and (
        j.load(0, check_native=False) is None
        if fault != "stale-parent"
        else j.load(0, check_native=False)["source"]["record"]["revision"] == 1
    )


@pytest.mark.parametrize(
    "key,bad", (("menu", True), ("profile", True), ("profile", 4), ("nonce", "A" * 64), ("token", "x" * 64))
)
def test_initial_request_is_a_separate_strict_domain(key, bad):
    p = request("b" * 16)
    p[key] = bad
    with pytest.raises(ValueError):
        packet(p)


def test_initial_recovery_refuses_empty_terminal_receipt(initial):
    _, journal, snapshots, operation, who, target, before, *_ = initial
    (snapshots.root / "receipts" / f"{operation}.json").write_bytes(b"")
    with pytest.raises(ValueError, match="receipt"):
        snapshots.recover()
    assert journal.load(who["native_profile_index"]) is None
    assert target.read_bytes() == before
