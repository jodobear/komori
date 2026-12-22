//! Trusted offline history driver. One fresh coordinator per input line.
//! Each token produces one observation. Script errors abort the run so they
//! cannot stand in for a host refusal. Only an explicit stop exercises cleanup.
use komori::lifecycle::{CallerCommand, Coordinator, Decision, Endpoint};
use komori::{Delivery, Error, Frame, Request};
use serde_json::{Value, json};
use std::io::{self, BufRead, Read};
use std::rc::Rc;
use std::time::Duration;

struct Client {
    endpoint: Endpoint,
    source: &'static str,
    prompt: Option<Endpoint>,
    request: Option<Rc<Request>>,
    saved: Option<Rc<Request>>,
    held: Option<Delivery>,
}

impl Client {
    fn new(endpoint: Endpoint, source: &'static str) -> Self {
        Self {
            endpoint,
            source,
            prompt: None,
            request: None,
            saved: None,
            held: None,
        }
    }
}

enum Failure {
    Script(&'static str),
    Host(Error),
}

impl From<Error> for Failure {
    fn from(error: Error) -> Self {
        Self::Host(error)
    }
}

fn millis(s: &str) -> Result<Duration, Failure> {
    s.parse()
        .map(Duration::from_millis)
        .map_err(|_| Failure::Script("invalid milliseconds"))
}

fn step(
    host: &mut Coordinator,
    clients: &mut [Client; 2],
    fixtures: &Value,
    token: &str,
) -> Result<String, Failure> {
    use Failure::Script;
    if token == "stop" {
        host.stop();
        return Ok("ok".into());
    }
    if let Some(time) = token.strip_prefix('t') {
        host.advance(millis(time)?)?;
        return Ok("ok".into());
    }
    let (client, op) = match token.as_bytes().first() {
        Some(b'A') => (&mut clients[0], &token[1..]),
        Some(b'B') => (&mut clients[1], &token[1..]),
        _ => return Err(Script("unknown caller")),
    };
    let endpoint = &client.endpoint;
    let frame = |label: &str| Frame::new(fixtures[label].to_string().as_bytes());
    match op {
        "p" => {
            if client.prompt.is_some() {
                return Err(Script("prompt already pending"));
            }
            // No driver-side freshness rule. Let the coordinator decide.
            client.prompt = Some(endpoint.clone());
        }
        _ if op.starts_with(['a', 'y']) => {
            let target = if op.starts_with('y') {
                client.prompt.take().ok_or(Script("no prompt"))?
            } else {
                endpoint.clone()
            };
            host.approve_until(
                &target,
                client.source,
                fixtures["HIGH_42"]["pubkey"]
                    .as_str()
                    .ok_or(Script("missing author"))?,
                millis(&op[1..])?,
            )?;
        }
        "r" => {
            if let Some(peer) = host.command(endpoint, CallerCommand::Reconnect)? {
                client.request = Some(Rc::new(peer.request()?));
            }
        }
        "n" => host.decide(endpoint, Decision::Deny)?,
        "s" => host.suspend(endpoint)?,
        "c" => {
            host.command(endpoint, CallerCommand::Close)?;
        }
        "h" | "f" | "g" => {
            let label = match op {
                "h" => "HIGH_42",
                "f" => "OLD_41",
                _ => "LOW_42",
            };
            let request = client.request.as_ref().ok_or(Script("no request"))?;
            request.send(frame(label)?)?;
            host.turn();
            let delivery = host.take_delivery(endpoint)?.ok_or(Script("no callback"))?;
            if op != "h" {
                return Ok(host.deliver(delivery)?);
            }
            if client.held.is_some() {
                return Err(Script("callback already held"));
            }
            client.saved = Some(request.clone());
            client.held = Some(delivery);
        }
        "d" => return Ok(host.deliver(client.held.take().ok_or(Script("no held callback"))?)?),
        "l" => client
            .saved
            .as_ref()
            .ok_or(Script("no saved sender"))?
            .send(frame("LOW_42")?)?,
        "t" => {
            let request = client.request.as_ref().ok_or(Script("no request"))?;
            // Invalid records spend input slots without consuming SDK commits.
            for _ in 0..8 {
                request.send(Frame::new(b"{}")?)?;
            }
            request.send(frame("LOW_42")?)?;
            host.turn();
        }
        _ => return Err(Script("unknown operation")),
    }
    Ok("ok".into())
}

fn effect(error: Error) -> &'static str {
    match error {
        Error::Revoked => "revoked",
        Error::Capacity => "capacity",
        Error::InvalidBinding => "invalid_binding",
        Error::InvalidInput => "invalid_input",
        Error::Unmatched => "unmatched",
        Error::HistoryLost => "history_lost",
        Error::Timeout => "timeout",
        Error::PeerClosed => "peer_closed",
        Error::Stopped => "stopped",
    }
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    eprintln!("{}", env!("KOMORI_BINDING"));
    let fixtures = serde_json::from_str(include_str!("../dev/headless/signed-fixtures.json"))?;
    let mut input = io::stdin().lock();
    let mut seen = false;
    loop {
        let mut line = String::new();
        if input.by_ref().take(65537).read_line(&mut line)? == 0 {
            if !seen {
                return Err("no histories".into());
            }
            return Ok(());
        }
        if line.len() > 65536 || !line.ends_with('\n') {
            return Err("invalid history framing".into());
        }
        let mut host = Coordinator::new(100);
        let mut clients = [
            Client::new(host.register("A")?, "wss://r1.example/"),
            Client::new(host.register("B")?, "wss://r2.example/"),
        ];
        let mut rows = Vec::new();
        for token in line.split_ascii_whitespace() {
            if rows.len() == 512 {
                return Err("too many steps".into());
            }
            let result = match step(&mut host, &mut clients, &fixtures, token) {
                Ok(value) => value,
                Err(Failure::Host(error)) => effect(error).into(),
                Err(Failure::Script(reason)) => return Err(format!("{token}: {reason}").into()),
            };
            let a = &clients[0].endpoint;
            let b = &clients[1].endpoint;
            rows.push(json!({
                "effect": result,
                "A": host.phase(a)?, "B": host.phase(b)?,
                "grants": host.active_grants(),
                "a": host.snapshot(a)?, "b": host.snapshot(b)?,
            }));
        }
        if rows.is_empty() {
            return Err("empty history".into());
        }
        println!("{}", Value::Array(rows));
        seen = true;
    }
}
