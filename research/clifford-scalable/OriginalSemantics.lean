import ScalableCircuit
import CircuitDenominator

/-! Final composition with the original H-count denominator reference.
No assumptions of truthful proposals, valid gates/proofs or producer
state identity are imported into acceptance. The only premise is that
the executable typed checker accepted the externally supplied inputs. -/
namespace SharkByte.OriginalSemantics
open SharkByte.AffineFoundations
open SharkByte.ScalableTransition
open SharkByte.OrderedTerminal
open SharkByte.ScalableCircuit
open SharkByte.CircuitDenominator
open SharkByte.ExactScale

def OriginalAmplitudes {n r : Nat} (h : Nat) (f : Bits n → Int) :
    List (BitVec n) → List (TerminalWitness.Claim n r) → Prop
  | [], [] => True
  | x::xs, c::cs =>
    c.denominatorPower = r ∧
    (f (TerminalWitness.unpack x) < 0 ↔ c.numerator < 0) ∧
    f (TerminalWitness.unpack x) * f (TerminalWitness.unpack x) * 2^r =
      c.numerator * c.numerator * 2^h ∧
    OriginalAmplitudes h f xs cs
  | _, _ => False

theorem amplitude_reference {n r h : Nat} {f : Bits n → Int} (s : Model n r)
    (hm : Matches h r f (numerator s)) (xs : List (BitVec n))
    (cs : List (TerminalWitness.Claim n r)) (good : ModelAmplitudes s xs cs) :
    OriginalAmplitudes h f xs cs := by
  induction xs generalizing cs with
  | nil => cases cs <;> simp only [ModelAmplitudes, OriginalAmplitudes] at *
  | cons x xs ih =>
    cases cs with
    | nil => simp [ModelAmplitudes] at good
    | cons c cs =>
      change c.denominatorPower = r ∧ c.numerator = numerator s (TerminalWitness.unpack x) ∧
        ModelAmplitudes s xs cs at good
      refine ⟨good.1, ?_, ?_, ih cs good.2.2⟩
      · rw [good.2.1]
        exact positive_scale_preserves_negative hm _
      · rw [good.2.1]
        exact signed_squared_magnitudes hm _

def OriginalMarginal {n r : Nat} (s : Model n r) (h : Nat) (f : Bits n → Int)
    (q : MarginalRequest n) (c : ProjectionWitness.MarginalClaim q.width r) : Prop :=
  ∃ fiber : List (Bits r), fiber.Nodup ∧
    (∀ z, z ∈ fiber ↔ project q.wires (point s.offset s.columns z) =
      TerminalWitness.unpack q.outcome) ∧
    energy f (fiber.map (point s.offset s.columns)) * (2 : Int)^c.denominatorPower =
      (Int.ofNat c.numerator) * (2 : Int)^h

theorem energy_map {α β : Type} (f : β → Int) (g : α → β) (xs : List α) :
    energy f (xs.map g) = (xs.map (fun x => f (g x) * f (g x))).sum := by
  induction xs with
  | nil => rfl
  | cons x xs ih => simp only [List.map_cons, List.sum_cons, energy, ih]

theorem marginal_reference {n r h : Nat} {f : Bits n → Int} (s : Model n r)
    (hm : Matches h r f (numerator s)) (q : MarginalRequest n)
    (c : ProjectionWitness.MarginalClaim q.width r) (good : ModelMarginal s q c) :
    OriginalMarginal s h f q c := by
  obtain ⟨fiber, hn, hc, en, prob⟩ := good
  let addresses := fiber.map (point s.offset s.columns)
  have power := exact_energy_scaling hm addresses
  have mass : energy (numerator s) addresses = Int.ofNat fiber.length := by
    change energy (numerator s) (fiber.map (point s.offset s.columns)) = _
    rw [energy_map]
    exact en
  have probability := congrArg Int.ofNat prob
  change Int.ofNat fiber.length * (2 : Int)^c.denominatorPower =
    Int.ofNat c.numerator * (2 : Int)^r at probability
  have lr : (0 : Int) < 2^r := Int.pow_pos (by decide)
  refine ⟨fiber, hn, hc, ?_⟩
  change energy f addresses * (2 : Int)^c.denominatorPower =
    (Int.ofNat c.numerator) * (2 : Int)^h
  apply Int.eq_of_mul_eq_mul_right (show (2 : Int)^r ≠ 0 by omega)
  calc
    energy f addresses * 2^c.denominatorPower * 2^r =
        (energy f addresses * 2^r) * 2^c.denominatorPower := by ac_rfl
    _ = (energy (numerator s) addresses * 2^h) * 2^c.denominatorPower := by rw [power]
    _ = (Int.ofNat fiber.length * 2^c.denominatorPower) * 2^h := by rw [mass]; ac_rfl
    _ = (Int.ofNat c.numerator * 2^r) * 2^h := by rw [probability]
    _ = (Int.ofNat c.numerator * 2^h) * 2^r := by ac_rfl

def OriginalMarginals {n r : Nat} (s : Model n r) (h : Nat) (f : Bits n → Int) :
    {qs : List (MarginalRequest n)} → MarginalProofs r qs → Prop
  | [], .nil => True
  | q :: _, .cons p ps =>
    ProjectionWitness.WireOrderCorrect q.wires ∧ OriginalMarginal s h f q p.claim ∧
      OriginalMarginals s h f ps

theorem ordered_marginal_reference {n r h : Nat} {f : Bits n → Int} (s : Model n r)
    (hm : Matches h r f (numerator s)) {qs : List (MarginalRequest n)}
    (proof : MarginalProofs r qs) (good : ModelMarginals s proof) :
    OriginalMarginals s h f proof := by
  induction proof with
  | nil => trivial
  | @cons q qs p ps ih =>
    change ProjectionWitness.WireOrderCorrect q.wires ∧ ModelMarginal s q p.claim ∧
      ModelMarginals s ps at good
    exact ⟨good.1, marginal_reference s hm q p.claim good.2.1, ih good.2.2⟩

/-- Complete mathematical statement for the typed compact contract. The
physical-basis recurrence in the conclusion is a pointwise specification
only. No verifier loops through the original circuit's amplitudes. -/
theorem accepted_original_circuit {n r : Nat} (basis : BitVec n) (gates : List (Gate n))
    (hints : List (Hint n)) (queries : Queries n) (results : Results r queries)
    (accepted : circuitCheck basis gates hints queries results = true) :
    let exact := gates.foldl originalStep (0, exactBasis (TerminalWitness.unpack basis))
    ∃ s : Model n r,
      replay (initial basis) gates hints = some ⟨r, s⟩ ∧ Valid s ∧
      OrderedActions frameAction (initial basis) gates ⟨r, s⟩ ∧
      Matches exact.1 r exact.2 (numerator s) ∧
      (∀ x, (¬ ∃ z, point s.offset s.columns z = x) → exact.2 x = 0) ∧
      OriginalAmplitudes exact.1 exact.2 queries.amplitudes results.amplitudes ∧
      OriginalMarginals s exact.1 exact.2 results.marginals := by
  obtain ⟨_, _, _, s, hr, hv, path, amps, marg⟩ :=
    circuitCheck_sound basis gates hints queries results accepted
  have hm := checked_original_request_semantics (TerminalWitness.unpack basis) path
  refine ⟨s, hr, hv, path, hm, ?_, amplitude_reference s hm _ _ amps,
    ordered_marginal_reference s hm _ marg⟩
  intro x off
  obtain ⟨d, _, hx⟩ := hm
  rw [hx x]
  unfold numerator
  rw [selected_outside_support _ _ _ _ off, Int.mul_zero]

#print axioms amplitude_reference
#print axioms energy_map
#print axioms marginal_reference
#print axioms ordered_marginal_reference
#print axioms accepted_original_circuit
end SharkByte.OriginalSemantics
