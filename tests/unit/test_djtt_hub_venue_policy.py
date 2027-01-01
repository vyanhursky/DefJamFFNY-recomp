"""Policy changes must preserve old hubs, source RNG, wallets and replay."""

from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace
import struct
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import djtt_hub as hub
from djtt_hub_venue_policy import source_exclusions, SOURCE_MARKER, POLICY_HASH
from djtt_story_campaign import digest
from djtt_story_rewards import write
from test_djtt_story_checkpoint import fixture
from djtt_phone import FLAGS, QUEUE


def setup_source(tmp_path, monkeypatch, *, mandatory=False):
    assets = tmp_path / "assets"
    m = assets / "maestro/arisedata"
    m.mkdir(parents=True)
    for n in ("msg0.bin", "evt0.bin"):
        (m / n).write_bytes(b"synthetic source table")
    parent = replace(fixture(), phase="complete", receipts=("b" * 64,))
    profile = bytearray(parent.profile)
    profile[QUEUE : QUEUE + 342] = b"\xff" * 342
    write(profile, QUEUE, 0, "h")
    profile[FLAGS] = 1
    parent = replace(parent, profile=bytes(profile))
    policy = dict(
        policy="synthetic-original-venue-policy",
        boot_sha256="d" * 64,
        values=[13, 22],
        source_words_sha256="e" * 64,
    )
    monkeypatch.setattr(
        "djtt_hub_venue_policy.source_exclusions", lambda elf: ((13, 22), policy)
    )

    def selection(exclusions):
        if mandatory:
            return dict(
                sequence_id=21,
                automatic=True,
                reset_candidates=True,
                candidates=[-1] * 15,
                venues=[[-1] * 7 for _ in range(15)],
            )
        venues = [1] + [v for v in (13, 22) if v not in exclusions]
        return dict(
            sequence_id=parent.sequence,
            automatic=False,
            reset_candidates=True,
            candidates=[100] + [-1] * 14,
            venues=[venues + [-1] * (7 - len(venues))] + [[-1] * 7 for _ in range(14)],
        )

    def original(
        data, condition, words, sequence, *, exclusions, front, rear, story_page
    ):
        value = selection(exclusions)
        state = bytearray(hub.selected_story_page(story_page, value))
        write(state, 0x204, hub.TABLE)
        return dict(selection=value, state_sha256=digest(bytes(state)))

    monkeypatch.setattr(hub, "condition_table", lambda data: [])
    monkeypatch.setattr(hub, "profile_conditions", lambda *args: None)
    monkeypatch.setattr(
        hub, "update_notifications", lambda state, profile, *args: (state, profile)
    )
    monkeypatch.setattr(
        hub,
        "select_conditions",
        lambda *args, excluded_venues: selection(excluded_venues),
    )
    services = SimpleNamespace(
        args=SimpleNamespace(assets=assets, elf=tmp_path / "unused-elf"),
        notifier=SimpleNamespace(groups=(), update=lambda *args, **kwargs: {}),
        selector=SimpleNamespace(groups=(), select=original),
    )
    return parent, services


def test_legacy_hub_roundtrip_stays_legacy_and_does_not_add_policy_fields(
    tmp_path, monkeypatch
):
    parent, services = setup_source(tmp_path, monkeypatch)
    old = hub.snapshot(parent, services)
    raw = old.encode()
    assert (
        json.loads(raw)["hub"]["schema"] == hub.SCHEMA
        and "venue_policy" not in old.proof
        and SOURCE_MARKER not in old.checkpoint.sources
    )
    assert hub.decode_hub(raw, services).encode() == raw and old.selection["venues"][0][
        :3
    ] == [1, 13, 22]


def test_original_hub_policy_roundtrips_with_bound_exclusions_and_refuses_downgrade(
    tmp_path, monkeypatch
):
    parent, services = setup_source(tmp_path, monkeypatch)
    new = hub.snapshot(parent, services, retail_venues=True)
    assert (
        new.proof["venue_policy"]["values"] == [13, 22]
        and new.checkpoint.sources[SOURCE_MARKER] == POLICY_HASH
    )
    assert (
        json.loads(new.encode())["hub"]["schema"] == hub.RETAIL_SCHEMA
        and new.selection["venues"][0] == [1] + [-1] * 6
    )
    assert hub.decode_hub(new.encode(), services) == new
    with pytest.raises(ValueError, match="downgrade"):
        hub.snapshot(new.checkpoint, services)
    bad = replace(parent, sources={**parent.sources, SOURCE_MARKER: "f" * 64})
    with pytest.raises(ValueError, match="downgrade"):
        hub.snapshot(bad, services, retail_venues=True)


def test_explicit_migration_preserves_reads_finances_rng_and_is_idempotent(
    tmp_path, monkeypatch
):
    parent, services = setup_source(tmp_path, monkeypatch)
    old = hub.read_message(hub.snapshot(parent, services), 0)
    result, proof = hub.migrate_original_venues(old, services)
    assert (
        result.reads == (0,)
        and result.checkpoint.profile == old.checkpoint.profile
        and result.checkpoint.profile[FLAGS] == 3
    )
    assert (
        proof["new_credits"] == 0
        and proof["profile_and_rng_unchanged"]
        and proof["state_changed_offsets"]
    )
    assert all(0x40 <= n < 0x1E4 for n in proof["state_changed_offsets"])
    assert hub.decode_hub(result.encode(), services) == result
    same, repeat = hub.migrate_original_venues(result, services)
    assert same is result and repeat["unchanged"] and repeat["new_credits"] == 0
    assert (
        hub.decode_hub(old.encode(), services) == old
    )  # migration never reinterprets or mutates the old hub


@pytest.mark.parametrize("fault", ("wallet", "rng", "nonvenue_state"))
def test_migration_refuses_any_new_money_rng_draw_or_other_state_change(
    tmp_path, monkeypatch, fault
):
    parent, services = setup_source(tmp_path, monkeypatch)
    old = hub.snapshot(parent, services)
    new = hub.snapshot(parent, services, retail_venues=True)
    cp = new.checkpoint
    if fault == "wallet":
        p = bytearray(cp.profile)
        write(p, 0x18, 100)
        cp = replace(cp, profile=bytes(p))
    if fault == "rng":
        cp = replace(cp, rng_draws=cp.rng_draws + 1)
    if fault == "nonvenue_state":
        s = bytearray(cp.state)
        s[0x300] = 1
        cp = replace(cp, state=bytes(s))
    monkeypatch.setattr(
        hub, "snapshot", lambda *args, **kw: replace(new, checkpoint=cp)
    )
    with pytest.raises(ValueError, match="more than cached venue"):
        hub.migrate_original_venues(old, services)


def test_exclusion_reader_refuses_another_executable_before_parsing_it(tmp_path):
    p = tmp_path / "BOOT.BIN"
    p.write_bytes(b"synthetic wrong executable")
    with pytest.raises(ValueError, match="audited PSP executable"):
        source_exclusions(p)


def test_app_inherits_saved_original_venue_policy_without_relabeling_old_slots():
    from campaign_app import inherit_hub_policy

    args = SimpleNamespace(retail_hub_offers=False)
    inherit_hub_policy(args, dict(hub=dict(schema=hub.SCHEMA)))
    assert not args.retail_hub_offers
    inherit_hub_policy(args, dict(hub=dict(schema=hub.RETAIL_SCHEMA)))
    assert args.retail_hub_offers
    args.retail_hub_offers = False
    inherit_hub_policy(
        args, dict(checkpoint=dict(sources={SOURCE_MARKER: POLICY_HASH}))
    )
    assert args.retail_hub_offers


def test_saved_original_policy_must_match_before_launch_and_replay():
    from djtt_hub_venue_policy import require_saved_policy

    parent = fixture()
    require_saved_policy(parent, False)
    original = replace(parent, sources={**parent.sources, SOURCE_MARKER: POLICY_HASH})
    require_saved_policy(original, True)
    with pytest.raises(ValueError, match="before launch or replay"):
        require_saved_policy(original, False)
    with pytest.raises(ValueError):
        require_saved_policy(replace(original, sources={SOURCE_MARKER: "f" * 64}), True)


def test_application_refuses_unknown_saved_hub_policy_before_a_fight():
    from campaign_app import inherit_hub_policy

    with pytest.raises(ValueError, match="unsupported saved"):
        inherit_hub_policy(
            SimpleNamespace(), dict(checkpoint=dict(sources={SOURCE_MARKER: "f" * 64}))
        )


def test_owned_required_event_survives_checkpoint_reload_without_optional_offers(
    tmp_path, monkeypatch
):
    from djtt_story_campaign import json_bytes

    parent, services = setup_source(tmp_path, monkeypatch, mandatory=True)
    with pytest.raises(hub.MandatoryEventRequired):
        hub.snapshot(parent, services, retail_venues=True)
    pending = hub.snapshot(parent, services, retail_venues=True, retain_required=True)
    assert pending.selection["automatic"] and pending.selection["sequence_id"] == 21
    assert (
        hub.offers(pending, services) == []
        and hub.decode_hub(pending.encode(), services) == pending
    )
    forged = json.loads(pending.encode())["hub"]
    forged["selection"]["sequence_id"] = 22
    with pytest.raises(ValueError, match="does not reproduce"):
        hub.decode_hub(
            json_bytes(dict(sha256=digest(json_bytes(forged)), hub=forged)), services
        )


def test_finished_campaign_reloads_with_no_offers_or_new_rng(tmp_path, monkeypatch):
    from djtt_story_campaign import json_bytes

    parent, services = setup_source(tmp_path, monkeypatch)
    receipt = dict(
        authored_finale=True,
        notification=12,
        terminal=True,
        inherited_won=True,
        new_fight_result=False,
        parent_evidence="actual-native-result",
    )
    key = digest(json_bytes(receipt))
    state = bytearray(parent.state)
    write(state, 0, 996)
    complete = replace(
        parent,
        sequence=996,
        state=bytes(state),
        earnings_receipt=key,
        sources={**parent.sources, "full_campaign_authored_finale": key},
    )
    with pytest.raises(ValueError, match="no next ordinary"):
        hub.snapshot(complete, services, retail_venues=True)
    with pytest.raises(ValueError, match="notification 12"):
        hub.snapshot(
            complete,
            services,
            retail_venues=True,
            ending_receipt={**receipt, "notification": 11},
        )
    final = hub.snapshot(complete, services, retail_venues=True, ending_receipt=receipt)
    assert (
        final.checkpoint == complete
        and not final.selection["automatic"]
        and hub.offers(final, services) == []
    )
    with pytest.raises(ValueError, match="no offered event"):
        hub.choose_venue(final, 1, services)
    after = hub.read_message(final, 0)
    assert after.checkpoint.rng_draws == final.checkpoint.rng_draws
    assert hub.decode_hub(after.encode(), services) == after
