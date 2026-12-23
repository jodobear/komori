//! Controlled manifest relay. The peer checks the request and cleanup on the wire.
mod lookup;
use super::{disconnected, receive};
use futures_util::SinkExt;
use komori::admission::{ManifestTarget, Refusal, VerifiedManifest};
use lookup::{Failure, lookup};
use serde_json::{Value, json};
use tokio::{net::TcpListener, sync::oneshot};
use tokio_tungstenite::{accept_async, tungstenite::Message};

const AUTHOR: &str = "dfc115eed56fc7e6ecda002391bcde3ebb47c1adc7cc888b6a0070ca958831b9";
const ID: &str = "eb0e03ae3dc74b24050b989b0ca88ffb6c88e24e9b3b510aaea6f9a6c13602d1";
const PIN: &str = "ef297d9a85650f31d0d55fe8fcf388f4d2ffc7658d2a8713d4e0e0c922a2cdcd";
const NAMED: ManifestTarget<'static> = ManifestTarget::Named {
    publisher: AUTHOR,
    identifier: "koodu-test",
};
const VALID: &str = include_str!("../../admission/valid.json");
const OTHER: &str = include_str!("../../admission/optional.json");
const BLANK: &str = include_str!("../../admission/blank.json");

#[derive(Clone, Copy, Debug)]
enum Scenario {
    Valid,
    Alternate,
    Pin,
    Missing,
    Invalid,
    Empty,
    Refused,
    Silent,
    Cancel,
    Limit,
    Oversized,
    Count,
    Aggregate,
}

fn padded(bytes: usize) -> String {
    let body = VALID.trim().strip_prefix('{').unwrap();
    let prefix = r#"{"extension":""#;
    let padding = "a".repeat(bytes - prefix.len() - body.len() - 2);
    format!("{prefix}{padding}\",{body}")
}

async fn peer(listener: TcpListener, case: Scenario, cancel: oneshot::Sender<()>) {
    use Scenario::*;
    let (stream, _) = listener.accept().await.unwrap();
    let mut ws = accept_async(stream).await.unwrap();
    let req = receive(&mut ws).await;
    let filter = match case {
        Pin => json!({"ids":[PIN],"kinds":[35129],"authors":[AUTHOR]}),
        Missing => json!({"ids":[PIN],"kinds":[35129]}),
        _ => json!({"authors":[AUTHOR],"kinds":[35129],"#d":["koodu-test"]}),
    };
    assert_eq!(req, json!(["REQ", "manifest", filter]));
    let send = |item: Value| Message::text(item.to_string());
    match case {
        Cancel => cancel.send(()).unwrap(),
        Silent => ws.send(send(json!(["EOSE", "unrelated"]))).await.unwrap(),
        Refused => ws
            .send(send(json!(["CLOSED", "manifest", "blocked: test"])))
            .await
            .unwrap(),
        _ => {
            let events = match case {
                Valid | Missing => vec![VALID.into()],
                Alternate => vec![OTHER.into()],
                Pin => vec![OTHER.into(), VALID.into()],
                Invalid => vec![VALID.into(), BLANK.into()],
                Empty => vec![],
                Limit => vec![padded(65536), padded(16384), padded(8192), padded(8192)],
                Oversized => vec![padded(65537)],
                Count => vec![VALID.into(); 5],
                Aggregate => vec![padded(49152), padded(49153)],
                _ => unreachable!(),
            };
            for event in events {
                ws.send(Message::text(format!(r#"["EVENT","manifest",{event}]"#)))
                    .await
                    .unwrap();
            }
            if !matches!(case, Oversized | Count | Aggregate) {
                ws.send(send(json!(["EOSE", "manifest"]))).await.unwrap();
            }
        }
    }
    if !matches!(case, Refused) {
        assert_eq!(receive(&mut ws).await, json!(["CLOSE", "manifest"]));
    }
    disconnected(ws).await;
}

type Batch = Result<Vec<Vec<u8>>, Failure>;

fn target(case: Scenario) -> ManifestTarget<'static> {
    match case {
        Scenario::Pin => ManifestTarget::Exact {
            event_id: PIN,
            publisher: Some(AUTHOR),
        },
        Scenario::Missing => ManifestTarget::Exact {
            event_id: PIN,
            publisher: None,
        },
        _ => NAMED,
    }
}

#[derive(Debug, PartialEq)]
enum SelectionError {
    Incomplete,
    Invalid(Refusal),
}

fn select(
    target: ManifestTarget<'_>,
    replies: &[Batch],
) -> Result<Option<VerifiedManifest>, SelectionError> {
    let mut events = Vec::new();
    for reply in replies {
        let batch = reply.as_ref().map_err(|_| SelectionError::Incomplete)?;
        events.extend(batch.iter().map(Vec::as_slice));
    }
    VerifiedManifest::select(target, &events).map_err(SelectionError::Invalid)
}

async fn exercise(case: Scenario) -> Batch {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let source = listener.local_addr().unwrap();
    let (cancel, rx) = oneshot::channel();
    let target = target(case);
    let allow = [source];
    let (result, ()) = tokio::join!(
        lookup(&allow, source, target, rx),
        peer(listener, case, cancel)
    );
    println!("observed {case:?}");
    result
}

pub(super) async fn run() {
    use Scenario::*;
    let denied = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
    denied.set_nonblocking(true).unwrap();
    let addr = denied.local_addr().unwrap();
    let (_tx, rx) = oneshot::channel();
    // Reserve a TCP port without listening.
    let unused = tokio::net::TcpSocket::new_v4().unwrap();
    unused.bind("127.0.0.1:0".parse().unwrap()).unwrap();
    let addr2 = unused.local_addr().unwrap();
    assert_eq!(
        lookup(&[addr2], addr, NAMED, rx).await,
        Err(Failure::Denied)
    );
    let (_tx, rx) = oneshot::channel();
    assert_eq!(
        lookup(&[addr2], addr2, NAMED, rx).await,
        Err(Failure::Connect)
    );
    println!("passed no connection");
    for case in [Pin, Missing, Invalid, Empty, Limit] {
        let reply = exercise(case).await;
        let result = select(target(case), std::slice::from_ref(&reply));
        match case {
            Empty | Missing => assert!(result.unwrap().is_none()),
            Invalid => assert_eq!(
                result.err(),
                Some(SelectionError::Invalid(Refusal::Description))
            ),
            _ => {
                if matches!(case, Limit) {
                    let batch = reply.unwrap();
                    assert_eq!(batch.len(), 4);
                    assert_eq!(batch.iter().map(Vec::len).sum::<usize>(), 98304);
                    assert_eq!(batch[0], padded(65536).as_bytes());
                }
                assert_eq!(
                    result.unwrap().unwrap().manifest_id(),
                    if matches!(case, Pin) { PIN } else { ID }
                );
            }
        }
    }
    for (case, expected) in [
        (Refused, Failure::Query),
        (Cancel, Failure::Cancelled),
        (Oversized, Failure::Budget),
        (Count, Failure::Budget),
        (Aggregate, Failure::Budget),
    ] {
        assert_eq!(exercise(case).await, Err(expected));
    }
    let (first, second) = tokio::join!(exercise(Alternate), exercise(Valid));
    let mut replies = [first, second];
    assert_eq!(
        replies[0].as_ref().unwrap()[0],
        OTHER.as_bytes().trim_ascii()
    );
    assert_eq!(select(NAMED, &replies).unwrap().unwrap().manifest_id(), ID);
    replies.reverse();
    assert_eq!(select(NAMED, &replies).unwrap().unwrap().manifest_id(), ID);
    println!("passed combined selection");
    let start = tokio::time::Instant::now();
    let (complete, incomplete) = tokio::join!(exercise(Valid), exercise(Silent));
    assert_eq!(complete.as_ref().unwrap().len(), 1);
    assert_eq!(incomplete, Err(Failure::Timeout));
    assert!(start.elapsed() >= std::time::Duration::from_secs(2));
    let mut replies = [complete, incomplete];
    assert_eq!(
        select(NAMED, &replies).err(),
        Some(SelectionError::Incomplete)
    );
    replies.reverse();
    assert_eq!(
        select(NAMED, &replies).err(),
        Some(SelectionError::Incomplete)
    );
    println!("passed partial coverage");
    assert_eq!(
        denied.accept().unwrap_err().kind(),
        std::io::ErrorKind::WouldBlock
    );
    let proof = std::net::TcpStream::connect(addr).unwrap();
    assert_eq!(denied.accept().unwrap().1, proof.local_addr().unwrap());
    println!("passed manifest lookup");
}
