import OrderedTerminal
import NormalizeModel
import CircuitDenominator

/-!
Ordered symbolic circuit replay with checked per-gate witnesses and both
terminal query families tied to the computed final state.
-/
namespace SharkByte.ScalableCircuit

open AffineFoundations OrderedTerminal ScalableTransition NormalizeModel

abbrev Frame (n : Nat) := Σ r, Model n r

/-- Directions have dynamic rank in the typed transcript. A width/range test
precedes conversion to the witness indexed by the actual current rank. -/
inductive Hint (n : Nat)
  | plain
  | grow (dual : BitVec n)
  | contract (direction pivot : Nat)

def typedHint {n : Nat} : (r : Nat) → Hint n → Option (Witness n r)
  | _, .plain => some .plain
  | _, .grow dual => some (.grow (TerminalWitness.unpack dual))
  | 0, .contract _ _ => none
  | r+1, .contract d p =>
    if hp : p < r+1 then
      if d < 2 ^ (r+1) then some (.contract (TerminalWitness.unpack (BitVec.ofNat (r+1) d)) ⟨p, hp⟩)
      else none
    else none

def frameAction {n : Nat} (g : Gate n) (before after : Frame n) : Prop :=
  Action g before.2 after.2

theorem normalize_action {n r k : Nat} (g : Gate n) (before : Model n r) (after : Model n k)
    (h : Action g before after) : Action g before (NormalizeModel.normalize after) := by
  cases g <;> simpa only [Action, NormalizeModel.normalize_numerator] using h

def runStep {n : Nat} (before : Frame n) (g : Gate n) (hint : Hint n) : Option (Frame n) := do
  let w ← typedHint before.1 hint
  let after ← checkStep before.2 g w
  if after.1 ≤ n then some ⟨after.1, NormalizeModel.normalize after.2⟩ else none

theorem runStep_sound {n : Nat} (before after : Frame n) (g : Gate n) (hint : Hint n)
    (hi : Valid before.2) (h : runStep before g hint = some after) :
    after.1 ≤ n ∧ Valid after.2 ∧ frameAction g before after := by
  unfold runStep at h
  cases hw : typedHint before.1 hint with
  | none => simp [hw] at h
  | some w =>
    cases ha : checkStep before.2 g w with
    | none => simp [hw, ha] at h
    | some raw =>
      by_cases hb : raw.1 ≤ n
      · simp [hw, ha, hb] at h
        subst after
        have hc := checkStep_sound before.2 g w raw hi ha
        exact ⟨hb, (normalize_valid_iff raw.2).2 hc.1, normalize_action g before.2 raw.2 hc.2⟩
      · simp [hw, ha, hb] at h

/-- Step witnesses must be present exactly once per input gate. This replay
does not accept any separately declared ordering from the transcript. -/
def replay {n : Nat} : (before : Frame n) → List (Gate n) → List (Hint n) → Option (Frame n)
  | before, [], [] => some before
  | before, gate :: gates, hint :: hints => do
    let after ← runStep before gate hint
    replay after gates hints
  | _, _, _ => none

theorem replay_sound {n : Nat} (before after : Frame n) (gates : List (Gate n))
    (hints : List (Hint n)) (hi : Valid before.2)
    (h : replay before gates hints = some after) :
    gates.length = hints.length ∧ Valid after.2 ∧
      OrderedActions frameAction before gates after := by
  induction gates generalizing before after hints with
  | nil =>
    cases hints with
    | nil =>
      simp only [replay, Option.some.injEq] at h
      subst after
      exact ⟨rfl, hi, .nil before⟩
    | cons hint hints => simp [replay] at h
  | cons gate gates ih =>
    cases hints with
    | nil => simp [replay] at h
    | cons hint hints =>
      cases hs : runStep before gate hint with
      | none => simp [replay, hs] at h
      | some mid =>
        have hm := runStep_sound before mid gate hint hi hs
        have ht := ih mid after hints hm.2.1 (by simpa [replay, hs] using h)
        exact ⟨by simpa only [List.length_cons] using congrArg Nat.succ ht.1,
          ht.2.1, .cons hm.2.2 ht.2.2⟩

def initial {n : Nat} (basis : BitVec n) : Frame n := ⟨0, init (TerminalWitness.unpack basis)⟩

/-- Rank-zero initialization is the actual requested computational basis
state: coefficient +1 on it and zero elsewhere. -/
theorem initial_numerator {n : Nat} (basis : BitVec n) (x : Bits n) :
    numerator (initial basis).2 x = CircuitDenominator.exactBasis (TerminalWitness.unpack basis) x :=
  CircuitDenominator.initial_numerator (TerminalWitness.unpack basis) x

def ModelAmplitudes {n r : Nat} (s : Model n r) :
    List (BitVec n) → List (TerminalWitness.Claim n r) → Prop
  | [], [] => True
  | x :: xs, c :: cs => c.denominatorPower = r ∧
      c.numerator = numerator s (TerminalWitness.unpack x) ∧ ModelAmplitudes s xs cs
  | _, _ => False

theorem packed_amplitudes_sound {n r : Nat} (s : Model n r)
    (xs : List (BitVec n)) (cs : List (TerminalWitness.Claim n r))
    (h : TerminalWitness.ClaimsCorrect (toPackedState s) xs cs) : ModelAmplitudes s xs cs := by
  induction xs generalizing cs with
  | nil => cases cs <;> exact h
  | cons x xs ih =>
    cases cs with
    | nil => exact h
    | cons c cs =>
      change TerminalWitness.ClaimCorrect (toPackedState s) x c ∧ TerminalWitness.ClaimsCorrect (toPackedState s) xs cs at h
      refine ⟨h.1.1, ?_, ih cs h.2⟩
      simpa only [numerator, packed_offset, packed_columns, packed_phase] using h.1.2

def ModelMarginal {n r : Nat} (s : Model n r) (q : MarginalRequest n)
    (c : ProjectionWitness.MarginalClaim q.width r) : Prop :=
  ∃ fiber : List (Bits r), fiber.Nodup ∧
    (∀ z, z ∈ fiber ↔ project q.wires (point s.offset s.columns z) = TerminalWitness.unpack q.outcome) ∧
    (fiber.map (fun z => let num := numerator s (point s.offset s.columns z)
      num * num)).sum = Int.ofNat fiber.length ∧
    fiber.length * 2 ^ c.denominatorPower = c.numerator * 2 ^ r

def ModelMarginals {n r : Nat} (s : Model n r) :
    {qs : List (MarginalRequest n)} → MarginalProofs r qs → Prop
  | [], .nil => True
  | q :: _, .cons p ps =>
      ProjectionWitness.WireOrderCorrect q.wires ∧ ModelMarginal s q p.claim ∧ ModelMarginals s ps

theorem packed_marginals_sound {n r : Nat} (s : Model n r)
    {qs : List (MarginalRequest n)} (proof : MarginalProofs r qs)
    (h : MarginalsCorrect (toPackedState s) proof) : ModelMarginals s proof := by
  induction proof with
  | nil => trivial
  | @cons q qs p ps ih =>
    change ProjectionWitness.WireOrderCorrect q.wires ∧ ProjectionWitness.MarginalCorrect (toPackedState s)
      q.wires q.outcome p.claim ∧ MarginalsCorrect (toPackedState s) ps at h
    refine ⟨h.1, ?_, ih h.2.2⟩
    simpa only [ProjectionWitness.MarginalCorrect, ModelMarginal, packed_offset, packed_columns, packed_phase,
      numerator] using h.2.1

def isHadamard {n : Nat} : Gate n → Bool
  | .h _ => true
  | _ => false

def circuitCheck {n r : Nat} (basis : BitVec n) (gates : List (Gate n))
    (hints : List (Hint n)) (queries : Queries n) (results : Results r queries) : Bool :=
  decide (0 < n ∧ n ≤ 1000 ∧ gates.length ≤ 4096 ∧ (gates.filter isHadamard).length ≤ 1024) &&
    match replay (initial basis) gates hints with
    | none => false
    | some ⟨k, s⟩ =>
      if e : k = r then terminalCheck (toPackedState (e ▸ s)) queries results else false

/-- End-to-end typed soundness: the exact input sequence is replayed from
the requested basis, and both ordered query families describe that same
computed final model. No transition soundness premise is supplied by a caller. -/
theorem circuitCheck_sound {n r : Nat} (basis : BitVec n) (gates : List (Gate n))
    (hints : List (Hint n)) (queries : Queries n) (results : Results r queries)
    (h : circuitCheck basis gates hints queries results = true) :
    (0 < n ∧ n ≤ 1000 ∧ gates.length ≤ 4096 ∧ (gates.filter isHadamard).length ≤ 1024) ∧
    (∀ x, numerator (initial basis).2 x = CircuitDenominator.exactBasis (TerminalWitness.unpack basis) x) ∧
    gates.length = hints.length ∧
    ∃ s : Model n r, replay (initial basis) gates hints = some ⟨r, s⟩ ∧
      Valid s ∧ OrderedActions frameAction (initial basis) gates ⟨r, s⟩ ∧
      ModelAmplitudes s queries.amplitudes results.amplitudes ∧
      ModelMarginals s results.marginals := by
  classical
  simp only [circuitCheck, Bool.and_eq_true_iff, decide_eq_true_eq] at h
  have hc := h.2
  cases he : replay (initial basis) gates hints with
  | none => simp [he] at hc
  | some after =>
    obtain ⟨k, s⟩ := after
    by_cases eq : k = r
    · subst k
      simp only [he, dite_true] at hc
      have hs := replay_sound (initial basis) ⟨r,s⟩ gates hints
        (init_valid (TerminalWitness.unpack basis)) he
      have ht := terminalCheck_sound (toPackedState s) queries results hc
      exact ⟨h.1, initial_numerator basis, hs.1, s, rfl, hs.2.1, hs.2.2,
        packed_amplitudes_sound s queries.amplitudes results.amplitudes ht.2.2.1,
        packed_marginals_sound s results.marginals ht.2.2.2⟩
    · simp [he, eq] at hc

#print axioms normalize_action
#print axioms runStep_sound
#print axioms replay_sound
#print axioms initial_numerator
#print axioms packed_amplitudes_sound
#print axioms packed_marginals_sound
#print axioms circuitCheck_sound

end SharkByte.ScalableCircuit
