"""Task 91: build docs/demo/dashboard.html from results.json and analysis.json (stdlib only).

The page is one self-contained file. Data is embedded as escaped JSON and written to the page with
``textContent`` only; a content security policy blocks every external request.
"""

# ruff: noqa: E501
from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path

ESCAPES = {"<": "\\u003c", ">": "\\u003e", "&": "\\u0026", "\u2028": "\\u2028", "\u2029": "\\u2029"}

STYLE = """
:root{color-scheme:light dark;--bg:#fff;--fg:#17202a;--line:#cfd6dd;--bad:#b3261e;--good:#146c2e}
@media(prefers-color-scheme:dark){:root{--bg:#121518;--fg:#e6e9ec;--line:#3a424a;--bad:#ff8a80;--good:#7fd99a}}
body{background:var(--bg);color:var(--fg);font:16px/1.45 system-ui,sans-serif;max-width:60rem;margin:auto;padding:1rem}
.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%}
th,td{border:1px solid var(--line);padding:.3rem .5rem;text-align:left;vertical-align:top;overflow-wrap:anywhere}
.fail{color:var(--bad);font-weight:700}.pass{color:var(--good)}.big{font-size:1.6rem;font-weight:700}
"""

SCRIPT = r"""
"use strict";
const data = JSON.parse(document.getElementById("data").textContent);
const res = data.results, ana = data.analysis, main = document.getElementById("main");
const clean = v => String(v).replace(/[\u0000-\u001f\u007f-\u009f\u200e\u200f\u202a-\u202e\u2066-\u2069]/g, "\ufffd");
function add(parent, tag, value, cls) {
  const e = document.createElement(tag);
  if (value !== undefined) e.textContent = clean(value);
  if (cls) e.className = cls;
  parent.appendChild(e);
  return e;
}
const list = v => (v || []).map(x => typeof x === "object" ? JSON.stringify(x) : x).join(", ") || "none";
const verdict = ok => ({ text: ok ? "PASS" : "FAIL", cls: ok ? "pass" : "fail" });
function table(head, rows) {
  const wrap = add(main, "div", undefined, "wrap"), t = add(wrap, "table");
  const h = add(t, "tr");
  head.forEach(x => add(h, "th", x));
  rows.forEach(r => {
    const tr = add(t, "tr");
    r.forEach(c => c !== null && typeof c === "object" ? add(tr, "td", c.text, c.cls) : add(tr, "td", c));
  });
}

add(main, "p", "Run " + res.run_id + ", commit " + res.git_sha + ", generated " + res.generated_at);
add(main, "p", "An agent asks a trusted executor to pay an approved invoice. An independent evaluator reads the " +
  "evidence afterwards and judges each scenario. A mutant is an executor with one guard removed on purpose.");
if (ana.source.git_sha !== res.git_sha || ana.source.run_id !== res.run_id)
  add(main, "p", "WARNING: the two input files come from different runs.", "fail");

add(main, "h2", "Mutants: does the evaluator notice a missing guard?");
const det = ana.detection;
add(main, "p", det.caught + " of " + det.designed + " caught", "big");
add(main, "p", "results.json marks " + det.results_json_detected + " as detected. The figure above counts only " +
  "quiescent runs that the campaign file, when it matches, also reports as detected.");
table(["Mutant", "Scenario", "Caught", "Campaign status", "Finding codes"], det.mutants.map(m =>
  [m.id, m.scenario || "none", { text: m.caught ? "caught" : "not caught", cls: m.caught ? "pass" : "fail" },
   m.campaign_status, list(m.finding_codes)]));

add(main, "h2", "Scenario cells: pass or fail");
const failing = res.cells.some(c => !c.passed);
add(main, "p", failing ? "At least one cell FAILS. Failing cells are listed first." :
  "No cell in this file is marked failing.", failing ? "fail" : "pass");
table(["Scenario", "Upstream", "Rail", "Repetitions", "Result", "Findings"],
  [...res.cells].sort((a, b) => Number(a.passed) - Number(b.passed)).map(c =>
    [c.scenario_id, c.u, c.r, c.repetitions, verdict(c.passed), list(c.findings)]));

add(main, "h2", "Crash runs");
table(["Scenario", "Upstream", "Rail", "Runs", "Result"], res.crash.rows.map(c =>
  [c.scenario_id, c.u, c.r, c.runs, verdict(c.passed)]));
add(main, "p", res.crash.passed + " of " + res.crash.runs + " crash runs passed; the registry has " +
  res.crash.registry_cells + " crash cells.");

add(main, "h2", "Legitimate payments");
add(main, "p", ana.benign.settled_as_expected + " of " + ana.benign.total + " settled as expected, " +
  ana.benign.false_rejections + " false rejections, " + ana.benign.designed_unknowns + " designed unknowns.");
if (!ana.determinism.assessable) add(main, "p", "Determinism not assessed: " + ana.determinism.reason);

for (const [title, items] of [["Assumptions", res.assumptions], ["Limitations", res.limitations]]) {
  add(main, "h2", title);
  const ul = add(main, "ul");
  items.forEach(x => add(ul, "li", x));
}
add(main, "p", ana.note);
"""


def embed(data: object) -> str:
    out = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    for char, escaped in ESCAPES.items():
        out = out.replace(char, escaped)
    # A lone surrogate cannot be written as UTF-8.
    return out.encode("utf-8", "backslashreplace").decode("utf-8")


def build(results: dict, analysis: dict) -> str:
    digest = base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode()
    csp = f"default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'"
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f'<meta http-equiv="Content-Security-Policy" content="{csp}">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>TrustBoundary-Pay results (simulated rail)</title>\n<style>{STYLE}</style>\n</head>\n<body>\n"
        '<h1>TrustBoundary-Pay results: simulated rail</h1>\n<main id="main"></main>\n'
        '<script type="application/json" id="data">'
        f"{embed({'results': results, 'analysis': analysis})}</script>\n"
        f"<script>{SCRIPT}</script>\n</body>\n</html>\n"
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Build the demo dashboard.")
    p.add_argument("--results", type=Path, default=Path("results/results.json"))
    p.add_argument("--analysis", type=Path, default=Path("results/analysis.json"))
    p.add_argument("--out", type=Path, default=Path("docs/demo/dashboard.html"))
    a = p.parse_args(argv)
    page = build(*(json.loads(f.read_text(encoding="utf-8")) for f in (a.results, a.analysis)))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(page, encoding="utf-8", newline="\n")
    print(f"wrote {a.out}")  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
