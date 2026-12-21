import Containment

namespace Runtime
open Containment Action

-- Assume truthful current-slot reports and immutable callback tags. The host
-- checks before each delivery and appends the returned action before more work.
-- These labels cannot establish that an adapter actually observes each site.
inductive Site where
  | hello | load | incoming | deferred
  deriving DecidableEq

inductive Installation where
  | absent | incomplete | complete

-- Host reports concern the current document. Only complete installation can verify it.
def report (g : Nat) : Installation → Action
  | .complete => attempt g .verified
  | .absent | .incomplete => invalidate .installFailed

-- Each sample competes with a possible delivery. Detection wins even if the
-- offered ticket is stale. Return the action to append and whether work escaped.
def check (xs : List Action) (_site : Site) (child : Bool) (ticket : Nat) : Action × Bool :=
  if child then (invalidate .retire, false) else
    let callback := attempt ticket .callback
    (callback, (step (run xs) callback).2)

-- A held completion captures its generation before the host defers it.
def hold (xs : List Action) : Nat := (run xs).generation

def release (xs : List Action) (child : Bool) (held : Nat) : Action × Bool :=
  check xs .deferred child held

theorem live (site : Site) : (check (start 0) site false 0).2 = true := by rfl

theorem original : (release (start 0) false (hold (start 0))).2 = true := by decide
theorem blocked : (release (start 0) true (hold (start 0))).2 = false := by decide

theorem installation (g : Nat) :
    report g .complete = attempt g .verified ∧
    report g .absent = invalidate .installFailed ∧
    report g .incomplete = invalidate .installFailed := by
  exact ⟨rfl, rfl, rfl⟩

theorem detection (xs : List Action) (site : Site) (ticket : Nat) :
    check xs site true ticket = (invalidate .retire, false) := by
  cases site <;> rfl

theorem delivery_requires_install (xs : List Action) (site : Site) (child : Bool) (ticket : Nat)
    (ok : (check xs site child ticket).2 = true) :
    child = false ∧ ticket = (run xs).generation ∧ Executed xs ticket := by
  cases child with
  | false =>
    obtain ⟨h, prior⟩ := callback_requires_first_script xs ticket ok
    exact ⟨rfl, h.symm, prior⟩
  | true => contradiction

theorem missing_install (xs later : List Action) (quality : Installation)
    (bad : quality ≠ .complete) (site : Site) (child : Bool) :
    let g := (run xs).generation
    (check (xs ++ report g quality :: later) site child g).2 = false := by
  have reject := never_after_loss xs later .installFailed (run xs).generation (Nat.le_refl _) .callback
  cases quality <;> cases child <;> first | contradiction | rfl | exact Bool.eq_false_iff.mpr reject

theorem never_after_detection (xs later : List Action) (site : Site) (ticket g : Nat)
    (old : g ≤ (run xs).generation) (req : Request) :
    ¬ Accepted (xs ++ (check xs site true ticket).1 :: later) g req := by
  exact never_after_loss xs later .retire g old req

-- Hold before any intervening actions, then try again after arbitrary recovery.
theorem held_after_detection (xs before later : List Action) (site : Site) (ticket : Nat)
    (child : Bool) :
    let ys := xs ++ before
    (release (ys ++ (check ys site true ticket).1 :: later) child (hold xs)).2 = false := by
  cases child
  · exact Bool.eq_false_iff.mpr
      (never_after_detection (xs ++ before) later site ticket (hold xs) (monotone xs before) .callback)
  · rfl

theorem recovery (xs : List Action) (site : Site) (ticket : Nat) :
    let ys := xs ++ [(check xs site true ticket).1]
    let g := (run xs).generation + 1
    Works ys g ∧ (release (ys ++ start g) false (hold (ys ++ start g))).2 = true := by
  have ok := fresh xs .retire
  have eq := (callback_requires_first_script _ _ ok.2.2.2).1
  dsimp only
  rw [detection]
  refine ⟨ok, ?_⟩
  unfold hold
  rw [eq]
  exact ok.2.2.2

def replaced : List Action :=
  start 0 ++ [(check (start 0) .incoming true 0).1] ++ start 1

theorem stale : (release replaced false (hold (start 0))).2 = false := by decide
theorem fresh_delivery : (release replaced false (hold replaced)).2 = true := by decide
theorem no_partial : (release [report 0 .incomplete, attempt 0 .launch, attempt 0 .firstScript]
    false 0).2 = false := by decide
theorem no_absent : (release [report 0 .absent, attempt 0 .launch, attempt 0 .firstScript]
    false 0).2 = false := by decide

end Runtime
