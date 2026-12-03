import Scw3Mathematics
import ExternalRequest

/-! Consolidate accepted bytes, ordered circuit mathematics, and exact
literal terminal-state binding for the same deterministic replay endpoint. -/
namespace SharkByte.ExternalSoundness

open Sharkbyte.Scw3
open SharkByte.AffineFoundations SharkByte.OrderedTerminal
open SharkByte.ScalableTransition SharkByte.ScalableCircuit
open SharkByte.Scw3Mathematics

def TerminalEndpoint {v : Value} (u : AcceptedInputs v) (s : Model u.n u.r) : Prop :=
  let exact := u.gates.foldl CircuitDenominator.originalStep
    (0, CircuitDenominator.exactBasis (TerminalWitness.unpack u.basis))
  replay (initial u.basis) u.gates u.hints = some ⟨u.r, s⟩ ∧
  terminalCheck (NormalizeModel.toPackedState s) u.queries u.results = true ∧
  (u.r ≤ u.n ∧ u.queries.amplitudes.length ≤ 32 ∧ u.queries.marginals.length ≤ 32) ∧
  Valid s ∧ OrderedActions frameAction (initial u.basis) u.gates ⟨u.r, s⟩ ∧
  ExactScale.Matches exact.1 u.r exact.2 (numerator s) ∧
  (∀ x, (¬ ∃ z, point s.offset s.columns z = x) → exact.2 x = 0) ∧
  ModelAmplitudes s u.queries.amplitudes u.results.amplitudes ∧
  ModelMarginals s u.results.marginals ∧
  OriginalSemantics.OriginalAmplitudes exact.1 exact.2
    u.queries.amplitudes u.results.amplitudes ∧
  OriginalSemantics.OriginalMarginals s exact.1 exact.2 u.results.marginals ∧
  u.original.state = TerminalStateBinding.encode (NormalizeModel.toPackedState s) ∧
  TerminalStateBinding.Bounded u.n u.r u.original.state ∧
  TerminalStateBinding.rawToState u.n u.r u.original.state = NormalizeModel.toPackedState s

/-- Soundness for the accepted retained data and canonical external request.
The transport field extracts a claimed digest and body; it does not itself
compute SHA-256 or establish authenticity. -/
def ByteConclusions {raw expected : ByteArray} (a : AcceptedBytes raw expected) : Prop :=
  let u := a.mathematics
  Correspondence.checked raw = .ok a.ast ∧
  Correspondence.encode a.ast = .ok raw.data ∧
  (envelopeFields a.ast >>= fun f => field f "request") = .ok a.request ∧
  (canonical a.request).toUTF8.data = (removeLF expected).data ∧
  validate a.ast expected = .ok (a.digest, a.body) ∧
  extractOriginal a.ast = .ok u.original ∧
  CheckedBridge.FieldsAgree u.original u.basis u.gates u.hints u.queries u.results ∧
  (0 < u.n ∧ u.n ≤ 1000 ∧ u.gates.length ≤ 4096 ∧
    (u.gates.filter isHadamard).length ≤ 1024) ∧
  (∀ x, numerator (initial u.basis).2 x =
    CircuitDenominator.exactBasis (TerminalWitness.unpack u.basis) x) ∧
  u.gates.length = u.hints.length ∧
  u.original.amplitudes.map Prod.fst = u.queries.amplitudes.map BitVec.toNat ∧
  u.original.probabilities.map Prod.fst =
    u.queries.marginals.map (fun q => (CheckedBridge.wireList q, q.outcome.toNat)) ∧
  ∃ s : Model u.n u.r, TerminalEndpoint u s

theorem replay_endpoint_unique {n r : Nat} (basis : BitVec n)
    (gates : List (Gate n)) (hints : List (Hint n)) (s t : Model n r)
    (hs : replay (initial basis) gates hints = some ⟨r, s⟩)
    (ht : replay (initial basis) gates hints = some ⟨r, t⟩) : s = t := by
  have he := Option.some.inj (hs.symm.trans ht)
  simpa using he

/-- The literal packed-state proof and the original-circuit proof refer
to one endpoint, proved using equality of their actual replay results. -/
theorem accepted_byte_conclusions {raw expected : ByteArray} {a : AcceptedBytes raw expected}
    (ok : acceptBytes raw expected = .ok a) : ByteConclusions a := by
  let u := a.mathematics
  obtain ⟨encoded, external, source, fieldsAgree, s, hs, valid, ordered, scale, off, originalA, originalM⟩ :=
    byte_to_original_circuit ok
  obtain ⟨_, limits, inputBasis, lengthAgree, orderedA, orderedM, t, ht, _, _, _,
      compactA, compactM, stateEq, stateBound, stateReconstruct⟩ :=
    CheckedBridge.accepted_original_circuit u.original u.basis u.gates u.hints u.queries
      u.results u.checked
  have same := replay_endpoint_unique u.basis u.gates u.hints s t hs ht
  subst t
  have headCheck := checked_implies_circuitCheck u.original u.basis u.gates u.hints
    u.queries u.results u.checked
  have acceptedTerminal : terminalCheck (NormalizeModel.toPackedState s) u.queries
      u.results = true := by
    have hs' : replay (initial u.basis) u.gates u.hints = some (⟨u.r, s⟩ : Frame u.n) := hs
    have ht := (Bool.and_eq_true_iff.mp headCheck).2
    simp only [hs', dite_true] at ht
    exact ht
  have hlimits := (terminalCheck_sound (NormalizeModel.toPackedState s)
    u.queries u.results acceptedTerminal).1
  refine ⟨a.retained, encoded, a.envelopeRequest, external, a.transport, source, fieldsAgree,
    limits, inputBasis, lengthAgree, orderedA, orderedM, s, hs, acceptedTerminal, ?_,
    valid, ordered, scale, off, compactA, compactM, originalA, originalM, stateEq, stateBound,
    stateReconstruct⟩
  exact hlimits.2.2

/-- A proof-bearing result from executing both byte acceptance and the
explicit external request projection. The latter is indexed by the exact
accepted byte value, not an unrelated request or typed proposal. -/
structure ExternallyAccepted (raw expected : ByteArray) where
  bytes : AcceptedBytes raw expected
  byteAccepted : acceptBytes raw expected = .ok bytes
  request : ExternalRequest.BoundExternal bytes
  requestAccepted : ExternalRequest.bind bytes = .ok request

def acceptExternal (raw expected : ByteArray) : Except String (ExternallyAccepted raw expected) :=
  match hb : acceptBytes raw expected with
  | .error reason => .error reason
  | .ok bytes =>
    match hr : ExternalRequest.bind bytes with
    | .error reason => .error reason
    | .ok req => .ok ⟨bytes, hb, req, hr⟩

/-- Explicitly bind the external request's version, policy, exact fields,
list positions, and advertised query records before stating the endpoint
mathematics. The definitions retain the canonical single-LF rule. -/
def ExternalConclusions {raw expected : ByteArray} (a : ExternallyAccepted raw expected) : Prop :=
  let b := a.bytes
  let u := b.mathematics
  let q := a.request.fields
  acceptBytes raw expected = .ok b ∧
  ExternalRequest.bind b = .ok a.request ∧
  b.request = ExternalRequest.rebuild q ∧
  requestShape b.request = .ok (ExternalRequest.shape q) ∧
  ExternalRequest.Admission q ∧
  q.policy = "sharkbyte-clifford-offline-bounded/v1" ∧
  q.schema = "sharkbyte-offline-clifford-request/v2" ∧
  (canonical (ExternalRequest.rebuild q)).toUTF8.data = (removeLF expected).data ∧
  ExternalRequest.TypedProjection q u ∧
  (∀ i : Nat, q.gates[i]? = (u.gates[i]?).map CheckedBridge.gateImage ∧
    q.amplitudes[i]? = (u.queries.amplitudes[i]?).map BitVec.toNat ∧
    q.marginals[i]? = (u.queries.marginals[i]?).map
      (fun m => (CheckedBridge.wireList m, m.outcome.toNat))) ∧
  (∀ m ∈ u.queries.marginals, ∀ i : Fin m.width,
    (CheckedBridge.wireList m)[i.val]? = some (m.wires i).val) ∧
  u.original.amplitudes.map Prod.fst = q.amplitudes ∧
  u.original.probabilities.map Prod.fst = q.marginals ∧
  ByteConclusions b

/-- Actual external acceptance alone implies exact request validation and
literal fields, original-circuit mathematics, and the same literal terminal
state. No parser, state, producer, witness or runtime correctness hypothesis
is added to the successful-execution premise. -/
theorem external_request_original_circuit {raw expected : ByteArray}
    {a : ExternallyAccepted raw expected} (_ok : acceptExternal raw expected = .ok a) :
    ExternalConclusions a := by
  let ext := a.request
  have hbytes := accepted_byte_conclusions a.byteAccepted
  have hordered := hbytes
  obtain ⟨_, _, _, _, _, _, _, _, _, _, orderedA, orderedM, _⟩ := hordered
  exact ⟨a.byteAccepted, a.requestAccepted, ext.literalRequest, ext.shapeValidation,
    ext.admission, ext.policy, ext.schema, ext.externalBytes, ext.typed,
    ExternalRequest.typed_request_positions ext,
    fun m _ i => ExternalRequest.typed_wire_position m i,
    orderedA.trans ext.typed.amplitudes.symm, orderedM.trans ext.typed.marginals.symm,
    hbytes⟩

#print axioms replay_endpoint_unique
#print axioms accepted_byte_conclusions
#print axioms external_request_original_circuit

end SharkByte.ExternalSoundness
