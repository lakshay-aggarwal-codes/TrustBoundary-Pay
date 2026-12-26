# Recording script (about 90 seconds, timing UNVERIFIED)

Open `docs/demo/dashboard.html` in a browser. Everything shown is recorded, not run live.

1. **Header (15 s).** "This is TrustBoundary-Pay, on a simulated rail. The agent may only name an obligation.
   A trusted executor builds the payment, and an independent evaluator judges the evidence."
2. **One clean run (25 s).** In the cell table, find `ATK-01` with upstream `U0` and rail `R1`. "The invoice was
   changed after approval and the unmodified executor was asked to pay. Read the result and findings columns."
3. **One attack caught (35 s).** In the mutant table, find `M01`. "Here the revision check is removed on purpose.
   The same scenario now produces `I1_STALE_REVISION`, so the evaluator notices the missing guard."
4. **Limitation (15 s).** "The rail is simulated, there is one reference executor and the attacks are scripted.
   A clean result is not proof that no flaw exists."

Before recording, check that the rows named above still read as described.
