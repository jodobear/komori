//! Local SDK trial. The listener checks real NIP-01 traffic independently of the client report.
#![forbid(unsafe_code)]

mod manifest;
#[cfg(feature = "gtk")]
mod window;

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
use komori::{
    Error,
    admission::Build,
    sessions::{Grant, Port, Profile, Read, Sessions},
};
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
    assert!(msg.is_text(), "expected NIP-01 text, got {msg:?}");
    let frame = serde_json::from_str(msg.to_text().unwrap()).unwrap();
    #[cfg(feature = "gtk")]
    println!("wire {}", gtk::glib::monotonic_time());
    println!("peer observed {frame}");
    frame
}

async fn subscription(listener: &TcpListener) -> (Socket, String) {
    let (tcp, _) = listener.accept().await.unwrap();
    #[cfg(feature = "gtk")]
    println!("accept {}", gtk::glib::monotonic_time());
    let mut ws = accept_async(tcp).await.unwrap();
    let req = receive(&mut ws).await;
    let id = req[1].as_str().unwrap();
    assert!(!id.is_empty());
    assert_eq!(req, json!(["REQ", id, {"authors":[ALICE], "kinds":[0]}]));
    (ws, id.to_owned())
}

async fn peer(
    listener: &TcpListener,
    case: Case,
    ready: oneshot::Sender<()>,
    revoked: Option<&std::cell::Cell<bool>>,
) -> Socket {
    let (mut ws, id) = subscription(listener).await;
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
    if case == Case::Cancel {
        assert!(
            revoked.unwrap().get(),
            "observed CLOSE before host cancellation"
        );
        println!("peer observed CLOSE after cancellation hook");
    }
    ws
}

struct Target {
    url: String,
    filter: Filter,
}

fn approve(host: &mut Sessions, addr: SocketAddr) -> (Port, Grant) {
    let build = Build::verify(
        include_bytes!("../../admission/valid.json"),
        include_bytes!("../../admission/index.html"),
    )
    .unwrap();
    let port = host.open(build, || {}).unwrap();
    let prompt = host
        .prompt(
            &port,
            &format!("ws://{addr}/"),
            ALICE,
            Duration::from_secs(20),
        )
        .unwrap();
    let grant = host.approve(prompt).unwrap();
    (port, grant)
}

// Trusted native adapter. Check the destination against the active operation before I/O.
fn target(host: &mut Sessions, op: &Read, requested: SocketAddr) -> Option<Target> {
    let scope = host.effect(op).ok()?;
    if scope.source() != format!("ws://{requested}/") {
        return None;
    }
    Some(Target {
        url: scope.source().into(),
        filter: Filter {
            authors: Some(vec![scope.author().into()]),
            kinds: Some(vec![0]),
            ..Default::default()
        },
    })
}

enum Outcome {
    Accepted(Vec<u8>),
    Lost,
    NoResult,
}

async fn read(
    pool: &WebSocketPool,
    Target { url, filter }: Target,
    case: Case,
    stop: impl Future<Output = ()>,
) -> Outcome {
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
    if report.dropped != 0 {
        return Outcome::Lost;
    }
    if let Some(event) = store.profile(ALICE).and_then(|s| s.current()) {
        Outcome::Accepted(serde_json::to_vec(event.as_event()).unwrap())
    } else {
        Outcome::NoResult
    }
}

async fn finite(
    host: &mut Sessions,
    pool: &WebSocketPool,
    case: Case,
    denied: SocketAddr,
) -> Socket {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let addr = listener.local_addr().unwrap();
    let (port, grant) = approve(host, addr);
    let op = host.begin(&grant).unwrap();
    assert!(target(host, &op, denied).is_none());
    let (tx, _rx) = oneshot::channel();
    let approved = target(host, &op, addr).unwrap();
    let (ws, outcome) = tokio::join!(
        peer(&listener, case, tx, None),
        read(pool, approved, case, pending())
    );
    match outcome {
        Outcome::Accepted(raw) => {
            assert_eq!(case, Case::Allow);
            let held = host.commit(&op, &raw, 50).unwrap().unwrap();
            let expected = Profile {
                id: ID.into(),
                source: format!("ws://{addr}/"),
            };
            assert_eq!(host.deliver(held).unwrap(), expected);
            assert_eq!(host.profile(&grant).unwrap(), Some(expected));
            host.finish(op).unwrap();
            println!("host delivered {ID} from {addr}");
        }
        Outcome::Lost => {
            assert_eq!(case, Case::Full);
            host.deny(&port).unwrap();
            assert_eq!(host.profile(&grant), Err(Error::Revoked));
            println!("host revoked on loss");
        }
        Outcome::NoResult => {
            assert!(matches!(case, Case::Empty | Case::Invalid | Case::Timeout));
            assert_eq!(host.profile(&grant).unwrap(), None);
            host.finish(op).unwrap();
        }
    }
    host.close(&port).unwrap();
    assert_eq!(host.profile(&grant), Err(Error::Revoked));
    ws
}

async fn cancellation(
    host: &mut Sessions,
    pool: &WebSocketPool,
    denied: SocketAddr,
) -> [Socket; 2] {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let addr = listener.local_addr().unwrap();
    // Bound both the grant lifetime and the shorter read deadline.
    let started = std::time::Instant::now();
    let (port, grant) = approve(host, addr);
    let (ready, requested) = oneshot::channel();
    let (cancel, cancelled) = oneshot::channel();
    let revoked = std::rc::Rc::new(std::cell::Cell::new(false));
    let witness = revoked.clone();
    let op = host
        .begin_with_cancel(&grant, move || {
            witness.set(true);
            cancel.send(()).expect("live SDK cancellation listener");
        })
        .unwrap();
    let approved = target(host, &op, addr).unwrap();
    let (a, outcome, b) = tokio::join!(
        peer(&listener, Case::Cancel, ready, Some(&revoked)),
        read(pool, approved, Case::Cancel, async {
            cancelled.await.unwrap()
        }),
        async {
            requested.await.unwrap();
            let sibling = finite(host, pool, Case::Allow, denied).await;
            assert!(!revoked.get(), "silent read ended before sibling delivery");
            assert_eq!(host.effect(&op).unwrap().source(), format!("ws://{addr}/"));
            host.deny(&port).unwrap();
            // The same hook also fires on timeout during deny's initial sweep.
            assert!(started.elapsed() < Duration::from_secs(5));
            assert!(revoked.get(), "denial missed the live operation");
            println!("host cancelled live read after sibling delivery");
            sibling
        }
    );
    assert!(matches!(outcome, Outcome::NoResult));
    assert_eq!(host.profile(&grant), Err(Error::Revoked));
    assert!(target(host, &op, addr).is_none());
    assert!(matches!(host.effect(&op), Err(Error::Revoked)));
    host.close(&port).unwrap();
    [a, b]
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

#[cfg_attr(not(feature = "gtk"), tokio::main(flavor = "current_thread"))]
#[cfg_attr(
    feature = "gtk",
    tokio::main(flavor = "multi_thread", worker_threads = 1)
)]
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
    if std::env::args().nth(1).as_deref() == Some("--manifest") {
        return manifest::run().await;
    }
    #[cfg(feature = "gtk")]
    if let Some(mode) = std::env::args().nth(1) {
        return window::run(&mode).await;
    }
    let denied = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
    denied.set_nonblocking(true).unwrap();
    let (pool, driver) = WebSocketPool::new(WebSocketRelayFactory, PoolConfig::default()).unwrap();
    let driver = tokio::spawn(driver);
    let mut host = Sessions::default();
    let refused = denied.local_addr().unwrap();
    let mut peers = vec![];
    for (case, name) in [
        (Case::Allow, "allow"),
        (Case::Empty, "empty"),
        (Case::Full, "full"),
        (Case::Invalid, "invalid"),
        (Case::Timeout, "timeout"),
    ] {
        peers.push(finite(&mut host, &pool, case, refused).await);
        println!("passed {name}");
    }
    peers.extend(cancellation(&mut host, &pool, refused).await);
    assert!(host.is_empty());
    host.stop();
    println!("passed sessions");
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
