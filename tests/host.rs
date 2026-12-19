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

#[test]
fn conflicting_ranks_are_source_and_revision_isolated() {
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
    host.read(&b).unwrap();
    let ra = pa.request().unwrap();
    let rb = pb.request().unwrap();
    ra.send(frame(&f["HIGH_42"])).unwrap();
    host.turn();
    let empty = host.snapshot(&b).unwrap();
    assert!(empty.cache.is_empty() && empty.results.is_empty() && empty.diagnostics.is_empty());
    assert_eq!(empty.revision, 0);
    rb.send(frame(&f["OLD_41"])).unwrap();
    host.turn();
    for (h, label, source) in [
        (&a, "HIGH_42", "wss://r1.example/"),
        (&b, "OLD_41", "wss://r2.example/"),
    ] {
        let d = host.take_delivery(h).unwrap().unwrap();
        assert_eq!(host.deliver(d).unwrap(), f[label]["id"].as_str().unwrap());
        let s = host.snapshot(h).unwrap();
        assert_eq!(s.current.as_deref(), f[label]["id"].as_str());
        assert_eq!(s.revision, 1);
        assert_eq!(s.cache.len(), 1);
        assert_eq!(s.cache[0].1, [source]);
        assert_eq!(s.cache[0].0.id, f[label]["id"].as_str().unwrap());
        assert_eq!(s.results, [f[label]["id"].as_str().unwrap()]);
        assert!(s.diagnostics.is_empty());
        assert_eq!(s.terminal, None);
    }
}

#[test]
fn retention_loss_invalidates_held_and_queued_sibling_and_fresh_continue() {
    for label in ["OLD_41", "LOW_42"] {
        for hold in [false, true] {
            let f = fixtures();
            let author = f["HIGH_42"]["pubkey"].as_str().unwrap();
            let mut host = Host::new(100);
            let (a, pa) = host
                .bind_with_event_budget("caller-a", "wss://r1.example/", author, 1)
                .unwrap();
            let (b, pb) = host.bind("caller-b", "wss://r2.example/", author).unwrap();
            host.read(&a).unwrap();
            host.read(&b).unwrap();
            let ra = pa.request().unwrap();
            let rb = pb.request().unwrap();
            ra.send(frame(&f["HIGH_42"])).unwrap();
            host.turn();
            eprintln!(
                "retention before label={label} held={hold} request_id={} snapshot={}",
                ra.id,
                serde_json::to_string(&host.snapshot(&a).unwrap()).unwrap()
            );
            let held = if hold {
                host.take_delivery(&a).unwrap()
            } else {
                None
            };
            ra.send(frame(&f[label])).unwrap();
            host.turn();
            let s = host.snapshot(&a).unwrap();
            eprintln!(
                "retention label={label} held={hold} snapshot={}",
                serde_json::to_string(&s).unwrap()
            );
            assert_eq!(s.terminal, Some(Error::HistoryLost));
            assert_eq!(s.revision, if label == "OLD_41" { 1 } else { 2 });
            assert_eq!(s.cache.len(), 1);
            assert_eq!(
                s.current.as_deref(),
                f[if label == "OLD_41" { "HIGH_42" } else { label }]["id"].as_str()
            );
            assert_eq!(s.queued_callbacks, 0);
            assert!(!s.pending_read);
            assert!(s.results.is_empty());
            if let Some(d) = held {
                let id = d.event_id().to_owned();
                let result = host.deliver(d);
                eprintln!(
                    "held release id={id} result={result:?} callbacks={}",
                    host.callbacks
                );
                assert_eq!(result, Err(Error::HistoryLost));
            }
            assert!(matches!(host.take_delivery(&a), Err(Error::HistoryLost)));
            assert_eq!(host.read(&a), Err(Error::HistoryLost));
            let late = ra.send(frame(&f["OLD_41"]));
            eprintln!(
                "old-profile replay request_id={} result={late:?} callbacks={}",
                ra.id, host.callbacks
            );
            assert_eq!(late, Err(Error::Revoked));
            rb.send(frame(&f["OLD_41"])).unwrap();
            host.turn();
            let d = host.take_delivery(&b).unwrap().unwrap();
            host.deliver(d).unwrap();
            assert_eq!(host.snapshot(&b).unwrap().revision, 1);
            host.revoke(&a).unwrap();
            let (fresh, pf) = host
                .bind_with_event_budget("caller-a", "wss://r1.example/", author, 1)
                .unwrap();
            let s = host.snapshot(&fresh).unwrap();
            assert!(s.cache.is_empty() && s.results.is_empty() && s.diagnostics.is_empty());
            assert_eq!(s.current, None);
            assert_eq!(s.revision, 0);
            host.read(&fresh).unwrap();
            let rf = pf.request().unwrap();
            rf.send(frame(&f["OLD_41"])).unwrap();
            host.turn();
            let d = host.take_delivery(&fresh).unwrap().unwrap();
            assert_eq!(
                host.deliver(d).unwrap(),
                f["OLD_41"]["id"].as_str().unwrap()
            );
            assert_eq!(host.snapshot(&fresh).unwrap().revision, 1);
            eprintln!(
                "retention final sibling={} fresh={} callbacks={}",
                serde_json::to_string(&host.snapshot(&b).unwrap()).unwrap(),
                serde_json::to_string(&host.snapshot(&fresh).unwrap()).unwrap(),
                host.callbacks
            );
            assert_eq!(host.callbacks, 2);
        }
    }
}

#[test]
fn retention_budget_default_positive_and_invalid_admission() {
    let f = fixtures();
    let author = f["HIGH_42"]["pubkey"].as_str().unwrap();
    let mut host = Host::new(100);
    for budget in [0, 9, usize::MAX] {
        assert!(matches!(
            host.bind_with_event_budget("a", "wss://r1.example/", author, budget),
            Err(Error::Capacity)
        ));
        assert_eq!(host.active_grants(), 0);
    }
    let (a, pa) = host.bind("a", "wss://r1.example/", author).unwrap();
    host.read(&a).unwrap();
    let ra = pa.request().unwrap();
    for label in ["HIGH_42", "OLD_41"] {
        ra.send(frame(&f[label])).unwrap();
        host.turn();
    }
    let s = host.snapshot(&a).unwrap();
    assert_eq!(s.terminal, None);
    assert_eq!(s.revision, 2);
    assert_eq!(s.cache.len(), 2);
    assert_eq!(s.current.as_deref(), f["HIGH_42"]["id"].as_str());
    let d = host.take_delivery(&a).unwrap().unwrap();
    host.deliver(d).unwrap();
}

#[test]
fn retention_loss_preserves_populated_sibling_history() {
    let f = fixtures();
    let author = f["HIGH_42"]["pubkey"].as_str().unwrap();
    let old = f["OLD_41"]["id"].as_str().unwrap();
    let high = f["HIGH_42"]["id"].as_str().unwrap();
    let mut host = Host::new(100);
    let (a, pa) = host
        .bind_with_event_budget("caller-a", "wss://r1.example/", author, 1)
        .unwrap();
    let (b, pb) = host.bind("caller-b", "wss://r2.example/", author).unwrap();
    host.read(&a).unwrap();
    host.read(&b).unwrap();
    let ra = pa.request().unwrap();
    let rb = pb.request().unwrap();

    // B owns a rank and delivered callback before A changes anything.
    rb.send(frame(&f["OLD_41"])).unwrap();
    host.turn();
    let d = host.take_delivery(&b).unwrap().unwrap();
    assert_eq!(host.deliver(d).unwrap(), old);
    let b_expected = serde_json::json!({
        "results": [old], "cache": [[f["OLD_41"], ["wss://r2.example/"]]],
        "current": old, "revision": 1, "diagnostics": [],
        "source": "wss://r2.example/", "caller": "caller-b",
        "pending_read": true, "queued_callbacks": 0, "terminal": null
    });
    let unchanged_b = |host: &Host| {
        assert_eq!(
            serde_json::to_value(host.snapshot(&b).unwrap()).unwrap(),
            b_expected
        );
        assert_eq!(host.callbacks, 1);
    };
    unchanged_b(&host);

    ra.send(Frame::new(b"bad").unwrap()).unwrap();
    host.turn();
    assert_eq!(
        host.snapshot(&a).unwrap().diagnostics,
        [Error::InvalidInput]
    );
    unchanged_b(&host);
    ra.send(frame(&f["HIGH_42"])).unwrap();
    host.turn();
    let stale = host.take_delivery(&a).unwrap().unwrap();
    assert_eq!(stale.event_id(), high);
    unchanged_b(&host);

    // Equal-time LOW_42 evicts HIGH_42 at budget 1, stopping A only.
    ra.send(frame(&f["LOW_42"])).unwrap();
    host.turn();
    let lost = host.snapshot(&a).unwrap();
    assert_eq!(lost.terminal, Some(Error::HistoryLost));
    assert_eq!(lost.revision, 2);
    assert_eq!(lost.current.as_deref(), f["LOW_42"]["id"].as_str());
    assert_eq!(
        serde_json::to_value(&lost.cache).unwrap(),
        serde_json::json!([[f["LOW_42"], ["wss://r1.example/"]]])
    );
    assert_eq!(lost.diagnostics, [Error::InvalidInput]);
    assert!(!lost.pending_read);
    assert_eq!(lost.queued_callbacks, 0);
    assert!(lost.results.is_empty());
    unchanged_b(&host);
    assert_eq!(host.deliver(stale), Err(Error::HistoryLost));
    assert_eq!(ra.send(frame(&f["OLD_41"])), Err(Error::Revoked));
    unchanged_b(&host);

    host.revoke(&a).unwrap();
    let (fresh, pf) = host
        .bind_with_event_budget("caller-a", "wss://r1.example/", author, 1)
        .unwrap();
    assert_eq!(
        serde_json::to_value(host.snapshot(&fresh).unwrap()).unwrap(),
        serde_json::json!({
            "results": [], "cache": [], "current": null, "revision": 0,
            "diagnostics": [], "source": "wss://r1.example/", "caller": "caller-a",
            "pending_read": false, "queued_callbacks": 0, "terminal": null
        })
    );
    unchanged_b(&host);
    host.read(&fresh).unwrap();
    let rf = pf.request().unwrap();
    rf.send(frame(&f["OLD_41"])).unwrap();
    host.turn();
    // A2's fresh ingestion must not rewrite B's prior state either.
    unchanged_b(&host);
    let d = host.take_delivery(&fresh).unwrap().unwrap();
    assert_eq!(host.deliver(d).unwrap(), old);
    assert_eq!(host.snapshot(&fresh).unwrap().revision, 1);

    rb.send(frame(&f["HIGH_42"])).unwrap();
    host.turn();
    let d = host.take_delivery(&b).unwrap().unwrap();
    assert_eq!(host.deliver(d).unwrap(), high);
    let mut progressed = b_expected;
    progressed["current"] = Value::from(high);
    progressed["revision"] = Value::from(2);
    progressed["results"] = serde_json::json!([old, high]);
    let mut cache = vec![
        serde_json::json!([f["OLD_41"], ["wss://r2.example/"]]),
        serde_json::json!([f["HIGH_42"], ["wss://r2.example/"]]),
    ];
    cache.sort_by(|a, b| a[0]["id"].as_str().cmp(&b[0]["id"].as_str()));
    progressed["cache"] = Value::from(cache);
    assert_eq!(
        serde_json::to_value(host.snapshot(&b).unwrap()).unwrap(),
        progressed
    );
    assert_eq!(host.callbacks, 3);
    host.stop();
    host.turn();
    assert_eq!(host.active_grants(), 0);
    assert_eq!(host.read(&b), Err(Error::Revoked));
    assert_eq!(host.read(&fresh), Err(Error::Revoked));
    assert_eq!(rb.send(frame(&f["OLD_41"])), Err(Error::Revoked));
    assert_eq!(rf.send(frame(&f["HIGH_42"])), Err(Error::Revoked));
    assert_eq!(host.callbacks, 3);
}

#[test]
fn binding_validates_author_and_source_before_admission() {
    let mut host = Host::new(100);
    let author = "a".repeat(64);
    for bad in [
        "z".repeat(64),
        "A".repeat(64),
        "a".repeat(63),
        "a".repeat(65),
    ] {
        assert!(matches!(
            host.bind("a", "wss://r1.example/", &bad),
            Err(Error::InvalidBinding)
        ));
        assert_eq!(host.active_grants(), 0);
    }
    for source in [
        "invalid source".into(),
        format!("wss://a?{}", "x".repeat(248)),
        format!("wss://a:443/?{}", "x".repeat(244)),
    ] {
        assert!(matches!(
            host.bind("a", &source, &author),
            Err(Error::InvalidBinding)
        ));
        assert_eq!(host.active_grants(), 0);
    }
    let (handle, peer) = host
        .bind("a", &format!("wss://a?{}", "x".repeat(247)), &author)
        .unwrap();
    assert_eq!(host.active_grants(), 1);
    assert_eq!(peer.request().err(), Some(Error::PeerClosed));
    host.read(&handle).unwrap();
    assert!(peer.request().is_ok());
}

// Expectations use only signed inputs and the public Host contract.
fn same_source_diagnostics_retention(second: Option<&str>) {
    let f = fixtures();
    let old = f["OLD_41"]["id"].as_str().unwrap();
    let high = f["HIGH_42"]["id"].as_str().unwrap();
    let low = f["LOW_42"]["id"].as_str().unwrap();
    let author = f["HIGH_42"]["pubkey"].as_str().unwrap();
    if second.is_none() {
        // Positive control: unread stale input would be eligible if admitted.
        let (mut control, h, peer) = setup();
        control.read(&h).unwrap();
        let request = peer.request().unwrap();
        request.send(frame(&f["STRAY_D_44"])).unwrap();
        control.turn();
        let d = control.take_delivery(&h).unwrap().unwrap();
        assert_eq!(
            control.deliver(d).unwrap(),
            f["STRAY_D_44"]["id"].as_str().unwrap()
        );
        control.stop();
    }
    let mut host = Host::new(100);
    let budget = if second.is_some() { 1 } else { 8 };
    let (a, pa) = host
        .bind_with_event_budget("caller-a", "wss://r1.example/", author, budget)
        .unwrap();
    let (b, pb) = host.bind("caller-b", "wss://r2.example/", author).unwrap();
    host.read(&a).unwrap();
    host.read(&b).unwrap();
    let ra = pa.request().unwrap();
    let rb = pb.request().unwrap();
    rb.send(frame(&f["NOTE_60"])).unwrap();
    rb.send(frame(&f["OLD_41"])).unwrap();
    host.turn();
    let d = host.take_delivery(&b).unwrap().unwrap();
    assert_eq!(host.deliver(d).unwrap(), old);
    let b_expected = serde_json::json!({
        "results": [old], "cache": [[f["OLD_41"], ["wss://r2.example/"]]],
        "current": old, "revision": 1, "diagnostics": ["Unmatched"],
        "source": "wss://r2.example/", "caller": "caller-b",
        "pending_read": true, "queued_callbacks": 0, "terminal": null
    });
    let sibling_unchanged = |host: &Host| {
        assert_eq!(
            serde_json::to_value(host.snapshot(&b).unwrap()).unwrap(),
            b_expected
        );
    };
    sibling_unchanged(&host);
    ra.send(Frame::new(b"bad").unwrap()).unwrap();
    ra.send(frame(&f["HIGH_42"])).unwrap();
    host.turn();
    assert_eq!(
        serde_json::to_value(host.snapshot(&a).unwrap()).unwrap(),
        serde_json::json!({
            "results": [], "cache": [[f["HIGH_42"], ["wss://r1.example/"]]],
            "current": high, "revision": 1, "diagnostics": ["InvalidInput"],
            "source": "wss://r1.example/", "caller": "caller-a",
            "pending_read": true, "queued_callbacks": 1, "terminal": null
        })
    );
    sibling_unchanged(&host);
    let held = host.take_delivery(&a).unwrap().unwrap();
    assert_eq!(held.event_id(), high);
    // Active case leaves both a queued callback and unread input at revoke.
    ra.send(frame(&f[second.unwrap_or("LOW_42")])).unwrap();
    host.turn();
    let expected = match second {
        None => serde_json::json!({
            "results": [], "cache": [[f["LOW_42"], ["wss://r1.example/"]], [f["HIGH_42"], ["wss://r1.example/"]]],
            "current": low, "revision": 2, "diagnostics": ["InvalidInput"],
            "source": "wss://r1.example/", "caller": "caller-a",
            "pending_read": true, "queued_callbacks": 1, "terminal": null
        }),
        Some("OLD_41") => serde_json::json!({
            "results": [], "cache": [[f["HIGH_42"], ["wss://r1.example/"]]],
            "current": high, "revision": 1, "diagnostics": ["InvalidInput"],
            "source": "wss://r1.example/", "caller": "caller-a",
            "pending_read": false, "queued_callbacks": 0, "terminal": "HistoryLost"
        }),
        Some("LOW_42") => serde_json::json!({
            "results": [], "cache": [[f["LOW_42"], ["wss://r1.example/"]]],
            "current": low, "revision": 2, "diagnostics": ["InvalidInput"],
            "source": "wss://r1.example/", "caller": "caller-a",
            "pending_read": false, "queued_callbacks": 0, "terminal": "HistoryLost"
        }),
        _ => unreachable!(),
    };
    assert_eq!(
        serde_json::to_value(host.snapshot(&a).unwrap()).unwrap(),
        expected
    );
    sibling_unchanged(&host);
    if second.is_none() {
        ra.send(frame(&f["STRAY_D_44"])).unwrap();
    } else {
        assert_eq!(host.read(&a), Err(Error::HistoryLost));
        assert!(matches!(host.take_delivery(&a), Err(Error::HistoryLost)));
        assert_eq!(ra.send(frame(&f["OLD_41"])), Err(Error::Revoked));
    }
    host.revoke(&a).unwrap();
    let (fresh, pf) = host
        .bind_with_event_budget("caller-a", "wss://r1.example/", author, budget)
        .unwrap();
    assert_eq!(host.active_grants(), 2);
    host.read(&fresh).unwrap();
    let rf = pf.request().unwrap();
    assert_eq!(host.deliver(held), Err(Error::Revoked));
    assert_eq!(ra.send(frame(&f["HIGH_42"])), Err(Error::Revoked));
    assert_eq!(host.read(&a), Err(Error::Revoked));
    assert!(matches!(host.snapshot(&a), Err(Error::Revoked)));
    assert!(matches!(host.take_delivery(&a), Err(Error::Revoked)));
    host.turn();
    assert_eq!(
        serde_json::to_value(host.snapshot(&fresh).unwrap()).unwrap(),
        serde_json::json!({
            "results": [], "cache": [], "current": null, "revision": 0,
            "diagnostics": [], "source": "wss://r1.example/", "caller": "caller-a",
            "pending_read": true, "queued_callbacks": 0, "terminal": null
        })
    );
    sibling_unchanged(&host);
    assert_eq!(host.callbacks, 1);
    rf.send(frame(&f["OLD_41"])).unwrap();
    host.turn();
    sibling_unchanged(&host);
    let d = host.take_delivery(&fresh).unwrap().unwrap();
    assert_eq!(host.deliver(d).unwrap(), old);
    assert_eq!(
        serde_json::to_value(host.snapshot(&fresh).unwrap()).unwrap(),
        serde_json::json!({
            "results": [old], "cache": [[f["OLD_41"], ["wss://r1.example/"]]],
            "current": old, "revision": 1, "diagnostics": [],
            "source": "wss://r1.example/", "caller": "caller-a",
            "pending_read": true, "queued_callbacks": 0, "terminal": null
        })
    );
    sibling_unchanged(&host);
    rb.send(frame(&f["HIGH_42"])).unwrap();
    host.turn();
    let d = host.take_delivery(&b).unwrap().unwrap();
    assert_eq!(host.deliver(d).unwrap(), high);
    assert_eq!(
        serde_json::to_value(host.snapshot(&b).unwrap()).unwrap(),
        serde_json::json!({
            "results": [old, high], "cache": [[f["HIGH_42"], ["wss://r2.example/"]], [f["OLD_41"], ["wss://r2.example/"]]],
            "current": high, "revision": 2, "diagnostics": ["Unmatched"],
            "source": "wss://r2.example/", "caller": "caller-b",
            "pending_read": true, "queued_callbacks": 0, "terminal": null
        })
    );
    assert_eq!(
        serde_json::to_value(host.snapshot(&fresh).unwrap()).unwrap(),
        serde_json::json!({
            "results": [old], "cache": [[f["OLD_41"], ["wss://r1.example/"]]],
            "current": old, "revision": 1, "diagnostics": [],
            "source": "wss://r1.example/", "caller": "caller-a",
            "pending_read": true, "queued_callbacks": 0, "terminal": null
        })
    );
    assert_eq!(host.callbacks, 3);
    host.stop();
    host.stop();
    host.turn();
    assert_eq!(host.active_grants(), 0);
    for h in [&a, &fresh, &b] {
        assert_eq!(host.read(h), Err(Error::Revoked));
        assert!(matches!(host.snapshot(h), Err(Error::Revoked)));
        assert!(matches!(host.take_delivery(h), Err(Error::Revoked)));
    }
    assert_eq!(rf.send(frame(&f["HIGH_42"])), Err(Error::Revoked));
    assert_eq!(rb.send(frame(&f["HIGH_42"])), Err(Error::Revoked));
    assert_eq!(host.callbacks, 3);
}

#[test]
fn headless_h_active_revoke_same_source_diagnostics() {
    same_source_diagnostics_retention(None);
}
#[test]
fn headless_h_refusal_same_source_diagnostics() {
    same_source_diagnostics_retention(Some("OLD_41"));
}
#[test]
fn headless_h_eviction_same_source_diagnostics() {
    same_source_diagnostics_retention(Some("LOW_42"));
}
