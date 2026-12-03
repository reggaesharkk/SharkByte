import ProjectionWitness

/-!
Ordered terminal claims over one typed packed Clifford state. Marginal
requests retain wire tuple positions and outcome widths in their types.
-/
namespace SharkByte.OrderedTerminal

open AffineFoundations TerminalWitness ProjectionWitness

structure MarginalRequest (n : Nat) where
  width : Nat
  wires : Fin width → Fin n
  outcome : BitVec width

structure MarginalProof {n : Nat} (r : Nat) (q : MarginalRequest n) where
  imageRank : Nat
  freeCount : Nat
  rank : RankWitness q.width r imageRank
  completion : Complement r imageRank freeCount
  claim : MarginalClaim q.width r

/-- The spine fixes the correspondence to the caller's exact query list,
including order, length, widths, wire tuples and outcomes. -/
inductive MarginalProofs {n : Nat} (r : Nat) : List (MarginalRequest n) → Type
  | nil : MarginalProofs r []
  | cons {q qs} : MarginalProof r q → MarginalProofs r qs → MarginalProofs r (q :: qs)

def checkMarginals {n r : Nat} (s : State n r) (rows : Fin r → BitVec n) :
    {qs : List (MarginalRequest n)} → MarginalProofs r qs → Bool
  | [], .nil => true
  | q :: _, .cons p ps =>
      checkMarginal s rows q.wires q.outcome p.rank p.completion p.claim &&
        checkMarginals s rows ps

def MarginalsCorrect {n r : Nat} (s : State n r) :
    {qs : List (MarginalRequest n)} → MarginalProofs r qs → Prop
  | [], .nil => True
  | q :: _, .cons p ps =>
      WireOrderCorrect q.wires ∧ MarginalCorrect s q.wires q.outcome p.claim ∧
        MarginalsCorrect s ps

theorem checkMarginals_sound {n r : Nat} (s : State n r) (rows : Fin r → BitVec n)
    {qs : List (MarginalRequest n)} (proof : MarginalProofs r qs)
    (h : checkMarginals s rows proof = true) : MarginalsCorrect s proof := by
  induction proof with
  | nil => trivial
  | @cons q qs p ps ih =>
    simp only [checkMarginals, Bool.and_eq_true_iff] at h
    have hq := checkMarginal_sound s rows q.wires q.outcome p.rank p.completion p.claim h.1
    exact ⟨hq.2.1, hq.2.2, ih h.2⟩

structure Queries (n : Nat) where
  amplitudes : List (BitVec n)
  marginals : List (MarginalRequest n)

structure Results {n : Nat} (r : Nat) (q : Queries n) where
  independence : Fin r → BitVec n
  amplitudes : List (Claim n r)
  marginals : MarginalProofs r q.marginals

def terminalCheck {n r : Nat} (s : State n r) (q : Queries n) (out : Results r q) : Bool :=
  decide (q.marginals.length ≤ 32) &&
    TerminalWitness.verify s q.amplitudes out.independence out.amplitudes &&
    checkMarginals s out.independence out.marginals

/-- Both query families are bound to one and the same supplied state. -/
theorem terminalCheck_sound {n r : Nat} (s : State n r) (q : Queries n) (out : Results r q)
    (h : terminalCheck s q out = true) :
    (0 < n ∧ n ≤ 1000 ∧ r ≤ n ∧ q.amplitudes.length ≤ 32 ∧ q.marginals.length ≤ 32) ∧
    Independent (fun i => unpack (s.columns i)) ∧
    ClaimsCorrect s q.amplitudes out.amplitudes ∧ MarginalsCorrect s out.marginals := by
  simp only [terminalCheck, Bool.and_eq_true_iff, decide_eq_true_eq] at h
  have ha := TerminalWitness.verify_sound s q.amplitudes out.independence out.amplitudes h.1.2
  exact ⟨⟨ha.1.1, ha.1.2.1, ha.1.2.2.1, ha.1.2.2.2, h.1.1⟩,
    ha.2.1, ha.2.2, checkMarginals_sound s out.independence out.marginals h.2⟩

/-- The pointwise relation for each gate is composed over exactly the ordered
gate list, existentially exposing the intermediate states. -/
inductive OrderedActions {S G : Type} (action : G → S → S → Prop) : S → List G → S → Prop
  | nil (state : S) : OrderedActions action state [] state
  | cons {start next final : S} {g : G} {gs : List G} :
      action g start next → OrderedActions action next gs final →
        OrderedActions action start (g :: gs) final

#print axioms checkMarginals_sound
#print axioms terminalCheck_sound

end SharkByte.OrderedTerminal
