//! Runtime observation adapter. Fixture labels apply only after observed IDs.
use applecider_uzel::{Error, Frame, Handle, Host, Snapshot};
use serde_json::{Value, json};
use std::collections::VecDeque;
use std::io::Write;
use std::sync::mpsc;
use std::time::Instant;

struct Recorder {
    raw: Vec<Value>,
    trace: Vec<Value>,
    bytes: usize,
    fixtures: Value,
    journal: Option<std::fs::File>,
}
impl Recorder {
    fn new() -> Self {
        Self {
            raw: vec![],
            trace: vec![],
            bytes: 0,
            journal: std::env::var_os("UZEL_RAW_JOURNAL").map(|path| {
                std::fs::OpenOptions::new()
                    .write(true)
                    .create_new(true)
                    .open(path)
                    .expect("new evidence journal")
            }),
            fixtures: serde_json::from_str(include_str!("../dev/headless/signed-fixtures.json"))
                .unwrap(),
        }
    }
    fn raw(&mut self, grant: &str, source: &str, payload: Value) {
        let row = json!({"seq":self.raw.len()+1,"grant":grant,"source":source,"payload":payload});
        self.bytes += serde_json::to_vec(&row).unwrap().len();
        assert!(
            self.bytes <= 2 * 1024 * 1024 && self.raw.len() < 256,
            "evidence capacity exceeded"
        );
        if let Some(file) = &mut self.journal {
            serde_json::to_writer(&mut *file, &row).expect("journal observation");
            file.write_all(b"\n").expect("journal newline");
            file.flush().expect("flush observation");
        }
        self.raw.push(row);
    }
    fn step(&mut self, grant: &str, source: &str, row: Value, payload: Value) {
        self.raw(
            grant,
            source,
            json!({"normalized":row,"observation":payload}),
        );
        self.trace.push(row);
    }
    fn frame(&self, name: &str) -> Frame {
        Frame::new(&serde_json::to_vec(&self.fixtures[name]).unwrap()).unwrap()
    }
    fn id(&self, label: &str, grant: &str, id: &str) -> String {
        let fixture = match (grant, label) {
            ("A1", "p1") => "HIGH_42",
            ("A1", "queued") => "LOW_42",
            ("A1", "late") => "STRAY_D_44",
            ("A2", "fresh") | ("B1", "b1") => "OLD_41",
            _ => return format!("unexpected:{id}"),
        };
        if self.fixtures[fixture]["id"] == id {
            label.into()
        } else {
            format!("unexpected:{id}")
        }
    }
    fn snapshot(
        &mut self,
        host: &Host,
        h: &Handle,
        grant: &str,
        source: &str,
        milestone: &str,
    ) -> Snapshot {
        let s = host.snapshot(h).unwrap();
        self.raw(grant, source, json!({"snapshot":s,"milestone":milestone}));
        s
    }
    fn empty(&mut self, host: &Host, h: &Handle, grant: &str, source: &str) {
        let s = self.snapshot(host, h, grant, source, "absence");
        let results: Vec<_> = s
            .results
            .iter()
            .map(|id| self.id("unexpected", grant, id))
            .collect();
        let cache: Vec<_> = s
            .cache
            .iter()
            .map(|(event, _)| self.id("unexpected", grant, &event.id))
            .collect();
        self.step(
            grant,
            source,
            json!(["view", grant, results, cache, s.diagnostics]),
            json!({"revision":s.revision,"queued_callbacks":s.queued_callbacks}),
        );
        assert_eq!(s.queued_callbacks, 0);
        assert_eq!(s.revision, 0);
        assert_eq!(s.terminal, None);
    }
    fn result(&mut self, host: &mut Host, h: &Handle, grant: &str, source: &str, label: &str) {
        let d = host.take_delivery(h).unwrap().expect("observed callback");
        let id = host.deliver(d).unwrap();
        self.raw(
            grant,
            source,
            json!({"emitted_callback_id":id,"callback_count":host.callbacks}),
        );
        let label = self.id(label, grant, &id);
        self.step(
            grant,
            source,
            json!(["result", grant, source, label]),
            json!({"callback_id":id,"callback_count":host.callbacks}),
        );
        self.snapshot(host, h, grant, source, "after_callback");
    }
}
fn main() {
    let mut r = Recorder::new();
    let mut host = Host::new(100);
    let alice = r.fixtures["HIGH_42"]["pubkey"].as_str().unwrap().to_owned();
    let (a1, p1) = host.bind("caller-a", "wss://r1.example/", &alice).unwrap();
    let (b1, p2) = host.bind("caller-b", "wss://r2.example/", &alice).unwrap();
    r.raw("host","host",json!({"bindings":[["A1","R1","wss://r1.example/"],["B1","R2","wss://r2.example/"]],"author":alice,"limits":{"grants":2,"sources":1,"reads":1,"profile_owners":1,"cache_events":8,"commits":8,"ingress":16,"delivery":16,"diagnostics":16,"record_bytes":65536,"inputs_per_control":8,"evidence_records":256,"evidence_bytes":2097152,"watchdog_ms":10000},"sdk":serde_json::from_str::<Value>(env!("UZEL_BINDING")).unwrap()["sdk"],"build":serde_json::from_str::<Value>(env!("UZEL_BINDING")).unwrap()}));
    host.read(&a1).unwrap();
    let old = p1.request().unwrap();
    r.step(
        "A1",
        "R1",
        json!(["request", "A1", "R1"]),
        json!({"request_id":old.id}),
    );
    host.read(&b1).unwrap();
    let sibling = p2.request().unwrap();
    r.step(
        "B1",
        "R2",
        json!(["request", "B1", "R2"]),
        json!({"request_id":sibling.id}),
    );
    r.raw(
        "A1",
        "R1",
        json!({"input":r.fixtures["HIGH_42"],"request_id":old.id}),
    );
    old.send(r.frame("HIGH_42")).unwrap();
    host.turn();
    r.result(&mut host, &a1, "A1", "R1", "p1");
    r.empty(&host, &b1, "B1", "R2");
    r.raw(
        "A1",
        "R1",
        json!({"input":r.fixtures["LOW_42"],"request_id":old.id}),
    );
    old.send(r.frame("LOW_42")).unwrap();
    host.turn();
    let owner = json!({"grant":"A1","request_id":old.id});
    let mut callback_queue = VecDeque::from([(host.take_delivery(&a1).unwrap().unwrap(), owner)]);
    let label = r.id("queued", "A1", callback_queue[0].0.event_id());
    r.step("A1","R1",json!(["queued","A1","R1",label]),json!({"callback_id":callback_queue[0].0.event_id(),"pending_callbacks":callback_queue.len(),"owner":callback_queue[0].1}));
    let (release_tx, release_rx) = mpsc::sync_channel::<()>(1);
    let (ready_tx, ready_rx) = mpsc::sync_channel(1);
    let late = r.frame("STRAY_D_44");
    let worker = std::thread::spawn(move || {
        ready_tx.send(old.id).unwrap();
        release_rx.recv().unwrap();
        (old.id, old.send(late))
    });
    let inflight_request_id = ready_rx.recv().unwrap();
    let late_id = r.fixtures["STRAY_D_44"]["id"].as_str().unwrap().to_owned();
    let label = r.id("late", "A1", &late_id);
    r.step(
        "A1",
        "R1",
        json!(["inflight", "A1", "R1", label]),
        json!({"input":r.fixtures["STRAY_D_44"],"worker_ready":true,"owner":{"grant":"A1","request_id":inflight_request_id}}),
    );
    let before_revoke = r.snapshot(&host, &a1, "A1", "R1", "before_revoke");
    assert!(before_revoke.pending_read);
    let started = Instant::now();
    host.revoke(&a1).unwrap();
    r.step(
        "A1",
        "R1",
        json!(["revoke", "A1"]),
        json!({"pending_before":before_revoke.pending_read}),
    );
    assert!(matches!(host.snapshot(&a1), Err(Error::Revoked)));
    r.step(
        "A1",
        "R1",
        json!(["retired", "A1"]),
        json!({"old_snapshot_error":"Revoked","revoke_us":started.elapsed().as_micros()}),
    );
    assert!(started.elapsed().as_millis() < 1000);
    let (a2, pfresh) = host.bind("caller-a", "wss://r1.example/", &alice).unwrap();
    r.step(
        "A2",
        "R1",
        json!(["reopen", "A2", "R1"]),
        json!({"snapshot":host.snapshot(&a2).unwrap()}),
    );
    host.read(&a2).unwrap();
    let fresh = pfresh.request().unwrap();
    r.step(
        "A2",
        "R1",
        json!(["request", "A2", "R1"]),
        json!({"request_id":fresh.id}),
    );
    let (queued, queued_owner) = callback_queue.pop_front().unwrap();
    let released_id = queued.event_id().to_owned();
    let rejection = host.deliver(queued);
    r.raw("A1","R1",json!({"release_attempt_id":released_id,"result":rejection,"callback_count":host.callbacks,"owner":queued_owner}));
    assert_eq!(rejection, Err(Error::Revoked));
    r.step(
        "A1",
        "R1",
        json!(["release", "A1", "queued"]),
        json!({"callback_id":released_id,"result":rejection,"owner":queued_owner}),
    );
    release_tx.send(()).unwrap();
    let (released_request_id, late_result) = worker.join().unwrap();
    r.raw("A1","R1",json!({"late_send_result":late_result,"owner":{"grant":"A1","request_id":released_request_id},"callback_count":host.callbacks}));
    assert_eq!(late_result, Err(Error::Revoked));
    r.step("A1","R1",json!(["release","A1","late"]),json!({"input_id":late_id,"send_result":late_result,"worker_joined":true,"cancelled_receiver_observed":true,"owner":{"grant":"A1","request_id":released_request_id}}));
    let rejected = host.read(&a1);
    assert_eq!(rejected, Err(Error::Revoked));
    r.step(
        "A1",
        "R1",
        json!(["rejected", "A1", "revoked"]),
        json!({"read_error":rejected}),
    );
    let count = host.callbacks;
    for _ in 0..32 {
        host.turn();
    }
    r.raw("host","host",json!({"monitored_turns":32,"callbacks_before":count,"callbacks_after":host.callbacks,"milestone":"old_releases_drained"}));
    assert_eq!(count, host.callbacks);
    r.empty(&host, &a2, "A2", "R1");
    r.empty(&host, &b1, "B1", "R2");
    for (grant, source, request) in [("A2", "R1", &fresh), ("B1", "R2", &sibling)] {
        r.raw(
            grant,
            source,
            json!({"input":r.fixtures["OLD_41"],"request_id":request.id}),
        );
        request.send(r.frame("OLD_41")).unwrap();
        host.turn();
        let h = if grant == "A2" { &a2 } else { &b1 };
        r.result(
            &mut host,
            h,
            grant,
            source,
            if grant == "A2" { "fresh" } else { "b1" },
        );
    }
    let started = Instant::now();
    host.stop();
    host.stop();
    r.step(
        "host",
        "host",
        json!(["stop"]),
        json!({"active_grants":host.active_grants()}),
    );
    let count = host.callbacks;
    for (grant, source, request) in [("A2", "R1", &fresh), ("B1", "R2", &sibling)] {
        let result = request.send(r.frame("HIGH_42"));
        assert_eq!(result, Err(Error::Revoked));
        r.raw(
            grant,
            source,
            json!({"post_stop_input":r.fixtures["HIGH_42"],"result":result}),
        );
    }
    for _ in 0..32 {
        host.turn();
    }
    assert_eq!(host.callbacks, count);
    assert_eq!(host.active_grants(), 0);
    assert!(callback_queue.is_empty());
    assert!(started.elapsed().as_millis() < 1000);
    r.step("host","host",json!(["clean"]),json!({"callbacks_before":count,"callbacks_after":host.callbacks,"drain_turns":32,"pending_workers":0,"worker_joined":true,"active_grants":host.active_grants(),"cleanup_us":started.elapsed().as_micros(),"control_checks":host.control_checks,"max_turn_inputs":host.max_turn_inputs}));
    println!(
        "{}",
        json!({"trace":r.trace,"observations":r.raw,"build_revision":env!("UZEL_REVISION"),"build_binding":serde_json::from_str::<Value>(env!("UZEL_BINDING")).unwrap()})
    );
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn unknown_ids_remain_explicit_instead_of_panicking() {
        let r = Recorder::new();
        assert_eq!(
            r.id("p1", "A1", "unexpected-id"),
            "unexpected:unexpected-id"
        );
        assert_eq!(r.id("unexpected", "A2", "stray"), "unexpected:stray");
        assert_eq!(
            r.id("p1", "A1", r.fixtures["HIGH_42"]["id"].as_str().unwrap()),
            "p1"
        );
    }
}
