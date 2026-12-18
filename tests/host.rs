use applecider_uzel::{Error, Frame, Host, RECORD_BYTES};
use serde_json::Value;
use std::time::Duration;
fn fixtures() -> Value {
    serde_json::from_str(include_str!("../dev/headless/signed-fixtures.json")).unwrap()
}
fn setup() -> (Host, applecider_uzel::Handle, applecider_uzel::Peer) {
    let f = fixtures();
    let mut host = Host::new(100);
    let (h, peer) = host
        .bind(
            "caller-a",
            "wss://r1.example/",
            f["HIGH_42"]["pubkey"].as_str().unwrap(),
        )
        .unwrap();
    (host, h, peer)
}
fn frame(v: &Value) -> Frame {
    Frame::new(&serde_json::to_vec(v).unwrap()).unwrap()
}
#[test]
fn revoke_cancels_pending_and_rejects_queued_delivery_fresh_sibling_succeeds() {
    let (mut host, a, pa) = setup();
    let f = fixtures();
    let (b, pb) = host
        .bind(
            "caller-b",
            "wss://r2.example/",
            f["HIGH_42"]["pubkey"].as_str().unwrap(),
        )
        .unwrap();
    host.read(&a).unwrap();
    let old = pa.request().unwrap();
    host.read(&b).unwrap();
    let sibling = pb.request().unwrap();
    old.send(frame(&f["HIGH_42"])).unwrap();
    host.turn();
    let queued = host.take_delivery(&a).unwrap().unwrap();
    host.revoke(&a).unwrap();
    let (fresh, pf) = host
        .bind(
            "caller-a",
            "wss://r1.example/",
            f["HIGH_42"]["pubkey"].as_str().unwrap(),
        )
        .unwrap();
    host.read(&fresh).unwrap();
    let new = pf.request().unwrap();
    assert_eq!(host.deliver(queued), Err(Error::Revoked));
    assert_eq!(old.send(frame(&f["STRAY_D_44"])), Err(Error::Revoked));
    assert_eq!(host.read(&a), Err(Error::Revoked));
    for h in [&fresh, &b] {
        let s = host.snapshot(h).unwrap();
        assert!(s.cache.is_empty());
        assert!(s.diagnostics.is_empty());
        assert_eq!(s.revision, 0);
    }
    new.send(frame(&f["OLD_41"])).unwrap();
    sibling.send(frame(&f["OLD_41"])).unwrap();
    host.turn();
    for (h, src) in [(&fresh, "wss://r1.example/"), (&b, "wss://r2.example/")] {
        let d = host.take_delivery(h).unwrap().unwrap();
        host.deliver(d).unwrap();
        let s = host.snapshot(h).unwrap();
        assert_eq!(s.revision, 1);
        assert_eq!(s.cache[0].1, [src]);
        assert_eq!(s.results.len(), 1);
    }
    host.stop();
    host.stop();
    assert_eq!(host.active_grants(), 0);
    assert_eq!(new.send(frame(&f["LOW_42"])), Err(Error::Revoked));
}
#[test]
fn forged_unmatched_then_valid_only_valid_changes_cache() {
    let (mut host, h, p) = setup();
    let f = fixtures();
    host.read(&h).unwrap();
    let r = p.request().unwrap();
    let mut forged = f["HIGH_42"].clone();
    forged["content"] = Value::from("forged");
    let mut badsig = f["HIGH_42"].clone();
    badsig["sig"] = Value::from("0".repeat(128));
    for e in [&forged, &badsig, &f["NOTE_60"]] {
        r.send(frame(e)).unwrap();
    }
    host.turn();
    let before = host.snapshot(&h).unwrap();
    assert_eq!(before.revision, 0);
    assert!(before.cache.is_empty());
    assert_eq!(
        before.diagnostics,
        [Error::InvalidInput, Error::InvalidInput, Error::Unmatched]
    );
    r.send(frame(&f["HIGH_42"])).unwrap();
    host.turn();
    assert_eq!(host.snapshot(&h).unwrap().revision, 1);
}
#[test]
fn overflow_stops_before_success_positive_full_queue_remains_bounded() {
    for overflow in [false, true] {
        let (mut host, h, p) = setup();
        host.read(&h).unwrap();
        let r = p.request().unwrap();
        for _ in 0..16 {
            r.send(Frame::new(b"bad").unwrap()).unwrap();
        }
        if overflow {
            assert_eq!(r.send(Frame::new(b"bad").unwrap()), Err(Error::Capacity));
        }
        host.turn();
        let s = host.snapshot(&h).unwrap();
        if overflow {
            assert_eq!(s.terminal, Some(Error::Capacity));
            assert_eq!(host.read(&h), Err(Error::Capacity));
        } else {
            assert_eq!(s.terminal, None);
            assert_eq!(s.diagnostics.len(), 8);
            host.turn();
            assert_eq!(host.snapshot(&h).unwrap().diagnostics.len(), 16);
        }
        assert!(s.results.is_empty());
        assert!(host.max_turn_inputs <= 8);
    }
}
#[test]
fn control_turn_fairness_deadline_and_binding_admission() {
    let (mut host, a, pa) = setup();
    let f = fixtures();
    let (b, pb) = host
        .bind(
            "caller-b",
            "wss://r2.example/",
            f["HIGH_42"]["pubkey"].as_str().unwrap(),
        )
        .unwrap();
    assert!(matches!(
        host.bind(
            "caller-c",
            "wss://r3.example/",
            f["HIGH_42"]["pubkey"].as_str().unwrap()
        ),
        Err(Error::Capacity)
    ));
    host.read(&a).unwrap();
    assert_eq!(host.read(&a), Err(Error::Capacity));
    let ra = pa.request().unwrap();
    host.read(&b).unwrap();
    let rb = pb.request().unwrap();
    for _ in 0..16 {
        ra.send(Frame::new(b"bad").unwrap()).unwrap();
    }
    rb.send(frame(&f["OLD_41"])).unwrap();
    host.turn();
    host.turn();
    assert_eq!(host.snapshot(&b).unwrap().revision, 1);
    assert_eq!(host.max_turn_inputs, 8);
    host.advance(Duration::from_secs(5)).unwrap();
    assert_eq!(host.snapshot(&a).unwrap().terminal, Some(Error::Timeout));
    assert_eq!(host.read(&a), Err(Error::Timeout));
    assert!(matches!(
        Frame::new(&vec![0; RECORD_BYTES + 1]),
        Err(Error::Capacity)
    ));
    assert!(Frame::new(&vec![0; RECORD_BYTES]).is_ok());
    let (mut other, _, _) = setup();
    assert_eq!(other.read(&b), Err(Error::Revoked));
}
#[test]
fn commit_budget_fails_before_later_delivery() {
    let (mut host, h, p) = setup();
    let f = fixtures();
    host.read(&h).unwrap();
    let r = p.request().unwrap();
    for _ in 0..8 {
        r.send(frame(&f["HIGH_42"])).unwrap();
    }
    host.turn();
    assert_eq!(host.snapshot(&h).unwrap().terminal, None);
    r.send(frame(&f["LOW_42"])).unwrap();
    host.turn();
    assert_eq!(host.snapshot(&h).unwrap().terminal, Some(Error::Capacity));
    assert!(matches!(host.take_delivery(&h), Err(Error::Capacity)));
    assert_eq!(host.callbacks, 0);
}

#[test]
fn same_numeric_id_from_other_host_has_no_authority() {
    let (mut host, a, _) = setup();
    let (mut other, b, _) = setup();
    assert_eq!(host.read(&b), Err(Error::Revoked));
    assert_eq!(other.read(&a), Err(Error::Revoked));
}
#[test]
fn overflow_invalidates_already_queued_delivery_before_next_turn() {
    let (mut host, h, p) = setup();
    let f = fixtures();
    host.read(&h).unwrap();
    let r = p.request().unwrap();
    r.send(frame(&f["HIGH_42"])).unwrap();
    host.turn();
    let d = host.take_delivery(&h).unwrap().unwrap();
    for _ in 0..16 {
        r.send(Frame::new(b"bad").unwrap()).unwrap();
    }
    assert_eq!(r.send(Frame::new(b"bad").unwrap()), Err(Error::Capacity));
    assert_eq!(host.deliver(d), Err(Error::Capacity));
    assert_eq!(host.callbacks, 0);
}

#[test]
fn deadline_overflow_has_no_pending_or_request_boundary_control_times_out() {
    let (mut host, h, p) = setup();
    host.advance(Duration::MAX).unwrap();
    assert_eq!(host.read(&h), Err(Error::Capacity));
    assert!(!host.snapshot(&h).unwrap().pending_read);
    assert!(p.request().is_err(), "overflow must not enqueue a request");
    let (mut host, h, p) = setup();
    host.advance(Duration::MAX - Duration::from_secs(5))
        .unwrap();
    host.read(&h).unwrap();
    let _request = p.request().unwrap();
    host.advance(Duration::MAX - Duration::from_nanos(1))
        .unwrap();
    assert_eq!(host.snapshot(&h).unwrap().terminal, None);
    host.advance(Duration::MAX).unwrap();
    assert_eq!(host.snapshot(&h).unwrap().terminal, Some(Error::Timeout));
}
#[test]
fn disconnected_admission_reports_peer_closed_without_affecting_sibling() {
    let (mut host, a, pa) = setup();
    let f = fixtures();
    let (b, pb) = host
        .bind(
            "caller-b",
            "wss://r2.example/",
            f["HIGH_42"]["pubkey"].as_str().unwrap(),
        )
        .unwrap();
    drop(pa);
    assert_eq!(host.read(&a), Err(Error::PeerClosed));
    assert!(!host.snapshot(&a).unwrap().pending_read);
    assert_eq!(host.snapshot(&a).unwrap().revision, 0);
    host.read(&b).unwrap();
    let r = pb.request().unwrap();
    assert_eq!(host.read(&b), Err(Error::Capacity));
    r.send(frame(&f["OLD_41"])).unwrap();
    host.turn();
    let d = host.take_delivery(&b).unwrap().unwrap();
    host.deliver(d).unwrap();
    assert_eq!(host.snapshot(&b).unwrap().revision, 1);
    assert_eq!(host.snapshot(&b).unwrap().results.len(), 1);
}
