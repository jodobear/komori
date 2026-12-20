//! Trusted fixed-panel Linux private-pipe backend. No GUI or sockets.
#![forbid(unsafe_code)]
use applecider_uzel::lifecycle::{CallerCommand, Coordinator, Decision, Endpoint, Phase};
use applecider_uzel::{Error, Frame, Request};
use serde_json::{Value, json};
use std::collections::VecDeque;
use std::fs::{File, OpenOptions};
use std::io::{self, Read, Write};
use std::os::unix::fs::OpenOptionsExt;
use std::time::{Duration, Instant};
const INPUT_BYTES: usize = 32;
const QUEUE: usize = 16;
const OUTPUT_BYTES: usize = 16 * 1024;
const OUTPUT_WAIT: Duration = Duration::from_millis(200);
const AUTHOR: &str = "385c3a6ec0b9d57a4330dbd6284989be5bd00e41c535f9ca39b6ae7c521b81cd";
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Verb {
    Approve,
    ApproveExpiring,
    Deny,
    Suspend,
    Reconnect,
    Close,
    Next,
    Quit,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Command {
    verb: Verb,
    slot: usize,
}
fn parse(line: &[u8]) -> Result<Command, &'static str> {
    if line == b"quit\n" {
        return Ok(Command {
            verb: Verb::Quit,
            slot: 0,
        });
    }
    for (name, verb) in [
        ("approve", Verb::Approve),
        ("approve-expiring", Verb::ApproveExpiring),
        ("deny", Verb::Deny),
        ("suspend", Verb::Suspend),
        ("reconnect", Verb::Reconnect),
        ("close", Verb::Close),
        ("next", Verb::Next),
    ] {
        for (slot, label) in ["A", "B"].iter().enumerate() {
            if line == format!("{name} {label}\n").as_bytes() {
                return Ok(Command { verb, slot });
            }
        }
    }
    Err("InvalidCommand")
}
#[derive(Default)]
struct Input {
    partial: Vec<u8>,
    commands: VecDeque<Command>,
}
impl Input {
    fn feed(&mut self, bytes: &[u8]) -> Result<(), &'static str> {
        for byte in bytes {
            if self.partial.len() == INPUT_BYTES {
                return Err("CommandTooLong");
            }
            self.partial.push(*byte);
            if *byte == b'\n' {
                let command = parse(&self.partial)?;
                if self.commands.len() == QUEUE {
                    return Err("QueueFull");
                }
                self.commands.push_back(command);
                self.partial.clear();
            }
        }
        Ok(())
    }
    fn eof(&self) -> &'static str {
        if self.partial.is_empty() {
            "InputEof"
        } else {
            "TruncatedCommand"
        }
    }
}
struct Source {
    request: Request,
    ordinal: usize,
    fixture: usize,
}
struct Owner {
    coordinator: Coordinator,
    endpoints: [Endpoint; 2],
    sources: [Option<Source>; 2],
    ordinals: [usize; 2],
    admitted: usize,
    seq: u64,
    ack: u64,
    now: Duration,
    stopped: bool,
    fixtures: Value,
    last_expired: bool,
    admission_at: Option<Duration>,
}
impl Owner {
    fn new() -> Self {
        let mut coordinator = Coordinator::new(100);
        let endpoints = [
            coordinator.register("A").expect("fixed A"),
            coordinator.register("B").expect("fixed B"),
        ];
        Self {
            coordinator,
            endpoints,
            sources: [None, None],
            ordinals: [0, 0],
            admitted: 0,
            seq: 0,
            ack: 0,
            now: Duration::ZERO,
            stopped: false,
            last_expired: false,
            admission_at: None,
            fixtures: serde_json::from_str(include_str!("../../dev/headless/signed-fixtures.json"))
                .expect("sealed fixtures"),
        }
    }
    fn advance(&mut self, now: Duration) -> Result<bool, Error> {
        let before = self
            .endpoints
            .each_ref()
            .map(|e| self.coordinator.phase(e).expect("registered"));
        self.coordinator.advance(now)?;
        self.now = now;
        self.last_expired = false;
        let mut changed = false;
        for (i, e) in self.endpoints.iter().enumerate() {
            let phase = self.coordinator.phase(e)?;
            if phase == Phase::Expired {
                self.sources[i] = None;
                if before[i] != Phase::Expired {
                    self.last_expired = true;
                    changed = true;
                }
            }
            if phase == Phase::TimedOut && before[i] != Phase::TimedOut {
                changed = true;
            }
        }
        Ok(changed)
    }
    fn stop(&mut self) {
        self.coordinator.stop();
        self.sources = [None, None];
        self.stopped = true;
    }
    // Cancel before advance: advance also pumps source input. Authority stays in
    // Coordinator; only actual source senders and display IDs live here.
    fn command(
        &mut self,
        command: Command,
        clock: impl Fn() -> Duration,
    ) -> (Option<String>, Vec<Value>) {
        self.admission_at = None;
        self.ack += 1;
        let i = command.slot;
        let endpoint = &self.endpoints[i];
        let result = match command.verb {
            Verb::Quit => {
                self.stop();
                Ok(())
            }
            Verb::Deny => self.coordinator.decide(endpoint, Decision::Deny),
            Verb::Suspend => self.coordinator.suspend(endpoint),
            Verb::Close => self
                .coordinator
                .command(endpoint, CallerCommand::Close)
                .map(|_| ()),
            _ => Ok(()),
        };
        if result.is_ok() && matches!(command.verb, Verb::Deny | Verb::Suspend | Verb::Close) {
            self.sources[i] = None;
        }
        // Even refused cancellation must advance sibling deadlines. Preserve
        // cancellation-before-pump order and report the original refusal.
        let advanced = self.advance(clock());
        if let Err(e) = result {
            return (Some(e.to_string()), vec![]);
        }
        if let Err(e) = advanced {
            return (Some(e.to_string()), vec![]);
        }
        match self.execute(command, clock) {
            Ok(d) => (None, d),
            Err(e) => (Some(e), vec![]),
        }
    }
    fn execute(
        &mut self,
        command: Command,
        clock: impl Fn() -> Duration,
    ) -> Result<Vec<Value>, String> {
        let i = command.slot;
        let endpoint = self.endpoints[i].clone();
        let result: Result<(), Error> = match command.verb {
            Verb::Approve => self.coordinator.decide(
                &endpoint,
                Decision::Allow {
                    source: format!("wss://r{}.example/", i + 1),
                    author: AUTHOR.into(),
                },
            ),
            Verb::ApproveExpiring => self.coordinator.approve_until(
                &endpoint,
                &format!("wss://r{}.example/", i + 1),
                AUTHOR,
                self.now
                    .checked_add(Duration::from_secs(1))
                    .ok_or("Capacity")?,
            ),
            Verb::Reconnect => {
                self.advance(clock()).map_err(|e| e.to_string())?;
                let admission_at = self.now;
                let admission = self
                    .coordinator
                    .command(&endpoint, CallerCommand::Reconnect);
                // A descheduled owner cannot acknowledge admission using an old
                // sample. Stop the new grant before exposing it if age exceeds
                // the frozen 20 ms admission budget.
                let observed = clock();
                if observed.saturating_sub(self.now) > Duration::from_millis(20) {
                    self.stop();
                    return Err("ClockSampleExpired".into());
                }
                // Final sample can cross an approval deadline within that budget.
                self.advance(observed).map_err(|e| e.to_string())?;
                admission.and_then(|peer| {
                    if self.coordinator.approval(&endpoint)?.is_none() {
                        return Err(Error::Revoked);
                    }
                    if let Some(peer) = peer {
                        let request = peer.request()?;
                        self.ordinals[i] += 1;
                        self.admitted += 1;
                        self.admission_at = Some(admission_at);
                        self.sources[i] = Some(Source {
                            request,
                            ordinal: self.ordinals[i],
                            fixture: 0,
                        });
                    }
                    Ok(())
                })
            }
            Verb::Next => {
                let snapshot = self
                    .coordinator
                    .snapshot(&endpoint)
                    .map_err(|e| e.to_string())?
                    .ok_or("Revoked")?;
                if let Some(error) = snapshot.terminal {
                    return Err(error.to_string());
                }
                let source = self.sources[i].as_mut().ok_or("Revoked")?;
                let order = if i == 0 {
                    ["OLD_41", "HIGH_42", "LOW_42"]
                } else {
                    ["HIGH_42", "LOW_42", "OLD_41"]
                };
                let key = order.get(source.fixture).ok_or("FixtureExhausted")?;
                let bytes = serde_json::to_vec(&self.fixtures[key]).expect("JSON fixture");
                source
                    .request
                    .send(Frame::new(&bytes).map_err(|e| e.to_string())?)
                    .map_err(|e| e.to_string())?;
                source.fixture += 1;
                self.advance(clock()).map_err(|e| e.to_string())?;
                Ok(())
            }
            _ => Ok(()),
        };
        result.map_err(|e| e.to_string())?;
        let mut deliveries = vec![];
        if command.verb == Verb::Next {
            while let Some(envelope) = self
                .coordinator
                .take_delivery(&endpoint)
                .map_err(|e| e.to_string())?
            {
                let id = self
                    .coordinator
                    .deliver(envelope)
                    .map_err(|e| e.to_string())?;
                deliveries.push(
                    json!({"slot": (["A", "B"][i]), "incarnation": self.incarnation(i), "id": id}),
                );
            }
        }
        Ok(deliveries)
    }
    fn incarnation(&self, i: usize) -> Option<String> {
        self.sources[i]
            .as_ref()
            .map(|s| format!("{}{}", ["A", "B"][i], s.ordinal))
    }
    fn record(
        &mut self,
        event: &str,
        ack: Option<u64>,
        error: Option<String>,
        deliveries: Vec<Value>,
    ) -> Vec<u8> {
        let panels: serde_json::Map<_, _> = self
            .endpoints
            .iter()
            .enumerate()
            .map(|(i, e)| {
                let mut snapshot = self.coordinator.snapshot(e).expect("registered");
                if let Some(s) = &mut snapshot {
                    s.cache.sort_by(|a, b| a.0.id.cmp(&b.0.id));
                }
                (
                    ["A", "B"][i].into(),
                    json!({"phase": self.coordinator.phase(e).expect("registered"),
                "approved": self.coordinator.approval(e).expect("registered").is_some(),
                "incarnation": self.incarnation(i), "snapshot": snapshot}),
                )
            })
            .collect();
        // New-read ACKs anchor the read deadline. Panels include the final
        // post-admission expiry sweep; subsequent turns keep its later clock.
        let elapsed = if event == "ack" {
            self.admission_at.take().unwrap_or(self.now)
        } else {
            self.now
        };
        let value = json!({"v":1,"seq":self.seq,"ack":ack,"event":event,"error":error,
            "elapsed_ms":elapsed.as_millis(),"stopped":self.stopped,"active":self.coordinator.active_grants(),
            "admitted":self.admitted,"panels":panels,"deliveries":deliveries});
        self.seq += 1;
        let mut bytes = serde_json::to_vec(&value).expect("record serializes");
        bytes.push(b'\n');
        bytes
    }
}
struct Output {
    rows: VecDeque<Vec<u8>>,
    offset: usize,
    last_progress: Instant,
}
impl Output {
    fn new() -> Self {
        Self {
            rows: VecDeque::new(),
            offset: 0,
            last_progress: Instant::now(),
        }
    }
    fn push(&mut self, row: Vec<u8>) -> io::Result<()> {
        if row.len() > OUTPUT_BYTES || self.rows.len() == QUEUE {
            return Err(io::Error::other("OutputBlocked"));
        }
        if self.rows.is_empty() {
            self.last_progress = Instant::now();
        }
        self.rows.push_back(row);
        Ok(())
    }
    fn drain(&mut self, file: &mut impl Write) -> io::Result<()> {
        while let Some(row) = self.rows.front() {
            match file.write(&row[self.offset..]) {
                Ok(0) => return Err(io::Error::new(io::ErrorKind::WriteZero, "output closed")),
                Ok(n) => {
                    self.offset += n;
                    self.last_progress = Instant::now();
                    if self.offset == row.len() {
                        self.rows.pop_front();
                        self.offset = 0;
                    }
                }
                Err(e)
                    if matches!(
                        e.kind(),
                        io::ErrorKind::WouldBlock | io::ErrorKind::Interrupted
                    ) =>
                {
                    break;
                }
                Err(e) => return Err(e),
            }
        }
        if !self.rows.is_empty() && self.last_progress.elapsed() >= OUTPUT_WAIT {
            return Err(io::Error::other("OutputBlocked"));
        }
        Ok(())
    }
}
// Linux O_NONBLOCK on independent file descriptions; inherited flags unchanged.
fn pipe(fd: u8, write: bool) -> io::Result<File> {
    OpenOptions::new()
        .read(!write)
        .write(write)
        .custom_flags(0x800)
        .open(format!("/proc/self/fd/{fd}"))
}
fn run(owner: &mut Owner) -> io::Result<i32> {
    let mut input = pipe(0, false)?;
    let mut stdout = pipe(1, true)?;
    let start = Instant::now();
    let mut reader = Input::default();
    let mut output = Output::new();
    output.push(owner.record("ready", None, None, vec![]))?;
    let mut final_code = None;
    let mut final_at = None;
    loop {
        if let Err(e) = output.drain(&mut stdout) {
            owner.stop();
            return Err(e);
        }
        if let Some(code) = final_code {
            if output.rows.is_empty() {
                return Ok(code);
            }
            if final_at.is_some_and(|t: Instant| t.elapsed() >= OUTPUT_WAIT) {
                return Err(io::Error::other("OutputBlocked"));
            }
        } else {
            let mut bytes = [0; 1024];
            let failure = match input.read(&mut bytes) {
                Ok(0) if reader.commands.is_empty() => Some(reader.eof()),
                Ok(0) => None,
                Ok(n) => reader.feed(&bytes[..n]).err(),
                Err(e)
                    if matches!(
                        e.kind(),
                        io::ErrorKind::WouldBlock | io::ErrorKind::Interrupted
                    ) =>
                {
                    None
                }
                Err(_) => Some("InputFailed"),
            };
            if let Some(error) = failure {
                owner.stop();
                owner.advance(start.elapsed()).map_err(io::Error::other)?;
                output.push(owner.record("stopped", None, Some(error.into()), vec![]))?;
                final_code = Some(2);
                final_at = Some(Instant::now());
            } else if let Some(command) = reader.commands.pop_front() {
                let (error, deliveries) = owner.command(command, || start.elapsed());
                output.push(owner.record(
                    if owner.stopped { "stopped" } else { "ack" },
                    Some(owner.ack),
                    error,
                    deliveries,
                ))?;
                if owner.stopped {
                    final_code = Some(if command.verb == Verb::Quit { 0 } else { 2 });
                    final_at = Some(Instant::now());
                }
            } else if owner.advance(start.elapsed()).map_err(io::Error::other)? {
                let event = if owner.last_expired {
                    "expired"
                } else {
                    "timeout"
                };
                output.push(owner.record(event, None, None, vec![]))?;
            }
        }
        std::thread::sleep(Duration::from_millis(2));
    }
}
fn main() {
    if std::env::args_os()
        .skip(1)
        .eq([std::ffi::OsString::from("--build-binding")])
    {
        println!("{}", env!("UZEL_DESKTOP_BINDING"));
        return;
    }
    if std::env::args_os().len() != 1 {
        std::process::exit(2);
    }
    let mut owner = Owner::new();
    let result = run(&mut owner);
    owner.stop();
    match result {
        Ok(code) => std::process::exit(code),
        Err(error) => {
            eprintln!("{error}");
            std::process::exit(2);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn cmd(owner: &mut Owner, line: &[u8], ms: u64) -> (Option<String>, Vec<Value>) {
        owner.command(parse(line).unwrap(), || Duration::from_millis(ms))
    }
    fn active() -> Owner {
        let mut o = Owner::new();
        assert_eq!(cmd(&mut o, b"approve A\n", 0).0, None);
        assert_eq!(o.coordinator.active_grants(), 0);
        assert_eq!(cmd(&mut o, b"reconnect A\n", 0).0, None);
        o
    }
    #[test]
    fn strict_bytes_and_bounded_input() {
        for bad in [
            b"approve A\r\n".as_slice(),
            b"approve A\0\n",
            b"\xff\n",
            b" approve A\n",
            b"approve  A\n",
            b"approve A \n",
            b"APPROVE A\n",
            b"next C\n",
            b"quit A\n",
        ] {
            assert_eq!(Input::default().feed(bad), Err("InvalidCommand"));
        }
        let mut i = Input::default();
        assert_eq!(i.feed(&[b'x'; 32]), Ok(()));
        assert_eq!(i.feed(b"x"), Err("CommandTooLong"));
        assert_eq!(i.eof(), "TruncatedCommand");
        let mut i = Input::default();
        for _ in 0..16 {
            i.feed(b"next A\n").unwrap();
        }
        assert_eq!(i.feed(b"next A\n"), Err("QueueFull"));
        assert_eq!(i.commands.len(), 16);
    }
    #[test]
    fn real_delivery_isolation_denial_and_renewal() {
        let mut o = active();
        let id = o.sources[0].as_ref().unwrap().request.id;
        cmd(&mut o, b"reconnect A\n", 0);
        assert_eq!(o.admitted, 1);
        assert_eq!(o.sources[0].as_ref().unwrap().request.id, id);
        assert_eq!(cmd(&mut o, b"approve A\n", 0).0, Some("Revoked".into()));
        cmd(&mut o, b"approve B\n", 0);
        cmd(&mut o, b"reconnect B\n", 0);
        let d = cmd(&mut o, b"next A\n", 0).1;
        assert_eq!(d[0]["id"], o.fixtures["OLD_41"]["id"]);
        assert_eq!(
            o.coordinator
                .snapshot(&o.endpoints[0])
                .unwrap()
                .unwrap()
                .results,
            vec![o.fixtures["OLD_41"]["id"].as_str().unwrap().to_owned()]
        );
        assert_eq!(cmd(&mut o, b"next B\n", 0).1.len(), 1);
        let sibling =
            serde_json::to_value(o.coordinator.snapshot(&o.endpoints[1]).unwrap()).unwrap();
        assert_eq!(cmd(&mut o, b"deny A\n", 0).0, None);
        assert!(o.sources[0].is_none());
        assert_eq!(o.coordinator.phase(&o.endpoints[0]), Ok(Phase::Denied));
        assert!(o.coordinator.snapshot(&o.endpoints[0]).unwrap().is_none());
        assert_eq!(
            sibling,
            serde_json::to_value(o.coordinator.snapshot(&o.endpoints[1]).unwrap()).unwrap()
        );
        assert_eq!(cmd(&mut o, b"reconnect A\n", 0).0, Some("Revoked".into()));
        cmd(&mut o, b"approve A\n", 0);
        cmd(&mut o, b"reconnect A\n", 0);
        assert_ne!(id, o.sources[0].as_ref().unwrap().request.id);
        assert_eq!(o.incarnation(0).as_deref(), Some("A2"));
        assert_eq!(
            o.coordinator
                .snapshot(&o.endpoints[0])
                .unwrap()
                .unwrap()
                .revision,
            0
        );
        assert_eq!(cmd(&mut o, b"next A\n", 0).1.len(), 1);
        cmd(&mut o, b"close A\n", 0);
        assert_eq!(cmd(&mut o, b"approve A\n", 0).0, Some("Revoked".into()));
    }
    #[test]
    fn populated_timeout_retains_actual_state_and_source() {
        let mut o = active();
        cmd(&mut o, b"next A\n", 0);
        let before = o.coordinator.snapshot(&o.endpoints[0]).unwrap().unwrap();
        assert!(!o.advance(Duration::from_millis(4999)).unwrap());
        assert!(o.advance(Duration::from_millis(5000)).unwrap());
        let after = o.coordinator.snapshot(&o.endpoints[0]).unwrap().unwrap();
        assert_eq!(before.results, after.results);
        assert_eq!(before.revision, after.revision);
        assert_eq!(
            serde_json::to_value(before.cache).unwrap(),
            serde_json::to_value(after.cache).unwrap()
        );
        assert_eq!(after.terminal, Some(Error::Timeout));
        assert!(!after.pending_read);
        assert_eq!(o.coordinator.phase(&o.endpoints[0]), Ok(Phase::TimedOut));
        assert!(o.sources[0].is_some());
        assert_eq!(cmd(&mut o, b"next A\n", 5000).0, Some("Timeout".into()));
        cmd(&mut o, b"reconnect A\n", 5000);
        assert_eq!(o.admitted, 1);
    }
    #[test]
    fn cancellation_precedes_clock_pump() {
        let mut o = active();
        let bytes = serde_json::to_vec(&o.fixtures["OLD_41"]).unwrap();
        let retained = o.sources[0].take().unwrap();
        retained.request.send(Frame::new(&bytes).unwrap()).unwrap();
        let (error, deliveries) = o.command(parse(b"suspend A\n").unwrap(), || {
            assert_eq!(
                retained.request.send(Frame::new(&bytes).unwrap()),
                Err(Error::Revoked)
            );
            Duration::from_millis(5000)
        });
        assert_eq!(error, None);
        assert!(deliveries.is_empty());
        assert_eq!(o.coordinator.phase(&o.endpoints[0]), Ok(Phase::Suspended));
        assert_eq!(o.coordinator.active_grants(), 0);
        assert!(o.sources[0].is_none());
        assert_eq!(
            cmd(&mut o, b"reconnect A\n", 5000).0,
            Some("Revoked".into())
        );
    }
    #[test]
    fn fixture_exhaustion_retains_sender_and_profile_order() {
        let mut o = active();
        cmd(&mut o, b"approve B\n", 0);
        cmd(&mut o, b"reconnect B\n", 0);
        for _ in 0..3 {
            cmd(&mut o, b"next A\n", 0);
        }
        assert_eq!(cmd(&mut o, b"next B\n", 0).1.len(), 1);
        assert_eq!(cmd(&mut o, b"next B\n", 0).1.len(), 1);
        assert!(cmd(&mut o, b"next B\n", 0).1.is_empty());
        let before =
            serde_json::to_value(o.coordinator.snapshot(&o.endpoints[1]).unwrap()).unwrap();
        assert_eq!(before["current"], o.fixtures["LOW_42"]["id"]);
        assert_eq!(before["revision"], 3);
        assert_eq!(
            cmd(&mut o, b"next B\n", 0).0,
            Some("FixtureExhausted".into())
        );
        o.advance(Duration::from_secs(1)).unwrap();
        assert_eq!(
            before,
            serde_json::to_value(o.coordinator.snapshot(&o.endpoints[1]).unwrap()).unwrap()
        );
        assert!(o.sources[1].is_some());
    }
    #[test]
    fn stale_admission_sample_stops_before_acknowledgement() {
        let mut o = Owner::new();
        cmd(&mut o, b"approve A\n", 0);
        let count = std::cell::Cell::new(0);
        let (error, deliveries) = o.command(parse(b"reconnect A\n").unwrap(), || {
            let n = count.get();
            count.set(n + 1);
            Duration::from_millis(if n < 2 { 0 } else { 21 })
        });
        assert_eq!(error.as_deref(), Some("ClockSampleExpired"));
        assert!(deliveries.is_empty());
        assert!(o.stopped);
        assert_eq!(o.coordinator.active_grants(), 0);
        assert!(o.coordinator.approval(&o.endpoints[0]).unwrap().is_none());
    }
    #[test]
    fn unbounded_reconnect_preserves_read_timeout_anchor() {
        for last_ms in [0, 1] {
            let mut o = Owner::new();
            cmd(&mut o, b"approve A\n", 0);
            let count = std::cell::Cell::new(0);
            let (error, deliveries) = o.command(parse(b"reconnect A\n").unwrap(), || {
                let n = count.get();
                count.set(n + 1);
                Duration::from_millis(if n < 2 { 0 } else { last_ms })
            });
            assert_eq!(error, None);
            assert!(deliveries.is_empty());
            let ack: Value =
                serde_json::from_slice(&o.record("ack", Some(2), None, vec![])).unwrap();
            assert_eq!(ack["elapsed_ms"], 0);
            assert!(o.advance(Duration::from_secs(5)).unwrap());
            let timeout: Value =
                serde_json::from_slice(&o.record("timeout", None, None, vec![])).unwrap();
            assert_eq!(
                timeout["elapsed_ms"].as_u64().unwrap() - ack["elapsed_ms"].as_u64().unwrap(),
                5000
            );
            assert_eq!(timeout["panels"]["A"]["snapshot"]["terminal"], "Timeout");
        }
    }
    #[test]
    fn reconnect_final_sample_expires_populated_sibling_without_moving_read_anchor() {
        let mut o = Owner::new();
        cmd(&mut o, b"approve-expiring A\n", 0);
        cmd(&mut o, b"reconnect A\n", 0);
        cmd(&mut o, b"next A\n", 0);
        let bytes = serde_json::to_vec(&o.fixtures["HIGH_42"]).unwrap();
        o.sources[0]
            .as_ref()
            .unwrap()
            .request
            .send(Frame::new(&bytes).unwrap())
            .unwrap();
        o.coordinator.turn();
        let held = o
            .coordinator
            .take_delivery(&o.endpoints[0])
            .unwrap()
            .unwrap();
        let bytes = serde_json::to_vec(&o.fixtures["LOW_42"]).unwrap();
        o.sources[0]
            .as_ref()
            .unwrap()
            .request
            .send(Frame::new(&bytes).unwrap())
            .unwrap();
        cmd(&mut o, b"approve B\n", 0);
        let count = std::cell::Cell::new(0);
        let (error, deliveries) = o.command(parse(b"reconnect B\n").unwrap(), || {
            let n = count.get();
            count.set(n + 1);
            Duration::from_millis(if n < 2 { 999 } else { 1000 })
        });
        assert_eq!(error, None);
        assert!(deliveries.is_empty());
        let ack: Value =
            serde_json::from_slice(&o.record("ack", Some(o.ack), None, vec![])).unwrap();
        assert_eq!(ack["elapsed_ms"], 999);
        assert_eq!(
            ack["panels"]["A"],
            json!({"phase":"expired","approved":false,"incarnation":null,"snapshot":null})
        );
        assert_eq!(
            ack["panels"]["B"],
            json!({"phase":"active","approved":true,"incarnation":"B1","snapshot":{"results":[],"cache":[],"current":null,"revision":0,"diagnostics":[],"source":"wss://r2.example/","caller":"B","pending_read":true,"queued_callbacks":0,"terminal":null}})
        );
        assert!(o.sources[0].is_none());
        assert_eq!(o.coordinator.deliver(held), Err(Error::Revoked));
        assert!(!o.advance(Duration::from_millis(5998)).unwrap());
        assert!(o.advance(Duration::from_millis(5999)).unwrap());
        let timeout: Value =
            serde_json::from_slice(&o.record("timeout", None, None, vec![])).unwrap();
        assert_eq!(
            timeout["elapsed_ms"].as_u64().unwrap() - ack["elapsed_ms"].as_u64().unwrap(),
            5000
        );
        assert_eq!(timeout["panels"]["A"], ack["panels"]["A"]);
        assert_eq!(timeout["panels"]["B"]["snapshot"]["terminal"], "Timeout");
    }
    #[test]
    fn finite_approval_reconnect_final_sample_boundary() {
        for repeated in [false, true] {
            for final_ms in [999, 1000] {
                let mut o = Owner::new();
                cmd(&mut o, b"approve-expiring A\n", 0);
                cmd(&mut o, b"approve B\n", 0);
                cmd(&mut o, b"reconnect B\n", 0);
                cmd(&mut o, b"next B\n", 0);
                let sibling =
                    serde_json::to_value(o.coordinator.snapshot(&o.endpoints[1]).unwrap()).unwrap();
                let stale = if repeated {
                    cmd(&mut o, b"reconnect A\n", 0);
                    cmd(&mut o, b"next A\n", 0);
                    o.sources[0]
                        .as_ref()
                        .unwrap()
                        .request
                        .send(
                            Frame::new(&serde_json::to_vec(&o.fixtures["HIGH_42"]).unwrap())
                                .unwrap(),
                        )
                        .unwrap();
                    o.coordinator.turn();
                    o.coordinator.take_delivery(&o.endpoints[0]).unwrap()
                } else {
                    None
                };
                let admitted = o.admitted;
                let ordinal = o.ordinals[0];
                let count = std::cell::Cell::new(0);
                let (error, deliveries) = o.command(parse(b"reconnect A\n").unwrap(), || {
                    let n = count.get();
                    count.set(n + 1);
                    Duration::from_millis(if n < 2 { 999 } else { final_ms })
                });
                assert!(deliveries.is_empty());
                assert!(!o.stopped);
                assert_eq!(
                    serde_json::to_value(o.coordinator.snapshot(&o.endpoints[1]).unwrap()).unwrap(),
                    sibling
                );
                if final_ms == 999 {
                    assert_eq!(error, None);
                    assert_eq!(o.admitted, admitted + usize::from(!repeated));
                    assert!(o.sources[0].is_some());
                    assert_eq!(o.coordinator.phase(&o.endpoints[0]), Ok(Phase::Active));
                } else {
                    assert_eq!(error.as_deref(), Some("Revoked"));
                    assert_eq!(o.admitted, admitted);
                    assert_eq!(o.ordinals[0], ordinal);
                    assert!(o.sources[0].is_none());
                    assert!(o.coordinator.snapshot(&o.endpoints[0]).unwrap().is_none());
                    assert!(o.coordinator.approval(&o.endpoints[0]).unwrap().is_none());
                    assert_eq!(o.coordinator.phase(&o.endpoints[0]), Ok(Phase::Expired));
                    if let Some(stale) = stale {
                        assert_eq!(o.coordinator.deliver(stale), Err(Error::Revoked));
                    }
                    cmd(&mut o, b"approve A\n", 1000);
                    cmd(&mut o, b"reconnect A\n", 1000);
                    let fresh = o.coordinator.snapshot(&o.endpoints[0]).unwrap().unwrap();
                    assert_eq!(fresh.revision, 0);
                    assert!(fresh.results.is_empty());
                    assert!(fresh.cache.is_empty());
                    assert!(fresh.diagnostics.is_empty());
                    assert!(fresh.pending_read);
                    assert_eq!(fresh.queued_callbacks, 0);
                    assert_eq!(fresh.terminal, None);
                }
            }
        }
    }
    fn refused_command_advances_sibling(verb: &[u8]) {
        let mut o = Owner::new();
        cmd(&mut o, b"close A\n", 0);
        cmd(&mut o, b"approve B\n", 0);
        cmd(&mut o, b"reconnect B\n", 0);
        cmd(&mut o, b"next B\n", 0);
        let before = o.coordinator.snapshot(&o.endpoints[1]).unwrap().unwrap();
        let bytes = serde_json::to_vec(&o.fixtures["LOW_42"]).unwrap();
        let source = o.sources[1].as_ref().unwrap();
        source.request.send(Frame::new(&bytes).unwrap()).unwrap();
        o.coordinator.turn();
        let held = o
            .coordinator
            .take_delivery(&o.endpoints[1])
            .unwrap()
            .unwrap();
        assert_eq!(cmd(&mut o, verb, 4999).0, Some("Revoked".into()));
        let near = o.coordinator.snapshot(&o.endpoints[1]).unwrap().unwrap();
        assert!(near.pending_read);
        assert_eq!(near.terminal, None);
        o.sources[1]
            .as_ref()
            .unwrap()
            .request
            .send(Frame::new(&bytes).unwrap())
            .unwrap();
        assert_eq!(cmd(&mut o, verb, 5000).0, Some("Revoked".into()));
        let after = o.coordinator.snapshot(&o.endpoints[1]).unwrap().unwrap();
        assert_eq!(o.now, Duration::from_millis(5000));
        assert_eq!(after.terminal, Some(Error::Timeout));
        assert!(!after.pending_read);
        assert_eq!(after.revision, near.revision);
        assert_eq!(after.results, before.results);
        assert_eq!(o.coordinator.deliver(held), Err(Error::Timeout));
        assert_eq!(
            o.sources[1]
                .as_ref()
                .unwrap()
                .request
                .send(Frame::new(&bytes).unwrap()),
            Err(Error::Revoked)
        );
        assert_eq!(cmd(&mut o, verb, 6000).0, Some("Revoked".into()));
        assert_eq!(o.now, Duration::from_secs(6));
    }
    #[test]
    fn refused_cancellation_advances_sibling_deadline_and_discards_stale_work() {
        refused_command_advances_sibling(b"deny A\n");
    }
    #[test]
    fn refused_approval_advances_sibling_nearest_control() {
        refused_command_advances_sibling(b"approve A\n");
    }
    struct Blocked;
    impl Write for Blocked {
        fn write(&mut self, _: &[u8]) -> io::Result<usize> {
            Err(io::ErrorKind::WouldBlock.into())
        }
        fn flush(&mut self) -> io::Result<()> {
            Ok(())
        }
    }
    #[test]
    fn output_bounds_and_blocked_deadline() {
        let mut out = Output::new();
        for _ in 0..QUEUE {
            out.push(vec![0; OUTPUT_BYTES]).unwrap();
        }
        assert!(out.push(vec![0]).is_err());
        out.last_progress = Instant::now() - OUTPUT_WAIT;
        assert!(out.drain(&mut Blocked).is_err());
        assert_eq!(out.rows.len(), QUEUE);
        assert!(Output::new().push(vec![0; OUTPUT_BYTES + 1]).is_err());
    }
}
