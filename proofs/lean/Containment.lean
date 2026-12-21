import Std

namespace Containment

inductive Phase where
  | pending | installed | launched | running
  deriving DecidableEq

structure State where
  generation : Nat := 0
  phase : Phase := .pending

inductive Reason where
  | installFailed | retire | reload | rendererLost

inductive Request where
  | verified | launch | firstScript | callback

inductive Action where
  | invalidate (why : Reason)
  | attempt (generation : Nat) (request : Request)

open Action

-- Only the trusted host can report verification or invalidate its current generation.
-- True means the requested effect occurred. Refused attempts leave state unchanged.
def step (s : State) : Action → State × Bool
  | .invalidate _ => (⟨s.generation + 1, .pending⟩, true)
  | .attempt g req =>
    if g ≠ s.generation then (s, false)
    else match req, s.phase with
      | .verified, .pending => ({s with phase := .installed}, true)
      | .launch, .installed => ({s with phase := .launched}, true)
      | .firstScript, .launched => ({s with phase := .running}, true)
      | .callback, .running => (s, true)
      | _, _ => (s, false)

def run (xs : List Action) : State :=
  xs.foldl (fun s x => (step s x).1) {}

abbrev Accepted (xs : List Action) (g : Nat) (req : Request) : Prop :=
  (step (run xs) (.attempt g req)).2 = true

-- Require actual earlier events in order. A guessed future tag in the input list
-- cannot establish verification, even if the host later reaches that generation.
def Installed (xs : List Action) (g : Nat) : Prop :=
  ∃ before after, xs = before ++ attempt g .verified :: after ∧
    (run before).generation = g ∧ (run before).phase = .pending ∧ Accepted before g .verified

def Launched (xs : List Action) (g : Nat) : Prop :=
  ∃ before after, xs = before ++ attempt g .launch :: after ∧
    (run before).generation = g ∧ (run before).phase = .installed ∧
    Accepted before g .launch ∧ Installed before g

def Executed (xs : List Action) (g : Nat) : Prop :=
  ∃ before after, xs = before ++ attempt g .firstScript :: after ∧
    (run before).generation = g ∧ (run before).phase = .launched ∧
    Accepted before g .firstScript ∧ Launched before g

private def Ordered (xs : List Action) (s : State) : Prop :=
  (s.phase = .installed → Installed xs s.generation) ∧
  (s.phase = .launched → Launched xs s.generation) ∧
  (s.phase = .running → Executed xs s.generation)

private theorem snoc (xs : List Action) (x : Action) :
    run (xs ++ [x]) = (step (run xs) x).1 := by
  simp [run]

private theorem preserve (xs : List Action) (x : Action) (h : Ordered xs (run xs)) :
    Ordered (xs ++ [x]) (run (xs ++ [x])) := by
  rw [snoc]
  have same : Ordered (xs ++ [x]) (run xs) := by
    refine ⟨?_, ?_, ?_⟩
    · intro p
      obtain ⟨a, b, eq, rest⟩ := h.1 p
      exact ⟨a, b ++ [x], by simpa using congrArg (· ++ [x]) eq, rest⟩
    · intro p
      obtain ⟨a, b, eq, rest⟩ := h.2.1 p
      exact ⟨a, b ++ [x], by simpa using congrArg (· ++ [x]) eq, rest⟩
    · intro p
      obtain ⟨a, b, eq, rest⟩ := h.2.2 p
      exact ⟨a, b ++ [x], by simpa using congrArg (· ++ [x]) eq, rest⟩
  cases x with
  | invalidate => simp [Ordered, step]
  | attempt g req =>
    simp only [step]
    split
    · exact same
    next eq =>
      have tag : g = (run xs).generation := by simpa using eq
      subst g
      cases req <;> cases p : (run xs).phase <;> first | exact same | simp [Ordered]
      · exact ⟨xs, [], rfl, rfl, p, by simp [Accepted, step, p]⟩
      · exact ⟨xs, [], rfl, rfl, p, by simp [Accepted, step, p], h.1 p⟩
      · exact ⟨xs, [], rfl, rfl, p, by simp [Accepted, step, p], h.2.1 p⟩

private theorem reachable (xs : List Action) : Ordered xs (run xs) := by
  suffices ∀ ys, Ordered ys (run ys) → Ordered (ys ++ xs) (run (ys ++ xs)) by
    simpa using this [] (by simp [Ordered, run])
  induction xs with
  | nil => simp
  | cons x xs ih =>
    intro ys h
    simpa using ih (ys ++ [x]) (preserve ys x h)

theorem launch_requires_install (xs : List Action) (g : Nat) (ok : Accepted xs g .launch) :
    (run xs).generation = g ∧ Installed xs g := by
  simp only [Accepted, step] at ok
  split at ok
  · contradiction
  next eq =>
    have tag : g = (run xs).generation := by simpa using eq
    subst g
    cases p : (run xs).phase <;> simp [p] at ok
    exact ⟨rfl, (reachable xs).1 p⟩

theorem first_script_requires_launch (xs : List Action) (g : Nat)
    (ok : Accepted xs g .firstScript) :
    (run xs).generation = g ∧ Launched xs g := by
  simp only [Accepted, step] at ok
  split at ok
  · contradiction
  next eq =>
    have tag : g = (run xs).generation := by simpa using eq
    subst g
    cases p : (run xs).phase <;> simp [p] at ok
    exact ⟨rfl, (reachable xs).2.1 p⟩

theorem callback_requires_first_script (xs : List Action) (g : Nat)
    (ok : Accepted xs g .callback) :
    (run xs).generation = g ∧ Executed xs g := by
  simp only [Accepted, step] at ok
  split at ok
  · contradiction
  next eq =>
    have tag : g = (run xs).generation := by simpa using eq
    subst g
    cases p : (run xs).phase <;> simp [p] at ok
    exact ⟨rfl, (reachable xs).2.2 p⟩

private theorem monotone (xs later : List Action) :
    (run xs).generation ≤ (run (xs ++ later)).generation := by
  induction later generalizing xs with
  | nil => simp
  | cons x later ih =>
    have le := ih (xs ++ [x])
    rw [snoc] at le
    simp only [List.append_assoc, List.singleton_append] at le
    refine Nat.le_trans ?_ le
    cases x with
    | invalidate => simp [step]
    | attempt g req =>
      cases req <;> cases p : (run xs).phase <;> simp [step, p] <;> split <;> simp

-- Includes delayed verification and every old callback, even after fresh launch.
theorem never_after_loss (xs later : List Action) (why : Reason) (g : Nat)
    (old : g ≤ (run xs).generation) (req : Request) :
    ¬ Accepted (xs ++ invalidate why :: later) g req := by
  have le := monotone (xs ++ [invalidate why]) later
  rw [snoc] at le
  simp only [step, List.append_assoc, List.singleton_append] at le
  have stale : g ≠ (run (xs ++ invalidate why :: later)).generation := by omega
  simp [Accepted, step, stale]

def start (g : Nat) : List Action :=
  [attempt g .verified, attempt g .launch, attempt g .firstScript]

abbrev Works (xs : List Action) (g : Nat) : Prop :=
  Accepted xs g .verified ∧
  Accepted (xs ++ [attempt g .verified]) g .launch ∧
  Accepted (xs ++ [attempt g .verified, attempt g .launch]) g .firstScript ∧
  Accepted (xs ++ start g) g .callback

theorem no_install : ¬ Accepted [] 0 .launch := by decide
theorem no_launch : ¬ Accepted [attempt 0 .verified] 0 .firstScript := by decide
theorem no_script : ¬ Accepted [attempt 0 .verified, attempt 0 .launch] 0 .callback := by decide
theorem live : Works [] 0 := by decide

theorem failed : ¬ Accepted [invalidate .installFailed] 0 .verified := by decide

theorem stale : ¬ Accepted (start 0 ++ [invalidate .reload] ++ start 1) 0 .callback := by decide

theorem fresh (xs : List Action) (why : Reason) :
    Works (xs ++ [invalidate why]) ((run xs).generation + 1) := by
  simp [Works, Accepted, start, run, List.foldl_append, step]

end Containment
