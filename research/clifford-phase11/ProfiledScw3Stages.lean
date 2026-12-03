import Scw3Mathematics

/-! Diagnostic-only timed transcription of Phase 9's executable path.
Every successful profile additionally calls its unchanged acceptBytes and
requires agreement on the digest and canonical bytes. No exported proof or
production verifier is changed. Monotonic marks go to an owned progress file and retain the
last entered section even if the host's diagnostic deadline intervenes. -/

namespace SharkByte.Phase11Profile
open Sharkbyte.Scw3
open SharkByte.Scw3Mathematics
open SharkByte.ScalableTransition
open SharkByte.OrderedTerminal
open SharkByte.ScalableCircuit

private def unwrap (r : Except String α) : IO α :=
  match r with
  | .error e => throw (IO.userError e)
  | .ok x => pure x

private def mark (message : String) : IO Unit := do
  let some file ← IO.getEnv "SHARKBYTE_SCW3_PROFILE_EVENTS" |
    throw (IO.userError "missing diagnostic progress path")
  IO.FS.withFile (System.FilePath.mk file) .append fun stream => do
    stream.putStrLn message
    stream.flush

private def phaseStart (label : String) : IO Nat := do
  mark ("PHASE11_BEGIN " ++ label)
  IO.monoNanosNow

private def phaseEnd (label : String) (start : Nat) : IO Unit := do
  let finish ← IO.monoNanosNow
  mark ("PHASE11_DONE " ++ label ++ " " ++ toString (finish-start))

private def timedTranslate (v : Value) (original : CheckedBridge.Original) : IO Unit := do
  let stamp ← phaseStart "typed_request"
  let f ← unwrap (envelopeFields v)
  let rq ← unwrap (field f "request")
  let (n, _, aa, pp) ← unwrap (requestShape rq)
  let a ← unwrap (obj rq ["amplitude_queries","circuit","policy","probability_queries","schema"])
  let c ← unwrap (obj (← unwrap (field a "circuit")) ["gates","initial_basis","qubits"])
  let initialWord ← unwrap (nat (← unwrap (field c "initial_basis")) (2^n-1) "initial basis")
  let basis ← unwrap (guardedWord n initialWord "initial basis")
  let gates ← unwrap ((← unwrap (arr (← unwrap (field c "gates")) "gates")).mapM (gate n))
  let wh ← unwrap (hints gates (← unwrap (arr (← unwrap (field f "hadamards")) "Hadamard witnesses")))
  let aq ← unwrap (aa.mapM (fun x => guardedWord n x "amplitude query"))
  let pq ← unwrap (pp.mapM (query n))
  let qs : Queries n := ⟨aq, pq⟩
  let rawState ← unwrap (readState n (← unwrap (field f "state")))
  phaseEnd "typed_request" stamp

  let stamp ← phaseStart "transition_replay"
  let some final := replay (initial basis) gates wh |
    throw (IO.userError "rejected compact circuit replay/Hadamard proof")
  phaseEnd "transition_replay" stamp

  let stamp ← phaseStart "terminal_pack_binding"
  let r := final.1
  let compact := NormalizeModel.toPackedState final.2
  if !TerminalStateBinding.check rawState compact then
    throw (IO.userError "advertised terminal state does not match checked replay")
  phaseEnd "terminal_pack_binding" stamp

  let stamp ← phaseStart "terminal_duals"
  let some rows := ProjectionTranslation.deriveDuals compact |
    throw (IO.userError "unable to derive independent terminal duals")
  phaseEnd "terminal_duals" stamp

  let stamp ← phaseStart "amplitude_preparation"
  let amps ← unwrap (arr (← unwrap (field f "amplitudes")) "amplitudes")
  let ampW ← unwrap (arr (← unwrap (field f "amplitude_witnesses")) "amplitude witnesses")
  if amps.length != qs.amplitudes.length || amps.length != ampW.length then
    throw (IO.userError "missing or extra ordered amplitude proofs")
  let ac ← unwrap ((amps.zip ampW).mapM (fun (a,w) => readAmplitude n r a w))
  phaseEnd "amplitude_preparation" stamp

  let stamp ← phaseStart "projection_marginal_preparation"
  let proj ← unwrap ((← unwrap (arr (← unwrap (field f "projections")) "projections")).mapM (readProjection n r))
  let masks := (masksWithWidths pp).map (·.1)
  if proj.length != masks.length then
    throw (IO.userError "missing or extra projection proofs")
  let probs ← unwrap (arr (← unwrap (field f "probabilities")) "probabilities")
  let probW ← unwrap (arr (← unwrap (field f "probability_witnesses")) "probability witnesses")
  let mc ← unwrap (marginalProofs r (masks.zip proj) qs.marginals probs probW)
  let results : Results r qs := ⟨rows, ac, mc⟩
  phaseEnd "projection_marginal_preparation" stamp

  let stamp ← phaseStart "final_checked_bridge"
  if !CheckedBridge.check original basis gates wh qs results then
    throw (IO.userError "rejected ordered binding, signed amplitude or exact projected marginal proof")
  phaseEnd "final_checked_bridge" stamp

def run : IO Unit := do
  let some cp ← IO.getEnv "SHARKBYTE_SCW3_CERTIFICATE" | throw (IO.userError "missing certificate path")
  let some rq ← IO.getEnv "SHARKBYTE_SCW3_EXPECTED" | throw (IO.userError "missing expected-request path")
  let stamp ← phaseStart "read_inputs"
  let raw ← boundedRead (System.FilePath.mk cp) (2*1024*1024)
  let expected ← boundedRead (System.FilePath.mk rq) (256*1024+1)
  phaseEnd "read_inputs" stamp
  let stamp ← phaseStart "decode_reencode"
  let ast ← unwrap (Correspondence.checked raw)
  phaseEnd "decode_reencode" stamp
  let stamp ← phaseStart "request_binding_shape"
  let request ← unwrap (envelopeFields ast >>= fun f => field f "request")
  if (canonical request).toUTF8.data != (removeLF expected).data then
    throw (IO.userError "externally supplied expected request differs byte-for-byte")
  let (digest, body) ← unwrap (validate ast expected)
  phaseEnd "request_binding_shape" stamp
  let stamp ← phaseStart "literal_original"
  let original ← unwrap (extractOriginal ast)
  phaseEnd "literal_original" stamp
  timedTranslate ast original

  let stamp ← phaseStart "unchanged_acceptance_guard_not_part_of_stage_breakdown"
  let accepted ← unwrap (acceptBytes raw expected)
  if accepted.digest != digest || accepted.body != body then
    throw (IO.userError "profiling decomposition differed from unchanged Phase 9 core")
  phaseEnd "unchanged_acceptance_guard_not_part_of_stage_breakdown" stamp
  IO.println digest
  IO.println body

end SharkByte.Phase11Profile

#eval SharkByte.Phase11Profile.run
