//! Independent public-handle probes. No suspend/reconnect API assumed.
use applecider_uzel::{Error, Frame, Handle, Host, Peer};
use serde_json::{Value, json};
use std::time::Duration;

fn fixtures() -> Value {
    serde_json::from_str(include_str!("../dev/headless/signed-fixtures.json")).unwrap()
}
fn frame(label: &str) -> Frame {
    Frame::new(&serde_json::to_vec(&fixtures()[label]).unwrap()).unwrap()
}
fn bind(host: &mut Host, caller: &str, source: &str) -> (Handle, Peer) {
    host.bind(
        caller,
        source,
        fixtures()["HIGH_42"]["pubkey"].as_str().unwrap(),
    )
    .unwrap()
}
fn state(host: &Host, h: &Handle) -> Value {
    serde_json::to_value(host.snapshot(h).unwrap()).unwrap()
}
fn result(host: &mut Host, h: &Handle, label: &str) {
    let d = host.take_delivery(h).unwrap().unwrap();
    assert_eq!(host.deliver(d).unwrap(), fixtures()[label]["id"]);
}
fn empty(host: &Host, h: &Handle) {
    let s = host.snapshot(h).unwrap();
    assert!(s.cache.is_empty() && s.results.is_empty() && s.diagnostics.is_empty());
    assert_eq!(
        (
            s.revision,
            s.current,
            s.pending_read,
            s.queued_callbacks,
            s.terminal
        ),
        (0, None, false, 0, None)
    );
}

fn inert_mailbox(peer: &Peer) {
    match peer.request() {
        Ok(old) => assert_eq!(old.send(frame("HIGH_42")), Err(Error::Revoked)),
        Err(error) => assert_eq!(error, Error::PeerClosed),
    }
    assert!(matches!(peer.request(), Err(Error::PeerClosed)));
}
fn progressed_a(s: &applecider_uzel::Snapshot) {
    assert_eq!(s.terminal, None);
    assert_eq!(s.revision, 1);
    assert_eq!(s.cache.len(), 1);
    assert_eq!(s.current.as_deref(), fixtures()["HIGH_42"]["id"].as_str());
    assert!(s.results.is_empty() && s.diagnostics.is_empty());
    assert!(s.pending_read);
}

#[test]
fn suspend_by_revoke_discards_queued_held_and_pending_then_explicit_fresh_read() {
    for held in [false, true] {
        let mut host = Host::new(100);
        let (a, pa) = bind(&mut host, "a", "wss://r1.example/");
        let (b, pb) = bind(&mut host, "b", "wss://r2.example/");
        host.read(&a).unwrap();
        host.read(&b).unwrap();
        let ra = pa.request().unwrap();
        let rb = pb.request().unwrap();
        rb.send(frame("OLD_41")).unwrap();
        host.turn();
        result(&mut host, &b, "OLD_41");
        let sibling = state(&host, &b);
        ra.send(frame("HIGH_42")).unwrap();
        host.turn();
        assert_eq!(host.snapshot(&a).unwrap().queued_callbacks, 1);
        let d = held.then(|| host.take_delivery(&a).unwrap().unwrap());
        ra.send(frame("LOW_42")).unwrap(); // Queued input remains old work.
        host.revoke(&a).unwrap(); // Harness host chooses suspend policy.
        assert_eq!(host.read(&a), Err(Error::Revoked));
        assert!(matches!(host.snapshot(&a), Err(Error::Revoked)));
        assert_eq!(ra.send(frame("OLD_41")), Err(Error::Revoked));
        host.turn();
        assert_eq!(state(&host, &b), sibling);

        // Trusted host explicitly approves R3, replacing R1 permission.
        let (fresh, pf) = bind(&mut host, "a", "wss://r3.example/");
        empty(&host, &fresh);
        assert!(pf.request().is_err(), "bind alone must not start demand");
        if let Some(d) = d {
            assert_eq!(host.deliver(d), Err(Error::Revoked));
        }
        assert_eq!(host.callbacks, 1);
        host.read(&fresh).unwrap();
        let rf = pf.request().unwrap();
        assert_eq!(ra.send(frame("HIGH_42")), Err(Error::Revoked));
        rf.send(frame("OLD_41")).unwrap();
        host.turn();
        result(&mut host, &fresh, "OLD_41"); // Lower rank succeeds in fresh store.
        let s = host.snapshot(&fresh).unwrap();
        assert_eq!(s.revision, 1);
        assert_eq!(s.cache.len(), 1);
        assert_eq!(s.cache[0].1, ["wss://r3.example/"]);
        assert_eq!(state(&host, &b), sibling);
        rb.send(frame("HIGH_42")).unwrap();
        host.turn();
        result(&mut host, &b, "HIGH_42");
        assert_eq!(host.callbacks, 3);
        host.stop();
        host.turn();
        assert_eq!(host.callbacks, 3);
        assert_eq!(host.active_grants(), 0);
    }
}

#[test]
fn revoke_before_peer_takes_request_cancels_mailbox_work() {
    let mut host = Host::new(100);
    let (a, pa) = bind(&mut host, "a", "wss://r1.example/");
    host.read(&a).unwrap();
    host.revoke(&a).unwrap();
    inert_mailbox(&pa);
    assert_eq!(host.read(&a), Err(Error::Revoked));
    assert_eq!(host.active_grants(), 0);
    host.turn();
    assert_eq!(host.callbacks, 0);
    // No renewed approval supplied: harness makes no bind/read call.
    // Host has no permission registry or automatic reconnect to test here.
}

#[test]
fn signed_ready_burst_deadline_discards_tail_and_held_callback_sibling_advances() {
    let mut host = Host::new(100);
    let (a, pa) = bind(&mut host, "a", "wss://r1.example/");
    host.read(&a).unwrap();
    let ra = pa.request().unwrap();
    host.advance(Duration::from_secs(1)).unwrap();
    let (b, pb) = bind(&mut host, "b", "wss://r2.example/");
    host.read(&b).unwrap();
    let rb = pb.request().unwrap();
    for _ in 0..15 {
        ra.send(frame("HIGH_42")).unwrap();
    }
    ra.send(frame("LOW_42")).unwrap(); // Distinct tail cannot fit in first legal turn.
    rb.send(frame("OLD_41")).unwrap();
    let checks = host.control_checks;
    host.turn();
    assert!(host.control_checks > checks);
    assert!((1..=8).contains(&host.max_turn_inputs));
    let before = host.snapshot(&a).unwrap();
    progressed_a(&before);

    let held = host.take_delivery(&a).unwrap().unwrap();
    // Explicit virtual clock crosses A's deadline, B's deadline is 6s.
    host.advance(Duration::from_secs(5)).unwrap();
    let after = host.snapshot(&a).unwrap();
    assert_eq!(after.terminal, Some(Error::Timeout));
    assert_eq!(after.revision, before.revision);
    assert_eq!(
        serde_json::to_value(&after.cache).unwrap(),
        serde_json::to_value(&before.cache).unwrap()
    );
    assert_eq!(after.current, before.current);
    assert_eq!(after.diagnostics, before.diagnostics);
    assert!(after.results.is_empty());
    assert!(!after.pending_read);
    assert_eq!(after.queued_callbacks, 0);
    assert_eq!(host.deliver(held), Err(Error::Timeout));
    assert_eq!(ra.send(frame("LOW_42")), Err(Error::Revoked));
    result(&mut host, &b, "OLD_41");
    assert!(host.control_checks - checks >= 2);
    assert_eq!(host.callbacks, 1);
    eprintln!(
        "{}",
        json!({"case":"deadline", "queue_admissions_a":16,"queue_admissions_b":1,"turns":2,"control_checks":host.control_checks-checks,"max_turn_inputs":host.max_turn_inputs,"a_before":before,"a_after":after,"b":host.snapshot(&b).unwrap(),"callbacks":host.callbacks})
    );
}

#[test]
fn signed_ready_burst_cancel_after_one_turn_preserves_sibling_progress() {
    let mut host = Host::new(100);
    let (a, pa) = bind(&mut host, "a", "wss://r1.example/");
    let (b, pb) = bind(&mut host, "b", "wss://r2.example/");
    host.read(&a).unwrap();
    host.read(&b).unwrap();
    let ra = pa.request().unwrap();
    let rb = pb.request().unwrap();
    for _ in 0..15 {
        ra.send(frame("HIGH_42")).unwrap();
    }
    ra.send(frame("LOW_42")).unwrap(); // Distinct tail cannot fit in first legal turn.
    rb.send(frame("OLD_41")).unwrap();
    host.turn();

    let held = host.take_delivery(&a).unwrap().unwrap();
    let before = host.snapshot(&a).unwrap();
    progressed_a(&before);
    host.revoke(&a).unwrap();
    assert_eq!(host.deliver(held), Err(Error::Revoked));
    assert_eq!(ra.send(frame("LOW_42")), Err(Error::Revoked));
    host.turn();
    result(&mut host, &b, "OLD_41");
    assert!(host.control_checks >= 2);
    assert!((1..=8).contains(&host.max_turn_inputs));
    assert_eq!(host.callbacks, 1);
    eprintln!(
        "{}",
        json!({"case":"cancel", "queue_admissions_a":16,"queue_admissions_b":1,"turns":2,"control_checks":host.control_checks,"max_turn_inputs":host.max_turn_inputs,"a_before_revoke":before,"b":host.snapshot(&b).unwrap(),"callbacks":host.callbacks})
    );
}

#[test]
fn stop_is_terminal_with_queued_or_held_callbacks_and_mailbox_requests() {
    for held in [false, true] {
        let mut host = Host::new(100);
        let (a, pa) = bind(&mut host, "a", "wss://r1.example/");
        let (b, pb) = bind(&mut host, "b", "wss://r2.example/");
        host.read(&a).unwrap();
        host.read(&b).unwrap();
        let ra = pa.request().unwrap();
        ra.send(frame("HIGH_42")).unwrap();
        host.turn();
        let d = held.then(|| host.take_delivery(&a).unwrap().unwrap());
        ra.send(frame("LOW_42")).unwrap();
        host.stop();
        host.stop();
        assert_eq!(ra.send(frame("OLD_41")), Err(Error::Revoked));
        inert_mailbox(&pb);
        for h in [&a, &b] {
            assert_eq!(host.read(h), Err(Error::Revoked));
            assert!(matches!(host.snapshot(h), Err(Error::Revoked)));
        }
        if let Some(d) = d {
            assert_eq!(host.deliver(d), Err(Error::Revoked));
        }
        assert!(matches!(
            host.bind(
                "a",
                "wss://r1.example/",
                fixtures()["HIGH_42"]["pubkey"].as_str().unwrap()
            ),
            Err(Error::Stopped)
        ));
        host.turn();
        host.advance(Duration::from_secs(10)).unwrap();
        assert_eq!(host.active_grants(), 0);
        assert_eq!(host.callbacks, 0);
    }
}
