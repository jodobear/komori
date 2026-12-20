//! Local SDK trial. The listener checks real NIP-01 traffic independently of the client report.
#![forbid(unsafe_code)]

use applecider::{
    Event, Filter,
    client::{FetchEnd, fetch_into},
    event::VerifiedEvent,
    relay::{
        PoolConfig, PooledRelayError, RelayOperationError, WebSocketPool, WebSocketRelayFactory,
    },
    store::EventStore,
    streams::Capacity,
};
use futures_util::{SinkExt, StreamExt};
use serde_json::{Value, json};
use std::{future::pending, net::SocketAddr, time::Duration};
use tokio::{
    net::{TcpListener, TcpStream},
    sync::oneshot,
};
use tokio_tungstenite::{WebSocketStream, accept_async, tungstenite::Message};

const ALICE: &str = "385c3a6ec0b9d57a4330dbd6284989be5bd00e41c535f9ca39b6ae7c521b81cd";
const ID: &str = "d75ab1571cec5a82e1374d5778409569425827c7b4185a7e46535d8e98255c80";
type Socket = WebSocketStream<TcpStream>;

fn fixture(name: &str) -> Value {
    serde_json::from_str::<Value>(include_str!("../../headless/signed-fixtures.json")).unwrap()
        [name]
        .take()
}

#[derive(Debug, Copy, Clone, PartialEq, Eq)]
enum Case {
    Allow,
    Empty,
    Full,
    Invalid,
    Timeout,
    Cancel,
}

async fn receive(ws: &mut Socket) -> Value {
    let msg = ws.next().await.unwrap().unwrap();
    assert!(msg.is_text());
    let frame = serde_json::from_str(msg.to_text().unwrap()).unwrap();
    println!("peer observed {frame}");
    frame
}

async fn peer(listener: TcpListener, case: Case, ready: oneshot::Sender<()>) -> Socket {
    let (tcp, _) = listener.accept().await.unwrap();
    let mut ws = accept_async(tcp).await.unwrap();
    let req = receive(&mut ws).await;
    let id = req[1].as_str().unwrap();
    assert!(!id.is_empty());
    assert_eq!(req, json!(["REQ", id, {"authors":[ALICE], "kinds":[0]}]));
    ready.send(()).unwrap();
    if !matches!(case, Case::Timeout | Case::Cancel) {
        if case != Case::Empty {
            let mut event = fixture("HIGH_42");
            if case == Case::Invalid {
                event["content"] = json!("changed");
            }
            ws.send(Message::text(json!(["EVENT", id, event]).to_string()))
                .await
                .unwrap();
        }
        ws.send(Message::text(json!(["EOSE", id]).to_string()))
            .await
            .unwrap();
    }
    assert_eq!(receive(&mut ws).await, json!(["CLOSE", id]));
    ws
}

async fn read(
    pool: &WebSocketPool,
    approved: SocketAddr,
    requested: SocketAddr,
    case: Case,
    stop: impl Future<Output = ()>,
) -> bool {
    // A trusted test caller owns the destination policy. The SDK does not supply one.
    if requested != approved {
        return false;
    }
    let url = format!("ws://{requested}/");
    let relay = pool.relay(&url).unwrap();
    let mut store = EventStore::new().with_event_capacity(Capacity::new(1).unwrap());
    let bob: Event = serde_json::from_value(fixture("BOB_50")).unwrap();
    let watch = if matches!(case, Case::Allow | Case::Full) {
        let author = bob.pubkey.clone();
        assert!(
            store
                .insert(VerifiedEvent::try_from(bob).unwrap(), None, 50)
                .stored
        );
        if case == Case::Full {
            Some(store.watch_profile(&author).unwrap())
        } else {
            None
        }
    } else {
        None
    };
    let revision = store.revision();
    let filter = Filter {
        authors: Some(vec![ALICE.into()]),
        kinds: Some(vec![0]),
        ..Default::default()
    };
    let timeout = if case == Case::Timeout {
        Duration::from_secs(1)
    } else {
        Duration::from_secs(8)
    };
    let started = std::time::Instant::now();
    let reports = fetch_into(&mut store, &[relay], &[filter], timeout, 50, stop).await;
    assert_eq!(reports.len(), 1);
    let report = &reports[0];
    assert_eq!(report.relay.as_str(), url);
    match case {
        Case::Cancel => assert!(report.end.is_none()),
        Case::Timeout => {
            assert!(started.elapsed() >= timeout);
            assert!(matches!(
                report.end,
                Some(FetchEnd::Failed(PooledRelayError::Relay(
                    RelayOperationError::Timeout { .. }
                )))
            ));
        }
        _ => assert!(matches!(report.end, Some(FetchEnd::Eose))),
    }
    let counts = (report.accepted, report.dropped, report.invalid);
    println!(
        "client {case:?} source={url} accepted/drop/invalid={counts:?} revision={revision}->{}",
        store.revision()
    );
    assert_eq!(
        counts,
        match case {
            Case::Allow => (1, 0, 0),
            Case::Full => (0, 1, 0),
            Case::Invalid => (0, 0, 1),
            _ => (0, 0, 0),
        }
    );
    assert_eq!(store.revision(), revision + u64::from(case == Case::Allow));
    if case == Case::Allow {
        let event = store.profile(ALICE).unwrap().current().unwrap().as_event();
        assert_eq!(event.id, ID);
        assert_eq!(
            store.seen_on(ID).unwrap(),
            &std::collections::BTreeSet::from([report.relay.clone()])
        );
    } else {
        assert!(store.profile(ALICE).and_then(|s| s.current()).is_none());
        assert!(store.seen_on(ID).is_none());
    }
    drop(watch);
    true
}

async fn exchange(
    pool: &WebSocketPool,
    case: Case,
    ready: oneshot::Sender<()>,
    stop: impl Future<Output = ()>,
) -> Socket {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let addr = listener.local_addr().unwrap();
    let (ws, started) = tokio::join!(
        peer(listener, case, ready),
        read(pool, addr, addr, case, stop)
    );
    assert!(started);
    ws
}

async fn finite(pool: &WebSocketPool, case: Case) -> Socket {
    let (tx, _rx) = oneshot::channel();
    exchange(pool, case, tx, pending()).await
}

async fn disconnected(mut ws: Socket) {
    while let Some(frame) = ws.next().await {
        assert!(
            matches!(frame, Ok(Message::Close(_))),
            "unexpected traffic during teardown: {frame:?}"
        );
    }
    // The WebSocket close handshake alone cannot establish TCP teardown.
    assert_eq!(ws.get_ref().peek(&mut [0]).await.unwrap(), 0);
    println!("peer observed TCP EOF");
}

#[tokio::main(flavor = "current_thread")]
async fn main() {
    let devices = std::fs::read_to_string("/proc/net/dev").unwrap();
    assert_eq!(
        devices
            .lines()
            .skip(2)
            .map(|s| s.split_once(':').unwrap().0.trim())
            .collect::<Vec<_>>(),
        ["lo"],
        "isolated loopback required"
    );
    let denied = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
    denied.set_nonblocking(true).unwrap();
    let (pool, driver) = WebSocketPool::new(WebSocketRelayFactory, PoolConfig::default()).unwrap();
    let driver = tokio::spawn(driver);
    let allowed = TcpListener::bind("127.0.0.1:0").await.unwrap();
    assert!(
        !read(
            &pool,
            allowed.local_addr().unwrap(),
            denied.local_addr().unwrap(),
            Case::Allow,
            pending()
        )
        .await
    );
    let mut peers = vec![];
    for (case, name) in [
        (Case::Allow, "allow"),
        (Case::Empty, "empty"),
        (Case::Full, "full"),
        (Case::Invalid, "invalid"),
        (Case::Timeout, "timeout"),
    ] {
        peers.push(finite(&pool, case).await);
        println!("passed {name}");
    }
    let (ready, requested) = oneshot::channel();
    let (cancel, cancelled) = oneshot::channel();
    let (a, b) = tokio::join!(
        exchange(&pool, Case::Cancel, ready, async {
            cancelled.await.unwrap()
        }),
        async {
            requested.await.unwrap();
            let sibling = finite(&pool, Case::Allow).await;
            cancel.send(()).unwrap();
            sibling
        }
    );
    peers.extend([a, b]);
    println!("passed cancel");
    assert!(pool.shutdown());
    assert!(!pool.shutdown());
    tokio::join!(
        async { driver.await.unwrap().unwrap() },
        futures_util::future::join_all(peers.into_iter().map(disconnected))
    );
    println!("pool driver joined");
    assert_eq!(
        denied.accept().unwrap_err().kind(),
        std::io::ErrorKind::WouldBlock
    );
    let control = TcpStream::connect(denied.local_addr().unwrap())
        .await
        .unwrap();
    assert_eq!(denied.accept().unwrap().1, control.local_addr().unwrap());
    println!("passed denied");
}
