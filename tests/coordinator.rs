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
