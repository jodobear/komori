//! Trusted caller observations. No routing by document-supplied fields.
use komori::{Error, admission::Build, sessions::*};
use serde_json::Value;
use std::{cell::Cell, rc::Rc, time::Duration};

const AUTHOR: &str = "385c3a6ec0b9d57a4330dbd6284989be5bd00e41c535f9ca39b6ae7c521b81cd";
const A: &str = "wss://r1.example/";
const B: &str = "wss://r2.example/";
fn build() -> Build {
    Build::verify(
        include_bytes!("../dev/admission/valid.json"),
        include_bytes!("../dev/admission/index.html"),
    )
    .unwrap()
}
fn event(key: &str) -> Vec<u8> {
    let f: Value =
        serde_json::from_str(include_str!("../dev/headless/signed-fixtures.json")).unwrap();
    serde_json::to_vec(&f[key]).unwrap()
}
fn ms(n: u64) -> Duration {
    Duration::from_millis(n)
}
fn start() -> (Sessions, Rc<Cell<Duration>>) {
    let clock = Rc::new(Cell::new(ms(0)));
    let now = clock.clone();
    (Sessions::with_clock(move || now.get()), clock)
}
fn allow(s: &mut Sessions, p: &Port, source: &str, ttl: u64) -> Grant {
    let prompt = s.prompt(p, source, AUTHOR, ms(ttl)).unwrap();
    s.approve(prompt).unwrap()
}

#[test]
fn obsolete_decisions_never_authorize_a_fresh_prompt() {
    let (mut s, clock) = start();
    let a = s.open(build(), || {}).unwrap();
    for end in ["deny", "suspend", "expiry", "replacement"] {
        let old = s.prompt(&a, A, AUTHOR, ms(100)).unwrap();
        match end {
            "deny" => s.deny(&a).unwrap(),
            "suspend" => s.suspend(&a).unwrap(),
            "expiry" => clock.set(ms(100)),
            _ => (),
        }
        let fresh = s.prompt(&a, B, AUTHOR, ms(200)).unwrap();
        assert_eq!(s.approve(old).err(), Some(Error::Revoked), "{end}");
        let g = s.approve(fresh).unwrap();
        let read = s.begin(&g).unwrap();
        assert_eq!(s.effect(&read).unwrap().source(), B);
        s.deny(&a).unwrap();
        assert_eq!(s.effect(&read).err(), Some(Error::Revoked));
    }
    let old = s.prompt(&a, A, AUTHOR, ms(10)).unwrap();
    clock.set(ms(110));
    assert_eq!(s.approve(old).err(), Some(Error::Revoked));
    s.close(&a).unwrap();
    assert_eq!(s.len(), 0);
}

#[test]
fn retirement_stales_held_and_queued_work_while_sibling_progresses() {
    let (mut s, clock) = start();
    let a = s.open(build(), || {}).unwrap();
    let b = s.open(build(), || {}).unwrap();
    let ga = allow(&mut s, &a, A, 100);
    let gb = allow(&mut s, &b, B, 2000);
    let ra = s.begin(&ga).unwrap();
    let rb = s.begin(&gb).unwrap();
    clock.set(ms(99));
    let held = s.commit(&ra, &event("HIGH_42"), 100).unwrap().unwrap();
    let sibling = s.commit(&rb, &event("OLD_41"), 100).unwrap().unwrap();
    assert!(s.profile(&ga).unwrap().is_some());
    let late = s.prompt(&a, A, AUTHOR, ms(900)).unwrap();
    clock.set(ms(100));
    assert_eq!(s.approve(late).err(), Some(Error::Revoked));
    assert_eq!(s.profile(&ga).err(), Some(Error::Revoked));
    let fresh = allow(&mut s, &a, A, 900);
    assert!(s.profile(&fresh).unwrap().is_none());
    assert_eq!(
        s.commit(&ra, &event("HIGH_42"), 100).err(),
        Some(Error::Revoked)
    );
    assert_eq!(s.deliver(held).err(), Some(Error::Revoked));
    assert_eq!(s.deliver(sibling).unwrap().source, B);
    let now = s.begin(&fresh).unwrap();
    let work = s.commit(&now, &event("OLD_41"), 100).unwrap().unwrap();
    assert_eq!(s.deliver(work).unwrap().source, A);
    assert_eq!(s.profile(&gb).unwrap().unwrap().source, B);
    s.stop();
    assert_eq!(s.len(), 0);
    assert_eq!(s.open(build(), || {}).err(), Some(Error::Stopped));
}

#[test]
fn repeated_replacement_releases_each_port_and_rejects_cross_owner_tokens() {
    let (mut s, _) = start();
    let (mut other, _) = start();
    let sibling = s.open(build(), || {}).unwrap();
    let grant = allow(&mut s, &sibling, B, 900);
    let closed = Rc::new(Cell::new(0));
    for n in 1..=32 {
        let count = closed.clone();
        let port = s.open(build(), move || count.set(count.get() + 1)).unwrap();
        let stale = s.prompt(&port, A, AUTHOR, ms(100)).unwrap();
        assert_eq!(other.close(&port), Err(Error::Revoked));
        assert_eq!(s.len(), 2);
        s.close(&port).unwrap();
        assert_eq!(s.len(), 1);
        assert_eq!(closed.get(), n);
        assert_eq!(s.approve(stale).err(), Some(Error::Revoked));
        assert_eq!(s.close(&port), Err(Error::Revoked));
        assert!(s.profile(&grant).unwrap().is_none());
    }
    s.stop();
    s.stop();
    assert!(s.is_empty());
}

#[test]
fn timeout_at_actual_read_deadline_does_not_extend_approval() {
    let (mut s, clock) = start();
    let p = s.open(build(), || {}).unwrap();
    let g = allow(&mut s, &p, A, 6000);
    clock.set(ms(500));
    let r = s.begin(&g).unwrap();
    assert_eq!(s.begin(&g).err(), Some(Error::Capacity));
    clock.set(ms(5499));
    assert_eq!(s.effect(&r).unwrap().author(), AUTHOR);
    clock.set(ms(5500));
    assert_eq!(s.effect(&r).err(), Some(Error::Timeout));
    clock.set(ms(5499));
    assert_eq!(s.begin(&g).err(), Some(Error::InvalidInput));
    clock.set(ms(6000));
    assert_eq!(s.begin(&g).err(), Some(Error::Revoked));
}

#[test]
fn rejected_actions_sweep_other_grants_and_cancel_before_disconnect() {
    let (mut s, clock) = start();
    let calls = Rc::new(std::cell::RefCell::new(Vec::new()));
    let closed = calls.clone();
    let a = s
        .open(build(), move || closed.borrow_mut().push("close"))
        .unwrap();
    let b = s.open(build(), || {}).unwrap();
    s.close(&b).unwrap();
    let grant = allow(&mut s, &a, A, 10);
    let cancelled = calls.clone();
    let _read = s
        .begin_with_cancel(&grant, move || cancelled.borrow_mut().push("cancel"))
        .unwrap();
    clock.set(ms(10));
    assert_eq!(s.close(&b), Err(Error::Revoked));
    assert_eq!(*calls.borrow(), ["cancel"]);
    s.stop();
    assert_eq!(*calls.borrow(), ["cancel", "close"]);
}

#[test]
fn read_does_not_commit_if_verification_crosses_deadline() {
    let clock = Rc::new(Cell::new(0));
    let now = clock.clone();
    let mut s = Sessions::with_clock(move || {
        let t = now.get();
        now.set(t + 1);
        ms(t)
    });
    let a = s.open(build(), || {}).unwrap();
    let grant = allow(&mut s, &a, A, 100);
    let r = s.begin(&grant).unwrap();
    clock.set(100);
    assert_eq!(
        s.commit(&r, &event("HIGH_42"), 100).err(),
        Some(Error::Revoked)
    );
    assert_eq!(s.profile(&grant).err(), Some(Error::Revoked));
}

#[test]
fn cancellation_and_replacement_do_not_relabel_a_held_result() {
    let (mut s, _) = start();
    let a = s.open(build(), || {}).unwrap();
    let first = allow(&mut s, &a, A, 1000);
    let read = s.begin(&first).unwrap();
    let held = s.commit(&read, &event("HIGH_42"), 100).unwrap().unwrap();
    let earlier = s.prompt(&a, A, AUTHOR, ms(1000)).unwrap();
    let replacement = s.prompt(&a, B, AUTHOR, ms(1000)).unwrap();
    assert_eq!(s.reject(earlier), Err(Error::Revoked));
    let (verified, scope) = s.inspect(&replacement).unwrap();
    assert_eq!(verified.identifier(), "koodu-test");
    assert_eq!(scope.source(), B);
    let grant = s.approve(replacement).unwrap();
    let current = s.begin(&grant).unwrap();
    let fresh = s.commit(&current, &event("HIGH_42"), 100).unwrap().unwrap();
    assert_eq!(s.deliver(held).err(), Some(Error::Revoked));
    assert_eq!(s.profile(&first).err(), Some(Error::Revoked));
    s.finish(current).unwrap();
    let _new_read = s.begin(&grant).unwrap();
    assert_eq!(s.deliver(fresh).err(), Some(Error::Revoked));
    assert_eq!(s.profile(&grant).unwrap().unwrap().source, B);
}

#[test]
fn document_and_read_budgets_bound_live_resources() {
    let (mut s, _) = start();
    let ports: Vec<_> = (0..DOCUMENTS)
        .map(|_| s.open(build(), || {}).unwrap())
        .collect();
    let refused = Rc::new(Cell::new(false));
    let released = refused.clone();
    assert_eq!(
        s.open(build(), move || released.set(true)).err(),
        Some(Error::Capacity)
    );
    assert!(refused.get());
    let g = allow(&mut s, &ports[0], A, 100);
    let r = s.begin(&g).unwrap();
    for _ in 0..8 {
        assert_eq!(
            s.commit(&r, b"invalid", 100).err(),
            Some(Error::InvalidInput)
        );
    }
    assert_eq!(
        s.commit(&r, &event("HIGH_42"), 100).err(),
        Some(Error::Capacity)
    );
    assert_eq!(s.effect(&r).err(), Some(Error::Revoked));
    assert!(s.profile(&g).unwrap().is_none());
    s.stop();
    assert!(s.is_empty());
}
#[test]
fn deny_stales_unanswered_before_another_prompt() {
    let (mut s, _) = start();
    let a = s.open(build(), || {}).unwrap();
    let old = s.prompt(&a, A, AUTHOR, ms(100)).unwrap();
    s.deny(&a).unwrap();
    assert_eq!(s.approve(old).err(), Some(Error::Revoked));
    let _fresh = allow(&mut s, &a, B, 200);
}

#[test]
fn suspend_stales_unanswered_before_another_prompt() {
    let (mut s, _) = start();
    let a = s.open(build(), || {}).unwrap();
    let old = s.prompt(&a, A, AUTHOR, ms(100)).unwrap();
    s.suspend(&a).unwrap();
    assert_eq!(s.approve(old).err(), Some(Error::Revoked));
    let _fresh = allow(&mut s, &a, B, 200);
}

#[test]
fn stale_cross_document_prompt_cannot_accept_live_sibling_or_replacement() {
    let (mut s, _) = start();
    let a = s.open(build(), || {}).unwrap();
    let old = s.prompt(&a, A, AUTHOR, ms(1000)).unwrap();
    let b = s.open(build(), || {}).unwrap();
    let pending_b = s.prompt(&b, B, AUTHOR, ms(1000)).unwrap();
    s.close(&a).unwrap();
    let new_a = s.open(build(), || {}).unwrap();
    let pending_a = s.prompt(&new_a, A, AUTHOR, ms(1000)).unwrap();
    assert_eq!(s.approve(old).err(), Some(Error::Revoked));
    let ga = s.approve(pending_a).unwrap();
    let gb = s.approve(pending_b).unwrap();
    let ra = s.begin(&ga).unwrap();
    let rb = s.begin(&gb).unwrap();
    assert_eq!(s.effect(&ra).unwrap().source(), A);
    assert_eq!(s.effect(&rb).unwrap().source(), B);
}

#[test]
fn cancellation_crossing_deadline_blocks_sibling_effect() {
    for after in [19, 20] {
        let (mut s, clock) = start();
        let a = s.open(build(), || {}).unwrap();
        let b = s.open(build(), || {}).unwrap();
        let ga = allow(&mut s, &a, A, 10);
        let gb = allow(&mut s, &b, B, 20);
        let c = clock.clone();
        let _ra = s.begin_with_cancel(&ga, move || c.set(ms(after))).unwrap();
        let rb = s.begin(&gb).unwrap();
        clock.set(ms(10));
        let result = s.effect(&rb).map(|q| q.source().to_owned());
        assert_eq!(clock.get(), ms(after));
        if after == 19 {
            assert_eq!(result, Ok(B.into()));
        } else {
            assert_eq!(result, Err(Error::Revoked));
        }
    }
}

#[test]
fn replacement_cancellation_crossing_deadline_stales_new_approval() {
    let (mut s, clock) = start();
    let a = s.open(build(), || {}).unwrap();
    let ga = allow(&mut s, &a, A, 100);
    let c = clock.clone();
    let _ra = s.begin_with_cancel(&ga, move || c.set(ms(20))).unwrap();
    let replacement = s.prompt(&a, B, AUTHOR, ms(20)).unwrap();
    let result = s.approve(replacement);
    assert_eq!(clock.get(), ms(20));
    assert_eq!(result.err(), Some(Error::Revoked));
}

#[test]
fn cancellation_crossing_deadline_blocks_held_delivery() {
    for after in [19, 20] {
        let (mut s, clock) = start();
        let a = s.open(build(), || {}).unwrap();
        let b = s.open(build(), || {}).unwrap();
        let ga = allow(&mut s, &a, A, 10);
        let gb = allow(&mut s, &b, B, 20);
        let c = clock.clone();
        let _ra = s.begin_with_cancel(&ga, move || c.set(ms(after))).unwrap();
        let rb = s.begin(&gb).unwrap();
        let delivery = s.commit(&rb, &event("HIGH_42"), 100).unwrap().unwrap();
        clock.set(ms(10));
        let result = s.deliver(delivery);
        assert_eq!(clock.get(), ms(after));
        if after == 19 {
            assert_eq!(result.unwrap().source, B);
        } else {
            assert_eq!(result.err(), Some(Error::Revoked));
        }
    }
}

/// All 24 orderings of replacement, a queued read, held delivery and a sibling.
/// Same signed build and source on reopen. Only the binding distinguishes them.
#[test]
fn replacement_isolates_old_callbacks_in_every_order() {
    let mut histories = 0;
    for replace in 0..4 {
        for queued in 0..4 {
            for held in 0..4 {
                if replace == queued || queued == held || held == replace {
                    continue;
                }
                check_replacement(replace, queued, held);
                histories += 1;
            }
        }
    }
    assert_eq!(histories, 24);
}

fn check_replacement(replace: usize, queued: usize, held: usize) {
    let high = event("HIGH_42");
    let low = event("OLD_41");
    let (mut s, _) = start();
    let events = Rc::new(std::cell::RefCell::new(Vec::new()));
    let trace = |name| {
        let events = Rc::clone(&events);
        move || events.borrow_mut().push(name)
    };
    let a = s.open(build(), trace("close")).unwrap();
    let b = s.open(build(), || {}).unwrap();
    let ga = allow(&mut s, &a, A, 900);
    let gb = allow(&mut s, &b, B, 900);
    let old = s.begin_with_cancel(&ga, trace("cancel")).unwrap();
    let sibling = s.begin(&gb).unwrap();
    let mut ready = s.commit(&old, &high, 100).unwrap();
    let mut fresh = None;
    for step in 0..4 {
        if step == replace {
            s.close(&a).unwrap();
            let next = s.open(build(), trace("fresh close")).unwrap();
            let grant = allow(&mut s, &next, A, 900);
            assert!(s.profile(&grant).unwrap().is_none());
            let read = s.begin(&grant).unwrap();
            let reply = s.commit(&read, &high, 100).unwrap().unwrap();
            fresh = Some((grant, reply));
            assert_eq!(s.close(&a), Err(Error::Revoked));
        } else if step == queued {
            let effect = s.effect(&old).map(|scope| scope.source());
            assert_eq!(
                effect,
                if queued < replace {
                    Ok(A)
                } else {
                    Err(Error::Revoked)
                }
            );
            let committed = s.commit(&old, &low, 100).map(|v| v.is_some());
            assert_eq!(
                committed,
                if queued < replace {
                    Ok(false)
                } else {
                    Err(Error::Revoked)
                }
            );
        } else if step == held {
            let result = s.deliver(ready.take().unwrap()).map(|p| p.source);
            assert_eq!(
                result,
                if held < replace {
                    Ok(A.to_owned())
                } else {
                    Err(Error::Revoked)
                }
            );
        } else {
            let reply = s.commit(&sibling, &low, 100).unwrap().unwrap();
            assert_eq!(s.deliver(reply).unwrap().source, B);
        }
        let expected: &[&str] = if step >= replace {
            &["cancel", "close"]
        } else {
            &[]
        };
        assert_eq!(&**events.borrow(), expected);
    }
    let (grant, reply) = fresh.unwrap();
    assert_eq!(
        s.deliver(reply).unwrap(),
        s.profile(&grant).unwrap().unwrap()
    );
    assert_eq!(s.profile(&gb).unwrap().unwrap().source, B);
    s.stop();
    s.stop();
    assert_eq!(&**events.borrow(), &["cancel", "close", "fresh close"]);
}
