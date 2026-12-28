"""Render the standalone offline browser view for the derived moveset catalog."""

import json


def write_atlas(output, reports, summary):
    buttons = {
        "Punches", "Kicks", "Grapples", "Other attacks", "Combo follow-ups", "Other slots",
    }
    by_core = {}
    for row in reports["actions"]:
        if row["category"] in buttons and 1 <= row["slot"] <= 124:
            by_core.setdefault(row["core"], []).append([row[key] for key in (
                "slot", "category", "input", "status", "name", "waza", "tokens", "animation_join",
                "direction_mask",
            )])
    combos = {}
    for row in reports["combos"]:
        combos.setdefault(row["core"], []).append(
            [row[k] for k in ("direction", "input", "slots", "missing_slot", "moves", "exact_scoring_recipe")]
        )
    data = {
        "fighters": reports["fighters"], "cores": reports["cores"],
        "finisherNames": [r["name"] for r in reports["finishers"]],
        "grappleDirections": summary["front_grapple_direction_masks_in_slot_order"],
        "moves": by_core, "combos": combos,
    }
    def dump(value):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    def encode_cores(values):
        rows = (f"{dump(str(core))}:{dump(rows)}" for core, rows in values.items())
        return "{\n" + ",\n".join(rows) + "\n}"

    # Keep each core on its own line so generated changes can be reviewed by core.
    fields = (f"{dump(key)}:{encode_cores(value) if key in ('moves', 'combos') else dump(value)}"
              for key, value in data.items())
    encoded = ("{\n" + ",\n".join(fields) + "\n}").replace("<", "\\u003c")
    page = TEMPLATE.replace("{{DATA}}", encoded).replace("{{FIGHTERS}}", str(summary["fighter_display_names"]))
    (output / "moveset-atlas.html").write_text(page, encoding="utf-8", newline="\n")


TEMPLATE = """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fight for NY Moveset Atlas</title>
<style>
:root{color-scheme:dark;--page:#131819;--panel:#1e2628;--line:#3a484a;--text:#f4f4ee;--sub:#b9c4c2;--accent:#e9c67c}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--text);font:16px/1.5 system-ui,sans-serif}
main{max-width:1120px;margin:auto;padding:36px 20px 80px}
h1,h2,h3{line-height:1.15;margin:0 0 12px}
h1{font-size:clamp(2rem,6vw,3.4rem);letter-spacing:-.045em}
h2{font-size:clamp(1.5rem,4vw,2.2rem);letter-spacing:-.025em}
h3{margin-top:25px}
p{margin:0 0 13px;color:var(--sub)}
a{color:var(--accent)}
.controls{display:grid;grid-template-columns:1.4fr 1fr;gap:12px;margin:28px 0}
label{display:block;color:var(--sub);font-size:.87rem}
select,input{width:100%;margin-top:4px;padding:9px;border:1px solid var(--line);border-radius:6px;background:var(--panel);color:var(--text);font:inherit}
section{padding:24px;border:1px solid var(--line);border-radius:12px;background:var(--panel)}
.check{display:inline-flex;gap:7px;align-items:center;margin-right:14px}
.check input{width:auto;margin:0;accent-color:var(--accent)}
.scroll{overflow:auto}
table{border-collapse:collapse;width:100%;font-size:.92rem}
caption{text-align:left;padding-bottom:8px;color:var(--sub)}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--accent);font-weight:650}
td:last-child{overflow-wrap:anywhere}
code{font-size:.85rem;color:var(--sub)}
.absent{color:var(--sub)}
details{margin-top:25px}
summary{cursor:pointer;color:var(--accent);font-weight:650}
@media(max-width:600px){main{padding-top:24px}.controls{grid-template-columns:1fr}section{padding:15px}}
</style>
<main>
<h1>Fight for NY Moveset Atlas</h1>
<p>{{FIGHTERS}} fighter display names and 55 Create-a-Fighter recipes from the Xbox game data.</p>
<p><a href="research.md">Research notes</a> · <a href="actions.csv">Action data</a> · <a href="combos.csv">Combo routes</a> · <a href="shared-moves.csv">Shared moves</a></p>
<div class="controls">
  <label>Fighter or core<select id="fighter"></select></label>
  <label>Filter moves and combos<input id="query" type="search" placeholder="Move name, slot, token or P/K sequence"></label>
</div>
<section aria-labelledby="name">
  <h2 id="name"></h2>
    <p id="identity"></p>
  <p id="finishers"></p>
  <label class="check"><input id="missing" type="checkbox">Show missing actions and blocked chains</label>
  <div id="results"></div>
</section>
</main>
<script type="application/json" id="data">{{DATA}}</script>
<script>
"use strict";
const data = JSON.parse(document.getElementById("data").textContent);
const fighter = document.getElementById("fighter");
const query = document.getElementById("query");
const missing = document.getElementById("missing");
const results = document.getElementById("results");
const elements = id => document.getElementById(id);
const options = [];
function group(label, entries) {
  const node = document.createElement("optgroup");
  node.label = label;
  for (const entry of entries) {
    const index = options.push(entry) - 1;
    node.append(new Option(entry.label, index));
  }
  fighter.append(node);
}
group("Fighter records", data.fighters.map(row => ({
  label: row.fighter === row.sod_symbol ? row.fighter : row.fighter + " (" + row.sod_symbol + ")",
  core: row.core, styles: row.styles, symbol: row.sod_symbol
})));
group("Create-a-Fighter", data.cores.filter(row => row.caf).map(row => ({
  label: row.core + " · " + row.caf, core: row.core, styles: row.caf, caf: true
})));
group("Unbound retail cores", data.cores.filter(row => !row.caf && !row.fighters.length).map(row => ({
  label: "Core " + row.core + (row.xml_refs.length ? " (" + row.xml_refs.join(" / ") + ")" : ""), core: row.core
})));
function node(tag, text) {
  const result = document.createElement(tag);
  if (text !== undefined) result.textContent = text;
  return result;
}
function table(headers, rows) {
  const wrapper = node("div");
  wrapper.className = "scroll";
  const table = node("table");
  const header = table.createTHead().insertRow();
  headers.forEach(label => header.append(node("th", label)));
  const body = table.createTBody();
  for (const row of rows) {
    const tr = body.insertRow();
    row.forEach(value => tr.insertCell().textContent = value);
  }
  wrapper.append(table);
  return wrapper;
}
function render() {
  const current = options[Number(fighter.value)];
  const core = data.cores[current.core - 1];
  const needle = query.value.trim().toLowerCase();
  const matches = values => !needle || values.join(" ").toLowerCase().includes(needle);
  elements("name").textContent = current.label;
  elements("identity").textContent = [current.styles, "Core " + core.core, core.bank,
    core.complete_combo_routes + " ordinary routes with all slots present"].filter(Boolean).join(" · ");
  const finishers = [...new Set(core.wpar_finishers)].map(id => data.finisherNames[id] + " [" + id + "]");
  elements("finishers").textContent = core.caf && !current.symbol
    ? "Story and Workshop profiles supply their own Blazin’ choices."
    : "Blazin’ choices in core data · " + finishers.join(" / ");
  results.replaceChildren();
  for (const category of ["Punches", "Kicks", "Grapples", "Other attacks", "Combo follow-ups", "Other slots"]) {
    const entries = data.moves[core.core].filter(row =>
      row[1] === category && (missing.checked || row[3] === "Present") && matches(row.flat())
    );
    if (!entries.length) continue;
    const grid = table(["Input or action", "Slot", "Move name", "WAZA", "Animation tokens"],
      entries.map(r => [r[2], r[0], r[3] === "Absent" ? "Absent" : (r[4] || "—"),
        r[5] ?? "—", r[7] === "start beyond MNL" ? "Start beyond local MNL" : r[6].join(", ")]));
    if (category === "Other slots" || category === "Combo follow-ups") {
      const block = node("details");
      block.open = Boolean(needle);
      block.append(node("summary", category + " (" + entries.length + ")"), grid);
      results.append(block);
    } else {
      results.append(node("h3", category));
      if (category === "Grapples") {
        const masks = Object.entries(data.grappleDirections).map(([label, mask]) => label + " " + mask);
        results.append(node("p", "For front grapple follow-ups, pair Punch or Kick with the D-pad or left stick. "
          + masks.join(" · ") + ". Directions are controller directions."));
      }
      results.append(grid);
    }
  }
  const chains = data.combos[core.core].filter(row => (missing.checked || row[3] === null) && matches(row.flat()));
  if (chains.length) {
    results.append(node("h3", "Ordinary strike combos"),
      node("p", "P = Punch, K = Kick. Direction applies to the opener. Recipe numbers refer to the shared scoring table."),
      table(["Opener", "Buttons", "Slots", "Move sequence", "Score recipe"],
        chains.map(r => [r[0], r[1], r[2].join(" → ") + (r[3] === null ? "" : " · missing " + r[3]),
          r[4].join(" → "), r[5] ?? "—"])));
  }
  if (!results.childNodes.length) results.append(node("p", "No matches. Try another search or show missing actions."));
  history.replaceState(null, "", "#core-" + core.core);
}
const requested = Number(location.hash.replace("#core-", ""));
const initial = options.findIndex(row => requested ? row.core === requested : row.symbol === "Blaze");
fighter.value = initial < 0 ? "0" : String(initial);
fighter.addEventListener("change", render);
query.addEventListener("input", render);
missing.addEventListener("change", render);
render();
</script>
</html>
"""
