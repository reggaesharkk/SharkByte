package com.example.engine

import java.util.concurrent.Callable
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicLong
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * Scale Lab engine: the SharkByte "support scaling" workload family on a phone.
 *
 * Workloads 2^17..2^24 are the exact repository family (benchmarks/sb_quantum_benchmark/
 * support_scaling.py: frontier_sparse_40_131072.sb plus `h` on 14,16,18,20,22,2,6).
 * Workloads 2^25..2^34 are a SharkByte Mobile extension of the same circuit (`h` on
 * odd qubits 1,3,...,19); they have no desktop receipt.
 *
 * Method: the 40-qubit circuit splits into independent connected components (qubits that
 * never share a two-qubit gate). Each component is simulated exactly as a small dense
 * statevector; the full state is their tensor product. Every one of the N populated
 * amplitudes is then computed (as a product of component amplitudes) and checked on all
 * CPU cores, streaming: nothing of size N is stored. No dense 2^40 vector is allocated.
 * For N <= 2^20 an independent brute-force sparse evolution of the whole register can
 * cross-check every amplitude.
 */
object ScaleEngine {
    const val REPO_MIN_BITS = 17
    const val REPO_MAX_BITS = 24
    const val MAX_BITS = 34
    const val CROSS_CHECK_MAX_BITS = 20

    val BASE_SOURCE: String = """quantum frontier_sparse_40_131072 {
    qubits 40;
    h 0;
    h 2;
    h 4;
    h 6;
    h 8;
    h 10;
    h 12;
    h 14;
    h 16;
    h 18;
    h 20;
    h 22;
    cx 0 1;
    cx 2 3;
    cx 4 5;
    cx 6 7;
    cx 8 9;
    cx 10 11;
    cx 12 13;
    cx 14 15;
    cx 16 17;
    cx 18 19;
    cx 20 21;
    cx 22 23;
    cx 0 24;
    cx 2 25;
    cx 4 26;
    cx 6 27;
    cx 8 28;
    cx 10 29;
    cx 12 30;
    cx 14 31;
    cx 16 32;
    cx 18 33;
    cx 20 34;
    cx 22 35;
    cx 0 36;
    cx 2 37;
    cx 4 38;
    cx 6 39;
    cp 1.0471975511965976 0 12;
    cp -0.7853981633974483 4 16;
    cp 0.5235987755982988 8 20;
    cp 0.39269908169872414 2 29;
    h 0;
    h 4;
    h 8;
    h 10;
    h 12;
    measure_all;
}
"""
    const val BASE_SOURCE_SHA256 = "a24d8f389850e4a298f611d45ab4c5e953ead59c153777071916ecea73cd5316"

    private val REPO_ADDED = intArrayOf(14, 16, 18, 20, 22, 2, 6)
    private val MOBILE_ADDED = intArrayOf(1, 3, 5, 7, 9, 11, 13, 15, 17, 19)

    fun isRepoWorkload(bits: Int) = bits in REPO_MIN_BITS..REPO_MAX_BITS

    fun addedGates(bits: Int): List<Int> {
        require(bits in REPO_MIN_BITS..MAX_BITS) { "bits must be $REPO_MIN_BITS..$MAX_BITS" }
        val repo = REPO_ADDED.take((bits - REPO_MIN_BITS).coerceAtMost(REPO_ADDED.size))
        val mobile = MOBILE_ADDED.take((bits - REPO_MAX_BITS).coerceAtLeast(0))
        return repo + mobile
    }

    /** Full .sb source of the workload (base circuit with the extra `h` lines before measure_all). */
    fun sourceFor(bits: Int): String {
        val extra = addedGates(bits).joinToString("") { "    h $it;\n" }
        return BASE_SOURCE.replace("    measure_all;\n", extra + "    measure_all;\n")
    }

    enum class Phase(val label: String) {
        FACTORING("Factoring circuit"),
        EVOLVING("Evolving components"),
        ENUMERATING("Enumerating amplitudes"),
        CROSS_CHECKING("Brute-force cross-check"),
        DONE("Done")
    }

    /** Thread-safe progress shared with the UI (polled, so the hot loop never blocks). */
    class Monitor {
        @Volatile var phase: Phase = Phase.FACTORING
        @Volatile var total: Long = 0
        val done = AtomicLong(0)
        @Volatile var cancelled = false
        fun fraction(): Float = if (total <= 0) 0f else (done.get().toDouble() / total).toFloat().coerceIn(0f, 1f)
    }

    class Cancelled : Exception("Cancelled")

    data class ComponentInfo(val qubits: List<Int>, val support: Int)

    data class Result(
        val bits: Int,
        val states: Long,
        val repoWorkload: Boolean,
        val qubits: Int,
        val gates: Int,
        val components: List<ComponentInfo>,
        val enumerated: Long,
        val probabilitySum: Double,
        val maxUniformProbabilityError: Double,
        val passed: Boolean,
        val threads: Int,
        val evolveMillis: Double,
        val enumerateMillis: Double,
        val totalMillis: Double,
        val statesPerSecond: Double,
        val factoredBytes: Long,
        val crossCheckStates: Int?,
        val crossCheckMaxAmplitudeDelta: Double?,
        val crossCheckMillis: Double?,
        val crossCheckNote: String?,
        val sourceSha256: String,
        val factoredStateSha256: String
    )

    private class Comp(val qubits: IntArray, val dense: DoubleArray /* interleaved re,im of 2^k */,
                       val support: IntArray /* local indices with nonzero amplitude */)

    fun run(bits: Int, crossCheck: Boolean, monitor: Monitor = Monitor(),
            threads: Int = Runtime.getRuntime().availableProcessors().coerceIn(1, 16)): Result {
        val t0 = System.nanoTime()
        val source = sourceFor(bits)
        val circuit = QuantumEngine.parseCircuit(source, QuantumEngine.MAX_FRONTIER_QUBITS)
        monitor.phase = Phase.FACTORING

        // 1. Connected components (union-find over two-qubit gates).
        val parent = IntArray(circuit.qubits) { it }
        fun find(a: Int): Int { var x = a; while (parent[x] != x) { parent[x] = parent[parent[x]]; x = parent[x] }; return x }
        for (g in circuit.gates) when (g) {
            is QuantumGate.Cx -> parent[find(g.control)] = find(g.target)
            is QuantumGate.Cp -> parent[find(g.control)] = find(g.target)
            else -> {}
        }
        val groups = (0 until circuit.qubits).groupBy { find(it) }.values.map { it.sorted().toIntArray() }

        // 2. Exact dense evolution per component.
        monitor.phase = Phase.EVOLVING
        val comps = groups.map { qs ->
            require(qs.size <= 20) { "Component of ${qs.size} qubits is too large to factor" }
            evolveComponent(qs, circuit.gates)
        }.filter { it.support.size > 1 || it.qubits.size > 0 }
        val tEvolved = System.nanoTime()
        if (monitor.cancelled) throw Cancelled()

        var states = 1L
        for (c in comps) states *= c.support.size.toLong()

        // 3. Stream every amplitude. Two largest components form the inner table.
        val ordered = comps.sortedBy { it.support.size }
        val innerComps = ordered.takeLast(2)
        val outerComps = ordered.dropLast(2)
        val innerSize = innerComps.fold(1) { acc, c -> acc * c.support.size }
        val innerRe = DoubleArray(innerSize); val innerIm = DoubleArray(innerSize)
        run {
            var n = 0
            val a = innerComps.getOrNull(0); val b = innerComps.getOrNull(1)
            val aSize = a?.support?.size ?: 1; val bSize = b?.support?.size ?: 1
            for (i in 0 until aSize) for (j in 0 until bSize) {
                val (xr, xi) = if (a != null) amp(a, i) else 1.0 to 0.0
                val (yr, yi) = if (b != null) amp(b, j) else 1.0 to 0.0
                innerRe[n] = xr * yr - xi * yi; innerIm[n] = xr * yi + xi * yr; n++
            }
        }
        val outerSizes = outerComps.map { it.support.size }.toIntArray()
        val outerAmps = outerComps.map { c -> DoubleArray(c.support.size * 2).also { arr ->
            for (i in c.support.indices) { val (r, im) = amp(c, i); arr[2 * i] = r; arr[2 * i + 1] = im } } }
        val outerCount = states / innerSize
        val expected = 1.0 / states.toDouble()

        monitor.phase = Phase.ENUMERATING
        monitor.total = states
        monitor.done.set(0)
        val chunks = (threads * 32).toLong().coerceAtMost(outerCount).coerceAtLeast(1)
        val pool = pool(threads)
        val partials: List<DoubleArray>
        try {
            val futures = (0 until chunks).map { c ->
                pool.submit(Callable {
                    val from = outerCount * c / chunks
                    val to = outerCount * (c + 1) / chunks
                    var sum = 0.0; var comp = 0.0; var maxErr = 0.0; var count = 0L
                    var o = from
                    var pending = 0L
                    while (o < to) {
                        if (monitor.cancelled) throw Cancelled()
                        // Decode o into one support index per outer component; prefix product.
                        var r = o; var pr = 1.0; var pi = 0.0
                        for (k in outerSizes.indices) {
                            val sz = outerSizes[k]
                            val idx = (r % sz).toInt(); r /= sz
                            val ar = outerAmps[k][2 * idx]; val ai = outerAmps[k][2 * idx + 1]
                            val nr = pr * ar - pi * ai; pi = pr * ai + pi * ar; pr = nr
                        }
                        var local = 0.0
                        for (j in 0 until innerSize) {
                            val xr = pr * innerRe[j] - pi * innerIm[j]
                            val xi = pr * innerIm[j] + pi * innerRe[j]
                            val p = xr * xr + xi * xi
                            local += p
                            val e = abs(p - expected)
                            if (e > maxErr) maxErr = e
                        }
                        count += innerSize
                        val t = sum + local
                        comp += if (abs(sum) >= abs(local)) (sum - t) + local else (local - t) + sum
                        sum = t
                        o++
                        if (++pending == 1024L) { monitor.done.addAndGet(pending * innerSize); pending = 0L }
                    }
                    monitor.done.addAndGet(pending * innerSize)
                    doubleArrayOf(sum, comp, maxErr, count.toDouble())
                })
            }
            partials = futures.map { it.get() }
        } catch (e: java.util.concurrent.ExecutionException) {
            throw (e.cause ?: e)
        }
        // Deterministic combination in chunk order (Neumaier).
        var total = 0.0; var totalC = 0.0; var maxErr = 0.0; var enumerated = 0L
        for (p in partials) {
            for (v in doubleArrayOf(p[0], p[1])) {
                val t = total + v
                totalC += if (abs(total) >= abs(v)) (total - t) + v else (v - t) + total
                total = t
            }
            if (p[2] > maxErr) maxErr = p[2]
            enumerated += p[3].toLong()
        }
        val probabilitySum = total + totalC
        val tEnumerated = System.nanoTime()

        // 4. Optional independent brute-force cross-check (whole 40-qubit register, no factoring).
        var ccStates: Int? = null; var ccDelta: Double? = null; var ccMillis: Double? = null; var ccNote: String? = null
        if (crossCheck) {
            if (bits > CROSS_CHECK_MAX_BITS) {
                ccNote = "Skipped: brute-force sparse cross-check runs up to 2^$CROSS_CHECK_MAX_BITS states on a phone."
            } else try {
                monitor.phase = Phase.CROSS_CHECKING
                monitor.total = circuit.gates.size.toLong(); monitor.done.set(0)
                val c0 = System.nanoTime()
                var st = SparseState.basis(0L)
                for (g in circuit.gates) {
                    if (monitor.cancelled) throw Cancelled()
                    st = SparseState.apply(st, g, states.toInt(), circuit.qubits)
                    monitor.done.incrementAndGet()
                }
                var worst = 0.0
                st.forEach { key, r, i ->
                    var pr = 1.0; var pi = 0.0
                    for (c in comps) {
                        var local = 0
                        for (b in c.qubits.indices) if ((key ushr c.qubits[b]) and 1L == 1L) local = local or (1 shl b)
                        val ar = c.dense[2 * local]; val ai = c.dense[2 * local + 1]
                        val nr = pr * ar - pi * ai; pi = pr * ai + pi * ar; pr = nr
                    }
                    val d = sqrt((pr - r) * (pr - r) + (pi - i) * (pi - i))
                    if (d > worst) worst = d
                }
                ccStates = st.size; ccDelta = worst
                ccMillis = (System.nanoTime() - c0) / 1e6
                ccNote = if (st.size.toLong() == states && worst <= 1e-12) "PASS" else "MISMATCH"
            } catch (oom: OutOfMemoryError) {
                ccNote = "Skipped: not enough memory on this device for the brute-force cross-check."
            }
        }
        monitor.phase = Phase.DONE

        val passed = enumerated == states && abs(probabilitySum - 1.0) <= 1e-12 &&
            maxErr <= expected * 1e-12 && (ccNote == null || !ccNote.startsWith("MISMATCH"))
        val enumerateMs = (tEnumerated - tEvolved) / 1e6
        return Result(
            bits = bits, states = states, repoWorkload = isRepoWorkload(bits),
            qubits = circuit.qubits, gates = circuit.gates.size,
            components = comps.map { ComponentInfo(it.qubits.toList(), it.support.size) }
                .sortedWith(compareByDescending<ComponentInfo> { it.support }.thenBy { it.qubits.first() }),
            enumerated = enumerated, probabilitySum = probabilitySum,
            maxUniformProbabilityError = maxErr, passed = passed, threads = threads,
            evolveMillis = (tEvolved - t0) / 1e6, enumerateMillis = enumerateMs,
            totalMillis = (System.nanoTime() - t0) / 1e6,
            statesPerSecond = if (enumerateMs > 0) states / (enumerateMs / 1000.0) else 0.0,
            factoredBytes = comps.sumOf { it.dense.size.toLong() * 8 + it.support.size * 4L } + innerSize * 16L,
            crossCheckStates = ccStates, crossCheckMaxAmplitudeDelta = ccDelta,
            crossCheckMillis = ccMillis, crossCheckNote = ccNote,
            sourceSha256 = HashUtil.sha256Hex(source),
            factoredStateSha256 = factoredDigest(comps)
        )
    }

    // Persistent daemon worker pool: no thread start-up cost per run.
    @Volatile private var sharedPool: java.util.concurrent.ExecutorService? = null
    @Volatile private var sharedPoolSize = 0
    @Synchronized private fun pool(threads: Int): java.util.concurrent.ExecutorService {
        val existing = sharedPool
        if (existing != null && sharedPoolSize == threads) return existing
        existing?.shutdown()
        var n = 0
        return Executors.newFixedThreadPool(threads) { r ->
            Thread(r, "sharkbyte-scale-${n++}").apply { isDaemon = true; priority = Thread.NORM_PRIORITY }
        }.also { sharedPool = it; sharedPoolSize = threads }
    }

    private fun amp(c: Comp, supportIndex: Int): Pair<Double, Double> {
        val l = c.support[supportIndex]
        return c.dense[2 * l] to c.dense[2 * l + 1]
    }

    /** Dense exact evolution of the gates that touch [qs] (other gates commute and act elsewhere). */
    private fun evolveComponent(qs: IntArray, gates: List<QuantumGate>): Comp {
        val local = HashMap<Int, Int>().apply { qs.forEachIndexed { i, q -> put(q, i) } }
        val n = 1 shl qs.size
        var v = DoubleArray(2 * n); v[0] = 1.0
        val s2 = 1.0 / sqrt(2.0)
        fun bit(q: Int) = 1 shl local.getValue(q)
        for (g in gates) {
            when (g) {
                is QuantumGate.H -> local[g.target]?.let { _ -> v = pair(v, n, bit(g.target), s2, 0.0, s2, 0.0, s2, 0.0, -s2, 0.0) }
                is QuantumGate.Rx -> local[g.target]?.let { _ ->
                    val c = cos(g.angle / 2); val s = sin(g.angle / 2)
                    v = pair(v, n, bit(g.target), c, 0.0, 0.0, -s, 0.0, -s, c, 0.0) }
                is QuantumGate.Ry -> local[g.target]?.let { _ ->
                    val c = cos(g.angle / 2); val s = sin(g.angle / 2)
                    v = pair(v, n, bit(g.target), c, 0.0, -s, 0.0, s, 0.0, c, 0.0) }
                is QuantumGate.X -> local[g.target]?.let { _ -> v = pair(v, n, bit(g.target), 0.0, 0.0, 1.0, 0.0, 1.0, 0.0, 0.0, 0.0) }
                is QuantumGate.Z -> local[g.target]?.let { _ -> val m = bit(g.target)
                    for (i in 0 until n) if (i and m != 0) { v[2 * i] = -v[2 * i]; v[2 * i + 1] = -v[2 * i + 1] } }
                is QuantumGate.Rz -> local[g.target]?.let { _ -> val m = bit(g.target)
                    val c = cos(g.angle / 2); val sn = sin(g.angle / 2)
                    for (i in 0 until n) { val s = if (i and m != 0) sn else -sn
                        val r = v[2 * i]; val im = v[2 * i + 1]; v[2 * i] = r * c - im * s; v[2 * i + 1] = r * s + im * c } }
                is QuantumGate.Cx -> if (local.containsKey(g.control)) {
                    val c = bit(g.control); val t = bit(g.target)
                    for (i in 0 until n) if (i and c != 0 && i and t == 0) {
                        val j = i or t
                        val r = v[2 * i]; val im = v[2 * i + 1]
                        v[2 * i] = v[2 * j]; v[2 * i + 1] = v[2 * j + 1]; v[2 * j] = r; v[2 * j + 1] = im
                    }
                }
                is QuantumGate.Cp -> if (local.containsKey(g.control)) {
                    val both = bit(g.control) or bit(g.target)
                    val pc = cos(g.angle); val ps = sin(g.angle)
                    for (i in 0 until n) if (i and both == both) {
                        val r = v[2 * i]; val im = v[2 * i + 1]
                        v[2 * i] = r * pc - im * ps; v[2 * i + 1] = r * ps + im * pc
                    }
                }
            }
        }
        val support = (0 until n).filter { v[2 * it] * v[2 * it] + v[2 * it + 1] * v[2 * it + 1] > 1e-30 }.toIntArray()
        return Comp(qs, v, support)
    }

    private fun pair(v: DoubleArray, n: Int, m: Int,
                     ar: Double, ai: Double, br: Double, bi: Double,
                     cr: Double, ci: Double, dr: Double, di: Double): DoubleArray {
        for (i in 0 until n) if (i and m == 0) {
            val j = i or m
            val xr = v[2 * i]; val xi = v[2 * i + 1]; val yr = v[2 * j]; val yi = v[2 * j + 1]
            v[2 * i] = ar * xr - ai * xi + br * yr - bi * yi
            v[2 * i + 1] = ar * xi + ai * xr + br * yi + bi * yr
            v[2 * j] = cr * xr - ci * xi + dr * yr - di * yi
            v[2 * j + 1] = cr * xi + ci * xr + dr * yi + di * yr
        }
        return v
    }

    /** SHA-256 over the exact factored representation (qubits + nonzero amplitudes per component). */
    private fun factoredDigest(comps: List<Comp>): String {
        val sb = StringBuilder()
        for (c in comps.sortedBy { it.qubits.first() }) {
            sb.append("q=").append(c.qubits.joinToString(",")).append(';')
            for (l in c.support) sb.append(l).append(':').append(c.dense[2 * l]).append(',').append(c.dense[2 * l + 1]).append(';')
            sb.append('\n')
        }
        return HashUtil.sha256Hex(sb.toString())
    }
}
