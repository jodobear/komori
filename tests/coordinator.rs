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
