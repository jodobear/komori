use applecider_uzel::lifecycle::{CallerCommand, Coordinator, Decision};
use applecider_uzel::{Error, Frame};

fn allow() -> Decision {
    Decision::Allow {
        source: "wss://r1.example/".into(),
        author: "aa".repeat(32),
    }
}
#[test]
fn permission_and_terminal_lifecycle() {
    let mut host = Coordinator::new(100);
    let a = host.register("a").unwrap();
    assert!(matches!(
        host.command(&a, CallerCommand::Reconnect),
        Err(Error::Revoked)
    ));
    host.decide(&a, allow()).unwrap();
    assert_eq!(host.active_grants(), 0);
    let peer = host.command(&a, CallerCommand::Reconnect).unwrap().unwrap();
    let old = peer.request().unwrap();
    assert!(
        host.command(&a, CallerCommand::Reconnect)
            .unwrap()
            .is_none()
    );
    assert_eq!(host.decide(&a, allow()), Err(Error::Revoked));
    host.decide(&a, Decision::Deny).unwrap();
    assert!(host.approval(&a).unwrap().is_none());
    assert_eq!(old.send(Frame::new(b"{}").unwrap()), Err(Error::Revoked));
    assert!(matches!(
        host.command(&a, CallerCommand::Reconnect),
        Err(Error::Revoked)
    ));
    host.decide(&a, allow()).unwrap();
    host.command(&a, CallerCommand::Reconnect).unwrap();
    host.suspend(&a).unwrap();
    assert!(host.approval(&a).unwrap().is_none());
    assert!(matches!(
        host.command(&a, CallerCommand::Reconnect),
        Err(Error::Revoked)
    ));
    host.command(&a, CallerCommand::Close).unwrap();
    host.command(&a, CallerCommand::Close).unwrap();
    assert_eq!(host.decide(&a, allow()), Err(Error::Revoked));
    let b = host.register("b").unwrap();
    host.stop();
    host.stop();
    assert_eq!(host.decide(&b, allow()), Err(Error::Stopped));
    assert!(matches!(
        host.command(&b, CallerCommand::Reconnect),
        Err(Error::Stopped)
    ));
    assert_eq!(host.active_grants(), 0);
}
#[test]
fn endpoint_owner_is_checked() {
    let mut first = Coordinator::new(100);
    let foreign = first.register("a").unwrap();
    let mut second = Coordinator::new(100);
    second.register("b").unwrap();
    assert_eq!(second.decide(&foreign, allow()), Err(Error::Revoked));
    assert!(matches!(
        second.command(&foreign, CallerCommand::Close),
        Err(Error::Revoked)
    ));
    assert_eq!(second.suspend(&foreign), Err(Error::Revoked));
}

fn signed_frame(label: &str) -> Frame {
    let fixtures: serde_json::Value =
        serde_json::from_str(include_str!("../dev/headless/signed-fixtures.json")).unwrap();
    Frame::new(&serde_json::to_vec(&fixtures[label]).unwrap()).unwrap()
}
fn signed_allow(source: &str) -> Decision {
    let fixtures: serde_json::Value =
        serde_json::from_str(include_str!("../dev/headless/signed-fixtures.json")).unwrap();
    Decision::Allow {
        source: source.into(),
        author: fixtures["HIGH_42"]["pubkey"].as_str().unwrap().into(),
    }
}
fn clock_state(
    host: &Coordinator,
    endpoint: &applecider_uzel::lifecycle::Endpoint,
) -> serde_json::Value {
    serde_json::to_value(host.snapshot(endpoint).unwrap()).unwrap()
}

#[test]
fn coordinator_clock_silent_read_expires_at_five_seconds() {
    use std::time::Duration;
    let mut host = Coordinator::new(100);
    let a = host.register("a").unwrap();
    host.decide(&a, allow()).unwrap();
    let peer = host.command(&a, CallerCommand::Reconnect).unwrap().unwrap();
    let request = peer.request().unwrap(); // Retained sender stays silent and live.
    host.advance(Duration::from_secs(5) - Duration::from_nanos(1))
        .unwrap();
    for _ in 0..20 {
        host.turn();
    }
    let before = host.snapshot(&a).unwrap().unwrap();
    assert!(before.pending_read);
    assert_eq!(before.terminal, None);
    assert_eq!(host.advance(Duration::ZERO), Err(Error::InvalidInput));
    assert_eq!(
        clock_state(&host, &a),
        serde_json::to_value(before).unwrap()
    );
    host.advance(Duration::from_secs(5)).unwrap();
    let expired = host.snapshot(&a).unwrap().unwrap();
    assert_eq!(expired.terminal, Some(Error::Timeout));
    assert!(!expired.pending_read);
    assert!(
        expired.cache.is_empty() && expired.results.is_empty() && expired.diagnostics.is_empty()
    );
    assert_eq!(
        request.send(Frame::new(b"{}").unwrap()),
        Err(Error::Revoked)
    );
    assert_eq!(host.active_grants(), 1); // Terminal snapshot retained until explicit cleanup.
    assert!(
        host.command(&a, CallerCommand::Reconnect)
            .unwrap()
            .is_none()
    );
    host.suspend(&a).unwrap();
    assert_eq!(host.active_grants(), 0);
    host.stop();
}

#[test]
fn coordinator_clock_timeout_suppresses_work_preserves_sibling_and_recovers() {
    use std::time::Duration;
    for held in [false, true] {
        let mut host = Coordinator::new(100);
        let a = host.register("a").unwrap();
        let b = host.register("b").unwrap();
        host.decide(&a, signed_allow("wss://r1.example/")).unwrap();
        let pa = host.command(&a, CallerCommand::Reconnect).unwrap().unwrap();
        let ra = pa.request().unwrap();
        ra.send(signed_frame("HIGH_42")).unwrap();
        host.advance(Duration::from_secs(1)).unwrap(); // Also pumps a real input turn.
        let progressed = host.snapshot(&a).unwrap().unwrap();
        assert_eq!(progressed.revision, 1);
        assert_eq!(progressed.queued_callbacks, 1);
        let delivery = if held {
            host.take_delivery(&a).unwrap()
        } else {
            None
        };
        host.decide(&b, signed_allow("wss://r2.example/")).unwrap();
        let pb = host.command(&b, CallerCommand::Reconnect).unwrap().unwrap();
        let rb = pb.request().unwrap(); // B deadline is now 6 seconds.
        host.advance(Duration::from_secs(5) - Duration::from_nanos(1))
            .unwrap();
        let a_before = host.snapshot(&a).unwrap().unwrap();
        let b_before = clock_state(&host, &b);
        ra.send(signed_frame("LOW_42")).unwrap(); // Queued input must lose to timeout.
        assert_eq!(
            host.advance(Duration::from_secs(4)),
            Err(Error::InvalidInput)
        );
        assert_eq!(
            clock_state(&host, &a),
            serde_json::to_value(&a_before).unwrap()
        );
        host.advance(Duration::from_secs(5)).unwrap();
        let after = host.snapshot(&a).unwrap().unwrap();
        assert_eq!(after.terminal, Some(Error::Timeout));
        assert!(!after.pending_read);
        assert_eq!(after.queued_callbacks, 0);
        assert_eq!(after.revision, a_before.revision);
        assert_eq!(
            serde_json::to_value(&after.cache).unwrap(),
            serde_json::to_value(&a_before.cache).unwrap()
        );
        assert_eq!(after.current, a_before.current);
        assert_eq!(after.diagnostics, a_before.diagnostics);
        assert!(after.results.is_empty());
        assert_eq!(clock_state(&host, &b), b_before);
        if let Some(delivery) = delivery {
            assert_eq!(host.deliver(delivery), Err(Error::Timeout));
        }
        assert!(matches!(host.take_delivery(&a), Err(Error::Timeout)));
        assert_eq!(ra.send(signed_frame("LOW_42")), Err(Error::Revoked));
        rb.send(signed_frame("OLD_41")).unwrap();
        host.advance(Duration::from_secs(5)).unwrap(); // Equal time valid, pumps sibling.
        let delivery = host.take_delivery(&b).unwrap().unwrap();
        host.deliver(delivery).unwrap();
        let sibling = clock_state(&host, &b);
        assert_eq!(host.snapshot(&b).unwrap().unwrap().results.len(), 1);
        assert!(
            host.command(&a, CallerCommand::Reconnect)
                .unwrap()
                .is_none()
        );
        assert_eq!(
            host.decide(&a, signed_allow("wss://r3.example/")),
            Err(Error::Revoked)
        );
        host.suspend(&a).unwrap();
        assert!(host.approval(&a).unwrap().is_none());
        assert!(matches!(
            host.command(&a, CallerCommand::Reconnect),
            Err(Error::Revoked)
        ));
        host.decide(&a, signed_allow("wss://r3.example/")).unwrap();
        let fresh = host
            .command(&a, CallerCommand::Reconnect)
            .unwrap()
            .unwrap()
            .request()
            .unwrap();
        let empty = host.snapshot(&a).unwrap().unwrap();
        assert_eq!(empty.revision, 0);
        assert!(empty.cache.is_empty() && empty.results.is_empty() && empty.diagnostics.is_empty());
        fresh.send(signed_frame("OLD_41")).unwrap();
        host.advance(Duration::from_secs(5)).unwrap();
        let delivery = host.take_delivery(&a).unwrap().unwrap();
        host.deliver(delivery).unwrap();
        assert_eq!(host.snapshot(&a).unwrap().unwrap().revision, 1);
        assert_eq!(clock_state(&host, &b), sibling);
        host.advance(Duration::from_secs(6)).unwrap();
        assert_eq!(
            host.snapshot(&b).unwrap().unwrap().terminal,
            Some(Error::Timeout)
        );
        assert!(host.snapshot(&a).unwrap().unwrap().pending_read); // New deadline is 10s.
        host.advance(Duration::from_secs(10)).unwrap();
        assert_eq!(
            host.snapshot(&a).unwrap().unwrap().terminal,
            Some(Error::Timeout)
        );
        assert_eq!(fresh.send(signed_frame("HIGH_42")), Err(Error::Revoked));
        host.stop();
        assert_eq!(host.active_grants(), 0);
    }
}

use applecider_uzel::lifecycle::{Endpoint, Phase};
fn approval_pair(h: &Coordinator, e: &Endpoint) -> Option<(String, String)> {
    h.approval(e)
        .unwrap()
        .map(|a| (a.source.clone(), a.author.clone()))
}
fn invalid_case(author: &str, source: &str, replacement: bool) {
    let mut h = Coordinator::new(100);
    let a = h.register("a").unwrap();
    let b = h.register("b").unwrap();
    h.decide(&b, signed_allow("wss://r2.example/")).unwrap();
    let pb = h.command(&b, CallerCommand::Reconnect).unwrap().unwrap();
    let rb = pb.request().unwrap();
    assert_eq!(pb.request().err(), Some(Error::PeerClosed));
    if replacement {
        h.decide(&a, allow()).unwrap();
    }
    let before = approval_pair(&h, &a);
    let phase = h.phase(&a).unwrap();
    let sibling = clock_state(&h, &b);
    let result = h.decide(
        &a,
        Decision::Allow {
            source: source.into(),
            author: author.into(),
        },
    );
    assert_eq!(result, Err(Error::InvalidBinding));
    assert_eq!(approval_pair(&h, &a), before);
    assert_eq!(h.phase(&a).unwrap(), phase);
    // Check rejection, authority and sibling state before reconnecting.
    assert_eq!(h.active_grants(), 1);
    assert!(h.snapshot(&a).unwrap().is_none());
    assert_eq!(clock_state(&h, &b), sibling);
    assert_eq!(pb.request().err(), Some(Error::PeerClosed));
    let reconnect = h.command(&a, CallerCommand::Reconnect);
    if replacement {
        let p = reconnect.unwrap().unwrap();
        let _r = p.request().unwrap();
        assert_eq!(p.request().err(), Some(Error::PeerClosed));
        assert_eq!(h.active_grants(), 2);
    } else {
        assert!(matches!(reconnect, Err(Error::Revoked)));
        assert_eq!(h.active_grants(), 1);
    }
    rb.send(signed_frame("HIGH_42")).unwrap();
    h.turn();
    let d = h.take_delivery(&b).unwrap().unwrap();
    h.deliver(d).unwrap();
    assert_eq!(h.snapshot(&b).unwrap().unwrap().results.len(), 1);
    assert_eq!(h.phase(&b).unwrap(), Phase::Active);
}
#[test]
fn approval_rejects_nonhex_fresh() {
    invalid_case(&"z".repeat(64), "wss://r1.example/", false)
}
#[test]
fn approval_rejects_nonhex_replacement() {
    invalid_case(&"z".repeat(64), "wss://r1.example/", true)
}
#[test]
fn approval_rejects_uppercase_fresh() {
    invalid_case(&"A".repeat(64), "wss://r1.example/", false)
}
#[test]
fn approval_rejects_uppercase_replacement() {
    invalid_case(&"A".repeat(64), "wss://r1.example/", true)
}
#[test]
fn approval_rejects_wrong_length_and_source() {
    for replacement in [false, true] {
        for author in ["a".repeat(63), "a".repeat(65)] {
            invalid_case(&author, "wss://r1.example/", replacement)
        }
        invalid_case(&"a".repeat(64), "invalid source", replacement);
    }
}
#[test]
fn approval_lowercase_phase_deny_suspend_reconnect() {
    let mut h = Coordinator::new(100);
    let a = h.register("a").unwrap();
    assert_eq!(h.phase(&a).unwrap(), Phase::Waiting);
    h.decide(&a, allow()).unwrap();
    assert_eq!(h.phase(&a).unwrap(), Phase::Approved);
    assert_eq!(h.active_grants(), 0);
    assert!(h.snapshot(&a).unwrap().is_none());
    assert_eq!(
        approval_pair(&h, &a),
        Some(("wss://r1.example/".into(), "a".repeat(64)))
    );
    let p = h.command(&a, CallerCommand::Reconnect).unwrap().unwrap();
    let old = p.request().unwrap();
    assert_eq!(p.request().err(), Some(Error::PeerClosed));
    assert_eq!(h.phase(&a).unwrap(), Phase::Active);
    let before = approval_pair(&h, &a);
    assert_eq!(
        h.decide(
            &a,
            Decision::Allow {
                source: "wss://other.example/".into(),
                author: "z".repeat(64)
            }
        ),
        Err(Error::Revoked)
    );
    assert_eq!(approval_pair(&h, &a), before);
    assert_eq!(h.active_grants(), 1);
    h.decide(&a, Decision::Deny).unwrap();
    assert_eq!(h.phase(&a).unwrap(), Phase::Denied);
    assert_eq!(old.send(Frame::new(b"{}").unwrap()), Err(Error::Revoked));
    assert_eq!(h.active_grants(), 0);
    h.decide(&a, allow()).unwrap();
    let p = h.command(&a, CallerCommand::Reconnect).unwrap().unwrap();
    let old = p.request().unwrap();
    h.suspend(&a).unwrap();
    assert_eq!(h.phase(&a).unwrap(), Phase::Suspended);
    assert!(approval_pair(&h, &a).is_none());
    assert_eq!(old.send(Frame::new(b"{}").unwrap()), Err(Error::Revoked));
    assert_eq!(h.active_grants(), 0);
    assert!(matches!(
        h.command(&a, CallerCommand::Reconnect),
        Err(Error::Revoked)
    ));
    h.decide(&a, allow()).unwrap();
    let p = h.command(&a, CallerCommand::Reconnect).unwrap().unwrap();
    let _fresh = p.request().unwrap();
    assert_eq!(h.phase(&a).unwrap(), Phase::Active);
    assert_eq!(h.active_grants(), 1);
}

fn source_allow(source: String) -> Decision {
    Decision::Allow {
        source,
        author: "aa".repeat(32),
    }
}

#[test]
fn within_canonical_limit() {
    let mut h = Coordinator::new(100);
    let ep = h.register("alice").unwrap();
    let src = format!("wss://a?{}", "x".repeat(247));
    assert_eq!(src.len(), 255);
    h.decide(&ep, source_allow(src)).unwrap();
    assert_eq!(h.approval(&ep).unwrap().unwrap().source.len(), 256);
    assert!(h.command(&ep, CallerCommand::Reconnect).unwrap().is_some());
    assert_eq!(h.active_grants(), 1);
}
#[test]
fn reject_oversize_canonical_source_without_replacing_approval() {
    let mut h = Coordinator::new(100);
    let ep = h.register("alice").unwrap();
    h.decide(&ep, source_allow("wss://before.example/".into()))
        .unwrap();
    let src = format!("wss://a?{}", "x".repeat(248));
    assert_eq!(src.len(), 256);
    let result = h.decide(&ep, source_allow(src));
    assert_eq!(result, Err(Error::InvalidBinding));
    let current = h.approval(&ep).unwrap().unwrap().source.clone();
    assert_eq!(h.phase(&ep).unwrap(), Phase::Approved);
    assert_eq!(h.active_grants(), 0);
    let connect = h
        .command(&ep, CallerCommand::Reconnect)
        .map(|p| p.is_some());
    assert_eq!(current, "wss://before.example/");
    assert_eq!(connect, Ok(true));
}

#[test]
fn approval_rejects_source_bounds_fresh_and_replacement() {
    for replacement in [false, true] {
        // Normalization adds a slash before the query.
        invalid_case(
            &"a".repeat(64),
            &format!("wss://a?{}", "x".repeat(248)),
            replacement,
        );
        // Normalization removes the default port, but raw input is still bounded.
        invalid_case(
            &"a".repeat(64),
            &format!("wss://a:443/?{}", "x".repeat(244)),
            replacement,
        );
    }
}

#[test]
fn approval_expiry_boundary_cancels_old_work_and_preserves_sibling() {
    use std::time::Duration;
    let f: serde_json::Value =
        serde_json::from_str(include_str!("../dev/headless/signed-fixtures.json")).unwrap();
    let author = f["HIGH_42"]["pubkey"].as_str().unwrap();
    for held in [false, true] {
        let mut h = Coordinator::new(100);
        let a = h.register("a").unwrap();
        let b = h.register("b").unwrap();
        h.approve_until(&a, "wss://r1.example/", author, Duration::from_secs(1))
            .unwrap();
        h.decide(&b, signed_allow("wss://r2.example/")).unwrap();
        let pa = h.command(&a, CallerCommand::Reconnect).unwrap().unwrap();
        let ra = pa.request().unwrap();
        let pb = h.command(&b, CallerCommand::Reconnect).unwrap().unwrap();
        let rb = pb.request().unwrap();
        rb.send(signed_frame("OLD_41")).unwrap();
        rb.send(signed_frame("NOTE_60")).unwrap();
        ra.send(signed_frame("HIGH_42")).unwrap();
        h.turn();
        let d = h.take_delivery(&b).unwrap().unwrap();
        h.deliver(d).unwrap();
        let sibling = serde_json::json!({"results":[f["OLD_41"]["id"]],"cache":[[f["OLD_41"],["wss://r2.example/"]]],"current":f["OLD_41"]["id"],"revision":1,"diagnostics":["Unmatched"],"source":"wss://r2.example/","caller":"b","pending_read":true,"queued_callbacks":0,"terminal":null});
        assert_eq!(clock_state(&h, &b), sibling);
        let stale = if held {
            h.take_delivery(&a).unwrap()
        } else {
            None
        };
        ra.send(signed_frame("LOW_42")).unwrap();
        h.turn();
        h.advance(Duration::from_millis(999)).unwrap();
        let before = h.snapshot(&a).unwrap().unwrap();
        assert_eq!(before.revision, 2);
        assert!(before.pending_read);
        assert_eq!(before.queued_callbacks, if held { 1 } else { 2 });
        assert_eq!(before.terminal, None);
        // Queue the newer eligible input only after the pre-boundary turn.
        ra.send(signed_frame("STRAY_D_44")).unwrap();
        assert!(h.approval(&a).unwrap().is_some());
        assert_eq!(
            h.approve_until(&a, "wss://r1.example/", author, Duration::from_secs(10)),
            Err(Error::Revoked)
        );
        h.advance(Duration::from_secs(1)).unwrap();
        assert!(h.approval(&a).unwrap().is_none());
        assert_eq!(
            serde_json::to_value(h.phase(&a).unwrap()).unwrap(),
            "expired"
        );
        assert!(h.snapshot(&a).unwrap().is_none());
        assert!(matches!(
            h.command(&a, CallerCommand::Reconnect),
            Err(Error::Revoked)
        ));
        assert_eq!(clock_state(&h, &b), sibling);
        h.decide(&a, signed_allow("wss://r1.example/")).unwrap();
        let fresh = h.command(&a, CallerCommand::Reconnect).unwrap().unwrap();
        let rf = fresh.request().unwrap();
        if let Some(d) = stale {
            assert_eq!(h.deliver(d), Err(Error::Revoked));
        }
        assert_eq!(ra.send(signed_frame("HIGH_42")), Err(Error::Revoked));
        h.turn();
        let empty = serde_json::json!({"results":[],"cache":[],"current":null,"revision":0,"diagnostics":[],"source":"wss://r1.example/","caller":"a","pending_read":true,"queued_callbacks":0,"terminal":null});
        assert_eq!(clock_state(&h, &a), empty);
        assert_eq!(clock_state(&h, &b), sibling);
        rf.send(signed_frame("OLD_41")).unwrap();
        h.turn();
        let d = h.take_delivery(&a).unwrap().unwrap();
        h.deliver(d).unwrap();
        let fresh_expected = serde_json::json!({"results":[f["OLD_41"]["id"]],"cache":[[f["OLD_41"],["wss://r1.example/"]]],"current":f["OLD_41"]["id"],"revision":1,"diagnostics":[],"source":"wss://r1.example/","caller":"a","pending_read":true,"queued_callbacks":0,"terminal":null});
        assert_eq!(clock_state(&h, &a), fresh_expected);
        assert_eq!(clock_state(&h, &b), sibling);
        rb.send(signed_frame("HIGH_42")).unwrap();
        h.turn();
        let d = h.take_delivery(&b).unwrap().unwrap();
        h.deliver(d).unwrap();
        assert_eq!(
            clock_state(&h, &b),
            serde_json::json!({"results":[f["OLD_41"]["id"],f["HIGH_42"]["id"]],"cache":[[f["HIGH_42"],["wss://r2.example/"]],[f["OLD_41"],["wss://r2.example/"]]],"current":f["HIGH_42"]["id"],"revision":2,"diagnostics":["Unmatched"],"source":"wss://r2.example/","caller":"b","pending_read":true,"queued_callbacks":0,"terminal":null})
        );
        assert_eq!(clock_state(&h, &a), fresh_expected);
        h.stop();
        assert_eq!(h.active_grants(), 0);
        assert_eq!(rf.send(signed_frame("HIGH_42")), Err(Error::Revoked));
        assert_eq!(rb.send(signed_frame("HIGH_42")), Err(Error::Revoked));
    }
}

#[test]
fn approval_expiry_without_demand_and_rejected_deadlines() {
    use std::time::Duration;
    let mut h = Coordinator::new(100);
    let a = h.register("a").unwrap();
    h.approve_until(
        &a,
        "wss://r1.example/",
        &"aa".repeat(32),
        Duration::from_secs(1),
    )
    .unwrap();
    h.advance(Duration::from_secs(1)).unwrap();
    assert!(h.approval(&a).unwrap().is_none());
    assert_eq!(h.active_grants(), 0);
    assert!(matches!(
        h.command(&a, CallerCommand::Reconnect),
        Err(Error::Revoked)
    ));
    assert_eq!(
        h.approve_until(
            &a,
            "wss://r1.example/",
            &"aa".repeat(32),
            Duration::from_secs(1)
        ),
        Err(Error::InvalidBinding)
    );
    assert_eq!(h.advance(Duration::ZERO), Err(Error::InvalidInput));
}

#[test]
fn approval_expiry_replacement_and_cancellation_preserve_existing_policy() {
    use std::time::Duration;
    let mut h = Coordinator::new(100);
    let a = h.register("a").unwrap();
    let author = "aa".repeat(32);
    h.approve_until(&a, "wss://r1.example/", &author, Duration::from_secs(1))
        .unwrap();
    assert_eq!(
        h.approve_until(&a, "invalid", &author, Duration::from_secs(9)),
        Err(Error::InvalidBinding)
    );
    h.advance(Duration::from_secs(1)).unwrap();
    assert!(h.approval(&a).unwrap().is_none());
    h.approve_until(&a, "wss://r1.example/", &author, Duration::from_secs(2))
        .unwrap();
    h.decide(&a, allow()).unwrap();
    h.advance(Duration::from_secs(2)).unwrap();
    assert!(h.approval(&a).unwrap().is_some()); // Explicit unbounded replacement clears old lease.
    for cancel in [0, 1, 2] {
        let mut h = Coordinator::new(100);
        let a = h.register("a").unwrap();
        h.approve_until(&a, "wss://r1.example/", &author, Duration::from_secs(1))
            .unwrap();
        match cancel {
            0 => h.decide(&a, Decision::Deny).unwrap(),
            1 => h.suspend(&a).unwrap(),
            _ => {
                h.command(&a, CallerCommand::Close).unwrap();
            }
        }
        let phase = h.phase(&a).unwrap();
        h.advance(Duration::from_secs(1)).unwrap();
        assert_eq!(h.phase(&a).unwrap(), phase);
    }
}

#[test]
fn approval_expiry_later_than_read_timeout_retires_terminal_grant() {
    use std::time::Duration;
    let mut h = Coordinator::new(100);
    let a = h.register("a").unwrap();
    h.approve_until(
        &a,
        "wss://r1.example/",
        &"aa".repeat(32),
        Duration::from_secs(6),
    )
    .unwrap();
    let peer = h.command(&a, CallerCommand::Reconnect).unwrap().unwrap();
    let request = peer.request().unwrap();
    h.advance(Duration::from_secs(5)).unwrap();
    assert_eq!(
        h.phase(&a).unwrap(),
        applecider_uzel::lifecycle::Phase::TimedOut
    );
    assert!(h.approval(&a).unwrap().is_some());
    assert_eq!(
        h.snapshot(&a).unwrap().unwrap().terminal,
        Some(Error::Timeout)
    );
    h.advance(Duration::from_secs(6) - Duration::from_nanos(1))
        .unwrap();
    assert!(h.approval(&a).unwrap().is_some());
    h.advance(Duration::from_secs(6)).unwrap();
    assert_eq!(
        h.phase(&a).unwrap(),
        applecider_uzel::lifecycle::Phase::Expired
    );
    assert!(h.approval(&a).unwrap().is_none());
    assert!(h.snapshot(&a).unwrap().is_none());
    assert_eq!(
        request.send(Frame::new(b"bad").unwrap()),
        Err(Error::Revoked)
    );
    assert!(matches!(
        h.command(&a, CallerCommand::Reconnect),
        Err(Error::Revoked)
    ));
}

#[test]
fn approval_expiry_late_first_reconnect_does_not_extend_permission() {
    use std::time::Duration;
    let mut h = Coordinator::new(100);
    let a = h.register("a").unwrap();
    h.approve_until(
        &a,
        "wss://r1.example/",
        &"aa".repeat(32),
        Duration::from_secs(1),
    )
    .unwrap();
    h.advance(Duration::from_millis(999)).unwrap();
    let peer = h.command(&a, CallerCommand::Reconnect).unwrap().unwrap();
    let request = peer.request().unwrap();
    assert!(h.command(&a, CallerCommand::Reconnect).unwrap().is_none());
    h.advance(Duration::from_secs(1)).unwrap();
    assert!(h.approval(&a).unwrap().is_none());
    assert!(h.snapshot(&a).unwrap().is_none());
    assert_eq!(
        request.send(Frame::new(b"bad").unwrap()),
        Err(Error::Revoked)
    );
}
