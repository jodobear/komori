import Std

namespace Grant

inductive Side where
  | a | b
  deriving DecidableEq

structure Ticket where
  owner : Nat
  side : Side
  generation : Nat
  deriving DecidableEq

inductive Phase where
  | waiting | approved | active | timedOut | expired | denied | suspended | closed | stopped
  deriving DecidableEq

structure Slot where
  phase : Phase := .waiting
  generation : Nat := 0
  expires : Nat := 0
  deadline : Nat := 0
  held : Option Ticket := none
  sender : Option Ticket := none
  deriving DecidableEq

structure Host where
  now : Nat := 0
  a : Slot := {}
  b : Slot := {}
  deriving DecidableEq

def slot (s : Host) : Side → Slot
  | .a => s.a
  | .b => s.b

inductive Effect where
  | ok | revoked | stopped | invalidBinding | invalidInput | timeout | delivered (t : Ticket)
  deriving DecidableEq

inductive Request where
  | approve (untilMs : Nat)
  | reconnect | deny | suspend | close | hold | release | fresh | burst | late | prompt

inductive Action where
  | localOp (side : Side) (req : Request)
  | advance (ms : Nat)
  | stop

-- Keep the held ticket and old sender in test custody even when authority is gone.
def retire (s : Slot) (why : Phase) : Slot :=
  { s with phase := why, expires := 0, deadline := 0 }

def tick (ms : Nat) (s : Slot) : Slot :=
  if (s.phase = .approved ∨ s.phase = .active ∨ s.phase = .timedOut) ∧ ms ≥ s.expires then
    retire s .expired
  else if s.phase = .active ∧ ms ≥ s.deadline then
    { s with phase := .timedOut }
  else s

def send (owner : Nat) (side : Side) (now : Nat) (s : Slot) (t : Ticket) : Effect :=
  if t.owner ≠ owner ∨ t.side ≠ side ∨ t.generation ≠ s.generation then .revoked
  else if s.phase = .timedOut then .timeout
  else if s.phase = .active ∧ now < s.expires ∧ now < s.deadline then .delivered t
  else .revoked

def request (owner : Nat) (side : Side) (now : Nat) (s : Slot) (req : Request) : Slot × Effect :=
  let ticket : Ticket := ⟨owner, side, s.generation⟩
  match req with
  | .approve d =>
    if s.phase = .stopped then (s, .stopped)
    else if s.phase = .closed then (s, .revoked)
    else if d ≤ now then (s, .invalidBinding)
    else if s.phase = .active ∨ s.phase = .timedOut then (s, .revoked)
    else ({ s with phase := .approved, expires := d }, .ok)
  | .reconnect =>
    if s.phase = .stopped then (s, .stopped)
    else if s.phase = .approved then
      ({ s with generation := s.generation + 1, phase := .active, deadline := now + 5000 }, .ok)
    else if s.phase = .active ∨ s.phase = .timedOut then (s, .ok)
    else (s, .revoked)
  | .deny =>
    if s.phase = .stopped then (s, .stopped)
    else if s.phase = .closed then (s, .revoked)
    else (retire s .denied, .ok)
  | .suspend =>
    if s.phase = .stopped ∨ s.phase = .closed then (s, .ok)
    else (retire s .suspended, .ok)
  | .close =>
    if s.phase = .stopped then (s, .ok)
    else (retire s .closed, .ok)
  | .hold =>
    if s.phase = .active then ({ s with held := some ticket, sender := some ticket }, .ok)
    else (s, .revoked)
  | .release =>
    match s.held with
    | some t => ({ s with held := none }, send owner side now s t)
    | none => (s, .revoked)
  | .fresh => (s, send owner side now s ticket)
  | .late =>
    if s.sender = some ticket ∧ s.phase = .active then (s, .ok)
    else (s, .revoked)
  | .burst | .prompt => (s, .ok)

def step (owner : Nat) (s : Host) : Action → Host × Effect
  | .localOp .a req =>
    let r := request owner .a s.now s.a req
    ({ s with a := r.1 }, r.2)
  | .localOp .b req =>
    let r := request owner .b s.now s.b req
    ({ s with b := r.1 }, r.2)
  | .advance ms =>
    if ms < s.now then (s, .invalidInput)
    else (⟨ms, tick ms s.a, tick ms s.b⟩, .ok)
  | .stop => ({ s with a := retire s.a .stopped, b := retire s.b .stopped }, .ok)

def run (owner : Nat) (s : Host) : List Action → Host
  | [] => s
  | x :: xs => run owner (step owner s x).1 xs

end Grant
