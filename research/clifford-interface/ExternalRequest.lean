import Scw3Mathematics

/-! Invert the accepted authoritative request at the field boundary.
The validator's input is the request AST retained by the byte-facing checker;
the official canonical serializer is matched against the separately supplied
expected bytes, not against another value proposed by a certificate producer. -/
namespace SharkByte.ExternalRequest

open Sharkbyte.Scw3
open SharkByte.Scw3Mathematics
open SharkByte.CheckedBridge
open SharkByte.OrderedTerminal

abbrev ProjectionShape := Nat × Nat × List Nat × List (List Nat × Nat)

structure Projection where
  width : Nat
  basis : Nat
  gates : List GateImage
  amplitudes : List Nat
  marginals : List MarginalQueryImage
  policy : String
  schema : String

def gateValue (g : GateImage) : Value := .array [.text g.1, .array (g.2.map Value.uint)]

def marginalValue (q : MarginalQueryImage) : Value :=
  .object [("outcome", .uint q.2), ("wires", .array (q.1.map Value.uint))]

def rebuild (p : Projection) : Value :=
  .object [
    ("amplitude_queries", .array (p.amplitudes.map Value.uint)),
    ("circuit", .object [
      ("gates", .array (p.gates.map gateValue)),
      ("initial_basis", .uint p.basis), ("qubits", .uint p.width)]),
    ("policy", .text p.policy),
    ("probability_queries", .array (p.marginals.map marginalValue)),
    ("schema", .text p.schema)]

def shape (p : Projection) : ProjectionShape :=
  (p.width, (p.gates.filter (fun g => g.1 == "h")).length, p.amplitudes, p.marginals)

/-- Sequence decoding carries an identity of the complete original list;
no tuple can be sorted, dropped, duplicated or substituted. -/
def ordered {α : Type} {render : α → Value}
    (read : (x : Value) → Except String {a : α // x = render a}) :
    (xs : List Value) → Except String {out : List α // xs = out.map render}
  | [] => .ok ⟨[], rfl⟩
  | x :: xs => do
    let a ← read x
    let as ← ordered read xs
    return ⟨a.val :: as.val, by simp only [List.map_cons, ← a.property, ← as.property]⟩

def readWord : (v : Value) → Except String {n : Nat // v = .uint n}
  | .uint n => .ok ⟨n, rfl⟩
  | _ => .error "expected an unsigned request word"

def readGate : (v : Value) → Except String {g : GateImage // v = gateValue g}
  | .array [.text name, .array wires] => do
    let w ← ordered readWord wires
    return ⟨(name, w.val), by simp only [gateValue, ← w.property]⟩
  | _ => .error "malformed ordered request gate"

def readMarginal : (v : Value) → Except String {q : MarginalQueryImage // v = marginalValue q}
  | .object [("outcome", .uint o), ("wires", .array wires)] => do
    let w ← ordered readWord wires
    return ⟨(w.val, o), by simp only [marginalValue, ← w.property]⟩
  | _ => .error "malformed ordered request marginal"

def readLiteral : (v : Value) → Except String {p : Projection // v = rebuild p}
  | .object [
      ("amplitude_queries", .array aa),
      ("circuit", .object [
        ("gates", .array gs), ("initial_basis", .uint b), ("qubits", .uint n)]),
      ("policy", .text p),
      ("probability_queries", .array pp),
      ("schema", .text s)] => do
    let amps ← ordered readWord aa
    let gates ← ordered readGate gs
    let marg ← ordered readMarginal pp
    return ⟨⟨n, b, gates.val, amps.val, marg.val, p, s⟩, by
      simp only [rebuild, ← gates.property, ← amps.property, ← marg.property]⟩
  | _ => .error "malformed canonical request object"

def allowedGateNames : List String := ["x", "z", "cx", "h"]

def gateAdmission (width : Nat) (g : GateImage) : Bool :=
  allowedGateNames.contains g.1 &&
  decide (g.2.length = (if g.1 = "cx" then 2 else 1) ∧ g.2.Nodup) &&
  g.2.all (fun q => decide (q < width))

def marginalAdmission (width : Nat) (q : MarginalQueryImage) : Bool :=
  decide (q.1.length ≤ width ∧ q.2 < 2 ^ q.1.length ∧ q.1.Nodup) &&
  q.1.all (fun w => decide (w < width))

structure Admission (p : Projection) : Prop where
  width : 0 < p.width ∧ p.width ≤ 1000
  basis : p.basis < 2 ^ p.width
  gatesCap : p.gates.length ≤ 4096
  hCap : (p.gates.filter (fun g => g.1 == "h")).length ≤ 1024
  queryCaps : p.amplitudes.length ≤ 32 ∧ p.marginals.length ≤ 32
  uniqueQueries : p.amplitudes.Nodup ∧ p.marginals.Nodup
  gates : ∀ g ∈ p.gates, g.1 ∈ allowedGateNames ∧
    (g.2.length = (if g.1 = "cx" then 2 else 1) ∧ g.2.Nodup) ∧
    ∀ w ∈ g.2, w < p.width
  amplitudes : ∀ a ∈ p.amplitudes, a < 2 ^ p.width
  marginals : ∀ q ∈ p.marginals, (q.1.length ≤ p.width ∧ q.2 < 2 ^ q.1.length ∧ q.1.Nodup) ∧
    ∀ w ∈ q.1, w < p.width

def admissionCheck (p : Projection) : Bool :=
  decide ((0 < p.width ∧ p.width ≤ 1000) ∧ p.basis < 2 ^ p.width ∧
    p.gates.length ≤ 4096 ∧ (p.gates.filter (fun g => g.1 == "h")).length ≤ 1024 ∧
    (p.amplitudes.length ≤ 32 ∧ p.marginals.length ≤ 32) ∧
    (p.amplitudes.Nodup ∧ p.marginals.Nodup)) &&
  p.gates.all (gateAdmission p.width) &&
  p.amplitudes.all (fun a => decide (a < 2 ^ p.width)) &&
  p.marginals.all (marginalAdmission p.width)

theorem admissionCheck_sound (p : Projection) (h : admissionCheck p = true) : Admission p := by
  simp only [admissionCheck, Bool.and_eq_true_iff, decide_eq_true_eq, List.all_eq_true] at h
  obtain ⟨⟨⟨⟨hw, hb, hg, hh, hcaps, hu⟩, hgs⟩, ha⟩, hm⟩ := h
  refine ⟨hw, hb, hg, hh, hcaps, hu, ?_, ?_, ?_⟩
  · intro g hg
    have hs := hgs g hg
    simp only [gateAdmission, Bool.and_eq_true_iff, decide_eq_true_eq,
      List.contains_iff_mem, List.all_eq_true] at hs
    exact ⟨hs.1.1, hs.1.2, hs.2⟩
  · intro a ha'
    exact ha a ha'
  · intro q hq
    have ht := hm q hq
    simp only [marginalAdmission, Bool.and_eq_true_iff, decide_eq_true_eq,
      List.all_eq_true] at ht
    exact ⟨ht.1, ht.2⟩

structure Inverted (request : Value) where
  fields : Projection
  literal : request = rebuild fields
  shapeValidation : requestShape request = .ok (shape fields)
  admission : Admission fields
  policy : fields.policy = "sharkbyte-clifford-offline-bounded/v1"
  schema : fields.schema = "sharkbyte-offline-clifford-request/v2"

/-- The old request guard is run unchanged. Its computed widths, H count
and query lists must agree with the independently reconstructed literal. -/
def invert (request : Value) : Except String (Inverted request) := do
  let p ← readLiteral request
  match hs : requestShape request with
  | .error e => throw e
  | .ok actual =>
    if agrees : actual = shape p.val then
      if hp : p.val.policy = "sharkbyte-clifford-offline-bounded/v1" then
        if hv : p.val.schema = "sharkbyte-offline-clifford-request/v2" then
          if ha : admissionCheck p.val then
            return ⟨p.val, p.property, hs.trans (congrArg Except.ok agrees),
              admissionCheck_sound p.val ha, hp, hv⟩
          else throw "request exceeds the typed bounded admission policy"
        else throw "unrecognized request schema"
      else throw "unrecognized request policy"
    else throw "request shape disagrees with the retained literal"

structure TypedProjection (p : Projection) {v : Value} (accepted : AcceptedInputs v) : Prop where
  width : p.width = accepted.n
  basis : p.basis = accepted.basis.toNat
  gates : p.gates = accepted.gates.map gateImage
  amplitudes : p.amplitudes = accepted.queries.amplitudes.map BitVec.toNat
  marginals : p.marginals = accepted.queries.marginals.map
    (fun q => (wireList q, q.outcome.toNat))

instance (p : Projection) {v : Value} (a : AcceptedInputs v) :
    Decidable (TypedProjection p a) :=
  decidable_of_iff
    (p.width = a.n ∧ p.basis = a.basis.toNat ∧ p.gates = a.gates.map gateImage ∧
      p.amplitudes = a.queries.amplitudes.map BitVec.toNat ∧
      p.marginals = a.queries.marginals.map (fun q => (wireList q, q.outcome.toNat)))
    ⟨fun h => ⟨h.1, h.2.1, h.2.2.1, h.2.2.2.1, h.2.2.2.2⟩,
      fun h => ⟨h.width, h.basis, h.gates, h.amplitudes, h.marginals⟩⟩

structure BoundExternal {raw expected : ByteArray} (a : AcceptedBytes raw expected) where
  fields : Projection
  literalRequest : a.request = rebuild fields
  shapeValidation : requestShape a.request = .ok (shape fields)
  admission : Admission fields
  policy : fields.policy = "sharkbyte-clifford-offline-bounded/v1"
  schema : fields.schema = "sharkbyte-offline-clifford-request/v2"
  requestField : (envelopeFields a.ast >>= fun f => field f "request") = .ok a.request
  externalBytes : (canonical (rebuild fields)).toUTF8.data = (removeLF expected).data
  transportValidation : validate a.ast expected = .ok (a.digest, a.body)
  typed : TypedProjection fields a.mathematics

def bind {raw expected : ByteArray} (a : AcceptedBytes raw expected) : Except String (BoundExternal a) := do
  let v ← invert a.request
  if ht : TypedProjection v.fields a.mathematics then
    return ⟨v.fields, v.literal, v.shapeValidation, v.admission, v.policy, v.schema,
      a.envelopeRequest, by rw [← v.literal]; exact a.externalRequest, a.transport, ht⟩
  else throw "externally supplied request fields disagree with typed replay inputs"

def Agreement {raw expected : ByteArray} (a : AcceptedBytes raw expected) : Prop :=
  Nonempty (BoundExternal a)

def check {raw expected : ByteArray} (a : AcceptedBytes raw expected) : Bool :=
  match bind a with
  | .ok _ => true
  | .error _ => false

theorem check_sound {raw expected : ByteArray} (a : AcceptedBytes raw expected)
    (h : check a = true) : Agreement a := by
  cases e : bind a with
  | error msg => simp [check, e] at h
  | ok b => exact ⟨b⟩

theorem literal_gate_position (p : Projection) (i : Nat) :
    ((p.gates.map gateValue)[i]?) = (p.gates[i]?).map gateValue :=
  List.getElem?_map

theorem literal_marginal_position (p : Projection) (i : Nat) :
    ((p.marginals.map marginalValue)[i]?) = (p.marginals[i]?).map marginalValue :=
  List.getElem?_map

/-- Two levels of ordering are preserved: query position in the request
list, then physical-wire position inside the requested marginal tuple. -/
theorem typed_wire_position {n : Nat} (q : MarginalRequest n) (i : Fin q.width) :
    (wireList q)[i.val]? = some (q.wires i).val := by
  simp [wireList, i.isLt]

theorem typed_request_positions {raw expected : ByteArray} {a : AcceptedBytes raw expected}
    (b : BoundExternal a) (i : Nat) :
    b.fields.gates[i]? = (a.mathematics.gates[i]?).map gateImage ∧
    b.fields.amplitudes[i]? = (a.mathematics.queries.amplitudes[i]?).map BitVec.toNat ∧
    b.fields.marginals[i]? = (a.mathematics.queries.marginals[i]?).map
      (fun q => (wireList q, q.outcome.toNat)) := by
  simp [b.typed.gates, b.typed.amplitudes, b.typed.marginals]

#print axioms admissionCheck_sound
#print axioms check_sound
#print axioms literal_gate_position
#print axioms literal_marginal_position
#print axioms typed_wire_position
#print axioms typed_request_positions

end SharkByte.ExternalRequest
