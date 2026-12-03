import OriginalSemantics

namespace SharkByte.ScalableDemo
open SharkByte.OrderedTerminal
open SharkByte.ScalableTransition
open SharkByte.ScalableCircuit

def measure (outcome : BitVec 1) : MarginalRequest 1 :=
  ⟨1, fun _ => 0, outcome⟩

def rankZero : ProjectionWitness.RankWitness 1 0 0 :=
  ⟨Fin.elim0, Fin.elim0, Fin.elim0⟩

def noFree : ProjectionWitness.Complement 0 0 0 :=
  ⟨Fin.elim0, Fin.elim0⟩

def misses : MarginalProof 0 (measure 0) :=
  ⟨0, 0, rankZero, noFree, ⟨0, 0, .separator 1⟩⟩

def hits : MarginalProof 0 (measure 1) :=
  ⟨0, 0, rankZero, noFree, ⟨1, 0, .coordinate 0⟩⟩

def queries : Queries 1 := ⟨[0,1], [measure 0, measure 1]⟩
def gates : List (Gate 1) := [.h 0, .h 0, .x 0, .z 0]
def hints : List (Hint 1) := [.grow 1, .contract 1 0, .plain, .plain]

def results : Results 0 queries :=
  ⟨Fin.elim0, [⟨0, 0, .separator 1⟩, ⟨-1, 0, .coordinate 0⟩],
      .cons misses (.cons hits .nil)⟩

def incoherentRank : MarginalProof 0 (measure 1) :=
  ⟨0, 0, rankZero, noFree, ⟨1, 1, .coordinate 0⟩⟩

def half : MarginalProof 1 (measure 1) :=
  ⟨1, 0, ⟨id, fun _ => 1, fun _ => 1⟩, ⟨Fin.elim0, Sum.inl⟩,
    ⟨1, 1, .coordinate 1⟩⟩

def growQueries : Queries 1 := ⟨[0,1], [measure 1]⟩

def growResults : Results 1 growQueries :=
  ⟨fun _ => 1, [⟨1, 1, .coordinate 0⟩, ⟨-1, 1, .coordinate 1⟩], .cons half .nil⟩

def high : Fin 80 := ⟨79, by decide⟩
def highGates : List (Gate 80) := [.h high, .h high, .x high, .z high, .cx high 0]
def highMask : BitVec 80 := BitVec.ofNat 80 (2^79)
def highHints : List (Hint 80) := [.grow highMask, .contract 1 0, .plain, .plain, .plain]
def highQueries : Queries 80 := ⟨[0, highMask ||| 1], []⟩
def highResults : Results 0 highQueries :=
  ⟨Fin.elim0, [⟨0, 0, .separator 1⟩, ⟨-1, 0, .coordinate 0⟩], .nil⟩

/- The exact ordered request and H/claim witnesses in the archived Phase 6 SCW3
example, rendered as a typed fixture. The full-space dual and free partition
are auxiliary, independently checked typed witnesses. A zero amplitude uses
the typed model's common rank denominator. No transport-to-type proof. -/
def archiveGates : List (Gate 3) := [.h 0,.cx 0 1,.z 1,.h 1,.h 1,.h 2]
def archiveHints : List (Hint 3) := [.grow 1,.plain,.plain,.grow 3,.contract 2 1,.grow 4]

def archiveMeasure (flip : Bool) (answer : BitVec 2) : MarginalRequest 3 :=
  ⟨2, fun i => if (i.val == 0) ^^ flip then 0 else 1, answer⟩

def archiveEmpty : MarginalRequest 3 := ⟨0, Fin.elim0, 0⟩

def archiveProject (flip : Bool) (answer : BitVec 2) (c : ProjectionWitness.MarginalClaim 2 2) :
    MarginalProof 2 (archiveMeasure flip answer) :=
  ⟨1,1, ⟨fun _ => 0, fun _ => if flip then 2 else 1, fun i => if i.val == 0 then 1 else 0⟩,
     ⟨fun _ => 1, fun i => if i.val == 0 then .inl 0 else .inr 0⟩, c⟩

def archiveEmptyProof : MarginalProof 2 archiveEmpty :=
  ⟨0,2, ⟨Fin.elim0, Fin.elim0, fun _ => 0⟩, ⟨id, Sum.inr⟩, ⟨1,0,.coordinate 0⟩⟩

def archiveQueries : Queries 3 :=
  ⟨[0,3,1,4],[archiveMeasure false 0,archiveMeasure false 1,archiveMeasure true 3,archiveEmpty]⟩

def archiveResults : Results 2 archiveQueries :=
  ⟨fun i => if i.val == 0 then 1 else 4,
    [⟨1,2,.coordinate 0⟩,⟨-1,2,.coordinate 1⟩,⟨0,2,.separator 3⟩,⟨1,2,.coordinate 2⟩],
    .cons (archiveProject false 0 ⟨1,1,.coordinate 0⟩)
      (.cons (archiveProject false 1 ⟨0,0,.separator 3⟩)
      (.cons (archiveProject true 3 ⟨1,1,.coordinate 1⟩) (.cons archiveEmptyProof .nil)))⟩

def check (name : String) (ok : Bool) : IO Unit := do
  unless ok do throw (IO.userError name)
  IO.println ("PASS " ++ name)

def controls : IO Unit := do
  check "positive signed amplitude and exact certain/impossible marginals"
    (circuitCheck 0 gates hints queries results)
  check "positive H expansion terminal nonzero rank and exact half"
    (circuitCheck 0 [.h 0,.z 0] [.grow 1,.plain] growQueries growResults)
  check "80-wire typed replay at a high physical bit with CX; no dense vector"
    (circuitCheck 0 highGates highHints highQueries highResults)
  check "typed Phase 6 archived SCW3 request, ordered proof and claims"
    (circuitCheck 0 archiveGates archiveHints archiveQueries archiveResults)
  check "substituted external basis"
    (!circuitCheck 1 gates hints queries results)
  check "substituted ordered gate"
    (!circuitCheck 0 [.h 0,.h 0,.z 0,.x 0] hints queries results)
  check "rejected missing transition"
    (!circuitCheck 0 gates (hints.drop 1) queries results)
  check "rejected extra transition"
    (!circuitCheck 0 gates (hints ++ [.plain]) queries results)
  check "rejected false separator"
    (!circuitCheck 0 gates [.grow 0,.contract 1 0,.plain,.plain] queries results)
  check "rejected false contraction direction"
    (!circuitCheck 0 gates [.grow 1,.contract 0 0,.plain,.plain] queries results)
  check "rejected out-of-range contraction direction"
    (!circuitCheck 0 gates [.grow 1,.contract 3 0,.plain,.plain] queries results)
  check "rejected wrong global sign"
    (!circuitCheck 0 gates hints queries {results with amplitudes :=
      [⟨0,0,.separator 1⟩,⟨1,0,.coordinate 0⟩]})
  check "rejected wrong probability exponent"
    (!circuitCheck 0 gates hints queries {results with marginals := .cons misses (.cons incoherentRank .nil)})
  let altered := {half with rank := ⟨id, fun _ => 0, fun _ => 1⟩}
  let wrong := {growResults with marginals := MarginalProofs.cons altered MarginalProofs.nil}
  check "rejected wrong projection identity dual"
    (!circuitCheck 0 [.h 0,.z 0] [.grow 1,.plain] growQueries wrong)
  check "rejected aliased CX"
    (!circuitCheck 0 [.h 0,.cx 0 0,.z 0] [.grow 1,.plain,.plain] growQueries growResults)

end SharkByte.ScalableDemo

def main : IO Unit := SharkByte.ScalableDemo.controls
