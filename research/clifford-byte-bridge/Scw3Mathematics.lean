import Scw3Correspondence
import OriginalSemantics
import ProjectionTranslation
import TerminalStateBinding
import CheckedBridge

/-! Executable, additive bridge for existing SCW3 certificates. The
independent expected request remains canonical JSON. No producer code or
Python decoding is called by this mathematical adapter. -/
namespace SharkByte.Scw3Mathematics
open Sharkbyte.Scw3
open SharkByte.ScalableTransition
open SharkByte.OrderedTerminal
open SharkByte.ScalableCircuit

def guardedFin (n val : Nat) (label : String) : Except String (Fin n) :=
  if h : val < n then .ok ⟨val, h⟩ else .error ("index does not fit: " ++ label)

def guardedWord (n val : Nat) (label : String) : Except String (BitVec n) :=
  if val < 2^n then .ok (BitVec.ofNat n val) else .error ("word does not fit: " ++ label)

def numbers (v : Value) (maxValue : Nat) (label : String) : Except String (List Nat) :=
  (arr v label).bind (fun xs => xs.mapM (fun x => nat x maxValue label))

def gate (n : Nat) (v : Value) : Except String (Gate n) := do
  let [name, operands] ← arr v "gate" | throw "wrong gate fields"
  let op ← text name "gate name"
  let ws ← wires operands n
  match op, ws with
  | "x", [i] => return .x (← guardedFin n i "X wire")
  | "z", [i] => return .z (← guardedFin n i "Z wire")
  | "h", [i] => return .h (← guardedFin n i "H wire")
  | "cx", [i,j] => return .cx (← guardedFin n i "CX control") (← guardedFin n j "CX target")
  | _, _ => throw "not an admitted ordered gate"

def readHint (n : Nat) (v : Value) : Except String (Hint n) := do
  let [k,x] ← arr v "Hadamard witness" | throw "bad Hadamard witness shape"
  let kind ← nat k 1 "Hadamard kind"
  let d ← nat x (2^n-1) "Hadamard mask"
  if kind == 0 then return .grow (← guardedWord n d "span separator")
  let some pivot := (List.range n).find? (fun i => d.testBit i) |
    throw "zero contraction direction"
  return .contract d pivot

def hints {n : Nat} : List (Gate n) → List Value → Except String (List (Hint n))
  | [], [] => .ok []
  | [], _::_ => .error "extra Hadamard witnesses"
  | .h _ :: _, [] => .error "missing Hadamard witness"
  | .h _ :: gs, w :: ws => do
    let h ← readHint n w
    return h :: (← hints gs ws)
  | _ :: gs, ws => do
    return .plain :: (← hints gs ws)

def query (n : Nat) (p : List Nat × Nat) : Except String (MarginalRequest n) := do
  let list ← p.1.mapM (fun i => guardedFin n i "marginal wire")
  let out ← guardedWord list.length p.2 "marginal outcome"
  return ⟨list.length, fun i => list.get i, out⟩

def readState (n : Nat) (v : Value) : Except String TerminalStateBinding.RawState := do
  let r ← stateRank v n
  let f ← obj v ["columns","global_phase","linear","offset","rows"]
  let offset ← nat (← field f "offset") (2^n-1) "offset"
  let columns ← numbers (← field f "columns") (2^n-1) "columns"
  let c ← nat (← field f "global_phase") 1 "global phase"
  let l ← nat (← field f "linear") (2^r-1) "linear phase"
  let rows ← numbers (← field f "rows") (2^r-1) "quadratic rows"
  return {offset := offset, columns := columns, phaseConstant := c, linear := l, rows := rows}

def readAmplitude (n r : Nat) (claim proof : Value) : Except String (TerminalWitness.Claim n r) := do
  let f ← obj claim ["basis","denominator_sqrt2_power","sign"]
  let s ← field f "sign"
  let sign : Int ← match s with
    | .minusOne => pure (-1)
    | .uint 0 => pure 0
    | .uint 1 => pure 1
    | _ => throw "unrecognized amplitude sign"
  let exponent ← nat (← field f "denominator_sqrt2_power") n "amplitude exponent"
  -- Typed terminal uses the common state denominator even for exact zero.
  if exponent != (if sign == 0 then 0 else r) then throw "amplitude exponent disagrees with final rank"
  let [k,d] ← arr proof "amplitude witness" | throw "bad amplitude witness shape"
  let kind ← nat k 1 "amplitude witness kind"
  let mask ← nat d (2^n-1) "amplitude witness mask"
  let w ← if kind == 1 then
    pure (.coordinate (← guardedWord r mask "amplitude coordinates"))
    else pure (.separator (← guardedWord n mask "amplitude separator"))
  return ⟨sign, r, w⟩

def readProjection (n r : Nat) (v : Value) : Except String ProjectionTranslation.ProjectionPayload := do
  let [is,ds,cs] ← arr v "projection" | throw "bad projection fields"
  let indices ← numbers is (r - 1) "projection indices"
  let duals ← numbers ds (2^n-1) "physical dual"
  let coords ← numbers cs (2^indices.length-1) "dependent coordinates"
  return ⟨indices,duals,coords⟩

def maskOf {n : Nat} (q : MarginalRequest n) : Nat :=
  ((List.finRange q.width).map (fun i => 2^(q.wires i).val)).foldl (· + ·) 0

def marginalProofs {n : Nat} (r : Nat) (ps : List (Nat × ProjectionTranslation.ProjectionPayload)) :
    (qs : List (MarginalRequest n)) → List Value → List Value → Except String (MarginalProofs r qs)
  | [], [], [] => .ok .nil
  | q :: qs, v :: vs, w :: ws => do
    let some rp := ps.lookup (maskOf q) | throw "missing unique projection proof"
    let f ← obj v ["denominator_power_of_two","numerator","outcome","wires"]
    let num ← nat (← field f "numerator") 1 "marginal numerator"
    let pow ← nat (← field f "denominator_power_of_two") q.width "marginal exponent"
    let [k,d] ← arr w "marginal witness" | throw "wrong marginal witness shape"
    let kind ← nat k 1 "marginal witness kind"
    let bits ← nat d (2^n-1) "marginal witness mask"
    let some p := ProjectionTranslation.translateMarginal r q rp num pow kind bits |
      throw "projection or marginal witness cannot be translated at the declared width"
    let tail ← marginalProofs r ps qs vs ws
    return .cons p tail
  | _, _, _ => .error "missing or extra ordered marginal proofs"

def envelopeFields (v : Value) : Except String (Fields Value) :=
  obj v ["amplitude_witnesses","amplitudes","hadamards","probabilities",
    "probability_witnesses","projections","record_sha256","request","schema","state"]

def spanWire (n : Nat) (v : Value) : Except String (Nat × Nat) := do
  let [kind, mask] ← arr v "literal witness" | throw "invalid witness shape"
  return (← nat kind 1 "literal witness kind", ← nat mask (2^n-1) "literal witness mask")

def literalSign (s : Value) : Except String Int :=
  match s with
  | .minusOne => .ok (-1)
  | .uint 0 => .ok 0
  | .uint 1 => .ok 1
  | _ => .error "invalid literal amplitude sign"

def extractOriginal (v : Value) : Except String CheckedBridge.Original := do
  let f ← envelopeFields v
  let rq ← field f "request"
  let (n, _, _, _) ← requestShape rq
  let a ← obj rq ["amplitude_queries","circuit","policy","probability_queries","schema"]
  let circ ← obj (← field a "circuit") ["gates","initial_basis","qubits"]
  let initialWord ← nat (← field circ "initial_basis") (2^n-1) "initial basis"
  let rawGates ← (← arr (← field circ "gates") "gates").mapM (fun v => do
    let [op, ops] ← arr v "raw gate" | throw "invalid raw gate fields"
    return (← text op "gate", ← wires ops n))
  let rawAmplitudes ← (← arr (← field f "amplitudes") "literal amplitude claims").mapM (fun v => do
    let af ← obj v ["basis","denominator_sqrt2_power","sign"]
    return (← nat (← field af "basis") (2^n-1) "basis", ← literalSign (← field af "sign"),
      ← nat (← field af "denominator_sqrt2_power") n "amplitude exponent"))
  let rawMarginals ← (← arr (← field f "probabilities") "literal marginal claims").mapM (fun v => do
    let mf ← obj v ["denominator_power_of_two","numerator","outcome","wires"]
    return (← probabilitySpec mf n, ← nat (← field mf "numerator") 1 "marginal numerator",
      ← nat (← field mf "denominator_power_of_two") n "marginal exponent"))
  let h ← (← arr (← field f "hadamards") "literal Hadamard witnesses").mapM (spanWire n)
  let w ← (← arr (← field f "amplitude_witnesses") "literal amplitude witnesses").mapM (spanWire n)
  let m ← (← arr (← field f "probability_witnesses") "literal marginal witnesses").mapM (spanWire n)
  let state ← readState n (← field f "state")
  let rawProjection ← (← arr (← field f "projections") "literal projections").mapM (fun v => do
    let [is,ds,cs] ← arr v "literal projection" | throw "invalid raw projection shape"
    return (← numbers is n "indices", ← numbers ds (2^n-1) "projection duals",
      ← numbers cs (2^n-1) "projected coordinates"))
  return ⟨n, initialWord, rawGates, rawAmplitudes, rawMarginals, h, w, m, rawProjection, state⟩

structure AcceptedInputs (v : Value) where
  original : CheckedBridge.Original
  source : extractOriginal v = .ok original
  n : Nat
  r : Nat
  basis : BitVec n
  gates : List (Gate n)
  hints : List (Hint n)
  queries : Queries n
  results : Results r queries
  checked : CheckedBridge.check original basis gates hints queries results = true

def translateMath (v : Value) (original : CheckedBridge.Original)
    (extracted : extractOriginal v = .ok original) : Except String (AcceptedInputs v) := do
  let f ← envelopeFields v
  let rq ← field f "request"
  let (n, _, aa, pp) ← requestShape rq
  let a ← obj rq ["amplitude_queries","circuit","policy","probability_queries","schema"]
  let c ← obj (← field a "circuit") ["gates","initial_basis","qubits"]
  let initialWord ← nat (← field c "initial_basis") (2^n-1) "initial basis"
  let basis ← guardedWord n initialWord "initial basis"
  let gates ← (← arr (← field c "gates") "gates").mapM (gate n)
  let wh ← hints gates (← arr (← field f "hadamards") "Hadamard witnesses")
  let aq ← aa.mapM (fun x => guardedWord n x "amplitude query")
  let pq ← pp.mapM (query n)
  let qs : Queries n := ⟨aq, pq⟩
  let rawState ← readState n (← field f "state")
  let some final := replay (initial basis) gates wh | throw "rejected compact circuit replay/Hadamard proof"
  let r := final.1
  let compact := NormalizeModel.toPackedState final.2
  if !TerminalStateBinding.check rawState compact then throw "advertised terminal state does not match checked replay"
  let some rows := ProjectionTranslation.deriveDuals compact | throw "unable to derive independent terminal duals"
  let amps ← arr (← field f "amplitudes") "amplitudes"
  let ampW ← arr (← field f "amplitude_witnesses") "amplitude witnesses"
  if amps.length != qs.amplitudes.length || amps.length != ampW.length then
    throw "missing or extra ordered amplitude proofs"
  let ac ← (amps.zip ampW).mapM (fun (a,w) => readAmplitude n r a w)
  let proj ← (← arr (← field f "projections") "projections").mapM (readProjection n r)
  let masks := (masksWithWidths pp).map (·.1)
  if proj.length != masks.length then throw "missing or extra projection proofs"
  let mc ← marginalProofs r (masks.zip proj) qs.marginals
    (← arr (← field f "probabilities") "probabilities")
    (← arr (← field f "probability_witnesses") "probability witnesses")
  let results : Results r qs := ⟨rows, ac, mc⟩
  if h : CheckedBridge.check original basis gates wh qs results = true then
    return ⟨original, extracted, n, r, basis, gates, wh, qs, results, h⟩
  else throw "rejected ordered binding, signed amplitude or exact projected marginal proof"

def checkMath (v : Value) : Except String (AcceptedInputs v) :=
  match h : extractOriginal v with
  | .error reason => .error reason
  | .ok original => translateMath v original h

/-- Proof-bearing executable boundary: equality to retained bytes is checked
by the independent encoder; the expected request is matched byte-for-byte
(up to the existing single LF rule) before mathematical verification. -/
structure AcceptedBytes (raw expected : ByteArray) where
  ast : Value
  request : Value
  digest : String
  body : String
  retained : Correspondence.checked raw = .ok ast
  envelopeRequest : (envelopeFields ast >>= fun f => field f "request") = .ok request
  externalRequest : (canonical request).toUTF8.data = (removeLF expected).data
  transport : validate ast expected = .ok (digest, body)
  mathematics : AcceptedInputs ast

def acceptBytes (raw expected : ByteArray) : Except String (AcceptedBytes raw expected) :=
  match h : Correspondence.checked raw with
  | .error reason => .error reason
  | .ok ast =>
    match hr : (envelopeFields ast >>= fun f => field f "request") with
    | .error reason => .error reason
    | .ok request =>
      if he : (canonical request).toUTF8.data = (removeLF expected).data then
        match hv : validate ast expected with
        | .error reason => .error reason
        | .ok (digest, body) => do
          let math ← checkMath ast
          return ⟨ast, request, digest, body, h, hr, he, hv, math⟩
      else .error "externally supplied expected request differs byte-for-byte"

theorem acceptance_binds_inputs {raw expected : ByteArray} (accepted : AcceptedBytes raw expected) :
    Correspondence.encode accepted.ast = .ok raw.data ∧
    (canonical accepted.request).toUTF8.data = (removeLF expected).data ∧
    extractOriginal accepted.ast = .ok accepted.mathematics.original ∧
    CheckedBridge.check accepted.mathematics.original accepted.mathematics.basis
      accepted.mathematics.gates accepted.mathematics.hints accepted.mathematics.queries
      accepted.mathematics.results = true :=
  ⟨(Correspondence.checked_parser_encoder accepted.retained).2,
    accepted.externalRequest, accepted.mathematics.source, accepted.mathematics.checked⟩

/-- Stronger guarded checker acceptance implies the unchanged Phase 8
checker accepted the same typed circuit and claims. -/
theorem checked_implies_circuitCheck {n r : Nat} (original : CheckedBridge.Original)
    (basis : BitVec n) (gates : List (Gate n)) (hints : List (Hint n))
    (queries : Queries n) (results : Results r queries)
    (h : CheckedBridge.check original basis gates hints queries results = true) :
    circuitCheck basis gates hints queries results = true := by
  unfold CheckedBridge.check at h
  split at h
  · rename_i admitted
    have bound := (Bool.and_eq_true_iff.mp admitted).1
    rw [circuitCheck, bound]
    cases hs : replay (initial basis) gates hints with
    | none => simp [hs] at h
    | some stage =>
      obtain ⟨k, s⟩ := stage
      by_cases hr : k = r
      · subst k
        simp only [hs, dite_true, Bool.and_eq_true_iff] at h
        simpa only [dite_true, Bool.true_and] using h.2
      · simp [hs, hr] at h
  · contradiction

/-- Certifies the mathematical claims of the accepted retained binary
representation for the externally bound request. It depends on actual
guarded acceptance, not on an assumed good decoder witness or producer. -/
theorem byte_to_original_circuit {raw expected : ByteArray}
    {a : AcceptedBytes raw expected} (_ok : acceptBytes raw expected = .ok a) :
    let u := a.mathematics
    let exact := u.gates.foldl CircuitDenominator.originalStep
      (0, CircuitDenominator.exactBasis (TerminalWitness.unpack u.basis))
    Correspondence.encode a.ast = .ok raw.data ∧
    (canonical a.request).toUTF8.data = (removeLF expected).data ∧
    extractOriginal a.ast = .ok u.original ∧
    CheckedBridge.FieldsAgree u.original u.basis u.gates u.hints u.queries u.results ∧
    ∃ s : Model u.n u.r,
      replay (initial u.basis) u.gates u.hints = some ⟨u.r, s⟩ ∧
      Valid s ∧ OrderedActions frameAction (initial u.basis) u.gates ⟨u.r, s⟩ ∧
      ExactScale.Matches exact.1 u.r exact.2 (numerator s) ∧
      (∀ x, (¬ ∃ z, AffineFoundations.point s.offset s.columns z = x) → exact.2 x = 0) ∧
      OriginalSemantics.OriginalAmplitudes exact.1 exact.2 u.queries.amplitudes u.results.amplitudes ∧
      OriginalSemantics.OriginalMarginals s exact.1 exact.2 u.results.marginals := by
  let u := a.mathematics
  have hc := checked_implies_circuitCheck u.original u.basis u.gates u.hints
    u.queries u.results u.checked
  have hf := (CheckedBridge.accepted_original_circuit u.original u.basis u.gates u.hints
    u.queries u.results u.checked).1
  exact ⟨(Correspondence.checked_parser_encoder a.retained).2, a.externalRequest,
    u.source, hf, OriginalSemantics.accepted_original_circuit u.basis u.gates u.hints
      u.queries u.results hc⟩

#print axioms acceptance_binds_inputs
#print axioms checked_implies_circuitCheck
#print axioms byte_to_original_circuit

end SharkByte.Scw3Mathematics
