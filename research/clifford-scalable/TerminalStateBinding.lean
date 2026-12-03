import TerminalWitness

/-! Bind all advertised SCW3 terminal-state fields to the independently
computed packed state. The wire parser owns its byte/shape checks. Nothing
here trusts a producer's terminal state, nor compares modulo a bit width. -/
namespace SharkByte.TerminalStateBinding
open SharkByte.TerminalWitness (State)

structure RawState where
  offset : Nat
  columns : List Nat
  phaseConstant : Nat
  linear : Nat
  rows : List Nat
  deriving DecidableEq

def serialize {r : Nat} (f : Fin r → Nat) : List Nat :=
  (List.finRange r).map f

def encode (s : State n r) : RawState :=
  ⟨s.offset.toNat, serialize (fun i => (s.columns i).toNat),
    if s.phaseConstant then 1 else 0, s.phaseLinear.toNat,
    serialize (fun i => (s.phaseUpper i).toNat)⟩

/-- A total typed view; never use it as admission. The guard below compares
raw integers first, so neither bit truncation nor fallback indexing can
make a bad wire record pass. -/
def rawToState (n r : Nat) (s : RawState) : State n r :=
  ⟨BitVec.ofNat n s.offset, fun i => BitVec.ofNat n (s.columns.getD i.val 0),
    s.phaseConstant == 1, BitVec.ofNat r s.linear,
    fun i => BitVec.ofNat r (s.rows.getD i.val 0)⟩

def Bounded (n r : Nat) (s : RawState) : Prop :=
  s.offset < 2^n ∧
  s.columns.length = r ∧ (∀ a ∈ s.columns, a < 2^n) ∧
  s.phaseConstant ≤ 1 ∧ s.linear < 2^r ∧
  s.rows.length = r ∧ (∀ a ∈ s.rows, a < 2^r)

def check (raw : RawState) (computed : State n r) : Bool :=
  decide (raw = encode computed)

private theorem serialize_getD {r : Nat} (f : Fin r → Nat) (i : Fin r) :
    (serialize f).getD i.val 0 = f i := by
  have hi : i.val < (serialize f).length := by simp [serialize]
  rw [← List.getElem_eq_getD (h := hi)]
  simp [serialize]

/-- Reinterpreting any admitted scalar uses its exact mathematical value,
not the residue of an out-of-range natural. -/
theorem nat_bitvec_roundtrip {width a : Nat} (h : a < 2^width) :
    (BitVec.ofNat width a).toNat = a := by
  simp [BitVec.toNat_ofNat, Nat.mod_eq_of_lt h]

theorem encode_bounded (s : State n r) : Bounded n r (encode s) := by
  refine ⟨s.offset.isLt, by simp [encode, serialize], ?_, ?_, s.phaseLinear.isLt,
    by simp [encode, serialize], ?_⟩
  · intro a h
    rcases List.mem_map.mp h with ⟨i, _, rfl⟩
    exact (s.columns i).isLt
  · by_cases h : s.phaseConstant <;> simp [encode, h]
  · intro a h
    rcases List.mem_map.mp h with ⟨i, _, rfl⟩
    exact (s.phaseUpper i).isLt

theorem rawToState_encode (s : State n r) : rawToState n r (encode s) = s := by
  have reassemble {w : Nat} (f : Fin r → BitVec w) :
      (fun i : Fin r => BitVec.ofNat w ((serialize fun j => (f j).toNat).getD i.val 0)) = f := by
    funext i
    rw [serialize_getD]
    simp
  cases s with
  | mk offset columns phaseConstant phaseLinear phaseUpper =>
    simp only [rawToState, encode]
    rw [reassemble columns, reassemble phaseUpper]
    cases phaseConstant <;> simp

/-- An accepted guard yields exact equality of the wire fields including
order, width, rank represented by list length, and global sign; it also
identifies the entire reinterpreted packed state without any cast loss. -/
theorem check_sound (raw : RawState) (computed : State n r)
    (h : check raw computed = true) :
    raw = encode computed ∧ Bounded n r raw ∧ rawToState n r raw = computed := by
  have hraw : raw = encode computed := of_decide_eq_true h
  refine ⟨hraw, ?_, ?_⟩
  · rw [hraw]
    exact encode_bounded computed
  · rw [hraw]
    exact rawToState_encode computed

theorem check_complete (computed : State n r) : check (encode computed) computed = true := by
  simp [check]

/-- Test field ordering and no modulo-width acceptance, on distinct
columns and nontrivial global/linear/quadratic phase. -/
def adversarialFields : List Bool :=
  let s : State 3 2 := ⟨5, fun i => if i.val = 0 then 2 else 4, true, 3,
    fun i => if i.val = 0 then 2 else 0⟩
  let raw := encode s
  [check raw s, check {raw with offset := 5+8} s, check {raw with columns := [4,2]} s,
   check {raw with phaseConstant := 0} s, check {raw with phaseConstant := 3} s,
   check {raw with linear := 3+4} s, check {raw with rows := [1,0]} s,
   check {raw with rows := [2]} s, check {raw with rows := [2,0,0]} s,
   check {raw with columns := [2]} s]

theorem adversarialFields_correct :
    adversarialFields = [true,false,false,false,false,false,false,false,false,false] := by decide

#print axioms nat_bitvec_roundtrip
#print axioms encode_bounded
#print axioms rawToState_encode
#print axioms check_sound
#print axioms check_complete
#print axioms adversarialFields_correct
end SharkByte.TerminalStateBinding
