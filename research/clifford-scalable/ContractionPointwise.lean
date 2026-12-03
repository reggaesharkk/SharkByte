import AffineFoundations
import HadamardContraction

/-! Connect the rank-decreasing phase-pair law to the same full pointwise
Hadamard action used by the affine rank-growing theorem. No state list or
support enumeration is used. The old columns need independence; the
physical unit is represented by a separately checkable coordinate vector. -/
namespace SharkByte.ContractionPointwise

open SharkByte.AffineFoundations
abbrev HCFree {r : Nat} (p : Fin r) := HadamardContraction.Free p

theorem paired_point {n r : Nat} (q : Fin n) (offset : Bits n)
    (cols : Fin r → Bits n) (d c : Bits r) (member : linear cols d = basisBit q) :
    point offset cols (add c d) =
      put q (!(point offset cols c q)) (point offset cols c) := by
  simp only [point, linear_xor, member]
  funext i
  rw [put_if]
  by_cases h : i = q
  · subst i
    simp [add, basisBit]
  · simp [add, basisBit, h]

theorem physical_put_agrees {n : Nat} (q : Fin n) (v : Bits n) (b : Bool) :
    HadamardContraction.putBit q v b = put q b v := by
  funext i
  rw [put_if]
  rfl

theorem paired_chart {n r : Nat} (q : Fin n) (offset : Bits n)
    (cols : Fin r → Bits n) (d : Bits r) (p : Fin r) (u : HCFree p)
    (member : linear cols d = basisBit q) :
    point offset cols (HadamardContraction.joinPivot p d u true) =
      put q (!(point offset cols (HadamardContraction.joinPivot p d u false) q))
        (point offset cols (HadamardContraction.joinPivot p d u false)) := by
  rw [HadamardContraction.join_true, HadamardContraction.join_false]
  exact paired_point q offset cols d _ member

private theorem hrow_of_pair (a b input output : Bool) :
    (if input then sign b + sign output * sign a else
      sign a + sign output * sign b) = HadamardContraction.hRow a b input output := by
  cases a <;> cases b <;> cases input <;> cases output <;> decide

theorem had_on_fiber {n r : Nat} (q : Fin n) (offset : Bits n)
    (cols : Fin r → Bits n) (phase : Bits r → Bool)
    (d : Bits r) (p : Fin r) (u : HCFree p) (x : Bits n)
    (independent : Independent cols) (member : linear cols d = basisBit q)
    (same : clear q (point offset cols (HadamardContraction.joinPivot p d u false)) =
      clear q x) :
    hadNumerator q offset cols phase x =
      HadamardContraction.hRow
        (phase (HadamardContraction.joinPivot p d u false))
        (phase (HadamardContraction.joinPivot p d u true))
        ((point offset cols (HadamardContraction.joinPivot p d u false)) q) (x q) := by
  let i0 := HadamardContraction.joinPivot p d u false
  let i1 := HadamardContraction.joinPivot p d u true
  let b := point offset cols i0 q
  have lo : put q b x = point offset cols i0 :=
    (put_congr_clear q b same.symm).trans (put_recovers q _)
  have hi : put q (!b) x = point offset cols i1 :=
    (put_congr_clear q (!b) same.symm).trans (paired_chart q offset cols d p u member).symm
  change hadNumerator q offset cols phase x =
    HadamardContraction.hRow (phase i0) (phase i1) b (x q)
  rw [← hrow_of_pair]
  unfold hadNumerator
  cases hb : b
  · rw [hb] at lo hi
    simp only [Bool.not_false] at hi
    simp only [lo, hi, selected_on_support independent, Bool.false_eq_true, ite_false]
  · rw [hb] at lo hi
    simp only [Bool.not_true] at hi
    simp only [lo, hi, selected_on_support independent, ite_true]

theorem contraction_on_support {n r : Nat} (q : Fin n) (offset : Bits n)
    (cols : Fin r → Bits n) (terms : List (HadamardContraction.Term (Fin r)))
    (d : Bits r) (p : Fin r) (u : HCFree p)
    (independent : Independent cols) (member : linear cols d = basisBit q) :
    hadNumerator q offset cols (HadamardContraction.polynomial terms)
      (HadamardContraction.reducedEmbedding p q d terms (point offset cols) u) =
    2 * sign (HadamardContraction.contractedPhase p d terms
      (fun c => point offset cols c q) u) := by
  let x := HadamardContraction.reducedEmbedding p q d terms (point offset cols) u
  have hx : x = put q (HadamardContraction.selector p d terms u)
    (point offset cols (HadamardContraction.joinPivot p d u false)) := by
    simp only [x, HadamardContraction.reducedEmbedding, physical_put_agrees,
      HadamardContraction.join_false]
  have hq : x q = HadamardContraction.selector p d terms u := by rw [hx, put_at]
  change hadNumerator q offset cols (HadamardContraction.polynomial terms) x = _
  rw [had_on_fiber q offset cols _ d p u x independent member (by rw [hx, clear_put])]
  rw [HadamardContraction.contraction_amplitudes p d terms (fun c => point offset cols c q)]
  simp only [hq]
  rfl

theorem contraction_off_support {n r : Nat} (q : Fin n) (offset : Bits n)
    (cols : Fin r → Bits n) (terms : List (HadamardContraction.Term (Fin r)))
    (d : Bits r) (p : Fin r) (x : Bits n)
    (independent : Independent cols) (member : linear cols d = basisBit q) (pivot : d p = true)
    (off : ¬ ∃ u : HCFree p,
      HadamardContraction.reducedEmbedding p q d terms (point offset cols) u = x) :
    hadNumerator q offset cols (HadamardContraction.polynomial terms) x = 0 := by
  classical
  by_cases any : ∃ z, clear q (point offset cols z) = clear q x
  · obtain ⟨z, hz⟩ := any
    let u := (HadamardContraction.splitPivot p d z).1
    have hj := HadamardContraction.join_after_split p d z pivot
    change HadamardContraction.joinPivot p d u (z p) = z at hj
    have hclear : clear q (point offset cols (HadamardContraction.joinPivot p d u false)) =
        clear q x := by
      cases hp : z p
      · rw [hp] at hj
        rwa [hj]
      · rw [hp] at hj
        rw [← hz, ← hj, paired_chart q offset cols d p u member, clear_put]
    rw [had_on_fiber q offset cols _ d p u x independent member hclear]
    rw [HadamardContraction.contraction_amplitudes p d terms (fun c => point offset cols c q)]
    have hnot : x q ≠ HadamardContraction.selector p d terms u := by
      intro equal
      apply off
      refine ⟨u, ?_⟩
      unfold HadamardContraction.reducedEmbedding
      rw [physical_put_agrees, ← HadamardContraction.join_false, ← equal,
        put_congr_clear q (x q) hclear, put_recovers]
    simp [hnot]
  · have offOld (b : Bool) : ¬ ∃ z, point offset cols z = put q b x := by
      intro ⟨z, hz⟩
      exact any ⟨z, (congrArg (clear q) hz).trans (clear_put q b x)⟩
    unfold hadNumerator
    rw [selected_outside_support _ _ _ _ (offOld false),
      selected_outside_support _ _ _ _ (offOld true)]
    simp

#print axioms paired_point
#print axioms physical_put_agrees
#print axioms paired_chart
#print axioms had_on_fiber
#print axioms contraction_on_support
#print axioms contraction_off_support
end SharkByte.ContractionPointwise
