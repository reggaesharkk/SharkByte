import Lean

/-!
Rank-decreasing Hadamard model for a real Boolean-quadratic affine state.
All vector operations below are coordinatewise over F₂. The embedding is a
pure function; no executable bitset load, solver, or formatter is imported.
-/
namespace SharkByte.HadamardContraction

abbrev Vector (ι : Type) := ι → Bool

def vadd (a b : Vector ι) : Vector ι := fun i => a i ^^ b i
def vscale (b : Bool) (r : Vector ι) : Vector ι := fun i => b && r i
def vzero : Vector ι := fun _ => false

theorem xor_regroup (a b c d : Bool) :
    ((a ^^ b) ^^ (c ^^ d)) = ((a ^^ c) ^^ (b ^^ d)) := by
  cases a <;> cases b <;> cases c <;> cases d <;> decide

theorem vadd_cancel_right (a b : Vector ι) : vadd (vadd a b) b = a := by
  funext i
  simp only [vadd]
  cases a i <;> cases b i <;> decide

theorem xor_square_delta (a b u v : Bool) :
    (((a ^^ u) && (b ^^ v)) ^^ (a && b)) =
      ((u && v) ^^ ((a && v) ^^ (u && b))) := by
  cases a <;> cases b <;> cases u <;> cases v <;> decide

inductive Term (ι : Type) where
  | constant
  | linear (i : ι)
  | quadratic (i j : ι)

def Term.eval (t : Term ι) (x : Vector ι) : Bool :=
  match t with
  | .constant => true
  | .linear i => x i
  | .quadratic i j => x i && x j

def polynomial (terms : List (Term ι)) (x : Vector ι) : Bool :=
  match terms with
  | [] => false
  | t :: ts => t.eval x ^^ polynomial ts x

def linear (variables : List ι) (x : Vector ι) : Bool :=
  match variables with
  | [] => false
  | i :: is => x i ^^ linear is x

theorem linear_append (a b : List ι) (x : Vector ι) :
    linear (a ++ b) x = (linear a x ^^ linear b x) := by
  induction a <;> simp [linear, *]

def Term.deltaConstant (t : Term ι) (r : Vector ι) : Bool :=
  match t with
  | .constant => false
  | .linear i => r i
  | .quadratic i j => r i && r j

def Term.deltaVariables (t : Term ι) (r : Vector ι) : List ι :=
  match t with
  | .constant | .linear _ => []
  | .quadratic i j => (if r j then [i] else []) ++ (if r i then [j] else [])

theorem term_delta (t : Term ι) (x r : Vector ι) :
    (t.eval (vadd x r) ^^ t.eval x) =
      (t.deltaConstant r ^^ linear (t.deltaVariables r) x) := by
  cases t with
  | constant => rfl
  | linear i =>
    simp only [Term.eval, Term.deltaConstant, Term.deltaVariables, linear, vadd]
    cases x i <;> cases r i <;> decide
  | quadratic i j =>
    simp only [Term.eval, Term.deltaConstant, Term.deltaVariables, vadd]
    rw [xor_square_delta]
    cases r i <;> cases r j <;> simp [linear]

def deltaConstant (terms : List (Term ι)) (r : Vector ι) : Bool :=
  match terms with
  | [] => false
  | t :: ts => t.deltaConstant r ^^ deltaConstant ts r

def deltaVariables (terms : List (Term ι)) (r : Vector ι) : List ι :=
  terms.flatMap (fun t => t.deltaVariables r)

/-- Actual expansion of q(x+r)+q(x), with independently computed coefficients. -/
theorem quadratic_derivative (terms : List (Term ι)) (x r : Vector ι) :
    (polynomial terms (vadd x r) ^^ polynomial terms x) =
      (deltaConstant terms r ^^ linear (deltaVariables terms r) x) := by
  induction terms with
  | nil => rfl
  | cons t ts ih =>
    simp only [polynomial]
    rw [xor_regroup, term_delta, ih]
    rw [xor_regroup]
    simp only [deltaConstant, deltaVariables, List.flatMap_cons, linear_append]

/-- The affine constant equals q(r)+q(0), so an input global phase cancels. -/
theorem derivative_constant_at_zero (terms : List (Term ι)) (r : Vector ι) :
    deltaConstant terms r = (polynomial terms r ^^ polynomial terms vzero) := by
  have a : vadd vzero r = r := by funext i; simp [vadd, vzero]
  have b : ∀ leaves : List ι, linear leaves vzero = false := by
    intro leaves
    induction leaves <;> simp [linear, vzero, *]
  simpa [a, b] using (quadratic_derivative terms vzero r).symm

abbrev Free (p : ι) := {i : ι // i ≠ p} → Bool

def restrict (p : ι) (x : Vector ι) : Free p := fun i => x i.val
def extend [DecidableEq ι] (p : ι) (s : Free p) (z : Bool) : Vector ι :=
  fun i => if h : i = p then z else s ⟨i, h⟩

theorem extend_at_pivot [DecidableEq ι] (p : ι) (s : Free p) (z : Bool) :
    extend p s z p = z := by simp [extend]

theorem restrict_extend [DecidableEq ι] (p : ι) (s : Free p) (z : Bool) :
    restrict p (extend p s z) = s := by
  funext i
  simp [restrict, extend, i.property]

theorem extend_restrict [DecidableEq ι] (p : ι) (x : Vector ι) :
    extend p (restrict p x) (x p) = x := by
  funext i
  by_cases h : i = p
  · subst i
    simp [extend]
  · simp [extend, restrict, h]

def splitPivot (p : ι) (r x : Vector ι) : Free p × Bool :=
  (restrict p (vadd x (vscale (x p) r)), x p)

def joinPivot [DecidableEq ι] (p : ι) (r : Vector ι) (s : Free p) (z : Bool) : Vector ι :=
  vadd (extend p s false) (vscale z r)

theorem join_at_pivot [DecidableEq ι] (p : ι) (r : Vector ι) (rp : r p = true)
    (s : Free p) (z : Bool) : joinPivot p r s z p = z := by
  simp [joinPivot, vadd, vscale, extend_at_pivot, rp]

theorem join_after_split [DecidableEq ι] (p : ι) (r x : Vector ι) (rp : r p = true) :
    joinPivot p r (splitPivot p r x).1 (splitPivot p r x).2 = x := by
  have cleared : (vadd x (vscale (x p) r)) p = false := by
    simp only [vadd, vscale, rp]
    cases x p <;> decide
  change vadd (extend p (restrict p (vadd x (vscale (x p) r))) false) (vscale (x p) r) = x
  rw [← cleared, extend_restrict, vadd_cancel_right]

theorem split_after_join [DecidableEq ι] (p : ι) (r : Vector ι) (rp : r p = true)
    (s : Free p) (z : Bool) : splitPivot p r (joinPivot p r s z) = (s, z) := by
  simp only [splitPivot, join_at_pivot p r rp]
  change (restrict p (vadd (vadd (extend p s false) (vscale z r)) (vscale z r)), z) = (s, z)
  rw [vadd_cancel_right, restrict_extend]

theorem join_false [DecidableEq ι] (p : ι) (r : Vector ι) (s : Free p) :
    joinPivot p r s false = extend p s false := by
  funext i
  simp [joinPivot, vadd, vscale]

theorem join_true [DecidableEq ι] (p : ι) (r : Vector ι) (s : Free p) :
    joinPivot p r s true = vadd (extend p s false) r := by
  funext i
  simp [joinPivot, vadd, vscale]

def sign (phase : Bool) : Int := if phase then -1 else 1

/-- Two signed contributions to the unnormalized H output on wire bit y. -/
def hRow (phaseLow phasePartner inputBit y : Bool) : Int :=
  sign (phaseLow ^^ (inputBit && y)) + sign (phasePartner ^^ ((!inputBit) && y))

theorem hadamard_cancellation (q0 q1 a y : Bool) :
    hRow q0 q1 a y = if y = (q0 ^^ q1) then 2 * sign (q0 ^^ (a && y)) else 0 := by
  cases q0 <;> cases q1 <;> cases a <;> cases y <;> decide

theorem hRow_nonzero (q0 q1 a y : Bool) :
    hRow q0 q1 a y ≠ 0 ↔ y = (q0 ^^ q1) := by
  cases q0 <;> cases q1 <;> cases a <;> cases y <;> decide

theorem hRow_one_survivor (q0 q1 a : Bool) :
    ∃ y, hRow q0 q1 a y ≠ 0 ∧ ∀ t, hRow q0 q1 a t ≠ 0 → t = y :=
  ⟨q0 ^^ q1, (hRow_nonzero q0 q1 a _).2 rfl, fun t h => (hRow_nonzero q0 q1 a t).1 h⟩

def selector [DecidableEq ι] (p : ι) (r : Vector ι) (q : List (Term ι)) (s : Free p) : Bool :=
  deltaConstant q r ^^ linear (deltaVariables q r) (extend p s false)

def contractedPhase [DecidableEq ι] (p : ι) (r : Vector ι) (q : List (Term ι))
    (inputBitAt : Vector ι → Bool) (s : Free p) : Bool :=
  polynomial q (extend p s false) ^^ (inputBitAt (extend p s false) && selector p r q s)

/-- The selected coordinate and updated phase follow from the actual two H contributions. -/
theorem contraction_amplitudes [DecidableEq ι] (p : ι) (r : Vector ι) (q : List (Term ι))
    (inputBitAt : Vector ι → Bool) (s : Free p) (y : Bool) :
    hRow (polynomial q (joinPivot p r s false)) (polynomial q (joinPivot p r s true))
      (inputBitAt (joinPivot p r s false)) y =
    if y = selector p r q s then 2 * sign (contractedPhase p r q inputBitAt s) else 0 := by
  rw [join_false, join_true, hadamard_cancellation, Bool.xor_comm,
    quadratic_derivative]
  change (if y = selector p r q s then _ else _) = _
  by_cases h : y = selector p r q s
  · simp [h, contractedPhase]
  · simp [h]

/-- Dividing the model's doubled unnormalized value by one power of two leaves the sign. -/
theorem survivor_sign_after_two_factor (q0 q1 a : Bool) :
    hRow q0 q1 a (q0 ^^ q1) = 2 * sign (q0 ^^ (a && (q0 ^^ q1))) := by
  simp [hadamard_cancellation]

def putBit [DecidableEq κ] (wire : κ) (basis : Vector κ) (y : Bool) : Vector κ :=
  fun i => if i = wire then y else basis i

def flipBit [DecidableEq κ] (wire : κ) (basis : Vector κ) : Vector κ :=
  putBit wire basis (!(basis wire))

def wireUnit [DecidableEq κ] (wire : κ) : Vector κ := fun i => decide (i = wire)

def AffineLaw (embed : Vector ι → Vector κ) : Prop :=
  ∀ x r, embed (vadd x r) = vadd (embed x) (vadd (embed r) (embed vzero))

/-- Span membership in the model gives the same two basis endpoints as a wire flip. -/
theorem affine_implies_wire_flip [DecidableEq κ] (embed : Vector ι → Vector κ)
    (law : AffineLaw embed) (wire : κ) (r : Vector ι)
    (relation : vadd (embed r) (embed vzero) = wireUnit wire) (x : Vector ι) :
    embed (vadd x r) = flipBit wire (embed x) := by
  rw [law x r, relation]
  funext i
  by_cases same : i = wire
  · subst i
    cases h : embed x wire <;> simp [vadd, wireUnit, flipBit, putBit, h]
  · simp [vadd, wireUnit, flipBit, putBit, same]

theorem putBit_same_other_bits [DecidableEq κ] (wire : κ) (a b : Vector κ) (t u : Bool)
    (same : putBit wire a t = putBit wire b u) :
    a = b ∨ flipBit wire a = b := by
  have off : ∀ i, i ≠ wire → a i = b i := by
    intro i ne
    simpa [putBit, ne] using congrFun same i
  by_cases h : a wire = b wire
  · left
    funext i
    by_cases eq : i = wire
    · subst i
      exact h
    · exact off i eq
  · right
    funext i
    by_cases eq : i = wire
    · subst i
      simp only [flipBit, putBit, ite_true]
      cases ha : a wire <;> cases hb : b wire <;> simp [ha, hb] at h ⊢
    · simpa [flipBit, putBit, eq] using off i eq

def reducedEmbedding [DecidableEq ι] [DecidableEq κ] (p : ι) (wire : κ)
    (r : Vector ι) (q : List (Term ι)) (embed : Vector ι → Vector κ) (s : Free p) : Vector κ :=
  putBit wire (embed (extend p s false)) (selector p r q s)

/-- Distinct free coordinates never collide after the selected output wire is written. -/
theorem surviving_coordinates_injective [DecidableEq ι] [DecidableEq κ] (p : ι) (wire : κ)
    (r : Vector ι) (q : List (Term ι)) (embed : Vector ι → Vector κ)
    (rp : r p = true) (independent : ∀ {a b}, embed a = embed b → a = b)
    (direction : ∀ x, embed (vadd x r) = flipBit wire (embed x)) :
    ∀ a b, reducedEmbedding p wire r q embed a = reducedEmbedding p wire r q embed b → a = b := by
  intro a b equal
  have e := putBit_same_other_bits wire (embed (extend p a false)) (embed (extend p b false))
    (selector p r q a) (selector p r q b) equal
  rcases e with identical | flipped
  · simpa [restrict_extend] using congrArg (restrict p) (independent identical)
  · have old := independent ((direction (extend p a false)).trans flipped)
    have h := congrFun old p
    simp [vadd, extend_at_pivot, rp] at h

/-- A basis point is supported iff it is the uniquely surviving output of one pair. -/
def selectedSupport [DecidableEq ι] [DecidableEq κ] (p : ι) (wire : κ) (r : Vector ι)
    (q : List (Term ι)) (embed : Vector ι → Vector κ) (o : Vector κ) : Prop :=
  ∃ s : Free p, ∃ y : Bool,
    putBit wire (embed (joinPivot p r s false)) y = o ∧
    hRow (polynomial q (joinPivot p r s false)) (polynomial q (joinPivot p r s true))
      ((embed (joinPivot p r s false)) wire) y ≠ 0

theorem support_exactly_reduced_image [DecidableEq ι] [DecidableEq κ] (p : ι) (wire : κ)
    (r : Vector ι) (q : List (Term ι)) (embed : Vector ι → Vector κ) (o : Vector κ) :
    selectedSupport p wire r q embed o ↔ ∃ s : Free p, reducedEmbedding p wire r q embed s = o := by
  constructor
  · rintro ⟨s, y, output, nonzero⟩
    rw [contraction_amplitudes p r q (fun x => embed x wire)] at nonzero
    by_cases h : y = selector p r q s
    · subst y
      exact ⟨s, by simpa [reducedEmbedding, join_false] using output⟩
    · simp [h] at nonzero
  · rintro ⟨s, output⟩
    refine ⟨s, selector p r q s, ?_, ?_⟩
    · simpa [reducedEmbedding, join_false] using output
    · rw [contraction_amplitudes p r q (fun x => embed x wire)]
      cases contractedPhase p r q (fun x => embed x wire) s <;> simp [sign]

theorem support_unique_free_coordinate [DecidableEq ι] [DecidableEq κ] (p : ι) (wire : κ)
    (r : Vector ι) (q : List (Term ι)) (embed : Vector ι → Vector κ) (o : Vector κ)
    (rp : r p = true) (independent : ∀ {a b}, embed a = embed b → a = b)
    (law : AffineLaw embed) (relation : vadd (embed r) (embed vzero) = wireUnit wire)
    (member : selectedSupport p wire r q embed o) :
    ∃ s : Free p, reducedEmbedding p wire r q embed s = o ∧
      ∀ v, reducedEmbedding p wire r q embed v = o → v = s := by
  obtain ⟨s, hs⟩ := (support_exactly_reduced_image p wire r q embed o).1 member
  exact ⟨s, hs, fun v hv => surviving_coordinates_injective p wire r q embed rp independent
    (affine_implies_wire_flip embed law wire r relation) v s (hv.trans hs.symm)⟩

theorem polynomial_append (a b : List (Term ι)) (x : Vector ι) :
    polynomial (a ++ b) x = (polynomial a x ^^ polynomial b x) := by
  induction a <;> simp [polynomial, *]

theorem polynomial_linear_vars (a : List ι) (x : Vector ι) :
    polynomial (a.map Term.linear) x = linear a x := by
  induction a <;> simp [polynomial, linear, Term.eval, *]

def Term.restrictZero [DecidableEq ι] (p : ι) (t : Term ι) : List (Term {i : ι // i ≠ p}) :=
  match t with
  | .constant => [.constant]
  | .linear i => if h : i = p then [] else [.linear ⟨i,h⟩]
  | .quadratic i j => if hi : i = p then [] else
      if hj : j = p then [] else [.quadratic ⟨i,hi⟩ ⟨j,hj⟩]

theorem term_restrict_zero [DecidableEq ι] (p : ι) (t : Term ι) (s : Free p) :
    polynomial (t.restrictZero p) s = t.eval (extend p s false) := by
  cases t with
  | constant => rfl
  | linear i =>
    by_cases h : i = p <;> simp [Term.restrictZero, polynomial, Term.eval, extend, h]
  | quadratic i j =>
    by_cases hi : i = p <;> by_cases hj : j = p <;>
      simp [Term.restrictZero, polynomial, Term.eval, extend, hi, hj]

theorem restrict_polynomial [DecidableEq ι] (p : ι) (q : List (Term ι)) (s : Free p) :
    polynomial (q.flatMap (Term.restrictZero p)) s = polynomial q (extend p s false) := by
  induction q <;> simp [polynomial, polynomial_append, term_restrict_zero, *]

def restrictVariables [DecidableEq ι] (p : ι) (variables : List ι) :
    List {i : ι // i ≠ p} :=
  variables.filterMap (fun i => if h : i = p then none else some ⟨i,h⟩)

theorem restrict_linear [DecidableEq ι] (p : ι) (variables : List ι) (s : Free p) :
    linear (restrictVariables p variables) s = linear variables (extend p s false) := by
  induction variables with
  | nil => rfl
  | cons i is ih =>
    by_cases h : i = p <;> simp [restrictVariables, linear, extend, h] at ih ⊢ <;> rw [ih]

structure AffineForm (ι : Type) where
  constant : Bool
  variables : List ι

def AffineForm.eval (f : AffineForm ι) (s : Vector ι) : Bool :=
  f.constant ^^ linear f.variables s

def freeSelector [DecidableEq ι] (p : ι) (r : Vector ι) (q : List (Term ι)) :
    AffineForm {i : ι // i ≠ p} :=
  ⟨deltaConstant q r, restrictVariables p (deltaVariables q r)⟩

theorem selector_free_affine [DecidableEq ι] (p : ι) (r : Vector ι)
    (q : List (Term ι)) (s : Free p) : (freeSelector p r q).eval s = selector p r q s := by
  simp [AffineForm.eval, freeSelector, selector, restrict_linear]

theorem and_xor_distrib_left (a b c : Bool) :
    (a && (b ^^ c)) = ((a && b) ^^ (a && c)) := by
  cases a <;> cases b <;> cases c <;> decide

theorem and_xor_distrib_right (a b c : Bool) :
    ((a ^^ b) && c) = ((a && c) ^^ (b && c)) := by
  cases a <;> cases b <;> cases c <;> decide

theorem quadratic_fixed_left (i : ι) (b : List ι) (s : Vector ι) :
    polynomial (b.map (Term.quadratic i)) s = (s i && linear b s) := by
  induction b with
  | nil => simp [polynomial, linear]
  | cons j js ih =>
    simp only [List.map_cons, polynomial, linear, Term.eval, ih, and_xor_distrib_left]

theorem quadratic_bilinear (a b : List ι) (s : Vector ι) :
    polynomial (a.flatMap (fun i => b.map (Term.quadratic i))) s =
      (linear a s && linear b s) := by
  induction a with
  | nil => simp [polynomial, linear]
  | cons i is ih =>
    simp only [List.flatMap_cons, polynomial_append, quadratic_fixed_left, ih, linear,
      and_xor_distrib_right]

def affineProduct (a b : AffineForm ι) : List (Term ι) :=
  (if a.constant && b.constant then [.constant] else []) ++
  (if a.constant then b.variables.map Term.linear else []) ++
  (if b.constant then a.variables.map Term.linear else []) ++
  a.variables.flatMap (fun i => b.variables.map (Term.quadratic i))

theorem affine_product_expansion (a b : AffineForm ι) (s : Vector ι) :
    polynomial (affineProduct a b) s = (a.eval s && b.eval s) := by
  cases a with
  | mk a as =>
    cases b with
    | mk b bs =>
      cases a <;> cases b <;> cases h₁ : linear as s <;> cases h₂ : linear bs s <;>
        simp [affineProduct, polynomial_append, polynomial, Term.eval,
          polynomial_linear_vars, quadratic_bilinear, AffineForm.eval, h₁, h₂]

def contractedTerms [DecidableEq ι] (p : ι) (r : Vector ι) (q : List (Term ι))
    (inputForm : AffineForm {i : ι // i ≠ p}) : List (Term {i : ι // i ≠ p}) :=
  q.flatMap (Term.restrictZero p) ++ affineProduct inputForm (freeSelector p r q)

/-- Binary polynomial closure: the surviving phase is q restricted to pivot zero
    plus the explicit quadratic product of two affine forms. -/
theorem contracted_phase_quadratic [DecidableEq ι] (p : ι) (r : Vector ι)
    (q : List (Term ι)) (inputBitAt : Vector ι → Bool) (s : Free p)
    (inputForm : AffineForm {i : ι // i ≠ p}) (coefficient : inputForm.eval s = inputBitAt (extend p s false)) :
    polynomial (contractedTerms p r q inputForm) s = contractedPhase p r q inputBitAt s := by
  simp [contractedTerms, polynomial_append, restrict_polynomial, affine_product_expansion,
    selector_free_affine, coefficient, contractedPhase]

theorem linear_vadd (terms : List ι) (a b : Vector ι) :
    linear terms (vadd a b) = (linear terms a ^^ linear terms b) := by
  induction terms with
  | nil => rfl
  | cons i is ih =>
    simp only [linear, vadd, ih]
    exact xor_regroup (a i) (b i) (linear is a) (linear is b)

theorem affine_eval_law (f : AffineForm ι) (a b : Vector ι) :
    f.eval (vadd a b) = (f.eval a ^^ (f.eval b ^^ f.eval vzero)) := by
  have z : ∀ leaves : List ι, linear leaves vzero = false := by
    intro leaves
    induction leaves <;> simp [linear, vzero, *]
  simp only [AffineForm.eval, linear_vadd, z]
  cases f.constant <;> cases linear f.variables a <;> cases linear f.variables b <;> decide

theorem extend_vadd_zero [DecidableEq ι] (p : ι) (a b : Free p) :
    extend p (vadd a b) false = vadd (extend p a false) (extend p b false) := by
  funext i
  by_cases h : i = p <;> simp [extend, vadd, h]

theorem extend_vzero [DecidableEq ι] (p : ι) :
    extend p vzero false = vzero := by
  funext i
  by_cases h : i = p <;> simp [extend, vzero, h]

/-- The surviving-output image is affine as well as injective on the free coordinates. -/
theorem reduced_embedding_affine [DecidableEq ι] [DecidableEq κ] (p : ι) (wire : κ)
    (r : Vector ι) (q : List (Term ι)) (embed : Vector ι → Vector κ)
    (law : AffineLaw embed) : AffineLaw (reducedEmbedding p wire r q embed) := by
  intro a b
  unfold reducedEmbedding
  rw [extend_vadd_zero p a b, law (extend p a false) (extend p b false), extend_vzero p]
  funext i
  by_cases eq : i = wire
  · subst i
    simp only [vadd, putBit, ite_true, ← selector_free_affine]
    exact affine_eval_law (freeSelector p r q) a b
  · simp [putBit, vadd, eq]

end SharkByte.HadamardContraction

#print axioms SharkByte.HadamardContraction.xor_regroup
#print axioms SharkByte.HadamardContraction.vadd_cancel_right
#print axioms SharkByte.HadamardContraction.xor_square_delta
#print axioms SharkByte.HadamardContraction.linear_append
#print axioms SharkByte.HadamardContraction.term_delta
#print axioms SharkByte.HadamardContraction.quadratic_derivative
#print axioms SharkByte.HadamardContraction.derivative_constant_at_zero
#print axioms SharkByte.HadamardContraction.extend_at_pivot
#print axioms SharkByte.HadamardContraction.restrict_extend
#print axioms SharkByte.HadamardContraction.extend_restrict
#print axioms SharkByte.HadamardContraction.join_at_pivot
#print axioms SharkByte.HadamardContraction.join_after_split
#print axioms SharkByte.HadamardContraction.split_after_join
#print axioms SharkByte.HadamardContraction.join_false
#print axioms SharkByte.HadamardContraction.join_true
#print axioms SharkByte.HadamardContraction.hadamard_cancellation
#print axioms SharkByte.HadamardContraction.hRow_nonzero
#print axioms SharkByte.HadamardContraction.hRow_one_survivor
#print axioms SharkByte.HadamardContraction.contraction_amplitudes
#print axioms SharkByte.HadamardContraction.survivor_sign_after_two_factor
#print axioms SharkByte.HadamardContraction.affine_implies_wire_flip
#print axioms SharkByte.HadamardContraction.putBit_same_other_bits
#print axioms SharkByte.HadamardContraction.surviving_coordinates_injective
#print axioms SharkByte.HadamardContraction.support_exactly_reduced_image
#print axioms SharkByte.HadamardContraction.support_unique_free_coordinate
#print axioms SharkByte.HadamardContraction.polynomial_append
#print axioms SharkByte.HadamardContraction.polynomial_linear_vars
#print axioms SharkByte.HadamardContraction.term_restrict_zero
#print axioms SharkByte.HadamardContraction.restrict_polynomial
#print axioms SharkByte.HadamardContraction.restrict_linear
#print axioms SharkByte.HadamardContraction.selector_free_affine
#print axioms SharkByte.HadamardContraction.and_xor_distrib_left
#print axioms SharkByte.HadamardContraction.and_xor_distrib_right
#print axioms SharkByte.HadamardContraction.quadratic_fixed_left
#print axioms SharkByte.HadamardContraction.quadratic_bilinear
#print axioms SharkByte.HadamardContraction.affine_product_expansion
#print axioms SharkByte.HadamardContraction.contracted_phase_quadratic
#print axioms SharkByte.HadamardContraction.linear_vadd
#print axioms SharkByte.HadamardContraction.affine_eval_law
#print axioms SharkByte.HadamardContraction.extend_vadd_zero
#print axioms SharkByte.HadamardContraction.extend_vzero
#print axioms SharkByte.HadamardContraction.reduced_embedding_affine
