import AffineFoundations
import HadamardContraction

/-!
An executable, bounded terminal-amplitude contract with fixed-width storage.
The caller supplies the affine state and exact ordered query list. This does
not certify that the caller's state arose from a particular circuit.
-/
namespace SharkByte.TerminalWitness
open SharkByte.AffineFoundations

/-- Interpret bit zero as the least significant bit, preserving wire order. -/
def unpack {n : Nat} (v : BitVec n) : Bits n := fun i => v.getLsbD i.val

theorem unpack_xor {n : Nat} (a b : BitVec n) :
    unpack (a ^^^ b) = add (unpack a) (unpack b) := by
  funext i
  simp only [unpack, BitVec.getLsbD_xor, add_apply]

/-- XOR selected columns with original LSB-first coordinate indices. -/
def packedLinear {n : Nat} : {r : Nat} → (Fin r → BitVec n) → Bits r → BitVec n
  | 0, _, _ => 0
  | r+1, cols, z =>
    let old := packedLinear (fun i : Fin r => cols i.castSucc) (fun i => z i.castSucc)
    if z (Fin.last r) then old ^^^ cols (Fin.last r) else old

theorem packedLinear_refines {n r : Nat} (cols : Fin r → BitVec n) (z : Bits r) :
    unpack (packedLinear cols z) = linear (fun i => unpack (cols i)) z := by
  induction r with
  | zero =>
    funext i
    simp [packedLinear, unpack, linear]
  | succ r ih =>
    simp only [packedLinear, linear]
    cases z (Fin.last r) <;> simp [unpack_xor, scale, ih]

def every (n : Nat) (p : Fin n → Bool) : Bool := (List.finRange n).all p

theorem every_true {n : Nat} {p : Fin n → Bool} :
    every n p = true ↔ ∀ i, p i = true := by
  simp [every, List.all_eq_true]

def same {n : Nat} (a b : Bits n) : Bool := every n (fun i => a i == b i)

theorem same_true {n : Nat} {a b : Bits n} : same a b = true ↔ a = b := by
  rw [same, every_true]
  constructor
  · intro h
    funext i
    exact of_decide_eq_true (h i)
  · intro h
    subst b
    intro i
    simp

/-- Dot product over GF(2), in increasing coordinate order. -/
def dot : {n : Nat} → Bits n → Bits n → Bool
  | 0, _, _ => false
  | n+1, a, b => dot (fun i : Fin n => a i.castSucc) (fun i => b i.castSucc)
      ^^ (a (Fin.last n) && b (Fin.last n))

theorem dot_zero {n : Nat} (a : Bits n) : dot a (zero n) = false := by
  induction n with
  | zero => rfl
  | succ n ih =>
    change (dot (fun i : Fin n => a i.castSucc) (zero n) ^^
      (a (Fin.last n) && false)) = false
    simpa only [Bool.and_false, Bool.xor_false] using ih (fun i : Fin n => a i.castSucc)

theorem dot_add {n : Nat} (a b c : Bits n) :
    dot a (add b c) = (dot a b ^^ dot a c) := by
  induction n with
  | zero => rfl
  | succ n ih =>
    simp only [dot, add_apply]
    rw [show (fun i : Fin n => b i.castSucc ^^ c i.castSucc) =
      add (fun i : Fin n => b i.castSucc) (fun i => c i.castSucc) by rfl, ih]
    generalize dot (fun i : Fin n => a i.castSucc) (fun i => b i.castSucc) = p
    generalize dot (fun i : Fin n => a i.castSucc) (fun i => c i.castSucc) = q
    generalize a (Fin.last n) = x
    generalize b (Fin.last n) = y
    generalize c (Fin.last n) = z
    cases p <;> cases q <;> cases x <;> cases y <;> cases z <;> rfl

theorem dot_annihilates_span {n r : Nat} (w : Bits n) (cols : Fin r → Bits n)
    (h : ∀ i, dot w (cols i) = false) (z : Bits r) :
    dot w (linear cols z) = false := by
  induction r with
  | zero => exact dot_zero _
  | succ r ih =>
    simp only [linear, dot_add]
    rw [ih (fun i => cols i.castSucc) (fun i => h i.castSucc) (fun i => z i.castSucc)]
    cases z (Fin.last r) <;> simp [scale, dot_zero, h]

/-- A coordinate proves membership. A dual row with zero column pairings and
odd target pairing proves nonmembership, including for dependent columns. -/
theorem separator_excludes_span {n r : Nat} (w : Bits n) (cols : Fin r → Bits n)
    (d : Bits n) (h : ∀ i, dot w (cols i) = false) (hd : dot w d = true) :
    ¬ ∃ z, linear cols z = d := by
  rintro ⟨z, hz⟩
  rw [← hz, dot_annihilates_span w cols h z] at hd
  contradiction

theorem witnessed_hadamard_grow {n r : Nat} (q : Fin n) (cols : Fin r → Bits n)
    (hi : Independent cols) (w : Bits n)
    (hw : ∀ i, dot w (cols i) = false) (ht : dot w (basisBit q) = true)
    (offset : Bits n) (p : Bits r → Bool) (x : Bits n) :
    selected (clear q offset) (growCols q cols) (growPhase q offset cols p) x =
      hadNumerator q offset cols p x :=
  grow_transition q hi (separator_excludes_span w cols (basisBit q) hw ht) offset p x

theorem triangular_independent {n r : Nat} (cols : Fin r → Bits n)
    (rows : Fin r → Bits n)
    (hdiag : ∀ i, dot (rows i) (cols i) = true)
    (hbelow : ∀ i j, j.val < i.val → dot (rows i) (cols j) = false) :
    Independent cols := by
  induction r with
  | zero => exact empty_independent cols
  | succ r ih =>
    intro z hz
    let prev : Fin r → Bits n := fun i => cols i.castSucc
    let last := Fin.last r
    let zp : Bits r := fun i => z i.castSucc
    have han : dot (rows last) (linear prev zp) = false :=
      dot_annihilates_span _ _ (fun i => hbelow last i.castSucc i.isLt) _
    have hzd := congrArg (dot (rows last)) hz
    change dot (rows last) (add (linear prev zp) (scale (z last) (cols last))) =
      dot (rows last) (zero n) at hzd
    rw [dot_add, han, dot_zero] at hzd
    have hlast : z last = false := by
      cases hbit : z last
      · rfl
      · simp [hbit, scale, hdiag last] at hzd
    change add (linear prev zp) (scale (z last) (cols last)) = zero n at hz
    rw [hlast, show scale false (cols last) = zero n from rfl, add_zero] at hz
    have hp : zp = zero r :=
      ih prev (fun i => rows i.castSucc)
        (fun i => hdiag i.castSucc)
        (fun i j hij => hbelow i.castSucc j.castSucc hij) zp hz
    funext i
    refine Fin.lastCases ?_ (fun j => ?_) i
    · exact hlast
    · exact congrFun hp j

structure State (n r : Nat) where
  offset : BitVec n
  columns : Fin r → BitVec n
  phaseConstant : Bool
  phaseLinear : BitVec r
  phaseUpper : Fin r → BitVec r

/-- Only i<j bits are consulted. This is upper-triangular Boolean polynomial
evaluation, not validation of an external encoding. -/
def phase {n r : Nat} (s : State n r) (z : Bits r) : Bool :=
  (List.finRange r).foldl (fun p i => p ^^ (z i && (unpack s.phaseLinear i ^^
    dot (fun j => decide (i.val < j.val) && unpack (s.phaseUpper i) j) z)))
    s.phaseConstant

def pivotCheck {r : Nat} (direction : BitVec r) (pivot : Fin r) : Bool :=
  unpack direction pivot && every r (fun i =>
    if i.val < pivot.val then !unpack direction i else true)

/-- Connect the checked least-set-bit rule to the existing contraction
coordinate split/join. This does not certify the phase-row rewrite. -/
theorem pivot_split_sound {r : Nat} (direction : BitVec r) (pivot : Fin r)
    (h : pivotCheck direction pivot = true) (z : Bits r) :
    unpack direction pivot = true ∧
    (∀ i, i.val < pivot.val → unpack direction i = false) ∧
    HadamardContraction.joinPivot pivot (unpack direction)
      (HadamardContraction.splitPivot pivot (unpack direction) z).1
      (HadamardContraction.splitPivot pivot (unpack direction) z).2 = z := by
  unfold pivotCheck at h
  have hp := (Bool.and_eq_true_iff.mp h).1
  refine ⟨hp, ?_, HadamardContraction.join_after_split pivot (unpack direction) z hp⟩
  intro i hi
  simpa [hi] using every_true.mp (Bool.and_eq_true_iff.mp h).2 i

/-- Checked packed membership supplies the actual paired physical basis
points for the existing signed cancellation law. -/
theorem witnessed_contraction_pair {n r : Nat} (s : State n r) (q : Fin n)
    (direction : BitVec r) (z : Bits r) (outBit : Bool)
    (hw : same (unpack (packedLinear s.columns (unpack direction))) (basisBit q) = true) :
    let offset := unpack s.offset
    let cols := fun i => unpack (s.columns i)
    let partner := add z (unpack direction)
    let a := point offset cols z
    let p := phase s z
    let t := phase s partner
    point offset cols partner = add a (basisBit q) ∧
    HadamardContraction.hRow p t (a q) outBit =
      if outBit = (p ^^ t) then 2 * HadamardContraction.sign (p ^^ ((a q) && outBit)) else 0 := by
  have hd := same_true.mp hw
  rw [packedLinear_refines] at hd
  dsimp only
  constructor
  · simp only [point, linear_xor, hd, add_assoc]
  · exact HadamardContraction.hadamard_cancellation _ _ _ _

def independentCheck {n r : Nat} (s : State n r) (rows : Fin r → BitVec n) : Bool :=
  every r fun i => dot (unpack (rows i)) (unpack (s.columns i)) &&
    every r (fun j => if j.val < i.val then !dot (unpack (rows i)) (unpack (s.columns j))
      else true)

theorem independentCheck_sound {n r : Nat} (s : State n r) (rows : Fin r → BitVec n)
    (h : independentCheck s rows = true) :
    Independent (fun i => unpack (s.columns i)) := by
  unfold independentCheck at h
  have h' := every_true.mp h
  apply triangular_independent _ (fun i => unpack (rows i))
  · intro i
    exact (Bool.and_eq_true_iff.mp (h' i)).1
  · intro i j hij
    have hj := every_true.mp (Bool.and_eq_true_iff.mp (h' i)).2 j
    simpa [hij] using hj

inductive Witness (n r : Nat)
  | coordinate (z : BitVec r)
  | separator (w : BitVec n)

structure Claim (n r : Nat) where
  numerator : Int
  denominatorPower : Nat
  witness : Witness n r

def checkClaim {n r : Nat} (s : State n r) (x : BitVec n) (c : Claim n r) : Bool :=
  (c.denominatorPower == r) &&
    match c.witness with
    | .coordinate z => same (unpack (s.offset ^^^ packedLinear s.columns (unpack z))) (unpack x) && (c.numerator == sign (phase s (unpack z)))
    | .separator w => (c.numerator == 0) &&
        dot (unpack w) (add (unpack s.offset) (unpack x)) &&
        every r (fun i => !dot (unpack w) (unpack (s.columns i)))

def ClaimCorrect {n r : Nat} (s : State n r) (x : BitVec n) (c : Claim n r) : Prop :=
  c.denominatorPower = r ∧
    c.numerator = selected (unpack s.offset) (fun i => unpack (s.columns i)) (phase s) (unpack x)

theorem checkClaim_sound {n r : Nat} (s : State n r) (x : BitVec n) (c : Claim n r)
    (hi : Independent (fun i => unpack (s.columns i)))
    (h : checkClaim s x c = true) : ClaimCorrect s x c := by
  unfold checkClaim at h
  refine ⟨beq_iff_eq.mp (Bool.and_eq_true_iff.mp h).1, ?_⟩
  have hw := (Bool.and_eq_true_iff.mp h).2
  cases hc : c.witness with
  | coordinate z =>
    rw [hc] at hw
    have hp := same_true.mp (Bool.and_eq_true_iff.mp hw).1
    rw [unpack_xor, packedLinear_refines, ← point] at hp
    have hn := beq_iff_eq.mp (Bool.and_eq_true_iff.mp hw).2
    rw [← hp, selected_on_support hi, hn]
  | separator w =>
    rw [hc] at hw
    have hb := (Bool.and_eq_true_iff.mp hw).1
    have hn : c.numerator = 0 := beq_iff_eq.mp (Bool.and_eq_true_iff.mp hb).1
    have hx := (Bool.and_eq_true_iff.mp hb).2
    have hrows : ∀ i, dot (unpack w) (unpack (s.columns i)) = false := by
      intro i
      simpa using every_true.mp (Bool.and_eq_true_iff.mp hw).2 i
    have hno := separator_excludes_span (unpack w) _ _ hrows hx
    rw [hn, selected_outside_support _ _ _ _]
    rintro ⟨z, hz⟩
    apply hno
    exact ⟨z, by
      have he := congrArg (add (unpack s.offset)) hz
      simpa only [point, ← add_assoc, add_self, zero_add] using he⟩

def checkClaims {n r : Nat} (s : State n r) : List (BitVec n) → List (Claim n r) → Bool
  | [], [] => true
  | x :: xs, c :: cs => checkClaim s x c && checkClaims s xs cs
  | _, _ => false

def ClaimsCorrect {n r : Nat} (s : State n r) : List (BitVec n) → List (Claim n r) → Prop
  | [], [] => True
  | x :: xs, c :: cs => ClaimCorrect s x c ∧ ClaimsCorrect s xs cs
  | _, _ => False

theorem checkClaims_sound {n r : Nat} (s : State n r)
    (hi : Independent (fun i => unpack (s.columns i)))
    (xs : List (BitVec n)) (cs : List (Claim n r))
    (h : checkClaims s xs cs = true) : ClaimsCorrect s xs cs := by
  induction xs generalizing cs with
  | nil => cases cs <;> simp_all [checkClaims, ClaimsCorrect]
  | cons x xs ih =>
    cases cs with
    | nil => simp [checkClaims] at h
    | cons c cs =>
      simp only [checkClaims, Bool.and_eq_true_iff] at h
      exact ⟨checkClaim_sound s x c hi h.1, ih cs h.2⟩

theorem linear_coordinate_unit {n r : Nat} (cols : Fin r → Bits n) (j : Fin r) :
    linear cols (basisBit j) = cols j := by
  induction r with
  | zero => exact Fin.elim0 j
  | succ r ih =>
    refine Fin.lastCases ?_ (fun k => ?_) j
    · have hzero : (fun i : Fin r => basisBit (Fin.last r) i.castSucc) = zero r := by
        funext i
        simp [basisBit]
      simp only [linear, hzero, linear_zero, basisBit, decide_true, scale, if_true, zero_add]
    · have hbit :
          (fun i : Fin r => basisBit k.castSucc i.castSucc) = basisBit k := by
        funext i
        simp [basisBit]
      have hlast : basisBit k.castSucc (Fin.last r) = false := by
        simp [basisBit, Ne.symm (Fin.castSucc_ne_last k)]
      simp only [linear, hbit, hlast, scale, if_false, add_zero]
      exact ih _ k

/-- Rectangular basis witness. The original columns may be a projected
matrix; the proposed basis consists of indicated original columns. This
model checks an explicit coordinate for every original column (including
selected columns), rather than the v3 encoding's omission of trivial units. -/
def checkProjection {n r k : Nat} (cols : Fin r → BitVec n) (basis : Fin k → Fin r)
    (rows : Fin k → BitVec n) (coords : Fin r → BitVec k) : Bool :=
  let b := fun i => cols (basis i)
  every k (fun i => every k (fun j =>
    dot (unpack (rows i)) (unpack (b j)) == decide (i = j))) &&
  every r (fun j => same (unpack (packedLinear b (unpack (coords j)))) (unpack (cols j)))

/-- Independent witness basis and exact image, without running elimination.
The image is the terminal projection's image when cols are the projected
state columns. This statement does not certify a packed kernel or rank-nullity
implementation. -/
theorem checkProjection_sound {n r k : Nat} (cols : Fin r → BitVec n) (basis : Fin k → Fin r)
    (rows : Fin k → BitVec n) (coords : Fin r → BitVec k)
    (h : checkProjection cols basis rows coords = true) :
    let b := fun i => unpack (cols (basis i))
    let original := fun i => unpack (cols i)
    Independent b ∧ ∀ x, (∃ z, linear original z = x) ↔ ∃ v, linear b v = x := by
  let b := fun i => unpack (cols (basis i))
  let original := fun i => unpack (cols i)
  let coeff := fun j => unpack (coords j)
  have hrows (i j : Fin k) :
      dot (unpack (rows i)) (b j) = decide (i = j) :=
    beq_iff_eq.mp (every_true.mp (every_true.mp (Bool.and_eq_true_iff.mp h).1 i) j)
  have hcol (j : Fin r) : linear b (coeff j) = original j := by
    have hv := same_true.mp (every_true.mp (Bool.and_eq_true_iff.mp h).2 j)
    rw [packedLinear_refines] at hv
    exact hv
  have hi : Independent b :=
    triangular_independent b (fun i => unpack (rows i)) (by intro i; simp [hrows])
      (by intro i j hij; rw [hrows]; exact decide_eq_false (fun e => by subst j; exact (Nat.lt_irrefl _) hij))
  refine ⟨hi, fun x => ⟨?_, ?_⟩⟩
  · rintro ⟨z, hz⟩
    refine ⟨linear coeff z, ?_⟩
    rw [linear_map (linear b) (linear_zero b) (linear_xor b) coeff z]
    simpa only [hcol] using hz
  · rintro ⟨v, hv⟩
    let embed : Fin k → Bits r := fun i => basisBit (basis i)
    refine ⟨linear embed v, ?_⟩
    rw [linear_map (linear original) (linear_zero original) (linear_xor original) embed v]
    simpa only [embed, linear_coordinate_unit] using hv

/-- The fixed terminal-amplitude v1 model. Rank, width, and query cap are
checked; exact list pairing rejects missing and additional claims. -/
def verify {n r : Nat} (s : State n r) (xs : List (BitVec n)) (rows : Fin r → BitVec n)
    (cs : List (Claim n r)) : Bool :=
  decide (0 < n ∧ n ≤ 1000 ∧ r ≤ n ∧ xs.length ≤ 32) &&
    independentCheck s rows && checkClaims s xs cs

/-- End-to-end soundness for the bounded typed terminal-amplitude sub-contract.
No hypothesis about truthful producer verdicts, witness validity, column
independence or supplied amplitudes. -/
theorem verify_sound {n r : Nat} (s : State n r) (xs : List (BitVec n))
    (rows : Fin r → BitVec n) (cs : List (Claim n r))
    (h : verify s xs rows cs = true) :
    (0 < n ∧ n ≤ 1000 ∧ r ≤ n ∧ xs.length ≤ 32) ∧
    Independent (fun i => unpack (s.columns i)) ∧ ClaimsCorrect s xs cs := by
  simp only [verify, Bool.and_eq_true_iff, decide_eq_true_eq] at h
  have hi := independentCheck_sound s rows h.1.2
  exact ⟨h.1.1, hi, checkClaims_sound s hi xs cs h.2⟩

#print axioms unpack_xor
#print axioms packedLinear_refines
#print axioms every_true
#print axioms same_true
#print axioms dot_zero
#print axioms dot_add
#print axioms dot_annihilates_span
#print axioms separator_excludes_span
#print axioms witnessed_hadamard_grow
#print axioms triangular_independent
#print axioms pivot_split_sound
#print axioms witnessed_contraction_pair
#print axioms independentCheck_sound
#print axioms checkClaim_sound
#print axioms checkClaims_sound
#print axioms linear_coordinate_unit
#print axioms checkProjection_sound
#print axioms verify_sound

end SharkByte.TerminalWitness
