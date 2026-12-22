//! Disposable GTK owner. The supervisor drives controls only after observing the wire.
use super::*;
use gtk::{glib, prelude::*};
use komori::sessions::{Delivery, Prompt};
use std::{cell::RefCell, rc::Rc};

mod controls;

const A: &str = "127.0.0.1:38765";
const B: &str = "127.0.0.1:38766";
type Host = Rc<RefCell<Sessions>>;

fn now() -> Duration {
    Duration::from_micros(glib::monotonic_time().try_into().unwrap())
}

fn mark(action: &str) {
    println!("{action} {}", now().as_micros());
}

pub(super) async fn run(mode: &str) {
    assert_eq!(
        std::env::current_exe().unwrap(),
        std::path::Path::new("/lab/grant-window")
    );
    assert_eq!(std::env::var("WAYLAND_DISPLAY").unwrap(), "koodu-test");
    let case = std::env::var("CASE").unwrap();
    match mode {
        "peer-a" | "peer-b" => {
            let (addr, rounds): (_, &[_]) = match (mode, case.as_str()) {
                ("peer-b", "expiry") => (B, &[Case::Allow]),
                ("peer-a", "suspend") => (A, &[Case::Timeout, Case::Allow, Case::Timeout]),
                ("peer-a", "loss") => (A, &[Case::Allow]),
                ("peer-a", _) => (A, &[Case::Timeout]),
                _ => unreachable!(),
            };
            let mut listener = TcpListener::bind(addr).await.unwrap();
            mark("listening");
            if case == "controls" {
                input("verify-idle").await;
                listener = TcpListener::from_std(idle_socket(listener)).unwrap();
                mark("idle");
            }
            for &round in rounds {
                let (tx, _rx) = oneshot::channel();
                let socket = peer(&listener, round, tx, None).await;
                disconnected(socket).await;
            }
            if case == "loss" {
                use tokio_tungstenite::tungstenite::{Error, error::ProtocolError};
                let (mut socket, _) = subscription(&listener).await;
                assert!(matches!(
                    socket.next().await,
                    Some(Err(Error::Protocol(
                        ProtocolError::ResetWithoutClosingHandshake
                    )))
                ));
                assert_eq!(socket.get_ref().peek(&mut [0]).await.unwrap(), 0);
                mark("abrupt-eof");
            }
            let listener = if matches!(case.as_str(), "suspend" | "loss") {
                // Keep the same socket across owner exit and a refused prompt.
                // A queued connection here cannot belong to the fresh approval.
                input("verify-idle").await;
                let listener = TcpListener::from_std(idle_socket(listener)).unwrap();
                mark("idle");
                let (tx, _rx) = oneshot::channel();
                let socket = peer(&listener, Case::Allow, tx, None).await;
                disconnected(socket).await;
                listener
            } else {
                listener
            };
            // Leave the listener open until the owner exits. Reject extra connections.
            input("finished").await;
            drop(idle_socket(listener));
        }
        "owner" if case == "controls" => controls::run(),
        "owner" => desktop(case),
        "reopen" if matches!(case.as_str(), "suspend" | "loss") => desktop("reopen".into()),
        _ => unreachable!(),
    }
}

fn idle_socket(listener: TcpListener) -> std::net::TcpListener {
    let socket = listener.into_std().unwrap();
    assert!(
        matches!(socket.accept(), Err(e) if e.kind() == std::io::ErrorKind::WouldBlock),
        "unexpected queued connection"
    );
    socket
}

async fn input(expected: &str) {
    let line = tokio::task::spawn_blocking(|| {
        let mut line = String::new();
        std::io::stdin().read_line(&mut line).unwrap();
        line
    })
    .await
    .unwrap();
    assert_eq!(line, format!("{expected}\n"));
}

fn open(host: &Host, name: &'static str) -> Port {
    let build = Build::verify(
        include_bytes!("../../admission/valid.json"),
        include_bytes!("../../admission/index.html"),
    )
    .unwrap();
    host.borrow_mut().open(build, move || mark(name)).unwrap()
}

fn prompt(host: &Host, port: &Port, addr: &str, secs: u64) -> Prompt {
    host.borrow_mut()
        .prompt(
            port,
            &format!("ws://{addr}/"),
            ALICE,
            Duration::from_secs(secs),
        )
        .unwrap()
}

fn grant(host: &Host, port: &Port, addr: &str, secs: u64) -> Grant {
    let p = prompt(host, port, addr, secs);
    let mut owner = host.borrow_mut();
    let until = owner.inspect(&p).unwrap().1.until();
    let grant = owner.approve(p).unwrap();
    println!(
        "approved {addr} {} {}",
        now().as_micros(),
        until.as_micros()
    );
    assert_eq!(owner.profile(&grant), Ok(None));
    grant
}

// Only the already checked target and a cancellation receiver cross to the SDK thread.
fn start(
    host: &Host,
    grant: &Grant,
    addr: &str,
    case: Case,
) -> (Read, impl Future<Output = Outcome> + use<>) {
    let (tx, rx) = oneshot::channel();
    let mut owner = host.borrow_mut();
    let op = if case == Case::Cancel {
        // A delayed REQ cannot move the five-second read deadline.
        mark("begin");
        owner.begin_with_cancel(grant, move || {
            mark("cancel");
            tx.send(()).expect("live SDK read");
        })
    } else {
        owner.begin(grant)
    }
    .unwrap();
    let target = target(&mut owner, &op, addr.parse().unwrap()).unwrap();
    let worker = tokio::spawn(async move {
        let (pool, driver) =
            WebSocketPool::new(WebSocketRelayFactory, PoolConfig::default()).unwrap();
        let driver = tokio::spawn(driver);
        let result = read(&pool, target, case, async {
            if case == Case::Cancel {
                rx.await.unwrap();
            } else {
                pending().await
            }
        })
        .await;
        // Dropping a subscription queues a best-effort CLOSE. Keep the
        // transport alive until the independent peer actually observes it.
        input("drain").await;
        if std::env::var("CASE").as_deref() == Ok("interrupt") {
            mark("draining");
        }
        assert!(pool.shutdown());
        driver.await.unwrap().unwrap();
        result
    });
    (op, async move {
        let outcome = worker.await.unwrap();
        mark("joined");
        outcome
    })
}

fn delivered(host: &Host, op: Read, held: Delivery, addr: &str) {
    let mut owner = host.borrow_mut();
    let profile = owner.deliver(held).unwrap();
    assert_eq!(
        profile,
        Profile {
            id: ID.into(),
            source: format!("ws://{addr}/")
        }
    );
    owner.finish(op).unwrap();
    println!("delivered {addr} {}", profile.id);
}

async fn expiry(host: &Host, a: &Port) {
    let b = open(host, "disconnect-b");
    let bg = grant(host, &b, B, 20);
    let ag = grant(host, a, A, 1);
    let (op, silent) = start(host, &ag, A, Case::Cancel);
    let (other, reply) = start(host, &bg, B, Case::Allow);
    let Outcome::Accepted(raw) = reply.await else {
        panic!("missing sibling")
    };
    // No Sessions calls during the burst except this timeout. Even a profile
    // lookup would sweep expired grants and mask a missing timer.
    let owner = host.clone();
    let disabled = std::env::var("DISABLE").unwrap() == "1";
    let timer = glib::timeout_add_local(Duration::from_millis(20), move || {
        if !disabled {
            mark("tick");
            owner.borrow_mut().tick().unwrap();
            mark("return");
        }
        glib::ControlFlow::Continue
    });
    let end = now() + Duration::from_millis(1500);
    let event: Event = serde_json::from_slice(&raw).unwrap();
    while now() < end {
        VerifiedEvent::try_from(event.clone()).unwrap();
        mark("verified");
        glib::timeout_future(Duration::from_millis(5)).await;
    }
    timer.remove();
    // This later sweep also cancels A in the negative control.
    mark("fallback");
    assert!(matches!(host.borrow_mut().effect(&op), Err(Error::Revoked)));
    assert!(matches!(silent.await, Outcome::NoResult));
    assert_eq!(host.borrow_mut().profile(&ag), Err(Error::Revoked));
    let held = host.borrow_mut().commit(&other, &raw, 50).unwrap().unwrap();
    delivered(host, other, held, B);
    host.borrow_mut().stop();
}

async fn suspend(host: &Host, a: &Port, button: &gtk::Button) -> Grant {
    let old = grant(host, a, A, 20);
    let (op, silent) = start(host, &old, A, Case::Cancel);
    // Inject a queued signed callback independently of the silent socket.
    let raw = serde_json::to_vec(&fixture("HIGH_42")).unwrap();
    let held = host.borrow_mut().commit(&op, &raw, 50).unwrap().unwrap();
    let late = prompt(host, a, A, 20);
    input("suspend").await;
    button.emit_clicked();
    assert!(matches!(silent.await, Outcome::NoResult));
    assert!(matches!(host.borrow_mut().begin(&old), Err(Error::Revoked)));
    assert!(matches!(
        host.borrow_mut().inspect(&late),
        Err(Error::Revoked)
    ));
    mark("suspended");
    input("approve").await;
    let fresh = grant(host, a, A, 20);
    assert!(matches!(
        host.borrow_mut().approve(late),
        Err(Error::Revoked)
    ));
    assert!(matches!(host.borrow_mut().effect(&op), Err(Error::Revoked)));
    assert!(matches!(host.borrow_mut().begin(&old), Err(Error::Revoked)));
    assert_eq!(host.borrow_mut().deliver(held), Err(Error::Revoked));
    read_fresh(host, &fresh).await;
    fresh
}

async fn read_fresh(host: &Host, fresh: &Grant) {
    let (read, reply) = start(host, fresh, A, Case::Allow);
    let Outcome::Accepted(raw) = reply.await else {
        panic!("no fresh result")
    };
    let held = host.borrow_mut().commit(&read, &raw, 50).unwrap().unwrap();
    delivered(host, read, held, A);
}

fn stop(host: &Host, reason: &str) {
    mark(reason);
    host.borrow_mut().stop();
    mark("stopped");
}

fn desktop(case: String) {
    gtk::init().unwrap();
    let host = Rc::new(RefCell::new(Sessions::with_clock(now)));
    assert!(host.borrow().is_empty());
    if case == "reopen" {
        mark("initial-empty");
    }
    let a = Rc::new(open(&host, "disconnect-a"));
    let button = gtk::Button::with_label("Suspend local profile read");
    let window = gtk::Window::builder()
        .title("Komori grant trial")
        .child(&button)
        .build();
    let owner = host.clone();
    let port = a.clone();
    button.connect_clicked(move |b| {
        mark("suspend");
        owner.borrow_mut().suspend(&port).unwrap();
        b.set_label("Suspended");
        mark("return");
    });
    let owner = host.clone();
    window.connect_close_request(move |_| {
        stop(&owner, "close");
        glib::Propagation::Stop
    });
    let mut interrupt =
        tokio::signal::unix::signal(tokio::signal::unix::SignalKind::interrupt()).unwrap();
    let main = glib::MainLoop::new(None, false);
    let done = main.clone();
    window.present();
    mark("present");
    glib::spawn_future_local(async move {
        input("go").await;
        if case == "expiry" {
            expiry(&host, &a).await;
        } else if case == "reopen" {
            let denied = prompt(&host, &a, A, 20);
            host.borrow_mut().reject(denied).unwrap();
            mark("rejected");
            input("approve").await;
            let fresh = grant(&host, &a, A, 20);
            mark("profile-empty");
            read_fresh(&host, &fresh).await;
            host.borrow_mut().stop();
        } else {
            let g = if case == "suspend" {
                suspend(&host, &a, &button).await
            } else {
                grant(&host, &a, A, 20)
            };
            if case == "loss" {
                read_fresh(&host, &g).await;
                assert_eq!(host.borrow_mut().profile(&g).unwrap().unwrap().id, ID);
                mark("retained");
            }
            let (op, result) = start(&host, &g, A, Case::Cancel);
            if case == "quit" {
                input("quit").await;
                stop(&host, "quit");
            } else if case == "interrupt" {
                let raw = serde_json::to_vec(&fixture("HIGH_42")).unwrap();
                let held = host.borrow_mut().commit(&op, &raw, 50).unwrap().unwrap();
                let late = prompt(&host, &a, A, 20);
                interrupt.recv().await.unwrap();
                stop(&host, "interrupt");
                assert!(host.borrow().is_empty());
                // The supervisor withholds drain until the second signal is handled.
                interrupt.recv().await.unwrap();
                stop(&host, "repeat");
                assert!(matches!(
                    host.borrow_mut().approve(late),
                    Err(Error::Revoked)
                ));
                assert_eq!(host.borrow_mut().deliver(held), Err(Error::Revoked));
                mark("discarded");
            }
            assert!(matches!(result.await, Outcome::NoResult));
            assert!(matches!(host.borrow_mut().effect(&op), Err(Error::Revoked)));
            assert_eq!(host.borrow_mut().profile(&g), Err(Error::Revoked));
        }
        assert!(host.borrow().is_empty());
        mark("empty");
        done.quit();
    });
    main.run();
    window.destroy();
}
