import Scw3Mathematics

/-! Inactive source-level factoring of repeated *identical, independently
executed* compact replay. A producer state, hash or result is not a cache.
Neither the frozen byte verifier nor its Phase 11 interface calls this module. -/
namespace SharkByte.ReplayReuse

open SharkByte.ScalableTransition SharkByte.ScalableCircuit
open SharkByte.OrderedTerminal SharkByte.CheckedBridge

/-- Proof-erased result of replay for these exact typed, ordered inputs. -/
def CheckedReplay {n : Nat} (basis : BitVec n) (gates : List (Gate n))
    (hints : List (Hint n)) : Type :=
  { endpoint : Option (Frame n) // replay (initial basis) gates hints = endpoint }

def cacheReplay {n : Nat} (basis : BitVec n) (gates : List (Gate n))
    (hints : List (Hint n)) : CheckedReplay basis gates hints :=
  ⟨replay (initial basis) gates hints, rfl⟩

/-- Retains the frozen admission, literal fields, width, state binding and
terminal checks. Only the repeated replay call is factored out. -/
def checkReused {n r : Nat} (original : Original) (basis : BitVec n)
    (gates : List (Gate n)) (hints : List (Hint n)) (queries : Queries n)
    (results : Results r queries) (cached : CheckedReplay basis gates hints) : Bool :=
  if decide (0 < n ∧ n ≤ 1000 ∧ gates.length ≤ 4096 ∧ (gates.filter isHadamard).length ≤ 1024) &&
      decide (FieldsAgree original basis gates hints queries results) then
    match cached.val with
    | none => false
    | some ⟨k, s⟩ =>
      if e : k = r then
        let packed := SharkByte.NormalizeModel.toPackedState (e ▸ s)
        SharkByte.TerminalStateBinding.check original.state packed && terminalCheck packed queries results
      else false
  else false

theorem checkReused_eq {n r : Nat} (original : Original) (basis : BitVec n)
    (gates : List (Gate n)) (hints : List (Hint n)) (queries : Queries n)
    (results : Results r queries) (cached : CheckedReplay basis gates hints) :
    checkReused original basis gates hints queries results cached =
      CheckedBridge.check original basis gates hints queries results := by
  unfold checkReused CheckedBridge.check
  rw [← cached.property]
  rfl

theorem checkReused_accepts_original {n r : Nat} (original : Original) (basis : BitVec n)
    (gates : List (Gate n)) (hints : List (Hint n)) (queries : Queries n)
    (results : Results r queries) (cached : CheckedReplay basis gates hints)
    (accepted : checkReused original basis gates hints queries results cached = true) :
    CheckedBridge.check original basis gates hints queries results = true :=
  (checkReused_eq original basis gates hints queries results cached).symm.trans accepted

#print axioms checkReused_eq
#print axioms checkReused_accepts_original

end SharkByte.ReplayReuse
