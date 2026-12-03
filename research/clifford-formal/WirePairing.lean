import ExactInteger

/-!
Standalone LSB-indexing model. The width bound is explicit for the finite
register partition. The indexed gate semantics are pure functions Nat → Int;
the local equivalence uses, but does not modify, the Phase 3 model.
-/
namespace SharkByte.CliffordWire

open SharkByte.ExactInteger

def mask (target : Nat) : Nat := 2 ^ target
def toggle (target i : Nat) : Nat := i ^^^ mask target
def lowRepresentative (target i : Nat) : Nat :=
  if i.testBit target then toggle target i else i

def lowBases (width target : Nat) : List Nat :=
  (List.range (2 ^ width)).filter (fun i => !i.testBit target)

def PairMember (target lo i : Nat) : Prop := i = lo ∨ i = toggle target lo

theorem mask_as_shift (target : Nat) : mask target = 1 <<< target := by
  simp [mask, Nat.shiftLeft_eq]

theorem toggle_target_bit (target i : Nat) :
    (toggle target i).testBit target = !i.testBit target := by
  simp only [toggle, mask, Nat.testBit_xor, Nat.testBit_two_pow_self]
  cases i.testBit target <;> rfl

theorem toggle_other_bit (target wire i : Nat) (different : target ≠ wire) :
    (toggle target i).testBit wire = i.testBit wire := by
  simp [toggle, mask, Nat.testBit_two_pow_of_ne different]

theorem toggle_involution (target i : Nat) : toggle target (toggle target i) = i := by
  simp [toggle, Nat.xor_assoc]

theorem toggle_injective (target i j : Nat) (same : toggle target i = toggle target j) :
    i = j := by
  have h := congrArg (toggle target) same
  simpa [toggle_involution] using h

theorem toggle_ne_self (target i : Nat) : toggle target i ≠ i := by
  intro h
  have b := congrArg (fun j => j.testBit target) h
  change (toggle target i).testBit target = i.testBit target at b
  rw [toggle_target_bit] at b
  cases x : i.testBit target <;> simp [x] at b

theorem toggle_lt_width (width target i : Nat)
    (valid : target < width) (inRange : i < 2 ^ width) :
    toggle target i < 2 ^ width := by
  exact Nat.xor_lt_two_pow inRange (Nat.pow_lt_pow_of_lt (by decide) valid)

theorem high_as_or (target lo : Nat) (low : lo.testBit target = false) :
    toggle target lo = lo ||| mask target := by
  apply Nat.eq_of_testBit_eq
  intro wire
  by_cases h : target = wire
  · subst wire
    simp only [toggle, mask, Nat.testBit_xor, Nat.testBit_or, Nat.testBit_two_pow_self, low] <;> rfl
  · simp [toggle, mask, Nat.testBit_two_pow_of_ne h]

theorem low_member_iff (width target i : Nat) :
    i ∈ lowBases width target ↔ i < 2 ^ width ∧ i.testBit target = false := by
  simp [lowBases]

theorem low_representative_bit (target i : Nat) :
    (lowRepresentative target i).testBit target = false := by
  cases h : i.testBit target <;> simp [lowRepresentative, h, toggle_target_bit]

theorem low_representative_bound (width target i : Nat)
    (valid : target < width) (inRange : i < 2 ^ width) :
    lowRepresentative target i < 2 ^ width := by
  cases h : i.testBit target
  · simpa [lowRepresentative, h] using inRange
  · simpa [lowRepresentative, h] using toggle_lt_width width target i valid inRange

theorem pair_member_representative (target lo i : Nat) (low : lo.testBit target = false)
    (hit : PairMember target lo i) : lowRepresentative target i = lo := by
  rcases hit with h | h
  · subst i
    simp [lowRepresentative, low]
  · subst i
    simp [lowRepresentative, toggle_target_bit, toggle_involution, low]

theorem pair_complete (width target i : Nat) (valid : target < width)
    (inRange : i < 2 ^ width) :
    ∃ lo ∈ lowBases width target, PairMember target lo i := by
  refine ⟨lowRepresentative target i, ?_, ?_⟩
  · exact (low_member_iff width target _).2
      ⟨low_representative_bound width target i valid inRange, low_representative_bit target i⟩
  · cases h : i.testBit target
    · left
      simp [lowRepresentative, h]
    · right
      simp [lowRepresentative, h, toggle_involution]

theorem pair_representatives_disjoint (width target lo₁ lo₂ i : Nat)
    (m₁ : lo₁ ∈ lowBases width target) (m₂ : lo₂ ∈ lowBases width target)
    (hit₁ : PairMember target lo₁ i) (hit₂ : PairMember target lo₂ i) :
    lo₁ = lo₂ := by
  have e₁ := pair_member_representative target lo₁ i ((low_member_iff width target lo₁).1 m₁).2 hit₁
  have e₂ := pair_member_representative target lo₂ i ((low_member_iff width target lo₂).1 m₂).2 hit₂
  exact e₁.symm.trans e₂

theorem pair_both_in_range (width target lo : Nat) (valid : target < width)
    (mem : lo ∈ lowBases width target) : lo < 2 ^ width ∧ toggle target lo < 2 ^ width := by
  have h := ((low_member_iff width target lo).1 mem).1
  exact ⟨h, toggle_lt_width width target lo valid h⟩

theorem pair_high_not_low (width target lo : Nat) (mem : lo ∈ lowBases width target) :
    toggle target lo ∉ lowBases width target := by
  intro hyp
  have h := ((low_member_iff width target lo).1 mem).2
  have t := ((low_member_iff width target _).1 hyp).2
  simp [toggle_target_bit, h] at t

theorem cx_control_preserved (target control lo : Nat) (distinct : target ≠ control) :
    (toggle target lo).testBit control = lo.testBit control :=
  toggle_other_bit target control lo distinct

abbrev Register := Nat → Int
def readPair (target : Nat) (s : Register) (lo : Nat) : Pair := (s lo, s (toggle target lo))
def xIndex (target : Nat) (s : Register) : Register := fun i => s (toggle target i)
def zIndex (target : Nat) (s : Register) : Register :=
  fun i => if i.testBit target then -(s i) else s i
def cxIndex (control target : Nat) (s : Register) : Register :=
  fun i => if i.testBit control then s (toggle target i) else s i
def hIndex (target : Nat) (s : Register) : Register :=
  fun i =>
    let lo := lowRepresentative target i
    if i.testBit target then s lo - s (toggle target lo)
    else s lo + s (toggle target lo)

theorem x_pair_refinement (target lo : Nat) (s : Register) :
    readPair target (xIndex target s) lo = xPair (readPair target s lo) := by
  simp [readPair, xIndex, xPair, toggle_involution]

theorem z_pair_refinement (target lo : Nat) (s : Register) (low : lo.testBit target = false) :
    readPair target (zIndex target s) lo = zPair (readPair target s lo) := by
  simp [readPair, zIndex, zPair, low, toggle_target_bit]

theorem cx_pair_refinement (control target lo : Nat) (s : Register)
    (distinct : target ≠ control) :
    readPair target (cxIndex control target s) lo =
      cxPair (lo.testBit control) (readPair target s lo) := by
  cases h : lo.testBit control <;> simp [readPair, cxIndex, cxPair, xPair,
    cx_control_preserved target control lo distinct, h, toggle_involution]

theorem h_pair_refinement (target lo : Nat) (s : Register) (low : lo.testBit target = false) :
    readPair target (hIndex target s) lo = hPair (readPair target s lo) := by
  simp [readPair, hIndex, hPair, low, lowRepresentative, toggle_target_bit, toggle_involution]

/-- Register energy measured by gathering its disjoint complete ordered pairs. -/
def gatheredEnergy (width target : Nat) (s : Register) : Int :=
  energy ((lowBases width target).map (readPair target s))

theorem energy_map_of_pair_scale (bases : List Nat) (read out : Nat → Pair) (k : Int)
    (scale : ∀ lo ∈ bases, pairEnergy (out lo) = k * pairEnergy (read lo)) :
    energy (bases.map out) = k * energy (bases.map read) := by
  induction bases with
  | nil => simp [energy]
  | cons lo rest ih =>
    have head := scale lo (by simp)
    have tail := ih (fun i hi => scale i (by simp [hi]))
    simp only [List.map_cons, energy, head, tail, Int.mul_add]

theorem x_gathered_energy (width target : Nat) (s : Register) :
    gatheredEnergy width target (xIndex target s) = gatheredEnergy width target s := by
  unfold gatheredEnergy
  simpa using energy_map_of_pair_scale (lowBases width target) (readPair target s)
    (readPair target (xIndex target s)) 1 (fun lo _ => by
      rw [x_pair_refinement, x_pair_energy, Int.one_mul])

theorem z_gathered_energy (width target : Nat) (s : Register) :
    gatheredEnergy width target (zIndex target s) = gatheredEnergy width target s := by
  unfold gatheredEnergy
  simpa using energy_map_of_pair_scale (lowBases width target) (readPair target s)
    (readPair target (zIndex target s)) 1 (fun lo m => by
      rw [z_pair_refinement target lo s ((low_member_iff width target lo).1 m).2,
          z_pair_energy, Int.one_mul])

theorem cx_gathered_energy (width control target : Nat) (s : Register)
    (distinct : target ≠ control) :
    gatheredEnergy width target (cxIndex control target s) = gatheredEnergy width target s := by
  unfold gatheredEnergy
  simpa using energy_map_of_pair_scale (lowBases width target) (readPair target s)
    (readPair target (cxIndex control target s)) 1 (fun lo _ => by
      rw [cx_pair_refinement control target lo s distinct, cx_pair_energy, Int.one_mul])

theorem h_gathered_energy (width target : Nat) (s : Register) :
    gatheredEnergy width target (hIndex target s) = 2 * gatheredEnergy width target s := by
  unfold gatheredEnergy
  exact energy_map_of_pair_scale (lowBases width target) (readPair target s)
    (readPair target (hIndex target s)) 2 (fun lo m => by
      rw [h_pair_refinement target lo s ((low_member_iff width target lo).1 m).2, h_pair_energy])

def pairIndices (target : Nat) (bases : List Nat) : List Nat :=
  bases.flatMap (fun lo => [lo, toggle target lo])

theorem pair_indices_mem (target i : Nat) (bases : List Nat) :
    i ∈ pairIndices target bases ↔ ∃ lo ∈ bases, PairMember target lo i := by
  simp [pairIndices, PairMember]

theorem pair_indices_unique (width target : Nat) (bases : List Nat)
    (subset : ∀ lo ∈ bases, lo ∈ lowBases width target) (nd : bases.Nodup) :
    (pairIndices target bases).Nodup := by
  induction bases with
  | nil => simp [pairIndices]
  | cons lo rest ih =>
    have ml := subset lo (by simp)
    have n := List.nodup_cons.mp nd
    have sub : ∀ i ∈ rest, i ∈ lowBases width target :=
      fun i m => subset i (List.mem_cons_of_mem _ m)
    have misses : ∀ i, PairMember target lo i → i ∉ pairIndices target rest := by
      intro i hit m
      obtain ⟨j, mj, other⟩ := (pair_indices_mem target i rest).1 m
      have eq := pair_representatives_disjoint width target lo j i ml (sub j mj) hit other
      exact n.1 (eq ▸ mj)
    have h₁ := misses lo (Or.inl rfl)
    have h₂ := misses (toggle target lo) (Or.inr rfl)
    simp only [pairIndices, List.flatMap_cons, List.cons_append, List.nil_append]
    apply List.nodup_cons.2
    constructor
    · simp only [List.mem_cons]
      exact fun h => h.elim (fun e => toggle_ne_self target lo e.symm) h₁
    · exact List.nodup_cons.2 ⟨h₂, ih sub n.2⟩

theorem nat_perm_cons_erase (x : Nat) (l : List Nat) (hx : x ∈ l) :
    l.Perm (x :: l.erase x) := by
  induction l with
  | nil => simp at hx
  | cons y ys ih =>
    by_cases eq : y = x
    · subst y
      simp
    · have hmem : x ∈ ys := (List.mem_cons.1 hx).resolve_left (Ne.symm eq)
      have p := (ih hmem).cons y
      simpa [List.erase_cons, eq] using p.trans (List.Perm.swap x y (ys.erase x))

theorem nodup_perm_from_membership (a b : List Nat) (ha : a.Nodup) (hb : b.Nodup)
    (mem : ∀ i, i ∈ a ↔ i ∈ b) : a.Perm b := by
  induction a generalizing b with
  | nil =>
    cases b with
    | nil => exact List.Perm.nil
    | cons h _ => exact False.elim (by simpa using (mem h).mpr (by simp))
  | cons h rest ih =>
    have hm : h ∈ b := (mem h).mp (by simp)
    have p := nat_perm_cons_erase h b hm
    have d := List.nodup_cons.mp (p.nodup_iff.mp hb)
    have part : ∀ i, i ∈ rest ↔ i ∈ b.erase h := by
      intro i
      by_cases eq : i = h
      · subst i
        have e := (List.nodup_cons.mp ha).1
        exact ⟨fun it => False.elim (e it), fun it => False.elim (d.1 it)⟩
      · simpa only [List.mem_cons, eq, false_or] using (mem i).trans p.mem_iff
    exact ((ih (b.erase h) (List.nodup_cons.mp ha).2 d.2 part).cons h).trans p.symm

theorem nodup_append_fresh (base : List Nat) (x : Nat) (nd : base.Nodup) (fresh : x ∉ base) :
    (base ++ [x]).Nodup := by
  induction base with
  | nil => simp
  | cons a rest ih =>
    rw [List.cons_append]
    have n := List.nodup_cons.mp nd
    apply List.nodup_cons.2
    constructor
    · intro m
      rcases List.mem_append.mp m with inRest | inSingleton
      · exact n.1 inRest
      · have e : a = x := List.mem_singleton.mp inSingleton
        exact fresh (e ▸ List.mem_cons_self)
    · exact ih n.2 (fun m => fresh (List.mem_cons_of_mem _ m))

theorem range_nodup_constructive (n : Nat) : (List.range n).Nodup := by
  induction n with
  | zero => simp
  | succ n ih =>
    rw [List.range_succ]
    exact nodup_append_fresh _ n ih (fun m => (Nat.lt_irrefl n) (List.mem_range.mp m))

theorem pair_indices_perm_range (width target : Nat) (valid : target < width) :
    (pairIndices target (lowBases width target)).Perm (List.range (2 ^ width)) := by
  apply nodup_perm_from_membership
  · exact pair_indices_unique width target _ (fun _ h => h)
      (range_nodup_constructive (2 ^ width) |>.filter (fun (i : Nat) => !(i.testBit target)))
  · exact range_nodup_constructive (2 ^ width)
  · intro i
    rw [pair_indices_mem, List.mem_range]
    constructor
    · rintro ⟨lo, mem, hit⟩
      have h := pair_both_in_range width target lo valid mem
      rcases hit with e | e
      · simpa only [e] using h.1
      · simpa only [e] using h.2
    · exact pair_complete width target i valid

def flatEnergy (s : Register) (indices : List Nat) : Int :=
  indices.foldr (fun i acc => square (s i) + acc) 0

def registerEnergy (width : Nat) (s : Register) : Int :=
  flatEnergy s (List.range (2 ^ width))

theorem energy_pairs_to_flat (target : Nat) (s : Register) (bases : List Nat) :
    energy (bases.map (readPair target s)) = flatEnergy s (pairIndices target bases) := by
  induction bases with
  | nil => rfl
  | cons lo rest ih =>
    simp only [List.map_cons, energy, ih]
    simp [flatEnergy, pairIndices, readPair, pairEnergy, Int.add_assoc]

theorem gathered_matches_register (width target : Nat) (valid : target < width)
    (s : Register) : gatheredEnergy width target s = registerEnergy width s := by
  rw [gatheredEnergy, energy_pairs_to_flat]
  apply (pair_indices_perm_range width target valid).foldr_eq'
  intros
  omega

theorem x_register_energy (width target : Nat) (valid : target < width) (s : Register) :
    registerEnergy width (xIndex target s) = registerEnergy width s := by
  simpa only [gathered_matches_register width target valid] using x_gathered_energy width target s

theorem z_register_energy (width target : Nat) (valid : target < width) (s : Register) :
    registerEnergy width (zIndex target s) = registerEnergy width s := by
  simpa only [gathered_matches_register width target valid] using z_gathered_energy width target s

theorem cx_register_energy (width control target : Nat) (valid : target < width)
    (s : Register) (distinct : target ≠ control) :
    registerEnergy width (cxIndex control target s) = registerEnergy width s := by
  simpa only [gathered_matches_register width target valid] using
    cx_gathered_energy width control target s distinct

theorem h_register_energy (width target : Nat) (valid : target < width) (s : Register) :
    registerEnergy width (hIndex target s) = 2 * registerEnergy width s := by
  simpa only [gathered_matches_register width target valid] using h_gathered_energy width target s

end SharkByte.CliffordWire

#print axioms SharkByte.CliffordWire.mask_as_shift
#print axioms SharkByte.CliffordWire.toggle_target_bit
#print axioms SharkByte.CliffordWire.toggle_other_bit
#print axioms SharkByte.CliffordWire.toggle_involution
#print axioms SharkByte.CliffordWire.toggle_injective
#print axioms SharkByte.CliffordWire.toggle_ne_self
#print axioms SharkByte.CliffordWire.toggle_lt_width
#print axioms SharkByte.CliffordWire.high_as_or
#print axioms SharkByte.CliffordWire.low_member_iff
#print axioms SharkByte.CliffordWire.low_representative_bit
#print axioms SharkByte.CliffordWire.low_representative_bound
#print axioms SharkByte.CliffordWire.pair_member_representative
#print axioms SharkByte.CliffordWire.pair_complete
#print axioms SharkByte.CliffordWire.pair_representatives_disjoint
#print axioms SharkByte.CliffordWire.pair_both_in_range
#print axioms SharkByte.CliffordWire.pair_high_not_low
#print axioms SharkByte.CliffordWire.cx_control_preserved
#print axioms SharkByte.CliffordWire.x_pair_refinement
#print axioms SharkByte.CliffordWire.z_pair_refinement
#print axioms SharkByte.CliffordWire.cx_pair_refinement
#print axioms SharkByte.CliffordWire.h_pair_refinement
#print axioms SharkByte.CliffordWire.energy_map_of_pair_scale
#print axioms SharkByte.CliffordWire.x_gathered_energy
#print axioms SharkByte.CliffordWire.z_gathered_energy
#print axioms SharkByte.CliffordWire.cx_gathered_energy
#print axioms SharkByte.CliffordWire.h_gathered_energy

#print axioms SharkByte.CliffordWire.pair_indices_mem
#print axioms SharkByte.CliffordWire.pair_indices_unique
#print axioms SharkByte.CliffordWire.nat_perm_cons_erase
#print axioms SharkByte.CliffordWire.nodup_perm_from_membership
#print axioms SharkByte.CliffordWire.nodup_append_fresh
#print axioms SharkByte.CliffordWire.range_nodup_constructive
#print axioms SharkByte.CliffordWire.pair_indices_perm_range
#print axioms SharkByte.CliffordWire.energy_pairs_to_flat
#print axioms SharkByte.CliffordWire.gathered_matches_register
#print axioms SharkByte.CliffordWire.x_register_energy
#print axioms SharkByte.CliffordWire.z_register_energy
#print axioms SharkByte.CliffordWire.cx_register_energy
#print axioms SharkByte.CliffordWire.h_register_energy
