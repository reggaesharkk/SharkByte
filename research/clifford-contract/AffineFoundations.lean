import Std

/-!
A Bool-vector semantics for the affine signed-state research lane.
This file uses functional finite vectors, not CPython integer bitsets.
-/

namespace SharkByte.AffineFoundations

abbrev Bits (n : Nat) := Fin n → Bool

def zero (n : Nat) : Bits n := fun _ => false

def add {n : Nat} (a b : Bits n) : Bits n := fun q => a q ^^ b q

def scale {n : Nat} (bit : Bool) (v : Bits n) : Bits n :=
  if bit then v else zero n

def basisBit {n : Nat} (q : Fin n) : Bits n := fun i => decide (i = q)

@[simp] theorem zero_apply (n : Nat) (i : Fin n) : zero n i = false := rfl
@[simp] theorem add_apply {n : Nat} (a b : Bits n) (i : Fin n) :
    add a b i = (a i ^^ b i) := rfl

@[simp] theorem add_zero {n : Nat} (a : Bits n) : add a (zero n) = a := by
  funext i
  simp only [add_apply, zero_apply]
  cases a i <;> rfl

@[simp] theorem zero_add {n : Nat} (a : Bits n) : add (zero n) a = a := by
  funext i
  simp only [add_apply, zero_apply]
  cases a i <;> rfl

@[simp] theorem add_self {n : Nat} (a : Bits n) : add a a = zero n := by
  funext i
  exact Bool.xor_self (a i)

theorem add_comm {n : Nat} (a b : Bits n) : add a b = add b a := by
  funext i
  exact Bool.xor_comm (a i) (b i)

theorem add_assoc {n : Nat} (a b c : Bits n) :
    add (add a b) c = add a (add b c) := by
  funext i
  exact Bool.xor_assoc (a i) (b i) (c i)

theorem add_interchange {n : Nat} (a b c d : Bits n) :
    add (add a b) (add c d) = add (add a c) (add b d) := by
  funext i
  simp only [add_apply]
  cases a i <;> cases b i <;> cases c i <;> cases d i <;> rfl

theorem add_eq_zero_iff {n : Nat} {a b : Bits n} :
    add a b = zero n ↔ a = b := by
  constructor
  · intro h
    funext i
    have h' := congrFun h i
    change (a i ^^ b i) = false at h'
    cases ha : a i <;> cases hb : b i <;> simp [ha, hb] at h' ⊢
  · intro h
    rw [h, add_self]

theorem add_cancel_left {n : Nat} {a b c : Bits n}
    (h : add a b = add a c) : b = c := by
  have h' := congrArg (add a) h
  simpa only [← add_assoc, add_self, zero_add] using h'

theorem scale_xor {n : Nat} (a b : Bool) (v : Bits n) :
    scale (a ^^ b) v = add (scale a v) (scale b v) := by
  cases a <;> cases b <;> simp [scale]

def append {n : Nat} {α : Type} (v : Fin n → α) (x : α) : Fin (n + 1) → α :=
  Fin.lastCases x v

@[simp] theorem append_old {n : Nat} {α : Type} (v : Fin n → α) (x : α) (i : Fin n) :
    append v x i.castSucc = v i := Fin.lastCases_castSucc i

@[simp] theorem append_new {n : Nat} {α : Type} (v : Fin n → α) (x : α) :
    append v x (Fin.last n) = x := Fin.lastCases_last

theorem append_split {n : Nat} (v : Bits (n + 1)) :
    append (fun i : Fin n => v i.castSucc) (v (Fin.last n)) = v := by
  funext i
  refine Fin.lastCases ?_ (fun j => ?_) i <;> simp

def linear {n : Nat} : {r : Nat} → (Fin r → Bits n) → Bits r → Bits n
  | 0, _, _ => zero n
  | r + 1, cols, c =>
    add (linear (fun i : Fin r => cols i.castSucc) (fun i => c i.castSucc))
      (scale (c (Fin.last r)) (cols (Fin.last r)))

theorem linear_xor {n r : Nat} (cols : Fin r → Bits n) (a b : Bits r) :
    linear cols (add a b) = add (linear cols a) (linear cols b) := by
  induction r with
  | zero => simp [linear]
  | succ r ih =>
    simp only [linear, add_apply, scale_xor]
    rw [show (fun i : Fin r => a i.castSucc ^^ b i.castSucc) =
        add (fun i : Fin r => a i.castSucc) (fun i : Fin r => b i.castSucc) by rfl, ih]
    exact add_interchange _ _ _ _

theorem linear_zero {n r : Nat} (cols : Fin r → Bits n) :
    linear cols (zero r) = zero n := by
  have h := linear_xor cols (zero r) (zero r)
  simpa only [add_self] using h

theorem linear_map {n m r : Nat} (f : Bits n → Bits m)
    (hzero : f (zero n) = zero m) (hadd : ∀ a b, f (add a b) = add (f a) (f b))
    (cols : Fin r → Bits n) (v : Bits r) :
    f (linear cols v) = linear (fun i => f (cols i)) v := by
  induction r with
  | zero => simpa only [linear] using hzero
  | succ r ih =>
    simp only [linear, hadd]
    rw [ih]
    cases v (Fin.last r) <;> simp [scale, hzero]

theorem linear_append {n r : Nat} (cols : Fin r → Bits n) (v : Bits n)
    (c : Bits r) (bit : Bool) :
    linear (append cols v) (append c bit) = add (linear cols c) (scale bit v) := by
  simp only [linear, append_old, append_new]

/-- Column independence is the trivial-kernel condition, not injectivity assumed. -/
def Independent {n r : Nat} (cols : Fin r → Bits n) : Prop :=
  ∀ c, linear cols c = zero n → c = zero r

theorem independent_unique {n r : Nat} {cols : Fin r → Bits n}
    (h : Independent cols) : Function.Injective (linear cols) := by
  intro a b hab
  apply add_eq_zero_iff.mp
  apply h
  rw [linear_xor, hab, add_self]

theorem empty_independent {n : Nat} (cols : Fin 0 → Bits n) : Independent cols := by
  intro c _
  funext i
  exact Fin.elim0 i

def point {n r : Nat} (offset : Bits n) (cols : Fin r → Bits n) (c : Bits r) : Bits n :=
  add offset (linear cols c)

theorem point_unique {n r : Nat} {cols : Fin r → Bits n}
    (h : Independent cols) (offset : Bits n) : Function.Injective (point offset cols) := by
  intro a b hab
  exact independent_unique h (add_cancel_left hab)

def sign (p : Bool) : Int := if p then -1 else 1

theorem sign_sq (p : Bool) : sign p * sign p = 1 := by cases p <;> decide

theorem sign_xor (p q : Bool) : sign (p ^^ q) = sign p * sign q := by
  cases p <;> cases q <;> decide

/-- Selected integer amplitude numerator. The common amplitude denominator
is (sqrt(2))^r for the mathematical real interpretation. -/
noncomputable def selected {n r : Nat} (offset : Bits n) (cols : Fin r → Bits n)
    (phase : Bits r → Bool) (x : Bits n) : Int := by
  classical
  exact if h : ∃ c, point offset cols c = x then sign (phase (Classical.choose h)) else 0

theorem selected_on_support {n r : Nat} {cols : Fin r → Bits n}
    (h : Independent cols) (offset : Bits n) (phase : Bits r → Bool) (c : Bits r) :
    selected offset cols phase (point offset cols c) = sign (phase c) := by
  classical
  unfold selected
  split
  · rename_i hx
    rw [point_unique h offset (Classical.choose_spec hx)]
  · rename_i hno
    exact False.elim (hno ⟨c, rfl⟩)

theorem selected_outside_support {n r : Nat} (offset : Bits n)
    (cols : Fin r → Bits n) (phase : Bits r → Bool) (x : Bits n)
    (h : ¬ ∃ c, point offset cols c = x) :
    selected offset cols phase x = 0 := by
  classical
  unfold selected
  exact dite_eq_right h

def coefficients : (r : Nat) → List (Bits r)
  | 0 => [zero 0]
  | r + 1 => (coefficients r).map (fun c => append c false) ++
      (coefficients r).map (fun c => append c true)

theorem coefficients_length (r : Nat) : (coefficients r).length = 2 ^ r := by
  induction r with
  | zero => rfl
  | succ r ih =>
    simp only [coefficients, List.length_append, List.length_map, ih, Nat.pow_succ]
    omega

theorem coefficients_complete {r : Nat} (v : Bits r) : v ∈ coefficients r := by
  induction r with
  | zero =>
    have e : v = zero 0 := by funext i; exact Fin.elim0 i
    simp [coefficients, e]
  | succ r ih =>
    have hold := ih (fun i : Fin r => v i.castSucc)
    have splitV := append_split v
    unfold coefficients
    apply List.mem_append.mpr
    cases h : v (Fin.last r)
    · exact Or.inl (List.mem_map.mpr ⟨_, hold, by simpa only [h] using splitV⟩)
    · exact Or.inr (List.mem_map.mpr ⟨_, hold, by simpa only [h] using splitV⟩)

private theorem nodup_map {α β : Type} {f : α → β} (hinj : Function.Injective f)
    {xs : List α} (h : xs.Nodup) : (xs.map f).Nodup := by
  induction xs with
  | nil => simp
  | cons x xs ih =>
    have hx := List.nodup_cons.mp h
    apply List.nodup_cons.mpr
    refine ⟨?_, ih hx.2⟩
    intro hmem
    obtain ⟨y, hy, he⟩ := List.mem_map.mp hmem
    exact hx.1 (hinj he ▸ hy)

private theorem append_inj {r : Nat} (bit : Bool) :
    Function.Injective (fun c : Bits r => append c bit) := by
  intro a b h
  funext i
  simpa only [append_old] using congrFun h i.castSucc

theorem coefficients_nodup (r : Nat) : (coefficients r).Nodup := by
  induction r with
  | zero => simp [coefficients]
  | succ r ih =>
    unfold coefficients
    apply List.nodup_append.mpr
    refine ⟨nodup_map (append_inj false) ih, nodup_map (append_inj true) ih, ?_⟩
    intro a ha b hb e
    obtain ⟨c, _, hc⟩ := List.mem_map.mp ha
    obtain ⟨d, _, hd⟩ := List.mem_map.mp hb
    have bad : append c false (Fin.last r) = append d true (Fin.last r) :=
      congrFun (hc.trans (e.trans hd.symm)) (Fin.last r)
    simp only [append_new] at bad
    contradiction

def supportList {n r : Nat} (offset : Bits n) (cols : Fin r → Bits n) : List (Bits n) :=
  (coefficients r).map (point offset cols)

theorem support_list_exact {n r : Nat} {cols : Fin r → Bits n}
    (h : Independent cols) (offset : Bits n) :
    (supportList offset cols).Nodup ∧ (supportList offset cols).length = 2 ^ r ∧
      ∀ x, x ∈ supportList offset cols ↔ ∃ c, point offset cols c = x := by
  refine ⟨nodup_map (point_unique h offset) (coefficients_nodup r), ?_, ?_⟩
  · simp [supportList, coefficients_length]
  · intro x
    simp only [supportList, List.mem_map]
    exact ⟨fun ⟨c, _, e⟩ => ⟨c, e⟩, fun ⟨c, e⟩ => ⟨c, coefficients_complete c, e⟩⟩

private theorem signed_square_sum {α : Type} (xs : List α) (phase : α → Bool) :
    (xs.map (fun x => sign (phase x) * sign (phase x))).sum = Int.ofNat xs.length := by
  induction xs with
  | nil => rfl
  | cons x xs ih =>
    rw [List.map_cons, List.sum_cons, ih, sign_sq, List.length_cons]
    simp only [Int.ofNat_eq_natCast, Int.natCast_add, Int.natCast_one, Int.add_comm]

/-- Integer mass equals the squared common denominator on the exact support.
Off the support the numerator is zero. -/
theorem normalized_signed_mass {n r : Nat} {cols : Fin r → Bits n}
    (h : Independent cols) (offset : Bits n) (phase : Bits r → Bool) :
    ((supportList offset cols).map
      (fun x => selected offset cols phase x * selected offset cols phase x)).sum =
      Int.ofNat (2 ^ r) := by
  unfold supportList
  rw [List.map_map]
  have he :
      (fun c => selected offset cols phase (point offset cols c) *
         selected offset cols phase (point offset cols c)) =
      (fun c => sign (phase c) * sign (phase c)) := by
    funext c
    rw [selected_on_support h]
  simp only [Function.comp_def, he, signed_square_sum, coefficients_length]

theorem selected_reindex {n r : Nat} {cols cols' : Fin r → Bits n}
    (h : Independent cols) (h' : Independent cols') (offset offset' : Bits n)
    (phase : Bits r → Bool) (f : Bits n → Bits n) (inv : ∀ x, f (f x) = x)
    (model : ∀ c, point offset' cols' c = f (point offset cols c)) (x : Bits n) :
    selected offset' cols' phase x = selected offset cols phase (f x) := by
  classical
  by_cases hx : ∃ c, point offset cols c = f x
  · obtain ⟨c, hc⟩ := hx
    have hnew : point offset' cols' c = x := by rw [model, hc, inv]
    calc
      _ = sign (phase c) := by simpa only [hnew] using selected_on_support h' offset' phase c
      _ = _ := by symm; simpa only [hc] using selected_on_support h offset phase c
  · have hno : ¬ ∃ c, point offset' cols' c = x := by
      intro ⟨c, hc⟩
      apply hx
      have hfc := congrArg f hc
      rw [model, inv] at hfc
      exact ⟨c, hfc⟩
    rw [selected_outside_support _ _ _ _ hno, selected_outside_support _ _ _ _ hx]

/-- X translates the affine offset by its wire's basis vector. -/
theorem x_transition {n r : Nat} {cols : Fin r → Bits n} (h : Independent cols)
    (offset : Bits n) (phase : Bits r → Bool) (q : Fin n) (x : Bits n) :
    selected (add (basisBit q) offset) cols phase x =
      selected offset cols phase (add (basisBit q) x) := by
  apply selected_reindex h h offset (add (basisBit q) offset) phase (add (basisBit q))
  · intro y
    rw [← add_assoc, add_self, zero_add]
  · intro c
    exact add_assoc _ _ _

/-- Z only XORs the affine wire value into the phase. -/
theorem z_transition {n r : Nat} {cols : Fin r → Bits n} (h : Independent cols)
    (offset : Bits n) (phase : Bits r → Bool) (q : Fin n) (x : Bits n) :
    selected offset cols (fun c => phase c ^^ point offset cols c q) x =
      selected offset cols phase x * sign (x q) := by
  classical
  by_cases hx : ∃ c, point offset cols c = x
  · obtain ⟨c, hc⟩ := hx
    rw [← hc]
    simp only [selected_on_support h, sign_xor]
  · rw [selected_outside_support _ _ _ _ hx, selected_outside_support _ _ _ _ hx, Int.zero_mul]

def cx {n : Nat} (control target : Fin n) (v : Bits n) : Bits n :=
  add v (scale (v control) (basisBit target))

theorem cx_add {n : Nat} (control target : Fin n) (a b : Bits n) :
    cx control target (add a b) = add (cx control target a) (cx control target b) := by
  simp only [cx, add_apply, scale_xor]
  exact add_interchange _ _ _ _

theorem cx_zero {n : Nat} (control target : Fin n) :
    cx control target (zero n) = zero n := by simp [cx, scale]

theorem cx_involutive {n : Nat} {control target : Fin n}
    (hct : control ≠ target) (v : Bits n) : cx control target (cx control target v) = v := by
  have he : cx control target v control = v control := by
    unfold cx
    simp only [add_apply]
    cases v control <;> simp [scale, basisBit, hct]
  change add (cx control target v)
    (scale (cx control target v control) (basisBit target)) = v
  rw [he]
  unfold cx
  rw [add_assoc, add_self, add_zero]

theorem cx_independent {n r : Nat} {control target : Fin n} (hct : control ≠ target)
    {cols : Fin r → Bits n} (h : Independent cols) :
    Independent (fun i => cx control target (cols i)) := by
  intro c hc
  have hm := linear_map (cx control target) (cx_zero control target) (cx_add control target) cols c
  have hh := congrArg (cx control target) (hm.trans hc)
  rw [cx_involutive hct, cx_zero] at hh
  exact h c hh

theorem cx_transition {n r : Nat} {control target : Fin n} (hct : control ≠ target)
    {cols : Fin r → Bits n} (h : Independent cols)
    (offset : Bits n) (phase : Bits r → Bool) (x : Bits n) :
    selected (cx control target offset) (fun i => cx control target (cols i)) phase x =
      selected offset cols phase (cx control target x) := by
  apply selected_reindex h (cx_independent hct h) offset (cx control target offset) phase
    (cx control target) (cx_involutive hct)
  intro c
  unfold point
  rw [cx_add, linear_map (cx control target) (cx_zero control target) (cx_add control target)]

def clear {n : Nat} (q : Fin n) (v : Bits n) : Bits n :=
  fun i => if i = q then false else v i

def put {n : Nat} (q : Fin n) (bit : Bool) (v : Bits n) : Bits n :=
  add (clear q v) (scale bit (basisBit q))

@[simp] theorem clear_at {n : Nat} (q : Fin n) (v : Bits n) : clear q v q = false := by
  simp [clear]

@[simp] theorem clear_zero {n : Nat} (q : Fin n) : clear q (zero n) = zero n := by
  funext i
  simp [clear]

theorem clear_add {n : Nat} (q : Fin n) (a b : Bits n) :
    clear q (add a b) = add (clear q a) (clear q b) := by
  funext i
  by_cases h : i = q <;> simp [clear, h]

theorem clear_point {n r : Nat} (q : Fin n) (offset : Bits n)
    (cols : Fin r → Bits n) (c : Bits r) :
    clear q (point offset cols c) = point (clear q offset) (fun i => clear q (cols i)) c := by
  unfold point
  rw [clear_add, linear_map (clear q) (clear_zero q) (clear_add q)]

@[simp] theorem put_at {n : Nat} (q : Fin n) (t : Bool) (v : Bits n) :
    put q t v q = t := by
  cases t <;> simp [put, scale, basisBit]

theorem put_if {n : Nat} (q : Fin n) (t : Bool) (v : Bits n) (i : Fin n) :
    put q t v i = if i = q then t else v i := by
  by_cases h : i = q
  · subst i
    simp
  · cases t <;> simp [put, clear, scale, basisBit, h]

@[simp] theorem clear_put {n : Nat} (q : Fin n) (t : Bool) (v : Bits n) :
    clear q (put q t v) = clear q v := by
  funext i
  by_cases hi : i = q <;> simp [clear, put_if, hi]

theorem put_recovers {n : Nat} (q : Fin n) (v : Bits n) : put q (v q) v = v := by
  funext i
  by_cases hi : i = q
  · subst i
    simp
  · simp [put_if, hi]

theorem put_congr_clear {n : Nat} (q : Fin n) (t : Bool) {v w : Bits n}
    (h : clear q v = clear q w) : put q t v = put q t w := by
  unfold put
  rw [h]

/-- If the target unit is outside the span, erasing that bit is injective on
the old support: the only removed direction is not an old linear combination. -/
theorem clear_independent {n r : Nat} (q : Fin n) {cols : Fin r → Bits n}
    (h : Independent cols) (outside : ¬ ∃ c, linear cols c = basisBit q) :
    Independent (fun i => clear q (cols i)) := by
  intro c hc
  have hm := linear_map (clear q) (clear_zero q) (clear_add q) cols c
  have hcz := hm.trans hc
  have recovers := put_recovers q (linear cols c)
  unfold put at recovers
  rw [hcz, zero_add] at recovers
  cases hb : linear cols c q
  · rw [hb, scale] at recovers
    exact h c recovers.symm
  · rw [hb, scale] at recovers
    exact False.elim (outside ⟨c, recovers.symm⟩)

def growCols {n r : Nat} (q : Fin n) (cols : Fin r → Bits n) : Fin (r + 1) → Bits n :=
  append (fun i => clear q (cols i)) (basisBit q)

theorem grow_independent {n r : Nat} (q : Fin n) {cols : Fin r → Bits n}
    (h : Independent cols) (outside : ¬ ∃ c, linear cols c = basisBit q) :
    Independent (growCols q cols) := by
  intro c hc
  let old : Bits r := fun i => c i.castSucc
  let t := c (Fin.last r)
  have hs : append old t = c := append_split c
  have hp := linear_map (clear q) (clear_zero q) (clear_add q) cols old
  rw [← hs, growCols, linear_append, ← hp] at hc
  have hq := congrFun hc q
  have htz : t = false := by
    change (clear q (linear cols old) q ^^ scale t (basisBit q) q) = false at hq
    cases ht : t <;> simp [ht, scale, basisBit] at hq ⊢
  simp [htz, scale] at hc
  rw [hp] at hc
  have ho := clear_independent q h outside old hc
  rw [← hs, ho, htz]
  funext i
  refine Fin.lastCases ?_ (fun j => ?_) i <;> simp

theorem grow_point {n r : Nat} (q : Fin n) (offset : Bits n) (cols : Fin r → Bits n)
    (old : Bits r) (t : Bool) :
    point (clear q offset) (growCols q cols) (append old t) =
      put q t (point offset cols old) := by
  unfold growCols point
  rw [linear_append, ← linear_map (clear q) (clear_zero q) (clear_add q), ← add_assoc]
  unfold put
  rw [clear_add]

def growPhase {n r : Nat} (q : Fin n) (offset : Bits n) (cols : Fin r → Bits n)
    (phase : Bits r → Bool) (c : Bits (r + 1)) : Bool :=
  let old : Bits r := fun i => c i.castSucc
  phase old ^^ (point offset cols old q && c (Fin.last r))

theorem grow_phase_signed {n r : Nat} (q : Fin n) (offset : Bits n) (cols : Fin r → Bits n)
    (phase : Bits r → Bool) (old : Bits r) (t : Bool) :
    sign (growPhase q offset cols phase (append old t)) =
      sign (phase old) * sign (point offset cols old q && t) := by
  simp only [growPhase, append_old, append_new, sign_xor]


private theorem clear_point_unique {n r : Nat} (q : Fin n) {cols : Fin r → Bits n}
    (h : Independent cols) (outside : ¬ ∃ c, linear cols c = basisBit q)
    (offset : Bits n) {a b : Bits r}
    (hab : clear q (point offset cols a) = clear q (point offset cols b)) : a = b := by
  simp only [clear_point] at hab
  exact point_unique (clear_independent q h outside) (clear q offset) hab

noncomputable def hadNumerator {n r : Nat} (q : Fin n) (offset : Bits n)
    (cols : Fin r → Bits n) (phase : Bits r → Bool) (x : Bits n) : Int :=
  selected offset cols phase (put q false x) +
    sign (x q) * selected offset cols phase (put q true x)

/-- Rank-increasing H agrees with the full pointwise pair action. Both sides
use the extra factor sqrt(2) in the new common amplitude denominator. -/
theorem grow_transition {n r : Nat} (q : Fin n) {cols : Fin r → Bits n}
    (h : Independent cols) (outside : ¬ ∃ c, linear cols c = basisBit q)
    (offset : Bits n) (phase : Bits r → Bool) (x : Bits n) :
    selected (clear q offset) (growCols q cols) (growPhase q offset cols phase) x =
      hadNumerator q offset cols phase x := by
  classical
  by_cases hx : ∃ c, clear q (point offset cols c) = clear q x
  · obtain ⟨c, hc⟩ := hx
    have hxNew : point (clear q offset) (growCols q cols) (append c (x q)) = x := by
      rw [grow_point, put_congr_clear q (x q) hc, put_recovers]
    have hold : put q (point offset cols c q) x = point offset cols c := by
      rw [put_congr_clear q (point offset cols c q) hc.symm, put_recovers]
    have hnot (bit : Bool) (hne : bit ≠ point offset cols c q) :
        ¬ ∃ d, point offset cols d = put q bit x := by
      intro ⟨d, hd⟩
      have hclear := congrArg (clear q) hd
      rw [clear_put, ← hc] at hclear
      have hdc := clear_point_unique q h outside offset hclear
      rw [hdc] at hd
      have hbit := congrFun hd q
      rw [put_at] at hbit
      exact hne hbit.symm
    have hg := selected_on_support (grow_independent q h outside) (clear q offset)
      (growPhase q offset cols phase) (append c (x q))
    rw [hxNew, grow_phase_signed] at hg
    rw [hg]
    unfold hadNumerator
    cases hb : point offset cols c q
    · rw [hb] at hold
      have hno := hnot true (by simp [hb])
      rw [hold, selected_on_support h, selected_outside_support _ _ _ _ hno]
      simp [sign]
    · rw [hb] at hold
      have hno := hnot false (by simp [hb])
      rw [hold, selected_on_support h, selected_outside_support _ _ _ _ hno]
      simp [Int.mul_comm]
  · have hno (bit : Bool) : ¬ ∃ c, point offset cols c = put q bit x := by
      intro ⟨c, hc⟩
      apply hx
      exact ⟨c, (congrArg (clear q) hc).trans (clear_put q bit x)⟩
    have hnewNo : ¬ ∃ c, point (clear q offset) (growCols q cols) c = x := by
      intro ⟨c, hc⟩
      rw [← append_split c, grow_point] at hc
      apply hx
      exact ⟨_, (clear_put q _ _).symm.trans (congrArg (clear q) hc)⟩
    unfold hadNumerator
    rw [selected_outside_support _ _ _ _ hnewNo,
      selected_outside_support _ _ _ _ (hno false), selected_outside_support _ _ _ _ (hno true)]
    simp

def project {n m : Nat} (wires : Fin m → Fin n) (v : Bits n) : Bits m :=
  fun i => v (wires i)

theorem project_point {n m r : Nat} (wires : Fin m → Fin n) (offset : Bits n)
    (cols : Fin r → Bits n) (c : Bits r) :
    project wires (point offset cols c) =
      point (project wires offset) (fun i => project wires (cols i)) c := by
  have h := linear_map (project wires) (by rfl) (fun _ _ => rfl) cols c
  change add (project wires offset) (project wires (linear cols c)) =
    add (project wires offset) (linear (fun i => project wires (cols i)) c)
  rw [h]

/-- Translation by one witness identifies a fiber with the linear kernel. -/
theorem fiber_translation {n r : Nat} (offset : Bits n) (cols : Fin r → Bits n)
    (witness c : Bits r) :
    point offset cols c = point offset cols witness ↔
      linear cols (add witness c) = zero n := by
  rw [linear_xor, add_eq_zero_iff, eq_comm (a := linear cols witness)]
  exact ⟨add_cancel_left, fun h => congrArg (add offset) h⟩

theorem translation_involutive {n : Nat} (witness c : Bits n) :
    add witness (add witness c) = c := by rw [← add_assoc, add_self, zero_add]

/-- A supplied independent basis spanning the kernel gives an exact duplicate-free
enumeration of any witnessed fiber. No count of the kernel is assumed. -/
theorem fiber_count_from_kernel_basis {n r k : Nat} (offset : Bits n)
    (cols : Fin r → Bits n) {kernelCols : Fin k → Bits r} (h : Independent kernelCols)
    (kernel_exact : ∀ c, linear cols c = zero n ↔ ∃ u, linear kernelCols u = c)
    (witness : Bits r) :
    let fiber := supportList witness kernelCols
    fiber.Nodup ∧ fiber.length = 2 ^ k ∧
      ∀ c, c ∈ fiber ↔ point offset cols c = point offset cols witness := by
  refine ⟨(support_list_exact h witness).1, (support_list_exact h witness).2.1, ?_⟩
  intro c
  rw [(support_list_exact h witness).2.2, fiber_translation, kernel_exact]
  constructor
  · intro ⟨u, hu⟩
    exact ⟨u, by rw [← hu, point, translation_involutive]⟩
  · intro ⟨u, hu⟩
    exact ⟨u, by rw [point, hu, translation_involutive]⟩


private theorem finite_word_bijection_dimension {a b : Nat} (f : Bits a → Bits b)
    (hi : Function.Injective f) (hs : Function.Surjective f) : a = b := by
  have hp : ((coefficients a).map f).Perm (coefficients b) := by
    apply (List.perm_ext_iff_of_nodup
      (nodup_map hi (coefficients_nodup a)) (coefficients_nodup b)).mpr
    intro y
    constructor
    · intro _
      exact coefficients_complete y
    · intro _
      obtain ⟨x, e⟩ := hs y
      exact List.mem_map.mpr ⟨x, coefficients_complete x, e⟩
  have hlen := hp.length_eq
  simp only [List.length_map, coefficients_length] at hlen
  apply Nat.le_antisymm
  · by_cases h : a ≤ b
    · exact h
    · have hlt : b < a := by omega
      have := Nat.pow_lt_pow_right (by decide : 1 < 2) hlt
      omega
  · by_cases h : b ≤ a
    · exact h
    · have hlt : a < b := by omega
      have := Nat.pow_lt_pow_right (by decide : 1 < 2) hlt
      omega

/-- Rank-nullity from supplied independent bases whose spans are the image and
kernel, respectively. The proof constructs a bijection by choosing lifts of
image coordinates and adding kernel vectors, then counts Bool words. -/
theorem rank_nullity_from_bases {n r s k : Nat} (cols : Fin r → Bits n)
    {imageCols : Fin s → Bits n} {kernelCols : Fin k → Bits r}
    (hi : Independent imageCols) (hk : Independent kernelCols)
    (image_exact : ∀ y, (∃ c, linear cols c = y) ↔ ∃ v, linear imageCols v = y)
    (kernel_exact : ∀ c, linear cols c = zero n ↔ ∃ u, linear kernelCols u = c) :
    r = s + k := by
  classical
  let lift : Bits s → Bits r := fun v =>
    Classical.choose ((image_exact (linear imageCols v)).mpr ⟨v, rfl⟩)
  have hlift (v : Bits s) : linear cols (lift v) = linear imageCols v :=
    Classical.choose_spec ((image_exact (linear imageCols v)).mpr ⟨v, rfl⟩)
  let left : Bits (s + k) → Bits s := fun x i => x (Fin.castAdd k i)
  let right : Bits (s + k) → Bits k := fun x i => x (Fin.natAdd s i)
  let assemble : Bits (s + k) → Bits r := fun a =>
    add (lift (left a)) (linear kernelCols (right a))
  have ha (a : Bits (s + k)) : linear cols (assemble a) = linear imageCols (left a) := by
    change linear cols (add (lift (left a)) (linear kernelCols (right a))) = _
    have hz : linear cols (linear kernelCols (right a)) = zero n :=
      (kernel_exact _).mpr ⟨right a, rfl⟩
    rw [linear_xor, hlift, hz, add_zero]
  have hinj : Function.Injective assemble := by
    intro a b hab
    have hmap := congrArg (linear cols) hab
    rw [ha a, ha b] at hmap
    have hleft := independent_unique hi hmap
    change add (lift (left a)) (linear kernelCols (right a)) =
      add (lift (left b)) (linear kernelCols (right b)) at hab
    rw [hleft] at hab
    have hright := independent_unique hk (add_cancel_left hab)
    funext j
    refine Fin.addCases (fun i => ?_) (fun i => ?_) j
    · exact congrFun hleft i
    · exact congrFun hright i
  have hsurj : Function.Surjective assemble := by
    intro c
    obtain ⟨v, hv⟩ := (image_exact (linear cols c)).mp ⟨c, rfl⟩
    have hk0 : linear cols (add (lift v) c) = zero n := by
      rw [linear_xor, hlift, hv, add_self]
    obtain ⟨u, hu⟩ := (kernel_exact _).mp hk0
    let a : Bits (s + k) := Fin.addCases v u
    have hleft : left a = v := by funext i; exact Fin.addCases_left i
    have hright : right a = u := by funext i; exact Fin.addCases_right i
    refine ⟨a, ?_⟩
    change add (lift (left a)) (linear kernelCols (right a)) = c
    rw [hleft, hright, hu, translation_involutive]
  exact (finite_word_bijection_dimension assemble hinj hsurj).symm

/-- An attainable projected outcome has an exact fiber with 2^(r-s) members.
Each member has squared weight 1/2^r, so the aggregate is 1/2^s. Image and
kernel bases must be supplied with independent-column and span proofs. -/
theorem projected_marginal_from_bases {n m r s k : Nat} (wires : Fin m → Fin n)
    (offset : Bits n) (cols : Fin r → Bits n)
    {imageCols : Fin s → Bits m} {kernelCols : Fin k → Bits r}
    (hi : Independent imageCols) (hk : Independent kernelCols)
    (image_exact : ∀ y, (∃ c, linear (fun i => project wires (cols i)) c = y) ↔
      ∃ v, linear imageCols v = y)
    (kernel_exact : ∀ c, linear (fun i => project wires (cols i)) c = zero m ↔
      ∃ u, linear kernelCols u = c)
    (witness : Bits r) :
    let fiber := supportList witness kernelCols
    fiber.Nodup ∧ fiber.length = 2 ^ (r - s) ∧ fiber.length * 2 ^ s = 2 ^ r ∧
      ∀ c, c ∈ fiber ↔ project wires (point offset cols c) =
        project wires (point offset cols witness) := by
  have hdim := rank_nullity_from_bases (fun i => project wires (cols i)) hi hk
    image_exact kernel_exact
  have hf := fiber_count_from_kernel_basis (project wires offset)
    (fun i => project wires (cols i)) hk kernel_exact witness
  refine ⟨hf.1, ?_, ?_, ?_⟩
  · rw [hf.2.1, show r - s = k by omega]
  · rw [hf.2.1, hdim, Nat.pow_add, Nat.mul_comm]
  · intro c
    rw [project_point, project_point]
    exact hf.2.2 c

/-- Each coefficient in the projected fiber contributes exactly one unit of
squared integer mass; the common denominator is handled by rank-nullity. -/
theorem fiber_signed_mass {n r : Nat} {cols : Fin r → Bits n}
    (h : Independent cols) (offset : Bits n) (phase : Bits r → Bool) (fiber : List (Bits r)) :
    (fiber.map (fun c => selected offset cols phase (point offset cols c) *
      selected offset cols phase (point offset cols c))).sum = Int.ofNat fiber.length := by
  simp only [selected_on_support h, signed_square_sum]

#print axioms zero_apply
#print axioms add_apply
#print axioms add_zero
#print axioms zero_add
#print axioms add_self
#print axioms add_comm
#print axioms add_assoc
#print axioms add_interchange
#print axioms add_eq_zero_iff
#print axioms add_cancel_left
#print axioms scale_xor
#print axioms append_old
#print axioms append_new
#print axioms append_split
#print axioms linear_xor
#print axioms linear_zero
#print axioms linear_map
#print axioms linear_append
#print axioms independent_unique
#print axioms empty_independent
#print axioms point_unique
#print axioms sign_sq
#print axioms sign_xor
#print axioms selected_on_support
#print axioms selected_outside_support
#print axioms coefficients_length
#print axioms coefficients_complete
#print axioms coefficients_nodup
#print axioms support_list_exact
#print axioms normalized_signed_mass
#print axioms selected_reindex
#print axioms x_transition
#print axioms z_transition
#print axioms cx_add
#print axioms cx_zero
#print axioms cx_involutive
#print axioms cx_independent
#print axioms cx_transition
#print axioms clear_at
#print axioms clear_zero
#print axioms clear_add
#print axioms clear_point
#print axioms put_at
#print axioms put_if
#print axioms clear_put
#print axioms put_recovers
#print axioms put_congr_clear
#print axioms clear_independent
#print axioms grow_independent
#print axioms grow_point
#print axioms grow_phase_signed
#print axioms grow_transition
#print axioms project_point
#print axioms fiber_translation
#print axioms translation_involutive
#print axioms fiber_count_from_kernel_basis
#print axioms rank_nullity_from_bases
#print axioms projected_marginal_from_bases
#print axioms fiber_signed_mass

end SharkByte.AffineFoundations
