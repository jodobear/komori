//! Finite manifest requests to host-approved IPv4 loopback peers.

use std::net::{IpAddr, Ipv4Addr, SocketAddr};
use std::time::Duration;

use applecider::Filter;
use applecider::relay::{ClientMessage, RelayMessage, decode_relay_message};
use applecider::transport::{
    ConnectionConfig, ConnectionError, ConnectionEvent, LeaseSendError, SocketEvents, SocketFrame,
    StreamError, WebSocketConfig, managed_socket,
};
use futures_util::StreamExt;
use komori::admission::{MANIFEST_LIMIT, ManifestTarget};
use serde_json::value::RawValue;
use tokio::sync::oneshot;
use tokio::time::{sleep, timeout};

const SUBSCRIPTION_ID: &str = "manifest";
const MAX_EVENTS: usize = 4;
const MAX_BATCH_BYTES: usize = 96 * 1024;
const LOOKUP_TIMEOUT: Duration = Duration::from_secs(2);
const CLOSE_TIMEOUT: Duration = Duration::from_millis(150);

#[derive(Debug, Eq, PartialEq)]
pub(super) enum Failure {
    Denied,
    Connect,
    Query,
    Timeout,
    Budget,
    Cancelled,
}

/// Collect original event JSON through the matching EOSE.
/// Reject unlisted endpoints before creating a socket.
pub(super) async fn lookup(
    allow: &[SocketAddr],
    source: SocketAddr,
    target: ManifestTarget<'_>,
    mut cancel: oneshot::Receiver<()>,
) -> Result<Vec<Vec<u8>>, Failure> {
    if !allow.contains(&source)
        || source.ip() != IpAddr::V4(Ipv4Addr::LOCALHOST)
        || source.port() == 0
    {
        return Err(Failure::Denied);
    }

    let config = ConnectionConfig {
        connect_timeout: Duration::from_millis(500),
        command_capacity: 2,
        event_capacity: 16,
        websocket: WebSocketConfig {
            // Leave room for an oversized event to reach the raw event size check.
            max_frame_size: 68 * 1024,
            max_message_size: 72 * 1024,
            close_timeout: CLOSE_TIMEOUT,
            ..WebSocketConfig::default()
        },
        ..ConnectionConfig::default()
    };
    let (socket, driver) =
        managed_socket(format!("ws://{source}"), config).map_err(|_| Failure::Connect)?;
    let mut events = socket.subscribe();

    // Poll both futures here so dropping this lookup also drops the driver.
    let (result, stopped) = tokio::join!(
        biased;
        async {
            let result = query(&mut events, target, &mut cancel).await;
            socket.shutdown();
            result
        },
        driver,
    );
    stopped.map_err(|_| Failure::Query)?;
    println!("driver-joined {source}");
    result
}

async fn query(
    events: &mut SocketEvents,
    target: ManifestTarget<'_>,
    cancel: &mut oneshot::Receiver<()>,
) -> Result<Vec<Vec<u8>>, Failure> {
    let request = wire_frame(ClientMessage::Req {
        id: SUBSCRIPTION_ID.into(),
        filters: vec![filter(target)],
    })?;
    let close = wire_frame(ClientMessage::Close {
        id: SUBSCRIPTION_ID.into(),
    })?;
    let deadline = sleep(LOOKUP_TIMEOUT);
    tokio::pin!(deadline);

    tokio::select! {
        biased;
        _ = &mut *cancel => return Err(Failure::Cancelled),
        _ = &mut deadline => return Err(Failure::Timeout),
        opened = events.wait_open() => opened.map_err(|error| match error {
            LeaseSendError::Write(ConnectionError::ConnectTimeout) => Failure::Timeout,
            _ => Failure::Connect,
        })?,
    }

    let mut close_needed = false;
    let result = tokio::select! {
        biased;
        _ = &mut *cancel => Err(Failure::Cancelled),
        _ = &mut deadline => Err(Failure::Timeout),
        result = async {
            // The driver may receive REQ before the write acknowledgment arrives.
            close_needed = true;
            events.send(request).await.map_err(|_| Failure::Query)?;
            collect(events, &mut close_needed).await
        } => result,
    };

    if close_needed {
        let close_result = timeout(CLOSE_TIMEOUT, events.send(close)).await;
        if result.is_ok() && !matches!(close_result, Ok(Ok(()))) {
            return Err(Failure::Query);
        }
    }
    result
}

fn filter(target: ManifestTarget<'_>) -> Filter {
    let mut filter = Filter {
        kinds: Some(vec![35129]),
        ..Filter::default()
    };
    match target {
        ManifestTarget::Named {
            publisher,
            identifier,
        } => {
            filter.authors = Some(vec![publisher.into()]);
            filter.tags.insert("#d".into(), vec![identifier.into()]);
        }
        ManifestTarget::Exact {
            event_id,
            publisher,
        } => {
            filter.ids = Some(vec![event_id.into()]);
            filter.authors = publisher.map(|key| vec![key.into()]);
        }
    }
    filter
}

fn wire_frame(message: ClientMessage) -> Result<SocketFrame, Failure> {
    message
        .to_json()
        .map(SocketFrame::Text)
        .map_err(|_| Failure::Query)
}

async fn collect(
    events: &mut SocketEvents,
    close_needed: &mut bool,
) -> Result<Vec<Vec<u8>>, Failure> {
    let mut batch = Vec::new();
    let mut bytes = 0;
    while let Some(event) = events.next().await {
        let frame = match event {
            Ok(ConnectionEvent::Opened) => continue,
            Ok(ConnectionEvent::Frame { frame }) => frame,
            Ok(ConnectionEvent::Disconnected { .. } | ConnectionEvent::Cancelled) => {
                *close_needed = false;
                return Err(Failure::Query);
            }
            Err(StreamError::Lagged { .. }) => return Err(Failure::Budget),
        };
        let SocketFrame::Text(text) = frame.as_ref() else {
            return Err(Failure::Query);
        };
        match reply(text)? {
            Reply::Event(raw) => {
                let next_bytes = bytes + raw.len();
                if raw.len() > MANIFEST_LIMIT
                    || batch.len() == MAX_EVENTS
                    || next_bytes > MAX_BATCH_BYTES
                {
                    return Err(Failure::Budget);
                }
                bytes = next_bytes;
                batch.push(raw.as_bytes().to_vec());
            }
            Reply::Complete => return Ok(batch),
            Reply::Closed => {
                *close_needed = false;
                return Err(Failure::Query);
            }
            Reply::Unrelated => {}
        }
    }
    *close_needed = false;
    Err(Failure::Query)
}

enum Reply<'a> {
    Event(&'a str),
    Complete,
    Closed,
    Unrelated,
}

fn reply(text: &str) -> Result<Reply<'_>, Failure> {
    let fields: Vec<&RawValue> = serde_json::from_str(text).map_err(|_| Failure::Query)?;
    let first = fields.first().ok_or(Failure::Query)?;
    let label: String = serde_json::from_str(first.get()).map_err(|_| Failure::Query)?;
    if label == "EVENT" {
        // Preserve all original event bytes, including whitespace and extensions.
        let [_, id, raw] = fields.as_slice() else {
            return Err(Failure::Query);
        };
        let id: String = serde_json::from_str(id.get()).map_err(|_| Failure::Query)?;
        if id.is_empty() || id.chars().count() > 64 || !raw.get().starts_with('{') {
            return Err(Failure::Query);
        }
        return if id == SUBSCRIPTION_ID {
            Ok(Reply::Event(raw.get()))
        } else {
            Ok(Reply::Unrelated)
        };
    }

    match decode_relay_message(text).map_err(|_| Failure::Query)? {
        RelayMessage::Eose { id } if id == SUBSCRIPTION_ID => Ok(Reply::Complete),
        RelayMessage::Closed { id, .. } if id == SUBSCRIPTION_ID => Ok(Reply::Closed),
        _ => Ok(Reply::Unrelated),
    }
}
