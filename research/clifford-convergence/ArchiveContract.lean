import TerminalWitness
namespace SharkByte.ArchiveContract
open SharkByte.TerminalWitness

/-! Fully bounded typed reference for small archive replays.
It checks compact terminal semantics via complete enumeration. It does not
reduce the asymptotic cost of large compact replay or prove the native code. -/

inductive Gate (n : Nat)
  | x (q : Fin n) | z (q : Fin n) | cx (c q : Fin n) | h (q : Fin n)
  deriving DecidableEq

def Gate.valid {n : Nat} : Gate n → Bool
  | .cx c q => c != q
  | _ => true

structure Query (n : Nat) where
  wires : List (Fin n)
  outcome : Nat
  deriving DecidableEq

structure Request (n : Nat) where
  version : Nat
  policy : Nat
  initial : BitVec n
  orderedGates : List (Gate n)
  amps : List (BitVec n)
  probs : List (Query n)
  deriving DecidableEq

def allAddresses (n : Nat) : List (BitVec n) :=
  (List.finRange (2^n)).map (fun i => BitVec.ofNat n i.val)

def singleton {n : Nat} (q : Fin n) : BitVec n := BitVec.ofNat n (2^q.val)

structure Dense (n : Nat) where
  nums : Array Int
  hcount : Nat

def Dense.at {n : Nat} (v : Dense n) (x : BitVec n) : Int := v.nums[x.toNat]?.getD 0

def table (n : Nat) (f : BitVec n → Int) : Array Int :=
  Array.ofFn (fun i : Fin (2^n) => f (BitVec.ofNat n i.val))

def unit {n : Nat} (initial : BitVec n) : Dense n :=
  ⟨table n (fun x => if x == initial then 1 else 0), 0⟩

def step {n : Nat} (v : Dense n) (g : Gate n) : Dense n :=
  match g with
  | .x q => ⟨table n (fun x => v.at (x ^^^ singleton q)), v.hcount⟩
  | .z q => ⟨table n (fun x => if x.getLsbD q.val then -(v.at x) else v.at x), v.hcount⟩
  | .cx c q =>
    ⟨table n (fun x => v.at (if x.getLsbD c.val then x ^^^ singleton q else x)), v.hcount⟩
  | .h q => ⟨table n (fun x =>
      let base := x &&& ~~~(singleton q)
      let a := v.at base
      let b := v.at (base ||| singleton q)
      if x.getLsbD q.val then a - b else a + b), v.hcount + 1⟩

def replay {n : Nat} (r : Request n) : Dense n := r.orderedGates.foldl step (unit r.initial)

-- Since both denominators are positive, equality of signs and squared
-- magnitudes encodes signed equality without a numerical square root.
def scaledEqual (a : Int) (h : Nat) (b : Int) (k : Nat) : Prop :=
  (a < 0 ↔ b < 0) ∧ a*a*(2^k : Int) = b*b*(2^h : Int)

def scaledTest (a : Int) (h : Nat) (b : Int) (k : Nat) : Bool :=
  (decide (a < 0) == decide (b < 0)) && (a*a*(2^k : Int) == b*b*(2^h : Int))

theorem scaledTest_sound (a : Int) (h : Nat) (b : Int) (k : Nat)
    (ha : scaledTest a h b k = true) : scaledEqual a h b k := by
  simp only [scaledTest, Bool.and_eq_true_iff, beq_iff_eq] at ha
  exact ⟨decide_eq_decide.mp ha.1, ha.2⟩

def correctA {n r : Nat} (v : Dense n) : List (BitVec n) → List (Claim n r) → Prop
  | [], [] => True
  | x::xs, c::cs => scaledEqual (v.at x) v.hcount c.numerator c.denominatorPower ∧
      correctA v xs cs
  | _, _ => False

def checkA {n r : Nat} (v : Dense n) : List (BitVec n) → List (Claim n r) → Bool
  | [], [] => true
  | x::xs, c::cs => scaledTest (v.at x) v.hcount c.numerator c.denominatorPower &&
      checkA v xs cs
  | _, _ => false

theorem checkA_sound {n r : Nat} (v : Dense n) (xs : List (BitVec n)) (cs : List (Claim n r))
    (h : checkA v xs cs = true) : correctA v xs cs := by
  induction xs generalizing cs with
  | nil => cases cs <;> simp_all [checkA, correctA]
  | cons x xs ih =>
    cases cs with
    | nil => simp [checkA] at h
    | cons c cs =>
      simp only [checkA, Bool.and_eq_true_iff] at h
      exact ⟨scaledTest_sound _ _ _ _ h.1, ih _ h.2⟩

def project {n : Nat} (x : BitVec n) : List (Fin n) → Nat
  | [] => 0
  | q :: tail => (if x.getLsbD q.val then 1 else 0) + 2 * project x tail

def energy {n : Nat} (v : Dense n) (q : Query n) : Nat :=
  (allAddresses n).foldl (fun sum x =>
    if project x q.wires == q.outcome then sum + (v.at x).natAbs^2 else sum) 0

structure Prob where
  numerator : Nat
  power : Nat

def validQ {n : Nat} (q : Query n) : Bool :=
  decide (q.wires.Nodup ∧ q.wires.length ≤ n ∧ q.outcome < 2^q.wires.length)

def checkP {n : Nat} (v : Dense n) : List (Query n) → List Prob → Bool
  | [], [] => true
  | q::qs, p::ps => validQ q && decide (p.numerator ≤ 1 ∧ p.power ≤ q.wires.length) &&
      (energy v q * 2^p.power == p.numerator * 2^v.hcount) && checkP v qs ps
  | _, _ => false

def correctP {n : Nat} (v : Dense n) : List (Query n) → List Prob → Prop
  | [], [] => True
  | q::qs, p::ps => (q.wires.Nodup ∧ q.outcome < 2^q.wires.length) ∧
      energy v q * 2^p.power = p.numerator * 2^v.hcount ∧ correctP v qs ps
  | _, _ => False

theorem checkP_sound {n : Nat} (v : Dense n) (qs : List (Query n)) (ps : List Prob)
    (h : checkP v qs ps = true) : correctP v qs ps := by
  induction qs generalizing ps with
  | nil => cases ps <;> simp_all [checkP, correctP]
  | cons q qs ih =>
    cases ps with
    | nil => simp [checkP] at h
    | cons p ps =>
      simp only [checkP, Bool.and_eq_true_iff, beq_iff_eq, validQ, decide_eq_true_eq] at h
      exact ⟨⟨h.1.1.1.1, h.1.1.1.2.2⟩, h.1.2, ih _ h.2⟩

structure Certificate (n r : Nat) where
  bound : Request n
  compact : State n r
  duals : Fin r → BitVec n
  full : List (Claim n r)
  selectedAmps : List (Claim n r)
  selectedProbs : List Prob

/-- Profile 7, policy 1. All gates and both query orders are bound by typed equality.
This checker intentionally exhausts the small register to justify the compact state. -/
def verify {n r : Nat} (expected : Request n) (cert : Certificate n r) : Bool :=
  let v := replay expected
  decide (0 < n ∧ n ≤ 5 ∧ expected.version = 7 ∧ expected.policy = 1 ∧
    expected.orderedGates.length ≤ 64 ∧ expected.probs.length ≤ 32) &&
  decide (cert.bound = expected) &&
  expected.orderedGates.all Gate.valid &&
  TerminalWitness.verify cert.compact (allAddresses n) cert.duals cert.full &&
  checkA v (allAddresses n) cert.full &&
  TerminalWitness.verify cert.compact expected.amps cert.duals cert.selectedAmps &&
  checkA v expected.amps cert.selectedAmps &&
  checkP v expected.probs cert.selectedProbs

/-- Accepted typed certificates bind an independently supplied request;
the compact full state and the ordered claims agree with exact circuit
replay. Positivity/physical interpretation is the integer scaling relation,
not a theorem about a serialized frame or floating-point execution. -/
theorem archive_verify_sound {n r : Nat} (expected : Request n) (c : Certificate n r)
    (h : verify expected c = true) :
    c.bound = expected ∧
    SharkByte.AffineFoundations.Independent (fun i => unpack (c.compact.columns i)) ∧
    ClaimsCorrect c.compact (allAddresses n) c.full ∧
    correctA (replay expected) (allAddresses n) c.full ∧
    ClaimsCorrect c.compact expected.amps c.selectedAmps ∧
    correctA (replay expected) expected.amps c.selectedAmps ∧
    correctP (replay expected) expected.probs c.selectedProbs := by
  simp only [verify, Bool.and_eq_true_iff, decide_eq_true_eq] at h
  have hf := TerminalWitness.verify_sound _ _ _ _ h.1.1.1.1.2
  have hs := TerminalWitness.verify_sound _ _ _ _ h.1.1.2
  refine ⟨h.1.1.1.1.1.1.2, hf.2.1, hf.2.2, ?_, hs.2.2, ?_, ?_⟩
  · exact checkA_sound _ _ _ h.1.1.1.2
  · exact checkA_sound _ _ _ h.1.2
  · exact checkP_sound _ _ _ h.2

/-- Enumerating Fin addresses covers each fixed-width address. -/
theorem address_mem {n : Nat} (x : BitVec n) : x ∈ allAddresses n := by
  apply List.mem_map.mpr
  refine ⟨⟨x.toNat, x.isLt⟩, ?_, ?_⟩
  · exact List.mem_finRange _
  · simp

theorem checked_at {n r : Nat} (s : State n r) (v : Dense n)
    (xs : List (BitVec n)) (cs : List (Claim n r)) (x : BitVec n)
    (ha : ClaimsCorrect s xs cs) (hb : correctA v xs cs) (hx : x ∈ xs) :
    scaledEqual (v.at x) v.hcount
      (SharkByte.AffineFoundations.selected (unpack s.offset)
        (fun i => unpack (s.columns i)) (phase s) (unpack x)) r := by
  induction xs generalizing cs with
  | nil => simp at hx
  | cons y ys ih =>
    cases cs with
    | nil => simp [ClaimsCorrect] at ha
    | cons c cs =>
      simp only [ClaimsCorrect] at ha
      simp only [correctA] at hb
      rcases List.mem_cons.mp hx with hxy | htail
      · subst y
        simpa only [ha.1.1, ha.1.2] using hb.1
      · exact ih cs ha.2 hb.2 htail

theorem accepted_compact_at_every_basis {n r : Nat} (expected : Request n)
    (c : Certificate n r) (h : verify expected c = true) (x : BitVec n) :
    scaledEqual ((replay expected).at x) (replay expected).hcount
      (SharkByte.AffineFoundations.selected (unpack c.compact.offset)
        (fun i => unpack (c.compact.columns i)) (phase c.compact) (unpack x)) r := by
  have hv := archive_verify_sound _ _ h
  exact checked_at _ _ _ _ _ hv.2.2.1 hv.2.2.2.1 (address_mem x)

#print axioms scaledTest_sound
#print axioms checkA_sound
#print axioms checkP_sound
#print axioms archive_verify_sound
#print axioms address_mem
#print axioms checked_at
#print axioms accepted_compact_at_every_basis
end SharkByte.ArchiveContract
