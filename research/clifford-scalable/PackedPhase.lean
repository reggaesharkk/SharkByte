import TerminalWitness

/-! Coefficient compilation for real signed quadratic phases. Duplicate
monomials cancel over GF(2); diagonal products are linear. Only coordinates
and coefficient slots are visited, never quantum basis states. -/
namespace SharkByte.PackedPhase
open SharkByte.TerminalWitness (State unpack phase dot)
open SharkByte.HadamardContraction (Term polynomial)

def parity (xs : List α) (f : α → Bool) : Bool :=
  match xs with
  | [] => false
  | x :: xs => f x ^^ parity xs f

theorem parity_congr (xs : List α) {f g : α → Bool} (h : ∀ x, f x = g x) :
    parity xs f = parity xs g := by induction xs <;> simp [parity, *]

theorem parity_xor (xs : List α) (f g : α → Bool) :
    parity xs (fun i => f i ^^ g i) = (parity xs f ^^ parity xs g) := by
  induction xs with
  | nil => rfl
  | cons x xs ih =>
    simp only [parity, ih]
    exact SharkByte.HadamardContraction.xor_regroup _ _ _ _

theorem parity_mask (xs : List α) (f : α → Bool) (b : Bool) :
    parity xs (fun i => b && f i) = (b && parity xs f) := by
  induction xs with
  | nil => cases b <;> rfl
  | cons x xs ih => simp [parity, ih, SharkByte.HadamardContraction.and_xor_distrib_left]

theorem parity_zero (xs : List α) : parity xs (fun _ => false) = false := by
  induction xs <;> simp [parity, *]

theorem parity_append (xs ys : List α) (f : α → Bool) :
    parity (xs ++ ys) f = (parity xs f ^^ parity ys f) := by
  induction xs <;> simp [parity, *]

theorem parity_map (xs : List α) (f : α → β) (g : β → Bool) :
    parity (xs.map f) g = parity xs (fun x => g (f x)) := by
  induction xs <;> simp [parity, *]

theorem parity_absent [DecidableEq α] (xs : List α) (a : α) (f : α → Bool)
    (ha : a ∉ xs) : parity xs (fun i => decide (i = a) && f i) = false := by
  induction xs with
  | nil => rfl
  | cons x xs ih =>
    have hn : x ≠ a := fun h => ha (List.mem_cons.mpr (Or.inl h.symm))
    have hn' : a ∉ xs := fun h => ha (List.mem_cons.mpr (Or.inr h))
    simp [parity, hn, ih hn']

theorem parity_single [DecidableEq α] (xs : List α) (a : α) (f : α → Bool)
    (hs : xs.Nodup) (ha : a ∈ xs) : parity xs (fun i => decide (i = a) && f i) = f a := by
  induction xs with
  | nil => simp at ha
  | cons x xs ih =>
    have h := List.nodup_cons.mp hs
    rcases List.mem_cons.mp ha with e | e
    · subst x
      simp [parity, parity_absent xs a f h.1]
    · have ne : x ≠ a := fun eq => h.1 (eq ▸ e)
      simp [parity, ne, ih h.2 e]

structure Coeff (r : Nat) where
  constant : Bool
  linear : Fin r → Bool
  upper : Fin r → Fin r → Bool

def evalCoeff (c : Coeff r) (z : Fin r → Bool) : Bool :=
  c.constant ^^ parity (List.finRange r) (fun i =>
    z i && (c.linear i ^^ parity (List.finRange r) (fun j =>
      (decide (i.val < j.val) && c.upper i j) && z j)))

def plus (a b : Coeff r) : Coeff r :=
  ⟨a.constant ^^ b.constant, fun i => a.linear i ^^ b.linear i,
    fun i j => a.upper i j ^^ b.upper i j⟩

theorem eval_plus (a b : Coeff r) (z : Fin r → Bool) :
    evalCoeff (plus a b) z = (evalCoeff a z ^^ evalCoeff b z) := by
  unfold evalCoeff plus
  rw [← SharkByte.HadamardContraction.xor_regroup, ← parity_xor]
  congr 1
  apply parity_congr
  intro i
  rw [← SharkByte.HadamardContraction.and_xor_distrib_left,
    SharkByte.HadamardContraction.xor_regroup]
  congr 2
  rw [← parity_xor]
  apply parity_congr
  intro j
  rw [SharkByte.HadamardContraction.and_xor_distrib_left,
    SharkByte.HadamardContraction.and_xor_distrib_right]

def zeroCoeff (r : Nat) : Coeff r := ⟨false, fun _ => false, fun _ _ => false⟩

def linCoeff (i : Fin r) : Coeff r := ⟨false, fun a => decide (a = i), fun _ _ => false⟩

def quadCoeff (i j : Fin r) : Coeff r :=
  ⟨false, fun _ => false, fun a b => decide (a = i) && decide (b = j)⟩

def atom : Term (Fin r) → Coeff r
  | .constant => { zeroCoeff r with constant := true }
  | .linear i => linCoeff i
  | .quadratic i j =>
    if i = j then linCoeff i else if i.val < j.val then quadCoeff i j else quadCoeff j i

theorem eval_zero (z : Fin r → Bool) : evalCoeff (zeroCoeff r) z = false := by
  simp [evalCoeff, zeroCoeff, parity_zero]

theorem eval_lin (i : Fin r) (z : Fin r → Bool) : evalCoeff (linCoeff i) z = z i := by
  simp only [evalCoeff, linCoeff, Bool.and_false, Bool.false_and, parity_zero,
    Bool.xor_false, Bool.false_xor]
  rw [show (fun a => z a && decide (a = i)) = (fun a => decide (a = i) && z a) by
    funext a; rw [Bool.and_comm]]
  exact parity_single _ i z (List.nodup_finRange r) (List.mem_finRange _)

theorem eval_quad (i j : Fin r) (hij : i.val < j.val) (z : Fin r → Bool) :
    evalCoeff (quadCoeff i j) z = (z i && z j) := by
  simp only [evalCoeff, quadCoeff, Bool.false_xor]
  conv in (parity (List.finRange r) _) =>
    arg 2
    intro a
    rw [show (fun b : Fin r => (decide (a.val < b.val) &&
        (decide (a = i) && decide (b = j))) && z b) =
      (fun b => decide (b = j) && ((decide (a.val < b.val) && decide (a = i)) && z b)) by
        funext b
        simp only [Bool.and_assoc, Bool.and_left_comm, Bool.and_comm]]
    rw [parity_single _ j _ (List.nodup_finRange r) (List.mem_finRange _)]
  rw [show (fun a : Fin r => z a && ((decide (a.val < j.val) && decide (a = i)) && z j)) =
      (fun a => decide (a = i) && (z a && (decide (a.val < j.val) && z j))) by
        funext a
        simp only [Bool.and_left_comm, Bool.and_comm]]
  rw [parity_single _ i _ (List.nodup_finRange r) (List.mem_finRange _)]
  simp [hij]

theorem eval_atom (t : Term (Fin r)) (z : Fin r → Bool) :
    evalCoeff (atom t) z = t.eval z := by
  cases t with
  | constant => simp [atom, evalCoeff, zeroCoeff, parity_zero, Term.eval]
  | linear i => simp [atom, eval_lin, Term.eval]
  | quadratic i j =>
    by_cases he : i = j
    · subst j
      simp [atom, eval_lin, Term.eval]
    · by_cases hl : i.val < j.val
      · simp [atom, he, hl, eval_quad, Term.eval]
      · have hr : j.val < i.val := by
          have hn : i.val ≠ j.val := fun h => he (Fin.ext h)
          omega
        simp [atom, he, hl, eval_quad _ _ hr, Term.eval, Bool.and_comm]

def collect (terms : List (Term (Fin r))) : Coeff r :=
  match terms with
  | [] => zeroCoeff r
  | t::ts => plus (atom t) (collect ts)

theorem eval_collect (terms : List (Term (Fin r))) (z : Fin r → Bool) :
    evalCoeff (collect terms) z = polynomial terms z := by
  induction terms with
  | nil => exact eval_zero z
  | cons t ts ih => simp only [collect, eval_plus, eval_atom, ih, polynomial]


structure Packed (r : Nat) where
  constant : Bool
  linear : BitVec r
  rows : Fin r → BitVec r

def packBits (f : Fin r → Bool) : BitVec r :=
  (BitVec.ofBoolListLE (List.ofFn f)).setWidth r

@[simp] theorem unpack_packBits (f : Fin r → Bool) (i : Fin r) : unpack (packBits f) i = f i := by
  have hi : i.val < (List.ofFn f).length := by simp
  simp only [unpack, packBits, BitVec.getLsbD_setWidth, BitVec.getLsbD_ofBoolListLE,
    i.isLt, decide_true, Bool.true_and]
  rw [← List.getElem_eq_getD (h := hi), List.getElem_ofFn]

def toPacked (c : Coeff r) : Packed r :=
  ⟨c.constant, packBits c.linear, fun i => packBits (fun j =>
    decide (i.val < j.val) && c.upper i j)⟩

def fromState (s : State n r) : Packed r := ⟨s.phaseConstant, s.phaseLinear, s.phaseUpper⟩

def withPhase (s : State n r) (p : Packed r) : State n r :=
  {s with phaseConstant := p.constant, phaseLinear := p.linear, phaseUpper := p.rows}

def compile (terms : List (Term (Fin r))) : Packed r := toPacked (collect terms)

theorem dot_parity (a b : Fin r → Bool) :
    dot a b = parity (List.finRange r) (fun i => a i && b i) := by
  induction r with
  | zero => rfl
  | succ r ih =>
    rw [List.finRange_succ_last, parity_append, parity_map]
    simp only [dot, parity, Bool.xor_false]
    exact congrArg (fun x => x ^^ (a (Fin.last r) && b (Fin.last r)))
      (ih (fun i => a i.castSucc) (fun i => b i.castSucc))

theorem xor_foldl (xs : List α) (f : α → Bool) (a : Bool) :
    xs.foldl (fun p i => p ^^ f i) a = (a ^^ parity xs f) := by
  induction xs generalizing a <;> simp [parity, *]

theorem phase_pack (s : State n r) (c : Coeff r) (z : Fin r → Bool) :
    phase (withPhase s (toPacked c)) z = evalCoeff c z := by
  simp only [phase, withPhase, toPacked, xor_foldl, dot_parity, evalCoeff,
    unpack_packBits]
  congr 1
  apply parity_congr
  intro i
  congr 2
  apply parity_congr
  intro j
  cases decide (i.val < j.val) <;> rfl

theorem compile_phase (s : State n r) (ts : List (Term (Fin r))) (z : Fin r → Bool) :
    phase (withPhase s (compile ts)) z = polynomial ts z := by
  rw [compile, phase_pack, eval_collect]

theorem compile_canonical (ts : List (Term (Fin r))) (i j : Fin r) (h : ¬ i.val < j.val) :
    unpack ((compile ts).rows i) j = false := by
  simp [compile, toPacked, h]

def toTerms (p : Packed r) : List (Term (Fin r)) :=
  (if p.constant then [.constant] else []) ++
  (List.finRange r).flatMap (fun i =>
    (if unpack p.linear i then [.linear i] else []) ++
    (List.finRange r).flatMap (fun j =>
      if decide (i.val < j.val) && unpack (p.rows i) j then [.quadratic i j] else []))

theorem polynomial_flatMap (xs : List α) (f : α → List (Term β)) (z : β → Bool) :
    polynomial (xs.flatMap f) z = parity xs (fun i => polynomial (f i) z) := by
  induction xs <;> simp [parity, polynomial, SharkByte.HadamardContraction.polynomial_append, *]

def packedEval (p : Packed r) (z : Fin r → Bool) : Bool :=
  p.constant ^^ parity (List.finRange r) (fun i => z i &&
    (unpack p.linear i ^^ parity (List.finRange r)
      (fun j => (decide (i.val < j.val) && unpack (p.rows i) j) && z j)))

theorem toTerms_eval (p : Packed r) (z : Fin r → Bool) :
    polynomial (toTerms p) z = packedEval p z := by
  simp only [toTerms, packedEval, SharkByte.HadamardContraction.polynomial_append,
    polynomial_flatMap]
  have single (b : Bool) (t : Term (Fin r)) :
      polynomial (if b then [t] else []) z = (b && t.eval z) := by
    cases b <;> simp [polynomial]
  simp only [single, Term.eval, Bool.and_true]
  congr 1
  apply parity_congr
  intro i
  rw [SharkByte.HadamardContraction.and_xor_distrib_left]
  congr 1
  · rw [Bool.and_comm]
  · rw [← parity_mask]
    apply parity_congr
    intro j
    simp only [Bool.and_assoc, Bool.and_comm]

theorem toTerms_phase (s : State n r) (z : Fin r → Bool) :
    polynomial (toTerms (fromState s)) z = phase s z := by
  rw [toTerms_eval]
  simp only [packedEval, fromState, phase, xor_foldl, dot_parity]

def reindex (f : α → β) : Term α → Term β
  | .constant => .constant
  | .linear i => .linear (f i)
  | .quadratic i j => .quadratic (f i) (f j)

theorem polynomial_reindex (f : α → β) (ts : List (Term α)) (z : β → Bool) :
    polynomial (ts.map (reindex f)) z = polynomial ts (fun i => z (f i)) := by
  induction ts with
  | nil => rfl
  | cons t ts ih =>
    simp only [List.map_cons, polynomial, ih]
    cases t <;> rfl

open SharkByte.HadamardContraction (Free AffineForm contractedTerms contractedPhase restrict)

/-- Delete the pivot by a free-coordinate map and compile the restricted
polynomial plus the exact affine product. This operates solely on
coordinates and coefficient slots. No amplitude vector is enumerated. -/
def contractPacked (s : State n (r+1)) (p : Fin (r+1))
    (direction : BitVec (r+1)) (drop : {i : Fin (r+1) // i ≠ p} → Fin r)
    (input : AffineForm {i : Fin (r+1) // i ≠ p}) : Packed r :=
  compile ((contractedTerms p (unpack direction) (toTerms (fromState s)) input).map
    (reindex drop))

theorem contractPacked_phase (s : State n (r+1)) (p : Fin (r+1))
    (direction : BitVec (r+1)) (drop : {i : Fin (r+1) // i ≠ p} → Fin r)
    (input : AffineForm {i : Fin (r+1) // i ≠ p}) (out : State n r) (z : Fin r → Bool) :
    phase (withPhase out (contractPacked s p direction drop input)) z =
      contractedPhase p (unpack direction) (toTerms (fromState s))
        (fun x => input.eval (restrict p x)) (fun i => z (drop i)) := by
  rw [contractPacked, compile_phase, polynomial_reindex]
  apply SharkByte.HadamardContraction.contracted_phase_quadratic
  rw [SharkByte.HadamardContraction.restrict_extend]

/-- A real middle-pivot contraction with nonzero global, linear and
off-diagonal coefficients. The affine product has a duplicated diagonal
which reduces to a single linear contribution before XOR cancellation. -/
def middlePivotRecord : Bool × Nat × Nat × Nat :=
  let s : State 3 3 :=
    ⟨1, (fun i => if i.val = 0 then 2 else if i.val = 1 then 1 else 5),
      true, 5, (fun i => if i.val = 0 then 2 else if i.val = 1 then 4 else 0)⟩
  let p : Fin 3 := 1
  let drop : {i : Fin 3 // i ≠ p} → Fin 2 := fun i => if i.val.val = 0 then 0 else 1
  let right : {i : Fin 3 // i ≠ p} := ⟨2, by decide⟩
  let output := contractPacked s p 2 drop ⟨true, [right]⟩
  (output.constant, output.linear.toNat, (output.rows 0).toNat, (output.rows 1).toNat)

theorem middlePivotRecord_correct : middlePivotRecord = (true, 2, 2, 0) := by
  decide

#print axioms eval_collect
#print axioms unpack_packBits
#print axioms compile_phase
#print axioms compile_canonical
#print axioms toTerms_phase
#print axioms contractPacked_phase
#print axioms middlePivotRecord_correct

end SharkByte.PackedPhase
