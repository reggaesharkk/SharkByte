import TerminalWitness

/-! An inactive whole-word comparison for the frozen terminal-amplitude
coordinate checker. This uses the existing exact-width `BitVec`; it does not
change the arithmetic, untrusted data admission, or deployed entry point. -/

namespace SharkByte.PackedKernel

open AffineFoundations TerminalWitness

def packedSame {n : Nat} (a b : BitVec n) : Bool := decide (a = b)

/-- LSB-first unpacking discards no bits at the exact registered width. -/
theorem unpack_injective {n : Nat} {a b : BitVec n} (h : unpack a = unpack b) : a = b := by
  apply BitVec.eq_of_getLsbD_eq
  intro i hi
  exact congrFun h ⟨i, hi⟩

/-- Whole-word comparison returns the identical Boolean, including width zero. -/
theorem packedSame_eq {n : Nat} (a b : BitVec n) :
    packedSame a b = same (unpack a) (unpack b) := by
  apply Bool.eq_iff_iff.mpr
  change packedSame a b = true ↔ same (unpack a) (unpack b) = true
  rw [same_true, packedSame, decide_eq_true_eq]
  exact ⟨fun h => congrArg unpack h, unpack_injective⟩

/-- An isolated candidate, not called by the present checker. Only the
coordinate support comparison is changed; sign, denominator, and separator
semantics are unchanged. -/
def checkClaimPacked {n r : Nat} (s : State n r) (x : BitVec n) (c : Claim n r) : Bool :=
  (c.denominatorPower == r) &&
    match c.witness with
    | .coordinate z =>
      packedSame (s.offset ^^^ packedLinear s.columns (unpack z)) x &&
        (c.numerator == sign (phase s (unpack z)))
    | .separator w =>
      (c.numerator == 0) && dot (unpack w) (add (unpack s.offset) (unpack x)) &&
        every r (fun i => !dot (unpack w) (unpack (s.columns i)))

/-- Full single-claim Boolean equivalence, not merely soundness on accepts. -/
theorem checkClaimPacked_eq {n r : Nat} (s : State n r) (x : BitVec n) (c : Claim n r) :
    checkClaimPacked s x c = checkClaim s x c := by
  cases hc : c.witness <;> simp [checkClaimPacked, checkClaim, hc, packedSame_eq]

/-- Composes with the frozen independent-column premise and correctness result. -/
theorem checkClaimPacked_sound {n r : Nat} (s : State n r) (x : BitVec n) (c : Claim n r)
    (hi : Independent (fun i => unpack (s.columns i)))
    (h : checkClaimPacked s x c = true) : ClaimCorrect s x c := by
  exact checkClaim_sound s x c hi ((checkClaimPacked_eq s x c).symm.trans h)

#print axioms unpack_injective
#print axioms packedSame_eq
#print axioms checkClaimPacked_eq
#print axioms checkClaimPacked_sound

end SharkByte.PackedKernel
