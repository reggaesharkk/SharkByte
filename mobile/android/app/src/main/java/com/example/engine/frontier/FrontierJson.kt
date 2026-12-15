package com.example.engine.frontier

import com.example.engine.HashUtil
import org.json.JSONArray
import org.json.JSONObject

/** Receipt payload for schema `sharkbyte.frontier_mps.v1` (unsealed; HashUtil.sealReceipt adds record_sha256). */
object FrontierJson {
    const val SCHEMA = "sharkbyte.frontier_mps.v1"

    private fun num(x: Double): Any = if (x.isFinite()) x else JSONObject.NULL

    fun circuit(c: FrontierCircuit): JSONObject = JSONObject()
        .put("name", c.name)
        .put("qubits", c.qubits)
        .put("gates", c.gates.size)
        .put("two_qubit_gates", c.twoQubitGates)
        .put("non_clifford_gates", c.nonCliffordGates)
        .put("depth", c.depth())
        .put("interaction_graph_connected", c.interactionGraphConnected())
        .put("queries", c.queries.size)

    fun budget(b: MpsEngine.Budget): JSONObject = JSONObject()
        .put("max_bond", b.maxBond)
        .put("max_memory_bytes", b.maxMemoryBytes)
        .put("max_work", b.maxWork)
        .put("max_wall_millis", b.maxWallMillis)
        .put("policy", b.policy.name)
        .put("tolerance", b.tolerance ?: JSONObject.NULL)

    fun result(c: FrontierCircuit, r: MpsEngine.Result): JSONObject {
        val res = JSONObject()
            .put("outcome", r.outcome.name)
            .put("success", r.outcome.success)
            .put("outcome_label", r.outcome.label)
            .put("reason", r.reason ?: JSONObject.NULL)
            .put("gates_applied", r.gatesApplied)
            .put("amplitudes", JSONArray().apply { r.amplitudes.forEach { put(JSONObject().put("bits", it.bits).put("re", num(it.re)).put("im", num(it.im))) } })
            .put("expectations", JSONArray().apply { r.expectations.forEach { put(JSONObject().put("pauli", it.pauli).put("re", num(it.re)).put("im", num(it.im))) } })
            .put("norm_squared", r.normSquared?.let { num(it) } ?: JSONObject.NULL)
        val err = JSONObject()
            .put("floor_rel", MpsEngine.FLOOR_REL)
            .put("floor_weight", r.floorWeight)
            .put("truncated_weight", r.truncatedWeight)
            .put("truncation_bound", r.truncationBound)
            .put("truncation_events", r.truncationEvents)
            .put("floor_events", r.floorEvents)
            .put("norm_identity_residual", r.normIdentityResidual?.let { num(it) } ?: JSONObject.NULL)
            .put("bound_semantics", "||psi - phi|| <= truncation_bound in exact arithmetic (psi unnormalised result, phi exact state); " +
                "|amplitude error| <= truncation_bound; |Pauli expectation error| <= 2*truncation_bound. Floating-point rounding is not bounded.")
        val res2 = JSONObject()
            .put("representation", "matrix product state, 1D chain, complex double")
            .put("max_bond", r.maxBond)
            .put("max_rank_before_truncation", r.maxRankBeforeTruncation)
            .put("final_bonds", JSONArray().apply { r.finalBonds.forEach { put(it) } })
            .put("entropy_bits", r.entropyBits?.let { e -> JSONArray().apply { e.forEach { put(num(it)) } } } ?: JSONObject.NULL)
            .put("two_site_updates", r.twoSiteUpdates)
            .put("swaps", r.swaps)
            .put("svd_sweeps_max", r.svdSweepsMax)
            .put("accounted_peak_bytes", r.accountedPeakBytes)
            .put("memory_method", "engine-accounted: live tensor bytes + predicted SVD workspace at each split (not a heap measurement)")
            .put("work_complex_madds", r.work)
            .put("wall_millis", r.wallMillis)
            .put("final_qubit_order", JSONArray().apply { r.finalQubitOrder.forEach { put(it) } })
            .put("stored_complex_numbers", r.finalBonds.let { b -> var s = 0L; for (k in 0 until c.qubits) s += 2L * (if (k == 0) 1 else b[k - 1]) * (if (k == c.qubits - 1) 1 else b[k]); s })
            .put("theoretical_state_space", "2^${c.qubits}")
        return JSONObject().put("result", res).put("error", err).put("resources", res2)
    }

    fun receipt(source: String, c: FrontierCircuit, b: MpsEngine.Budget, r: MpsEngine.Result,
                appVersion: String, timestampUtc: String): JSONObject {
        val body = result(c, r)
        return JSONObject()
            .put("schema", SCHEMA)
            .put("timestamp_utc", timestampUtc)
            .put("producer", JSONObject().put("app_version", appVersion).put("engine", MpsEngine.ENGINE_ID))
            .put("source_sha256", HashUtil.sha256Hex(source))
            .put("circuit", circuit(c))
            .put("execution", JSONObject()
                .put("mode", "mps_1d")
                .put("budget", budget(b))
                .put("contraction", JSONObject()
                    .put("method", "two-site updates with SVD splits in mixed canonical form")
                    .put("svd", "complex one-sided Jacobi, orthogonality tolerance max(1e-15, 4 m eps), columns below 1e-100 ||A||_F left unrotated, at most ${ComplexSvd.MAX_SWEEPS} sweeps")
                    .put("routing", "SWAP chain toward the first operand; qubit-to-site permutation kept")
                    .put("initial_order", "identity")
                    .put("renormalisation", "none")))
            .put("result", body.getJSONObject("result"))
            .put("error", body.getJSONObject("error"))
            .put("resources", body.getJSONObject("resources"))
            .put("assurance", JSONObject()
                .put("receipt_integrity", "SHA-256 seal over the canonical receipt")
                .put("signer_identity", "hardware key attestation when attestation.json is present")
                .put("mathematical_correctness", "not established by the app; see the verifier's independent replay")
                .put("numerical_error", "floating point; truncation bound holds in exact arithmetic only")
                .put("execution_provenance", "self-reported by the app")
                .put("performance", "self-reported timings, not verifiable"))
    }
}
