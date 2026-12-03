import AffineFoundations

/-! Arithmetic bridge from compact signed numerators with rank denominator
to the ordinary exact common-H-denominator pointwise circuit recurrence.
It uses no approximately rounded square root and does not compute a dense
state. The energy statement is about any mathematical list of addresses;
the scalable checker uses the projection fiber law to avoid enumeration. -/
namespace SharkByte.ExactScale
open SharkByte.AffineFoundations

def Matches {n : Nat} (h r : Nat) (exact compact : Bits n → Int) : Prop :=
  ∃ d : Nat, h = r + 2 * d ∧ ∀ x, exact x = (2 : Int)^d * compact x

def reindex {n : Nat} (permutation : Bits n → Bits n) (v : Bits n → Int) : Bits n → Int :=
  fun x => v (permutation x)

def signed {n : Nat} (q : Fin n) (v : Bits n → Int) : Bits n → Int :=
  fun x => sign (x q) * v x

def had {n : Nat} (q : Fin n) (v : Bits n → Int) : Bits n → Int :=
  fun x => v (put q false x) + sign (x q) * v (put q true x)

theorem initial_matches {n : Nat} (v : Bits n → Int) : Matches 0 0 v v :=
  ⟨0, by decide, by simp⟩

theorem reindex_matches {n h r : Nat} {f a : Bits n → Int} (g : Bits n → Bits n)
    (old : Matches h r f a) : Matches h r (reindex g f) (reindex g a) := by
  obtain ⟨d, he, hf⟩ := old
  exact ⟨d, he, fun x => hf (g x)⟩

theorem signed_matches {n h r : Nat} {f a : Bits n → Int} (q : Fin n)
    (old : Matches h r f a) : Matches h r (signed q f) (signed q a) := by
  obtain ⟨d, he, hf⟩ := old
  refine ⟨d, he, ?_⟩
  intro x
  simp only [signed, hf]
  ac_rfl

private theorem had_commutes_scale {n : Nat} (q : Fin n) (k : Int)
    (f : Bits n → Int) (x : Bits n) :
    had q (fun y => k * f y) x = k * had q f x := by
  simp only [had, Int.mul_add]
  congr 1
  ac_rfl

theorem had_grow_matches {n h r : Nat} {f a b : Bits n → Int} (q : Fin n)
    (old : Matches h r f a) (localLaw : ∀ x, had q a x = b x) :
    Matches (h+1) (r+1) (had q f) b := by
  obtain ⟨d, he, hf⟩ := old
  refine ⟨d, by omega, ?_⟩
  have e : f = fun x => (2 : Int)^d * a x := funext hf
  intro x
  rw [e, had_commutes_scale, localLaw]

theorem had_contract_matches {n h r : Nat} {f a b : Bits n → Int} (q : Fin n)
    (old : Matches h (r+1) f a) (localLaw : ∀ x, had q a x = 2 * b x) :
    Matches (h+1) r (had q f) b := by
  obtain ⟨d, he, hf⟩ := old
  refine ⟨d+1, by omega, ?_⟩
  have e : f = fun x => (2 : Int)^d * a x := funext hf
  intro x
  rw [e, had_commutes_scale, localLaw, Int.pow_succ]
  ac_rfl

theorem positive_scale_preserves_negative {n h r : Nat} {f a : Bits n → Int}
    (hm : Matches h r f a) (x : Bits n) : (f x < 0 ↔ a x < 0) := by
  obtain ⟨d, _, hx⟩ := hm
  have pos : (0 : Int) < 2^d := Int.pow_pos (by decide)
  rw [hx]
  constructor
  · intro bad
    by_cases h : a x < 0
    · exact h
    · have nonneg := Int.mul_nonneg (Int.le_of_lt pos) (show 0 ≤ a x by omega)
      omega
  · exact Int.mul_neg_of_pos_of_neg pos

theorem signed_squared_magnitudes {n h r : Nat} {f a : Bits n → Int}
    (hm : Matches h r f a) (x : Bits n) :
    f x * f x * 2^r = a x * a x * 2^h := by
  obtain ⟨d, hr, hx⟩ := hm
  rw [hx, hr, show 2*d = d+d by omega, Int.pow_add, Int.pow_add]
  ac_rfl

def energy {α : Type} (v : α → Int) : List α → Int
  | [] => 0
  | x::xs => v x * v x + energy v xs

theorem exact_energy_scaling {n h r : Nat} {f a : Bits n → Int}
    (hm : Matches h r f a) (addresses : List (Bits n)) :
    energy f addresses * 2^r = energy a addresses * 2^h := by
  induction addresses with
  | nil => simp [energy]
  | cons x xs ih =>
    simp only [energy, Int.add_mul, signed_squared_magnitudes hm x, ih]

#print axioms initial_matches
#print axioms reindex_matches
#print axioms signed_matches
#print axioms had_grow_matches
#print axioms had_contract_matches
#print axioms positive_scale_preserves_negative
#print axioms signed_squared_magnitudes
#print axioms exact_energy_scaling
end SharkByte.ExactScale
