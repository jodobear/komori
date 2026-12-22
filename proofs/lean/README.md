# Advisory Lean proofs

Run from the Komori root with Python 3, Lean 4.19.0 and its bundled Lake on PATH.
No Lake dependencies. Cargo and hosted jobs skip this project.

```sh
proofs/lean/check --faults
echo 'Aa2000 Ar Ah At t2000 Aa9000 Ar Ad Af stop' | proofs/lean/.lake/build/bin/history
```

For a Linux x86_64 install, extract the [pinned release](https://github.com/leanprover/lean4/releases/download/v4.19.0/lean-4.19.0-linux.tar.zst)
under a private scratch directory. Check archive SHA-256
`6fe3ce97a58f44e2b3567d455b994eacec5bfe9ae7774f2a573444480ba813fe`
before extracting. Prepend `lean-4.19.0-linux/bin` to PATH.

## Grant retirement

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

## Containment order

[Containment.lean](Containment.lean) models one host and one document slot.
Each input requests an effect. Only an accepted request counts. Induction
over finite histories proves that launch needs an earlier accepted report of
verified policy installation for that generation. First author execution
needs that launch. The host accepts a callback only after the first script
runs in the same generation. A guessed future tag cannot establish any of
these prerequisites.

Failed installation, retirement, reload and renderer loss each advance the
generation and clear the phase. No later history can restore an old callback
or accept a delayed verification for a retired generation. After any such
loss, the next generation can verify, launch, run its first script and accept
a callback. Progress still needs those inputs.

The host serializes decisions, binds each callback to its original generation
and reports loss before any further effect. Generations never wrap or repeat.
A verified report means the host established enforcement for that document.
All author execution must pass through the modeled gate. These assumptions
need independent evidence. Lean cannot establish WebKit enforcement, detect
unreported execution or loss, prove child cleanup or establish adapter
equivalence. The grant history executable covers grants only.

## Observed children

[Runtime.lean](Runtime.lean) applies one rule at hello, load, incoming port
traffic and deferred release. A detected child retires the current slot before
delivery. No later history can release work held under that generation. Fresh
installation can make progress. Absent and incomplete installation retire the
slot. The model assumes truthful current-slot observations, immutable callback
tags and serialized decisions. Site names identify where a host must sample.
The model cannot show that the adapter sampled, detect unobserved children
or prove installation and teardown in WebKit.

## Audit and controls

[Audit.lean](Audit.lean), [ContainmentAudit.lean](ContainmentAudit.lean) and [RuntimeAudit.lean](RuntimeAudit.lean)
print specifications, witness histories, theorem types and transitive axioms.
The check compares exact output against [11 grant claims](claims.txt),
[11 containment claims](containment.txt) and [14 runtime claims](runtime.txt). Review any change independently.
Only propext and Quot.sound occur. Trust Lean, Lake, local source and the check
script.

Use `--faults` to retain 6 grant, 8 containment and 13 runtime faults with logs under TMPDIR.
All suites must reject a missing declaration, a weaker statement and an
added assumption.
Grant controls also omit the grant comparison, relabel during reconnect and
expire late. Containment controls allow launch before install, run a script
before launch, accept a callback before the first script, reuse a generation or
skip the tag check. Runtime controls skip each site, refuse without retiring,
deliver before retirement, relabel held work, accept absent or incomplete
installation and deny fresh delivery. Each behavior change must fail its named assertion.
