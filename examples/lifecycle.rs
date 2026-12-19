//! Test-only JSONL routing for a trusted local runner. Channel labels are not auth.
use applecider_uzel::lifecycle::{CallerCommand, Coordinator, Decision, Endpoint};
use applecider_uzel::{Delivery, Error, Frame, Request};
use serde::Deserialize;
use serde_json::{Value, json};
use std::collections::BTreeMap;
use std::io::{self, BufRead, Write};

#[derive(Deserialize)]
#[serde(tag = "channel", rename_all = "lowercase")]
enum Command {
    Host(HostCommand),
    Caller(CallerInput),
    Script(ScriptCommand),
}
#[derive(Deserialize)]
#[serde(tag = "op", rename_all = "lowercase", deny_unknown_fields)]
enum HostCommand {
    Decide {
        caller: String,
        allow: bool,
        source: Option<String>,
        author: Option<String>,
    },
    Suspend {
        caller: String,
    },
    Stop,
}
#[derive(Deserialize)]
#[serde(tag = "op", rename_all = "lowercase", deny_unknown_fields)]
enum CallerInput {
    Reconnect { caller: String },
    Close { caller: String },
}
#[derive(Deserialize)]
#[serde(tag = "op", rename_all = "lowercase", deny_unknown_fields)]
enum ScriptCommand {
    Observe,
    Approval { caller: String },
    Pump { turns: usize },
    Send { request: String, event: Value },
    Hold { caller: String },
    Release { delivery: String },
}
struct Adapter {
    coordinator: Coordinator,
    endpoints: BTreeMap<String, Endpoint>,
    requests: BTreeMap<String, Request>,
    deliveries: BTreeMap<String, (String, String, Delivery)>,
    next_delivery: usize,
    admissions: Vec<Value>,
    callbacks: Vec<Value>,
}
impl Adapter {
    fn endpoint(&self, caller: &str) -> Result<Endpoint, Error> {
        self.endpoints.get(caller).cloned().ok_or(Error::Revoked)
    }
    fn execute(&mut self, command: Command) -> Result<Value, Error> {
        match command {
            Command::Host(HostCommand::Decide {
                caller,
                allow,
                source,
                author,
            }) => {
                let decision = if allow {
                    Decision::Allow {
                        source: source.ok_or(Error::InvalidInput)?,
                        author: author.ok_or(Error::InvalidInput)?,
                    }
                } else {
                    if source.is_some() || author.is_some() {
                        return Err(Error::InvalidInput);
                    }
                    Decision::Deny
                };
                self.coordinator
                    .decide(&self.endpoint(&caller)?, decision)?;
            }
            Command::Host(HostCommand::Suspend { caller }) => {
                self.coordinator.suspend(&self.endpoint(&caller)?)?
            }
            Command::Host(HostCommand::Stop) => self.coordinator.stop(),
            Command::Caller(input) => {
                let (caller, action) = match input {
                    CallerInput::Reconnect { caller } => (caller, CallerCommand::Reconnect),
                    CallerInput::Close { caller } => (caller, CallerCommand::Close),
                };
                let endpoint = self.endpoint(&caller)?;
                if let Some(peer) = self.coordinator.command(&endpoint, action)? {
                    let request = peer.request()?;
                    let source = self
                        .coordinator
                        .snapshot(&endpoint)?
                        .ok_or(Error::Revoked)?
                        .source;
                    let token = format!("request-{}", self.requests.len());
                    self.admissions
                        .push(json!({"caller":caller,"source":source,"token":token}));
                    self.requests.insert(token, request);
                }
            }
            Command::Script(ScriptCommand::Observe) => {}
            Command::Script(ScriptCommand::Approval { caller }) => {
                return Ok(serde_json::to_value(
                    self.coordinator.approval(&self.endpoint(&caller)?)?,
                )
                .expect("approval serializes"));
            }
            Command::Script(ScriptCommand::Pump { turns }) => {
                if turns > 512 {
                    return Err(Error::Capacity);
                }
                for _ in 0..turns {
                    self.coordinator.turn();
                }
            }
            Command::Script(ScriptCommand::Send { request, event }) => {
                self.requests
                    .get(&request)
                    .ok_or(Error::Revoked)?
                    .send(Frame::new(
                        &serde_json::to_vec(&event).expect("JSON value"),
                    )?)?;
            }
            Command::Script(ScriptCommand::Hold { caller }) => {
                let endpoint = self.endpoint(&caller)?;
                let source = self
                    .coordinator
                    .snapshot(&endpoint)?
                    .ok_or(Error::Revoked)?
                    .source;
                let delivery = self
                    .coordinator
                    .take_delivery(&endpoint)?
                    .ok_or(Error::InvalidInput)?;
                let token = format!("delivery-{}", self.next_delivery);
                self.next_delivery += 1;
                let value = json!({"token":token,"event_id":delivery.event_id()});
                self.deliveries.insert(token, (caller, source, delivery));
                return Ok(value);
            }
            Command::Script(ScriptCommand::Release { delivery }) => {
                let (caller, source, envelope) =
                    self.deliveries.remove(&delivery).ok_or(Error::Revoked)?;
                let event_id = self.coordinator.deliver(envelope)?;
                self.callbacks
                    .push(json!({"caller":caller,"source":source,"event_id":event_id}));
            }
        }
        Ok(Value::Null)
    }
    fn response(&self, result: Result<Value, Error>) -> Value {
        let (status, value) = match result {
            Ok(value) => ("ok", value),
            Err(error) => (
                match error {
                    Error::Revoked => "revoked",
                    Error::Stopped => "stopped",
                    Error::Capacity => "capacity",
                    _ => "denied",
                },
                Value::Null,
            ),
        };
        let snapshots: BTreeMap<_, _> = self
            .endpoints
            .iter()
            .map(|(name, endpoint)| {
                (
                    name,
                    self.coordinator
                        .snapshot(endpoint)
                        .expect("registered endpoint"),
                )
            })
            .collect();
        json!({"status":status,"active_grants":self.coordinator.active_grants(),"snapshots":snapshots,"requests":self.admissions,"callbacks":self.callbacks,"value":value})
    }
}
fn main() -> Result<(), Box<dyn std::error::Error>> {
    // Same compiled source/SDK binding used by existing scripted host examples.
    eprintln!("{}", env!("UZEL_BINDING"));
    let mut coordinator = Coordinator::new(100);
    let endpoints = ["A", "B"]
        .into_iter()
        .map(|name| Ok((name.into(), coordinator.register(name)?)))
        .collect::<Result<_, Error>>()?;
    let mut adapter = Adapter {
        coordinator,
        endpoints,
        requests: BTreeMap::new(),
        deliveries: BTreeMap::new(),
        next_delivery: 0,
        admissions: vec![],
        callbacks: vec![],
    };
    let mut input = io::stdin().lock();
    let mut output = io::stdout().lock();
    for _ in 0..512 {
        let mut line = vec![];
        use std::io::Read;
        if input.by_ref().take(65_537).read_until(b'\n', &mut line)? == 0 {
            break;
        }
        if line.len() > 65_536 || !line.ends_with(b"\n") {
            return Err("command framing/cap".into());
        }
        let result = serde_json::from_slice(&line)
            .map_err(|_| Error::InvalidInput)
            .and_then(|command| adapter.execute(command));
        let row = serde_json::to_vec(&adapter.response(result))?;
        if row.len() + 1 > 65_536 {
            return Err("response cap".into());
        }
        output.write_all(&row)?;
        output.write_all(b"\n")?;
        output.flush()?;
    }
    Ok(())
}
