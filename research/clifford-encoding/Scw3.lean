/-! Independent framing, shape, request binding and integrity replay for archived SCW3.
    This is bounded executable Lean code, not a theorem about the Python implementation. -/

namespace Sharkbyte.Scw3

abbrev Fields (a : Type) := List (String × a)

inductive Value
  | uint (value : Nat)
  | minusOne
  | text (value : String)
  | array (values : List Value)
  | object (fields : List (String × Value))
  deriving Inhabited

abbrev Parser := StateT (Nat × Nat) (Except String)

def read (bytes : ByteArray) (count : Nat) : Parser ByteArray := do
  let (pos, fuel) ← get
  if pos + count > bytes.size then throw "truncated SCW3"
  set (pos + count, fuel)
  return bytes.extract pos (pos + count)

def readByte (bytes : ByteArray) : Parser Nat := do
  return (← read bytes 1)[0]!.toNat

def count (bytes : ByteArray) (bound : Nat) : Parser Nat := do
  let a ← readByte bytes
  let n ← if a < 128 then pure a else do
    let b ← readByte bytes
    if b == 0 || b >= 128 then throw "nonminimal SCW3 count"
    pure ((a - 128) + 128 * b)
  if n > bound then throw "SCW3 count exceeds its budget"
  return n

def readText (bytes : ByteArray) : Parser String := do
  let raw ← read bytes (← count bytes 256)
  if !raw.data.all (· < 128) then throw "non-ASCII SCW3 text"
  let some s := String.fromUTF8? raw | throw "invalid SCW3 text"
  return s

def readValue (bytes : ByteArray) (levels : Nat) : Parser Value := do
  let levels + 1 := levels | throw "SCW3 nesting budget exhausted"
  let (pos, fuel) ← get
  if fuel == 0 then throw "SCW3 node budget exhausted"
  set (pos, fuel - 1)
  let tag ← readByte bytes
  if tag < 128 then return .uint tag
  match tag with
  | 128 =>
    let raw ← read bytes (← count bytes 125)
    if raw.size == 0 || raw[raw.size - 1]! == 0 then throw "nonminimal SCW3 integer"
    let n := raw.data.foldr (fun b acc => b.toNat + 256 * acc) 0
    if n < 128 then throw "noncanonical SCW3 integer"
    return .uint n
  | 129 => return .minusOne
  | 130 => return .text (← readText bytes)
  | 131 =>
    let n ← count bytes (min 4096 (fuel - 1))
    let mut out := []
    for _ in [:n] do
      out := (← readValue bytes levels) :: out
    return .array out.reverse
  | 132 =>
    let n ← count bytes (min 64 (fuel - 1))
    let mut prev : Option String := none
    let mut out := []
    for _ in [:n] do
      let name ← readText bytes
      if prev.any (fun p => !(p < name)) then throw "duplicate or unordered SCW3 map key"
      prev := some name
      out := (name, ← readValue bytes levels) :: out
    return .object out.reverse
  | _ => throw "unknown SCW3 tag"

def parse (bytes : ByteArray) : Except String Value := do
  if bytes.size > 2 * 1024 * 1024 then throw "SCW3 byte budget exceeded"
  if (bytes.extract 0 4).data != #[83, 67, 87, 51] then throw "invalid SCW3 magic"
  let (out, state) ← (readValue bytes 17).run (4, 262144)
  if state.1 != bytes.size then throw "trailing SCW3 bytes"
  return out

def hexDigit (n : Nat) : Char :=
  Char.ofNat (if n < 10 then 48 + n else 87 + n)

def quote (s : String) : String :=
  "\"" ++ String.join (s.toList.map fun c =>
    match c with
    | '"' => "\\\""
    | '\\' => "\\\\"
    | '\x08' => "\\b"
    | '\x0c' => "\\f"
    | '\n' => "\\n"
    | '\r' => "\\r"
    | '\t' => "\\t"
    | c => if c.toNat < 32 || c.toNat == 127 then
        "\\u00" ++ String.ofList [hexDigit (c.toNat / 16), hexDigit (c.toNat % 16)]
      else String.singleton c
  ) ++ "\""

partial def canonical : Value → String
  | .uint n => toString n
  | .minusOne => "-1"
  | .text s => quote s
  | .array xs => "[" ++ String.intercalate "," (xs.map canonical) ++ "]"
  | .object ds => "{" ++ String.intercalate "," (ds.map (fun (k, x) => quote k ++ ":" ++ canonical x)) ++ "}"

def field (fields : List (String × Value)) (key : String) : Except String Value :=
  match fields.lookup key with
  | some value => .ok value
  | none => .error ("missing field " ++ key)

def obj (value : Value) (keys : List String) : Except String (Fields Value) := do
  let .object fields := value | throw "expected SCW3 object"
  if fields.map Prod.fst != keys then throw "incorrect SCW3 object fields"
  return fields

def arr (value : Value) (label : String) : Except String (List Value) := do
  let .array items := value | throw ("expected array: " ++ label)
  return items

def nat (value : Value) (limit : Nat) (label : String) : Except String Nat := do
  let .uint n := value | throw ("expected unsigned integer: " ++ label)
  if n > limit then throw ("unsigned integer out of range: " ++ label)
  return n

def text (value : Value) (label : String) : Except String String := do
  let .text value := value | throw ("expected text: " ++ label)
  return value

def sameText (value : Value) (literal : String) : Except String Unit := do
  if (← text value literal) != literal then throw ("incorrect version or policy: " ++ literal)

def hasLength (xs : List α) (n : Nat) (label : String) : Except String Unit := do
  if xs.length != n then throw ("incorrect array length: " ++ label)

def noDuplicates [BEq α] (xs : List α) (label : String) : Except String Unit := do
  let mut seen := []
  for x in xs do
    if seen.contains x then throw ("duplicate " ++ label)
    seen := x :: seen

def witnesses (v : Value) (n length : Nat) : Except String Unit := do
  let xs ← arr v "witnesses"
  hasLength xs length "witnesses"
  for x in xs do
    let [kind, bits] ← arr x "span witness" | throw "incorrect span witness shape"
    let _ ← nat kind 1 "span witness kind"
    let _ ← nat bits (2^n - 1) "span witness bits"

def wires (v : Value) (n : Nat) : Except String (List Nat) := do
  let xs ← arr v "wire list"
  if xs.length > n then throw "too many wires"
  let out ← xs.mapM (fun x => nat x (n - 1) "wire")
  noDuplicates out "wire"
  return out

def probabilitySpec (f : Fields Value) (n : Nat) : Except String (List Nat × Nat) := do
  let ws ← wires (← field f "wires") n
  let outcome ← nat (← field f "outcome") (2^ws.length - 1) "outcome"
  return (ws, outcome)

def requestShape (request : Value) : Except String (Nat × Nat × List Nat × List (List Nat × Nat)) := do
  let fields ← obj request ["amplitude_queries", "circuit", "policy", "probability_queries", "schema"]
  sameText (← field fields "schema") "sharkbyte-offline-clifford-request/v2"
  sameText (← field fields "policy") "sharkbyte-clifford-offline-bounded/v1"
  let circuit ← obj (← field fields "circuit") ["gates", "initial_basis", "qubits"]
  let n ← nat (← field circuit "qubits") 1000 "qubits"
  if n == 0 then throw "zero qubits"
  let _ ← nat (← field circuit "initial_basis") (2^n - 1) "initial basis"
  let gates ← arr (← field circuit "gates") "gates"
  if gates.length > 4096 then throw "too many gates"
  let mut hs := 0
  for gate in gates do
    let [op, args] ← arr gate "gate" | throw "incorrect gate shape"
    let op ← text op "op"
    let args ← wires args n
    if !["h", "x", "z", "cx"].contains op || args.length != (if op == "cx" then 2 else 1) then
      throw "unsupported gate or operand count"
    if op == "h" then hs := hs + 1
  if hs > 1024 then throw "too many Hadamards"
  let amps ← arr (← field fields "amplitude_queries") "amplitude queries"
  let probs ← arr (← field fields "probability_queries") "probability queries"
  if amps.length > 32 || probs.length > 32 then throw "too many queries"
  let amps ← amps.mapM (fun x => nat x (2^n - 1) "amplitude query")
  let probs ← probs.mapM (fun q => do probabilitySpec (← obj q ["outcome", "wires"]) n)
  noDuplicates amps "amplitude query"
  noDuplicates probs "probability query"
  return (n, hs, amps, probs)

def stateRank (state : Value) (n : Nat) : Except String Nat := do
  let f ← obj state ["columns", "global_phase", "linear", "offset", "rows"]
  let _ ← nat (← field f "global_phase") 1 "global phase"
  let _ ← nat (← field f "offset") (2^n - 1) "state offset"
  let xs ← arr (← field f "columns") "columns"
  if xs.length > n then throw "state rank larger than physical width"
  for x in xs do
    if (← nat x (2^n - 1) "state column") == 0 then throw "zero state column"
  let rank := xs.length
  let _ ← nat (← field f "linear") (2^rank - 1) "linear phase"
  let rs ← arr (← field f "rows") "phase rows"
  hasLength rs rank "phase rows"
  for (r, i) in rs.zipIdx do
    let row ← nat r (2^rank - 1) "phase row"
    if row % 2^(i + 1) != 0 then throw "non-triangular quadratic phase row"
  return rank

def checkAmps (v : Value) (queries : List Nat) (n : Nat) : Except String Unit := do
  let claims ← arr v "amplitude claims"
  hasLength claims queries.length "amplitude claims"
  for (claim, q) in claims.zip queries do
    let f ← obj claim ["basis", "denominator_sqrt2_power", "sign"]
    let b ← nat (← field f "basis") (2^n - 1) "claim basis"
    if b != q then throw "amplitude claim order/binding mismatch"
    let exponent ← nat (← field f "denominator_sqrt2_power") n "amplitude exponent"
    match ← field f "sign" with
    | .minusOne => pure ()
    | .uint 1 => pure ()
    | .uint 0 => if exponent != 0 then throw "noncanonical zero amplitude"
    | _ => throw "incorrect amplitude sign"

def checkProbs (v : Value) (queries : List (List Nat × Nat)) (n : Nat) : Except String Unit := do
  let claims ← arr v "probability claims"
  hasLength claims queries.length "probability claims"
  for (claim, q) in claims.zip queries do
    let f ← obj claim ["denominator_power_of_two", "numerator", "outcome", "wires"]
    let claimQ ← probabilitySpec f n
    if claimQ != q then throw "probability claim order/binding mismatch"
    let numerator ← nat (← field f "numerator") 1 "probability numerator"
    let exponent ← nat (← field f "denominator_power_of_two") q.1.length "probability exponent"
    if numerator == 0 && exponent != 0 then throw "noncanonical zero probability"

def masksWithWidths (queries : List (List Nat × Nat)) : List (Nat × Nat) := Id.run do
  let mut masks := []
  for (ws, _) in queries do
    let mask := (ws.map (2 ^ ·)).foldl (· + ·) 0
    if !masks.any (fun p => p.1 == mask) then masks := (mask, ws.length) :: masks
  return masks.reverse

def checkProjections (v : Value) (queries : List (List Nat × Nat)) (rank n : Nat) : Except String Unit := do
  let proofs ← arr v "projection proofs"
  let masks := masksWithWidths queries
  hasLength proofs masks.length "projection proofs"
  for (proof, (mask, width)) in proofs.zip masks do
    let [iv, dv, cv] ← arr proof "projection proof" | throw "bad projection proof shape"
    let indices ← arr iv "projection indices"
    let size := indices.length
    if size > min rank width then throw "projected rank exceeds dimensions"
    let mut prev : Option Nat := none
    for iv in indices do
      let i ← nat iv (rank - 1) "projection basis index"
      if prev.any (· >= i) then throw "unordered or duplicate projection indices"
      prev := some i
    let duals ← arr dv "projection duals"
    hasLength duals size "projection duals"
    for d in duals do
      let d ← nat d (2^n - 1) "projection dual"
      if d &&& mask != d then throw "projection dual outside wire mask"
    let coeffs ← arr cv "projection complement coordinates"
    hasLength coeffs (rank - size) "projection complement coordinates"
    for c in coeffs do
      let _ ← nat c (2^size - 1) "projection coordinate"

def removeLF (bytes : ByteArray) : ByteArray :=
  if bytes.size != 0 && bytes[bytes.size - 1]! == 10 then bytes.extract 0 (bytes.size - 1)
  else bytes

def validate (value : Value) (expected : ByteArray) : Except String (String × String) := do
  let f ← obj value ["amplitude_witnesses", "amplitudes", "hadamards", "probabilities",
                      "probability_witnesses", "projections", "record_sha256", "request", "schema", "state"]
  sameText (← field f "schema") "sharkbyte-offline-clifford-witness-certificate/v3"
  let request ← field f "request"
  let expected := removeLF expected
  if expected.size > 256*1024 || (canonical request).toUTF8.data != expected.data then
    throw "embedded request differs from externally supplied canonical request"
  let (n, hs, amps, probs) ← requestShape request
  let rank ← stateRank (← field f "state") n
  witnesses (← field f "hadamards") n hs
  witnesses (← field f "amplitude_witnesses") n amps.length
  witnesses (← field f "probability_witnesses") n probs.length
  checkAmps (← field f "amplitudes") amps n
  checkProbs (← field f "probabilities") probs n
  checkProjections (← field f "projections") probs rank n
  let digest ← text (← field f "record_sha256") "record SHA-256"
  if digest.length != 64 || !digest.toList.all (fun c => ('0' ≤ c && c ≤ '9') || ('a' ≤ c && c ≤ 'f')) then
    throw "incorrect lowercase hexadecimal SHA-256 field"
  if (canonical value).utf8ByteSize > 2*1024*1024 then throw "canonical JSON exceeds certificate byte cap"
  return (digest, canonical (.object (f.filter (fun item => item.1 != "record_sha256"))))

def boundedRead (path : System.FilePath) (bound : Nat) : IO ByteArray := do
  let h ← IO.FS.Handle.mk path IO.FS.Mode.read
  let mut bytes := ByteArray.empty
  -- At most 2 MiB + one sentinel byte, even when the source supplies short reads.
  repeat
    let block ← h.read (USize.ofNat (min 65536 (bound + 1 - bytes.size)))
    if block.size == 0 then return bytes
    bytes := bytes ++ block
    if bytes.size > bound then throw (IO.userError "file byte budget exceeded")
  return bytes

end Sharkbyte.Scw3

open Sharkbyte.Scw3 in
def main (args : List String) : IO UInt32 := do
  let [certPath, expectedPath] := args | do
    IO.eprintln "usage: lean --run Scw3.lean CERTIFICATE.scw3 EXPECTED.json"
    return 2
  try
    let raw ← boundedRead certPath (2 * 1024 * 1024)
    let expected ← boundedRead expectedPath (256 * 1024 + 1)
    match parse raw >>= (validate · expected) with
    | .error reason =>
      IO.eprintln reason
      return 1
    | .ok (digest, body) =>
      -- An independent harness hashes Lean's canonical body, then compares the seal.
      IO.println digest
      IO.println body
      return 0
  catch e =>
    IO.eprintln (toString e)
    return 1
