import TwoWireAudit

open SharkByte.TwoWireAudit

def rankOne (column separator : Word) : CompactWitness where
  rank := 1
  state :=
    {offset := 0, columns := fun _ => column, phaseConstant := false,
        phaseLinear := 0, phaseUpper := fun _ => 0}
  independenceRows := fun _ => 1
  fullClaims := fun i =>
    if word i = 0 then ⟨1, 1, .coordinate 0⟩ else
    if word i = column then ⟨1, 1, .coordinate 1⟩ else
    ⟨0, 1, .separator separator⟩

def rankTwo (withZ : Bool) : CompactWitness where
  rank := 2
  state :=
    {offset := 0, columns := fun i => if i.val = 0 then 1 else 2,
      phaseConstant := false, phaseLinear := if withZ then 2 else 0,
      phaseUpper := fun i => if i.val = 0 then 2 else 0}
  independenceRows := fun i => if i.val = 0 then 1 else 2
  fullClaims := fun i =>
    ⟨if i.val = (if withZ then 2 else 3) then -1 else 1, 2, .coordinate (word i)⟩

def basisOne : CompactWitness where
  rank := 0
  state :=
    {offset := 1, columns := Fin.elim0, phaseConstant := false, phaseLinear := 0,
      phaseUpper := Fin.elim0}
  independenceRows := Fin.elim0
  fullClaims := fun i =>
    match i.val with
    | 1 => ⟨1, 0, .coordinate 0⟩
    | 3 => ⟨0, 0, .separator 2⟩
    | _ => ⟨0, 0, .separator 1⟩

def req : Request :=
  ⟨0, [.h 0, .cx 0 1, .h 0, .z 1, .x 0, .h 0],
    [3, 2, 0, 1], [⟨1, 0⟩, ⟨3, 3⟩, ⟨0, 0⟩]⟩

def cert : Certificate :=
  ⟨req, [rankOne 1 2, rankOne 3 3, rankTwo false, rankTwo true, rankTwo false, rankOne 3 3],
    rankOne 3 3, [⟨2, 3⟩, ⟨0, 3⟩, ⟨2, 3⟩, ⟨0, 3⟩], [⟨4, 3⟩, ⟨4, 3⟩, ⟨8, 3⟩]⟩

def emptyReq : Request := ⟨1, [], [0, 1, 3], [⟨1, 1⟩]⟩

def emptyCert : Certificate :=
  ⟨emptyReq, [], basisOne, [⟨0, 0⟩, ⟨1, 0⟩, ⟨0, 0⟩], [⟨1, 0⟩]⟩

def sameWire : Request := { req with gates := [.cx 1 1] }
def invalidMask : Request := { req with marginalQueries := [⟨1, 3⟩] }
def longReq : Request := { req with gates := List.replicate 65 (.x 1) }

def main : IO Unit := do
  let badDual := { cert.terminal with independenceRows := fun _ => 0 }
  let cases : List (String × Bool × Bool) :=
    [("complete signed X/Z/CX/H circuit with expansion and cancellation", true, verify req cert),
     ("empty circuit and nonzero initial basis", true, verify emptyReq emptyCert),
     ("missing prefix", false, verify req { cert with prefixes := cert.prefixes.dropLast }),
     ("extra prefix", false, verify req { cert with prefixes := cert.prefixes ++ [cert.terminal] }),
     ("correct endpoint but incorrect intermediate phase", false, verify req
       { cert with prefixes := (cert.prefixes.take 3) ++ [rankTwo false] ++ cert.prefixes.drop 4 }),
     ("wrong terminal independence witness", false, verify req { cert with terminal := badDual }),
     ("wrong signed amplitude with unchanged probability", false, verify req
       { cert with amplitudeAnswers := ⟨-2, 3⟩ :: cert.amplitudeAnswers.drop 1 }),
     ("wrong marginal", false, verify req
       { cert with marginalAnswers := ⟨8, 3⟩ :: cert.marginalAnswers.drop 1 }),
     ("reordered request substitution", false, verify req
       { cert with echo := { req with amplitudeQueries := req.amplitudeQueries.reverse } }),
     ("wrong initial basis substitution", false, verify { req with initialBasis := 1 } cert),
     ("same-wire CX refused", false, verify sameWire { cert with echo := sameWire }),
     ("outcome outside measurement mask refused", false, verify invalidMask { cert with echo := invalidMask }),
     ("gate cap refused", false, verify longReq { cert with echo := longReq })]
  for (name, expected, observed) in cases do
    unless observed == expected do
      throw (IO.userError s!"{name}: expected {expected}, observed {observed}")
    IO.println s!"PASS {name}: {observed}"
