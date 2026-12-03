import ExternalSoundness

/-! Finite offline controls for the additive external-interface entry point.
This is a diagnostic fixture runner, not a replacement verifier. -/
open Sharkbyte.Scw3
open SharkByte.ExternalSoundness

def phase11ReplayExternal : IO Unit := do
  let some directory ← IO.getEnv "SHARKBYTE_SCW3_PHASE11_FIXTURES" |
    throw (IO.userError "missing fixture directory")
  let root := System.FilePath.mk directory
  let selection ← boundedRead (root / "count") 8
  let some count := (String.fromUTF8! selection).toNat? |
    throw (IO.userError "invalid fixture count")
  if count > 48 then throw (IO.userError "too many diagnostic fixtures")
  for i in List.range count do
    let cert ← boundedRead (root / (toString i ++ ".scw3")) 4096
    let expected ← boundedRead (root / (toString i ++ ".json")) 4096
    match acceptExternal cert expected with
    | .error text => IO.println (toString i ++ "\tREFUSED\t" ++ text)
    | .ok checked =>
      -- Literal projections of the independently archived expected request.
      if i == 0 then
        let f := checked.request.fields
        if f.width != 3 || f.basis != 0 ||
          f.gates != [("h", [0]), ("cx", [0,1]), ("z", [1]), ("h", [1]), ("h", [1]), ("h", [2])] ||
          f.amplitudes != [0,3,1,4] ||
          f.marginals != [([0,1],0), ([0,1],1), ([1,0],3), ([],0)] ||
          f.policy != "sharkbyte-clifford-offline-bounded/v1" then
          throw (IO.userError "archived external projections differ")
      IO.println (toString i ++ "\tACCEPTED\t" ++ checked.bytes.digest)
      IO.println checked.bytes.body

#eval phase11ReplayExternal
