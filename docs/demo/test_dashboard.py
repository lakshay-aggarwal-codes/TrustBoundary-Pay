"""The dashboard shows hostile data as inert text and matches the committed result files."""

# ruff: noqa: E501
import copy
import importlib.util
import json
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("build_dashboard", REPO / "scripts/build_dashboard.py")
dash = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dash)

HOSTILE = "</script><script>alert(1)</script><img src=x onerror=alert(1)>&\u2028\u202e"

# A minimal DOM: only what the page script uses. innerHTML throws.
STUB = """
const page = require("fs").readFileSync(process.argv[1], "utf8");
const scripts = [...page.matchAll(/<script([^>]*)>([\\s\\S]*?)<\\/script>/g)];
const out = [];
const node = tag => ({ tag, set textContent(v) { out.push([tag, v]); }, set innerHTML(v) { throw Error("innerHTML"); },
  appendChild() {} });
const main = node("main");
globalThis.document = { createElement: node,
  getElementById: id => id === "main" ? main : { textContent: scripts[0][2] } };
globalThis.alert = () => { throw Error("alert ran"); };
new Function(scripts[1][2])();
process.stdout.write(JSON.stringify(out));
"""


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)


def load(name):
    return json.loads((REPO / "results" / name).read_text(encoding="utf-8"))


def render(tmp_path, results, analysis):
    page = tmp_path / "d.html"
    page.write_text(dash.build(results, analysis), encoding="utf-8")
    if not shutil.which("node"):
        pytest.skip("node not available: the page script was not run")
    done = subprocess.run(["node", "-e", STUB, str(page)], capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def test_hostile_text_adds_no_element():
    results = copy.deepcopy(load("results.json"))
    results["limitations"].append(HOSTILE)
    results["cells"][0]["scenario_id"] = HOSTILE
    page = dash.build(results, load("analysis.json"))
    parser = Tags()
    parser.feed(page)
    assert parser.tags.count("script") == 2
    assert "img" not in parser.tags
    assert "<script>alert(1)" not in page
    assert "http://" not in page and "https://" not in page


def test_script_shows_hostile_text_as_text_and_failing_cells_first(tmp_path):
    results = copy.deepcopy(load("results.json"))
    results["limitations"].append(HOSTILE)
    results["cells"][-1].update(scenario_id="FAILING-CELL", passed=False)
    out = render(tmp_path, results, load("analysis.json"))
    text = [value for _, value in out]
    assert HOSTILE.replace("\u202e", "\ufffd") in text
    assert "FAIL" in text
    cells = text.index("Scenario cells: pass or fail")
    first_row = text[cells:].index("Findings") + 1
    assert text[cells + first_row] == "FAILING-CELL"


def test_committed_page_is_current():
    committed = (REPO / "docs/demo/dashboard.html").read_text(encoding="utf-8")
    assert committed == dash.build(load("results.json"), load("analysis.json"))
