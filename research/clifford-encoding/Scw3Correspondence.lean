import Scw3

/-! Phase 9: a checked canonical-byte witness for the existing SCW3 parser.
Its contract is over externally retained bytes, not a digest or generated input.
Proofs below concern acceptance by the additional check; unrestricted
parser/encoder roundtrip and Python decoder refinement are not claimed. -/

namespace Sharkbyte.Scw3.Correspondence

def emitCount (n bound : Nat) : Except String (Array UInt8) := do
  if n > bound || n >= 16384 then throw "SCW3 encoder count exceeds bound"
  if n < 128 then return #[UInt8.ofNat n]
  return #[UInt8.ofNat (128 + n % 128), UInt8.ofNat (n / 128)]

def emitText (s : String) : Except String (Array UInt8) := do
  let bytes := s.toUTF8.data
  if !bytes.all (· < 128) then throw "SCW3 encoder requires ASCII"
  return (← emitCount bytes.size 256) ++ bytes

def littleEndian (n : Nat) : Nat → Array UInt8
  | 0 => #[]
  | fuel + 1 =>
    if n == 0 then #[]
    else #[UInt8.ofNat (n % 256)] ++ littleEndian (n / 256) fuel

def emitValue (levels : Nat) (v : Value) : Except String (Array UInt8) := do
  let levels + 1 := levels | throw "SCW3 encoder nesting limit"
  match v with
  | .minusOne => return #[129]
  | .uint n =>
    if n < 128 then return #[UInt8.ofNat n]
    if n >= 2^1000 then throw "SCW3 encoder integer exceeds width"
    let bytes := littleEndian n 125
    return #[128] ++ (← emitCount bytes.size 125) ++ bytes
  | .text s => return #[130] ++ (← emitText s)
  | .array xs =>
    let mut bytes := #[131] ++ (← emitCount xs.length 4096)
    for x in xs do
      bytes := bytes ++ (← emitValue levels x)
    return bytes
  | .object fields =>
    let mut bytes := #[132] ++ (← emitCount fields.length 64)
    let mut prev : Option String := none
    for (key, value) in fields do
      if prev.any (fun p => !(p < key)) then throw "SCW3 encoder unordered keys"
      bytes := bytes ++ (← emitText key) ++ (← emitValue levels value)
      prev := some key
    return bytes

def encode (v : Value) : Except String (Array UInt8) := do
  let bytes := #[83, 67, 87, 51] ++ (← emitValue 17 v)
  if bytes.size > 2 * 1024 * 1024 then throw "SCW3 encoder byte limit"
  return bytes

def checked (raw : ByteArray) : Except String Value := do
  let value ← parse raw
  let bytes ← encode value
  if bytes != raw.data then throw "re-encoded SCW3 differs from retained bytes"
  return value

theorem checked_parser_encoder {raw : ByteArray} {v : Value}
    (accepted : checked raw = .ok v) :
    parse raw = .ok v ∧ encode v = .ok raw.data := by
  unfold checked at accepted
  cases hp : parse raw with
  | error e => simp [hp, bind, Except.bind] at accepted
  | ok parsed =>
    cases he : encode parsed with
    | error e => simp [hp, he, bind, Except.bind] at accepted
    | ok bytes =>
      by_cases equal : bytes = raw.data
      · have eqv : parsed = v := by simpa [hp, he, equal, bind, Except.bind, pure, Except.pure] using accepted
        subst v
        exact ⟨rfl, equal ▸ he⟩
      · simp [hp, he, equal, bind, Except.bind] at accepted

theorem parser_exact_frame {raw : ByteArray} {v : Value}
    (accepted : parse raw = .ok v) :
    raw.size ≤ 2 * 1024 * 1024 ∧
    (raw.extract 0 4).data = #[83, 67, 87, 51] ∧
    ∃ fuel, (readValue raw 17).run (4, 262144) = .ok (v, (raw.size, fuel)) := by
  unfold parse at accepted
  by_cases cap : raw.size ≤ 2 * 1024 * 1024
  · by_cases magic : raw.data.extract 0 4 = #[83, 67, 87, 51]
    · cases hr : (readValue raw 17).run (4, 262144) with
      | error e => simp [Nat.not_lt.mpr cap, magic, hr, bind, Except.bind] at accepted
      | ok out =>
        obtain ⟨parsed, pos, fuel⟩ := out
        by_cases endPos : pos = raw.size
        · have eqv : parsed = v := by
            simpa [Nat.not_lt.mpr cap, magic, hr, endPos, bind, Except.bind, pure, Except.pure] using accepted
          subst v
          subst pos
          exact ⟨cap, by simpa using magic, fuel, rfl⟩
        · simp [Nat.not_lt.mpr cap, magic, hr, endPos, bind, Except.bind] at accepted
    · simp [Nat.not_lt.mpr cap, magic, bind, Except.bind] at accepted
  · have over : 2 * 1024 * 1024 < raw.size := Nat.lt_of_not_ge cap
    simp [over, bind, Except.bind] at accepted

/-- The limits are those of the already deployed SCW3 format. In particular the
reader's initial fuel is 262144, and the result's cursor is the full input length. -/
theorem retained_bytes_sound {raw : ByteArray} {v : Value}
    (accepted : checked raw = .ok v) :
    raw.size ≤ 2097152 ∧ (raw.extract 0 4).data = #[83, 67, 87, 51] ∧
    (∃ fuel, (readValue raw 17).run (4, 262144) = .ok (v, (raw.size, fuel))) ∧
    encode v = .ok raw.data := by
  obtain ⟨parsed, encoded⟩ := checked_parser_encoder accepted
  obtain ⟨within, magic, ended⟩ := parser_exact_frame parsed
  exact ⟨within, magic, ended, encoded⟩

/-- A second successful check on the same retained byte array cannot substitute
or omit fields in the decoded AST, regardless of what an external producer claims. -/
theorem no_ast_substitution {raw : ByteArray} {a b : Value}
    (acceptedA : checked raw = .ok a) (acceptedB : checked raw = .ok b) :
    a = b := Except.ok.inj (acceptedA.symm.trans acceptedB)

/-- Across successful checks, identical canonical encodings identify identical
ASTs. This is not a claim about unchecked inputs to the encoder. -/
theorem checked_image_injective {rawA rawB : ByteArray} {a b : Value}
    (acceptedA : checked rawA = .ok a) (acceptedB : checked rawB = .ok b)
    (same : encode a = encode b) : a = b := by
  have bytes : rawA.data = rawB.data := Except.ok.inj
    ((checked_parser_encoder acceptedA).2.symm.trans
      (same.trans (checked_parser_encoder acceptedB).2))
  cases rawA with
  | mk aa =>
    cases rawB with
    | mk bb =>
      change aa = bb at bytes
      subst bb
      exact no_ast_substitution acceptedA acceptedB

private theorem bind_success {x : Except String α} {next : α → Except String β} {out : β}
    (ok : (x >>= next) = .ok out) :
    ∃ a, x = .ok a ∧ next a = .ok out := by
  cases x with
  | error e => simp [bind, Except.bind] at ok
  | ok a => exact ⟨a, rfl, ok⟩

/-- The independently provided request is compared with the validated object's
own request field, byte for byte after stripping at most one terminal LF. -/
theorem validate_external_request {v : Value} {expected : ByteArray} {result : String × String}
    (accepted : validate v expected = .ok result) :
    ∃ outer req shape,
      obj v ["amplitude_witnesses", "amplitudes", "hadamards", "probabilities",
             "probability_witnesses", "projections", "record_sha256", "request", "schema", "state"]
        = .ok outer ∧
      field outer "request" = .ok req ∧
      (canonical req).toUTF8.data = (removeLF expected).data ∧
      (removeLF expected).size ≤ 256 * 1024 ∧ requestShape req = .ok shape := by
  unfold validate at accepted
  obtain ⟨outer, hOuter, h⟩ := bind_success accepted
  obtain ⟨schema, _, h⟩ := bind_success h
  obtain ⟨unitVal, _, h⟩ := bind_success h
  obtain ⟨req, hReq, h⟩ := bind_success h
  by_cases within : (removeLF expected).size ≤ 256*1024
  · by_cases same : (canonical req).toUTF8.data = (removeLF expected).data
    · simp only [Nat.not_lt.mpr within, same, decide_false, Bool.false_or, bne_self_eq_false,
                 bind, Except.bind] at h
      obtain ⟨shape, hShape, _⟩ := bind_success h
      exact ⟨outer, req, shape, hOuter, hReq, same, within, hShape⟩
    · simp at same
      simp [Nat.not_lt.mpr within, same, bind, Except.bind] at h
  · have over : 256*1024 < (removeLF expected).size := Nat.lt_of_not_ge within
    simp [over, bind, Except.bind] at h

#print axioms checked_parser_encoder
#print axioms parser_exact_frame
#print axioms retained_bytes_sound
#print axioms no_ast_substitution
#print axioms checked_image_injective
#print axioms validate_external_request

end Sharkbyte.Scw3.Correspondence
