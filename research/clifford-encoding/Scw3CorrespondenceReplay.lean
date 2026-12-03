import Scw3Correspondence

open Sharkbyte.Scw3 Sharkbyte.Scw3.Correspondence

private def reject (name : String) {α : Type} : Except String α → IO Unit
  | .ok _ => throw (IO.userError (name ++ " unexpectedly accepted"))
  | .error detail => IO.println (name ++ ": REJECTED (" ++ detail ++ ")")

/- Running from the repository root deliberately reads original externally
   retained bytes, rather than writing the candidate encoder's output first. -/
#eval do
  let base := System.FilePath.mk "evidence/rust-quantum-phase6"
  let raw ← boundedRead (base / "example-witness.scw3") (2 * 1024 * 1024)
  let req ← boundedRead (base / "example-request.json") (256 * 1024 + 1)
  let ast ← match checked raw with
    | .ok v => pure v
    | .error e => throw (IO.userError e)
  let (digest, _body) ← match validate ast req with
    | .ok x => pure x
    | .error e => throw (IO.userError e)
  IO.println s!"archived SCW3: BYTE_REENCODE_AND_REQUEST_SHAPE_ACCEPTED ({raw.size} bytes, declared seal {digest})"
  reject "truncated" (checked (raw.extract 0 (raw.size - 1)))
  reject "trailing" (checked (raw.push 0))
  reject "wrong magic" (checked ⟨#[0, 67, 87, 51] ++ (raw.extract 4 raw.size).data⟩)
  reject "reencoded overlong integers" (checked ⟨#[83, 67, 87, 51, 128, 2, 128, 0]⟩)
  reject "swapped external request" (validate ast (ByteArray.mk #[123, 125]))
  reject "omitted external request" (validate ast ByteArray.empty)
