import Scw3Mathematics

/- Research profiling entry only. It times explicit calls to the same
   underlying functions, then checks mathematical acceptance and exact digest/
   body agreement again with acceptBytes outside the stage measurements.
   This is not the executable to use for complete checker latency. -/
open Sharkbyte.Scw3
open SharkByte.Scw3Mathematics

private def unwrap (x : Except String α) : IO α :=
  match x with
  | .error e => throw (IO.userError e)
  | .ok v => pure v

private def emitTimings (labels : List (String × Nat)) : IO Unit :=
  IO.println ("{" ++ String.intercalate "," (labels.map (fun (name, n) => "\"" ++ name ++ "\":" ++ toString n)) ++ "}")

def main (args : List String) : IO UInt32 := do
  let [cp, rq] := args | do
    IO.eprintln "expected certificate and independent request paths"
    return 2
  try
    let t0 ← IO.monoNanosNow
    let cert ← boundedRead (System.FilePath.mk cp) (2*1024*1024)
    let expected ← boundedRead (System.FilePath.mk rq) (256*1024+1)
    let t1 ← IO.monoNanosNow
    let ast ← unwrap (Correspondence.checked cert)
    let t2 ← IO.monoNanosNow
    let request ← unwrap (envelopeFields ast >>= fun f => field f "request")
    if (canonical request).toUTF8.data != (removeLF expected).data then
      throw (IO.userError "externally supplied expected request differs byte-for-byte")
    let (digest, body) ← unwrap (validate ast expected)
    let t3 ← IO.monoNanosNow
    match hx : extractOriginal ast with
    | .error e => throw (IO.userError e)
    | .ok original =>
      let t4 ← IO.monoNanosNow
      let _ ← unwrap (translateMath ast original hx)
      let t5 ← IO.monoNanosNow
      -- Guard parity outside timed scope. Only collect valid-input profiles.
      let accepted ← unwrap (acceptBytes cert expected)
      if accepted.digest != digest || accepted.body != body then
        throw (IO.userError "profiling decomposition differed from unchanged Phase 9 core")
      IO.println digest
      IO.println body
      emitTimings [("read_ns", t1-t0), ("decode_reencode_ns", t2-t1),
                   ("request_bind_shape_ns", t3-t2), ("extract_original_ns", t4-t3),
                   ("translate_check_ns", t5-t4)]
      return 0
  catch e =>
    IO.eprintln (toString e)
    return 1
