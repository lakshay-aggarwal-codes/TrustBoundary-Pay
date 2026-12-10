#!/usr/bin/env bash
# FREEZE-NORMALIZATION CHECKS ONLY. Nothing here executes the contract, a scenario, a mutant, an evaluator or any implementation.
# What it proves: contracts/CONTRACT.md (contract-v1) differs from the approved proposal ONLY by (1) the replaced title and status and
# (2) the removal of the temporary correction tags; the original proposal package is unchanged and its own verifier still passes;
# the companions 08 and 09 differ from their synchronized versions only by the documented freeze edits.
# Usage (Ubuntu / WSL2 bash, needs git and python3): bash verify_contract_v1_freeze.sh <dir containing contracts/, proposal_package/, diffs/>
set -euo pipefail
DIR="$(cd -- "${1:-$(dirname -- "${BASH_SOURCE[0]}")}" && pwd)"
PKG="$DIR/proposal_package"; PROP="$PKG/CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md"; V1="$DIR/contracts/CONTRACT.md"
H_PROP=63d6dea9a477243f8633df38f95668c0903eae077c70635b6fc3f41ae62d480a
H_V1=84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59
H_08=600b01b815bca4d1a9cd126c20d71c8adf60dc47fef7a6bef8d146b9afae9b59
H_09=692c5cbe5a1e73129490b717a29bf1286493251a47d1631748bf674495143fd3
H_08_SRC=74693022c1239fb81960cc0fa8cd192e3e22b9efac442de9f86797e8aa81f292
H_09_SRC=717bbb690a77293e7830a63a2071ddf3ce97a595bf4c55f4edd169f5be8264ce
hashof () { sha256sum "$1" | cut -d' ' -f1; }
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT

echo "== 1. pinned hashes (PROPOSAL hash and FROZEN CONTRACT hash are different values)"
[ "$H_PROP" != "$H_V1" ] && echo "proposal hash != frozen contract hash: OK"
[ "$(hashof "$PROP")" = "$H_PROP" ] && echo "PROPOSAL  CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md == $H_PROP: OK" || { echo "ABORT: proposal hash differs"; exit 1; }
[ "$(hashof "$V1")" = "$H_V1" ] && echo "FROZEN    contracts/CONTRACT.md == $H_V1: OK" || { echo "ABORT: frozen contract hash differs"; exit 1; }
[ "$(hashof "$DIR/08_RC4_REGISTRIES.md")" = "$H_08" ] && echo "08_RC4_REGISTRIES.md (frozen-synchronized) == $H_08: OK" || { echo "ABORT: 08 differs"; exit 1; }
[ "$(hashof "$DIR/09_BUILDER_REVIEW_NOTES.md")" = "$H_09" ] && echo "09_BUILDER_REVIEW_NOTES.md (frozen-synchronized) == $H_09: OK" || { echo "ABORT: 09 differs"; exit 1; }
[ "$(hashof "$PKG/08_RC4_REGISTRIES.md")" = "$H_08_SRC" ] && [ "$(hashof "$PKG/09_BUILDER_REVIEW_NOTES.md")" = "$H_09_SRC" ] && echo "proposal_package 08 and 09 are the unchanged synchronized proposal versions: OK" || { echo "ABORT: proposal_package companions differ"; exit 1; }

echo "== 2. freeze manifest SHA256_CONTRACT_V1.txt (sha256sum -c; pins every file of the package except the manifest and the log)"
( cd "$DIR" && sha256sum -c SHA256_CONTRACT_V1.txt )

echo "== 3. ORIGINAL proposal-integrity verifier, rerun unchanged against the unchanged proposal package"
echo "-- 3a. original manifest of the proposal package"
( cd "$PKG" && sha256sum -c SHA256_OI1_FINAL_PROPOSAL.txt )
echo "-- 3b. bash proposal_package/verify_patch_oi1_final.sh proposal_package  (full output follows)"
set +e; bash "$PKG/verify_patch_oi1_final.sh" "$PKG" > "$W/orig.txt" 2>&1; RC=$?; set -e
cat "$W/orig.txt"
NP="$(grep -c '^PASS' "$W/orig.txt" || true)"; NF="$(grep -c '^FAIL' "$W/orig.txt" || true)"
echo "-- 3c. original verifier exit code $RC; PASS lines $NP; FAIL lines $NF"
[ "$RC" = 0 ] && [ "$NF" = 0 ] && grep -q '^RESULT: ALL PASS' "$W/orig.txt" && grep -q '^RESULT (companion checks): ALL PASS' "$W/orig.txt" && grep -q '^== done (documentation and patch-integrity checks only' "$W/orig.txt" && echo "original proposal-integrity verifier: ALL PASS on the unchanged package: OK" || { echo "ABORT: original verifier did not pass"; exit 1; }

cat > "$W/cmpfreeze.py" <<'PY'
import re,sys,collections
P=open(sys.argv[1],encoding='utf-8',newline='').read(); C=open(sys.argv[2],encoding='utf-8',newline='').read(); H_PROP=sys.argv[3]
bad=[]
def ck(n,c,d=''):
    print(('PASS  ' if c else 'FAIL  ')+n+((' ['+d+']') if (d and not c) else ''))
    if not c: bad.append(n)
TAG=re.compile(r'\[rc\d:[A-Z0-9,]+\]'); RUN=re.compile(r'(?:\[rc\d:[A-Z0-9,]+\])+'); LOOSE=re.compile(r'\[rc\d:')
BOLD=re.compile(r'\*\*(?:\[rc\d:[A-Z0-9,]+\])+\*\* ')
PL,CL=P.split('\n'),C.split('\n')
ck('LF only, no BOM',('\r' not in P) and ('\r' not in C) and not C.startswith('\ufeff'))
ck('same final-byte state: one trailing newline in both',P.endswith('\n') and C.endswith('\n') and not P.endswith('\n\n') and not C.endswith('\n\n'))
ck('same number of lines (%d and %d)'%(len(PL),len(CL)),len(PL)==len(CL))
if len(PL)!=len(CL):
    print('RESULT: FAILURES: line count'); sys.exit(1)
# ---- header
H1='# TrustBoundary-Pay \u2014 CONTRACT `contract-v1`'
st=CL[2]
ck('line 1: frozen title, no "release candidate"',CL[0]==H1)
ck('lines 2 and 4 unchanged (blank, ---)',CL[1]==PL[1]=='' and CL[3]==PL[3])
ck('status begins "Status: **FROZEN: `contract-v1`.**"',st.startswith('Status: **FROZEN: `contract-v1`.**'))
ck('status names the proposal file and its hash and calls it the PROPOSAL hash','CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md' in st and H_PROP in st and 'the PROPOSAL hash' in st)
ck('status says the frozen file hash is a different value recorded outside the file','different value' in st and 'SHA256_CONTRACT_V1.txt' in st and 'CONTRACT_V1_FREEZE_RECORD.md' in st)
ck('status: no "not frozen", "release candidate", "contract-v1-rc4", no tag text',not re.search(r'not frozen|release candidate|contract-v1-rc4',st) and not LOOSE.search(st))
ck('status: nothing executed; scenario rows are specifications','Nothing in this contract has been executed' in st and 'every scenario row is a specification' in st)
ck('status keeps the process rules (lead only, CONTRACT_ISSUES, literal text, MUST/MUST NOT)',all(s in st for s in ('Only the lead may change this file (\u00a714)','`handoff/T<n>.md` under `CONTRACT_ISSUES`','continue with the literal text of this contract','Keywords MUST / MUST NOT are normative')))
ck('status states that nothing normative, A3 included, changed','A3 included' in st and 'No normative text' in st)
GITSENT='The Git commit and the Git tag `contract-v1` have NOT yet been created; they must be recorded outside this file after the lead creates them.'
ck('status states explicitly that the Git commit and the Git tag contract-v1 have NOT yet been created and must be recorded outside this file after the lead creates them',st.count(GITSENT)==1)
ck('status does not imply that a Git commit or tag exists (no 40-hex SHA, no "that carry it", no "as are the Git commit", no "has been created")',not re.search(r'\b[0-9a-f]{40}\b',st) and not re.search(r'that carry it|as are the Git commit|(?<!NOT yet )(?<!not yet )(?:has|have) been (?:created|tagged|committed)',st.replace(GITSENT,'')) and 'carries it' not in st)
old3=PL[2]; body=chr(10).join(CL[3:])
codes=lambda t:set(re.findall(r'`([A-Z][A-Z0-9_]{5,})`',t))
miss=sorted(c for c in codes(old3) if c not in C); ck('every code token named in the replaced revision digest still occurs in the frozen file',not miss,','.join(miss))
ids=set(re.findall(r'\b(?:OBS|MRV|RJ|IS)-\d\d[a-z]?\b',old3))|set(re.findall(r'\bM\d\d\b',old3))
miss=sorted(i for i in ids if i not in C); ck('every scenario and mutant ID named in the replaced digest occurs in the frozen file',not miss,','.join(miss))
# ---- per line proof
def rebuild(a):   # independent reconstruction: split at tag runs; drop ONE preceding space (or the bold wrapper); never anything else
    parts=re.split(r'((?:\[rc\d:[A-Z0-9,]+\])+)',a); out=parts[0]
    for k in range(1,len(parts),2):
        nxt=parts[k+1]
        if out.endswith('**') and nxt.startswith('** '): out=out[:-2]+nxt[3:]
        elif out.endswith(' '): out=out[:-1]+nxt
        else: out=out+nxt
    return out
tk=lambda s:re.findall(r'[A-Za-z0-9_]+|[^\sA-Za-z0-9_]',s)
SEG=re.compile(r'((?:\[rc\d:[A-Z0-9,]+\])+)')
def aligns(a,b):
    # Linear-time proof that b is a with ONLY whole tag runs deleted, each together with at most one adjacent space,
    # or with one bold wrapper (** run ** and an optional space). Text pieces between runs must match b exactly.
    parts=SEG.split(a); texts=parts[0::2]; k=len(texts)-1
    states={(0,'')}
    for i,t in enumerate(texts):
        nxt=set()
        for pos,pend in states:
            if not t.startswith(pend): continue
            u=t[len(pend):]
            if i==k:
                if b[pos:]==u: nxt.add((len(b),''))
                continue
            for lo,ro in (('',''),('',' '),(' ',''),(' ',' '),('**','**'),('**','** '),(' **','**'),(' **','** ')):
                if lo and not u.endswith(lo): continue
                v=u[:len(u)-len(lo)] if lo else u
                if b.startswith(v,pos): nxt.add((pos+len(v),ro))
        states=nxt
        if not states: return False
    return (len(b),'') in states
def prove(a,b):
    if not TAG.search(a): return 'changed although the proposal line carries no tag'
    if LOOSE.search(b): return 'tag text remains'
    if not aligns(a,b): return 'not obtained by deleting whole tag runs (with one adjacent space or one bold wrapper) only; or nothing else may change'
    if tk(RUN.sub(' ',BOLD.sub('',a)))!=tk(b): return 'token sequence differs after removing the tags'
    return None
changed=[];fails=[]
for i,(a,b) in enumerate(zip(PL,CL)):
    if i in (0,2): continue
    if a==b:
        if LOOSE.search(a): fails.append((i+1,'unchanged line carries a tag'))
        continue
    changed.append(i+1); w=prove(a,b)
    if w: fails.append((i+1,w))
ck('each changed body line: only whole tag runs (with one adjacent space, or one bold wrapper) deleted; nothing inserted or replaced; token sequence identical',not fails,'; '.join('line %d: %s'%f for f in fails[:5]))
want={i+1 for i,l in enumerate(PL) if i!=2 and TAG.search(l)}
ck('the changed body lines are exactly the proposal lines that carried a tag (%d lines)'%len(want),set(changed)==want)
ck('no tag text of any form remains in the frozen contract',not LOOSE.search(C))
ck('byte-exact independent reconstruction of every body line from the proposal',all(rebuild(a)==b for i,(a,b) in enumerate(zip(PL,CL)) if i not in(0,2)))
ntags=sum(len(TAG.findall(l)) for i,l in enumerate(PL) if i!=2)
print('      body tags removed: %d in %d lines; replaced header lines: 1 and 3'%(ntags,len(changed)))
# ---- semantic fingerprints (modulo tags)
B=lambda L:[l for i,l in enumerate(L) if i not in (0,2)]
PB,CB=B(PL),B(CL)
ck('pipe count of every line identical (no table cell added or lost)',all(a.count('|')==b.count('|') for i,(a,b) in enumerate(zip(PL,CL)) if i not in (0,2)))
ck('backtick count of every line identical (the proposal line with an odd count keeps it: nothing repaired silently)',all(a.count('`')==b.count('`') for i,(a,b) in enumerate(zip(PL,CL)) if i not in (0,2)) and any(l.count('`')%2 for l in CB))
ck('code fence lines identical',[l for l in PL if l.startswith('```')]==[l for l in CL if l.startswith('```')])
hd=lambda L:[tk(RUN.sub(' ',l)) for l in L if l.startswith('#')][1:]
ck('section heading sequence identical (modulo tags)',hd(PL)==hd(CL) and len(hd(CL))>40)
sid=lambda L:re.findall(r'^\| ((?:OBS|MRV|RJ|IS)-\d\d[a-z]?) \|',chr(10).join(L),re.M)
ck('scenario ID sequence identical (%d rows)'%len(sid(CL)),sid(PL)==sid(CL) and len(sid(CL))==72)
mr=lambda L:[tk(RUN.sub(' ',m.group(0))) for m in re.finditer(r'^\| (M\d\d) \|.*$',chr(10).join(L),re.M)]
ck('mutant rows M01..M18 identical modulo tags',mr(PL)==mr(CL) and len(mr(CL))==18)
ck('finding-code and fault-code token set of the body identical (no code added or removed)',codes(chr(10).join(PB))==codes(chr(10).join(CB)))
sx=lambda L:collections.Counter(re.findall(r'\u00a7\d+(?:\.\d+)*',chr(10).join(L)))
ck('multiset of section references identical',sx(PB)==sx(CB))
a3=lambda L:next(l for l in L if l.startswith('- **Assumption A3'))
ck('assumption A3 paragraph identical modulo tags',rebuild(a3(PL))==a3(CL))
rcw=lambda L:collections.Counter(re.findall(r'\brc\d\b',RUN.sub(' ',chr(10).join(L))))
ck('bare "rc2/rc3/rc4" prose mentions in the body unchanged (%d, listed in the freeze record)'%sum(rcw(CB).values()),rcw(PB)==rcw(CB))
ck('the contract-change rule of \u00a714 (lead only, tag contract-v1.N) is untouched',any('Contract changes only by the lead via a new commit tagged `contract-v1.N`' in l for l in CB))
print('RESULT:','ALL PASS' if not bad else 'FAILURES: %s'%bad)
sys.exit(1 if bad else 0)
PY

cat > "$W/tamper.py" <<'PY'
import sys
src,dst,mode=sys.argv[1:4]
L=open(src,encoding='utf-8',newline='').read().split('\n')
def sub(i,o,n):
    assert L[i].count(o)==1,(i,o,L[i].count(o)); L[i]=L[i].replace(o,n)
k=next(i for i,l in enumerate(L) if 'Duplicate POST of a ref (R1/R2):' in l)
if mode=='drop-line': del L[400]
elif mode=='mutant-id': j=next(i for i,l in enumerate(L) if l.startswith('| M07 |')); sub(j,'M07','M77')
elif mode=='re-add-tag': L[99]=L[99]+' [rc4:FC]'
elif mode=='drop-word': sub(k,'Duplicate POST of a ref (R1/R2):','Duplicate POST of a ref:')
elif mode=='status': sub(2,'FROZEN','release candidate')
elif mode=='git-claim': sub(2,'. The Git commit and the Git tag `contract-v1` have NOT yet been created; they must be recorded outside this file after the lead creates them.',', as are the Git commit and the Git tag `contract-v1` that carry it.')
elif mode=='fix-stray-backtick': assert L[358].count('`')==63; x=L[358].index(')`) and sends'); L[358]=L[358][:x+1]+L[358][x+2:]
elif mode=='add-sentence': L[19]=L[19]+' It also says nothing more.'
elif mode=='extra-space': sub(k,'Duplicate POST of a ref','Duplicate  POST of a ref')
elif mode=='must': j=next(i for i,l in enumerate(L) if i>3 and ' MUST ' in l); sub(j,' MUST ',' SHOULD ')
elif mode=='replace-number': sub(k,'Duplicate POST of a ref (R1/R2):','Duplicate POST of a ref (R1/R3):')
else: raise SystemExit('unknown mode')
open(dst,'w',encoding='utf-8',newline='').write('\n'.join(L))
PY

echo "== 4. INDEPENDENT COMPARISON: frozen contract against the approved proposal (permitted freeze-normalization changes only)"
python3 -I "$W/cmpfreeze.py" "$PROP" "$V1" "$H_PROP"

echo "== 5. NEGATIVE CONTROLS of the comparison (each tampered copy of the frozen contract must be refused)"
for mode in drop-line mutant-id re-add-tag drop-word status git-claim fix-stray-backtick add-sentence extra-space must replace-number; do
  python3 -I "$W/tamper.py" "$V1" "$W/t_$mode.md" "$mode"
  if python3 -I "$W/cmpfreeze.py" "$PROP" "$W/t_$mode.md" "$H_PROP" > "$W/t_$mode.out" 2>&1; then echo "UNEXPECTED: tamper '$mode' was accepted"; exit 1
  else echo "tamper '$mode' refused, as expected ($(grep -c '^FAIL' "$W/t_$mode.out") failed check(s); first: $(grep -m1 '^FAIL' "$W/t_$mode.out" | cut -c1-110))"; fi
done

echo "== 6. the recorded diff reproduces the frozen contract from the proposal (git apply, cmp, reverse)"
DF="$DIR/diffs/CONTRACT_PROPOSAL_TO_CONTRACT_V1.diff"
T="$W/g1"; mkdir "$T"; cp "$PROP" "$T/CONTRACT.md"
( cd "$T"; git init -q .
  git apply --check "$DF" && echo "git apply --check: OK"
  git apply "$DF" && echo "git apply: OK"
  cmp CONTRACT.md "$V1" && echo "result byte-identical to contracts/CONTRACT.md"
  git apply -R "$DF" && cmp CONTRACT.md "$PROP" && echo "reverse apply: byte-identical to the proposal" )
T="$W/g2"; mkdir "$T"; cp "$V1" "$T/CONTRACT.md"
( cd "$T"; git init -q .; if git apply --check "$DF" 2>/dev/null; then echo "UNEXPECTED: diff applied to the frozen file itself"; exit 1; else echo "negative control: diff refused on the frozen file itself, as expected"; fi )
T="$W/g3"; mkdir "$T"; cp "$PKG/CONTRACT_RC4_P2_OI1.md" "$T/CONTRACT.md"
( cd "$T"; git init -q .; if git apply --check "$DF" 2>/dev/null; then echo "UNEXPECTED: diff applied to an older base"; exit 1; else echo "negative control: diff refused on the older OI1 base, as expected"; fi )
echo "diff file hash: $(hashof "$DF")"

cat > "$W/comp.py" <<'PY'
import re,sys,hashlib
D=sys.argv[1]; H_PROP,H_V1,H_08,H_09,H_08S,H_09S=sys.argv[2:8]
rd=lambda p:open(p,encoding='utf-8',newline='').read()
R0=rd(D+'/proposal_package/08_RC4_REGISTRIES.md'); N0=rd(D+'/proposal_package/09_BUILDER_REVIEW_NOTES.md')
R1=rd(D+'/08_RC4_REGISTRIES.md'); N1=rd(D+'/09_BUILDER_REVIEW_NOTES.md')
C=rd(D+'/contracts/CONTRACT.md'); P=rd(D+'/proposal_package/CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md')
sha=lambda t:hashlib.sha256(t.encode('utf-8')).hexdigest()
bad=[]
def ck(n,c):
    print(('PASS  ' if c else 'FAIL  ')+n)
    if not c: bad.append(n)
RUN=re.compile(r'(?:\[rc\d:[A-Z0-9,]+\])+')
ck('proposal_package 08 and 09 are the synchronized proposal versions (hashes)',sha(R0)==H_08S and sha(N0)==H_09S)
ck('frozen-synchronized 08 and 09 carry the pinned hashes',sha(R1)==H_08 and sha(N1)==H_09)
ck('08 and 09: LF only, UTF-8, one trailing newline',all('\r' not in t and t.endswith('\n') and not t.endswith('\n\n') for t in (R1,N1)))
# 08: undo the documented edits
t=R1; a=t.index('**Freeze note (`contract-v1`).**'); b=t.index('Status: the contract is frozen as `contract-v1` and nothing in it has been executed.')
t=t[:a]+t[b:]
t=t.replace('Status: the contract is frozen as `contract-v1` and nothing in it has been executed.','Status: the contract is not frozen and nothing in it has been executed.',1)
L=t.split('\n'); i=[k for k,l in enumerate(L) if l.startswith('| Normative (frozen canonical contract')]; assert len(i)==1
assert L[i[0]+1].startswith('| Approved proposal (source of the freeze')
L[i[0]:i[0]+2]=['| Normative (this file is synchronized against it) | `CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md` | `%s` |'%H_PROP]
ck('08 minus the documented freeze edits equals the proposal-package 08 byte for byte (every other line untouched)','\n'.join(L)==R0)
# 09
t=N1; a=t.index('## Part 4:'); b=t.index('## Part 3:'); t=t[:a]+t[b:]
t=t.replace('(contract-v1 frozen after these passes, see Part 4; nothing executed)','(contract NOT frozen; nothing executed)',1)
t=t.replace('At the time of this pass the contract was not frozen; the tag `[rc4:OI1]` was removed at freeze by the lead (Part 4).','The contract is not frozen; the tag `[rc4:OI1]` is removed only at freeze, by the lead.',1)
ck('09 minus Part 4 and the two documented sentence edits equals the proposal-package 09 byte for byte',t==N0)
# identification of the frozen contract and its hash
ck('08 names contracts/CONTRACT.md with the frozen hash, and keeps the proposal hash labelled as the PROPOSAL hash',R1.count(H_V1)==2 and 'contracts/CONTRACT.md' in R1 and R1.count(H_PROP)==R0.count(H_PROP)+1 and 'PROPOSAL hash' in R1)
ck('09 Part 4 names contracts/CONTRACT.md with the frozen hash and the proposal hash labelled PROPOSAL',N1.count(H_V1)==1 and N1.count(H_PROP)==N0.count(H_PROP)+1 and 'the PROPOSAL hash' in N1)
ck('frozen hash and proposal hash are different values',H_V1!=H_PROP)
G09='- The Git commit and the tag `contract-v1` have NOT been created; they will be recorded after the lead creates them (`CONTRACT_V1_FREEZE_RECORD.md` states that neither exists yet).'
p4,p3=N1.index('## Part 4:'),N1.index('## Part 3:')
ck('09 Part 4 states the Git status exactly: the Git commit and the tag contract-v1 have NOT been created and will be recorded after the lead creates them (sentence present once, inside Part 4)',N1.count(G09)==1 and p4<N1.index(G09)<p3)
ck('09 does not contain the old contradictory wording ("that carry the frozen file are recorded in")','that carry the frozen file' not in N1 and 'are recorded in `CONTRACT_V1_FREEZE_RECORD.md`' not in N1)
ck('historical provenance kept: the lineage rows of the earlier files and the proposal row remain in 08','81c58a82861cbeb242395f7396cef574559a62211bc8ab610ed92ec18a3f14f2' in R1 and '0bef5bc76aac10b05781662163e2a4f26f8e70bcba1cddef0301d4bd6fff87a6' in R1)
# agreement with the frozen contract
ids=lambda t:set(re.findall(r'^\| ((?:OBS|MRV|RJ|IS)-\d\d[a-z]?) \|',t,re.M))
ck('08 scenario IDs equal the frozen contract \u00a79.3 IDs (%d)'%len(ids(C)),ids(R1)==ids(C) and len(ids(C))==72)
mrow=lambda t:{m.group(1):m.group(0) for m in re.finditer(r'^\| (M\d\d) \|.*$',t,re.M)}
ck('08 mutant rows M01..M18 present (18) and identical to the proposal-package 08',len(mrow(R1))==18 and mrow(R1)==mrow(R0))
codes=lambda t:set(re.findall(r'`([A-Z][A-Z0-9_]{5,})`',t))
cr=lambda i:next(l for l in C.split('\n') if l.startswith('| %s |'%i))
ck('every finding-code token of the contract rows MRV-32, RJ-05, RJ-08 appears in 08',all(codes(cr(i))<=codes(R1) for i in('MRV-32','RJ-05','RJ-08')))
scope=re.search(r'\*\*Scope\.\*\*.*',C).group(0); aid=re.search(r'(?m)^A reading aid, not part of the matrix:.*$',C).group(0)
ST=re.sub(r' ?(?:\[rc\d:[A-Z0-9,]+\])+','',R1)
ck('08 quotes the \u00a77 scope sentence and the \u00a77.1 reading aid; both equal the frozen text modulo the removed tags',scope in ST and aid in ST)
CLn=C.split('\n'); tr=[l for l in CLn[CLn.index(next(x for x in CLn if x.startswith('### 7.1'))):] if l.startswith('| ') and not l.startswith('| Guarantee') and not l.startswith('|---')][:7]
ck('08 reproduces the 7 rows of the \u00a77.1 table (frozen text)',len(tr)==7 and all(x in ST for x in tr))
# no new execution claim in the added text
add=R1[R1.index('**Freeze note'):R1.index('**None of the scenarios')]+N1[N1.index('## Part 4:'):N1.index('## Part 3:')]
sent=re.split(r'(?<=[.!?])\s+|\n',add)
bad_s=[s for s in sent if re.search(r'\b(was|were|has been|have been|had been)\s+(executed|run|tested)\b',s) and not re.search(r'(?i)\b(not|no|nothing|never|none)\b',s)]
ck('added freeze text makes no claim that anything was executed, run or tested (offenders: %s)'%[s[:50] for s in bad_s],not bad_s)
ck('added freeze text states that nothing was executed','Nothing was executed' in N1 and 'nothing in it has been executed' in R1)
print('RESULT (companions):','ALL PASS' if not bad else 'FAILURES: %s'%bad)
sys.exit(1 if bad else 0)
PY
echo "== 7. companions 08 and 09: only the documented freeze edits, frozen contract and its hash identified, history kept"
python3 -I "$W/comp.py" "$DIR" "$H_PROP" "$H_V1" "$H_08" "$H_09" "$H_08_SRC" "$H_09_SRC"
for pair in "08_RC4_REGISTRIES.md:08_PROPOSAL_SYNC_TO_V1_FREEZE.diff" "09_BUILDER_REVIEW_NOTES.md:09_PROPOSAL_SYNC_TO_V1_FREEZE.diff"; do f="${pair%%:*}"; d="$DIR/diffs/${pair##*:}"
  T="$W/c_$f"; mkdir "$T"; cp "$PKG/$f" "$T/$f"
  ( cd "$T"; git init -q .; git apply --check "$d" && git apply "$d" && cmp "$f" "$DIR/$f" && echo "$f: recorded diff reproduces the frozen-synchronized file from the proposal-package file: OK" ); done
echo "== 7b. negative controls for the companion checks (each tampered copy must be refused)"
for ctl in "08_RC4_REGISTRIES.md|$H_V1|${H_V1%?}0|frozen hash in 08" "09_BUILDER_REVIEW_NOTES.md|the PROPOSAL hash|the final hash|PROPOSAL label in 09" "08_RC4_REGISTRIES.md|NOT-PRESENT-ANYWHERE|x|appended extra line" ; do
  IFS='|' read -r f o n label <<< "$ctl"; T="$W/n_$f"; rm -rf "$T"; mkdir -p "$T/contracts" "$T/proposal_package"
  cp "$DIR/08_RC4_REGISTRIES.md" "$DIR/09_BUILDER_REVIEW_NOTES.md" "$T/"; cp "$V1" "$T/contracts/"; cp "$PKG"/*.md "$T/proposal_package/"
  python3 -I - "$T/$f" "$o" "$n" <<'PY2'
import sys; p,o,n=sys.argv[1:4]; s=open(p,encoding='utf-8',newline='').read()
if s.count(o)==0: s=s+'\nTAMPER LINE\n'
else: s=s.replace(o,n,1)
open(p,'w',encoding='utf-8',newline='').write(s)
PY2
  if python3 -I "$W/comp.py" "$T" "$H_PROP" "$H_V1" "$H_08" "$H_09" "$H_08_SRC" "$H_09_SRC" > "$W/n.out" 2>&1; then echo "UNEXPECTED: tampered $label accepted"; exit 1; else echo "tampered $label refused, as expected ($(grep -c '^FAIL' "$W/n.out") failed check(s))"; fi; done

OLD09='- The Git commit and the tag `contract-v1` that carry the frozen file are recorded in `CONTRACT_V1_FREEZE_RECORD.md`, not here.'
NEW09='- The Git commit and the tag `contract-v1` have NOT been created; they will be recorded after the lead creates them (`CONTRACT_V1_FREEZE_RECORD.md` states that neither exists yet).'
T="$W/n_09git"; rm -rf "$T"; mkdir -p "$T/contracts" "$T/proposal_package"
cp "$DIR/08_RC4_REGISTRIES.md" "$DIR/09_BUILDER_REVIEW_NOTES.md" "$T/"; cp "$V1" "$T/contracts/"; cp "$PKG"/*.md "$T/proposal_package/"
python3 -I - "$T/09_BUILDER_REVIEW_NOTES.md" "$NEW09" "$OLD09" <<'PY3'
import sys; p,o,n=sys.argv[1:4]; s=open(p,encoding='utf-8',newline='').read()
assert s.count(o)==1; open(p,'w',encoding='utf-8',newline='').write(s.replace(o,n))
PY3
if python3 -I "$W/comp.py" "$T" "$H_PROP" "$H_V1" "$H_08" "$H_09" "$H_08_SRC" "$H_09_SRC" > "$W/n.out" 2>&1; then echo "UNEXPECTED: old contradictory Git wording in 09 accepted"; exit 1
elif grep -q '^FAIL  09 Part 4 states the Git status exactly' "$W/n.out" && grep -q '^FAIL  09 does not contain the old contradictory wording' "$W/n.out"; then echo "tampered 09 old Git wording (commit and tag claimed as recorded) refused by both Git-status checks, as expected ($(grep -c '^FAIL' "$W/n.out") failed check(s))"
else echo "UNEXPECTED: old wording in 09 refused, but not by the Git-status checks"; exit 1; fi
echo "== 8. freeze record: both hashes distinguished, no invented commit or tag"
python3 -I - "$DIR/CONTRACT_V1_FREEZE_RECORD.md" "$H_PROP" "$H_V1" "$H_08" "$H_09" <<'PY'
import re,sys
t=open(sys.argv[1],encoding='utf-8').read(); H_PROP,H_V1,H_08,H_09=sys.argv[2:6]
bad=[]
def ck(n,c):
    print(('PASS  ' if c else 'FAIL  ')+n)
    if not c: bad.append(n)
ck('record carries the frozen contract hash, the proposal hash, and the hashes of the updated 08 and 09',all(h in t for h in (H_V1,H_PROP,H_08,H_09)))
ck('record labels them: "FROZEN CONTRACT hash" and "PROPOSAL hash"','FROZEN CONTRACT hash' in t and 'PROPOSAL hash' in t)
ck('record contains no 40-hex string (no Git commit SHA invented)',not re.search(r'\b[0-9a-f]{40}\b',t))
ck('record states: no repository available, commit NOT created, tag contract-v1 NOT created','No Git repository was available' in t and 'Git commit: NOT CREATED' in t and 'Git tag `contract-v1`: NOT CREATED' in t)
ck('record states that nothing was executed','No scenario, mutant, evaluator or implementation test was executed' in t)
ck('record lists the unresolved issues and states the P0/P1 verdict','## 7. Unresolved issues' in t and 'P0: none found' in t and 'P1: none found' in t)
print('RESULT (record):','ALL PASS' if not bad else 'FAILURES: %s'%bad); sys.exit(1 if bad else 0)
PY

echo "== 9. Git repository state (informational; nothing is created or invented)"
if git -C "$DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "inside a Git work tree: $(git -C "$DIR" rev-parse --show-toplevel)"
  if git -C "$DIR" rev-parse -q --verify refs/tags/contract-v1 >/dev/null; then
    TAGC="$(git -C "$DIR" rev-parse 'contract-v1^{commit}')"; echo "tag contract-v1 exists, commit $TAGC"
    BL="$(git -C "$DIR" show "contract-v1:contracts/CONTRACT.md" | sha256sum | cut -d' ' -f1)"
    [ "$BL" = "$H_V1" ] && echo "contracts/CONTRACT.md at contract-v1 == $H_V1: OK" || { echo "FAIL: tagged blob hash $BL differs"; exit 1; }
  else echo "no tag contract-v1 in this repository: not created, not claimed"; fi
else echo "no Git repository at the package directory: no commit and no tag were created or claimed"; fi

echo "== 10. inputs unchanged by this check"
[ "$(hashof "$PROP")" = "$H_PROP" ] && [ "$(hashof "$V1")" = "$H_V1" ] && echo "proposal and frozen contract unchanged: OK"
echo "== done (freeze-normalization and documentation checks only; no scenario, bundle, mutant, evaluator or implementation test was run)"
