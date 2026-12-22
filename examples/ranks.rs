//! Public-host conflicting-rank observations. No expected trace imported.
use komori::{Frame, Host, Snapshot};
use serde_json::{Value, json};
use std::io::Write;

fn record(
    raw: &mut Vec<Value>,
    journal: &mut std::fs::File,
    grant: &str,
    source: &str,
    payload: Value,
) {
    let row = json!({"seq":raw.len()+1,"grant":grant,"source":source,"payload":payload});
    assert!(raw.len() < 256 && serde_json::to_vec(&row).unwrap().len() <= 65536);
    serde_json::to_writer(&mut *journal, &row).unwrap();
    journal.write_all(b"\n").unwrap();
    journal.flush().unwrap();
    raw.push(row);
}
fn label(fixtures: &Value, id: &str) -> String {
    fixtures
        .as_object()
        .unwrap()
        .iter()
        .find(|(_, e)| e["id"] == id)
        .map(|(name, _)| name.clone())
        .unwrap_or_else(|| format!("unexpected:{id}"))
}
fn source(source: &str) -> String {
    match source {
        "wss://r1.example/" => "R1".into(),
        "wss://r2.example/" => "R2".into(),
        other => format!("unexpected:{other}"),
    }
}
fn main() {
    let fixtures: Value =
        serde_json::from_str(include_str!("../dev/headless/signed-fixtures.json")).unwrap();
    let mut journal = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(std::env::var_os("KOMORI_RAW_JOURNAL").expect("journal path"))
        .unwrap();
    let mut raw = vec![];
    let mut host = Host::new(100);
    let author = fixtures["HIGH_42"]["pubkey"].as_str().unwrap();
    let (a, pa) = host.bind("caller-a", "wss://r1.example/", author).unwrap();
    let (b, pb) = host.bind("caller-b", "wss://r2.example/", author).unwrap();
    record(
        &mut raw,
        &mut journal,
        "host",
        "host",
        json!({"bindings":[["A1","R1","wss://r1.example/"],["B1","R2","wss://r2.example/"]],"author":author,"event_budget":8,"sdk":serde_json::from_str::<Value>(env!("KOMORI_BINDING")).unwrap()["sdk"]["sha"]}),
    );
    host.read(&a).unwrap();
    let ra = pa.request().unwrap();
    record(
        &mut raw,
        &mut journal,
        "A1",
        "R1",
        json!({"request_id":ra.id,"snapshot":host.snapshot(&a).unwrap()}),
    );
    host.read(&b).unwrap();
    let rb = pb.request().unwrap();
    record(
        &mut raw,
        &mut journal,
        "B1",
        "R2",
        json!({"request_id":rb.id,"snapshot":host.snapshot(&b).unwrap()}),
    );
    for (grant, src, request, handle, fixture) in [
        ("A1", "R1", &ra, &a, "HIGH_42"),
        ("B1", "R2", &rb, &b, "OLD_41"),
    ] {
        record(
            &mut raw,
            &mut journal,
            grant,
            src,
            json!({"input":fixtures[fixture],"request_id":request.id}),
        );
        request
            .send(Frame::new(&serde_json::to_vec(&fixtures[fixture]).unwrap()).unwrap())
            .unwrap();
        host.turn();
        record(
            &mut raw,
            &mut journal,
            grant,
            src,
            json!({"snapshot":host.snapshot(handle).unwrap(),"control_checks":host.control_checks}),
        );
        let d = host.take_delivery(handle).unwrap().unwrap();
        let callback = host.deliver(d);
        record(
            &mut raw,
            &mut journal,
            grant,
            src,
            json!({"callback":callback,"callbacks":host.callbacks}),
        );
        callback.unwrap();
        if grant == "A1" {
            let empty = host.snapshot(&b).unwrap();
            record(
                &mut raw,
                &mut journal,
                "B1",
                "R2",
                json!({"milestone":"before_B_input","snapshot":empty}),
            );
            assert!(
                empty.cache.is_empty() && empty.results.is_empty() && empty.diagnostics.is_empty()
            );
            assert_eq!(empty.revision, 0);
        }
    }
    let mut current = serde_json::Map::new();
    let mut seen = serde_json::Map::new();
    let mut revisions = serde_json::Map::new();
    for (grant, src, handle) in [("A1", "R1", &a), ("B1", "R2", &b)] {
        let s: Snapshot = host.snapshot(handle).unwrap();
        record(
            &mut raw,
            &mut journal,
            grant,
            src,
            json!({"milestone":"final","snapshot":s}),
        );
        current.insert(
            grant.into(),
            json!(s.current.as_deref().map(|id| label(&fixtures, id))),
        );
        revisions.insert(grant.into(), json!(s.revision));
        for (event, sources) in &s.cache {
            seen.insert(
                format!("{grant}/{}", label(&fixtures, &event.id)),
                json!(sources.iter().map(|s| source(s)).collect::<Vec<_>>()),
            );
        }
        assert_eq!(s.terminal, None);
        assert!(s.diagnostics.is_empty());
        assert_eq!(s.results.len(), 1);
        assert_eq!(s.queued_callbacks, 0);
    }
    let trace = json!([
        ["observe", "current", current],
        ["observe", "seen_on", seen],
        ["observe", "revision", revisions]
    ]);
    host.stop();
    let count = host.callbacks;
    for request in [&ra, &rb] {
        let result =
            request.send(Frame::new(&serde_json::to_vec(&fixtures["OLD_41"]).unwrap()).unwrap());
        record(
            &mut raw,
            &mut journal,
            "host",
            "host",
            json!({"post_stop_request":request.id,"result":result}),
        );
        assert!(result.is_err());
    }
    for _ in 0..32 {
        host.turn();
    }
    record(
        &mut raw,
        &mut journal,
        "host",
        "host",
        json!({"drain_turns":32,"callbacks_before":count,"callbacks_after":host.callbacks,"active_grants":host.active_grants()}),
    );
    assert_eq!(count, host.callbacks);
    assert_eq!(host.active_grants(), 0);
    println!(
        "{}",
        json!({"trace":trace,"observations":raw,"build_revision":env!("KOMORI_REVISION"),"build_inputs":serde_json::from_str::<Value>(env!("KOMORI_BINDING")).unwrap()["git_inputs"],"build_binding":serde_json::from_str::<Value>(env!("KOMORI_BINDING")).unwrap()})
    );
}
