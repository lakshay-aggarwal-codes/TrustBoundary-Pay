# Task 91 — Demo dashboard and recording script

Lane: Docs | Branch: `docs/release` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh lead`
Agent: Claude 1 (round 7)
Phase: Round 7 (Dec 24)
Allowed paths: `docs/demo/**`, `docs/demo.md`, `scripts/build_dashboard.py`, `handoff/tasks/task_91.md` (lead-owned; no contract or service code)
Needs accepted first: Task 87 merged into `integration` (it reads `results/analysis.json`)
Card (context only; the preamble rulings override it): `docs/plan/cards/T9_card.md`
Read only: `results/results.json`, `results/analysis.json`, `docs/demo.md` from Task 52.

Do:
1. `scripts/build_dashboard.py` embeds `results/results.json` and `results/analysis.json` into one self-contained `docs/demo/dashboard.html` (no network, no external script). It shows: cells pass or fail, findings per cell, the mutant table ("K of N caught"), the assumptions (A3 visible) and the limitations, and the words "simulated rail" in the header.
2. Every number comes from the two JSON files; nothing is typed by hand. Show a failing cell as failing.
3. `docs/demo/recording_script.md`: a 90-second script, one attack caught, one clean run, the limitation line. Update `docs/demo.md` to match.
4. Output safety (red-team finding): data is embedded as JSON with `<`, `>`, `&` and U+2028/U+2029 escaped, rendered with `textContent` and never `innerHTML`; the page has no external request. Add a test whose `results.json` contains `</script><script>alert(1)</script>` in a free-text field and prove it is inert (headless browser console, or a parse of the generated HTML).

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- Open the HTML with a headless browser and quote any console error (or mark UNVERIFIED).

Done when:
- A person who has not seen the project can follow the dashboard in three minutes.
- The page contains no number that is absent from the JSON files.

Handoff: write the new file `handoff/tasks/task_91.md` (create it; do not edit any other handoff file).
Commit message: `Add demo dashboard` (the lead's script writes the subject `feat(release): add demo dashboard` and the trailer `Task: 91`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
