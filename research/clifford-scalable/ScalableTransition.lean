import TerminalWitness
import ContractionPointwise

/-! Executable typed symbolic transitions over affine support and a quadratic
monomial phase. No loop iterates over physical basis states or all coordinates. -/
namespace SharkByte.ScalableTransition

open SharkByte.AffineFoundations

structure Model (n r : Nat) where
  offset : Bits n
  columns : Fin r → Bits n
  terms : List (HadamardContraction.Term (Fin r))

def Valid {n r : Nat} (s : Model n r) : Prop := Independent s.columns

noncomputable def numerator {n r : Nat} (s : Model n r) (x : Bits n) : Int :=
  selected s.offset s.columns (HadamardContraction.polynomial s.terms) x

def init {n : Nat} (x : Bits n) : Model n 0 := ⟨x, Fin.elim0, []⟩

theorem init_valid {n : Nat} (x : Bits n) : Valid (init x) := empty_independent _

def rename {α β : Type} (f : α → β) : HadamardContraction.Term α → HadamardContraction.Term β
  | .constant => .constant
  | .linear i => .linear (f i)
  | .quadratic i j => .quadratic (f i) (f j)

theorem eval_rename {α β : Type} (f : α → β) (terms : List (HadamardContraction.Term α)) (x : β → Bool) :
    HadamardContraction.polynomial (terms.map (rename f)) x = HadamardContraction.polynomial terms (fun i => x (f i)) := by
  induction terms with
  | nil => rfl
  | cons t ts ih => cases t <;> simp [HadamardContraction.polynomial, HadamardContraction.Term.eval, rename, ih]

theorem parity_rename {α β : Type} (f : α → β) (xs : List α) (x : β → Bool) :
    HadamardContraction.linear (xs.map f) x = HadamardContraction.linear xs (fun i => x (f i)) := by
  induction xs <;> simp [HadamardContraction.linear, *]

theorem linear_bit {n r : Nat} (cols : Fin r → Bits n) (z : Bits r) (q : Fin n) :
    linear cols z q = HadamardContraction.linear ((List.finRange r).filter (fun i => cols i q)) z := by
  induction r with
  | zero => rfl
  | succ r ih =>
    simp only [linear, add_apply, List.finRange_succ_last, List.filter_append, List.filter_map,
      HadamardContraction.linear_append, parity_rename, ih]
    cases a : cols (Fin.last r) q <;> cases b : z (Fin.last r) <;>
      simp [a, b, scale, HadamardContraction.linear, Function.comp_def]

def wireForm {n r : Nat} (s : Model n r) (q : Fin n) : HadamardContraction.AffineForm (Fin r) :=
  ⟨s.offset q, (List.finRange r).filter (fun i => s.columns i q)⟩

theorem wireForm_sound {n r : Nat} (s : Model n r) (q : Fin n) (z : Bits r) :
    (wireForm s q).eval z = point s.offset s.columns z q := by
  simp only [wireForm, HadamardContraction.AffineForm.eval, point, add_apply, linear_bit]

def applyX {n r : Nat} (s : Model n r) (q : Fin n) : Model n r :=
  {s with offset := add (basisBit q) s.offset}

def applyZ {n r : Nat} (s : Model n r) (q : Fin n) : Model n r :=
  let w := wireForm s q
  {s with terms := s.terms ++ (if w.constant then [.constant] else []) ++ w.variables.map .linear}

def applyCX {n r : Nat} (s : Model n r) (c t : Fin n) : Model n r :=
  {s with offset := cx c t s.offset, columns := fun i => cx c t (s.columns i)}

def applyGrow {n r : Nat} (s : Model n r) (q : Fin n) : Model n (r+1) :=
  let w := wireForm s q
  ⟨clear q s.offset, growCols q s.columns,
    s.terms.map (rename Fin.castSucc) ++ HadamardContraction.affineProduct
      ⟨w.constant, w.variables.map Fin.castSucc⟩ ⟨false, [Fin.last r]⟩⟩

theorem applyZ_phase {n r : Nat} (s : Model n r) (q : Fin n) (z : Bits r) :
    HadamardContraction.polynomial (applyZ s q).terms z =
      (HadamardContraction.polynomial s.terms z ^^ point s.offset s.columns z q) := by
  rw [← wireForm_sound s q z]
  simp only [applyZ, HadamardContraction.polynomial_append, HadamardContraction.polynomial_linear_vars, HadamardContraction.AffineForm.eval]
  have cterm (b : Bool) : HadamardContraction.polynomial (if b then [.constant] else []) z = b := by
    cases b <;> rfl
  rw [cterm, Bool.xor_assoc]

theorem applyGrow_phase {n r : Nat} (s : Model n r) (q : Fin n) :
    HadamardContraction.polynomial (applyGrow s q).terms = growPhase q s.offset s.columns (HadamardContraction.polynomial s.terms) := by
  funext z
  simp only [applyGrow, HadamardContraction.polynomial_append, eval_rename, HadamardContraction.affine_product_expansion,
    growPhase, HadamardContraction.AffineForm.eval, parity_rename, HadamardContraction.linear, Bool.xor_false, Bool.false_xor]
  change (_ ^^ ((wireForm s q).eval (fun i : Fin r => z i.castSucc) && z (Fin.last r))) = _
  rw [wireForm_sound]

theorem applyX_sound {n r : Nat} (s : Model n r) (q : Fin n) (hi : Valid s) :
    Valid (applyX s q) ∧ ∀ x, numerator (applyX s q) x = numerator s (add (basisBit q) x) :=
  ⟨hi, x_transition hi s.offset (HadamardContraction.polynomial s.terms) q⟩

theorem applyZ_sound {n r : Nat} (s : Model n r) (q : Fin n) (hi : Valid s) :
    Valid (applyZ s q) ∧ ∀ x, numerator (applyZ s q) x = numerator s x * sign (x q) := by
  refine ⟨hi, fun x => ?_⟩
  have hp := funext (applyZ_phase s q)
  change selected s.offset s.columns (HadamardContraction.polynomial (applyZ s q).terms) x = _
  rw [hp]
  exact z_transition hi s.offset (HadamardContraction.polynomial s.terms) q x

theorem applyCX_sound {n r : Nat} (s : Model n r) (c q : Fin n) (hc : c ≠ q) (hi : Valid s) :
    Valid (applyCX s c q) ∧ ∀ x, numerator (applyCX s c q) x = numerator s (cx c q x) :=
  ⟨cx_independent hc hi, cx_transition hc hi s.offset (HadamardContraction.polynomial s.terms)⟩

theorem applyGrow_sound {n r : Nat} (s : Model n r) (q : Fin n) (hi : Valid s)
    (outside : ¬ ∃ z, linear s.columns z = basisBit q) :
    Valid (applyGrow s q) ∧ ∀ x,
      numerator (applyGrow s q) x = hadNumerator q s.offset s.columns (HadamardContraction.polynomial s.terms) x := by
  refine ⟨grow_independent q hi outside, fun x => ?_⟩
  change selected (clear q s.offset) (growCols q s.columns) (HadamardContraction.polynomial (applyGrow s q).terms) x = _
  rw [applyGrow_phase]
  exact grow_transition q hi outside s.offset _ x

def drop {r : Nat} (p : Fin (r+1)) (i : {j : Fin (r+1) // j ≠ p}) : Fin r :=
  if h : i.val.val < p.val then ⟨i.val.val, by omega⟩ else
    ⟨i.val.val - 1, by
      have ne : i.val.val ≠ p.val := fun hh => i.property (Fin.ext hh)
      omega⟩

def lift {r : Nat} (p : Fin (r+1)) (i : Fin r) : {j : Fin (r+1) // j ≠ p} :=
  if h : i.val < p.val then ⟨⟨i.val, by omega⟩, fun hh => by have he := congrArg Fin.val hh; simp at he; omega⟩
  else ⟨⟨i.val+1, by omega⟩, fun hh => by have e := congrArg Fin.val hh; simp at e; omega⟩

theorem drop_lift {r : Nat} (p : Fin (r+1)) (i : Fin r) : drop p (lift p i) = i := by
  apply Fin.ext
  by_cases h : i.val < p.val
  · simp [drop, lift, h]
  · have hh : ¬ i.val + 1 < p.val := by omega
    simp [drop, lift, h, hh]

theorem lift_drop {r : Nat} (p : Fin (r+1)) (i : {j : Fin (r+1) // j ≠ p}) :
    lift p (drop p i) = i := by
  apply Subtype.ext
  apply Fin.ext
  by_cases h : i.val.val < p.val
  · simp [drop, lift, h]
  · have ne : i.val.val ≠ p.val := fun hh => i.property (Fin.ext hh)
    have hh : ¬ i.val.val - 1 < p.val := by omega
    have hp : i.val.val - 1 + 1 = i.val.val := by omega
    simp [drop, lift, h, hh, hp]

def freeView {r : Nat} (p : Fin (r+1)) (z : Bits r) : HadamardContraction.Free p := fun i => z (drop p i)

theorem freeView_surjective {r : Nat} (p : Fin (r+1)) : Function.Surjective (freeView p) := by
  intro v
  refine ⟨fun i => v (lift p i), ?_⟩
  funext i
  simp [freeView, lift_drop]

def contractionInput {n r : Nat} (s : Model n (r+1)) (q : Fin n) (p : Fin (r+1)) :
    HadamardContraction.AffineForm {i : Fin (r+1) // i ≠ p} :=
  ⟨(wireForm s q).constant, HadamardContraction.restrictVariables p (wireForm s q).variables⟩

theorem contractionInput_sound {n r : Nat} (s : Model n (r+1)) (q : Fin n) (p : Fin (r+1))
    (z : HadamardContraction.Free p) :
    (contractionInput s q p).eval z = point s.offset s.columns (HadamardContraction.extend p z false) q := by
  change (_ ^^ HadamardContraction.linear (HadamardContraction.restrictVariables p (wireForm s q).variables) z) = _
  rw [HadamardContraction.restrict_linear]
  exact wireForm_sound s q (HadamardContraction.extend p z false)

def contractedMap {n r : Nat} (s : Model n (r+1)) (q : Fin n)
    (direction : Bits (r+1)) (p : Fin (r+1)) (z : Bits r) : Bits n :=
  HadamardContraction.reducedEmbedding p q direction s.terms (point s.offset s.columns) (freeView p z)

def applyContract {n r : Nat} (s : Model n (r+1)) (q : Fin n)
    (direction : Bits (r+1)) (p : Fin (r+1)) : Model n r :=
  let f := contractedMap s q direction p
  let a := f (zero r)
  ⟨a, fun i => add (f (basisBit i)) a,
    (HadamardContraction.contractedTerms p direction s.terms (contractionInput s q p)).map (rename (drop p))⟩

theorem applyContract_phase {n r : Nat} (s : Model n (r+1)) (q : Fin n)
    (direction : Bits (r+1)) (p : Fin (r+1)) (z : Bits r) :
    HadamardContraction.polynomial (applyContract s q direction p).terms z =
      HadamardContraction.contractedPhase p direction s.terms (fun v => point s.offset s.columns v q) (freeView p z) := by
  simp only [applyContract, eval_rename]
  exact HadamardContraction.contracted_phase_quadratic _ _ _ _ _ _ (contractionInput_sound s q p _)


theorem linear_basis_identity {r : Nat} (z : Bits r) :
    linear (fun i => basisBit i) z = z := by
  funext j
  rw [linear_bit]
  have hfilter :
      (List.finRange r).filter (fun i => basisBit i j) = [j] := by
    have hp : (fun i : Fin r => basisBit i j) = (fun i => decide (i = j)) := by
      funext i
      simp [basisBit, eq_comm]
    rw [hp, List.filter_eq, (List.nodup_finRange r).count_of_mem (List.mem_finRange j)]
    rfl
  rw [hfilter]
  simp [HadamardContraction.linear]

theorem point_affine {n r : Nat} (offset : Bits n) (cols : Fin r → Bits n) :
    HadamardContraction.AffineLaw (point offset cols) := by
  intro a b
  change point offset cols (add a b) =
    add (point offset cols a) (add (point offset cols b) (point offset cols (zero r)))
  simp only [point, linear_xor, linear_zero, add_zero]
  have h (y : Bits n) : add (add offset y) offset = y := by
    rw [add_comm (add offset y) offset, ← add_assoc, add_self, zero_add]
  rw [h, add_assoc]

theorem affine_columns {n r : Nat} (f : Bits r → Bits n) (law : HadamardContraction.AffineLaw f)
    (z : Bits r) : point (f (zero r)) (fun i => add (f (basisBit i)) (f (zero r))) z = f z := by
  let o := f (zero r)
  let g := fun x => add (f x) o
  have hz : g (zero r) = zero n := add_self _
  have ha (a b : Bits r) : g (add a b) = add (g a) (g b) := by
    have h := law a b
    change f (add a b) = add (f a) (add (f b) o) at h
    change add (f (add a b)) o = add (add (f a) o) (add (f b) o)
    rw [h, add_assoc, add_assoc (f b) o o, add_self, add_zero]
    rw [add_interchange, add_self, add_zero]
  have he := linear_map g hz ha (fun i => basisBit i) z
  rw [linear_basis_identity] at he
  change add o (linear (fun i => g (basisBit i)) z) = f z
  rw [← he]
  change add o (add (f z) o) = f z
  rw [add_comm (f z) o, ← add_assoc, add_self, zero_add]

theorem contractedMap_affine {n r : Nat} (s : Model n (r+1)) (q : Fin n)
    (d : Bits (r+1)) (p : Fin (r+1)) : HadamardContraction.AffineLaw (contractedMap s q d p) := by
  intro a b
  exact HadamardContraction.reduced_embedding_affine p q d s.terms (point s.offset s.columns)
    (point_affine s.offset s.columns) (freeView p a) (freeView p b)

theorem applyContract_point {n r : Nat} (s : Model n (r+1)) (q : Fin n)
    (d : Bits (r+1)) (p : Fin (r+1)) (z : Bits r) :
    point (applyContract s q d p).offset (applyContract s q d p).columns z = contractedMap s q d p z :=
  affine_columns _ (contractedMap_affine s q d p) z

theorem applyContract_independent {n r : Nat} (s : Model n (r+1)) (q : Fin n)
    (d : Bits (r+1)) (p : Fin (r+1)) (hi : Valid s)
    (member : linear s.columns d = basisBit q) (hp : d p = true) : Valid (applyContract s q d p) := by
  have phys : HadamardContraction.vadd (point s.offset s.columns d)
    (point s.offset s.columns HadamardContraction.vzero) = HadamardContraction.wireUnit q := by
    change add (point s.offset s.columns d) (point s.offset s.columns (zero (r+1))) = basisBit q
    simp only [point, member, linear_zero, add_zero]
    rw [add_comm s.offset, add_assoc, add_self, add_zero]
  have inj := HadamardContraction.surviving_coordinates_injective p q d s.terms
    (point s.offset s.columns) hp (fun eq => point_unique hi s.offset eq)
    (fun x => HadamardContraction.affine_implies_wire_flip _ (point_affine s.offset s.columns) q d phys x)
  intro z hz
  have same : contractedMap s q d p z = contractedMap s q d p (zero r) := by
    rw [← applyContract_point, ← applyContract_point]
    rw [point, point, hz, linear_zero]
  have eqv := inj _ _ same
  funext i
  have e := congrFun eqv (lift p i)
  simpa only [freeView, drop_lift] using e

theorem applyContract_sound {n r : Nat} (s : Model n (r+1)) (q : Fin n)
    (d : Bits (r+1)) (p : Fin (r+1)) (hi : Valid s)
    (member : linear s.columns d = basisBit q) (hp : d p = true) :
    Valid (applyContract s q d p) ∧ ∀ x,
      hadNumerator q s.offset s.columns (HadamardContraction.polynomial s.terms) x =
        2 * numerator (applyContract s q d p) x := by
  let a := applyContract s q d p
  have hva := applyContract_independent s q d p hi member hp
  refine ⟨hva, fun x => ?_⟩
  classical
  by_cases belongs : ∃ z, point a.offset a.columns z = x
  · obtain ⟨z, hz⟩ := belongs
    rw [← hz]
    unfold numerator
    rw [selected_on_support hva, applyContract_phase, applyContract_point]
    exact ContractionPointwise.contraction_on_support q s.offset s.columns s.terms d p (freeView p z) hi member
  · have off : ¬ ∃ u : HadamardContraction.Free p,
        HadamardContraction.reducedEmbedding p q d s.terms (point s.offset s.columns) u = x := by
      rintro ⟨u, hu⟩
      obtain ⟨z, hz⟩ := freeView_surjective p u
      apply belongs
      refine ⟨z, ?_⟩
      rw [applyContract_point]
      exact (congrArg (HadamardContraction.reducedEmbedding p q d s.terms (point s.offset s.columns)) hz).trans hu
    rw [ContractionPointwise.contraction_off_support q s.offset s.columns s.terms d p x hi member hp off]
    unfold numerator
    rw [selected_outside_support _ _ _ _ belongs, Int.mul_zero]

inductive Gate (n : Nat)
  | x (q : Fin n)
  | z (q : Fin n)
  | cx (control target : Fin n)
  | h (q : Fin n)
  deriving DecidableEq

inductive Witness (n : Nat) : Nat → Type
  | plain {r : Nat} : Witness n r
  | grow {r : Nat} (dual : Bits n) : Witness n r
  | contract {r : Nat} (direction : Bits (r+1)) (pivot : Fin (r+1)) : Witness n (r+1)

def checkOutside {n r : Nat} (s : Model n r) (q : Fin n) (dual : Bits n) : Bool :=
  TerminalWitness.dot dual (basisBit q) &&
    TerminalWitness.every r (fun i => !TerminalWitness.dot dual (s.columns i))

theorem checkOutside_sound {n r : Nat} (s : Model n r) (q : Fin n) (dual : Bits n)
    (h : checkOutside s q dual = true) : ¬ ∃ z, linear s.columns z = basisBit q := by
  have ⟨ht, hcols⟩ := Bool.and_eq_true_iff.mp h
  exact TerminalWitness.separator_excludes_span dual s.columns (basisBit q)
    (fun i => by simpa using TerminalWitness.every_true.mp hcols i) ht

def checkContraction {n r : Nat} (s : Model n (r+1)) (q : Fin n)
    (d : Bits (r+1)) (p : Fin (r+1)) : Bool :=
  TerminalWitness.same (linear s.columns d) (basisBit q) && d p &&
    TerminalWitness.every (r+1) (fun i => if i.val < p.val then !d i else true)

theorem checkContraction_sound {n r : Nat} (s : Model n (r+1)) (q : Fin n)
    (d : Bits (r+1)) (p : Fin (r+1)) (h : checkContraction s q d p = true) :
    linear s.columns d = basisBit q ∧ d p = true ∧ ∀ i, i.val < p.val → d i = false := by
  have ⟨left, he⟩ := Bool.and_eq_true_iff.mp h
  have ⟨hs, hp⟩ := Bool.and_eq_true_iff.mp left
  refine ⟨TerminalWitness.same_true.mp hs, hp, fun i hi => ?_⟩
  simpa [hi] using TerminalWitness.every_true.mp he i

def checkStep {n : Nat} : {r : Nat} → Model n r → Gate n → Witness n r → Option (Σ k, Model n k)
  | r, s, .x q, .plain => some ⟨r, applyX s q⟩
  | r, s, .z q, .plain => some ⟨r, applyZ s q⟩
  | r, s, .cx c q, .plain => if c ≠ q then some ⟨r, applyCX s c q⟩ else none
  | r, s, .h q, .grow dual => if checkOutside s q dual then some ⟨r+1, applyGrow s q⟩ else none
  | r+1, s, .h q, .contract d p =>
    if checkContraction s q d p then some ⟨r, applyContract s q d p⟩ else none
  | _, _, _, _ => none

/-- Pointwise signed numerator update and its denominator rank relation. H
contracts by absorbing a factor of two, or grows with the raw numerator. -/
def Action {n r k : Nat} (gate : Gate n) (s : Model n r) (out : Model n k) : Prop :=
  match gate with
  | .x q => k = r ∧ ∀ x, numerator out x = numerator s (add (basisBit q) x)
  | .z q => k = r ∧ ∀ x, numerator out x = numerator s x * sign (x q)
  | .cx c q => c ≠ q ∧ k = r ∧ ∀ x, numerator out x = numerator s (cx c q x)
  | .h q => (k = r+1 ∧ ∀ x,
      numerator out x = hadNumerator q s.offset s.columns (HadamardContraction.polynomial s.terms) x) ∨
    (r = k+1 ∧ ∀ x,
      hadNumerator q s.offset s.columns (HadamardContraction.polynomial s.terms) x = 2 * numerator out x)

theorem checkStep_sound {n r : Nat} (s : Model n r) (g : Gate n) (w : Witness n r)
    (out : Σ k, Model n k) (hi : Valid s) (h : checkStep s g w = some out) :
    Valid out.2 ∧ Action g s out.2 := by
  cases w with
  | plain =>
    cases g with
    | x q =>
      simp only [checkStep, Option.some.injEq] at h
      subst out
      exact ⟨(applyX_sound s q hi).1, rfl, (applyX_sound s q hi).2⟩
    | z q =>
      simp only [checkStep, Option.some.injEq] at h
      subst out
      exact ⟨(applyZ_sound s q hi).1, rfl, (applyZ_sound s q hi).2⟩
    | cx c q =>
      by_cases ne : c ≠ q
      · simp [checkStep, ne] at h
        subst out
        exact ⟨(applyCX_sound s c q ne hi).1, ne, rfl, (applyCX_sound s c q ne hi).2⟩
      · simp [checkStep, ne] at h
    | h q => simp [checkStep] at h
  | grow dual =>
    cases g with
    | x | z | cx => simp [checkStep] at h
    | h q =>
      by_cases ok : checkOutside s q dual = true
      · simp [checkStep, ok] at h
        subst out
        have hs := applyGrow_sound s q hi (checkOutside_sound s q dual ok)
        exact ⟨hs.1, Or.inl ⟨rfl, hs.2⟩⟩
      · simp [checkStep, ok] at h
  | contract d p =>
    cases g with
    | x | z | cx => simp [checkStep] at h
    | h q =>
      by_cases ok : checkContraction s q d p = true
      · simp [checkStep, ok] at h
        subst out
        have ⟨hm, hp, _⟩ := checkContraction_sound s q d p ok
        have hs := applyContract_sound s q d p hi hm hp
        exact ⟨hs.1, Or.inr ⟨rfl, hs.2⟩⟩
      · simp [checkStep, ok] at h


#print axioms init_valid
#print axioms eval_rename
#print axioms parity_rename
#print axioms linear_bit
#print axioms wireForm_sound
#print axioms applyZ_phase
#print axioms applyGrow_phase
#print axioms applyX_sound
#print axioms applyZ_sound
#print axioms applyCX_sound
#print axioms applyGrow_sound
#print axioms drop_lift
#print axioms lift_drop
#print axioms freeView_surjective
#print axioms contractionInput_sound
#print axioms applyContract_phase
#print axioms linear_basis_identity
#print axioms point_affine
#print axioms affine_columns
#print axioms contractedMap_affine
#print axioms applyContract_point
#print axioms applyContract_independent
#print axioms applyContract_sound
#print axioms checkOutside_sound
#print axioms checkContraction_sound
#print axioms checkStep_sound

end SharkByte.ScalableTransition
