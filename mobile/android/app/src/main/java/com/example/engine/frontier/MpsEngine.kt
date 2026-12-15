package com.example.engine.frontier

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * Matrix-product-state (MPS) execution of connected circuits on a 1D chain, with explicit resource budgets.
 *
 * Method: qubits live on a chain of sites. One-qubit gates act on one site tensor. A two-qubit gate on
 * neighbouring sites contracts the two tensors, applies the gate and splits them again by SVD. Gates on
 * distant qubits are routed by SWAP updates (the qubit-to-site permutation is kept, not undone). The
 * state is kept in mixed canonical form: before every split the orthogonality centre is moved onto the
 * pair, so the singular values of the split are the Schmidt coefficients of the whole (unnormalised)
 * state across that cut, and discarding some of them is an orthogonal projection of the whole state.
 *
 * Error accounting (exact arithmetic): if split k discards weight w_k (sum of discarded squared singular
 * values), the final unnormalised state psi and the exact state phi satisfy ||psi - phi|| <= sum_k sqrt(w_k),
 * and ||psi||^2 = 1 - sum_k w_k. Rounding is not covered by that bound; the engine reports the residual of
 * the norm identity as a floating-point diagnostic, not as a bound. See docs/frontier-mps.md.
 *
 * The engine never renormalises, never switches method, and never returns results once a declared budget
 * or tolerance has been exceeded.
 */
object MpsEngine {
    const val ENGINE_ID = "sharkbyte.mps.v1"
    /** Singular values s <= FLOOR_REL * s_max of a split are treated as numerical zeros and discarded (and counted). */
    const val FLOOR_REL = 1e-12

    enum class Policy { NO_TRUNCATION, TRUNCATE_TO_MAX_BOND }

    class Budget(
        val maxBond: Int,
        val maxMemoryBytes: Long,
        val maxWork: Long,
        val maxWallMillis: Long,
        val policy: Policy,
        /** Largest acceptable state-error bound sum_k sqrt(w_k); null means no tolerance was declared. */
        val tolerance: Double?,
    ) {
        init {
            require(maxBond in 1..4096) { "maxBond out of range" }
            require(maxMemoryBytes > 0 && maxWork > 0 && maxWallMillis > 0) { "budgets must be positive" }
            require(tolerance == null || (tolerance.isFinite() && tolerance >= 0)) { "invalid tolerance" }
        }
    }

    enum class Outcome(val success: Boolean, val label: String) {
        /** Floating-point contraction; only numerical zeros (below FLOOR_REL) were discarded, and they are counted in the bound. */
        NUMERICAL(true, "numerical (floating point, no truncation)"),
        /** Truncation happened and the exact-arithmetic bound stayed within the declared tolerance. */
        TRUNCATION_BOUNDED_APPROXIMATION(true, "approximation within declared truncation bound"),
        /** Truncation happened and no tolerance was declared: results are reported with their bound, unaccepted. */
        UNCERTIFIED_APPROXIMATION(true, "uncertified approximation (no tolerance declared)"),
        ACCURACY_BUDGET_EXCEEDED(false, "stopped: truncation bound exceeded the declared tolerance"),
        BUDGET_EXHAUSTED(false, "stopped: resource budget exhausted"),
        UNSUPPORTED(false, "unsupported workload"),
        NUMERICAL_FAILURE(false, "stopped: numerical failure"),
        CANCELLED(false, "cancelled"),
    }

    class Monitor {
        @Volatile var cancelled = false
        @Volatile var gatesDone = 0
        @Volatile var totalGates = 0
    }

    class Amplitude(val bits: String, val re: Double, val im: Double)
    class Expectation(val pauli: String, val re: Double, val im: Double)

    class Result(
        val outcome: Outcome,
        val reason: String?,
        val gatesApplied: Int,
        val amplitudes: List<Amplitude>,
        val expectations: List<Expectation>,
        val normSquared: Double?,
        val floorWeight: Double,
        val truncatedWeight: Double,
        val truncationBound: Double,
        val truncationEvents: Int,
        val floorEvents: Int,
        val maxBond: Int,
        val maxRankBeforeTruncation: Int,
        val finalBonds: IntArray,
        val entropyBits: DoubleArray?,
        val twoSiteUpdates: Int,
        val swaps: Int,
        val svdSweepsMax: Int,
        val accountedPeakBytes: Long,
        val work: Long,
        val wallMillis: Double,
        val finalQubitOrder: IntArray,
    ) {
        /** |<psi|psi> - (1 - sum w)|: zero in exact arithmetic; a rounding diagnostic, not a bound. */
        /** Interleaved re/im of all 2^n amplitudes when requested (tests only). */
        var fullState: DoubleArray? = null
        val normIdentityResidual: Double? get() = normSquared?.let { abs(it - (1.0 - floorWeight - truncatedWeight)) }
    }

    private class Stop(val outcome: Outcome, val reason: String) : Exception(reason)

    /** [fullStateUpTo]: for n <= this, also contract every basis amplitude (index bit k = qubit k); for tests. */
    fun run(circuit: FrontierCircuit, budget: Budget, monitor: Monitor = Monitor(), entropy: Boolean = true,
            fullStateUpTo: Int = 0): Result = Run(circuit, budget, monitor, fullStateUpTo).execute(entropy)

    private class Run(val c: FrontierCircuit, val b: Budget, val mon: Monitor, val fullStateUpTo: Int) {
        val n = c.qubits
        val bond = IntArray(n + 1) { 1 }
        var re = Array(n) { DoubleArray(2).also { it[0] = 1.0 } }   // |0> on every site
        var im = Array(n) { DoubleArray(2) }
        val siteOf = IntArray(n) { it }
        val qubitAt = IntArray(n) { it }
        var center = 0
        val t0 = System.nanoTime()
        var work = 0L
        var peak = 0L
        var floorW = 0.0; var truncW = 0.0; var bound = 0.0
        var truncEvents = 0; var floorEvents = 0
        var maxBond = 1; var maxRank = 1
        var updates = 0; var swaps = 0; var sweepsMax = 0
        var gatesApplied = 0

        fun elapsedMs() = (System.nanoTime() - t0) / 1e6
        fun check() {
            if (mon.cancelled || Thread.currentThread().isInterrupted) throw Stop(Outcome.CANCELLED, "cancelled")
            if (elapsedMs() > b.maxWallMillis) throw Stop(Outcome.BUDGET_EXHAUSTED, "wall_time")
        }
        fun live(): Long { var s = 0L; for (k in 0 until n) s += 32L * bond[k] * bond[k + 1]; return s }
        fun addWork(w: Long) { work += w; if (work > b.maxWork) throw Stop(Outcome.BUDGET_EXHAUSTED, "work") }

        fun execute(entropyWanted: Boolean): Result {
            mon.totalGates = c.gates.size
            peak = live()
            try {
                for (g in c.gates) {
                    check()
                    if (g.isTwoQubit) applyTwo(g) else applyOne(g)
                    gatesApplied++
                    mon.gatesDone = gatesApplied
                }
                val amps = ArrayList<Amplitude>(); val exps = ArrayList<Expectation>()
                for (q in c.queries) when (q) {
                    is FQuery.Amplitude -> { val (r, i) = amplitude(q.bits); amps += Amplitude(q.bits, r, i) }
                    is FQuery.Expect -> { val (r, i) = expectation(q.paulis.toMap()); exps += Expectation(q.text, r, i) }
                }
                val norm = expectation(emptyMap()).first
                val truncated = truncEvents > 0
                val outcome = when {
                    !truncated -> Outcome.NUMERICAL
                    b.tolerance == null -> Outcome.UNCERTIFIED_APPROXIMATION
                    else -> Outcome.TRUNCATION_BOUNDED_APPROXIMATION   // bound <= tolerance is enforced at every split
                }
                val ent = if (entropyWanted) try { entropies() } catch (e: Stop) {
                    if (e.outcome == Outcome.CANCELLED) throw e
                    null   // diagnostics that would exceed the budget are skipped, not the results
                } catch (e: ComplexSvd.NoConvergence) { null } else null
                val full = if (n <= fullStateUpTo) DoubleArray(2 shl n).also { v ->
                    val sb = CharArray(n)
                    for (x in 0 until (1 shl n)) {
                        for (k in 0 until n) sb[k] = if ((x shr k) and 1 == 1) '1' else '0'
                        val (r, i) = amplitude(String(sb)); v[2 * x] = r; v[2 * x + 1] = i
                    }
                } else null
                return result(outcome, null, amps, exps, norm, ent).also { it.fullState = full }
            } catch (e: Stop) {
                return result(e.outcome, e.reason, emptyList(), emptyList(), null, null)
            } catch (e: ComplexSvd.NoConvergence) {
                return result(Outcome.NUMERICAL_FAILURE, e.message, emptyList(), emptyList(), null, null)
            }
        }

        fun result(o: Outcome, reason: String?, a: List<Amplitude>, e: List<Expectation>, norm: Double?, ent: DoubleArray?) = Result(
            o, reason, gatesApplied, a, e, norm, floorW, truncW, bound, truncEvents, floorEvents, maxBond, maxRank,
            bond.copyOfRange(1, n), ent, updates, swaps, sweepsMax, peak, work, elapsedMs(), qubitAt.copyOf(),
        )

        // ---- gates -------------------------------------------------------------------------------------

        fun applyOne(g: FGate) {
            val (gr, gi) = oneQubitMatrix(g)
            val k = siteOf[g.qubits[0]]
            val dl = bond[k]; val dr = bond[k + 1]
            val r = re[k]; val i = im[k]
            for (l in 0 until dl) for (x in 0 until dr) {
                val i0 = (l * 2) * dr + x; val i1 = (l * 2 + 1) * dr + x
                val ar = r[i0]; val ai = i[i0]; val br = r[i1]; val bi = i[i1]
                r[i0] = gr[0] * ar - gi[0] * ai + gr[1] * br - gi[1] * bi
                i[i0] = gr[0] * ai + gi[0] * ar + gr[1] * bi + gi[1] * br
                r[i1] = gr[2] * ar - gi[2] * ai + gr[3] * br - gi[3] * bi
                i[i1] = gr[2] * ai + gi[2] * ar + gr[3] * bi + gi[3] * br
            }
            addWork(4L * dl * dr)
        }

        fun applyTwo(g: FGate) {
            val a = g.qubits[0]; val q = g.qubits[1]
            // Route q next to a with SWAP updates; the centre follows the moving qubit.
            while (abs(siteOf[a] - siteOf[q]) > 1) {
                val s = siteOf[q]; val next = if (siteOf[a] > s) s + 1 else s - 1
                val k = min(s, next)
                towards(k)
                twoSite(k, SWAP, centerRight = next > s)
                val qa = qubitAt[k]; val qb = qubitAt[k + 1]
                qubitAt[k] = qb; qubitAt[k + 1] = qa; siteOf[qb] = k; siteOf[qa] = k + 1
                swaps++
            }
            val k = min(siteOf[a], siteOf[q])
            val m = twoQubitMatrix(g)
            val ordered = if (qubitAt[k] == a) m else swapOperands(m)
            towards(k)
            twoSite(k, ordered, centerRight = center == k)
        }

        /** Move the centre onto site k or k+1, whichever is closer. */
        fun towards(k: Int) {
            while (center < k) twoSite(center, null, centerRight = true)
            while (center > k + 1) twoSite(center - 1, null, centerRight = false)
        }

        /** Contract sites k, k+1, apply [gate] (null = identity), split by SVD; the centre ends on k+1 or k. */
        fun twoSite(k: Int, gate: Pair<DoubleArray, DoubleArray>?, centerRight: Boolean) {
            check()
            val dl = bond[k]; val dm = bond[k + 1]; val dr = bond[k + 2]
            val rows = dl * 2; val cols = 2 * dr; val p = min(rows, cols)
            val workspace = 16L * (3L * rows * cols + rows.toLong() * p + cols.toLong() * max(rows, cols) + max(rows, cols).toLong() * max(rows, cols))
            val predicted = live() + workspace
            if (predicted > b.maxMemoryBytes) throw Stop(Outcome.BUDGET_EXHAUSTED, "memory")
            peak = max(peak, predicted)
            val aR = re[k]; val aI = im[k]; val bR = re[k + 1]; val bI = im[k + 1]
            val tR = DoubleArray(rows * cols); val tI = DoubleArray(rows * cols)
            for (row in 0 until rows) for (mm in 0 until dm) {
                val xr = aR[row * dm + mm]; val xi = aI[row * dm + mm]
                if (xr == 0.0 && xi == 0.0) continue
                for (col in 0 until cols) {
                    val s2 = col / dr; val r = col % dr
                    val yr = bR[(mm * 2 + s2) * dr + r]; val yi = bI[(mm * 2 + s2) * dr + r]
                    tR[row + col * rows] += xr * yr - xi * yi
                    tI[row + col * rows] += xr * yi + xi * yr
                }
            }
            addWork(rows.toLong() * dm * cols)
            if (gate != null) {
                val (gr, gi) = gate
                val vr = DoubleArray(4); val vi = DoubleArray(4)
                for (l in 0 until dl) for (r in 0 until dr) {
                    for (s1 in 0..1) for (s2 in 0..1) { val idx = (l * 2 + s1) + (s2 * dr + r) * rows; vr[s1 * 2 + s2] = tR[idx]; vi[s1 * 2 + s2] = tI[idx] }
                    for (o in 0 until 4) {
                        var sr = 0.0; var si = 0.0
                        for (x in 0 until 4) { sr += gr[o * 4 + x] * vr[x] - gi[o * 4 + x] * vi[x]; si += gr[o * 4 + x] * vi[x] + gi[o * 4 + x] * vr[x] }
                        val idx = (l * 2 + o / 2) + ((o % 2) * dr + r) * rows
                        tR[idx] = sr; tI[idx] = si
                    }
                }
                addWork(16L * dl * dr)
            }
            val svd = ComplexSvd.svd(rows, cols, tR, tI, ::check)
            addWork(svd.work)
            sweepsMax = max(sweepsMax, svd.sweeps)
            updates++
            val s = svd.s
            val smax = s[0]
            if (!(smax > 0.0) || !smax.isFinite()) throw Stop(Outcome.NUMERICAL_FAILURE, "zero or non-finite state at split $k")
            var keepFloor = 0
            while (keepFloor < s.size && s[keepFloor] > FLOOR_REL * smax) keepFloor++
            var keep = keepFloor
            if (keep > b.maxBond) {
                if (b.policy == Policy.NO_TRUNCATION) throw Stop(Outcome.BUDGET_EXHAUSTED, "bond (needs $keep > ${b.maxBond})")
                keep = b.maxBond
            }
            var fw = 0.0; var tw = 0.0
            for (j in keepFloor until s.size) fw += s[j] * s[j]
            for (j in keep until keepFloor) tw += s[j] * s[j]
            if (fw > 0) floorEvents++
            if (keep < keepFloor) truncEvents++
            floorW += fw; truncW += tw
            bound += sqrt(fw + tw)
            maxRank = max(maxRank, keepFloor)
            maxBond = max(maxBond, keep)
            if (b.tolerance != null && bound > b.tolerance) throw Stop(Outcome.ACCURACY_BUDGET_EXCEEDED, "bound $bound > tolerance ${b.tolerance}")
            val lR = DoubleArray(rows * keep); val lI = DoubleArray(rows * keep)
            val rR = DoubleArray(keep * cols); val rI = DoubleArray(keep * cols)
            for (j in 0 until keep) {
                val sl = if (centerRight) 1.0 else s[j]
                val sr = if (centerRight) s[j] else 1.0
                for (row in 0 until rows) { lR[row * keep + j] = svd.uRe[row + j * rows] * sl; lI[row * keep + j] = svd.uIm[row + j * rows] * sl }
                for (col in 0 until cols) {
                    val s2 = col / dr; val r = col % dr
                    rR[(j * 2 + s2) * dr + r] = svd.vRe[col + j * cols] * sr
                    rI[(j * 2 + s2) * dr + r] = -svd.vIm[col + j * cols] * sr
                }
            }
            re[k] = lR; im[k] = lI; re[k + 1] = rR; im[k + 1] = rI
            bond[k + 1] = keep
            center = if (centerRight) k + 1 else k
            addWork((rows + cols).toLong() * keep)
        }

        // ---- queries -----------------------------------------------------------------------------------

        fun amplitude(bits: String): Pair<Double, Double> {
            var vr = doubleArrayOf(1.0); var vi = doubleArrayOf(0.0)
            for (k in 0 until n) {
                val bit = bits[qubitAt[k]] - '0'
                val dl = bond[k]; val dr = bond[k + 1]
                val nr = DoubleArray(dr); val ni = DoubleArray(dr)
                for (l in 0 until dl) for (r in 0 until dr) {
                    val ar = re[k][(l * 2 + bit) * dr + r]; val ai = im[k][(l * 2 + bit) * dr + r]
                    nr[r] += vr[l] * ar - vi[l] * ai; ni[r] += vr[l] * ai + vi[l] * ar
                }
                addWork(dl.toLong() * dr)
                vr = nr; vi = ni
            }
            check()
            return vr[0] to vi[0]
        }

        /** <psi| P |psi> for a Pauli product given as qubit -> 'X'|'Y'|'Z' (empty = <psi|psi>). Unnormalised. */
        fun expectation(paulis: Map<Int, Char>): Pair<Double, Double> {
            var lr = doubleArrayOf(1.0); var li = doubleArrayOf(0.0)   // L[ket, bra], dl x dl
            for (k in 0 until n) {
                check()
                val dl = bond[k]; val dr = bond[k + 1]
                val ar = re[k]; val ai = im[k]
                val op = paulis[qubitAt[k]]
                // OA[l, s', r] = sum_s O[s', s] A[l, s, r]
                val oR: DoubleArray; val oI: DoubleArray
                if (op == null) { oR = ar; oI = ai } else {
                    oR = DoubleArray(ar.size); oI = DoubleArray(ai.size)
                    for (l in 0 until dl) for (r in 0 until dr) {
                        val i0 = (l * 2) * dr + r; val i1 = (l * 2 + 1) * dr + r
                        when (op) {
                            'X' -> { oR[i0] = ar[i1]; oI[i0] = ai[i1]; oR[i1] = ar[i0]; oI[i1] = ai[i0] }
                            'Y' -> { oR[i0] = ai[i1]; oI[i0] = -ar[i1]; oR[i1] = -ai[i0]; oI[i1] = ar[i0] }   // [[0,-i],[i,0]]
                            else -> { oR[i0] = ar[i0]; oI[i0] = ai[i0]; oR[i1] = -ar[i1]; oI[i1] = -ai[i1] }
                        }
                    }
                }
                // T[l', s', r] = sum_l L[l, l'] OA[l, s', r]
                val tR = DoubleArray(dl * 2 * dr); val tI = DoubleArray(dl * 2 * dr)
                for (l in 0 until dl) for (lp in 0 until dl) {
                    val xr = lr[l * dl + lp]; val xi = li[l * dl + lp]
                    if (xr == 0.0 && xi == 0.0) continue
                    for (sr in 0 until 2 * dr) {
                        val yr = oR[l * 2 * dr + sr]; val yi = oI[l * 2 * dr + sr]
                        tR[lp * 2 * dr + sr] += xr * yr - xi * yi; tI[lp * 2 * dr + sr] += xr * yi + xi * yr
                    }
                }
                // L'[r, r'] = sum_{l', s'} T[l', s', r] conj(A[l', s', r'])
                val nr = DoubleArray(dr * dr); val ni = DoubleArray(dr * dr)
                for (lp in 0 until dl) for (s in 0..1) {
                    val base = (lp * 2 + s) * dr
                    for (r in 0 until dr) {
                        val xr = tR[base + r]; val xi = tI[base + r]
                        if (xr == 0.0 && xi == 0.0) continue
                        for (rp in 0 until dr) {
                            val yr = ar[base + rp]; val yi = -ai[base + rp]
                            nr[r * dr + rp] += xr * yr - xi * yi; ni[r * dr + rp] += xr * yi + xi * yr
                        }
                    }
                }
                addWork(2L * dl * dl * dr + 2L * dl * dr * dr)
                lr = nr; li = ni
            }
            return lr[0] to li[0]
        }

        /** Entanglement entropy (bits) across every cut, from a canonical sweep of a copy. Diagnostic only. */
        fun entropies(): DoubleArray {
            val cr = Array(n) { re[it].copyOf() }; val ci = Array(n) { im[it].copyOf() }
            val bd = bond.copyOf()
            // Bring the copy into left-canonical form up to each cut with single-site SVDs, starting from the left.
            // The copy is first made right-canonical right of site 0 by sweeping right-to-left.
            for (k in n - 1 downTo 1) {
                val dl = bd[k]; val dr = bd[k + 1]
                // A[k] as (dl) x (2 dr): A = U S V^H; A[k] = V^H, A[k-1] <- A[k-1] U S
                val rows = dl; val cols = 2 * dr
                val mR = DoubleArray(rows * cols); val mI = DoubleArray(rows * cols)
                for (l in 0 until dl) for (x in 0 until cols) { mR[l + x * rows] = cr[k][l * cols + x]; mI[l + x * rows] = ci[k][l * cols + x] }
                val svd = ComplexSvd.svd(rows, cols, mR, mI, ::check); addWork(svd.work)
                val p = svd.p
                val nR = DoubleArray(p * cols); val nI = DoubleArray(p * cols)
                for (j in 0 until p) for (x in 0 until cols) { nR[j * cols + x] = svd.vRe[x + j * cols]; nI[j * cols + x] = -svd.vIm[x + j * cols] }
                val pl = bd[k - 1]
                val oR = DoubleArray(pl * 2 * p); val oI = DoubleArray(pl * 2 * p)
                for (row in 0 until pl * 2) for (l in 0 until dl) {
                    val xr = cr[k - 1][row * dl + l]; val xi = ci[k - 1][row * dl + l]
                    for (j in 0 until p) {
                        val ur = svd.uRe[l + j * rows] * svd.s[j]; val ui = svd.uIm[l + j * rows] * svd.s[j]
                        oR[row * p + j] += xr * ur - xi * ui; oI[row * p + j] += xr * ui + xi * ur
                    }
                }
                cr[k] = nR; ci[k] = nI; cr[k - 1] = oR; ci[k - 1] = oI; bd[k] = p
            }
            val out = DoubleArray(n - 1)
            for (k in 0 until n - 1) {
                val dl = bd[k]; val dr = bd[k + 1]
                val rows = dl * 2; val cols = dr
                val mR = DoubleArray(rows * cols); val mI = DoubleArray(rows * cols)
                for (row in 0 until rows) for (x in 0 until cols) { mR[row + x * rows] = cr[k][row * cols + x]; mI[row + x * rows] = ci[k][row * cols + x] }
                val svd = ComplexSvd.svd(rows, cols, mR, mI, ::check); addWork(svd.work)
                val p = svd.p
                var tot = 0.0; for (v in svd.s) tot += v * v
                var h = 0.0
                for (v in svd.s) { val q = v * v / tot; if (q > 1e-300) h -= q * ln(q) / ln(2.0) }
                out[k] = h
                // A[k] <- U, A[k+1] <- S V^H A[k+1]
                val nR = DoubleArray(rows * p); val nI = DoubleArray(rows * p)
                for (row in 0 until rows) for (j in 0 until p) { nR[row * p + j] = svd.uRe[row + j * rows]; nI[row * p + j] = svd.uIm[row + j * rows] }
                val nd = bd[k + 2]
                val oR = DoubleArray(p * 2 * nd); val oI = DoubleArray(p * 2 * nd)
                for (j in 0 until p) for (m in 0 until dr) {
                    val vr = svd.vRe[m + j * cols] * svd.s[j]; val vi = -svd.vIm[m + j * cols] * svd.s[j]
                    for (x in 0 until 2 * nd) {
                        val yr = cr[k + 1][m * 2 * nd + x]; val yi = ci[k + 1][m * 2 * nd + x]
                        oR[j * 2 * nd + x] += vr * yr - vi * yi; oI[j * 2 * nd + x] += vr * yi + vi * yr
                    }
                }
                cr[k] = nR; ci[k] = nI; cr[k + 1] = oR; ci[k + 1] = oI; bd[k + 1] = p
            }
            return out
        }
    }

    // ---- gate matrices (Qiskit conventions; two-qubit index = first operand * 2 + second operand) ----------

    private val SWAP = mat4(intArrayOf(0, 2, 1, 3))

    private fun mat4(perm: IntArray): Pair<DoubleArray, DoubleArray> {
        val r = DoubleArray(16); for (o in 0 until 4) r[o * 4 + perm[o]] = 1.0
        return r to DoubleArray(16)
    }

    fun oneQubitMatrix(g: FGate): Pair<DoubleArray, DoubleArray> {
        val h = 1 / sqrt(2.0)
        val c = cos(g.angle / 2); val s = sin(g.angle / 2)
        return when (g.name) {
            "h" -> doubleArrayOf(h, h, h, -h) to DoubleArray(4)
            "x" -> doubleArrayOf(0.0, 1.0, 1.0, 0.0) to DoubleArray(4)
            "y" -> DoubleArray(4) to doubleArrayOf(0.0, -1.0, 1.0, 0.0)
            "z" -> doubleArrayOf(1.0, 0.0, 0.0, -1.0) to DoubleArray(4)
            "s" -> doubleArrayOf(1.0, 0.0, 0.0, 0.0) to doubleArrayOf(0.0, 0.0, 0.0, 1.0)
            "sdg" -> doubleArrayOf(1.0, 0.0, 0.0, 0.0) to doubleArrayOf(0.0, 0.0, 0.0, -1.0)
            "t" -> doubleArrayOf(1.0, 0.0, 0.0, cos(PI / 4)) to doubleArrayOf(0.0, 0.0, 0.0, sin(PI / 4))
            "tdg" -> doubleArrayOf(1.0, 0.0, 0.0, cos(PI / 4)) to doubleArrayOf(0.0, 0.0, 0.0, -sin(PI / 4))
            "rx" -> doubleArrayOf(c, 0.0, 0.0, c) to doubleArrayOf(0.0, -s, -s, 0.0)
            "ry" -> doubleArrayOf(c, -s, s, c) to DoubleArray(4)
            "rz" -> doubleArrayOf(c, 0.0, 0.0, c) to doubleArrayOf(-s, 0.0, 0.0, s)
            else -> throw IllegalArgumentException("not a one-qubit gate: ${g.name}")
        }
    }

    fun twoQubitMatrix(g: FGate): Pair<DoubleArray, DoubleArray> = when (g.name) {
        "cx" -> mat4(intArrayOf(0, 1, 3, 2))      // |a b> -> |a, b xor a>, a = control
        "swap" -> SWAP
        "cz" -> { val (r, i) = mat4(intArrayOf(0, 1, 2, 3)); r[15] = -1.0; r to i }
        "cp" -> { val (r, i) = mat4(intArrayOf(0, 1, 2, 3)); r[15] = cos(g.angle); i[15] = sin(g.angle); r to i }
        "rzz" -> {
            val r = DoubleArray(16); val i = DoubleArray(16)
            val c = cos(g.angle / 2); val s = sin(g.angle / 2)
            for ((o, sign) in listOf(0 to -1.0, 1 to 1.0, 2 to 1.0, 3 to -1.0)) { r[o * 5] = c; i[o * 5] = sign * s }
            r to i
        }
        else -> throw IllegalArgumentException("not a two-qubit gate: ${g.name}")
    }

    /** The same gate with its operands exchanged: G'[(b,a),(d,c)] = G[(a,b),(c,d)]. */
    fun swapOperands(m: Pair<DoubleArray, DoubleArray>): Pair<DoubleArray, DoubleArray> {
        val r = DoubleArray(16); val i = DoubleArray(16)
        fun sw(x: Int) = (x % 2) * 2 + x / 2
        for (o in 0 until 4) for (x in 0 until 4) { r[sw(o) * 4 + sw(x)] = m.first[o * 4 + x]; i[sw(o) * 4 + sw(x)] = m.second[o * 4 + x] }
        return r to i
    }
}
