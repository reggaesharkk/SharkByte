import PackedKernel

/- Isolated equal-work microbenchmark, not a complete verification benchmark.
All word pairs are prepared before timing. Equal-but-separately-constructed
words, early and late mismatches, and every output are checked. -/
namespace SharkByte.PackedKernelBench

open TerminalWitness PackedKernel

def word (n index : Nat) : Nat := Id.run do
  let mut seed : UInt64 := UInt64.ofNat (index + 1)
  let mut out := 0
  for block in [: (n + 63) / 64] do
    seed := seed * 6364136223846793005 + 1442695040888963407
    out := out + (seed.toNat <<< (64 * block))
  return out % (2^n)

def fixtures (n count : Nat) (kind : String) : Array (BitVec n × BitVec n) := Id.run do
  let mut out := #[]
  for i in [:count] do
    let x := word n i
    let y := if kind == "equal" then x + 2^n
             else if kind == "first" then x ^^^ 1 else x ^^^ (2^(n-1))
    out := out.push (BitVec.ofNat n x, BitVec.ofNat n y)
  return out

@[noinline] def frozen {n : Nat} (a b : BitVec n) : Bool := same (unpack a) (unpack b)
@[noinline] def candidate {n : Nat} (a b : BitVec n) : Bool := packedSame a b

@[noinline] def countTrue {n : Nat} (f : BitVec n → BitVec n → Bool)
    (xs : Array (BitVec n × BitVec n)) : Nat := Id.run do
  let mut total := 0
  for (a, b) in xs do
    if f a b then total := total + 1
  return total

def measure {n : Nat} (f : BitVec n → BitVec n → Bool)
    (xs : Array (BitVec n × BitVec n)) : IO (Nat × Nat) := do
  let t ← IO.monoNanosNow
  let total := countTrue f xs
  let stop ← IO.monoNanosNow
  return (stop - t, total)

def run (n count rounds : Nat) (kind : String) : IO Unit := do
  let xs := fixtures n count kind
  let want := kind == "equal"
  for (a, b) in xs do
    if frozen a b != want || candidate a b != want then
      throw (IO.userError s!"fixture mismatch ({n}, {kind})")
  for i in [:rounds] do
    let (ref, opt) ← if i % 2 == 0 then do
      let ref ← measure frozen xs
      let opt ← measure candidate xs
      pure (ref, opt)
    else do
      let opt ← measure candidate xs
      let ref ← measure frozen xs
      pure (ref, opt)
    if ref.2 != opt.2 || opt.2 != (if want then count else 0) then
      throw (IO.userError "timed output checksum mismatch")
    IO.println s!"{n},{kind},{count},{i},{if i % 2 == 0 then "frozen-first" else "candidate-first"},{ref.1},{opt.1},{opt.2}"

end SharkByte.PackedKernelBench

def main : IO Unit := do
  IO.println "bits,fixture,comparisons,repeat,order,frozen_ns,candidate_ns,true_count"
  for n in [1, 64, 1000] do
    for kind in ["equal", "first", "last"] do
      SharkByte.PackedKernelBench.run n 2048 7 kind
