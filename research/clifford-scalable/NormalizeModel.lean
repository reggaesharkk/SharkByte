import ScalableTransition
import PackedPhase

/-! A bounded-size per-prefix representation after construction of a gate's
candidate. Packing materializes physical columns so later gates do not
re-evaluate a nested closure chain. Phase terms are re-extracted from unique
packed coefficient slots, not kept as an ever-growing monomial expression. -/
namespace SharkByte.NormalizeModel
open SharkByte.AffineFoundations
open SharkByte.ScalableTransition

def freezeColumnMap {n r : Nat} (cols : Fin r → Bits n) : Fin r → Bits n :=
  let values := Array.ofFn (fun i => PackedPhase.packBits (cols i))
  fun j => TerminalWitness.unpack (getElem values j.val (by simp [values]))

theorem freezeColumnMap_eq {n r : Nat} (cols : Fin r → Bits n) : freezeColumnMap cols = cols := by
  funext j q
  simp [freezeColumnMap]

def toPackedState {n r : Nat} (s : Model n r) : TerminalWitness.State n r :=
  let values := Array.ofFn (fun j => PackedPhase.packBits (s.columns j))
  let phase := PackedPhase.compile s.terms
  ⟨PackedPhase.packBits s.offset, fun i => getElem values i.val (by simp [values]),
    phase.constant, phase.linear, phase.rows⟩

def ofPackedState {n r : Nat} (s : TerminalWitness.State n r) : Model n r :=
  ⟨TerminalWitness.unpack s.offset, fun i => TerminalWitness.unpack (s.columns i), PackedPhase.toTerms (PackedPhase.fromState s)⟩

theorem packed_offset {n r : Nat} (s : Model n r) :
    TerminalWitness.unpack (toPackedState s).offset = s.offset := by
  funext i
  simp [toPackedState]

theorem packed_columns {n r : Nat} (s : Model n r) :
    (fun i => TerminalWitness.unpack ((toPackedState s).columns i)) = s.columns := by
  exact freezeColumnMap_eq s.columns

theorem packed_phase {n r : Nat} (s : Model n r) :
    TerminalWitness.phase (toPackedState s) = SharkByte.HadamardContraction.polynomial s.terms := by
  funext z
  change TerminalWitness.phase (PackedPhase.withPhase (toPackedState s) (PackedPhase.compile s.terms)) z = _
  exact PackedPhase.compile_phase _ _ _

def normalize {n r : Nat} (s : Model n r) : Model n r := ofPackedState (toPackedState s)

theorem normalize_valid_iff {n r : Nat} (s : Model n r) : Valid (normalize s) ↔ Valid s := by
  change Independent (fun i => TerminalWitness.unpack ((toPackedState s).columns i)) ↔ _
  rw [packed_columns]
  rfl

theorem normalize_numerator {n r : Nat} (s : Model n r) (x : Bits n) :
    numerator (normalize s) x = numerator s x := by
  change selected (TerminalWitness.unpack (toPackedState s).offset)
    (fun i => TerminalWitness.unpack ((toPackedState s).columns i))
    (SharkByte.HadamardContraction.polynomial (PackedPhase.toTerms (PackedPhase.fromState (toPackedState s)))) x = _
  have pe : SharkByte.HadamardContraction.polynomial (PackedPhase.toTerms (PackedPhase.fromState (toPackedState s))) =
      TerminalWitness.phase (toPackedState s) := funext (PackedPhase.toTerms_phase (toPackedState s))
  rw [packed_offset, packed_columns, pe, packed_phase]
  rfl

#print axioms freezeColumnMap_eq
#print axioms packed_offset
#print axioms packed_columns
#print axioms packed_phase
#print axioms normalize_valid_iff
#print axioms normalize_numerator
end SharkByte.NormalizeModel
