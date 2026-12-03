import Scw3Mathematics

/- This compiled entry uses exactly the same Phase 9 mathematical
   acceptance function as the interpreted entry. It emits the canonical
   seal preimage, which the separate pinned host checks before any verdict. -/
open Sharkbyte.Scw3 in
def main (args : List String) : IO UInt32 := do
  let [cp, rq] := args | do
    IO.eprintln "expected certificate and independent request paths"
    return 2
  try
    let cert ← boundedRead (System.FilePath.mk cp) (2*1024*1024)
    let expected ← boundedRead (System.FilePath.mk rq) (256*1024+1)
    match SharkByte.Scw3Mathematics.acceptBytes cert expected with
    | .error e =>
      IO.eprintln e
      return 1
    | .ok checked =>
      IO.println checked.digest
      IO.println checked.body
      return 0
  catch e =>
    IO.eprintln (toString e)
    return 2
