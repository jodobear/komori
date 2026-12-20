# Rust style

Use Rust 2024, the pinned toolchain and rustfmt defaults. Keep unrelated formatting out of the diff.

## Make ownership visible

- Put one policy in one module. The host decides authority. The adapter binds the document. A view renders the decision. Locate equivalent rules by meaning and units before introducing a helper.
- Keep module internals private. Re-export public items deliberately. Prefer concrete types until callers need substitution. Use generics for static choice and trait objects for runtime choice.
- Follow Rust naming. Use verbs for operations, predicates for questions, units on ambiguous numbers. Use `new` for construction and `with_*` for configuration. A fallible constructor may return `Result`. Use `try_*` when distinguishing it from an existing infallible operation.
- Prefer enums over ambiguous flags. Use a newtype when two interchangeable-looking parameters carry different authority. Keep checked values impossible to construct through unchecked public paths.

## API and data

Borrow for inspection with `&str`, slices and `Option<&T>`. Move values into their owner. Use `Arc` for genuinely shared lifetimes. Return an iterator for traversal and an owned snapshot when callers must keep it across updates.

Implement `TryFrom` or `FromStr` where familiar. Use `Default` only for a valid default. Apply `#[must_use]` to lazy operations whose accidental discard loses work. Use `#[non_exhaustive]` for reports that can grow. Keep outcomes exhaustive when every variant needs a distinct caller response.

Keep verification of the original bytes separate from rendering. A verified event alone cannot authorize a document. Include construction, steady work and teardown. Preserve signed fields. Use maintained libraries for verification. Treat decoded input as untrusted until admission checks succeed.

## Async and failure

Keep policy pure with explicit inputs such as time. Release guards before callbacks or await points. Register a response listener before sending. Give every pending operation an owner, an end condition and a cancellation path. Document what happens when the last reader drops. Distinguish coalesced snapshots from ordered changes that can lag.

Prefer safe Rust. For pinning, identify fields that must stay put and test wrapper movement between polls. Use `Option` for ordinary absence and typed `Result` for failure. Preserve useful causes through `Error::source`. Return diagnostics to the host without secrets. Keep machine data on stdout and diagnostics on stderr. Represent an uncertain write explicitly.

## Documentation and tests

Use `//!` for module boundaries and `///` for public effects, ordering, errors, limits, cancellation and panic conditions. Include compiling examples. Keep comments beside non-obvious invariants. Delete remarks that only repeat the expression.

Put pure tests beside their rule and public behavior in integration tests. Use explicit expected values independent of the implementation. A configured timeout test checks configuration. To prove a deadline, observe the pending operation immediately before and at the boundary with controlled time. Keep a silent peer to prevent early completion.

Validate caller-controlled limits at construction. Reserve panics for established invariants or documented programmer errors. An `expect` should name the invariant. Ignore a send failure only when the recipient has gone and no other outcome depends on it. Keep lint exceptions narrow and explain why.
