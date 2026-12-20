//! Native endpoint lifecycle above the bounded scripted host.
//! Only trusted host code registers identities and changes approvals.
use crate::{Delivery, Error, Handle, Host, Peer, Snapshot, validate_binding};
use serde::Serialize;
use std::rc::Rc;
use std::time::Duration;

/// Authenticated endpoint capability, issued by trusted host setup.
#[derive(Clone)]
pub struct Endpoint {
    owner: Rc<()>,
    index: usize,
}

/// Caller actions carry neither identity nor permission claims.
pub enum CallerCommand {
    Reconnect,
    Close,
}

/// Trusted permission decision. Allow alone never starts a read.
pub enum Decision {
    Allow { source: String, author: String },
    Deny,
}

/// Current host-owned approval, observed by trusted scheduling code.
#[derive(Clone, Serialize)]
pub struct Approval {
    pub source: String,
    pub author: String,
}

/// Authoritative lifecycle observation for trusted presentation.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Phase {
    Waiting,
    Approved,
    Active,
    Denied,
    Suspended,
    TimedOut,
    Expired,
    Closed,
    Stopped,
}

struct State {
    caller: String,
    approval: Option<Approval>,
    incarnation: Option<Handle>,
    closed: bool,
    retired: Phase,
    expires_at: Option<Duration>,
}

/// Two authenticated endpoints, each with at most one grant incarnation.
/// Suspend and deny discard approval and all incarnation state synchronously.
/// Close and stop are terminal. No OS or transport integration is provided.
pub struct Coordinator {
    owner: Rc<()>,
    host: Host,
    endpoints: Vec<State>,
    stopped: bool,
}

impl Coordinator {
    pub fn new(unix: u64) -> Self {
        Self {
            owner: Rc::new(()),
            host: Host::new(unix),
            endpoints: vec![],
            stopped: false,
        }
    }

    /// Trusted authentication setup; creates no approval, store or demand.
    pub fn register(&mut self, caller: &str) -> Result<Endpoint, Error> {
        if self.stopped {
            return Err(Error::Stopped);
        }
        if caller.is_empty() || caller.len() > 64 {
            return Err(Error::InvalidBinding);
        }
        if self.endpoints.len() >= 2 {
            return Err(Error::Capacity);
        }
        let index = self.endpoints.len();
        self.endpoints.push(State {
            caller: caller.into(),
            approval: None,
            incarnation: None,
            closed: false,
            retired: Phase::Waiting,
            expires_at: None,
        });
        Ok(Endpoint {
            owner: self.owner.clone(),
            index,
        })
    }

    fn index(&self, endpoint: &Endpoint) -> Result<usize, Error> {
        if !Rc::ptr_eq(&self.owner, &endpoint.owner) {
            return Err(Error::Revoked);
        }
        Ok(endpoint.index)
    }

    fn available(&self, endpoint: &Endpoint) -> Result<usize, Error> {
        let i = self.index(endpoint)?;
        if self.stopped {
            return Err(Error::Stopped);
        }
        if self.endpoints[i].closed {
            return Err(Error::Revoked);
        }
        Ok(i)
    }

    fn invalidate(&mut self, i: usize) -> Result<(), Error> {
        if let Some(handle) = self.endpoints[i].incarnation.as_ref() {
            self.host.revoke(handle)?;
        }
        self.endpoints[i].incarnation = None;
        self.endpoints[i].approval = None;
        self.endpoints[i].expires_at = None;
        Ok(())
    }

    /// Trusted decision. Active allows, including identical approvals, fail unchanged.
    /// Invalid source or author fails before changing approval or creating demand.
    /// Denial immediately revokes pending reads, queued callbacks and held aliases.
    pub fn decide(&mut self, endpoint: &Endpoint, decision: Decision) -> Result<(), Error> {
        let i = self.available(endpoint)?;
        if matches!(decision, Decision::Deny) {
            self.endpoints[i].retired = Phase::Denied;
        }
        match decision {
            Decision::Deny => self.invalidate(i),
            Decision::Allow { source, author } => {
                if self.endpoints[i].incarnation.is_some() {
                    return Err(Error::Revoked);
                }
                let source = validate_binding(&source, &author)?;
                self.endpoints[i].expires_at = None;
                self.endpoints[i].approval = Some(Approval {
                    source: source.as_str().into(),
                    author,
                });
                Ok(())
            }
        }
    }

    /// Trusted finite approval in the host's monotonic epoch. No demand starts.
    /// A past/current deadline fails unchanged. Active approval cannot be renewed.
    pub fn approve_until(
        &mut self,
        endpoint: &Endpoint,
        source: &str,
        author: &str,
        expires_at: Duration,
    ) -> Result<(), Error> {
        let i = self.available(endpoint)?;
        if expires_at <= self.host.now {
            return Err(Error::InvalidBinding);
        }
        self.decide(
            endpoint,
            Decision::Allow {
                source: source.into(),
                author: author.into(),
            },
        )?;
        self.endpoints[i].expires_at = Some(expires_at);
        Ok(())
    }

    /// Caller demand creates one fresh bounded read only after trusted approval.
    /// The returned peer belongs to the host's scripted source driver, not the caller.
    /// Repeated reconnect preserves the existing incarnation without issuing demand.
    pub fn command(
        &mut self,
        endpoint: &Endpoint,
        command: CallerCommand,
    ) -> Result<Option<Peer>, Error> {
        let i = self.index(endpoint)?;
        if matches!(command, CallerCommand::Close) {
            self.invalidate(i)?;
            self.endpoints[i].closed = true;
            return Ok(None);
        }
        self.available(endpoint)?;
        if self.endpoints[i].incarnation.is_some() {
            return Ok(None);
        }
        let state = &self.endpoints[i];
        let approval = state.approval.as_ref().ok_or(Error::Revoked)?;
        let (handle, peer) = self
            .host
            .bind(&state.caller, &approval.source, &approval.author)?;
        if let Err(error) = self.host.read(&handle) {
            self.host.revoke(&handle)?;
            return Err(error);
        }
        self.endpoints[i].incarnation = Some(handle);
        Ok(Some(peer))
    }

    /// Trusted suspend clears approval even when no grant exists. Idempotent.
    pub fn suspend(&mut self, endpoint: &Endpoint) -> Result<(), Error> {
        let i = self.index(endpoint)?;
        self.endpoints[i].retired = Phase::Suspended;
        self.invalidate(i)
    }

    /// Trusted shutdown invalidates all capabilities before returning. Idempotent.
    pub fn stop(&mut self) {
        self.stopped = true;
        self.host.stop();
        for state in &mut self.endpoints {
            state.incarnation = None;
            state.approval = None;
            state.expires_at = None;
        }
    }

    /// Observe actual authority and terminal snapshot without pumping input.
    pub fn phase(&self, endpoint: &Endpoint) -> Result<Phase, Error> {
        let state = &self.endpoints[self.index(endpoint)?];
        Ok(if self.stopped {
            Phase::Stopped
        } else if state.closed {
            Phase::Closed
        } else if let Some(handle) = &state.incarnation {
            if self.host.snapshot(handle)?.terminal == Some(Error::Timeout) {
                Phase::TimedOut
            } else {
                Phase::Active
            }
        } else if state.approval.is_some() {
            Phase::Approved
        } else {
            state.retired
        })
    }

    pub fn approval(&self, endpoint: &Endpoint) -> Result<Option<&Approval>, Error> {
        Ok(self.endpoints[self.index(endpoint)?].approval.as_ref())
    }
    pub fn snapshot(&self, endpoint: &Endpoint) -> Result<Option<Snapshot>, Error> {
        let state = &self.endpoints[self.index(endpoint)?];
        state
            .incarnation
            .as_ref()
            .map(|h| self.host.snapshot(h))
            .transpose()
    }
    pub fn take_delivery(&mut self, endpoint: &Endpoint) -> Result<Option<Delivery>, Error> {
        let i = self.index(endpoint)?;
        let handle = self.endpoints[i]
            .incarnation
            .as_ref()
            .ok_or(Error::Revoked)?;
        self.host.take_delivery(handle)
    }
    pub fn deliver(&mut self, delivery: Delivery) -> Result<String, Error> {
        self.host.deliver(delivery)
    }
    /// Trusted driver supplies absolute monotonic time since this host's zero epoch.
    /// Time starts at zero; each read expires five seconds after its start time.
    /// Rejects backward motion without pumping. Equal or later time performs one
    /// bounded input turn, checking deadlines before queued input or callbacks.
    /// Timeout drops ingress and queued callbacks; held delivery fails at release.
    /// Unbounded approval retains terminal state until suspend or close. A finite
    /// approval instead expires at its own deadline, including after read timeout,
    /// dropping its store and approval. Recovery requires fresh trusted approval
    /// and reconnect; a timed-out unbounded grant also requires suspend first.
    /// No wall-clock driver runs internally.
    pub fn advance(&mut self, now: Duration) -> Result<(), Error> {
        if now < self.host.now {
            return Err(Error::InvalidInput);
        }
        // Retire authority before Host::advance can consume queued source work.
        for i in 0..self.endpoints.len() {
            if self.endpoints[i]
                .expires_at
                .is_some_and(|deadline| now >= deadline)
            {
                self.invalidate(i)?;
                self.endpoints[i].retired = Phase::Expired;
            }
        }
        self.host.advance(now)
    }

    /// Pump one bounded input turn at the last supplied time; does not advance it.
    pub fn turn(&mut self) {
        self.host.turn();
    }
    pub fn active_grants(&self) -> usize {
        self.host.active_grants()
    }
}
