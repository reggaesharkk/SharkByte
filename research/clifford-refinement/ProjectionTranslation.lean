import OrderedTerminal
import PackedPhase

/-! Convert finite SCW3 projection proof fields to the ordered packed query
types, synthesize the omitted complement and terminal row witnesses, and
validate the synthesized witnesses before relying on them. -/
namespace SharkByte.ProjectionTranslation
open AffineFoundations OrderedTerminal ProjectionWitness

structure ProjectionPayload where
  basisIndices : List Nat
  dualMasks : List Nat
  coordinates : List Nat
  deriving Inhabited

def exactVec (width : Nat) (items : List α) : Option (Fin width → α) :=
  if h : items.length = width then
    some (fun i => items.get (Fin.cast h.symm i))
  else none

def boundedIndex (width value : Nat) : Option (Fin width) :=
  if h : value < width then some ⟨value, h⟩ else none

def boundedWord (width value : Nat) : Option (BitVec width) :=
  if value < 2 ^ width then some (BitVec.ofNat width value) else none

def increasing : List Nat → Bool
  | [] => true
  | [_] => true
  | a :: b :: rest => decide (a < b) && increasing (b :: rest)

def orderedPacked {n m : Nat} (wires : Fin m → Fin n) (word : BitVec n) : BitVec m :=
  PackedPhase.packBits (project wires (TerminalWitness.unpack word))

theorem orderedPacked_bit {n m : Nat} (wires : Fin m → Fin n) (word : BitVec n) (i : Fin m) :
    TerminalWitness.unpack (orderedPacked wires word) i = TerminalWitness.unpack word (wires i) :=
  PackedPhase.unpack_packBits _ _

def wirePresent {n m : Nat} (wires : Fin m → Fin n) (i : Fin n) : Bool :=
  (List.finRange m).any (fun j => decide (wires j = i))

def physicalMask {n m : Nat} (wires : Fin m → Fin n) : BitVec n :=
  PackedPhase.packBits (wirePresent wires)

def scatter {n m : Nat} (wires : Fin m → Fin n) (bits : Bits m) : Bits n :=
  fun i => (List.finRange m).any (fun j => decide (wires j = i) && bits j)

def scatterPacked {n m : Nat} (wires : Fin m → Fin n) (word : BitVec m) : BitVec n :=
  PackedPhase.packBits (scatter wires (TerminalWitness.unpack word))

theorem scatter_project_bit {n m : Nat} (wires : Fin m → Fin n) (bits : Bits n) (i : Fin n) :
    scatter wires (project wires bits) i = (wirePresent wires i && bits i) := by
  have e : (fun j => decide (wires j = i) && project wires bits j) =
      (fun j => decide (wires j = i) && bits i) := by
    funext j
    by_cases h : wires j = i <;> simp [h, project]
  unfold scatter wirePresent
  rw [e]
  cases bits i <;> simp

/-- A physical rank dual with no unmeasured bits survives projection and
scatter exactly, including under a nonmonotone query order. -/
theorem rank_dual_roundtrip_bit {n m : Nat} (wires : Fin m → Fin n) (word : BitVec n)
    (h : (physicalMask wires &&& word) = word) (i : Fin n) :
    TerminalWitness.unpack (scatterPacked wires (orderedPacked wires word)) i =
      TerminalWitness.unpack word i := by
  have hp : TerminalWitness.unpack (orderedPacked wires word) =
      project wires (TerminalWitness.unpack word) := funext (orderedPacked_bit wires word)
  change TerminalWitness.unpack (PackedPhase.packBits
    (scatter wires (TerminalWitness.unpack (orderedPacked wires word)))) i =
      TerminalWitness.unpack word i
  rw [PackedPhase.unpack_packBits, hp, scatter_project_bit]
  have hi : (TerminalWitness.unpack (physicalMask wires) i && TerminalWitness.unpack word i) =
      TerminalWitness.unpack word i := by
    simpa only [TerminalWitness.unpack, BitVec.getLsbD_and] using
      congrArg (fun w => TerminalWitness.unpack w i) h
  simpa only [physicalMask, PackedPhase.unpack_packBits] using hi

private def findPosition [BEq α] (items : List α) (value : α) : Option (Fin items.length) :=
  (List.finRange items.length).find? (fun i => items.get i == value)

structure RankCompletion {n : Nat} (r : Nat) (q : MarginalRequest n) where
  imageRank : Nat
  freeCount : Nat
  rank : RankWitness q.width r imageRank
  completion : Complement r imageRank freeCount

/-- Deterministic translation of selected indices, physical-order rank duals,
and compact nonbasis coordinates. The original input index order is preserved. -/
def translate {n : Nat} (r : Nat) (q : MarginalRequest n) (raw : ProjectionPayload) :
    Option (RankCompletion r q) := do
  if n > 1000 || r > n || q.width > n || !wiresCheck q.wires then none else
  if raw.basisIndices.length > min r q.width || !increasing raw.basisIndices then none else
  let basis ← raw.basisIndices.mapM (boundedIndex r)
  let free := (List.finRange r).filter (fun i => !(basis.contains i))
  if free.length != r - basis.length then none else
  let mask := physicalMask q.wires
  let duals ← raw.dualMasks.mapM fun d => do
    let row ← boundedWord n d
    if (mask &&& row) == row then some (orderedPacked q.wires row) else none
  let dual ← exactVec basis.length duals
  let packedCoords ← raw.coordinates.mapM (boundedWord basis.length)
  let coord ← exactVec free.length packedCoords
  let rawLocations ← (List.finRange r).mapM fun i =>
    match findPosition basis i with
    | some j => some (Sum.inl j)
    | none => (findPosition free i).map Sum.inr
  let locations ← exactVec r rawLocations
  let completion : Complement r basis.length free.length := ⟨free.get, locations⟩
  let rank : RankWitness q.width r basis.length :=
    ⟨basis.get, dual, fun i => match locations i with
      | .inl j => PackedPhase.packBits (basisBit j)
      | .inr j => coord j⟩
  if partitionCheck rank.selectedIndex completion then
    some ⟨basis.length, free.length, rank, completion⟩
  else none

/-- Member coordinates are indexed by the full original rank. A nonmember
separator is projected from physical positions. Its unmeasured bits do not
take part in the masked physical equations and are not retained here. -/
def translateOutcome {n : Nat} (r : Nat) (q : MarginalRequest n)
    (kind mask : Nat) : Option (OutcomeWitness q.width r) :=
  if n > 1000 || r > n || q.width > n then none else
  match kind with
  | 1 => (boundedWord r mask).map OutcomeWitness.coordinate
  | 0 => (boundedWord n mask).map (fun word => .separator (orderedPacked q.wires word))
  | _ => none

def translateMarginal {n : Nat} (r : Nat) (q : MarginalRequest n)
    (raw : ProjectionPayload) (numerator power proofKind proofMask : Nat) :
    Option (MarginalProof r q) := do
  let rank ← translate r q raw
  let witness ← translateOutcome r q proofKind proofMask
  some ⟨rank.imageRank, rank.freeCount, rank.rank, rank.completion, ⟨numerator, power, witness⟩⟩

theorem translatedMarginal_fields {n r : Nat} (q : MarginalRequest n) (raw : ProjectionPayload)
    (numerator power kind mask : Nat) (p : MarginalProof r q)
    (h : translateMarginal r q raw numerator power kind mask = some p) :
    p.claim.numerator = numerator ∧ p.claim.denominatorPower = power ∧
      translateOutcome r q kind mask = some p.claim.witness := by
  unfold translateMarginal at h
  cases hr : translate r q raw with
  | none => simp [hr] at h
  | some rank =>
    cases hw : translateOutcome r q kind mask with
    | none => simp [hr, hw] at h
    | some witness =>
      simp [hr, hw] at h
      subst p
      exact ⟨rfl, rfl, rfl⟩

/-- Translation proposes typed data; the actual rank, partition, terminal
state and membership equations are independently checked by the consumer. -/
theorem translatedMarginal_sound {n r : Nat} (s : TerminalWitness.State n r)
    (rows : Fin r → BitVec n) (q : MarginalRequest n) (raw : ProjectionPayload)
    (numerator power kind mask : Nat) (p : MarginalProof r q)
    (h : translateMarginal r q raw numerator power kind mask = some p)
    (accepted : checkMarginal s rows q.wires q.outcome p.rank p.completion p.claim = true) :
    p.claim.numerator = numerator ∧ p.claim.denominatorPower = power ∧
      WireOrderCorrect q.wires ∧ MarginalCorrect s q.wires q.outcome p.claim := by
  have f := translatedMarginal_fields q raw numerator power kind mask p h
  exact ⟨f.1, f.2.1, (checkMarginal_sound s rows q.wires q.outcome p.rank p.completion
    p.claim accepted).2⟩


theorem boundedWord_exact {width value : Nat} {word : BitVec width}
    (h : boundedWord width value = some word) : value < 2 ^ width ∧ word.toNat = value := by
  by_cases hv : value < 2 ^ width
  · simp only [boundedWord, hv, ite_true, Option.some.injEq] at h
    rw [← h, BitVec.toNat_ofNat, Nat.mod_eq_of_lt hv]
    exact ⟨hv, rfl⟩
  · simp [boundedWord, hv] at h

theorem rank_dual_roundtrip {n m : Nat} (wires : Fin m → Fin n) (word : BitVec n)
    (h : (physicalMask wires &&& word) = word) :
    scatterPacked wires (orderedPacked wires word) = word := by
  apply BitVec.eq_of_getLsbD_eq
  intro i hi
  exact rank_dual_roundtrip_bit wires word h ⟨i, hi⟩

/-! Terminal dual rows are absent from SCW3. An ordinary triangular
elimination produces candidates, but only a successful independent check
can pass those rows to the typed terminal verifier. -/

private def insertPivot {n : Nat} (row : Fin n × BitVec n) :
    List (Fin n × BitVec n) → List (Fin n × BitVec n)
  | [] => [row]
  | p :: ps => if p.1.val < row.1.val then row :: p :: ps else p :: insertPivot row ps

private def pivotAxis {n : Nat} (p : Fin n) : BitVec n := BitVec.ofNat n (1 <<< p.val)

private def candidateRows {n r : Nat} (s : TerminalWitness.State n r) :
    Option (Fin r → BitVec n) := do
  if n > 1000 || r > n then none else
  let (_, reversed) ← (List.finRange r).foldlM
    (fun (pivots, preceding) i => do
      let residual := pivots.foldl (fun v p =>
          if v.getLsbD p.1.val then v ^^^ p.2 else v) (s.columns i)
      if residual == 0 then none else
      let pivot ← boundedIndex n residual.toNat.log2
      let row := pivots.reverse.foldl (fun acc p =>
        if (acc &&& p.2).cpop.getLsbD 0 then acc ^^^ pivotAxis p.1 else acc)
        (pivotAxis pivot)
      some (insertPivot (pivot, residual) pivots, row :: preceding))
    (([] : List (Fin n × BitVec n)), ([] : List (BitVec n)))
  exactVec r reversed.reverse

def deriveDuals {n r : Nat} (s : TerminalWitness.State n r) : Option (Fin r → BitVec n) := do
  let rows ← candidateRows s
  if TerminalWitness.independentCheck s rows then some rows else none

theorem deriveDuals_sound {n r : Nat} (s : TerminalWitness.State n r) (rows : Fin r → BitVec n)
    (h : deriveDuals s = some rows) :
    TerminalWitness.independentCheck s rows = true ∧
      Independent (fun i => TerminalWitness.unpack (s.columns i)) := by
  unfold deriveDuals at h
  cases hc : candidateRows s with
  | none => simp [hc] at h
  | some found =>
    by_cases hi : TerminalWitness.independentCheck s found = true
    · simp [hc, hi] at h
      subst rows
      exact ⟨hi, TerminalWitness.independentCheck_sound s found hi⟩
    · simp [hc, hi] at h

private def swappedQuery : MarginalRequest 3 := ⟨2, fun i => if i = 0 then 2 else 0, 0#2⟩

theorem demo_ordered_mask :
    (orderedPacked swappedQuery.wires 4#3).toNat = 1 := by decide

theorem demo_reject_unmeasured_rank_dual :
    (translate 1 swappedQuery ⟨[0], [6], []⟩).isSome = false := by decide

theorem demo_free_complement :
    ((translate 3 swappedQuery ⟨[1], [4], [1, 0]⟩).map
      (fun p => (List.finRange p.freeCount).map (fun j => (p.completion.freeIndex j).val))) =
      some [0, 2] := by decide

theorem demo_separator_ignores_unmeasured :
    ((translateOutcome 1 swappedQuery 0 6).map (fun witness =>
      match witness with
      | .separator row => row.toNat
      | .coordinate _ => 0)) = some 1 := by decide

private def overlappingState : TerminalWitness.State 3 2 :=
  ⟨0#3, fun i => if i = 0 then 3#3 else 5#3, false, 0#2, fun _ => 0#2⟩

theorem demo_dual_generator :
    ((deriveDuals overlappingState).map (TerminalWitness.independentCheck overlappingState)) =
      some true := by decide

theorem demo_dependent_dual_rejected :
    (deriveDuals { overlappingState with columns := fun _ => 3#3 }).isSome = false := by decide

private def demoCombinedCheck : Bool :=
  match deriveDuals overlappingState, translateMarginal 2 swappedQuery
      ⟨[0, 1], [5, 4], []⟩ 1 2 1 0 with
  | some rows, some p =>
    checkMarginal overlappingState rows swappedQuery.wires swappedQuery.outcome
      p.rank p.completion p.claim
  | _, _ => false

theorem demo_checked_translated_marginal : demoCombinedCheck = true := by decide

theorem demo_zero_width :
    ((translateMarginal 0 (⟨0, Fin.elim0, 0#0⟩ : MarginalRequest 1)
      ⟨[], [], []⟩ 1 0 1 0).map (fun p => (p.imageRank, p.freeCount))) = some (0, 0) := by decide

#print axioms orderedPacked_bit
#print axioms scatter_project_bit
#print axioms rank_dual_roundtrip_bit
#print axioms rank_dual_roundtrip
#print axioms translatedMarginal_fields
#print axioms translatedMarginal_sound
#print axioms boundedWord_exact
#print axioms deriveDuals_sound
#print axioms demo_ordered_mask
#print axioms demo_reject_unmeasured_rank_dual
#print axioms demo_free_complement
#print axioms demo_separator_ignores_unmeasured
#print axioms demo_dual_generator
#print axioms demo_dependent_dual_rejected
#print axioms demo_checked_translated_marginal
#print axioms demo_zero_width

end SharkByte.ProjectionTranslation
