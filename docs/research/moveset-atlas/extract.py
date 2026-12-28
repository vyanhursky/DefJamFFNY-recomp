"""Build the Fight for NY moveset research catalog from a local Xbox dump."""

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from html import unescape
from itertools import combinations, permutations, product
import json
from pathlib import Path
import re
import struct
import sys


HERE = Path(__file__).resolve().parent
DIRECTIONS = ("Neutral", "Forward", "Backward")
OPENERS = {"P": (54, 55, 56), "K": (71, 72, 73)}
REPEAT = {
    54: (57, 59, 63), 55: (74, 78, 86), 56: (57, 76, 84),
    71: (75, 79, 87), 72: (58, 60, 64), 73: (75, 62, 66),
}
# Order of the tests in the front grapple selector at 0x001D2ED0.
GRAB_DIRECTIONS = ((0, "Neutral"), (8, "Right"), (4, "Left"), (1, "Up"), (2, "Down"))
SCORING_EVENTS = {
    1003: "Strong punch grapple", 1004: "Strong kick grapple", 1008: "Rear grapple",
    1010: "Whip grapple", 1011: "Running grapple", 1012: "Ring corner grapple",
    1016: "Strong punch strike", 1017: "Strong kick strike", 1018: "Running strike",
    1019: "Whip strike", 1020: "Ground strike", 1021: "Rising strike",
    1022: "Platform jumping attack", 1023: "Shove", 1024: "Sticky point interaction",
    1025: "Hotspot grapple", 1026: "Knockback interaction", 1027: "Crowd double-team attack",
    1029: "Weapon strike", 1030: "Counter strike", 118: "Rope rebound strike",
    119: "Martial arts rebound strike",
}


def slot_labels():
    labels = {}
    for first, category in ((54, "Punches"), (71, "Kicks"), (88, "Punches"), (91, "Kicks")):
        for offset, direction in enumerate(DIRECTIONS):
            strength = "strong " if first >= 88 else ""
            button = "punch" if category == "Punches" else "kick"
            labels[first + offset] = category, f"{direction} {strength}{button}"
    for first, label in ((1, "Light grapple + punch"), (6, "Light grapple + kick"),
                         (11, "Strong grapple + punch"), (16, "Strong grapple + kick")):
        for offset, (_, direction) in enumerate(GRAB_DIRECTIONS):
            labels[first + offset] = "Grapples", f"{label}, {direction}"
    for slot, label in {
        35: "Rear grapple branch, base", 36: "Rear strong grapple + punch",
        37: "Rear strong grapple + kick",
        42: "Whip grapple, branch 1", 43: "Whip grapple, branch 2",
        44: "Whip grapple, branch 3", 45: "Whip grapple, branch 4",
        46: "Running grapple, branch 1", 47: "Running grapple, branch 2",
        48: "Running grapple, branch 3", 49: "Running grapple, branch 4",
        50: "Ring corner grapple, first branch", 51: "Ring corner grapple, second branch",
    }.items():
        labels[slot] = "Grapples", label
    for slot, label in {
        94: "Running punch", 95: "Running kick", 98: "Whip punch",
        99: "Whip kick", 100: "Ground strike, slot 100", 101: "Ground strike, slot 101",
        103: "Ground strike, slot 103", 104: "Ground strike, slot 104",
        106: "Rising strike, slot 106", 107: "Rising strike, slot 107",
        108: "Rising strike, slot 108", 109: "Rising strike, slot 109",
        110: "Platform jumping attack, slot 110", 111: "Platform jumping attack, slot 111",
        112: "Platform jumping attack, slot 112", 113: "Platform jumping attack, slot 113",
        114: "Platform jumping attack, slot 114", 115: "Platform jumping attack, slot 115",
        116: "Platform jumping attack, slot 116", 117: "Platform jumping attack, slot 117",
        118: "Rope rebound strike",
        119: "Martial arts rebound strike",
    }.items():
        labels[slot] = {"Running punch": "Punches", "Running kick": "Kicks"}.get(label, "Other attacks"), label
    for slot in {*range(57, 71), *range(74, 88)}:
        labels[slot] = "Combo follow-ups", f"Follow-up slot {slot}"
    for slot in (*range(31, 35), *range(38, 42)):
        labels[slot] = "Blazin’ dispatch", f"Dynamic finisher slot {(slot - 31) % 7 + 1}"
    return labels


def xbe_read(image, address, length):
    base, = struct.unpack_from("<I", image, 0x104)
    count, table_address = struct.unpack_from("<2I", image, 0x11c)
    for i in range(count):
        start, virtual_size, offset, file_size = struct.unpack_from(
            "<4I", image, table_address - base + i * 56 + 4
        )
        delta = address - start
        if 0 <= delta <= min(virtual_size, file_size) - length:
            return image[offset + delta:offset + delta + length]
    raise ValueError(f"XBE span at {address:#x} does not map to disk bytes")


def read_names(index):
    names = []
    for partition in range(2):
        start, count = index.parameter_spans[partition]
        chunk_at = start - 8 + ((8 + count * 39 + 3) & ~3)
        tag, size = struct.unpack_from("<4sI", index.data, chunk_at)
        assert tag == b"NAME"
        chunk = index.data[chunk_at + 8:chunk_at + 8 + size]
        count, = struct.unpack_from("<I", chunk)
        text_at = 4 + count * 2
        offsets = struct.unpack_from(f"<{count}H", chunk, 4)
        names.append([chunk[text_at + off:chunk.index(0, text_at + off)].decode("ascii") for off in offsets])
    return names


def motion_tokens(data):
    count, reserved = struct.unpack_from("<2I", data)
    assert reserved == 0 and data.endswith(b".")
    tokens = data[8:-1].decode("ascii").split(".")
    assert len(tokens) == count and all(re.fullmatch(r"[A-Za-z0-9_]+", token) for token in tokens)
    return tokens


def score_recipes(data):
    records = re.findall(r"<comb entry>(.*?)</comb entry>", data.decode("utf-8-sig"), re.S)
    assert len(records) == 130
    recipes = []
    for ordinal, block in enumerate(records, 1):
        skills = [int(x) for x in re.findall(r"<skill no>(\d+)</skill no>", block)]
        if not skills:
            assert ordinal >= 124
            continue
        name = re.search(r"<name>([^<]*)</name>", block)[1]
        score = int(re.search(r"<score bonus>(\d+)</score bonus>", block)[1])
        momentum = int(re.search(r"<mp bonus>(\d+)</mp bonus>", block)[1])
        recipes.append({
            "recipe": ordinal, "type": "Basic strike" if ordinal <= 80 else "Common event",
            "name": name, "skills": skills, "points": score, "momentum": momentum,
            "events": " → ".join(SCORING_EVENTS.get(slot, f"Slot {slot}") for slot in skills),
        })
    assert len(recipes) == 123
    return recipes


def route(slots, direction, sequence):
    """Ordinary P/K selector and WWAZ presence check, transcribed from the XBE."""
    opener = OPENERS[sequence[0]][direction]
    history = int(sequence[0] == "K")
    current = opener
    accepted = []
    for count, button in enumerate(sequence, 1):
        if count > 1:
            history = (history << 1) | (button == "K")
            if history in (0, (1 << count) - 1):
                current = REPEAT[opener][count - 2]
            else:
                base = 55 if current < 71 else 72
                current = base + (history | (1 << (count - 1)))
        if slots[current].primary_move is None:
            return accepted, current
        accepted.append(current)
    return accepted, None


def export(game, output):
    from fighter_animation import AnimationEnvelope, AnimationIndex
    from fighter_archive import Archive
    from fighter_assets import unpack
    from fighter_caf import combination
    from fighter_caf_extras import FINISHER_TABLE
    from fighter_loc import Localization
    from fighter_motion import MotionIndex
    from fighter_motion_links import MotionLinks
    from fighter_moveset import owner
    from fighter_sod import Database, name_hash

    hashes = {}

    def source(name):
        data = (game / name).read_bytes()
        hashes[name] = sha256(data).hexdigest()
        return data

    db = Database(source("assets/djv2.sod"))
    index = MotionIndex(source("motion/main_all.dat"))
    links = MotionLinks(index)
    assert len(index.cores) == 141
    names, external_names = read_names(index)
    animation = Archive(source("motion/wres_all.viv"))
    finishers = Archive(source("motion/blazin.viv"))
    finisher_tokens = motion_tokens(unpack(finishers.read("blazin.mnl")))
    misc = Archive(source("assets/misc.viv"))
    english = Localization(unpack(misc.read("cmusen.loc")))
    executable = source("default.xbe")
    stick_masks = list(struct.unpack("<8I", xbe_read(executable, 0x2ef570, 32)))
    assert stick_masks == [1, 9, 8, 10, 2, 6, 4, 5]
    score = score_recipes(source("assets/combs.xml"))
    scoring_keys = {tuple(row["skills"]): row["recipe"] for row in score}
    assert len(scoring_keys) == len(score)

    style_names, profile_style_names = {}, {}
    for offset in db.table(0x906455c6).records:
        name = db.symbol(db.word(offset + 16))
        style_names[db.word(offset + 20)] = name
        profile_style_names[db.word(offset + 24)] = name
    assert set(style_names) == set(profile_style_names) == set(range(5))
    assert db.schema[0x906455c6 ^ name_hash("Type")] == (6, 4)

    finisher_table = {}
    for offset in db.table(FINISHER_TABLE).records:
        choice = db.word(offset + 16)
        display_key = db.strings[db.word(offset + 12)][0]
        finisher_table[choice] = {
            "choice": choice, "name": english.lookup(display_key),
            "sod_symbol": db.symbol(db.word(offset)),
            "sod_animation_key": db.symbol(db.word(offset + 20)),
            "attacker_token": finisher_tokens[2 * choice],
            "opponent_token": finisher_tokens[2 * choice + 1],
            "secondary_waza": 142 + choice,
            "display_key": f"{display_key:#010x}",
        }
    assert len(finisher_tokens) == 164 and set(finisher_table) == set(range(82))
    for row in finisher_table.values():
        for role in ("attacker_token", "opponent_token"):
            for suffix in (".ord", ".orl"):
                assert finishers.read(row[role] + suffix)

    fighters = []
    roster_by_core = defaultdict(list)
    for row in db.character_metadata()["characters"]:
        fields = row["fields"]
        primary = db.word(row["record_offset"] + 72)
        mask = fields["FightingStyle"]["word"]
        active = [i for i in style_names if mask & (1 << i)]
        active.sort()
        first = next((i for i in active if primary & (1 << i)), None)
        ordered = ([first] + [i for i in active if i != first]) if first is not None else active
        core = row["native_binding"]["core_id"]
        fighter = {
            "fighter": fields["DisplayName"]["symbol"], "sod_symbol": row["name"],
            "core": core, "style_mask": mask, "primary_mask": primary,
            "styles": " / ".join(style_names[i] for i in ordered),
            "model": fields["Model"]["symbol"], "tier": fields["Tier"]["word"],
        }
        fighters.append(fighter)
        roster_by_core[core].append(fighter["fighter"])
    fighters.sort(key=lambda fighter: (fighter["fighter"].casefold(), fighter["sod_symbol"]))
    xml_roster = []
    xml_by_core = defaultdict(list)
    # The original has malformed tags in a few development rows.
    for block in re.findall(r"<fighter>(.*?)</fighter>", source("fighter.xml").decode("utf-8-sig"), re.S):
        def field(name):
            match = re.search(fr"<{name}>([^<]*)</?{name}>", block)
            return unescape(match[1].strip()) if match else ""

        core_string = field("coreID")
        if not core_string:
            continue
        core = int(core_string)
        row = {"core": core, "xml_id": field("ID"), "symbol": field("name"), "display": field("dispname"),
               "model": field("model"), "in_sod_core_set": core in roster_by_core}
        xml_roster.append(row)
        xml_by_core[core].append(row["display"] or row["symbol"])

    caf = []
    caf_by_core = {}
    for main in range(5):
        others = [i for i in range(5) if i != main]
        for length in range(3):
            for secondary in combinations(others, length):
                core = combination([main, *secondary])
                orders = list(permutations(secondary))
                for order in orders:
                    first, second = (*order, *([-1] * (2 - length)))
                    address = 0x2ebf6f + second + 6 * (first + 6 * main)
                    assert xbe_read(executable, address, 1)[0] + 1 == core
                params = index.record("core", core - 1).values
                assert params[:3] == (main, *secondary, *([7] * (2 - length)))
                xml_letters = "BKSWM"
                xml_recipe = "CP " + "".join(xml_letters[i] for i in (main, *secondary)).ljust(3, "_")
                assert core == 141 or xml_recipe in xml_by_core[core]
                row = {
                    "core": core, "descriptor": core - 1, "primary_style_id": main,
                    "primary_style": profile_style_names[main], "secondary_style_ids": list(secondary),
                    "secondary_styles": " / ".join(profile_style_names[i] for i in secondary),
                    "verified_purchase_orders": len(orders),
                    "wpar_style_bytes": list(params[:3]),
                    "xml_refs": xml_by_core.get(core, []),
                }
                caf.append(row)
                caf_by_core[core] = row
    caf.sort(key=lambda row: row["core"])
    assert len(caf_by_core) == 55

    labels = slot_labels()
    rows_by_core, core_summaries, combo_rows = {}, [], []
    all_actions = []
    for core, actions in enumerate(links.actions, 1):
        stem = f"wres{core:03}"
        envelope = AnimationEnvelope(*(unpack(animation.read(f"{stem}.{part}")) for part in ("ord", "orl", "mnl")))
        bank = AnimationIndex(envelope)
        tokens = envelope.tokens
        lookup = defaultdict(list)
        for local in range(len(tokens)):
            owning_action, _ = owner(actions, local)
            if owning_action >= 1:
                lookup[owning_action].append(local)
        rows = []
        for slot, action in enumerate(actions):
            category, label = labels.get(slot, ("Other slots", f"Action slot {slot}"))
            if slot == 0 or slot >= 125:
                state = "Reserved table row"
            elif category == "Blazin’ dispatch":
                state = "External dispatch"
            else:
                state = "Absent" if action.primary_move is None else "Present"
            move = action.primary_move if state == "Present" else None
            owner_slot = None
            span = []
            if move is not None and action.local_start < len(tokens):
                owner_slot, _ = owner(actions, action.local_start)
                local_ids = lookup[owner_slot]
                span = local_ids[local_ids.index(action.local_start):]
                assert span[0] == action.local_start
            row = {
                "core": core, "slot": slot, "category": category, "input": label, "status": state,
                "direction_mask": f"{GRAB_DIRECTIONS[(slot - 1) % 5][0]:#x}" if 1 <= slot <= 20 else "",
                "name": names[move].strip() if move is not None else "",
                "waza": move, "wwaz_word": f"{action.move_word:#06x}",
                "flags": f"{action.flags:#06x}" if move is not None else "",
                "local_start": action.local_start if move is not None else None,
                "wwaz_fzui_base": action.parameter_base if move is not None else None,
                "interval_owner": owner_slot,
                "animation_join": ("not applicable" if move is None else
                                   "inside MNL" if span else "start beyond MNL"),
                "fzui_rows": [links.primary_parameter(core - 1, local) for local in span],
                "tokens": [tokens[i] for i in span],
                "bank_records": [
                    [suffix for suffix in ("t", "s") if f"{tokens[i]}_{suffix}" in bank.lookup]
                    for i in span
                ],
            }
            rows.append(row)
        rows_by_core[core] = rows
        all_actions.extend(rows)

        combos = []
        for direction, position in enumerate(DIRECTIONS):
            for length in (2, 3, 4):
                for buttons in product("PK", repeat=length):
                    sequence = "".join(buttons)
                    accepted, missing = route(actions, direction, sequence)
                    combos.append({
                        "core": core, "direction": position, "input": sequence, "slots": accepted,
                        "missing_slot": missing, "complete": missing is None,
                        "moves": [rows[slot]["name"] or f"Slot {slot}" for slot in accepted],
                        "exact_scoring_recipe": scoring_keys.get(tuple(accepted)) if missing is None else None,
                    })
        combo_rows.extend(combos)

        params = index.record("core", core - 1).values
        recipe = caf_by_core.get(core)
        core_summaries.append({
            "core": core, "descriptor": core - 1, "bank": stem,
            "fighters": list(dict.fromkeys(roster_by_core.get(core, []))),
            "xml_refs": list(dict.fromkeys(xml_by_core.get(core, []))),
            "caf": " + ".join(filter(None, (recipe["primary_style"], recipe["secondary_styles"]))) if recipe else "",
            "wpar_style_bytes": list(params[:3]), "wpar_finishers": list(params[88:92]),
            "present_slots": sum(row["status"] == "Present" for row in rows),
            "motion_tokens": len(tokens),
            "complete_combo_routes": sum(row["complete"] for row in combos),
            "exact_scoring_routes": sum(row["exact_scoring_recipe"] is not None for row in combos),
        })

    reuse = defaultdict(list)
    for row in all_actions:
        if row["waza"] is not None and row["tokens"]:
            reuse[(row["waza"], row["tokens"][0])].append((row["core"], row["slot"]))
    shared = [
        {"waza": move, "token": token, "name": names[move].strip(), "core_count": len(distinct),
         "cores": sorted(distinct), "core_slots": [f"{core}/{slot}" for core, slot in uses]}
        for (move, token), uses in reuse.items()
        if len(distinct := {core for core, _ in uses}) > 1
    ]
    shared.sort(key=lambda row: (-row["core_count"], row["waza"], row["token"]))
    waza_rows = [
        {"partition": part, "row": row, "name": bank_names[row].strip() if row < len(bank_names) else "",
         "primary_link_at_0x3c": links.move_edges[part][row]}
        for part, bank_names in enumerate((names, external_names))
        for row in range(index.tables[part]["move_count"])
    ]
    named = [r for r in all_actions if r["name"] and r["name"].lower() != "no name"
             and not re.fullmatch(r"N[0-9][A-Z0-9_]+", r["name"], re.I)]
    summary = {
        "input_sha256": hashes, "fighter_records": len(fighters),
        "fighter_display_names": len({r["fighter"] for r in fighters}),
        "fighter_bound_cores": len(roster_by_core), "cores": len(index.cores), "caf_cores": len(caf),
        "caf_verified_orders": sum(r["verified_purchase_orders"] for r in caf),
        "action_rows": len(all_actions), "action_status_counts": dict(Counter(r["status"] for r in all_actions)),
        "action_starts_beyond_local_mnl": sum(r["animation_join"] == "start beyond MNL" for r in all_actions),
        "fighter_xml_refs": len(xml_roster),
        "action_rows_with_descriptive_names": len(named), "shared_waza_token_groups": len(shared),
        "combo_inputs": len(combo_rows), "complete_combo_routes": sum(r["complete"] for r in combo_rows),
        "exact_scoring_routes": sum(r["exact_scoring_recipe"] is not None for r in combo_rows),
        "score_recipes": len(score), "finisher_choices": len(finisher_table),
        "front_grapple_direction_masks_in_slot_order": {
            label: f"{mask:#x}" for mask, label in GRAB_DIRECTIONS
        },
        "left_stick_direction_table": stick_masks,
    }

    reports = {
        "fighters": fighters, "fighter-xml-references": xml_roster, "cores": core_summaries,
        "caf": caf, "actions": all_actions,
        "combos": combo_rows, "scoring": score, "finishers": [finisher_table[i] for i in range(82)],
        "shared-moves": shared, "waza-names": waza_rows,
    }
    output.mkdir(parents=True, exist_ok=True)
    for name, data in reports.items():
        with (output / f"{name}.csv").open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(data[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows({key: json.dumps(value, ensure_ascii=False, separators=(",", ":"))
                              if isinstance(value, list) else value for key, value in row.items()}
                             for row in data)
    (output / "verification.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    from render_atlas import write_atlas
    write_atlas(output, reports, summary)
    print(json.dumps(summary, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    repo = next((parent for parent in HERE.parents if (parent / "setup/fighter_motion.py").is_file()),
                HERE.parent / "dj187")
    parser.add_argument("--repo", type=Path, default=repo)
    parser.add_argument("--game", type=Path, required=True, help="Root of a local extracted Xbox dump")
    parser.add_argument("--output", type=Path, default=HERE)
    args = parser.parse_args()
    sys.path.insert(0, str(args.repo.resolve() / "setup"))
    export(args.game, args.output)


if __name__ == "__main__":
    main()
