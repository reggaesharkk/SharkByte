import ScalableCircuit
import TerminalStateBinding

/-! Checked translation from the original SCW3-shaped fields into the typed
scalable checker. The original data are supplied independently of the typed
conversion. This module does not parse bytes or claim source-language
implementation refinement. -/
namespace SharkByte.CheckedBridge

open AffineFoundations ScalableTransition ScalableCircuit OrderedTerminal

abbrev GateImage := String × List Nat
abbrev SpanImage := Nat × Nat
abbrev AmplitudeImage := Nat × Int × Nat
abbrev MarginalQueryImage := List Nat × Nat
abbrev ProbabilityImage := MarginalQueryImage × Nat × Nat
abbrev ProjectionImage := List Nat × List Nat × List Nat

structure Original where
  qubits : Nat
  basis : Nat
  gates : List GateImage
  amplitudes : List AmplitudeImage
  probabilities : List ProbabilityImage
  hadamards : List SpanImage
  amplitudeWitnesses : List SpanImage
  marginalWitnesses : List SpanImage
  projections : List ProjectionImage
  state : TerminalStateBinding.RawState

def gateImage {n : Nat} : Gate n → GateImage
  | .x q => ("x", [q.val])
  | .z q => ("z", [q.val])
  | .cx c t => ("cx", [c.val, t.val])
  | .h q => ("h", [q.val])

def hintImage {n : Nat} : Hint n → Option SpanImage
  | .plain => none
  | .grow row => some (0, row.toNat)
  | .contract d _ => some (1, d)

def ampImage {n r : Nat} (x : BitVec n) (claim : TerminalWitness.Claim n r) : AmplitudeImage :=
  (x.toNat, claim.numerator, if claim.numerator = 0 then 0 else claim.denominatorPower)

def ampWitnessImage {n r : Nat} (claim : TerminalWitness.Claim n r) : SpanImage :=
  match claim.witness with
  | .coordinate x => (1, x.toNat)
  | .separator row => (0, row.toNat)

def wireList {n : Nat} (q : MarginalRequest n) : List Nat :=
  (List.finRange q.width).map (fun i => (q.wires i).val)

def queryMask (w : List Nat) : Nat := w.foldl (fun m i => m ||| (2 ^ i)) 0

def scatter {n : Nat} (q : MarginalRequest n) (x : BitVec q.width) : Nat :=
  (List.finRange q.width).foldl
    (fun m i => if x.getLsbD i.val then m ||| (2 ^ (q.wires i).val) else m) 0

def marginalWitnessImage {n r : Nat} (q : MarginalRequest n)
    (claim : ProjectionWitness.MarginalClaim q.width r) : SpanImage :=
  match claim.witness with
  | .coordinate x => (1, x.toNat)
  | .separator row => (0, scatter q row)

def projectionImage {n r : Nat} (q : MarginalRequest n) (p : MarginalProof r q) : ProjectionImage :=
  let indexes := (List.finRange p.imageRank).map (fun i => (p.rank.selectedIndex i).val)
  let duals := (List.finRange p.imageRank).map (fun i => scatter q (p.rank.dual i))
  let dependent := (List.finRange r).filterMap (fun i =>
    if indexes.contains i.val then none else some (p.rank.recompose i).toNat)
  (indexes, duals, dependent)

structure MarginalImage where
  probability : ProbabilityImage
  span : SpanImage
  mask : Nat
  projection : ProjectionImage

def marginalImages {n r : Nat} :
    {qs : List (MarginalRequest n)} → MarginalProofs r qs → List MarginalImage
  | [], .nil => []
  | q :: _, .cons p ps =>
    ⟨((wireList q, q.outcome.toNat), p.claim.numerator, p.claim.denominatorPower),
      marginalWitnessImage q p.claim, queryMask (wireList q), projectionImage q p⟩ ::
      marginalImages ps

/-- Distinct masks use first occurrence order. If a mask is reused with
another wire tuple, the erasure of its transferred witness must still
match the very same physical projection proof. -/
def uniqueProjections (images : List MarginalImage) : Option (List ProjectionImage) := do
  let unique ← images.foldlM (fun seen x =>
    match seen.lookup x.mask with
    | some p => if p = x.projection then some seen else none
    | none => some (seen ++ [(x.mask, x.projection)])) ([] : List (Nat × ProjectionImage))
  return unique.map Prod.snd

/-- An original zero-probability separator can contain irrelevant physical
bits. Python's v3 pairing ignores bits outside the requested mask, so we
explicitly erase only those bits; all membership bits remain exact. -/
def effectiveMarginalWitness (p : ProbabilityImage) (w : SpanImage) : SpanImage :=
  if w.1 = 0 then (0, w.2 &&& queryMask p.1.1) else w

def FieldsAgree {n r : Nat} (original : Original) (basis : BitVec n)
    (gates : List (Gate n)) (hints : List (Hint n)) (queries : Queries n)
    (results : Results r queries) : Prop :=
  let m := marginalImages results.marginals
  original.qubits = n ∧ original.basis = basis.toNat ∧ original.gates = gates.map gateImage ∧
  original.amplitudes = List.zipWith ampImage queries.amplitudes results.amplitudes ∧
  original.probabilities = m.map MarginalImage.probability ∧
  original.hadamards = hints.filterMap hintImage ∧
  original.amplitudeWitnesses = results.amplitudes.map ampWitnessImage ∧
  original.marginalWitnesses.length = original.probabilities.length ∧
  List.zipWith effectiveMarginalWitness original.probabilities original.marginalWitnesses =
    m.map MarginalImage.span ∧
  uniqueProjections m = some original.projections

instance {n r : Nat} (original : Original) (basis : BitVec n)
    (gates : List (Gate n)) (hints : List (Hint n)) (queries : Queries n) (results : Results r queries) :
    Decidable (FieldsAgree original basis gates hints queries results) := by
  unfold FieldsAgree
  infer_instance

def check {n r : Nat} (original : Original) (basis : BitVec n)
    (gates : List (Gate n)) (hints : List (Hint n)) (queries : Queries n)
    (results : Results r queries) : Bool :=
  if decide (0 < n ∧ n ≤ 1000 ∧ gates.length ≤ 4096 ∧ (gates.filter isHadamard).length ≤ 1024) &&
      decide (FieldsAgree original basis gates hints queries results) then
    match replay (initial basis) gates hints with
    | none => false
    | some ⟨k, s⟩ =>
      if e : k = r then
        let packed := NormalizeModel.toPackedState (e ▸ s)
        TerminalStateBinding.check original.state packed && terminalCheck packed queries results
      else false
  else false

theorem amplitude_queries_preserved {n r : Nat} (s : Model n r)
    (xs : List (BitVec n)) (cs : List (TerminalWitness.Claim n r))
    (h : ModelAmplitudes s xs cs) :
    (List.zipWith ampImage xs cs).map Prod.fst = xs.map BitVec.toNat := by
  induction xs generalizing cs with
  | nil => rfl
  | cons x xs ih =>
    cases cs with
    | nil => exact False.elim h
    | cons c cs =>
      simp only [List.zipWith_cons_cons, List.map_cons, ampImage]
      rw [ih cs h.2.2]

theorem marginal_queries_preserved {n r : Nat} {qs : List (MarginalRequest n)}
    (proofs : MarginalProofs r qs) :
    (marginalImages proofs).map (fun x => x.probability.1) =
      qs.map (fun q => (wireList q, q.outcome.toNat)) := by
  induction proofs with
  | nil => rfl
  | cons p ps ih =>
    simp only [marginalImages, List.map_cons, ih]

-- The stream of fields above is directly checkable; the proof below
-- additionally connects acceptance to the independently checked circuit.
theorem accepted_original_circuit {n r : Nat} (original : Original) (basis : BitVec n)
    (gates : List (Gate n)) (hints : List (Hint n)) (queries : Queries n)
    (results : Results r queries)
    (h : check original basis gates hints queries results = true) :
    FieldsAgree original basis gates hints queries results ∧
    (0 < n ∧ n ≤ 1000 ∧ gates.length ≤ 4096 ∧ (gates.filter isHadamard).length ≤ 1024) ∧
    (∀ x, numerator (initial basis).2 x = CircuitDenominator.exactBasis (TerminalWitness.unpack basis) x) ∧
    gates.length = hints.length ∧
    original.amplitudes.map Prod.fst = queries.amplitudes.map BitVec.toNat ∧
    original.probabilities.map Prod.fst = queries.marginals.map (fun q => (wireList q, q.outcome.toNat)) ∧
    ∃ s : Model n r, replay (initial basis) gates hints = some ⟨r, s⟩ ∧ Valid s ∧
      OrderedActions frameAction (initial basis) gates ⟨r, s⟩ ∧
      (let exact := gates.foldl CircuitDenominator.originalStep
        (0, CircuitDenominator.exactBasis (TerminalWitness.unpack basis))
       ExactScale.Matches exact.1 r exact.2 (numerator s)) ∧
      ModelAmplitudes s queries.amplitudes results.amplitudes ∧ ModelMarginals s results.marginals ∧
      original.state = TerminalStateBinding.encode (NormalizeModel.toPackedState s) ∧
      TerminalStateBinding.Bounded n r original.state ∧
      TerminalStateBinding.rawToState n r original.state = NormalizeModel.toPackedState s := by
  classical
  unfold check at h
  split at h
  · rename_i accepted
    have ⟨hadmission, hfields⟩ := Bool.and_eq_true_iff.mp accepted
    have hf := of_decide_eq_true hfields
    cases he : replay (initial basis) gates hints with
    | none => simp [he] at h
    | some after =>
      obtain ⟨k, s⟩ := after
      by_cases eq : k = r
      · subst k
        simp only [he, dite_true, Bool.and_eq_true_iff] at h
        have hr := replay_sound (initial basis) ⟨r, s⟩ gates hints
          (init_valid (TerminalWitness.unpack basis)) he
        have ht := terminalCheck_sound (NormalizeModel.toPackedState s) queries results h.2
        have ha := packed_amplitudes_sound s queries.amplitudes results.amplitudes ht.2.2.1
        have hm := packed_marginals_sound s results.marginals ht.2.2.2
        have exactPath := CircuitDenominator.checked_original_request_semantics
          (TerminalWitness.unpack basis) hr.2.2
        have boundState := TerminalStateBinding.check_sound _ _ h.1
        have hfa := hf
        unfold FieldsAgree at hfa
        have hqA := hfa.2.2.2.1
        have hqM := hfa.2.2.2.2.1
        refine ⟨hf, of_decide_eq_true hadmission, initial_numerator basis, hr.1, ?_, ?_,
          s, rfl, hr.2.1, hr.2.2, exactPath, ha, hm, boundState⟩
        · rw [hqA]
          exact amplitude_queries_preserved s _ _ ha
        · rw [hqM, List.map_map]
          exact marginal_queries_preserved results.marginals
      · simp [he, eq] at h
  · contradiction

#print axioms amplitude_queries_preserved
#print axioms marginal_queries_preserved
#print axioms accepted_original_circuit

end SharkByte.CheckedBridge
