import Scw3Mathematics

/- Entry is evaluated by Lean, not by the imported Phase 8 executable
main. The process runner handles the SHA-256 comparison of emitted canonical
ASCII body and never reports success based on the transport seal alone. -/
open Sharkbyte.Scw3 in
def phase9Entry : IO Unit := do
  let some cp ← IO.getEnv "SHARKBYTE_SCW3_CERTIFICATE" | throw (IO.userError "missing certificate path")
  let some rq ← IO.getEnv "SHARKBYTE_SCW3_EXPECTED" | throw (IO.userError "missing expected-request path")
  let cert ← boundedRead (System.FilePath.mk cp) (2*1024*1024)
  let expected ← boundedRead (System.FilePath.mk rq) (256*1024+1)
  match SharkByte.Scw3Mathematics.acceptBytes cert expected with
  | .error e => throw (IO.userError e)
  | .ok checked =>
    IO.println checked.digest
    IO.println checked.body

#eval phase9Entry
