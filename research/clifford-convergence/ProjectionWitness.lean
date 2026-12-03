import TerminalWitness

/-!
A finite rank witness checker and ordered projected-marginal model. The
indices and packed coefficients are typed, not decoded from external bytes.
-/

namespace SharkByte.ProjectionWitness
open SharkByte.AffineFoundations SharkByte.TerminalWitness

/-- A typed projection witness. The coefficient for a selected column is
materialized here; it is implicit in the compact Python witness. -/
structure RankWitness (m r s : Nat) where
  selectedIndex : Fin s → Fin r
  dual : Fin s → BitVec m
  recompose : Fin r → BitVec s

def imageCols {m r s : Nat} (cols : Fin r → Bits m) (w : RankWitness m r s) :
    Fin s → Bits m := fun i => cols (w.selectedIndex i)

def rankCheck {m r s : Nat} (cols : Fin r → Bits m) (w : RankWitness m r s) : Bool :=
  decide (s ≤ r ∧ s ≤ m) &&
    every s (fun i => every s (fun j =>
      if i.val < j.val then decide ((w.selectedIndex i).val < (w.selectedIndex j).val)
      else true)) &&
    every s (fun i => every s (fun j =>
      dot (unpack (w.dual i)) (imageCols cols w j) == decide (j = i))) &&
    every r (fun i => same (linear (imageCols cols w) (unpack (w.recompose i))) (cols i))

theorem dot_linear_identity {m s : Nat} (cols : Fin s → Bits m) (row : Bits m)
    (i : Fin s) (h : ∀ j, dot row (cols j) = decide (j = i)) (c : Bits s) :
    dot row (linear cols c) = c i := by
  induction s with
  | zero => exact Fin.elim0 i
  | succ s ih =>
    revert h
    refine Fin.lastCases ?_ (fun k => ?_) i
    · intro h
      have hprev : ∀ j : Fin s, dot row (cols j.castSucc) = false := by
        intro j
        have hn : j.castSucc ≠ Fin.last s := by
          intro hh
          have hv := congrArg Fin.val hh
          change j.val = s at hv
          exact (Nat.ne_of_lt j.isLt) hv
        simp [h, hn]
      simp only [linear, dot_add]
      rw [dot_annihilates_span _ _ hprev]
      cases c (Fin.last s) <;> simp [scale, dot_zero, h]
    · intro h
      have hprev : ∀ j : Fin s, dot row (cols j.castSucc) = decide (j = k) := by
        intro j
        rw [h]
        simp [Fin.castSucc_inj]
      have hn : Fin.last s ≠ k.castSucc := by
        intro hh
        have hv := congrArg Fin.val hh
        change s = k.val at hv
        exact (Nat.ne_of_lt k.isLt) hv.symm
      simp only [linear, dot_add]
      rw [ih (fun j => cols j.castSucc) k hprev (fun j => c j.castSucc)]
      cases c (Fin.last s) <;> simp [scale, dot_zero, h, hn]

theorem dual_identity_independent {m s : Nat} (cols : Fin s → Bits m)
    (rows : Fin s → Bits m) (h : ∀ i j, dot (rows i) (cols j) = decide (j = i)) :
    Independent cols := by
  intro c hc
  funext i
  rw [← dot_linear_identity cols (rows i) i (h i) c, hc, dot_zero, zero_apply]

/-- Selecting one coefficient obtains exactly its original column. -/
theorem linear_basis_unit {m r : Nat} (cols : Fin r → Bits m) (i : Fin r) :
    linear cols (basisBit i) = cols i := by
  induction r with
  | zero => exact Fin.elim0 i
  | succ r ih =>
    refine Fin.lastCases ?_ (fun j => ?_) i
    · have hz : (fun j : Fin r => basisBit (Fin.last r) j.castSucc) = zero r := by
        funext j
        have hn : j.castSucc ≠ Fin.last r := by
          intro hh
          have h := congrArg Fin.val hh
          change j.val = r at h
          exact (Nat.ne_of_lt j.isLt) h
        simp [basisBit, hn]
      simp only [linear, hz, linear_zero]
      simp [basisBit, scale]
    · have hp : (fun i : Fin r => basisBit j.castSucc i.castSucc) = basisBit j := by
        funext i
        simp [basisBit, Fin.castSucc_inj]
      have hn : Fin.last r ≠ j.castSucc := by
        intro hh
        have h := congrArg Fin.val hh
        change r = j.val at h
        exact (Nat.ne_of_lt j.isLt) h.symm
      simp only [linear, hp, ih]
      simp [basisBit, scale, hn]

theorem rankCheck_sound {m r s : Nat} (cols : Fin r → Bits m) (w : RankWitness m r s)
    (h : rankCheck cols w = true) :
    (s ≤ r ∧ s ≤ m) ∧
    (∀ i j, i.val < j.val → (w.selectedIndex i).val < (w.selectedIndex j).val) ∧
    Independent (imageCols cols w) ∧
    (∀ i, linear (imageCols cols w) (unpack (w.recompose i)) = cols i) ∧
    ∀ y, (∃ c, linear cols c = y) ↔ ∃ d, linear (imageCols cols w) d = y := by
  simp only [rankCheck, Bool.and_eq_true_iff, decide_eq_true_eq] at h
  have hsorted : ∀ i j, i.val < j.val → (w.selectedIndex i).val < (w.selectedIndex j).val := by
    intro i j hij
    simpa [hij] using every_true.mp (every_true.mp h.1.1.2 i) j
  have hdual : ∀ i j, dot (unpack (w.dual i)) (imageCols cols w j) = decide (j = i) := by
    intro i j
    exact beq_iff_eq.mp (every_true.mp (every_true.mp h.1.2 i) j)
  have hrec (i) : linear (imageCols cols w) (unpack (w.recompose i)) = cols i :=
    same_true.mp (every_true.mp h.2 i)
  refine ⟨h.1.1.1, hsorted, dual_identity_independent _ _ hdual, hrec, ?_⟩
  intro y
  constructor
  · intro ⟨c, hc⟩
    refine ⟨linear (fun i => unpack (w.recompose i)) c, ?_⟩
    rw [linear_map (linear (imageCols cols w)) (linear_zero _) (linear_xor _)]
    simpa only [hrec] using hc
  · intro ⟨d, hd⟩
    refine ⟨linear (fun i => basisBit (w.selectedIndex i)) d, ?_⟩
    rw [linear_map (linear cols) (linear_zero _) (linear_xor _)]
    simp only [linear_basis_unit]
    exact hd


private theorem dot_zero_left {m : Nat} (v : Bits m) : dot (zero m) v = false := by
  induction m with
  | zero => rfl
  | succ m ih =>
    simp only [dot, zero_apply, Bool.false_and, Bool.xor_false]
    exact ih _

theorem dot_basis_unit {m : Nat} (v : Bits m) (i : Fin m) :
    dot (basisBit i) v = v i := by
  induction m with
  | zero => exact Fin.elim0 i
  | succ m ih =>
    refine Fin.lastCases ?_ (fun j => ?_) i
    · have hz : (fun j : Fin m => basisBit (Fin.last m) j.castSucc) = zero m := by
        funext j
        have hn : j.castSucc ≠ Fin.last m := by
          intro hh
          have h := congrArg Fin.val hh
          change j.val = m at h
          exact (Nat.ne_of_lt j.isLt) h
        simp [basisBit, hn]
      simp only [dot, hz, dot_zero_left]
      simp [basisBit]
    · have hp : (fun i : Fin m => basisBit j.castSucc i.castSucc) = basisBit j := by
        funext i
        simp [basisBit, Fin.castSucc_inj]
      have hn : Fin.last m ≠ j.castSucc := by
        intro hh
        have h := congrArg Fin.val hh
        change m = j.val at h
        exact (Nat.ne_of_lt j.isLt) h.symm
      simp only [dot, hp, ih]
      simp [basisBit, hn]

theorem unit_expansion {m : Nat} (v : Bits m) :
    linear (fun i => basisBit i) v = v := by
  funext i
  have hdot : ∀ j : Fin m, dot (basisBit i) (basisBit j) = decide (j = i) := by
    intro j
    rw [dot_basis_unit]
    simp [basisBit, eq_comm]
  simpa only [dot_basis_unit] using dot_linear_identity (fun j => basisBit j) (basisBit i) i hdot v

/-- A typed checked view of the complement of the selected indices. In the
compact format the complement is found by a scan over the input indices. -/
structure Complement (r s t : Nat) where
  freeIndex : Fin t → Fin r
  location : Fin r → Sum (Fin s) (Fin t)

def indexFrom {r s t : Nat} (chosen : Fin s → Fin r) (p : Complement r s t) :
    Sum (Fin s) (Fin t) → Fin r
  | .inl i => chosen i
  | .inr j => p.freeIndex j

def partitionCheck {r s t : Nat} (chosen : Fin s → Fin r) (p : Complement r s t) : Bool :=
  every r (fun i => decide (indexFrom chosen p (p.location i) = i)) &&
  every s (fun i => decide (p.location (chosen i) = .inl i)) &&
  every t (fun j => decide (p.location (p.freeIndex j) = .inr j))

def PartitionCorrect {r s t : Nat} (chosen : Fin s → Fin r) (p : Complement r s t) : Prop :=
  (∀ i, indexFrom chosen p (p.location i) = i) ∧
  (∀ i, p.location (chosen i) = .inl i) ∧
  (∀ j, p.location (p.freeIndex j) = .inr j)

theorem partitionCheck_sound {r s t : Nat} (chosen : Fin s → Fin r) (p : Complement r s t)
    (h : partitionCheck chosen p = true) : PartitionCorrect chosen p := by
  simp only [partitionCheck, Bool.and_eq_true_iff, every_true, decide_eq_true_eq] at h
  exact ⟨h.1.1, h.1.2, h.2⟩

def liftSelected {r s t : Nat} (p : Complement r s t) (v : Bits s) : Bits r :=
  fun i => match p.location i with
    | .inl k => v k
    | .inr _ => false

def freePart {r s t : Nat} (p : Complement r s t) (v : Bits r) : Bits t :=
  fun j => v (p.freeIndex j)

private theorem lift_zero {r s t : Nat} (p : Complement r s t) :
    liftSelected p (zero s) = zero r := by
  funext i
  unfold liftSelected
  cases p.location i <;> rfl

private theorem lift_xor {r s t : Nat} (p : Complement r s t) (a b : Bits s) :
    liftSelected p (add a b) = add (liftSelected p a) (liftSelected p b) := by
  funext i
  simp only [liftSelected, add_apply]
  cases p.location i <;> rfl

theorem lift_unit {r s t : Nat} {chosen : Fin s → Fin r} {p : Complement r s t}
    (hp : PartitionCorrect chosen p) (k : Fin s) :
    liftSelected p (basisBit k) = basisBit (chosen k) := by
  funext i
  cases hc : p.location i with
  | inl j =>
    have hi := hp.1 i
    rw [hc] at hi
    change chosen j = i at hi
    simp only [liftSelected, hc, basisBit]
    have he : j = k ↔ i = chosen k := by
      constructor
      · intro hjk
        exact hi.symm.trans (congrArg chosen hjk)
      · intro h
        have hloc := congrArg p.location h
        rw [hc, hp.2.1 k] at hloc
        exact Sum.inl.inj hloc
    by_cases h : j = k
    · simp [h, he.mp h]
    · have hn : i ≠ chosen k := fun h' => h (he.mpr h')
      simp [h, hn]
  | inr j =>
    have hn : i ≠ chosen k := by
      intro h
      have hloc := congrArg p.location h
      rw [hc, hp.2.1 k] at hloc
      contradiction
    simp [liftSelected, hc, basisBit, hn]

theorem lift_projects_to_image {m r s t : Nat} (cols : Fin r → Bits m)
    (w : RankWitness m r s) {p : Complement r s t} (hp : PartitionCorrect w.selectedIndex p)
    (d : Bits s) :
    linear cols (liftSelected p d) = linear (imageCols cols w) d := by
  calc
    _ = linear cols (liftSelected p (linear (fun i => basisBit i) d)) := by rw [unit_expansion]
    _ = linear cols (linear (fun i => liftSelected p (basisBit i)) d) := by
      rw [linear_map (liftSelected p) (lift_zero p) (lift_xor p)]
    _ = _ := by
      rw [linear_map (linear cols) (linear_zero cols) (linear_xor cols)]
      simp only [lift_unit hp, linear_basis_unit]
      rfl

def kernelCols {m r s t : Nat} (w : RankWitness m r s) (p : Complement r s t) :
    Fin t → Bits r := fun j =>
  add (basisBit (p.freeIndex j)) (liftSelected p (unpack (w.recompose (p.freeIndex j))))

private theorem free_kernel_unit {m r s t : Nat} (w : RankWitness m r s)
    {p : Complement r s t} (hp : PartitionCorrect w.selectedIndex p) (j : Fin t) :
    freePart p (kernelCols w p j) = basisBit j := by
  funext i
  have hiff : p.freeIndex i = p.freeIndex j ↔ i = j := by
    constructor
    · intro h
      have hh := congrArg p.location h
      rw [hp.2.2 i, hp.2.2 j] at hh
      exact Sum.inr.inj hh
    · exact congrArg p.freeIndex
  simp [freePart, kernelCols, liftSelected, hp.2.2, basisBit, hiff]

theorem free_kernel_exact {m r s t : Nat} (w : RankWitness m r s)
    {p : Complement r s t} (hp : PartitionCorrect w.selectedIndex p) (d : Bits t) :
    freePart p (linear (kernelCols w p) d) = d := by
  rw [linear_map (freePart p) (by rfl) (fun _ _ => rfl)]
  simp only [free_kernel_unit w hp, unit_expansion]

theorem kernel_independent {m r s t : Nat} (w : RankWitness m r s)
    {p : Complement r s t} (hp : PartitionCorrect w.selectedIndex p) :
    Independent (kernelCols w p) := by
  intro d hd
  have e := congrArg (freePart p) hd
  rw [free_kernel_exact w hp] at e
  exact e

/-- The checker derives the actual kernel by one correction per free
coordinate. It does not take kernel independence or spanning as axioms. -/
theorem derived_kernel_exact {m r s t : Nat} (cols : Fin r → Bits m) (w : RankWitness m r s)
    {p : Complement r s t}
    (hr : rankCheck cols w = true) (hp : PartitionCorrect w.selectedIndex p) :
    ∀ c, linear cols c = zero m ↔ ∃ d, linear (kernelCols w p) d = c := by
  have hdata := rankCheck_sound cols w hr
  have hcol (j : Fin t) : linear cols (kernelCols w p j) = zero m := by
    simp only [kernelCols, linear_xor, linear_basis_unit, lift_projects_to_image cols w hp,
      hdata.2.2.2.1, add_self]
  have hker (d : Bits t) : linear cols (linear (kernelCols w p) d) = zero m := by
    rw [linear_map (linear cols) (linear_zero cols) (linear_xor cols)]
    simp only [hcol]
    exact (linear_map (fun _ : Bits m => zero m) rfl
      (fun _ _ => (zero_add _).symm) (fun _ : Fin t => zero m) d).symm
  intro c
  constructor
  · intro hc
    let d := freePart p c
    let rest := add c (linear (kernelCols w p) d)
    have hrest : linear cols rest = zero m := by
      simp only [rest, linear_xor, hc, hker, add_self]
    have hfree : freePart p rest = zero t := by
      change add (freePart p c) (freePart p (linear (kernelCols w p) d)) = zero t
      rw [free_kernel_exact w hp]
      exact add_self d
    let chosenPart : Bits s := fun i => rest (w.selectedIndex i)
    have hlift : rest = liftSelected p chosenPart := by
      funext i
      have hi := hp.1 i
      cases hloc : p.location i with
      | inl j =>
        rw [hloc] at hi
        change w.selectedIndex j = i at hi
        simp [liftSelected, hloc, chosenPart, hi]
      | inr j =>
        rw [hloc] at hi
        change p.freeIndex j = i at hi
        have hbit := congrFun hfree j
        change rest (p.freeIndex j) = false at hbit
        simpa [liftSelected, hloc, hi] using hbit
    have hpart : chosenPart = zero s := by
      apply hdata.2.2.1
      rw [hlift, lift_projects_to_image cols w hp] at hrest
      exact hrest
    have hz : rest = zero r := by rw [hlift, hpart, lift_zero]
    exact ⟨d, (add_eq_zero_iff.mp hz).symm⟩
  · rintro ⟨d, hd⟩
    rw [← hd, hker]


inductive OutcomeWitness (m r : Nat)
  | coordinate (value : BitVec r)
  | separator (value : BitVec m)

structure MarginalClaim (m r : Nat) where
  numerator : Nat
  denominatorPower : Nat
  witness : OutcomeWitness m r

def WireOrderCorrect {n m : Nat} (wires : Fin m → Fin n) : Prop :=
  Function.Injective wires

def wiresCheck {n m : Nat} (wires : Fin m → Fin n) : Bool :=
  every m (fun i => every m (fun j => if i = j then true else decide (wires i ≠ wires j)))

theorem wiresCheck_sound {n m : Nat} (wires : Fin m → Fin n)
    (h : wiresCheck wires = true) : WireOrderCorrect wires := by
  intro i j hv
  by_cases he : i = j
  · exact he
  · have hh := every_true.mp (every_true.mp h i) j
    simp [he, hv] at hh

/-- Tuple position i reads the wire specified at i; the outcome is interpreted
least-significant-bit first in that order. No sorting or set conversion. -/
def projectedCols {n m r : Nat} (s : State n r) (wires : Fin m → Fin n) :
    Fin r → Bits m := fun i => project wires (unpack (s.columns i))

def marginalClaimCheck {n m r : Nat} (s : State n r) (wires : Fin m → Fin n)
    (outcome : BitVec m) (imageRank : Nat) (c : MarginalClaim m r) : Bool :=
  match c.witness with
  | .coordinate z =>
    same (project wires (point (unpack s.offset) (fun i => unpack (s.columns i)) (unpack z)))
        (unpack outcome) &&
      (c.numerator == 1) && (c.denominatorPower == imageRank)
  | .separator row =>
    dot (unpack row) (add (project wires (unpack s.offset)) (unpack outcome)) &&
    every r (fun i => !dot (unpack row) (projectedCols s wires i)) &&
      (c.numerator == 0) && (c.denominatorPower == 0)

def checkMarginal {n m r p k : Nat} (s : State n r) (rows : Fin r → BitVec n)
    (wires : Fin m → Fin n) (outcome : BitVec m) (w : RankWitness m r p)
    (comp : Complement r p k) (c : MarginalClaim m r) : Bool :=
  decide (0 < n ∧ n ≤ 1000 ∧ r ≤ n ∧ m ≤ n ∧ k ≤ r) &&
    wiresCheck wires && independentCheck s rows && rankCheck (projectedCols s wires) w &&
    partitionCheck w.selectedIndex comp && marginalClaimCheck s wires outcome p c

def MarginalCorrect {n m r : Nat} (s : State n r) (wires : Fin m → Fin n)
    (outcome : BitVec m) (c : MarginalClaim m r) : Prop :=
  ∃ fiber : List (Bits r), fiber.Nodup ∧
    (∀ z, z ∈ fiber ↔
      project wires (point (unpack s.offset) (fun i => unpack (s.columns i)) z) =
        unpack outcome) ∧
    (fiber.map (fun z =>
      let num := selected (unpack s.offset) (fun i => unpack (s.columns i)) (phase s)
        (point (unpack s.offset) (fun i => unpack (s.columns i)) z)
      num * num)).sum = Int.ofNat fiber.length ∧
    fiber.length * 2 ^ c.denominatorPower = c.numerator * 2 ^ r

/-- The accepted typed rank, marginal and input-independence witnesses imply
the advertised exact dyadic probability for that ordered terminal query. -/
theorem checkMarginal_sound {n m r p k : Nat} (s : State n r) (rows : Fin r → BitVec n)
    (wires : Fin m → Fin n) (outcome : BitVec m) (w : RankWitness m r p)
    (comp : Complement r p k) (c : MarginalClaim m r)
    (h : checkMarginal s rows wires outcome w comp c = true) :
    (0 < n ∧ n ≤ 1000 ∧ r ≤ n ∧ m ≤ n ∧ k ≤ r) ∧
    WireOrderCorrect wires ∧ MarginalCorrect s wires outcome c := by
  simp only [checkMarginal, Bool.and_eq_true_iff, decide_eq_true_eq] at h
  rcases h with ⟨⟨⟨⟨⟨hb, hwires⟩, hind⟩, hrank⟩, hpart⟩, hclaim⟩
  refine ⟨hb, wiresCheck_sound wires hwires, ?_⟩
  let cols : Fin r → Bits n := fun i => unpack (s.columns i)
  let off := unpack s.offset
  have hi := independentCheck_sound s rows hind
  have hdata := rankCheck_sound (projectedCols s wires) w hrank
  have hp := partitionCheck_sound w.selectedIndex comp hpart
  unfold marginalClaimCheck at hclaim
  cases hc : c.witness with
  | coordinate z =>
    rw [hc] at hclaim
    simp only [Bool.and_eq_true_iff, beq_iff_eq] at hclaim
    have htarget : project wires (point off cols (unpack z)) = unpack outcome :=
      same_true.mp hclaim.1.1
    have hf := projected_marginal_from_bases wires off cols hdata.2.2.1
      (kernel_independent w hp) hdata.2.2.2.2
      (derived_kernel_exact (projectedCols s wires) w hrank hp) (unpack z)
    let fiber := supportList (unpack z) (kernelCols w comp)
    refine ⟨fiber, hf.1, ?_, fiber_signed_mass hi off (phase s) fiber, ?_⟩
    · intro v
      rw [hf.2.2.2 v, htarget]
    · rw [hclaim.1.2, hclaim.2, Nat.one_mul]
      exact hf.2.2.1
  | separator row =>
    rw [hc] at hclaim
    simp only [Bool.and_eq_true_iff, beq_iff_eq] at hclaim
    have hrows (i : Fin r) :
        dot (unpack row) (projectedCols s wires i) = false := by
      simpa using every_true.mp hclaim.1.1.2 i
    have hno := separator_excludes_span (unpack row) (projectedCols s wires)
      (add (project wires off) (unpack outcome)) hrows hclaim.1.1.1
    refine ⟨[], by simp, ?_, by rfl, ?_⟩
    · intro v
      simp only [List.not_mem_nil, false_iff]
      intro hv
      apply hno
      refine ⟨v, ?_⟩
      change project wires (point off cols v) = unpack outcome at hv
      rw [project_point] at hv
      have he := congrArg (add (project wires off)) hv
      change linear (fun i => project wires (unpack (s.columns i))) v = _
      simpa only [point, ← add_assoc, add_self, zero_add, cols]
        using he
    · rw [hclaim.1.2]
      simp


private def demoState : State 2 1 :=
  ⟨1#2, fun _ => 2#2, false, 0#1, fun _ => 0#1⟩

private def demoComp : Complement 1 1 0 :=
  ⟨Fin.elim0, fun _ => .inl 0⟩

private def demoRank (dual : BitVec 2) : RankWitness 2 1 1 :=
  ⟨fun _ => 0, fun _ => dual, fun _ => 1#1⟩

private def swappedWires : Fin 2 → Fin 2 := fun i => if i = 0 then 1 else 0

/-- Outcome 10 is reachable for the swapped query [wire 1, wire 0]. -/
theorem demo_swapped_order_accepted :
    checkMarginal demoState (fun _ => 2#2) swappedWires 2#2 (demoRank 1#2)
      demoComp ⟨1, 1, .coordinate 0#1⟩ = true := by decide

/-- The same wire set and outcome word are unreachable in order [wire 0, wire 1]. -/
theorem demo_natural_order_zero_accepted :
    checkMarginal demoState (fun _ => 2#2) id 2#2 (demoRank 2#2)
      demoComp ⟨0, 0, .separator 1#2⟩ = true := by decide

theorem demo_order_rebinding_rejected :
    checkMarginal demoState (fun _ => 2#2) id 2#2 (demoRank 2#2)
      demoComp ⟨1, 1, .coordinate 0#1⟩ = false := by decide

theorem demo_wrong_dual_rejected :
    checkMarginal demoState (fun _ => 2#2) swappedWires 2#2 (demoRank 2#2)
      demoComp ⟨1, 1, .coordinate 0#1⟩ = false := by decide

private def demoTwo : State 2 2 :=
  ⟨0#2, fun i => if i = 0 then 1#2 else 2#2, false, 0#2, fun _ => 0#2⟩

private def demoProjectedRank : RankWitness 1 2 1 :=
  ⟨fun _ => 0, fun _ => 1#1, fun i => if i = 0 then 1#1 else 0#1⟩

private def demoProjectedComp : Complement 2 1 1 :=
  ⟨fun _ => 1, fun i => if i = 0 then .inl 0 else .inr 0⟩

/-- This one-wire query has one free coefficient and two contributing points. -/
theorem demo_dependent_projection_accepted :
    checkMarginal demoTwo demoTwo.columns (fun _ => 0) 0#1 demoProjectedRank
      demoProjectedComp ⟨1, 1, .coordinate 0#2⟩ = true := by decide

theorem demo_forged_complement_rejected :
    checkMarginal demoTwo demoTwo.columns (fun _ => 0) 0#1 demoProjectedRank
      { demoProjectedComp with freeIndex := fun _ => 0 }
      ⟨1, 1, .coordinate 0#2⟩ = false := by decide

#print axioms dot_linear_identity
#print axioms dual_identity_independent
#print axioms linear_basis_unit
#print axioms rankCheck_sound
#print axioms dot_basis_unit
#print axioms unit_expansion
#print axioms partitionCheck_sound
#print axioms lift_unit
#print axioms lift_projects_to_image
#print axioms free_kernel_exact
#print axioms kernel_independent
#print axioms derived_kernel_exact
#print axioms wiresCheck_sound
#print axioms checkMarginal_sound
#print axioms demo_swapped_order_accepted
#print axioms demo_natural_order_zero_accepted
#print axioms demo_order_rebinding_rejected
#print axioms demo_wrong_dual_rejected
#print axioms demo_dependent_projection_accepted
#print axioms demo_forged_complement_rejected

end SharkByte.ProjectionWitness
