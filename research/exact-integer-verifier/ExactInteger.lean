import Lean

/-!
Exact-integer verifier model. An arbitrary register is a list of disjoint
ordered amplitude pairs. The wire-to-pair permutation and all executable
parsing, finite-word, interval, and certificate checks are outside this model.
-/
namespace SharkByte.ExactInteger

abbrev Pair := Int × Int

def square (x : Int) : Int := x * x
def pairEnergy (p : Pair) : Int := square p.1 + square p.2

def xPair (p : Pair) : Pair := (p.2, p.1)
def zPair (p : Pair) : Pair := (p.1, -p.2)
def cxPair (enabled : Bool) (p : Pair) : Pair := if enabled then xPair p else p
def hPair (p : Pair) : Pair := (p.1 + p.2, p.1 - p.2)

theorem x_pair_transition (a b : Int) : xPair (a, b) = (b, a) := rfl
theorem z_pair_transition (a b : Int) : zPair (a, b) = (a, -b) := rfl
theorem cx_pair_disabled (a b : Int) : cxPair false (a, b) = (a, b) := rfl
theorem cx_pair_enabled (a b : Int) : cxPair true (a, b) = (b, a) := rfl
theorem h_pair_transition (a b : Int) : hPair (a, b) = (a+b, a-b) := rfl

theorem x_pair_energy (p : Pair) : pairEnergy (xPair p) = pairEnergy p := by
  cases p with
  | mk a b => simp [xPair, pairEnergy, Int.add_comm]

theorem z_pair_energy (p : Pair) : pairEnergy (zPair p) = pairEnergy p := by
  cases p with
  | mk a b => simp [zPair, pairEnergy, square, Int.neg_mul_neg]

theorem cx_pair_energy (enabled : Bool) (p : Pair) :
    pairEnergy (cxPair enabled p) = pairEnergy p := by
  cases enabled <;> simp [cxPair, x_pair_energy]

theorem h_pair_energy (p : Pair) : pairEnergy (hPair p) = 2 * pairEnergy p := by
  cases p with
  | mk a b =>
    change ((a+b)*(a+b) + (a-b)*(a-b)) = 2 * (a*a+b*b)
    simp only [Int.add_mul, Int.mul_add, Int.sub_mul, Int.mul_sub]
    omega

inductive Gate where
  | x
  | z
  | cx (controls : Nat → Bool)
  | h

def Gate.applyPair (g : Gate) (i : Nat) (p : Pair) : Pair :=
  match g with
  | .x => xPair p
  | .z => zPair p
  | .cx controls => cxPair (controls i) p
  | .h => hPair p

def Gate.hCount (g : Gate) : Nat := match g with
  | .h => 1
  | _ => 0

def Gate.factor (g : Gate) : Int := (2 : Int) ^ g.hCount

theorem gate_pair_energy (g : Gate) (i : Nat) (p : Pair) :
    pairEnergy (g.applyPair i p) = g.factor * pairEnergy p := by
  cases g <;>
    simp [Gate.factor, Gate.hCount, Gate.applyPair,
      x_pair_energy, z_pair_energy, cx_pair_energy, h_pair_energy]

def energy : List Pair → Int
  | [] => 0
  | p :: rest => pairEnergy p + energy rest

-- A layer preserves the chosen ordered disjoint pairing. In particular,
-- CX's Boolean control can vary per pair; the caller supplies that schedule.
def layerAt (g : Gate) (start : Nat) : List Pair → List Pair
  | [] => []
  | p :: rest => g.applyPair start p :: layerAt g (start+1) rest

theorem layer_width (g : Gate) (i : Nat) (ps : List Pair) :
    (layerAt g i ps).length = ps.length := by
  induction ps generalizing i with
  | nil => rfl
  | cons p ps ih => simp [layerAt, ih]

theorem layer_energy (g : Gate) (i : Nat) (ps : List Pair) :
    energy (layerAt g i ps) = g.factor * energy ps := by
  induction ps generalizing i with
  | nil => simp [layerAt, energy]
  | cons p ps ih =>
    simp only [layerAt, energy, gate_pair_energy, ih, Int.mul_add]

def zeroPairs (n : Nat) : List Pair :=
  match n with
  | 0 => []
  | n+1 => (0,0) :: zeroPairs n

def basisPair (upper : Bool) : Pair := if upper then (0,1) else (1,0)

def basis (before after : Nat) (upper : Bool) : List Pair :=
  zeroPairs before ++ (basisPair upper :: zeroPairs after)

theorem zero_pairs_energy (n : Nat) : energy (zeroPairs n) = 0 := by
  induction n with
  | zero => rfl
  | succ n ih => simp [zeroPairs, energy, pairEnergy, square, ih]

theorem energy_append (a b : List Pair) : energy (a ++ b) = energy a + energy b := by
  induction a with
  | nil => simp [energy]
  | cons p ps ih => simp [energy, ih, Int.add_assoc]

theorem basis_energy (before after : Nat) (upper : Bool) :
    energy (basis before after upper) = 1 := by
  cases upper <;>
    simp [basis, basisPair, energy_append, zero_pairs_energy, energy, pairEnergy, square]

structure State where
  pairs : List Pair
  hCount : Nat

def tick (s : State) (g : Gate) : State :=
  ⟨layerAt g 0 s.pairs, g.hCount + s.hCount⟩

-- The represented squared norm is energy(pairs) / 2^hCount.
-- Defining normalization as the integer identity avoids any assumption
-- about a machine division or approximation of 1/sqrt(2).
def Normalized (s : State) : Prop := energy s.pairs = (2 : Int) ^ s.hCount

theorem int_pow_add (x : Int) (a b : Nat) : x ^ (a+b) = x ^ a * x ^ b := by
  induction b with
  | zero => simp
  | succ b ih => rw [Nat.add_succ, Int.pow_succ, Int.pow_succ, ih, Int.mul_assoc]

theorem tick_normalized (s : State) (g : Gate) (h : Normalized s) :
    Normalized (tick s g) := by
  unfold Normalized at *
  simp only [tick, layer_energy, h, Gate.factor, int_pow_add]

theorem basis_normalized (before after : Nat) (upper : Bool) :
    Normalized ⟨basis before after upper, 0⟩ := by
  simp [Normalized, basis_energy]

theorem run_normalized (gs : List Gate) (s : State) (h : Normalized s) :
    Normalized (gs.foldl tick s) := by
  induction gs generalizing s with
  | nil => exact h
  | cons g gs ih => exact ih (tick s g) (tick_normalized s g h)

theorem run_width (gs : List Gate) (s : State) :
    (gs.foldl tick s).pairs.length = s.pairs.length := by
  induction gs generalizing s with
  | nil => rfl
  | cons g gs ih =>
    simpa only [List.foldl_cons, ih, tick] using layer_width g 0 s.pairs

def totalH : List Gate → Nat
  | [] => 0
  | g :: rest => g.hCount + totalH rest

theorem run_h_count (gs : List Gate) (s : State) :
    (gs.foldl tick s).hCount = totalH gs + s.hCount := by
  induction gs generalizing s with
  | nil => simp [totalH]
  | cons g gs ih => simp only [List.foldl_cons, ih, tick, totalH]; omega

theorem basis_prefix_energy (gs : List Gate) (k before after : Nat) (upper : Bool) :
    energy (((gs.take k).foldl tick ⟨basis before after upper, 0⟩).pairs) =
      (2 : Int) ^ totalH (gs.take k) := by
  have h := run_normalized (gs.take k) _ (basis_normalized before after upper)
  simpa only [Normalized, run_h_count, Nat.add_zero] using h

end SharkByte.ExactInteger

#print axioms SharkByte.ExactInteger.x_pair_transition
#print axioms SharkByte.ExactInteger.z_pair_transition
#print axioms SharkByte.ExactInteger.cx_pair_disabled
#print axioms SharkByte.ExactInteger.cx_pair_enabled
#print axioms SharkByte.ExactInteger.h_pair_transition
#print axioms SharkByte.ExactInteger.x_pair_energy
#print axioms SharkByte.ExactInteger.z_pair_energy
#print axioms SharkByte.ExactInteger.cx_pair_energy
#print axioms SharkByte.ExactInteger.h_pair_energy
#print axioms SharkByte.ExactInteger.gate_pair_energy
#print axioms SharkByte.ExactInteger.layer_width
#print axioms SharkByte.ExactInteger.layer_energy
#print axioms SharkByte.ExactInteger.zero_pairs_energy
#print axioms SharkByte.ExactInteger.energy_append
#print axioms SharkByte.ExactInteger.basis_energy
#print axioms SharkByte.ExactInteger.int_pow_add
#print axioms SharkByte.ExactInteger.tick_normalized
#print axioms SharkByte.ExactInteger.basis_normalized
#print axioms SharkByte.ExactInteger.run_normalized
#print axioms SharkByte.ExactInteger.run_width
#print axioms SharkByte.ExactInteger.run_h_count
#print axioms SharkByte.ExactInteger.basis_prefix_energy
