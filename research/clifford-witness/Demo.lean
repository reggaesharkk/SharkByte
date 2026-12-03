import TerminalWitness

open SharkByte.TerminalWitness

def demoState : State 3 2 where
  offset := 4
  columns := fun i => if i.val = 0 then 1 else 2
  phaseConstant := true
  phaseLinear := 1
  phaseUpper := fun i => if i.val = 0 then 2 else 0

def demoRows (i : Fin 2) : BitVec 3 := if i.val = 0 then 1 else 2

def demoQueries : List (BitVec 3) := [4, 5, 7, 0]
def demoClaims : List (Claim 3 2) :=
  [⟨-1, 2, .coordinate 0⟩, ⟨1, 2, .coordinate 1⟩,
    ⟨-1, 2, .coordinate 3⟩, ⟨0, 2, .separator 4⟩]

def main : IO Unit := do
  let accept := verify demoState demoQueries demoRows
  let cases : List (String × Bool × Bool) :=
    [("signed members and nonmember", true, accept demoClaims),
     ("missing claim", false, accept (demoClaims.take 3)),
     ("additional claim", false, accept (demoClaims ++ demoClaims.take 1)),
     ("wrong sign", false, accept (⟨1, 2, .coordinate 0⟩ :: demoClaims.drop 1)),
     ("wrong denominator", false, accept (⟨-1, 1, .coordinate 0⟩ :: demoClaims.drop 1)),
     ("wrong coordinate", false, accept (⟨-1, 2, .coordinate 1⟩ :: demoClaims.drop 1)),
     ("false nonmembership", false, accept (demoClaims.take 3 ++ [⟨0, 2, .separator 5⟩])),
     ("substituted queries", false, verify demoState [5, 4, 7, 0] demoRows demoClaims),
     ("invalid independence", false, verify demoState demoQueries (fun _ => 1) demoClaims),
     ("dependent columns", false,
       verify {demoState with columns := fun _ => 1} demoQueries demoRows demoClaims),
     ("least pivot", true, pivotCheck (5 : BitVec 3) 0),
     ("nonleast pivot", false, pivotCheck (5 : BitVec 3) 2)]
  for (name, expected, observed) in cases do
    unless observed == expected do
      throw (IO.userError s!"{name}: expected {expected}, observed {observed}")
    IO.println s!"PASS {name}: {observed}"
