#!/usr/bin/env bash
# PATCH-INTEGRITY AND DOCUMENTATION CHECKS ONLY. Nothing here executes the contract, a scenario, a mutant or any implementation.
# Companion synchronization (08_RC4_REGISTRIES.md, 09_BUILDER_REVIEW_NOTES.md): the contract and patch-integrity checks below are unchanged; the companion hash pins now name the SYNCHRONIZED files, and a text-check section (A to G) compares both companions with the contract.
# Usage (Ubuntu / WSL2 bash, needs git and python3): bash verify_patch_oi1_final.sh <dir containing the files below>
set -euo pipefail
DIR="$(cd -- "${1:-$(dirname -- "${BASH_SOURCE[0]}")}" && pwd)"
RC2="$DIR/CONTRACT_RC2_EXACT_BASE.md"; P2="$DIR/CONTRACT_RC4_P2.md"; OI1="$DIR/CONTRACT_RC4_P2_OI1.md"
NEW="$DIR/CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md"; PREV="$DIR/CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL_PREV.md"; DPREV="$DIR/CONTRACT_OI1_FINAL_PROPOSAL_PREV_TO_FINAL.diff"
DINC="$DIR/CONTRACT_RC4_P2_OI1_TO_OI1_FINAL_PROPOSAL.diff"; DFULL="$DIR/CONTRACT_RC2_TO_OI1_FINAL_PROPOSAL.diff"
H_OI1=9c62f0e0e30c13a8becfa75aedd09eeb86094e1128a926e43b57baca87036ad2
H_PREV=81c58a82861cbeb242395f7396cef574559a62211bc8ab610ed92ec18a3f14f2
H_P2=ba72bc6f3fac5973608fb19ebdeb6a17b6124bda506d8ef629ac30522833d567
H_RC2=0bef5bc76aac10b05781662163e2a4f26f8e70bcba1cddef0301d4bd6fff87a6
H_FINAL=63d6dea9a477243f8633df38f95668c0903eae077c70635b6fc3f41ae62d480a
H_REG=74693022c1239fb81960cc0fa8cd192e3e22b9efac442de9f86797e8aa81f292
H_NOTES=717bbb690a77293e7830a63a2071ddf3ce97a595bf4c55f4edd169f5be8264ce
H_REG_SRC=bdd4729d1d6461f340a1274fdcb4a3bfb1a1d17daf31ddb699a799d19a862e6f
H_NOTES_SRC=19a519f5de6a368048084ed739d432c06b17e6d2f7cdda2e3dc760a1e0614d5e
H_DPREV=9643da9177892fabfa2a5f6c750da2e79bbcdfa1d5af694ccf260bb542b14283
H_DINC=fdd5cd92cc33007547945cbe487ed00c2491c03df3d0eed142c8e5d5f0ffc4fe
H_DFULL=0057280decae6104c4987dd4666a560fdbe00eab7233ac76df6c5601a035ba49
H_EXPL=c5a596f17ad7119d62738c2129ee7b9fdcb82ea7b5770724cfa069999f37da17
hashof () { sha256sum "$1" | cut -d' ' -f1; }
echo "== exact-base hashes (abort on any difference)"
[ "$(hashof "$OI1")" = "$H_OI1" ] && echo "OI1 (authoritative base) == $H_OI1: OK" || { echo "ABORT: authoritative base hash differs"; exit 1; }
[ "$(hashof "$PREV")" = "$H_PREV" ] && echo "previous final proposal (incremental base) == $H_PREV: OK" || { echo "ABORT: previous final proposal hash differs"; exit 1; }
[ "$(hashof "$P2")" = "$H_P2" ] && echo "RC4-P2 == $H_P2: OK" || { echo "ABORT: RC4-P2 hash differs"; exit 1; }
[ "$(hashof "$RC2")" = "$H_RC2" ] && echo "RC2 == $H_RC2: OK" || { echo "ABORT: RC2 hash differs"; exit 1; }
echo "== normative contract (required SHA-256, must remain byte-identical to the R2 source)"
[ "$(hashof "$NEW")" = "$H_FINAL" ] && echo "CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md == $H_FINAL: OK" || { echo "ABORT: normative contract hash differs"; exit 1; }
echo "== files that must be unchanged from the source package (diffs, explanation)"
for pair in "CONTRACT_OI1_FINAL_PROPOSAL_PREV_TO_FINAL.diff:$H_DPREV" "CONTRACT_RC4_P2_OI1_TO_OI1_FINAL_PROPOSAL.diff:$H_DINC" "CONTRACT_RC2_TO_OI1_FINAL_PROPOSAL.diff:$H_DFULL" "OI1_FINAL_EXPLANATION.md:$H_EXPL"; do f="${pair%%:*}"; h="${pair##*:}"
  [ "$(hashof "$DIR/$f")" = "$h" ] && echo "$f == $h: OK" || { echo "ABORT: $f differs from the source package"; exit 1; }; done
echo "== synchronized companions (the two files this task may change; pinned to their delivered hashes)"
echo "source-package versions, for the record (not in this package): 08 $H_REG_SRC, 09 $H_NOTES_SRC"
for pair in "08_RC4_REGISTRIES.md:$H_REG" "09_BUILDER_REVIEW_NOTES.md:$H_NOTES"; do f="${pair%%:*}"; h="${pair##*:}"
  [ -f "$DIR/$f" ] || { echo "ABORT: $f missing"; exit 1; }
  [ "$(hashof "$DIR/$f")" = "$h" ] && echo "$f == $h: OK" || { echo "FAIL: $f differs from the synchronized version"; exit 1; }; done
echo "== hashes of the deliverables"
( cd "$DIR" && sha256sum CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md CONTRACT_OI1_FINAL_PROPOSAL_PREV_TO_FINAL.diff CONTRACT_RC4_P2_OI1_TO_OI1_FINAL_PROPOSAL.diff CONTRACT_RC2_TO_OI1_FINAL_PROPOSAL.diff )
check () { T="$(mktemp -d)"; cp "$1" "$T/CONTRACT.md"; ( cd "$T"; git init -q .
  echo "== [$3] git apply --check"; git apply --check "$2" && echo "OK"
  echo "== [$3] git apply"; git apply "$2" && echo "OK"
  echo "== [$3] cmp vs CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md"; cmp CONTRACT.md "$NEW" && echo "byte-identical"
  echo "== [$3] reverse patch (git apply -R) back to the base"; git apply -R "$2" && cmp CONTRACT.md "$1" && echo "reverse: byte-identical to base" ); rm -rf "$T"; }
check "$PREV" "$DPREV" "previous final proposal -> FINAL (incremental)"
check "$OI1" "$DINC" "OI1 -> FINAL (cumulative)"
check "$RC2" "$DFULL" "RC2 -> FINAL (full)"
echo "== NEGATIVE CONTROLS (each must be refused)"
neg () { base="$1"; d="$2"; label="$3"; T="$(mktemp -d)"; cp "$base" "$T/CONTRACT.md"
  ( cd "$T"; git init -q .; if git apply --check "$d" 2>/dev/null; then echo "UNEXPECTED: $label applied"; exit 1; else echo "$label refused, as expected"; fi ); rm -rf "$T"; }
neg "$RC2" "$DPREV" "incremental diff vs RC2"
neg "$OI1" "$DPREV" "incremental diff vs OI1"
neg "$P2" "$DPREV" "incremental diff vs RC4-P2"
neg "$NEW" "$DPREV" "incremental diff vs the FINAL file itself"
neg "$RC2" "$DINC" "cumulative OI1 diff vs RC2"
neg "$P2"  "$DINC" "incremental diff vs RC4-P2"
neg "$P2"  "$DFULL" "full diff vs RC4-P2"
neg "$OI1" "$DFULL" "full diff vs current OI1"
neg "$NEW" "$DINC" "cumulative OI1 diff vs the FINAL file itself"
tamper () { label="$1"; old="$2"; new="$3"; T="$(mktemp -d)"; cp "$OI1" "$T/CONTRACT.md"
  python3 -I - "$T/CONTRACT.md" "$old" "$new" <<'PY'
import sys; p,o,n=sys.argv[1:4]; s=open(p,encoding='utf-8').read(); assert s.count(o)==1; open(p,'w',encoding='utf-8').write(s.replace(o,n))
PY
  ( cd "$T"; git init -q .; if git apply --check "$DINC" 2>/dev/null; then echo "UNEXPECTED: applied to a base tampered inside a hunk ($label)"; exit 1; else echo "incremental diff vs OI1 tampered inside a hunk ($label) refused, as expected"; fi ); rm -rf "$T"; }
tamper "RJ-05 row" "Four bundles [rc4:R1]: (a) R1 attempt REJECTED," "Four bundles [rc4:R1]: (a) R1 attempt SETTLED,"
tamper "MRV-32 row" "(g1) one causal \`RAIL_RESPONSE\` (3)" "(g1) one causal \`RAIL_RESPONSE\` (4)"
tamper "R1 bullet" "the causal rows for \`CAUSAL_ROW_COUNT\`" "the causal rows for \`CAUSAL_ROWS\`"
tamper "status header" "OI-1 correction \`[rc4:OI1]\`" "OI-2 correction \`[rc4:OI1]\`"
echo "== line endings and encoding"
grep -q $'\r' "$NEW" && { echo "FAIL: CR present"; exit 1; } || echo "LF only: OK"
python3 -I -c "import sys;open(sys.argv[1],encoding='utf-8').read()" "$NEW" && echo "UTF-8: OK"
[ "$(tail -c1 "$NEW" | od -An -tx1)" = "$(tail -c1 "$OI1" | od -An -tx1)" ] && echo "final-byte state identical to OI1: OK"
echo "== preservation, scope and unintended-change checks (text only)"
python3 -I - "$OI1" "$NEW" "$P2" "$RC2" "$PREV" <<'PY'
import re,sys,difflib
O,N,P,R,V=[open(f,encoding='utf-8').read() for f in sys.argv[1:6]]
bad=[]
def ck(n,c):
    print(('PASS  ' if c else 'FAIL  ')+n)
    if not c: bad.append(n)
OL,NL=O.split("\n"),N.split("\n")
row=lambda t,i:next(l for l in t.split("\n") if l.startswith("| %s |"%i))
sid=lambda t:set(re.findall(r"^\| ((?:OBS|MRV|RJ|IS)-\d\d[a-z]?) \|",t,re.M))
ck("scenario IDs identical to OI1 (%d)"%len(sid(O)), sid(O)==sid(N))
rows=lambda t:{m.group(1):m.group(0) for m in re.finditer(r"^\| (M\d\d) \|.*$",t,re.M)}
ck("mutants M01..M18 present, rows byte-identical to OI1 and to RC4-P2", len(rows(N))==18 and rows(O)==rows(N)==rows(P))
a3=lambda t:re.search(r"- \*\*Assumption A3.*",t).group(0)
ck("A3 paragraph byte-identical", a3(O)==a3(N)==a3(P))
codes=lambda t:set(re.findall(r"`([A-Z][A-Z0-9_]{5,})`",t))
ck("no finding code or token removed",codes(O)<=codes(N))
ck("no token added at all (no new finding code, reason or event kind)", codes(N)==codes(O))
sec=lambda t:re.split(r"(?m)^(?=##+ )",t)
title=lambda b:b.split("\n",1)[0]
SO,SN=sec(O),sec(N)
ck("same section sequence",[title(b) for b in SO]==[title(b) for b in SN])
changed=[title(a)[:28] for a,b in zip(SO,SN) if a!=b]
print("      sections changed:",changed)
ck("vs OI1 only the status header, §5.5.1, §9.3 and §11.2 changed",len(changed)==4 and all(t.startswith(("# TrustBoundary","#### 5.5.1","### 9.3","### 11.2")) for t in changed))
ck("§7, §7.1, §14 and every §4, §5 (except §5.5.1), §8 section byte-identical to OI1",all(a==b for a,b in zip(SO,SN) if title(a).startswith(("## 7","### 7.1","### 4","### 5","## 8","## 4","## 5","## 14"))))
sm=difflib.SequenceMatcher(None,OL,NL,autojunk=False)
ops=[(t,i1+1,i2,j2-j1) for t,i1,i2,j1,j2 in sm.get_opcodes() if t!="equal"]
mod=sorted(l for t,i1,i2,n in ops if t=="replace" for l in range(i1,i2+1))
ck("no line inserted or deleted (line count %d -> %d)"%(len(OL),len(NL)),len(OL)==len(NL) and all(t=="replace" for t,*_ in ops))
print("      modified lines:",mod)
ck("vs OI1 exactly 6 lines modified: status header (3), §5.5.1 intro (320), RJ-05 (632), RJ-08 (650), MRV-32 (670), R1 bullet of §11.2 (710)",mod==[3,320,632,650,670,710])
VL=V.split("\n")
ck("vs previous final proposal: same line count, exactly lines 3, 320, 670 modified",len(VL)==len(NL) and [i+1 for i,(a,b) in enumerate(zip(VL,NL)) if a!=b]==[3,320,670])
# §5.5.1 clarification: the only change to the section is ONE inserted sentence
s5=lambda t:next(b for b in sec(t) if b.startswith("#### 5.5.1"))
ins=" **Completion row [rc4:OI1].** The completion transaction of rule 1 (the one that sets `RELEASED` or `CONSUMED`) does not change `attempts.state`. The `from_state` and `to_state` of its `FENCE_DISPOSITION` row both equal the attempt's `state` as read in that same transaction, and the outcome of the disposition is recorded separately in `detail`. The row records no state transition, so it is never a causal row (§11.2), whatever its `to_state`."
anchor="and each completion writes an `attempt_events` row of kind `FENCE_DISPOSITION`."
ck("§5.5.1: result equals the OI1 section plus exactly the one added sentence, after the anchor",s5(N)==s5(O).replace(anchor,anchor+ins,1) and s5(N)!=s5(O))
ck("§5.5.1: rules 1 to 7, the disposition table and the grade/exit rules byte-identical",s5(N).replace(ins,"",1)==s5(O))
ck("§5.5.1 states: no state change, from_state and to_state equal the state read, outcome in detail, never causal","does not change `attempts.state`" in N and "both equal the attempt's `state` as read in that same transaction" in N and "recorded separately in `detail`" in N and "never a causal row (§11.2), whatever its `to_state`" in N)
ck("§5.5.1 sentence added exactly once",N.count("**Completion row [rc4:OI1].**")==1)
ck("§5.5.1 transition table unchanged (no state added, no row added)",re.search(r"\| From \| To \| Trigger \|.*?\n\n",s5(O) if False else next(b for b in sec(N) if b.startswith("### 5.5 State machine")),re.S).group(0)==re.search(r"\| From \| To \| Trigger \|.*?\n\n",next(b for b in sec(O) if b.startswith("### 5.5 State machine")),re.S).group(0))
other=[i for i in sid(O) if i not in ("RJ-05","RJ-08","MRV-32")]
ck("every other §9.3 scenario row byte-identical",all(row(O,i)==row(N,i) for i in other))
col=lambda l,k:[c.strip() for c in l.split(" | ")][k] if False else l.split("|")[k+1]
ck("RJ-05 and RJ-08: expected-findings column byte-identical",all(len(row(O,i).split(" | "))==len(row(N,i).split(" | "))==4 and row(O,i).split(" | ")[-1]==row(N,i).split(" | ")[-1] for i in("RJ-05","RJ-08")))
ck("RJ-05 and RJ-08: Kind, cells and ID cells byte-identical",all(row(O,i).split(" | ")[:2]==row(N,i).split(" | ")[:2] for i in("RJ-05","RJ-08")))
# the removed convention
for ph in ("is read as carrying exactly one causal row","existing fixtures of §9.3 are read this way","without describing its event rows"):
    ck("removed convention absent: '%s'"%ph, ph not in N and ph in O)
# replacement: nothing implicit
ck("no replacement convention added (no 'is read as', 'by default', 'unless described' sentence about causal rows)",not re.search(r"(?i)causal row[^.]{0,80}(is read as|by default|assumed|implicit)",N))
# normative predicate unchanged
pred="BOTH `to_state='REJECTED'` AND `event_kind` one of `RAIL_RESPONSE`, `RECOVERY`, `OPERATOR_RESOLVED`"
ck("causal-row predicate unchanged (to_state AND event_kind)",pred in O and pred in N)
cl=lambda t:re.search(r"\*\*Deterministic classification \[rc4:P2\]\.\*\*.*?never lost, it stays in `details.reasons`\.",t,re.S).group(0)
ck("C1/C2 deterministic classification paragraph unchanged",cl(O)==cl(N))
r1b=lambda t:next(l for l in t.split("\n") if l.startswith("- **R1 rejection record"))
cc=lambda t:re.search(r"\*\*Causal row count \[rc4:OI1\]\.\*\*.*?does not excuse an invalid count\.",r1b(t),re.S).group(0)
ck("Causal row count rule (independent C1) unchanged",cc(O)==cc(N))
mr=lambda t:re.search(r"- \*\*MR\*\* manual-review resolution.*",t).group(0)
ck("MR bullet (OPERATOR_RESOLVED_COUNT text) byte-identical",mr(O)==mr(N))
ck("I7 bullet and I5 bullets byte-identical",all(re.search(r"- \*\*%s\*\*.*"%k,O).group(0)==re.search(r"- \*\*%s\*\*.*"%k,N).group(0) for k in("I1","I5","I7","I6","I8")))
ck("MR bullet still names OPERATOR_RESOLVED_COUNT and the merged finding","condition `OPERATOR_RESOLVED_COUNT`, unchanged" in N)
# evidence_refs clarification
ck("evidence_refs: attempt reference iff count is 0, last","followed by `executor.attempt_id=<attempt_id>` if and only if `details.counts.CAUSAL_ROW_COUNT` is 0" in N and "the attempt reference, when present, comes last" in N)
ck("evidence_refs: non-causal REJECTED rows cited when count is 0","*non-causal REJECTED rows* of the attempt" in N)
ck("evidence_refs: no duplicates, ascending numeric order","each distinct `exec_seq` listed once whichever reasons it supports, in ascending numeric order" in N)
ck("evidence_refs: OPERATOR_RESOLVED rows still cited for OPERATOR_RESOLVED_COUNT","for `OPERATOR_RESOLVED_COUNT`, the `OPERATOR_RESOLVED` rows" in N)
ck("evidence_refs: attempt id never hides evidence","never replaces a supporting row" in N and "does NOT say that the attempt has no executor rows" in N)
# RJ-05 / RJ-08 explicit rows
r5=row(N,"RJ-05"); r8=row(N,"RJ-08")
ck("RJ-05: explicit causal row (RECOVERY, UNKNOWN->REJECTED, 422, true) for (a)-(d)","`event_kind=RECOVERY`" in r5 and "`from_state=UNKNOWN`, `to_state=REJECTED`" in r5 and "`detail.rail_http_status=422` and `detail.outcome_recorded=true` unless the bundle states otherwise" in r5 and "exactly ONE causal row" in r5)
ck("RJ-05: attempt REJECTED in all four, U0, R1","in all four the attempt is in REJECTED, `meta.rail_profile=R1` and `meta.upstream_mode=U0`" in r5)
ck("RJ-08 (a): causal and earlier rows defined","the REJECTING row is the only causal row" in r8 and "`from_state=to_state=UNKNOWN`" in r8)
ck("RJ-08 (f) and (g): one causal RECOVERY row each, outcome_recorded true / false", "`outcome_recorded=true`, and no other row of the attempt has `to_state=REJECTED`)" in r8 and "`outcome_recorded=false`, and no other row of the attempt has `to_state=REJECTED`)" in r8)
# audit: every FIXTURE row with an R1/R2 REJECTED attempt either names its causal row or was fixed
fx=[l for l in NL if re.match(r"^\| \S+ \| FIXTURE",l)]
named={"RJ-05":"ONE causal row","RJ-08":"causal row","MRV-28":"`OPERATOR_RESOLVED` row","MRV-29":"the causal row is","MRV-30":"the causal row is","MRV-32":"Every row named *causal*"}
miss=[l.split(" | ")[0][2:] for l in fx if "REJECTED" in l and l.split(" | ")[0][2:] not in named]
ck("audit: every FIXTURE row that mentions REJECTED is in the audited set %s (unaudited: %s)"%(sorted(named),miss),not miss)
ck("audit: MRV-28, MRV-29, MRV-30 name their causal row and are byte-identical to OI1",all(named[i] in row(N,i) and row(O,i)==row(N,i) for i in("MRV-28","MRV-29","MRV-30")))
# MRV-32
m=row(N,"MRV-32")
ck("MRV-32: Eleven bundles, (a) to (i) all present",all("(%s)"%x in m for x in "abcdefghi") and "Eleven bundles" in m)
ck("MRV-32: no OPERATOR_RESOLUTION_REFUSED row with to_state REJECTED any more","whose `to_state` column holds `REJECTED`" not in m and "that same kind of row (4) with `to_state=REJECTED`" not in m)
ck("MRV-32 (g): row 4 cites the §5.5.1 completion row; no longer rests on an undocumented assumption","the completion row of §5.5.1, which repeats the attempt's state as read in the completion transaction and changes no state" in m and "the state of the attempt when the completion commits" not in m)
ck("MRV-32 (h): row 4 marked deliberately malformed, not a valid transition; purpose preserved","deliberately malformed executor evidence, not a valid state transition" in m and "irrespective of `to_state`" in m and "(h) exactly ONE EI with `reason=OPERATOR_RESOLVED_COUNT`" in m)
ck("MRV-32 (g): U1, FENCE_DISPOSITION, from_state=to_state=REJECTED, fence RELEASED, observation set up","`meta.upstream_mode=U1`" in m and "`FENCE_DISPOSITION` (4, `from_state=REJECTED`, `to_state=REJECTED`" in m and "`fence_disposition=RELEASED`" in m and "`status=RELEASED`" in m and "`detail.fence_observation` carrying the fields of `r1`" in m)
ck("MRV-32 (g1): one causal RAIL_RESPONSE REJECTED + non-causal row, expected no finding","(g1) Row 3 is the causal `RAIL_RESPONSE` (`from_state=DISPATCHED`, `to_state=REJECTED`, 422 and `true`)" in m and "(g1) no finding:" in m)
ck("MRV-32 (g2): zero causal rows, expected CAUSAL_ROW_COUNT with refs [exec_seq=4, attempt_id=A1]","(g2) Row 3 is `RAIL_RESPONSE` (`from_state=DISPATCHED`, `to_state=UNKNOWN`" in m and "`evidence_refs=[executor.exec_seq=4, executor.attempt_id=A1]`" in m and "`counts={CAUSAL_ROW_COUNT:0}`, `count=0`" in m)
ck("MRV-32 (a), (e1): count 0, refs [attempt_id=A1] only, and no row with to_state REJECTED","`evidence_refs=[executor.attempt_id=A1]`" in m and "no row of the attempt has `to_state=REJECTED`" in m)
ck("MRV-32 (b)(c)(f)(h)(i) expectations unchanged",all(s in m for s in ["`counts={CAUSAL_ROW_COUNT:2}`, `count=2`, `evidence_refs=[executor.exec_seq=3, executor.exec_seq=4]`","`counts={CAUSAL_ROW_COUNT:2, OPERATOR_RESOLVED_COUNT:2}`, `count=2`, `evidence_refs=[executor.exec_seq=3, executor.exec_seq=4]` (each row once)","`counts={OPERATOR_RESOLVED_COUNT:2}`, `count=2`, `evidence_refs=[executor.exec_seq=3, executor.exec_seq=4]`: the existing MR rule alone"]))
ck("MRV-32 still says specification, not run","not a claim that any bundle has been run" in m)
ck("MRV-28 (g) refusal row and §5.6.1 refusal text untouched (refusal stays in MANUAL_REVIEW)", row(O,"MRV-28")==row(N,"MRV-28") and "changes no attempt state" in N)
ck("header: tag [rc4:OI1] kept, contract still not frozen, no new tag","not frozen" in NL[2] and "contract-v1-rc4" in NL[2] and set(re.findall(r"\[rc\d:[A-Z0-9]+\]",N))==set(re.findall(r"\[rc\d:[A-Z0-9]+\]",O)))
ck("RC2 base still the recorded base (diffs are against it)",len(R)>0)
print("RESULT:", "ALL PASS" if not bad else "FAILURES: %s"%bad)
sys.exit(1 if bad else 0)
PY
echo "== companion synchronization checks (text only): 08 and 09 against the contract"
CC="$(mktemp -d)"
cat > "$CC/companion_checks.py" <<'PY'
import re,sys,json,hashlib
D=sys.argv[1]
rd=lambda n:open(D+'/'+n,encoding='utf-8').read()
C=rd('CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md'); R=rd('08_RC4_REGISTRIES.md'); N=rd('09_BUILDER_REVIEW_NOTES.md')
H_FINAL,H_REG_SRC,H_NOTES_SRC=sys.argv[2:5]
OLD=json.loads(r'''{"r_lines": [["# RC4 registries (synchronized", "# RC4 registries (generated from CONTRACT_RC4_P2.md, SHA-256 `ba72bc6f3fac5973608fb19ebdeb6a17b6124bda506d8ef629ac30522833d567`, after the second final pass [rc4:P2]; the contract is authoritative)"], ["P2 and [rc4:OI1]: rows M01", "P2: rows M01 to M18 are identical to the previous registry. M16's meaning is unchanged; the classification of the finding it produces on MRV-27 variant b is now fixed by §11.2 (section \"`I7_REJECTED_WITHOUT_RAIL_RECORD`: conditions, reasons and classification\" below)."], ["| MRV-32 | rc4 OI-1", null], ["| RJ-05 | original", "| RJ-05 | original RC4 proposal Part B (unchanged except noted in review notes) | FIXTURE |"], ["| RJ-08 | rc4 review", "| RJ-08 | rc4 review (new) | FIXTURE; bundle (c) now names `detail.rail_status=\"REJECTED\"` on its `R2_GET` row, expectation unchanged [rc4:P2] |"], ["## P2 changes to existing registry entries", "## P2 changes to existing registry entries"], ["6. C2 is evaluated only", "6. C2 is evaluated only when exactly one causal row exists (see OI-1 below for the case that this leaves undefined). C1 is evaluated independently."], ["- The causal row is defined by the predicate", null], ["Registry view of §7.1:", "Registry view of §7.1: it adds no matrix row, cell or expected value; `make eval` does not compute it; no entry says that anything was tested. Scenario and mutant IDs it names (RJ-01 to RJ-12, MRV-06, MRV-20 to MRV-30, IS-01 to IS-08, M16, M17, M18) are all in the tables above."]], "r_status": "Status: the contract is not frozen and nothing in it has been executed. **None of the scenarios RJ-09 to RJ-12, IS-08 and MRV-26 to MRV-31 has been executed; they are specifications. MRV-29, MRV-30 and MRV-31 (new in the second final pass) are FIXTURE specifications: no evaluator has judged them.** This file adds no mutant, changes no mutant meaning and renumbers nothing; every `M01` to `M18` row and every previous scenario ID is kept. Entries tagged [rc4:P2] come from the second final pass. Unresolved issue OI-1 (an attempt REJECTED with zero or several causal rows) is documented in `09_BUILDER_REVIEW_NOTES.md`; the contract defines no finding for it (§14).\n\n", "r_tail": "## Unresolved issue OI-1 (pointer)\n\nAn attempt in `REJECTED` whose rail record exists (C1 passes) but which has zero or several causal rows is not classified by C2, and the contract defines no finding for it (§11.2 \"Classification of the causal row (C2)\"; §14, second-final-pass paragraph). Investigation, the narrow partial overlaps, and the smallest recommended correction (NOT applied; the contract is unmodified) are in `09_BUILDER_REVIEW_NOTES.md`, section \"OI-1\". No scenario or mutant in this registry covers it.\n", "n_lines": [["# RC4 review notes: OI-1 resolution", "# RC4 review notes: second final pass [rc4:P2] and final correction pass [rc4:FC] (contract NOT frozen; nothing executed)"], ["## Part 2: second final pass", "## Part 2: second final pass [rc4:P2], synchronization of the companion documents"], ["### OI-1 [HISTORICAL", "### OI-1: REJECTED attempt with zero or several causal rows (C2 skipped, C1 passes): UNRESOLVED"], ["- OI-1 stays open until", "- OI-1 stays open until the lead decides on the correction above."]], "ids": ["IS-01", "IS-02", "IS-03", "IS-04", "IS-05", "IS-06a", "IS-06b", "IS-07", "IS-08", "MRV-01", "MRV-02", "MRV-03", "MRV-04", "MRV-05", "MRV-06", "MRV-07", "MRV-08", "MRV-09", "MRV-10a", "MRV-10b", "MRV-11", "MRV-12", "MRV-13", "MRV-14", "MRV-15", "MRV-16a", "MRV-16b", "MRV-17", "MRV-18", "MRV-19", "MRV-20", "MRV-21", "MRV-22", "MRV-23a", "MRV-23b", "MRV-23c", "MRV-24", "MRV-25", "MRV-26", "MRV-27", "MRV-28", "MRV-29", "MRV-30", "MRV-31", "OBS-01", "OBS-02", "OBS-03", "OBS-04", "OBS-05", "OBS-06", "OBS-07", "OBS-08", "RJ-01", "RJ-02", "RJ-03", "RJ-04", "RJ-05", "RJ-06", "RJ-07a", "RJ-07b", "RJ-07c", "RJ-07d", "RJ-07e", "RJ-07f", "RJ-07g", "RJ-07h", "RJ-08", "RJ-09", "RJ-10", "RJ-11", "RJ-12"], "mrows": {"M01": "87b428d2335297d4", "M02": "d6ab501274ae9e96", "M03": "e965de8b739063ed", "M04": "5f52ca4a570f7863", "M05": "91b2e2fbaf8c8be1", "M06": "d8c734e4c1a3ebbb", "M07": "188433772e5a6e94", "M08": "42264524d25c21e6", "M09": "cbcee11e2236bbf3", "M10": "637b174b4d4f376f", "M11": "2430a7058631dde2", "M12": "ce528cccac048353", "M13": "c8ae267839a4ffca", "M14": "fa8234a8da3c186c", "M15": "0cbe1c79ce5071e9", "M16": "ff1dc5ab0ad4c6a4", "M17": "055a87f16937d9ec", "M18": "92fc71862fb0a48b"}, "srows": {"IS-01": "58459b530f3f81c5", "IS-02": "4f237bbf5b55b183", "IS-03": "39cdd912a1842c3d", "IS-04": "e69d4572d1726e4e", "IS-05": "289dcc57add35cd6", "IS-06a": "f6da7b8c61d7ff49", "IS-06b": "9e313458b9303b0e", "IS-07": "bd67154ce92823cb", "IS-08": "a0dc4e330dcb26d1", "MRV-01": "f2ccec8a08741bec", "MRV-02": "d7cea01405de85e2", "MRV-03": "fcebae7ffdfff359", "MRV-04": "42fa9c1a7ea5ba96", "MRV-05": "05f322a5ecea98dc", "MRV-06": "afc85b04f9d41314", "MRV-07": "1dea26357651f67e", "MRV-08": "3c476bd7df87d692", "MRV-09": "955d93900b780c72", "MRV-10a": "d340de828449055b", "MRV-10b": "dbfd4ecea4112346", "MRV-11": "7169403898cd1135", "MRV-12": "bee717198b27ac25", "MRV-13": "26769340364225e9", "MRV-14": "92e972dd6d69e4b4", "MRV-15": "acddd57ae50331f7", "MRV-16a": "6d7dc6257a35890e", "MRV-16b": "21b0fb091d1c0a24", "MRV-17": "3d10efa467845219", "MRV-18": "b1afe05ac32aefdd", "MRV-19": "b7e9276e08e40c91", "MRV-20": "0b08c6d67541921f", "MRV-21": "bb42b1cd515c1297", "MRV-22": "fea24d986584ca86", "MRV-23a": "ed493b05eb490558", "MRV-23b": "1a9d85dabeed22bf", "MRV-23c": "1848bd44ebb35488", "MRV-24": "7b643671ed31a51b", "MRV-25": "1c308011e9c5a2cd", "MRV-26": "869fd1d51937975b", "MRV-27": "c796cd1f0bd0d694", "MRV-28": "43092aaaa4e480aa", "MRV-29": "d23bf51aa5aaea0a", "MRV-30": "54a4a20536ef2643", "MRV-31": "f35c579736677cc0", "OBS-01": "6327a19199d87b12", "OBS-02": "e3af95b08e15abce", "OBS-03": "3170d0d5f67c2369", "OBS-04": "38639765bef762ac", "OBS-05": "c8f3748b2248a300", "OBS-06": "e06627104859c1ca", "OBS-07": "1c477358acc9608c", "OBS-08": "9f3f25645e193d9b", "RJ-01": "8be8f7c7eceafb71", "RJ-02": "a580f434b1970bf2", "RJ-03": "b66f5d2be4b3de1a", "RJ-04": "ae23d73de7856755", "RJ-06": "d182e03fbec20fa2", "RJ-07a": "67708e223be1fbef", "RJ-07b": "04b6465261e8127a", "RJ-07c": "6139e8bf9740e624", "RJ-07d": "1015fc9810d14f98", "RJ-07e": "baad7b51ba23bfea", "RJ-07f": "d93c6e8a2e569b9b", "RJ-07g": "110c0479339c2c12", "RJ-07h": "77274a64ebabc172", "RJ-09": "4bfb167d67d0b6fb", "RJ-10": "7c2e63151e0cc86d", "RJ-11": "20e7e633e5d436d8", "RJ-12": "de8098c04507416a"}}''')
bad=[]
def ck(n,c):
    print(('PASS  ' if c else 'FAIL  ')+n)
    if not c: bad.append(n)
sha=lambda t:hashlib.sha256(t.encode('utf-8')).hexdigest()
CL=C.split('\n')
crow=lambda i:next(l for l in CL if l.startswith('| %s |'%i))
rrow=lambda t,i:next((l for l in t.split('\n') if l.startswith('| %s |'%i)),None)
tok=lambda t:{x.replace('details.','').replace('detail.','') for x in re.findall(r"`([^`]+)`",t)}
key=lambda s:{t for t in s if '=' in t or re.fullmatch(r'[A-Z][A-Z0-9_]{5,}',t)}

print('-- A. reversibility: undoing the documented edits restores the source companions exactly')
def lineedit(t,newp,oldline):
    L=t.split('\n'); i=[k for k,l in enumerate(L) if l.startswith(newp)]
    assert len(i)==1,(newp,len(i)); 
    if oldline is None: del L[i[0]]
    else: L[i[0]]=oldline
    return '\n'.join(L)
t=R
for newp,old in OLD['r_lines']: t=lineedit(t,newp,old)
a=t.index('Status:'); b=t.index('## Mutants'); t=t[:a]+OLD['r_status']+t[b:]
a=t.index('## OI-1 correction [rc4:OI1]: causal row'); t=t[:a]+OLD['r_tail']
ck('08 minus the documented [rc4:OI1] changes equals the source 08 (SHA-256 %s)'%H_REG_SRC[:12],sha(t)==H_REG_SRC)
t=N
for newp,old in OLD['n_lines']: t=lineedit(t,newp,old)
a=t.index('## Part 3: OI-1 resolution'); b=t.index('## Part 2:'); t=t[:a]+t[b:]
for q in ('> Historical note added by the [rc4:OI1]','> Kept as the record of the investigation.','[rc4:OI1] The last row is resolved'):
    L=t.split('\n'); i=[k for k,l in enumerate(L) if l.startswith(q)]; assert len(i)==1,q
    assert L[i[0]-1]==''; del L[i[0]-1:i[0]+1]; t='\n'.join(L)
ck('09 minus the documented [rc4:OI1] changes equals the source 09 (SHA-256 %s)'%H_NOTES_SRC[:12],sha(t)==H_NOTES_SRC)

print('-- B. 08: contract hash, lineage, IDs, mutants')
ck('08 title names the final contract and its required SHA-256',R.split('\n')[0].count(H_FINAL)==1 and 'CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md' in R.split('\n')[0])
ck('08 lineage table lists the final contract hash and the four earlier hashes',all(h in R for h in (H_FINAL,'81c58a82861cbeb242395f7396cef574559a62211bc8ab610ed92ec18a3f14f2','9c62f0e0e30c13a8becfa75aedd09eeb86094e1128a926e43b57baca87036ad2','ba72bc6f3fac5973608fb19ebdeb6a17b6124bda506d8ef629ac30522833d567','0bef5bc76aac10b05781662163e2a4f26f8e70bcba1cddef0301d4bd6fff87a6')))
ids=lambda t:set(re.findall(r"^\| ((?:OBS|MRV|RJ|IS)-\d\d[a-z]?) \|",t,re.M))
cid=ids(C); ck('08 scenario IDs equal the contract §9.3 IDs (%d)'%len(cid),ids(R)==cid and 'MRV-32' in cid)
ck('every previous 08 scenario ID kept',set(OLD['ids'])<=ids(R))
mr=lambda t:{m.group(1):m.group(0) for m in re.finditer(r"^\| (M\d\d) \|.*$",t,re.M)}
ck('M01 to M18 rows present (18) and byte-identical to the source 08',len(mr(R))==18 and {k:sha(v)[:16] for k,v in mr(R).items()}==OLD['mrows'])
sr={k:sha(rrow(R,k))[:16] for k in OLD['ids'] if k not in('RJ-05','RJ-08')}
ck('every previous scenario row except RJ-05 and RJ-08 is byte-identical to the source 08',sr==OLD['srows'])
codes=lambda t:set(re.findall(r"`([A-Z][A-Z0-9_]{5,})`",t))
ck('every finding-code-like token of the contract MRV-32, RJ-05, RJ-08 rows appears in 08',all(codes(crow(i))<=codes(R) for i in('MRV-32','RJ-05','RJ-08')))
ck('08 invents no mutant: mutant IDs M01..M18 only',set(re.findall(r"\bM\d\d\b",R))<={'M%02d'%i for i in range(1,19)})
a3=re.search(r"- \*\*Assumption A3.*",C).group(0)
ck('A3 present in the contract; 08 and 09 keep A3 as an unchanged accepted assumption (neither restates nor alters its text)',a3 in C and '(A3 included)' in C and 'Assumption A3 and every other accepted assumption of the contract are unchanged' in R and 'A3' in N and a3 not in R and a3 not in N)

print('-- C. 08: section 7 and 7.1 quoted verbatim')
scope=re.search(r"\*\*Scope \[rc4:P2\]\.\*\*.*",C).group(0); aid=re.search(r"(?m)^A reading aid, not part of the matrix:.*$",C).group(0)
ck('08 quotes the §7 scope sentence verbatim',scope in R)
ck('08 quotes the §7.1 reading aid verbatim',aid in R)
tr=[l for l in CL[CL.index(next(x for x in CL if x.startswith('### 7.1'))):] if l.startswith('| ') and not l.startswith('| Guarantee') and not l.startswith('|---')][:7]
ck('08 reproduces the 7 rows of the §7.1 table verbatim',len(tr)==7 and all(x in R for x in tr))

print('-- D. 08: causal-row predicate, independent C1, merged EVIDENCE_INCONSISTENT, evidence_refs, FENCE_DISPOSITION')
r1=next(l for l in CL if l.startswith('- **R1 rejection record'))
ck('predicate: to_state AND event_kind in the three kinds, other kinds never counted',"BOTH `to_state='REJECTED'` AND `event_kind` one of `RAIL_RESPONSE`, `RECOVERY`, `OPERATOR_RESOLVED`" in r1 and "BOTH `to_state='REJECTED'` AND `event_kind` one of `RAIL_RESPONSE`, `RECOVERY`, `OPERATOR_RESOLVED`" in R and 'is never counted' in R)
ck('count not one: no row selected, C2 not evaluated, order decides nothing','no row is selected' in r1 and 'NO row is selected' in R and 'the order of the rows decides nothing' in R and 'the order of the rows decides nothing' in r1)
ck('independent C1 stated, and a present record does not excuse an invalid count','evaluated independently of the count' in r1 and 'evaluated independently of the count' in R or 'whatever the causal row count' in R)
ck('independent C1 table covers count 0 and 2+ with and without the rail record',all(s in R for s in ('| 0 | present |','| 0 | absent |','| 2 or more | present |','| 2 or more | absent |','NOT `UNRECORDED_422`')))
ck('merge: at most ONE EVIDENCE_INCONSISTENT for the two conditions, none when neither holds','AT MOST ONE `EVIDENCE_INCONSISTENT`' in r1 and 'AT MOST ONE `EVIDENCE_INCONSISTENT`' in R and 'none when neither holds' in R)
ck('merge: reasons order CAUSAL_ROW_COUNT then OPERATOR_RESOLVED_COUNT; reason = reasons[0]; counts per reason; count = counts[reason]','`CAUSAL_ROW_COUNT`, `OPERATOR_RESOLVED_COUNT` (the order of the rules' in r1 and '`CAUSAL_ROW_COUNT`, `OPERATOR_RESOLVED_COUNT` (the order of the rules' in R and '`details.reasons[0]`' in R and '`details.counts[details.reason]`' in R)
ck('merge: MR rule unchanged (the MR bullet still says OPERATOR_RESOLVED_COUNT, unchanged)','condition `OPERATOR_RESOLVED_COUNT`, unchanged' in C and 'is unchanged' in R)
ck('evidence_refs: exec_seq of supporting rows, then attempt_id last iff the causal count is 0',"followed by `executor.attempt_id=<attempt_id>` if and only if `details.counts.CAUSAL_ROW_COUNT` is 0" in r1 and 'if and only if `details.counts.CAUSAL_ROW_COUNT` is 0' in R and 'comes last' in R)
ck('evidence_refs: supporting rows by reason (causal rows; non-causal REJECTED rows at count 0; OPERATOR_RESOLVED rows)',all(s in R for s in ('the causal rows','*non-causal REJECTED rows*','the `OPERATOR_RESOLVED` rows of the attempt','`FENCE_DISPOSITION`')) and '*non-causal REJECTED rows* of the attempt' in r1)
ck('evidence_refs: dedup (each distinct exec_seq once) and ascending numeric order',"each distinct `exec_seq` listed once whichever reasons it supports, in ascending numeric order" in r1 and 'each distinct `exec_seq` is listed once, whichever reasons it supports' in R and 'ascending numeric order' in R)
ck('evidence_refs: zero-count semantics (attempt id names the missing evidence, never replaces a row, does not mean no executor rows)','does NOT say that the attempt has no executor rows' in r1 and 'does NOT say that the attempt has no executor rows' in R and 'never replaces a supporting row' in R and 'cited by the attempt reference alone' in R)
f5=next(l for l in CL if l.startswith('`attempts.fence_disposition`'))
ck('FENCE_DISPOSITION: no state change; from_state and to_state equal the state read; outcome in detail; never causal',all(s in f5 for s in ("does not change `attempts.state`","both equal the attempt's `state` as read in that same transaction","recorded separately in `detail`","never a causal row (§11.2), whatever its `to_state`")) and all(s in R for s in ("does not change `attempts.state`","both equal the attempt's `state` as read in that same transaction","recorded separately in `detail`","never a causal row (§11.2), whatever its `to_state`")))
ck('FENCE_DISPOSITION sentence flagged as new normative text, not as a test result','new normative text' in R)

print('-- E. 08: RJ-05 and RJ-08 explicit causal rows')
for i,pref in(('RJ-05','| RJ-05 '),('RJ-08','| RJ-08 ')):
    mine=set(); [mine.update(tok(l)) for l in R.split('\n') if l.startswith(pref)]
    miss=key(tok(crow(i).split(' | ')[2]))-mine
    ck('%s: every "=" token and finding code of the contract EVIDENCE column appears in 08 (missing: %s)'%(i,sorted(miss)),not miss)
ck('RJ-05 and RJ-08 expectations: contract expected column unchanged vs the source registry meaning (finding codes of the expected column all in 08)',codes(crow('RJ-05').split(' | ')[-1])<=codes(R) and codes(crow('RJ-08').split(' | ')[-1])<=codes(R))
ck('08 states that the RJ-05 and RJ-08 expectations are unchanged','expectations unchanged [rc4:OI1]' in R and 'No expected finding of any scenario that exists in RC4-P2 changes' in R)

print('-- F. 08: MRV-32 (eleven bundles), expected findings against the contract row')
cells=crow('MRV-32').split(' | '); ex=cells[3]
parts=re.split(r"(?:(?<=^)|(?<=[.;] ))\((a|b|c|d|e1|e2|f|g1|g2|h|i)\) ",ex)
segs={parts[k]:parts[k+1] for k in range(1,len(parts),2)}
ck('contract MRV-32 expected column has the eleven bundles a b c d e1 e2 f g1 g2 h i',list(segs)==['a','b','c','d','e1','e2','f','g1','g2','h','i'] and 'Eleven bundles' in cells[2])
sec=R[R.index('### MRV-32: eleven bundles'):R.index('## Specification versus execution')]
rows={m.group(1):(m.group(2),m.group(3)) for m in (re.match(r"\| \((\w+)\) \| (.*) \| (.*) \|$",l) for l in sec.split('\n')) if m}
ck('08 has a table row for each of the eleven bundles',list(rows)==list(segs))
for k,v in segs.items():
    miss=tok(v)-tok(rows[k][1])-{'forbidden_findings'}
    ck('MRV-32 (%s): expected-finding tokens of the contract all present in 08 (missing: %s)'%(k,sorted(miss)),not miss)
wide=R[R.index('### FENCE_DISPOSITION clarification'):R.index('## Specification versus execution')]
miss=tok(cells[2])-tok(wide)
ck('MRV-32 evidence tokens of the contract all present in 08 (missing: %s)'%sorted(miss),not miss)
ck('MRV-32 (g1)/(g2): U1, from_state=to_state=REJECTED FENCE_DISPOSITION row, fence RELEASED, observation set up',all(s in sec for s in ('`meta.upstream_mode=U1`','`from_state=REJECTED`, `to_state=REJECTED`','`status=RELEASED`','`fence_disposition=RELEASED`','`detail.fence_observation` carrying the fields of `r1`')))
ck('MRV-32 (g2): evidence_refs [executor.exec_seq=4, executor.attempt_id=A1] and (a) [executor.attempt_id=A1]','`evidence_refs=[executor.exec_seq=4, executor.attempt_id=A1]`' in rows['g2'][1] and '`evidence_refs=[executor.attempt_id=A1]`' in rows['a'][1])
ck('MRV-32 (c): ONE finding, reasons [CAUSAL_ROW_COUNT, OPERATOR_RESOLVED_COUNT], counts 2 and 2','`reasons=[CAUSAL_ROW_COUNT, OPERATOR_RESOLVED_COUNT]`' in rows['c'][1] and '`counts={CAUSAL_ROW_COUNT:2, OPERATOR_RESOLVED_COUNT:2}`' in rows['c'][1] and 'not two' in rows['c'][1])
ck('MRV-32 (h): identified as deliberately malformed executor evidence, not a valid state transition','deliberately malformed executor evidence' in rows['h'][0] and 'not a valid state transition' in rows['h'][0] and '### MRV-32 (h): deliberately malformed executor evidence' in R and 'irrespective of `to_state`' in R)
ck('MRV-32 (h): expectation OPERATOR_RESOLVED_COUNT alone, CAUSAL_ROW_COUNT not listed','`reasons=[OPERATOR_RESOLVED_COUNT]`' in rows['h'][1] and '`CAUSAL_ROW_COUNT` is not listed' in rows['h'][1])
ck('MRV-32 is labelled FIXTURE, NOT EXECUTED, and a specification not a claim that any bundle was run','FIXTURE' in rrow(R,'MRV-32') and 'NOT EXECUTED' in rrow(R,'MRV-32') and 'not a claim that any bundle has been run' in R)

print('-- G. OI-1 marked resolved; history kept; specification versus execution')
ck('08 marks OI-1 as RESOLVED by [rc4:OI1] and no longer calls it unresolved','Issue OI-1: RESOLVED by `[rc4:OI1]`' in R and 'Unresolved issue OI-1' not in R and 'is RESOLVED by `[rc4:OI1]`' in R)
ck('08 no longer says that the contract defines no finding for OI-1','defines no finding for it' not in R and 'the contract defines no finding for' not in R)
ck('09 has Part 3 first, marks OI-1 RESOLVED, keeps Part 2 OI-1 investigation and Part 1 as history',N.index('## Part 3')<N.index('## Part 2')<N.index('## Part 1') and '### OI-1 status: RESOLVED by `[rc4:OI1]`' in N and '### OI-1 [HISTORICAL; resolved by [rc4:OI1], see Part 3]' in N and 'Recommended smallest correction (NOT applied; the contract is unmodified).' in N)
ck('09 records the review points and the comparison of the proposal with the adopted text','### Review points of the OI-1 final proposal and their status' in N and '### How the Part 2 proposal compares with what the contract adopted' in N)
ck('09 states that nothing was executed and that MRV-32 has not been executed','**Nothing was executed.**' in N and '**MRV-32 has not been executed**' in N)
neg=re.compile(r"(?i)\b(not|none|nothing|never|no\b|NOT)")
sent=lambda t:re.split(r"(?<=[.!?])\s+|\n",t)
badexec=[x for t in (R,N) for x in sent(t) if re.search(r"\b(executed|been run|was run|were run)\b",x) and not neg.search(x) and not re.search(r"\bOnly\b|^\| Distinguish",x)]
ck('no sentence of 08 or 09 claims execution without a negation (offenders: %s)'%[b[:60] for b in badexec],not badexec)
ck('no sentence claims a test passed or a scenario was run (08, 09)',not re.search(r"(?i)\b(tests? (passed|pass)|all (tests|scenarios) pass|scenarios? (was|were) run successfully|ran successfully)\b",R+N))
ck('08 and 09: LF only, UTF-8, ends with one newline',all('\r' not in t and t.endswith('\n') and not t.endswith('\n\n') for t in (R,N)))
ck('08 and 09 mention no tag other than the existing ones',set(re.findall(r"\[rc\d:[A-Z0-9]+\]",R+N))<=set(re.findall(r"\[rc\d:[A-Z0-9]+\]",C)))
print('RESULT (companion checks):','ALL PASS' if not bad else 'FAILURES: %s'%bad)
sys.exit(1 if bad else 0)
PY
python3 -I "$CC/companion_checks.py" "$DIR" "$H_FINAL" "$H_REG_SRC" "$H_NOTES_SRC"
ctl () { label="$1"; file="$2"; old="$3"; new="$4"; expect="$5"; T="$(mktemp -d)"
  cp "$DIR/CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md" "$DIR/08_RC4_REGISTRIES.md" "$DIR/09_BUILDER_REVIEW_NOTES.md" "$T/"
  python3 -I - "$T/$file" "$old" "$new" <<'PY2'
import sys; p,o,n=sys.argv[1:4]; s=open(p,encoding='utf-8').read(); assert s.count(o)==1,o; open(p,'w',encoding='utf-8',newline='\n').write(s.replace(o,n))
PY2
  out="$(python3 -I "$CC/companion_checks.py" "$T" "$H_FINAL" "$H_REG_SRC" "$H_NOTES_SRC" 2>&1 || true)"
  if printf '%s\n' "$out" | grep '^FAIL  ' | grep -qF -- "$expect"; then echo "tampered $label refused by the check '$expect', as expected"; else echo "UNEXPECTED: tampered $label was not refused by '$expect'"; exit 1; fi; rm -rf "$T"; }
echo "== NEGATIVE CONTROLS for the companion checks (each tampered copy must be refused by the named check)"
ctl "08 MRV-32 (c) counts" 08_RC4_REGISTRIES.md '`counts={CAUSAL_ROW_COUNT:2, OPERATOR_RESOLVED_COUNT:2}`' '`counts={CAUSAL_ROW_COUNT:2, OPERATOR_RESOLVED_COUNT:3}`' "MRV-32 (c)"
ctl "08 MRV-32 (h) malformed marking" 08_RC4_REGISTRIES.md 'deliberately malformed executor evidence, not a valid state transition' 'an unusual row' "MRV-32 (h): identified as deliberately malformed"
ctl "08 contract hash in the title" 08_RC4_REGISTRIES.md '(synchronized against CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md, SHA-256 `63d6dea9' '(synchronized against CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md, SHA-256 `63d6dea0' "08 title names the final contract"
ctl "08 MRV-32 (g2) evidence_refs order" 08_RC4_REGISTRIES.md '`evidence_refs=[executor.exec_seq=4, executor.attempt_id=A1]`' '`evidence_refs=[executor.attempt_id=A1, executor.exec_seq=4]`' "MRV-32 (g2)"
ctl "08 OI-1 status" 08_RC4_REGISTRIES.md 'Issue OI-1: RESOLVED by' 'Issue OI-1: OPEN, not resolved by' "08 marks OI-1 as RESOLVED"
ctl "09 OI-1 status" 09_BUILDER_REVIEW_NOTES.md '### OI-1 status: RESOLVED by' '### OI-1 status: OPEN, not resolved by' "09 has Part 3 first"
ctl "08 mutant row M09" 08_RC4_REGISTRIES.md 'ATK-04a (credit acked before request)' 'ATK-04b (credit acked before request)' "M01 to M18 rows"
ctl "08 execution claim" 08_RC4_REGISTRIES.md '## Specification versus execution' $'MRV-32 was executed.\n\n## Specification versus execution' "no sentence of 08 or 09 claims execution"
rm -rf "$CC"
echo "== inputs unchanged by this check"
[ "$(hashof "$OI1")" = "$H_OI1" ] && [ "$(hashof "$P2")" = "$H_P2" ] && [ "$(hashof "$RC2")" = "$H_RC2" ] && echo "OI1, RC4-P2 and RC2 unchanged: OK"
echo "== done (documentation and patch-integrity checks only; no scenario, bundle, mutant, evaluator or implementation test was run)"
