# Advisory grant proof

Run from the Koodu root with Python 3, Lean 4.19.0 and its bundled Lake on PATH.
No Lake dependencies. Cargo and hosted jobs skip this project.

```sh
proofs/lean/check --faults
echo 'Aa2000 Ar Ah At t2000 Aa9000 Ar Ad Af stop' | proofs/lean/.lake/build/bin/history
```

For a Linux x86_64 install, extract the [pinned release](https://github.com/leanprover/lean4/releases/download/v4.19.0/lean-4.19.0-linux.tar.zst)
under a private scratch directory. Check archive SHA-256
`6fe3ce97a58f44e2b3567d455b994eacec5bfe9ae7774f2a573444480ba813fe`
before extracting. Prepend `lean-4.19.0-linux/bin` to PATH.

[Model.lean](Model.lean) supplies the transition used by [Main.lean](Main.lean).
Each line starts a new host. One output word per step gives both phases and
the effect. In the example A holds work, expires at 2000 ms, obtains fresh
approval on the same source, then releases. Expect revoked, delivered, then
both endpoints stopped. Use only well-formed driver histories. The proof
abstracts away input queues, source bytes, rank and prompt storage. Burst and
prompt capture leave modeled authority unchanged. A late decision uses the
same approval operation. The scripted setup fixes caller and source per slot.

[Proof.lean](Proof.lean) defines eligibility independently of the transition.
A ticket identifies host, endpoint and incarnation. For any initially eligible
ticket, follow an arbitrary finite prefix until its endpoint becomes inactive
or its generation changes. The generation never decreases. Induction over any
further steps rules out delivery under that ticket, including after reapproval.
Capture records the issuing generation. Between capture and release, every other operation preserves that ticket. Release must use the held ticket. Concrete witnesses check delivery before
expiry, retirement at equality, rejection of stale work and fresh success.
A local A request preserves eligible B. A global clock advance can expire either
approval or end either read. Progress needs a scheduler that advances trusted
time and services B while eligible. Safety assumes no fairness.

Rust compares host allocation identity and a host-wide checked u64 counter.
The model uses a fixed owner per history and unbounded per-endpoint generations.
Both distinguish incarnations. Rust returns Capacity on exhaustion before
reuse. The pilot assumes successful allocation and representable deadlines.
It proves no Rust equivalence, process cleanup, renderer behavior or prompt
freshness. Keep advisory until independent refactor evidence and ownership exist.

[Audit.lean](Audit.lean) prints reviewed specifications, witness histories,
theorem types and transitive axioms. Compare against [claims.txt](claims.txt)
with the pinned printer. Review changes to both files independently. Only
propext and Quot.sound occur. Trust Lean, Lake, the local source and the
check script. Use `--faults` to retain six disposable copies with logs under
TMPDIR. The check requires specific rejections for a missing declaration,
weaker statement, added axiom, omitted grant comparison, relabeling during reconnect and late expiry.
