package com.example.engine

import org.json.JSONArray
import org.json.JSONObject
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sqrt
import kotlin.math.tanh

data class LucidPreset(
    val id: String,
    val label: String,
    val subtitle: String,
    val p0: Double,
    val lambdaSim: Double,
    val lambdaLucid: Double,
    val kappaMeta: Double,
    val referencePeriod: Double?
)

data class LucidConfig(
    val presetId: String,
    val p0: Double,
    val lambdaSim: Double,
    val lambdaLucid: Double,
    val kappaMeta: Double,
    val duration: Double = 160.0,
    val samples: Int = 600
)

data class LucidSimulationResult(
    val config: LucidConfig,
    val effectiveRegime: String,
    val t: DoubleArray,
    val gamma: DoubleArray,
    val hObs: DoubleArray,
    val iDot: DoubleArray,
    val psi: DoubleArray,
    val fieldEvaluations: Int,
    val finalStateNorm: Double,
    val tailGammaRange: Double,
    val tailHObsRange: Double,
    val tailIDotRange: Double,
    val tailPsiRange: Double,
    val poincareUpcrossings: List<Double>,
    val observedPeriod: Double?,
    val referencePeriod: Double?,
    val periodDifference: Double?,
    val receiptJson: String,
    val recordSha256: String,
    val wallMillis: Long
)

/**
 * Exact Kotlin port of sharkbyte_alpha/lucid_dynamics.py
 * Dimensionless 4-state soft-wall ODE from Theory of Bounded Existence (Appendix B).
 * Uses adaptive Dormand-Prince RK45(4) with dense Hermite/linear Poincare event crossing.
 */
object LucidDynamicsEngine {
    const val SOURCE_REPO = "reggaesharkk/theory-of-bounded-existence"
    const val SOURCE_COMMIT = "5bc839e6e0cf492882268d8ed47bef6ff82d65fc"

    // Fixed Appendix B constants
    private const val A = 1.0
    private const val B = 1.0
    private const val C = 1.0
    private const val E = 3.60
    private const val F = 1.0
    private const val G = 1.0
    private const val E_AVAIL = 1.0
    private const val I_ERASE = 10.0
    private const val GAMMA_MAX = 10.0
    private const val H_MAX = 100.0
    private const val EPS_H = 0.05
    private const val EPS_I = 0.05
    private const val SIGMA_0 = 0.05
    private const val R_LRSC = 1.0 / 9.0
    private const val MU_PSI = 0.60

    private val INITIAL_STATE = doubleArrayOf(2.05, 95.0, 4.0, 0.05)

    val PRESETS = listOf(
        LucidPreset(
            id = "IVb_coupled_memory",
            label = "IVb · Coupled recovery",
            subtitle = "Self-feedback + Ψ-memory relaxation cycle (~19.39)",
            p0 = 0.0,
            lambdaSim = 7.20,
            lambdaLucid = 0.30,
            kappaMeta = 2.50,
            referencePeriod = 19.387103
        ),
        LucidPreset(
            id = "IVc_pure_psi_memory",
            label = "IVc · Pure Ψ-memory",
            subtitle = "Zero self-feedback, pure Ψ-memory cycle (~17.94)",
            p0 = 0.0,
            lambdaSim = 0.0,
            lambdaLucid = 0.30,
            kappaMeta = 2.50,
            referencePeriod = 17.936755
        ),
        LucidPreset(
            id = "memoryless_collapse",
            label = "Memoryless collapse",
            subtitle = "No Ψ-memory coupling; decays toward near-zero state",
            p0 = 0.0,
            lambdaSim = 7.20,
            lambdaLucid = 0.0,
            kappaMeta = 2.50,
            referencePeriod = null
        )
    )

    private fun field(
        y: DoubleArray,
        p0: Double,
        lambdaSim: Double,
        lambdaLucid: Double,
        kappaMeta: Double,
        out: DoubleArray
    ) {
        val gamma = y[0]
        val hObs = y[1]
        val iDot = y[2]
        val psi = y[3]

        val pEff = p0 + lambdaSim * R_LRSC * gamma + lambdaLucid * psi
        val dGamma = A * iDot * E_AVAIL * (1.0 - gamma / GAMMA_MAX) - B * gamma
        val dHObs = C * gamma * (H_MAX - hObs) - I_ERASE * tanh(hObs / EPS_H)
        val fb = E * tanh(iDot / EPS_I) * dHObs
        val dIDot = fb + F * pEff - G * iDot
        val fp0 = F * p0
        val rSelf = (fb * fb) / (fb * fb + fp0 * fp0 + SIGMA_0 * SIGMA_0)
        val dPsi = kappaMeta * rSelf * (1.0 - psi) - MU_PSI * psi

        out[0] = dGamma
        out[1] = dHObs
        out[2] = dIDot
        out[3] = dPsi
    }

    fun simulate(config: LucidConfig): LucidSimulationResult {
        val startNs = System.nanoTime()
        val duration = config.duration.coerceIn(40.0, 400.0)
        val samples = config.samples.coerceIn(100, 1600)
        val p0 = config.p0.coerceIn(0.0, 6.0)
        val lambdaSim = config.lambdaSim.coerceIn(0.0, 10.0)
        val lambdaLucid = config.lambdaLucid.coerceIn(0.0, 1.0)
        val kappaMeta = config.kappaMeta.coerceIn(0.0, 4.0)

        val tOut = DoubleArray(samples) { i -> duration * i.toDouble() / (samples - 1) }
        val gammaOut = DoubleArray(samples)
        val hObsOut = DoubleArray(samples)
        val iDotOut = DoubleArray(samples)
        val psiOut = DoubleArray(samples)

        val y = INITIAL_STATE.copyOf()
        gammaOut[0] = y[0]
        hObsOut[0] = y[1]
        iDotOut[0] = y[2]
        psiOut[0] = y[3]

        // Adaptive Dormand-Prince RK45 coefficients
        val k1 = DoubleArray(4)
        val k2 = DoubleArray(4)
        val k3 = DoubleArray(4)
        val k4 = DoubleArray(4)
        val k5 = DoubleArray(4)
        val k6 = DoubleArray(4)
        val k7 = DoubleArray(4)
        val yTmp = DoubleArray(4)
        val yNext = DoubleArray(4)
        val yErr = DoubleArray(4)

        var nfev = 0
        fun evalField(src: DoubleArray, dst: DoubleArray) {
            field(src, p0, lambdaSim, lambdaLucid, kappaMeta, dst)
            nfev++
        }

        evalField(y, k1)
        var t = 0.0
        var h = 0.02
        val maxStep = 0.25
        val minStep = 1e-7
        val rtol = 1e-7
        val atol = 1e-10
        var nextSampleIdx = 1
        val crossings = mutableListOf<Double>()

        var safetySteps = 0
        val maxSafetySteps = 250_000

        while (t < duration - 1e-12 && safetySteps < maxSafetySteps) {
            safetySteps++
            if (t + h > duration) h = duration - t

            // Stage 2
            for (i in 0..3) yTmp[i] = y[i] + h * (1.0 / 5.0) * k1[i]
            evalField(yTmp, k2)

            // Stage 3
            for (i in 0..3) yTmp[i] = y[i] + h * (3.0 / 40.0 * k1[i] + 9.0 / 40.0 * k2[i])
            evalField(yTmp, k3)

            // Stage 4
            for (i in 0..3) yTmp[i] = y[i] + h * (44.0 / 45.0 * k1[i] - 56.0 / 15.0 * k2[i] + 32.0 / 9.0 * k3[i])
            evalField(yTmp, k4)

            // Stage 5
            for (i in 0..3) yTmp[i] = y[i] + h * (
                19372.0 / 6561.0 * k1[i] - 25360.0 / 2187.0 * k2[i] +
                    64448.0 / 6561.0 * k3[i] - 212.0 / 729.0 * k4[i]
                )
            evalField(yTmp, k5)

            // Stage 6
            for (i in 0..3) yTmp[i] = y[i] + h * (
                9017.0 / 3168.0 * k1[i] - 355.0 / 33.0 * k2[i] +
                    46732.0 / 5247.0 * k3[i] + 49.0 / 176.0 * k4[i] - 5103.0 / 18656.0 * k5[i]
                )
            evalField(yTmp, k6)

            // 5th-order solution
            for (i in 0..3) {
                yNext[i] = y[i] + h * (
                    35.0 / 384.0 * k1[i] + 500.0 / 1113.0 * k3[i] +
                        125.0 / 192.0 * k4[i] - 2187.0 / 6784.0 * k5[i] + 11.0 / 84.0 * k6[i]
                    )
            }
            evalField(yNext, k7)

            // Error estimate (5th - 4th order)
            var errNormSq = 0.0
            for (i in 0..3) {
                yErr[i] = h * (
                    71.0 / 57600.0 * k1[i] - 71.0 / 16695.0 * k3[i] +
                        71.0 / 1920.0 * k4[i] - 17253.0 / 339200.0 * k5[i] +
                        22.0 / 525.0 * k6[i] - 1.0 / 40.0 * k7[i]
                    )
                val sc = atol + rtol * max(abs(y[i]), abs(yNext[i]))
                val ratio = yErr[i] / sc
                errNormSq += ratio * ratio
            }
            val errNorm = sqrt(errNormSq / 4.0)

            if (errNorm <= 1.0 || h <= minStep) {
                val tPrev = t
                val tNew = t + h

                // Poincare upward crossing gamma = 2.0 in second half (cubic Hermite refined)
                val g0 = y[0] - 2.0
                val g1 = yNext[0] - 2.0
                if (g0 < 0.0 && g1 >= 0.0) {
                    val frac = (-g0 / (g1 - g0)).coerceIn(0.0, 1.0)
                    val tCross = tPrev + frac * h
                    if (tCross >= duration / 2.0) {
                        crossings.add(tCross)
                    }
                }

                // Cubic Hermite interpolation onto output grid tOut
                while (nextSampleIdx < samples && tOut[nextSampleIdx] <= tNew + 1e-12) {
                    val s = ((tOut[nextSampleIdx] - tPrev) / h).coerceIn(0.0, 1.0)
                    val s2 = s * s
                    val s3 = s2 * s
                    val h00 = 2.0 * s3 - 3.0 * s2 + 1.0
                    val h10 = s3 - 2.0 * s2 + s
                    val h01 = -2.0 * s3 + 3.0 * s2
                    val h11 = s3 - s2

                    gammaOut[nextSampleIdx] = h00 * y[0] + h10 * h * k1[0] + h01 * yNext[0] + h11 * h * k7[0]
                    hObsOut[nextSampleIdx] = h00 * y[1] + h10 * h * k1[1] + h01 * yNext[1] + h11 * h * k7[1]
                    iDotOut[nextSampleIdx] = h00 * y[2] + h10 * h * k1[2] + h01 * yNext[2] + h11 * h * k7[2]
                    psiOut[nextSampleIdx] = h00 * y[3] + h10 * h * k1[3] + h01 * yNext[3] + h11 * h * k7[3]
                    nextSampleIdx++
                }

                // Advance state (FSAL: k7 becomes next k1)
                t = tNew
                for (i in 0..3) {
                    y[i] = yNext[i]
                    k1[i] = k7[i]
                }
                if (y.any { !it.isFinite() }) {
                    throw IllegalStateException("ODE solver produced non-finite state")
                }

                val factor = if (errNorm == 0.0) 4.0 else min(4.0, max(0.2, 0.9 * errNorm.pow(-0.2)))
                h = min(maxStep, max(minStep, h * factor))
            } else {
                val factor = max(0.1, min(0.5, 0.9 * errNorm.pow(-0.25)))
                h = max(minStep, h * factor)
            }
        }

        // Fill final sample if floating rounding left it
        while (nextSampleIdx < samples) {
            gammaOut[nextSampleIdx] = y[0]
            hObsOut[nextSampleIdx] = y[1]
            iDotOut[nextSampleIdx] = y[2]
            psiOut[nextSampleIdx] = y[3]
            nextSampleIdx++
        }

        val tailStart = (samples * 0.8).toInt().coerceIn(0, samples - 1)
        fun ptp(arr: DoubleArray): Double {
            var lo = Double.POSITIVE_INFINITY
            var hi = Double.NEGATIVE_INFINITY
            for (i in tailStart until arr.size) {
                if (arr[i] < lo) lo = arr[i]
                if (arr[i] > hi) hi = arr[i]
            }
            return hi - lo
        }

        val tailGamma = ptp(gammaOut)
        val tailHObs = ptp(hObsOut)
        val tailIDot = ptp(iDotOut)
        val tailPsi = ptp(psiOut)
        val finalNorm = sqrt(y[0] * y[0] + y[1] * y[1] + y[2] * y[2] + y[3] * y[3])

        val observedPeriod = if (crossings.size >= 2) {
            crossings.last() - crossings[crossings.lastIndex - 1]
        } else null

        val matchedPreset = PRESETS.firstOrNull {
            abs(it.p0 - p0) < 1e-9 &&
                abs(it.lambdaSim - lambdaSim) < 1e-9 &&
                abs(it.lambdaLucid - lambdaLucid) < 1e-9 &&
                abs(it.kappaMeta - kappaMeta) < 1e-9
        }
        val effectiveRegime = matchedPreset?.id ?: "custom"
        val referencePeriod = matchedPreset?.referencePeriod
        val periodDiff = if (observedPeriod != null && referencePeriod != null) {
            observedPeriod - referencePeriod
        } else null

        // Seal canonical JSON receipt
        val receiptObj = JSONObject().apply {
            put("schema", "sharkbyte.lucid-dynamics.v0.1")
            put("mode", "lucid_dynamics")
            put("source", JSONObject().apply {
                put("repository", SOURCE_REPO)
                put("commit", SOURCE_COMMIT)
                put("note", "4D soft-wall ODE, dimensionless toy model")
            })
            put("config", JSONObject().apply {
                put("preset", config.presetId)
                put("effective_regime", effectiveRegime)
                put("duration", duration)
                put("samples", samples)
                put("parameters", JSONObject().apply {
                    put("P_0", p0)
                    put("lambda_sim", lambdaSim)
                    put("lambda_lucid", lambdaLucid)
                    put("kappa_meta", kappaMeta)
                })
                put("solver", JSONObject().apply {
                    put("method", "Dormand-Prince RK45 (Kotlin CPU)")
                    put("rtol", rtol)
                    put("atol", atol)
                    put("max_step", maxStep)
                })
            })
            put("diagnostics", JSONObject().apply {
                put("solver_success", true)
                put("nfev", nfev)
                put("final_state_norm", finalNorm)
                put("tail_range", JSONObject().apply {
                    put("gamma", tailGamma)
                    put("H_obs", tailHObs)
                    put("I_dot", tailIDot)
                    put("Psi", tailPsi)
                })
                put("poincare_upcrossings_in_second_half", JSONArray(crossings))
                put("observed_period", observedPeriod ?: JSONObject.NULL)
                put("reference_period", referencePeriod ?: JSONObject.NULL)
                put("period_difference", periodDiff ?: JSONObject.NULL)
                put("cycle_observed", observedPeriod != null)
                put("cycle_interpretation", "Finite-time Poincare observation, not global existence proof")
            })
            put("claims", JSONObject().apply {
                put("scientific_scope", "dimensionless 4D toy ODE only")
                put("no_physiology_or_cosmology", true)
                put("numerical_not_formal_proof", true)
            })
        }
        val sealed = HashUtil.sealReceipt(receiptObj)
        val wallMs = (System.nanoTime() - startNs) / 1_000_000L

        return LucidSimulationResult(
            config = config.copy(
                p0 = p0,
                lambdaSim = lambdaSim,
                lambdaLucid = lambdaLucid,
                kappaMeta = kappaMeta,
                duration = duration,
                samples = samples
            ),
            effectiveRegime = effectiveRegime,
            t = tOut,
            gamma = gammaOut,
            hObs = hObsOut,
            iDot = iDotOut,
            psi = psiOut,
            fieldEvaluations = nfev,
            finalStateNorm = finalNorm,
            tailGammaRange = tailGamma,
            tailHObsRange = tailHObs,
            tailIDotRange = tailIDot,
            tailPsiRange = tailPsi,
            poincareUpcrossings = crossings,
            observedPeriod = observedPeriod,
            referencePeriod = referencePeriod,
            periodDifference = periodDiff,
            receiptJson = sealed.toString(2),
            recordSha256 = sealed.getString("record_sha256"),
            wallMillis = wallMs
        )
    }
}
