//! Synchronous, host-owned Alice profile reads over bounded scripted peers.
//! Trusted host setup owns bindings and clock. Callers receive opaque handles.
#![forbid(unsafe_code)]

pub mod admission;
pub mod lifecycle;
pub mod sessions;

use applecider::event::VerifiedEvent;
use applecider::profile::ProfileSlot;
use applecider::relay::RelayIdentity;
use applecider::store::{EventStore, ProfileView};
use applecider::streams::{BoxStream, Capacity};
use applecider::{Event, Filter};
use serde::Serialize;
use std::collections::VecDeque;
use std::rc::Rc;
use std::sync::mpsc::{self, Receiver, SyncSender, TryRecvError, TrySendError};
use std::sync::{
    Arc,
    atomic::{AtomicBool, Ordering},
};
use std::time::Duration;

// Approval and grant admission share the SDK's exact author spelling rule.
// Validate both URL representations before authority, store or demand exists.
fn validate_binding(source: &str, author: &str) -> Result<RelayIdentity, Error> {
    if source.len() > 256 || author.len() != 64 {
        return Err(Error::InvalidBinding);
    }
    let source = RelayIdentity::try_new(source).map_err(|_| Error::InvalidBinding)?;
    if source.as_str().len() > 256 {
        return Err(Error::InvalidBinding);
    }
    ProfileSlot::new(author).map_err(|_| Error::InvalidBinding)?;
    Ok(source)
}

pub const RECORD_BYTES: usize = 65_536;
pub const QUEUE_RECORDS: usize = 16;
pub const TURN_INPUTS: usize = 8;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
pub enum Error {
    Revoked,
    Capacity,
    InvalidBinding,
    InvalidInput,
    Unmatched,
    HistoryLost,
    Timeout,
    PeerClosed,
    Stopped,
}
impl std::fmt::Display for Error {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{self:?}")
    }
}
impl std::error::Error for Error {}

/// Capability issued only by trusted host binding. Cannot select another grant.
#[derive(Clone)]
pub struct Handle {
    owner: Rc<()>,
    id: u64,
}

/// Bounded input allocated only after length admission. Test transport only.
pub struct Frame(Vec<u8>);
impl Frame {
    pub fn new(raw: &[u8]) -> Result<Self, Error> {
        if raw.len() > RECORD_BYTES {
            return Err(Error::Capacity);
        }
        Ok(Self(raw.to_vec()))
    }
}

/// Source-bound pending response sender. It carries no caller-granted authority.
pub struct Request {
    pub id: u64,
    tx: SyncSender<Frame>,
    overflow: Arc<AtomicBool>,
}
impl Request {
    pub fn send(&self, frame: Frame) -> Result<(), Error> {
        self.tx.try_send(frame).map_err(|e| match e {
            TrySendError::Full(_) => {
                self.overflow.store(true, Ordering::SeqCst);
                Error::Capacity
            }
            TrySendError::Disconnected(_) => Error::Revoked,
        })
    }
}
/// Trusted scripted source receives admitted requests. Callers never receive this.
pub struct Peer {
    rx: Receiver<Request>,
}
impl Peer {
    pub fn request(&self) -> Result<Request, Error> {
        self.rx.try_recv().map_err(|_| Error::PeerClosed)
    }
}

#[derive(Clone, Debug, Serialize)]
pub struct Snapshot {
    pub results: Vec<String>,
    pub cache: Vec<(Event, Vec<String>)>,
    pub current: Option<String>,
    pub revision: u64,
    pub diagnostics: Vec<Error>,
    pub source: String,
    pub caller: String,
    pub pending_read: bool,
    pub queued_callbacks: usize,
    pub terminal: Option<Error>,
}

/// Delivery envelope retains original capability across revocation/reopen.
pub struct Delivery {
    handle: Handle,
    id: String,
}
impl Delivery {
    pub fn event_id(&self) -> &str {
        &self.id
    }
}

struct Pending {
    rx: Receiver<Frame>,
    deadline: Duration,
    overflow: Arc<AtomicBool>,
}
struct Grant {
    id: u64,
    caller: String,
    source: RelayIdentity,
    author: String,
    store: EventStore,
    _profile: BoxStream<ProfileView>,
    requests: SyncSender<Request>,
    pending: Option<Pending>,
    deliveries: VecDeque<Delivery>,
    results: Vec<String>,
    diagnostics: Vec<Error>,
    terminal: Option<Error>,
    commits: usize,
}
impl Grant {
    fn fail(&mut self, reason: Error) {
        self.terminal = Some(reason);
        self.pending = None;
        self.deliveries.clear();
    }
}

/// Single owner performs admission, verified commit, delivery and invalidation.
/// At most two grant slots; no retired store/tombstone accumulation.
pub struct Host {
    owner: Rc<()>,
    grants: Vec<Grant>,
    next: u64,
    now: Duration,
    unix: u64,
    stopped: bool,
    cursor: usize,
    pub control_checks: u64,
    pub max_turn_inputs: usize,
    pub callbacks: u64,
}
impl Host {
    pub fn new(unix: u64) -> Self {
        Self {
            owner: Rc::new(()),
            grants: vec![],
            next: 1,
            now: Duration::ZERO,
            unix,
            stopped: false,
            cursor: 0,
            control_checks: 0,
            max_turn_inputs: 0,
            callbacks: 0,
        }
    }
    /// Trusted authentication setup binds one source and one author permanently.
    pub fn bind(
        &mut self,
        caller: &str,
        source: &str,
        author: &str,
    ) -> Result<(Handle, Peer), Error> {
        self.bind_with_event_budget(caller, source, author, 8)
    }
    /// Trusted setup may reduce retained events to 1..=8 per grant.
    /// Callers cannot change this budget through their handle.
    pub fn bind_with_event_budget(
        &mut self,
        caller: &str,
        source: &str,
        author: &str,
        event_budget: usize,
    ) -> Result<(Handle, Peer), Error> {
        if self.stopped {
            return Err(Error::Stopped);
        }
        if !(1..=8).contains(&event_budget) {
            return Err(Error::Capacity);
        }
        if self.grants.len() >= 2 {
            return Err(Error::Capacity);
        }
        if caller.is_empty() || caller.len() > 64 {
            return Err(Error::InvalidBinding);
        }
        let source = validate_binding(source, author)?;
        let mut store = EventStore::new()
            .with_event_capacity(Capacity::new(event_budget).expect("validated nonzero budget"));
        let profile = store
            .watch_profile(author)
            .map_err(|_| Error::InvalidBinding)?;
        let id = self.next;
        self.next = self.next.checked_add(1).ok_or(Error::Capacity)?;
        let (tx, rx) = mpsc::sync_channel(1);
        self.grants.push(Grant {
            id,
            caller: caller.into(),
            source,
            author: author.into(),
            store,
            _profile: profile,
            requests: tx,
            pending: None,
            deliveries: VecDeque::new(),
            results: vec![],
            diagnostics: vec![],
            terminal: None,
            commits: 0,
        });
        Ok((
            Handle {
                owner: self.owner.clone(),
                id,
            },
            Peer { rx },
        ))
    }
    fn index(&self, h: &Handle) -> Result<usize, Error> {
        if !Rc::ptr_eq(&self.owner, &h.owner) {
            return Err(Error::Revoked);
        }
        self.grants
            .iter()
            .position(|g| g.id == h.id)
            .ok_or(Error::Revoked)
    }
    fn active(&self, h: &Handle) -> Result<usize, Error> {
        let i = self.index(h)?;
        if self.grants[i]
            .pending
            .as_ref()
            .is_some_and(|p| p.overflow.load(Ordering::SeqCst))
        {
            return Err(Error::Capacity);
        }
        if let Some(e) = self.grants[i].terminal {
            return Err(e);
        }
        Ok(i)
    }
    pub fn read(&mut self, h: &Handle) -> Result<(), Error> {
        let i = self.active(h)?;
        let g = &mut self.grants[i];
        if g.pending.is_some() {
            return Err(Error::Capacity);
        }
        let deadline = self
            .now
            .checked_add(Duration::from_secs(5))
            .ok_or(Error::Capacity)?;
        let (tx, rx) = mpsc::sync_channel(QUEUE_RECORDS);
        let overflow = Arc::new(AtomicBool::new(false));
        g.requests
            .try_send(Request {
                id: g.id,
                tx,
                overflow: overflow.clone(),
            })
            .map_err(|error| match error {
                TrySendError::Full(_) => Error::Capacity,
                TrySendError::Disconnected(_) => Error::PeerClosed,
            })?;
        g.pending = Some(Pending {
            rx,
            deadline,
            overflow,
        });
        Ok(())
    }
    /// Trusted host advances controlled monotonic time; backward motion refused.
    pub fn advance(&mut self, now: Duration) -> Result<(), Error> {
        if now < self.now {
            return Err(Error::InvalidInput);
        }
        self.now = now;
        self.turn();
        Ok(())
    }
    /// One control check before at most eight input records, including invalids.
    pub fn turn(&mut self) {
        self.control_checks += 1;
        let mut count = 0;
        let len = self.grants.len();
        for offset in 0..len {
            let g = &mut self.grants[(self.cursor + offset) % len];
            if g.pending
                .as_ref()
                .is_some_and(|p| p.overflow.load(Ordering::SeqCst))
            {
                g.fail(Error::Capacity);
            }
            if g.pending.as_ref().is_some_and(|p| self.now >= p.deadline) {
                g.fail(Error::Timeout);
            }
            while count < TURN_INPUTS && g.terminal.is_none() {
                let Some(p) = &g.pending else {
                    break;
                };
                let frame = match p.rx.try_recv() {
                    Ok(f) => f,
                    Err(TryRecvError::Empty) => break,
                    Err(TryRecvError::Disconnected) => {
                        g.fail(Error::PeerClosed);
                        break;
                    }
                };
                count += 1;
                if g.diagnostics.len() >= QUEUE_RECORDS || g.deliveries.len() >= QUEUE_RECORDS {
                    g.fail(Error::Capacity);
                    break;
                }
                if let Err(error) = Self::ingest(g, frame, self.unix, &self.owner) {
                    if matches!(error, Error::HistoryLost | Error::Capacity) {
                        g.fail(error);
                    } else {
                        g.diagnostics.push(error);
                    }
                }
            }
        }
        self.cursor = if len == 0 { 0 } else { (self.cursor + 1) % len };
        self.max_turn_inputs = self.max_turn_inputs.max(count);
    }
    fn ingest(g: &mut Grant, frame: Frame, unix: u64, owner: &Rc<()>) -> Result<(), Error> {
        let event: Event = serde_json::from_slice(&frame.0).map_err(|_| Error::InvalidInput)?;
        let filter = Filter {
            authors: Some(vec![g.author.clone()]),
            kinds: Some(vec![0]),
            ..Filter::default()
        };
        if !filter.matches(&event) {
            return Err(Error::Unmatched);
        }
        let checked = VerifiedEvent::try_from(event).map_err(|_| Error::InvalidInput)?;
        // Cap total SDK commits, including duplicates, so SDK change history stays <=8.
        if g.commits >= 8 {
            return Err(Error::Capacity);
        }
        let before: Vec<_> = g
            .store
            .entries()
            .map(|(e, _)| e.as_event().id.clone())
            .collect();
        let id = checked.as_event().id.clone();
        let outcome = g.store.insert(checked, Some(g.source.clone()), unix);
        g.commits += 1;
        if outcome.dropped || before.iter().any(|id| g.store.get(id).is_none()) {
            return Err(Error::HistoryLost);
        }
        if outcome.future_dated {
            return Err(Error::InvalidInput);
        }
        if outcome.profile_changed {
            g.deliveries.push_back(Delivery {
                handle: Handle {
                    owner: owner.clone(),
                    id: g.id,
                },
                id,
            });
        }
        Ok(())
    }
    /// Trusted callback scheduler can hold an envelope while revoke occurs.
    pub fn take_delivery(&mut self, h: &Handle) -> Result<Option<Delivery>, Error> {
        let i = self.active(h)?;
        Ok(self.grants[i].deliveries.pop_front())
    }
    /// Recheck original grant immediately before callback. No source rebinding.
    pub fn deliver(&mut self, d: Delivery) -> Result<String, Error> {
        let i = self.active(&d.handle)?;
        let g = &mut self.grants[i];
        if g.results.len() >= QUEUE_RECORDS {
            g.fail(Error::Capacity);
            return Err(Error::Capacity);
        }
        g.results.push(d.id.clone());
        self.callbacks += 1;
        Ok(d.id)
    }
    pub fn snapshot(&self, h: &Handle) -> Result<Snapshot, Error> {
        let i = self.index(h)?;
        let g = &self.grants[i];
        let mut cache: Vec<_> = g
            .store
            .entries()
            .map(|(e, sources)| {
                (
                    e.as_event().clone(),
                    sources.iter().map(|s| s.as_str().into()).collect(),
                )
            })
            .collect();
        cache.sort_by(|a, b| a.0.id.cmp(&b.0.id));
        Ok(Snapshot {
            results: g.results.clone(),
            cache,
            current: g
                .store
                .profile(&g.author)
                .and_then(|p| p.current())
                .map(|v| v.as_event().id.clone()),
            revision: g.store.revision(),
            diagnostics: g.diagnostics.clone(),
            source: g.source.as_str().into(),
            caller: g.caller.clone(),
            pending_read: g.pending.is_some(),
            queued_callbacks: g.deliveries.len(),
            terminal: g.terminal,
        })
    }
    pub fn revoke(&mut self, h: &Handle) -> Result<(), Error> {
        let i = self.index(h)?;
        // Invalidate by removing incarnation before any later admission/delivery.
        self.grants.remove(i);
        Ok(())
    }
    pub fn stop(&mut self) {
        self.stopped = true;
        self.grants.clear();
    }
    pub fn active_grants(&self) -> usize {
        self.grants.len()
    }
}
