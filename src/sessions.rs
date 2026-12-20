//! Authority for verified documents. Only trusted native code issues prompts,
//! supplies time and binds an already authenticated document port. No wire API.
use crate::{Error, RECORD_BYTES, admission::Build, validate_binding};
use applecider::{
    Event, Filter, event::VerifiedEvent, relay::RelayIdentity, store::EventStore, streams::Capacity,
};
use std::{
    rc::Rc,
    time::{Duration, Instant},
};

/// Limits per host and per grant. One bounded, non-streaming profile operation.
pub const DOCUMENTS: usize = 8;
const EVENTS: usize = 8;
const READ_TIMEOUT: Duration = Duration::from_secs(5);

// An allocation cannot be reused while any stale token still refers to it.
// Never derive value equality for a token containing Rc<()>.
#[derive(Clone, Default)]
struct Id(Rc<()>);
impl Id {
    fn matches(&self, other: &Id) -> bool {
        Rc::ptr_eq(&self.0, &other.0)
    }
}

/// Unique document generation, held by the trusted adapter.
pub struct Port(Id);
/// An unanswered native decision. Consumed by approval.
pub struct Prompt(Id);
/// An approved, finite profile scope.
pub struct Grant(Id);
/// One outstanding operation. Cannot retarget another grant or read.
pub struct Read(Id);
/// Held callback, still subject to expiry and revocation at delivery.
pub struct Delivery {
    read: Id,
    id: String,
}

/// The only implemented trusted exercise is a kind-0 read for one author.
pub struct Scope {
    source: RelayIdentity,
    author: String,
    until: Duration,
}
impl Scope {
    pub fn source(&self) -> &str {
        self.source.as_str()
    }
    pub fn author(&self) -> &str {
        &self.author
    }
    pub fn until(&self) -> Duration {
        self.until
    }
}

/// A scoped projection. No unrestricted event store or ambient relay access.
#[derive(Debug, PartialEq, Eq)]
pub struct Profile {
    pub id: String,
    pub source: String,
}

struct Pending {
    id: Id,
    scope: Scope,
}
struct Operation {
    id: Id,
    deadline: Duration,
    cancel: Option<Box<dyn FnOnce()>>,
}
impl Drop for Operation {
    fn drop(&mut self) {
        if let Some(cancel) = self.cancel.take() {
            cancel();
        }
    }
}
struct Approved {
    id: Id,
    scope: Scope,
    store: EventStore,
    attempts: usize,
    operation: Option<Operation>,
    timeout: Option<Id>,
}
impl Approved {
    fn profile(&self) -> Option<Profile> {
        let event = self
            .store
            .profile(&self.scope.author)?
            .current()?
            .as_event();
        Some(Profile {
            id: event.id.clone(),
            source: self.scope.source().into(),
        })
    }
}
struct Document {
    port: Id,
    build: Build,
    prompt: Option<Pending>,
    active: Option<Approved>,
    disconnect: Option<Box<dyn FnOnce()>>,
}
impl Document {
    fn revoke(&mut self) {
        self.prompt = None;
        drop(self.active.take());
    }
}
impl Drop for Document {
    fn drop(&mut self) {
        self.revoke();
        if let Some(close) = self.disconnect.take() {
            close();
        }
    }
}

/// Single-threaded trusted owner. Schedule tick even when no renderer runs.
/// Cancellation and disconnect callbacks must be nonblocking and infallible.
pub struct Sessions {
    docs: Vec<Document>,
    clock: Box<dyn Fn() -> Duration>,
    now: Duration,
    stopped: bool,
}
impl Default for Sessions {
    fn default() -> Self {
        let start = Instant::now();
        Self::with_clock(move || start.elapsed())
    }
}
impl Sessions {
    /// Inject monotonic time only from a trusted host or deterministic test.
    pub fn with_clock(clock: impl Fn() -> Duration + 'static) -> Self {
        Self {
            docs: Vec::new(),
            clock: Box::new(clock),
            now: Duration::ZERO,
            stopped: false,
        }
    }
    pub fn len(&self) -> usize {
        self.docs.len()
    }
    pub fn is_empty(&self) -> bool {
        self.docs.is_empty()
    }

    /// Sweep all documents before any action, including one destined to fail.
    /// Grant retirement cancels even a pending replacement decision.
    pub fn tick(&mut self) -> Result<(), Error> {
        // Retiring an operation invokes trusted cancellation code. Resample
        // before accepting work. Each repeated pass removes at least one
        // operation, and no callbacks can re-enter this exclusive owner.
        loop {
            let mut cancelled = false;
            let now = (self.clock)();
            if now < self.now {
                return Err(Error::InvalidInput);
            }
            self.now = now;
            for d in &mut self.docs {
                if d.prompt.as_ref().is_some_and(|p| now >= p.scope.until) {
                    d.prompt = None;
                }
                if let Some(g) = &mut d.active {
                    if now >= g.scope.until {
                        cancelled |= g.operation.is_some();
                        d.revoke();
                    } else if g.operation.as_ref().is_some_and(|op| now >= op.deadline) {
                        cancelled = true;
                        let op = g.operation.take().expect("expired operation");
                        g.timeout = Some(op.id.clone());
                    }
                }
            }
            if !cancelled {
                return Ok(());
            }
        }
    }

    /// Bind only after verified handoff. On rejection the incoming port closes too.
    pub fn open(
        &mut self,
        build: Build,
        disconnect: impl FnOnce() + 'static,
    ) -> Result<Port, Error> {
        let doc = Document {
            port: Id::default(),
            build,
            disconnect: Some(Box::new(disconnect)),
            prompt: None,
            active: None,
        };
        self.tick()?;
        if self.stopped {
            return Err(Error::Stopped);
        }
        if self.len() >= DOCUMENTS {
            return Err(Error::Capacity);
        }
        let port = Port(doc.port.clone());
        self.docs.push(doc);
        Ok(port)
    }
    fn doc(&mut self, p: &Port) -> Result<&mut Document, Error> {
        self.docs
            .iter_mut()
            .find(|d| d.port.matches(&p.0))
            .ok_or(Error::Revoked)
    }
    /// Capture exactly the displayed scope. A newer prompt supersedes the old one.
    pub fn prompt(
        &mut self,
        port: &Port,
        source: &str,
        author: &str,
        ttl: Duration,
    ) -> Result<Prompt, Error> {
        self.tick()?;
        let source = validate_binding(source, author)?;
        let until = self
            .now
            .checked_add(ttl)
            .filter(|_| !ttl.is_zero())
            .ok_or(Error::InvalidInput)?;
        let id = Id::default();
        self.doc(port)?.prompt = Some(Pending {
            id: id.clone(),
            scope: Scope {
                source,
                author: author.into(),
                until,
            },
        });
        Ok(Prompt(id))
    }
    fn pending(&mut self, p: &Prompt) -> Result<&mut Document, Error> {
        self.tick()?;
        self.docs
            .iter_mut()
            .find(|d| d.prompt.as_ref().is_some_and(|q| q.id.matches(&p.0)))
            .ok_or(Error::Revoked)
    }
    /// Native UI displays these signed and host-selected fields together.
    pub fn inspect(&mut self, p: &Prompt) -> Result<(&Build, &Scope), Error> {
        let d = self.pending(p)?;
        Ok((&d.build, &d.prompt.as_ref().expect("matched prompt").scope))
    }
    /// Resolve only this outstanding prompt. Never attach a late decision to a new one.
    pub fn approve(&mut self, p: Prompt) -> Result<Grant, Error> {
        let d = self.pending(&p)?;
        drop(d.active.take());
        // Cancelling a previous read may have consumed the decision window.
        let d = self.pending(&p)?;
        let pending = d.prompt.take().expect("matched prompt");
        let id = Id::default();
        d.active = Some(Approved {
            id: id.clone(),
            scope: pending.scope,
            operation: None,
            timeout: None,
            attempts: 0,
            store: EventStore::new()
                .with_event_capacity(Capacity::new(EVENTS).expect("positive event budget")),
        });
        Ok(Grant(id))
    }
    /// Reject this precise prompt. Ignore stale UI callbacks.
    pub fn reject(&mut self, p: Prompt) -> Result<(), Error> {
        self.pending(&p)?.revoke();
        Ok(())
    }
    /// Explicit, document-wide withdrawal from trusted controls.
    pub fn deny(&mut self, port: &Port) -> Result<(), Error> {
        let sweep = self.tick();
        self.doc(port)?.revoke();
        sweep
    }
    /// Suspension requires fresh authorization before any later operation.
    pub fn suspend(&mut self, port: &Port) -> Result<(), Error> {
        self.deny(port)
    }
    fn granted(&mut self, g: &Grant) -> Result<&mut Approved, Error> {
        self.docs
            .iter_mut()
            .filter_map(|d| d.active.as_mut())
            .find(|a| a.id.matches(&g.0))
            .ok_or(Error::Revoked)
    }
    /// Retained data remains visible after a read timeout only until retirement.
    pub fn profile(&mut self, g: &Grant) -> Result<Option<Profile>, Error> {
        self.tick()?;
        Ok(self.granted(g)?.profile())
    }
    pub fn begin(&mut self, g: &Grant) -> Result<Read, Error> {
        self.begin_with_cancel(g, || {})
    }
    /// Register cancellation before dispatch. The hook runs once on completion,
    /// cancellation, timeout, replacement or disposal of an admitted operation.
    pub fn begin_with_cancel(
        &mut self,
        g: &Grant,
        cancel: impl FnOnce() + 'static,
    ) -> Result<Read, Error> {
        self.tick()?;
        let deadline = self.now.checked_add(READ_TIMEOUT).ok_or(Error::Capacity)?;
        let a = self.granted(g)?;
        if a.operation.is_some() || a.attempts >= EVENTS {
            return Err(Error::Capacity);
        }
        let id = Id::default();
        a.operation = Some(Operation {
            id: id.clone(),
            deadline,
            cancel: Some(Box::new(cancel)),
        });
        Ok(Read(id))
    }
    fn reading(&mut self, id: &Id) -> Result<&mut Approved, Error> {
        self.tick()?;
        for a in self.docs.iter_mut().filter_map(|d| d.active.as_mut()) {
            if a.timeout.as_ref().is_some_and(|t| t.matches(id)) {
                return Err(Error::Timeout);
            }
            if a.operation.as_ref().is_some_and(|op| op.id.matches(id)) {
                return Ok(a);
            }
        }
        Err(Error::Revoked)
    }
    /// Resolve the destination from live authority immediately before trusted I/O.
    pub fn effect(&mut self, r: &Read) -> Result<&Scope, Error> {
        Ok(&self.reading(&r.0)?.scope)
    }
    /// Cancel queued callbacks before releasing the source.
    pub fn finish(&mut self, r: Read) -> Result<(), Error> {
        drop(self.reading(&r.0)?.operation.take());
        Ok(())
    }
    /// Admit a bounded record, verify via Applecider and recheck time after verification.
    /// Unix time belongs to the trusted clock, never to a document.
    pub fn commit(&mut self, r: &Read, raw: &[u8], unix: u64) -> Result<Option<Delivery>, Error> {
        let a = self.reading(&r.0)?;
        if a.attempts >= EVENTS {
            drop(a.operation.take());
            return Err(Error::Capacity);
        }
        a.attempts += 1;
        if raw.len() > RECORD_BYTES {
            return Err(Error::Capacity);
        }
        let event: Event = serde_json::from_slice(raw).map_err(|_| Error::InvalidInput)?;
        let filter = Filter {
            authors: Some(vec![a.scope.author.clone()]),
            kinds: Some(vec![0]),
            ..Filter::default()
        };
        if !filter.matches(&event) {
            return Err(Error::Unmatched);
        }
        let id = event.id.clone();
        let verified = VerifiedEvent::try_from(event).map_err(|_| Error::InvalidInput)?;
        let a = self.reading(&r.0)?;
        let result = a.store.insert(verified, Some(a.scope.source.clone()), unix);
        if result.dropped {
            drop(a.operation.take());
            return Err(Error::HistoryLost);
        }
        if result.future_dated {
            return Err(Error::InvalidInput);
        }
        Ok(result.profile_changed.then(|| Delivery {
            read: r.0.clone(),
            id,
        }))
    }
    /// Return only the still-current scoped result. Consume the held callback.
    pub fn deliver(&mut self, d: Delivery) -> Result<Profile, Error> {
        self.reading(&d.read)?
            .profile()
            .filter(|p| p.id == d.id)
            .ok_or(Error::Revoked)
    }
    /// Retire before disconnecting, even if the clock is unavailable.
    pub fn close(&mut self, p: &Port) -> Result<(), Error> {
        let sweep = self.tick();
        let i = self
            .docs
            .iter()
            .position(|d| d.port.matches(&p.0))
            .ok_or(Error::Revoked)?;
        self.docs.swap_remove(i);
        sweep
    }
    /// Permanently close admission, detach every endpoint, then dispose resources.
    pub fn stop(&mut self) {
        self.stopped = true;
        drop(std::mem::take(&mut self.docs));
    }
}
