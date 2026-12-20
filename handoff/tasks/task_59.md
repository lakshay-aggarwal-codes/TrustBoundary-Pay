# Task 59 handoff: related work from the full texts

Branch (from `docs/plan/branches.tsv`): `docs/research-report`. Files: `docs/related_work.md`, this file. No code.

## URLs actually opened
Fetched in full (the page content returned by the fetch tool; these are stored copies, retrieval dates in parentheses as reported by the tool):
- https://arxiv.org/pdf/2607.10487 (2026-11-21)
- https://arxiv.org/pdf/2608.23858 (2026-11-21)
- https://arxiv.org/pdf/2609.04706 (2026-11-25)
- https://arxiv.org/pdf/2611.28610 (2026-12-01)
Seen only as search-result excerpts, not fetched: https://arxiv.org/abs/2607.10487 (listing page: title, author, subject, submission date), https://www.emergentmind.com/papers/2608.23858 (abstract text, checked against the fetched PDF). No other page was relied on. Every table row and every paper paragraph in `docs/related_work.md` rests on the four PDFs above.

## Verification of ID and title (against the opened text)
| ID | Title on the opened text | Matches task |
|---|---|---|
| 2607.10487 | Temporary Authority, Permanent Effects: Commit-Time Authorization for LLM Agents | yes |
| 2608.23858 | Beyond the Mandate: A Systematic Security Analysis of the Agent Payments Protocol (AP2) | yes |
| 2609.04706 | FinalityBench: An Effect-Level Benchmark for Agent Decisions Under Delayed and Conflicting Financial Finality | yes |
| 2611.28610 | Agent Money Benchmark: Can AI Agents Be Trusted to Spend Money? | yes |

## Authorship and review status (as far as the opened pages show)
- 2607.10487: single author (Igor Santos-Grueiro, International University of La Rioja). arXiv preprint, cs.CR. No venue shown.
- 2608.23858: four authors, three at Ben-Gurion University of the Negev and one also listed at Intuit. arXiv preprint, v1. No venue shown. Not written by the protocol's vendor (Google); artifacts are on an anonymous repository link.
- 2609.04706: single author (Abhishek Sharma, Senior Member IEEE; no institution on the page). arXiv preprint, v1. No venue shown. Cites the author's own unpublished manuscripts. Simulated world; model arm small and from one provider.
- 2611.28610: vendor-authored. The paper itself states that BlockRun develops the benchmark and runs the inference gateway. arXiv preprint. No venue shown. One scored run per configuration and task.
None of the four shows peer review; all four are cited as preprints.

## Notes for the lead (UNVERIFIED where marked)
1. Version mismatch on 2607.10487. The fetched PDF names its monitor CommitGate and describes studies and a framing that differ from the first-version abstract page seen in search results (which names CommitGuard). The text read is therefore probably a later revision than v1. I could not confirm the revision number. Check the arXiv listing before quoting any specific claim. UNVERIFIED.
2. "Borrowed" lines. The Borrowed sentences in `docs/related_work.md` say what the doc credits each paper for (framing, vocabulary, a grading principle). I cannot see the project's design history, so whether TBP actually drew on each item is UNVERIFIED; edit those sentences if the history differs.
3. The task file names `docs/plan/cards/T9_card.md` as context. That file is not in the pack zip I was given (no `docs/plan/cards/` directory), so I did not read it. The preamble rulings and the contract (read only for the invariant names I1 to I8) were used instead.
4. Invariant names I1 to I8 were taken from the frozen contract's coverage matrix (contract hash prefix `84f0efb1c5b2e0a2`, verified below); threat classes in the table are my own wording. Rows marked "the project's own reading" are not stated by any paper.
5. I8 has no motivating paper. The first paper excludes self-granted approvals from scope; this is recorded in the table rather than forced onto a paper.

## Commands run (sandbox, from the output directory) and output
`grep -oE '[0-9][0-9.]*' docs/related_work.md | sort | uniq -c | sort -rn` printed only arXiv identifiers, invariant and mode labels (I1 to I8, U0, U1) and section numbers. No number from any paper appears. Reviewed by hand.
`grep -nE '%|\$[0-9]' docs/related_work.md || echo none` -> `none`
`grep -c $'\r' docs/related_work.md` -> `0`
`sha256sum contracts/CONTRACT.md | cut -c1-16` (extracted repository zip) -> `84f0efb1c5b2e0a2`
No tests: the task has no code. Not run: anything needing PostgreSQL, Docker or the evaluator (not needed).
Quick test (the command given to the lead), run in the sandbox: `test -f docs/related_work.md && test -f handoff/tasks/task_59.md && ! grep -qP '\r' docs/related_work.md && echo ok` -> `ok`
