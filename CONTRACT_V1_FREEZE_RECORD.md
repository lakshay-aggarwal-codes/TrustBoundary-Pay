# CONTRACT_V1_FREEZE_RECORD: TrustBoundary-Pay `contract-v1`

Freeze-only normalization of the approved proposal. Nothing was executed against the contract.

## 1. Outcome

| Item | State |
|---|---|
| Canonical frozen contract | `contracts/CONTRACT.md`, created, status `FROZEN: contract-v1` |
| Normalization | Title and status replaced; 350 temporary correction tags removed from 203 body lines; no other change |
| Independent comparison against the proposal | ALL PASS (section 5) |
| Original proposal-integrity verifier, rerun on the unchanged proposal package | ALL PASS, exit 0 (113 PASS lines, 0 FAIL) |
| Freeze verifier | ALL PASS (section 5) |
| Git commit: NOT CREATED | No Git repository was available to this work (section 6) |
| Git tag `contract-v1`: NOT CREATED | Same reason. No commit SHA and no tag object were invented |
| Unresolved P0 / P1 contract issue | none found (section 7) |
| Gate F0 (roadmap) | NOT YET MET: the commit, the tag and the announcement of the commit SHA remain with the lead |

No scenario, mutant, evaluator or implementation test was executed. Every check below is textual or byte-level.

## 2. Hashes: PROPOSAL hash and FROZEN CONTRACT hash are different values

| Name | File | SHA-256 |
|---|---|---|
| **PROPOSAL hash** (approved, independently verified, status "not frozen") | `proposal_package/CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md` | `63d6dea9a477243f8633df38f95668c0903eae077c70635b6fc3f41ae62d480a` |
| **FROZEN CONTRACT hash** (`contract-v1`, the artifact agents must use) | `contracts/CONTRACT.md` | `84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59` |
| Updated registries (frozen-synchronized) | `08_RC4_REGISTRIES.md` | `600b01b815bca4d1a9cd126c20d71c8adf60dc47fef7a6bef8d146b9afae9b59` |
| Updated review notes (frozen-synchronized) | `09_BUILDER_REVIEW_NOTES.md` | `692c5cbe5a1e73129490b717a29bf1286493251a47d1631748bf674495143fd3` |
| Registries as delivered with the proposal (unchanged copy) | `proposal_package/08_RC4_REGISTRIES.md` | `74693022c1239fb81960cc0fa8cd192e3e22b9efac442de9f86797e8aa81f292` |
| Review notes as delivered with the proposal (unchanged copy) | `proposal_package/09_BUILDER_REVIEW_NOTES.md` | `717bbb690a77293e7830a63a2071ddf3ce97a595bf4c55f4edd169f5be8264ce` |
| Diff proposal to frozen contract | `diffs/CONTRACT_PROPOSAL_TO_CONTRACT_V1.diff` | `08f2205fddfc0ff23397ea8298be5bf433c638c65a0035b7ecce97046fe1a105` |
| Diff 08 | `diffs/08_PROPOSAL_SYNC_TO_V1_FREEZE.diff` | `1c68f3ea2519ab520101bc103584711f05192eee4b9e96cc593429d6901e1e5f` |
| Diff 09 | `diffs/09_PROPOSAL_SYNC_TO_V1_FREEZE.diff` | `a1e0a4dadd3f5dedd39323d9e16b1bdbeadc3cf35a963c0793d96ca588a7081d` |
| Freeze verifier | `verify_contract_v1_freeze.sh` | `0fb7b2961a393ccb6b00d0f68d7b986eb0e36d7c0163f1d11a1d36e768213d3f` |
| Source archive as received (not part of this package) | `OI1_Final_Proposal_R2_COMPANIONS_SYNCED_STATUS_CORRECTED.zip` | `91b7e2d5836033866726d1c8b4c8fa321872a760b6e01cd31a2f1e02c1ae77fb` |

`SHA256_CONTRACT_V1.txt` pins every file of the package except itself and `CONTRACT_V1_FREEZE_VERIFICATION_LOG.txt` (neither can contain its own hash). The record you are reading is pinned there.

## 3. What the freeze changed in `contracts/CONTRACT.md`

Exactly three kinds of change, and the verifier refuses anything else:

1. **Line 1 (title).** `# TrustBoundary-Pay — CONTRACT `contract-v1` (release candidate rc4)` became `# TrustBoundary-Pay — CONTRACT `contract-v1``.
2. **Line 3 (status).** The rc4 status paragraph (26 tags, the rc2 to rc4 revision digest, "not frozen") was replaced by the frozen status below. The replaced paragraph is preserved unchanged in the proposal file. Every code, scenario ID and mutant ID it named still occurs in the frozen body (checked). Its process rules were carried over: lead-only changes, defects go to `CONTRACT_ISSUES`, MUST / MUST NOT are normative.
3. **Tags.** All 350 tag instances in 203 body lines (320 runs; adjacent tags such as `[rc2:U1][rc3:MR]` count as one run) were deleted. Rule: delete the tag run and the one space before it; one bold wrapper `**[tag]** ` (proposal line 354) was deleted whole. Tags in six headings, in tables and in the Assumption A3 line were removed the same way. Census of the removed tags (body only): rc2:F1 19, rc2:F1,F2 4, rc2:F1,F2,F3 1, rc2:F1,U1 1, rc2:F2 13, rc2:F2,F3 1, rc2:F3 6, rc2:F3,MR 1, rc2:MR 13, rc2:S3 15, rc2:S3,U1 1, rc2:U1 23, rc2:U1,MR 5, rc3:MR 59, rc4:FC 54, rc4:ID 21, rc4:MR 32, rc4:OI1 14, rc4:P2 17, rc4:R1 30, rc4:RC 20.

Line count (732 split lines), the number of table cells on every line, the backtick count on every line, the section sequence, the 72 scenario rows, the 18 mutant rows M01 to M18, assumption A3, every finding code, every section reference and every other character of the contract are unchanged. No API, schema, state transition, scenario, mutant, finding or accepted assumption was touched.

New status line (verbatim):

> Status: **FROZEN: `contract-v1`.** This file is the canonical, frozen contract. It was produced from the approved and independently verified proposal `CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md` (SHA-256 `63d6dea9a477243f8633df38f95668c0903eae077c70635b6fc3f41ae62d480a`, the PROPOSAL hash) by freeze-only normalization: this title and status were replaced and the temporary correction tags of the rc2, rc3 and rc4 passes were removed. No normative text, API, schema, state transition, scenario, mutant, finding or accepted assumption (A3 included) was changed. The SHA-256 of this frozen file is a different value from the proposal hash; it is recorded outside this file, in `SHA256_CONTRACT_V1.txt` and `CONTRACT_V1_FREEZE_RECORD.md`. The Git commit and the Git tag `contract-v1` have NOT yet been created; they must be recorded outside this file after the lead creates them. Nothing in this contract has been executed: no scenario, mutant, evaluator or implementation test has been run, and every scenario row is a specification. The revision digest of the rc2 to rc4 correction passes and the tags themselves are preserved unchanged in the proposal file. Only the lead may change this file (§14). Agents that find a defect record it in `handoff/T<n>.md` under `CONTRACT_ISSUES` and continue with the literal text of this contract. Keywords MUST / MUST NOT are normative.

## 4. Companions 08 and 09

Changed only to identify the frozen canonical contract and its hash, and to correct the sentences that said "not frozen". History is kept.

- `08_RC4_REGISTRIES.md`: one inserted freeze note, one corrected status sentence, and the frozen contract added as the first row of the lineage table (the proposal row stays, relabelled as the approved proposal and its PROPOSAL hash). Its tags and verbatim quotations are the proposal's; the note says they differ from `CONTRACT.md` only by the removed tags.
- `09_BUILDER_REVIEW_NOTES.md`: new Part 4 (freeze), the title parenthesis corrected, and one sentence of Part 3 put in the past tense. Parts 1 to 3 are otherwise untouched.
- The verifier undoes these edits and gets the proposal-package versions back byte for byte.

## 5. Verification (`verify_contract_v1_freeze.sh`, output in `CONTRACT_V1_FREEZE_VERIFICATION_LOG.txt`)

Run on Ubuntu / WSL2 bash with git and python3, from the package directory: `bash verify_contract_v1_freeze.sh`.

| Section | What it proves | Result |
|---|---|---|
| 1, 2 | pinned hashes; `sha256sum -c SHA256_CONTRACT_V1.txt` | OK |
| 3 | the ORIGINAL `verify_patch_oi1_final.sh` and its manifest, rerun on the unchanged `proposal_package/` | exit 0, 113 PASS, 0 FAIL |
| 4 | independent comparison proposal to `CONTRACT.md`: header, per-line deletion proof (only whole tag runs, one adjacent space or one bold wrapper; nothing inserted or replaced; token sequence identical), byte-exact reconstruction, fingerprints (pipes, backticks, headings, scenario and mutant rows, finding codes, section references, A3, prose mentions); the per-line deletion proof is a linear-time alignment, not a character diff | 31 checks, ALL PASS (the Git commit and tag wording of the status line is checked explicitly) |
| 5 | 11 tampered copies (deleted line, changed mutant ID, re-added tag, deleted words, changed status, restored "that carry it" Git wording, silent repair of the stray backtick, added sentence, extra space, MUST to SHOULD, changed text) | all refused |
| 6 | the recorded diff applies to the proposal, reproduces `CONTRACT.md` byte for byte, reverses cleanly, and is refused on two wrong bases | OK |
| 7, 7b | companions: edit-only reversibility, IDs, mutant rows, quotations, no execution claim, exact Git-status sentence of 09 Part 4 and absence of the old wording; 4 tampered controls (the fourth restores the old 09 Git wording) | 18 checks, ALL PASS; controls refused |
| 8 | this record: both hashes, no 40-hex string, no commit or tag claimed | 6 checks, ALL PASS |
| 9 | Git state | no repository: nothing created or claimed |

Limits of this verification: the comparison is textual. It proves that the frozen file is the proposal minus tags and with a new header. It does not re-review the semantics of the proposal, which was approved and independently verified before this task. The verifier was written by the same assistant that normalized the file; its comparison code is separate from the normalization code and is exercised by negative controls, but it is not a second human review.

## 6. Git

No Git repository was available. `git rev-parse` fails in the package directory, so no commit and no tag exist, and none was invented. To close Gate F0 the lead must: copy `contracts/CONTRACT.md` into the repository unchanged, confirm `sha256sum contracts/CONTRACT.md` prints `84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59`, commit the file (plus the companions and this record as the lead decides), create the annotated tag `contract-v1` on that commit, run `verify_contract_v1_freeze.sh` from a checkout that has the tag (section 9 then checks the tagged blob), and announce the commit SHA, the tag and the FROZEN CONTRACT hash to every coding agent. Until then the only authoritative identifier is the hash above.

## 7. Unresolved issues

P0: none found.
P1: none found.

The following are reported, not fixed, because the freeze is freeze-only. None changes meaning.

1. **P2, editorial: a stray backtick on line 359** (the replay-marker sentence of section 5.4; the same line number in the proposal). The proposal reads `... replay_budget`) [rc2:U1,MR]`) and sends the request only after that commit ...`; the backtick after the tag has no partner, so the line has an odd backtick count (63) and a Markdown renderer will mis-pair code spans after it. It is in the approved proposal, was not caught by the original verifier, and is preserved byte for byte (the tag removal leaves the sequence `)`)`). Decision for the lead: accept as a known erratum, or correct it in a later `contract-v1.N` commit. A silent repair is refused by the verifier (negative control `fix-stray-backtick`).
2. **P2, cosmetic: bare "rc2", "rc3" and "rc4" words remain in normative prose** on 14 lines (12, 289, 343, 383, 409, 453, 478, 491, 525, 542, 592, 595, 686, 731; 24 mentions), for example "the rc4 endpoint `POST /control/release` no longer exists", "Since rc3 an attested SETTLED must also pass ...", and the heading "7.1 Supplementary traceability: rc4 simulator guarantees and INV-X". They are historical wording, not correction tags, and removing them would edit normative sentences. The verifier checks that they are unchanged.
3. **Process: Gate F0 is not met** until the commit and the tag exist (section 6). The status line says FROZEN as instructed and states that the Git commit and tag have NOT yet been created and must be recorded outside the file after the lead creates them.
4. **For acceptance: the rc2 to rc4 revision digest no longer sits in the canonical file.** It was the old status paragraph; its tags could not stay, and its section lists would have dangled. It is preserved verbatim in the proposal file.
5. **Companions 08 and 09 still show the proposal's tags** (for example `[rc4:OI1]`) in their own text and in verbatim quotations of the proposal. This is deliberate history; 08 and 09 say so.

No other inconsistency was found: every section reference resolves, the 72 scenario IDs and 18 mutant rows are consistent, and the scenario and mutant IDs of 08 equal those of the contract.

## 8. Package contents

`contracts/CONTRACT.md`; `CONTRACT_V1_FREEZE_RECORD.md`; `SHA256_CONTRACT_V1.txt`; `verify_contract_v1_freeze.sh`; `CONTRACT_V1_FREEZE_VERIFICATION_LOG.txt`; `08_RC4_REGISTRIES.md`; `09_BUILDER_REVIEW_NOTES.md`; `diffs/` (three diffs); `proposal_package/` (the 14 files of the approved proposal package, byte-identical to the archive, including its own verifier, manifest, log, explanation and historical diffs).

## 9. Post-audit correction (status wording; not a new contract revision)

An independent audit found that line 3 of `contracts/CONTRACT.md` said the Git commit and the Git tag `contract-v1` "carry" the file, which implied that they exist; this record (sections 1 and 6) correctly says that neither has been created. Only that sentence of line 3 was changed: `, as are the Git commit and the Git tag `contract-v1` that carry it.` became `. The Git commit and the Git tag `contract-v1` have NOT yet been created; they must be recorded outside this file after the lead creates them.` Every other line of `CONTRACT.md` is byte-identical to the previous freeze package, so no normative text, API, schema, state transition, scenario, mutant, finding or accepted assumption changed, and `proposal_package/` is untouched. Because the file changed, the FROZEN CONTRACT hash changed (the earlier value `3ce14662f992baf06c96dfce7a80485ad9fde52da803f1b328f2b6c99aff7635` is superseded and must not be used); the hash is quoted in `08_RC4_REGISTRIES.md` and `09_BUILDER_REVIEW_NOTES.md`, so their hashes changed too, and the three diffs, `verify_contract_v1_freeze.sh` (which now checks the Git wording explicitly instead of requiring the phrase `that carry it`, and has an eleventh negative control), `SHA256_CONTRACT_V1.txt` and `CONTRACT_V1_FREEZE_VERIFICATION_LOG.txt` were regenerated. Still no Git commit or tag exists.

## 10. Second post-audit correction (09 Git wording; verifier speed; not a new contract revision)

1. `09_BUILDER_REVIEW_NOTES.md`, Part 4, last bullet, said that the Git commit and the tag `contract-v1` "that carry the frozen file are recorded in `CONTRACT_V1_FREEZE_RECORD.md`", which implied that they exist. It now says: the Git commit and the tag `contract-v1` have NOT been created; they will be recorded after the lead creates them (this record states that neither exists yet). Only that bullet changed; `contracts/CONTRACT.md` and its SHA-256 are unchanged, and `proposal_package/` is untouched.
2. `verify_contract_v1_freeze.sh` now checks that exact sentence (present once, inside Part 4) and rejects the old wording, and has a negative control that restores the old wording in a copy of 09; that control must be refused by the two Git-status checks themselves, not only by a hash check.
3. The per-line deletion proof of section 4 used `difflib.SequenceMatcher(autojunk=False)` on lines of up to 13,393 characters, once for the real comparison and once for each of the 11 negative controls, which made a full run very slow. It is replaced by a linear-time alignment that accepts a line only if it equals the proposal line with whole tag runs deleted, each with at most one adjacent space or one bold wrapper, and keeps the token-sequence check. On the 203 changed lines and on 2,312 randomly damaged variants the old and the new proof gave the same accept or refuse answer every time. All guarantees and all 11 negative controls of section 5 are kept.
4. The 09 diff, `SHA256_CONTRACT_V1.txt`, this record, the verification log and the ZIP were regenerated.
