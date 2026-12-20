import Model

namespace Grant

-- Policy stated on observations before the step. A timeout ends delivery authority
-- even while the terminal read remains visible to the coordinator.
def Eligible (now : Nat) (s : Slot) (generation : Nat) : Prop :=
  s.generation = generation ∧ s.phase = .active ∧ now < s.deadline ∧ now < s.expires

def Allowed (owner : Nat) (s : Host) (t : Ticket) : Prop :=
  t.owner = owner ∧ Eligible s.now (slot s t.side) t.generation

def Gone (g : Nat) (s : Slot) : Prop :=
  g < s.generation ∨ (g = s.generation ∧ s.phase ≠ .active)

private theorem send_safe {owner side now s original t}
    (h : send owner side now s original = .delivered t) :
    t.owner = owner ∧ t.side = side ∧ Eligible now s t.generation := by
  unfold send at h
  split at h
  · contradiction
  split at h
  · contradiction
  split at h
  · cases h
    simp_all [Eligible]
  · contradiction

private theorem request_safe {owner side now s req t}
    (h : (request owner side now s req).2 = .delivered t) :
    t.owner = owner ∧ t.side = side ∧ Eligible now s t.generation := by
  cases req <;> simp only [request] at h <;> repeat' split at h
  all_goals first | contradiction | exact send_safe h

theorem delivered_only_if (owner : Nat) (s : Host) (x : Action) (t : Ticket)
    (h : (step owner s x).2 = .delivered t) : Allowed owner s t := by
  cases x with
  | stop => contradiction
  | advance ms => simp only [step] at h; split at h <;> contradiction
  | localOp side req =>
    cases side <;> simp only [step] at h
    all_goals
      obtain ⟨a, b, c⟩ := request_safe h
      exact ⟨a, by rw [b]; exact c⟩

-- A stale result cannot bypass retirement by taking the current grant's label.
theorem release_identity (owner : Nat) (s : Host) (side : Side) (t : Ticket)
    (sent : (step owner s (.localOp side .release)).2 = .delivered t) :
    (slot s side).held = some t := by
  cases side <;> simp only [step, request, slot] at *
  all_goals
    split at sent
    · unfold send at sent
      split at sent
      · contradiction
      split at sent
      · contradiction
      split at sent
      · cases sent
        assumption
      · contradiction
    · contradiction


-- A repeated reconnect must leave the actual ticket in custody unchanged.
private theorem held_request (owner side now s req)
    (h : req ≠ Request.hold) (r : req ≠ Request.release) :
    (request owner side now s req).1.held = s.held := by
  cases req <;> first | contradiction | simp only [request]
  all_goals repeat' split
  all_goals rfl

private theorem held_tick (ms s) : (tick ms s).held = s.held := by
  unfold tick
  split <;> first | rfl | split <;> rfl

theorem custody (owner : Nat) (s : Host) (side : Side) (x : Action)
    (h : x ≠ .localOp side .hold) (r : x ≠ .localOp side .release) :
    (slot (step owner s x).1 side).held = (slot s side).held := by
  cases x with
  | stop => cases side <;> rfl
  | advance ms =>
    simp only [step]
    split
    · rfl
    · cases side <;> exact held_tick _ _
  | localOp other req =>
    cases side <;> cases other <;> first | rfl | apply held_request <;> simp_all

theorem capture (owner : Nat) (s : Host) (side : Side)
    (live : (slot s side).phase = .active) :
    (slot (step owner s (.localOp side .hold)).1 side).held =
      some ⟨owner, side, (slot s side).generation⟩ := by
  cases side <;> simp_all [step, request, slot]

private theorem gone_request {g s} (h : Gone g s) (owner side now req) :
    Gone g (request owner side now s req).1 := by
  cases req <;> simp only [request] <;> repeat' split
  all_goals first | exact h | simp_all [Gone, retire] <;> omega

private theorem gone_tick {g s} (h : Gone g s) (ms) : Gone g (tick ms s) := by
  unfold tick
  split
  · simp_all [Gone, retire] <;> omega
  split
  · simp_all [Gone] <;> omega
  exact h

private theorem gone_step {g s side} (h : Gone g (slot s side)) (owner x) :
    Gone g (slot (step owner s x).1 side) := by
  cases x with
  | stop => cases side <;> simp_all [Gone, slot, step, retire] <;> omega
  | advance ms =>
    simp only [step]
    split
    · exact h
    · cases side <;> exact gone_tick h ms
  | localOp other req =>
    cases side <;> cases other <;> first | exact h | exact gone_request h _ _ _ _

theorem never_after_retirement (owner : Nat) (s : Host) (t : Ticket)
    (retired : Gone t.generation (slot s t.side)) (xs : List Action) (x : Action) :
    (step owner (run owner s xs) x).2 ≠ .delivered t := by
  induction xs generalizing s with
  | nil =>
    intro sent
    obtain ⟨_, same, live, _, _⟩ := delivered_only_if owner s x t sent
    simp [Gone, same, live] at retired
  | cons head rest ih => exact ih _ (gone_step retired owner head)

private theorem request_generation (owner side now s req) :
    s.generation ≤ (request owner side now s req).1.generation := by
  cases req <;> simp only [request] <;> repeat' split
  all_goals simp [retire]

private theorem tick_generation (ms s) : (tick ms s).generation = s.generation := by
  unfold tick
  split <;> simp [retire] <;> split <;> rfl

private theorem generation (owner : Nat) (side : Side) (s : Host) (xs : List Action) :
    (slot s side).generation ≤ (slot (run owner s xs) side).generation := by
  induction xs generalizing s with
  | nil => exact Nat.le_refl _
  | cons x xs ih =>
    refine Nat.le_trans ?_ (ih (step owner s x).1)
    cases x with
    | stop => cases side <;> exact Nat.le_refl _
    | advance ms =>
      simp only [step]
      split
      · exact Nat.le_refl _
      · cases side <;> simp [slot, tick_generation]
    | localOp other req =>
      cases side <;> cases other <;> first | exact Nat.le_refl _ | exact request_generation _ _ _ _ _

-- Any issued ticket, any intervening history up to retirement, any later callback.
-- Admission uses host and side, so the same labels can be used on both approvals.
theorem issued_never_returns (owner : Nat) (s : Host) (t : Ticket)
    (issued : Allowed owner s t) (untilRetired later : List Action)
    (ended : let u := slot (run owner s untilRetired) t.side
             u.phase ≠ .active ∨ u.generation ≠ t.generation)
    (x : Action) :
    (step owner (run owner (run owner s untilRetired) later) x).2 ≠ .delivered t := by
  have le := generation owner t.side s untilRetired
  rw [issued.2.1] at le
  apply never_after_retirement
  unfold Gone
  dsimp only at ended
  rcases Nat.eq_or_lt_of_le le with eq | lt
  · exact Or.inr ⟨eq, ended.resolve_right (fun ne => ne eq.symm)⟩
  · exact Or.inl lt

theorem sibling (owner : Nat) (s : Host) (req : Request) (t : Ticket)
    (side : t.side = .b) (live : Allowed owner s t) :
    Allowed owner (step owner s (.localOp .a req)).1 t := by
  simpa [Allowed, step, side, slot] using live

open Action Request

def approved : List Action := [.localOp .a (.approve 5), .localOp .a .reconnect]
def old : List Action := approved ++ [.localOp .a .hold]
def renewed : List Action := old ++ [.advance 5, .localOp .a (.approve 10), .localOp .a .reconnect]

theorem before : (step 1 (run 1 {} old) (.localOp .a .release)).2 =
    .delivered ⟨1, .a, 1⟩ := by decide

theorem expires : (run 1 {} (old ++ [.advance 5])).a.phase = .expired := by decide

theorem stale : (step 1 (run 1 {} renewed) (.localOp .a .release)).2 = .revoked := by decide

theorem fresh : (step 1 (run 1 {} (renewed ++ [.localOp .a .release, .localOp .a .hold]))
    (.localOp .a .release)).2 = .delivered ⟨1, .a, 2⟩ := by decide

end Grant
