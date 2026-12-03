import TerminalWitness

/-!
An executable whole-request checker for exactly two wires. This is an
independent dense audit of a proposed compact final state, not a proof that
the scalable witness checker refines the model.
-/
namespace SharkByte.TwoWireAudit

open SharkByte.AffineFoundations (Independent selected sign)
open SharkByte.TerminalWitness (State Claim unpack phase every every_true ClaimCorrect ClaimsCorrect)

abbrev Word := BitVec 2
abbrev Wire := Fin 2

inductive Gate
  | x (wire : Wire)
  | z (wire : Wire)
  | cx (control target : Wire)
  | h (wire : Wire)
  deriving DecidableEq, Repr

structure Marginal where
  mask : Word
  outcome : Word
  deriving DecidableEq, Repr

structure Request where
  initialBasis : Word
  gates : List Gate
  amplitudeQueries : List Word
  marginalQueries : List Marginal
  deriving DecidableEq, Repr

structure Exact where
  numerator : Word → Int
  hCount : Nat

def word (i : Fin 4) : Word := BitVec.ofNat 2 i.val
def axis (i : Wire) : Word := BitVec.ofNat 2 (2 ^ i.val)
def bit (x : Word) (i : Wire) : Bool := x.getLsbD i.val

def initial (basis : Word) : Exact := ⟨fun x => if x = basis then 1 else 0, 0⟩

/-- Pointwise signed integer gate formulas. For H, pair with the amplitude
at input bit zero and one, then multiply the denominator by sqrt(2). -/
def step (gate : Gate) (v : Exact) : Exact :=
  match gate with
  | .x t => ⟨fun x => v.numerator (x ^^^ axis t), v.hCount⟩
  | .z t => ⟨fun x => sign (bit x t) * v.numerator x, v.hCount⟩
  | .cx c t => ⟨fun x => v.numerator (if bit x c then x ^^^ axis t else x), v.hCount⟩
  | .h t => ⟨fun x => v.numerator (x &&& (~~~axis t)) +
      sign (bit x t) * v.numerator (x ||| axis t), v.hCount + 1⟩

/-- A relation against mathematical pointwise gate semantics, separate from
certificate values and independent of compact transition computation. -/
def GateAction (gate : Gate) (before after : Exact) : Prop :=
  match gate with
  | .x t => after.hCount = before.hCount ∧ ∀ x,
      after.numerator x = before.numerator (x ^^^ axis t)
  | .z t => after.hCount = before.hCount ∧ ∀ x,
      after.numerator x = (if bit x t then -before.numerator x else before.numerator x)
  | .cx c t => after.hCount = before.hCount ∧ ∀ x,
      after.numerator x = (if bit x c then before.numerator (x ^^^ axis t) else before.numerator x)
  | .h t => after.hCount = before.hCount + 1 ∧ ∀ x,
      after.numerator x = (if bit x t then
        before.numerator (x &&& (~~~axis t)) - before.numerator (x ||| axis t)
        else before.numerator (x &&& (~~~axis t)) + before.numerator (x ||| axis t))

theorem step_sound (gate : Gate) (v : Exact) : GateAction gate v (step gate v) := by
  cases gate with
  | x t => exact ⟨rfl, fun _ => rfl⟩
  | z t =>
    refine ⟨rfl, fun x => ?_⟩
    cases h : bit x t <;> simp [step, h, sign]
  | cx c t =>
    refine ⟨rfl, fun x => ?_⟩
    cases h : bit x c <;> simp [step, h]
  | h t =>
    refine ⟨rfl, fun x => ?_⟩
    cases h : bit x t <;> simp [step, h, sign, Int.sub_eq_add_neg]

def execute (req : Request) : Exact := req.gates.foldl (fun v gate => step gate v) (initial req.initialBasis)

inductive GateChain : Exact → List Gate → Exact → Prop
  | nil (state : Exact) : GateChain state [] state
  | cons {state next last : Exact} {gate : Gate} {gates : List Gate} :
      GateAction gate state next → GateChain next gates last → GateChain state (gate :: gates) last

theorem fold_sound (gates : List Gate) (init : Exact) :
    GateChain init gates (gates.foldl (fun s g => step g s) init) := by
  induction gates generalizing init with
  | nil => exact GateChain.nil _
  | cons g gs ih => exact GateChain.cons (step_sound g init) (ih _)

def supported (req : Request) : Bool :=
  decide (req.gates.length ≤ 64 ∧ req.amplitudeQueries.length ≤ 32 ∧ req.marginalQueries.length ≤ 32) &&
  req.gates.all (fun
    | .cx control target => decide (control ≠ target)
    | _ => true) &&
  req.marginalQueries.all (fun q => q.outcome &&& q.mask == q.outcome)

structure Amplitude where
  numerator : Int
  denominatorPower : Nat
  deriving DecidableEq, Repr

structure Probability where
  numerator : Nat
  denominatorPower : Nat
  deriving DecidableEq, Repr

/-- Exact comparison of a / sqrt(2)^k and b / sqrt(2)^l: enforce sign
and cross-multiply the squares. There is no floating-point equality. -/
def SignedEqual (a b : Int) (k l : Nat) : Prop :=
  a.sign = b.sign ∧ a * a * (2 : Int)^l = b * b * (2 : Int)^k

instance (a b : Int) (k l : Nat) : Decidable (SignedEqual a b k l) :=
  inferInstanceAs (Decidable (_ ∧ _))

def amplitude (v : Exact) (x : Word) : Amplitude := ⟨v.numerator x, v.hCount⟩

def marginalMass (v : Exact) (q : Marginal) : Nat :=
  ((List.finRange 4).map (fun i =>
    let x := word i
    if x &&& q.mask == q.outcome then (v.numerator x).natAbs ^ 2 else 0)).sum

def probability (v : Exact) (q : Marginal) : Probability := ⟨marginalMass v q, v.hCount⟩

structure CompactWitness where
  rank : Fin 3
  state : State 2 rank.val
  independenceRows : Fin rank.val → Word
  fullClaims : Fin 4 → Claim 2 rank.val

structure Certificate where
  echo : Request
  prefixes : List CompactWitness
  terminal : CompactWitness
  amplitudeAnswers : List Amplitude
  marginalAnswers : List Probability

def allPairs (c : CompactWitness) : List (Word × Claim 2 c.rank.val) :=
  (List.finRange 4).map (fun i => (word i, c.fullClaims i))

def checkState (c : CompactWitness) : Bool :=
  let pairs := allPairs c
  SharkByte.TerminalWitness.verify c.state (pairs.map Prod.fst) c.independenceRows
    (pairs.map Prod.snd)

def checkDense (c : CompactWitness) (v : Exact) : Bool :=
  every 4 (fun i => decide (SignedEqual (c.fullClaims i).numerator (v.numerator (word i))
    c.rank.val v.hCount))

def checkCompact (c : CompactWitness) (v : Exact) : Bool := checkState c && checkDense c v

def checkPrefixes : Exact → List Gate → List CompactWitness → Bool
  | _, [], [] => true
  | v, gate :: gates, proof :: proofs =>
    let next := step gate v
    checkCompact proof next && checkPrefixes next gates proofs
  | _, _, _ => false

def verify (req : Request) (c : Certificate) : Bool :=
  if supported req && decide (c.echo = req) then
    let init := initial req.initialBasis
    let v := execute req
    checkPrefixes init req.gates c.prefixes &&
    checkCompact c.terminal v &&
    decide (c.amplitudeAnswers = req.amplitudeQueries.map (amplitude v)) &&
    decide (c.marginalAnswers = req.marginalQueries.map (probability v))
  else false

theorem paired_claim_correct {n r : Nat} (st : State n r) (pairs : List (BitVec n × Claim n r))
    (h : ClaimsCorrect st (pairs.map Prod.fst) (pairs.map Prod.snd)) :
    ∀ p ∈ pairs, ClaimCorrect st p.1 p.2 := by
  induction pairs with
  | nil => simp
  | cons p ps ih =>
    intro q hq
    rcases List.mem_cons.mp hq with e | hmem
    · subst q
      exact h.1
    · exact ih h.2 q hmem

theorem checkState_sound (c : CompactWitness) (h : checkState c = true) (i : Fin 4) :
    ClaimCorrect c.state (word i) (c.fullClaims i) := by
  have checked := SharkByte.TerminalWitness.verify_sound _ _ _ _ h
  exact paired_claim_correct c.state (allPairs c) checked.2.2 _
    (List.mem_map.mpr ⟨i, List.mem_finRange i, rfl⟩)

def CompactAgrees (c : CompactWitness) (v : Exact) : Prop :=
  Independent (fun j => unpack (c.state.columns j)) ∧ ∀ i : Fin 4,
    SignedEqual (selected (unpack c.state.offset) (fun j => unpack (c.state.columns j))
      (phase c.state) (unpack (word i))) (v.numerator (word i)) c.rank.val v.hCount

theorem checkCompact_sound (c : CompactWitness) (v : Exact)
    (h : checkCompact c v = true) : CompactAgrees c v := by
  have ⟨hstate, hdense⟩ := Bool.and_eq_true_iff.mp h
  have checked := SharkByte.TerminalWitness.verify_sound _ _ _ _ hstate
  refine ⟨checked.2.1, fun i => ?_⟩
  have hac := (checkState_sound c hstate i).2
  have hd := of_decide_eq_true (every_true.mp hdense i)
  rwa [hac] at hd

/-- A witness paired to each exact gate transition, in order; both lists
must end together. Independence and signed compact agreement were checked
against the exact dense state at that step. -/
inductive CertifiedChain : Exact → List Gate → List CompactWitness → Exact → Prop
  | nil (state : Exact) : CertifiedChain state [] [] state
  | cons {state next last : Exact} {gate : Gate} {gates : List Gate}
      {proof : CompactWitness} {proofs : List CompactWitness} :
      GateAction gate state next → CompactAgrees proof next →
      CertifiedChain next gates proofs last →
      CertifiedChain state (gate :: gates) (proof :: proofs) last

theorem checkPrefixes_sound (init : Exact) (gates : List Gate) (proofs : List CompactWitness)
    (h : checkPrefixes init gates proofs = true) :
    CertifiedChain init gates proofs (gates.foldl (fun s g => step g s) init) := by
  induction gates generalizing init proofs with
  | nil =>
    cases proofs with
    | nil => exact CertifiedChain.nil _
    | cons => simp [checkPrefixes] at h
  | cons g gs ih =>
    cases proofs with
    | nil => simp [checkPrefixes] at h
    | cons p ps =>
      simp only [checkPrefixes, Bool.and_eq_true_iff] at h
      exact CertifiedChain.cons (step_sound g init) (checkCompact_sound _ _ h.1) (ih _ _ h.2)

/-- Composed kernel-checked correctness: request identity and admission; all
exact gate transitions and their ordered compact prefix witnesses; signed
agreement of the terminal compact state at all four physical indices; exact
ordered amplitude and probability answers derived from that chain. -/
theorem verify_sound (req : Request) (c : Certificate) (h : verify req c = true) :
    let v := execute req
    supported req = true ∧ c.echo = req ∧
    CertifiedChain (initial req.initialBasis) req.gates c.prefixes v ∧
    CompactAgrees c.terminal v ∧
    c.amplitudeAnswers = req.amplitudeQueries.map (amplitude v) ∧
    c.marginalAnswers = req.marginalQueries.map (probability v) := by
  unfold verify at h
  split at h
  · rename_i admitted
    have ⟨hs, he⟩ := Bool.and_eq_true_iff.mp admitted
    simp only [Bool.and_eq_true_iff, decide_eq_true_eq] at h
    obtain ⟨⟨⟨hprefix, hterminal⟩, hamp⟩, hmarg⟩ := h
    exact ⟨hs, of_decide_eq_true he, checkPrefixes_sound _ _ _ hprefix,
      checkCompact_sound _ _ hterminal, hamp, hmarg⟩
  · contradiction

#print axioms step_sound
#print axioms fold_sound
#print axioms paired_claim_correct
#print axioms checkState_sound
#print axioms checkCompact_sound
#print axioms checkPrefixes_sound
#print axioms verify_sound

end SharkByte.TwoWireAudit
