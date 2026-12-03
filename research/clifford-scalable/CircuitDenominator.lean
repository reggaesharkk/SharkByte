import ScalableTransition
import ExactScale
import OrderedTerminal

/-! Original gate list semantics as a pointwise integer recurrence. This
interpretation is a mathematical specification, not an execution path
of the compact checker. The circuit proof connects every checked trace
to it without expanding a state vector. -/
namespace SharkByte.CircuitDenominator
open SharkByte.AffineFoundations
open SharkByte.ScalableTransition
open SharkByte.ExactScale
open SharkByte.OrderedTerminal

abbrev SomeModel (n : Nat) := Σ r, Model n r
abbrev ExactState (n : Nat) := Nat × (Bits n → Int)

noncomputable def exactBasis {n : Nat} (b : Bits n) : Bits n → Int := by
  classical
  exact fun x => if x = b then 1 else 0

def originalStep {n : Nat} (s : ExactState n) (g : Gate n) : ExactState n :=
  match g with
  | .x q => (s.1, reindex (add (basisBit q)) s.2)
  | .z q => (s.1, signed q s.2)
  | .cx c q => (s.1, reindex (cx c q) s.2)
  | .h q => (s.1+1, had q s.2)

theorem initial_numerator {n : Nat} (b x : Bits n) :
    numerator (init b) x = exactBasis b x := by
  classical
  have eb (z : Bits 0) : point b (init b).columns z = b := by
    change add b (zero n) = b
    exact add_zero b
  by_cases eq : x = b
  · subst x
    have h := selected_on_support (init_valid b) b
      (SharkByte.HadamardContraction.polynomial (init b).terms) (zero 0)
    rw [eb] at h
    change numerator (init b) b = 1 at h
    simpa [exactBasis] using h
  · have off : ¬ ∃ z, point b (init b).columns z = x := by
      rintro ⟨z, hz⟩
      exact eq ((eb z).symm.trans hz).symm
    unfold numerator
    change selected b (init b).columns _ x = _
    rw [selected_outside_support _ _ _ _ off]
    simp [exactBasis, eq]

theorem one_action_matches {n r k : Nat} {a : Model n r} {b : Model n k}
    (g : Gate n) (s : ExactState n) (old : Matches s.1 r s.2 (numerator a))
    (valid : Action g a b) :
    Matches (originalStep s g).1 k (originalStep s g).2 (numerator b) := by
  cases g with
  | x q =>
    obtain ⟨hk, hv⟩ := valid
    subst k
    have e := funext hv
    change Matches s.1 r (reindex (add (basisBit q)) s.2) (numerator b)
    change numerator b = reindex (add (basisBit q)) (numerator a) at e
    rw [e]
    exact reindex_matches _ old
  | z q =>
    obtain ⟨hk, hv⟩ := valid
    subst k
    have e : numerator b = signed q (numerator a) := by
      funext x
      simpa [signed, Int.mul_comm] using hv x
    change Matches s.1 r (signed q s.2) (numerator b)
    rw [e]
    exact signed_matches _ old
  | cx c q =>
    obtain ⟨_, hk, hv⟩ := valid
    subst k
    have e := funext hv
    change Matches s.1 r (reindex (cx c q) s.2) (numerator b)
    change numerator b = reindex (cx c q) (numerator a) at e
    rw [e]
    exact reindex_matches _ old
  | h q =>
    rcases valid with ⟨hk, hv⟩ | ⟨hr, hv⟩
    · subst k
      exact had_grow_matches q old (fun x => (hv x).symm)
    · subst r
      exact had_contract_matches q old hv

theorem ordered_exact_matches {n : Nat} {start final : SomeModel n} {gs : List (Gate n)}
    (path : OrderedActions (fun g (a b : SomeModel n) => Action g a.2 b.2) start gs final)
    (s : ExactState n) (old : Matches s.1 start.1 s.2 (numerator start.2)) :
    Matches (gs.foldl originalStep s).1 final.1 (gs.foldl originalStep s).2 (numerator final.2) := by
  induction path generalizing s with
  | nil => exact old
  | @cons a b final g gs step more ih =>
    exact ih (originalStep s g) (one_action_matches g s old step)

theorem checked_original_request_semantics {n : Nat} (initial : Bits n)
    {gs : List (Gate n)} {final : SomeModel n}
    (path : OrderedActions (fun g (a b : SomeModel n) => Action g a.2 b.2)
      ⟨0, init initial⟩ gs final) :
    let exact := gs.foldl originalStep (0, exactBasis initial)
    Matches exact.1 final.1 exact.2 (numerator final.2) := by
  apply ordered_exact_matches path
  have e : numerator (init initial) = exactBasis initial := funext (initial_numerator initial)
  change Matches 0 0 (exactBasis initial) (numerator (init initial))
  rw [e]
  exact initial_matches (exactBasis initial)

#print axioms initial_numerator
#print axioms one_action_matches
#print axioms ordered_exact_matches
#print axioms checked_original_request_semantics
end SharkByte.CircuitDenominator
