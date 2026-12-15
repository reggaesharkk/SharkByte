package com.example.engine

import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * Sparse quantum state over up to 62 qubits: an open-addressing hash map from basis
 * index (Long) to a complex amplitude, stored in primitive arrays (no boxing). Roughly
 * 10x less memory and much faster than HashMap<Long, Complex> for large supports.
 */
class SparseState(initialCapacity: Int = 16) {
    private var mask = tableSizeFor(initialCapacity) - 1
    var keys = LongArray(mask + 1) { EMPTY }; private set
    var re = DoubleArray(mask + 1); private set
    var im = DoubleArray(mask + 1); private set
    var size = 0; private set

    val capacity: Int get() = mask + 1

    /** Approximate bytes held by the backing arrays (8 + 8 + 8 per slot). */
    val bytes: Long get() = capacity.toLong() * 24L

    fun indexOf(key: Long): Int {
        var i = mix(key) and mask
        while (true) {
            val k = keys[i]
            if (k == key) return i
            if (k == EMPTY) return -1
            i = (i + 1) and mask
        }
    }

    /** Adds (r, i) to the amplitude at [key], inserting it if absent. */
    fun add(key: Long, r: Double, i: Double) {
        if ((size + 1) * 2 > capacity) grow()
        var s = mix(key) and mask
        while (true) {
            val k = keys[s]
            if (k == key) { re[s] += r; im[s] += i; return }
            if (k == EMPTY) { keys[s] = key; re[s] = r; im[s] = i; size++; return }
            s = (s + 1) and mask
        }
    }

    private fun grow() {
        val oldK = keys; val oldR = re; val oldI = im
        mask = (mask + 1) * 2 - 1
        keys = LongArray(mask + 1) { EMPTY }; re = DoubleArray(mask + 1); im = DoubleArray(mask + 1)
        size = 0
        for (s in oldK.indices) if (oldK[s] != EMPTY) add(oldK[s], oldR[s], oldI[s])
    }

    inline fun forEach(action: (key: Long, re: Double, im: Double) -> Unit) {
        val k = keys; val r = re; val i = im
        for (s in k.indices) if (k[s] != EMPTY) action(k[s], r[s], i[s])
    }

    fun normSquared(): Double {
        var sum = 0.0; var c = 0.0
        forEach { _, r, i ->
            val p = r * r + i * i
            val t = sum + p
            c += if (kotlin.math.abs(sum) >= kotlin.math.abs(p)) (sum - t) + p else (p - t) + sum
            sum = t
        }
        return sum + c
    }

    companion object {
        const val EMPTY = -1L
        private const val PRUNE = 1e-30 // |amp|^2 below this is treated as an exact zero

        private fun tableSizeFor(n: Int): Int {
            var c = 16
            while (c < n * 2) c = c shl 1
            return c
        }

        @JvmStatic
        fun mix(key: Long): Int {
            var h = key * -0x61c8864680b583ebL
            h = h xor (h ushr 29)
            return (h xor (h ushr 32)).toInt()
        }

        fun basis(index: Long): SparseState = SparseState().apply { add(index, 1.0, 0.0) }

        /**
         * Applies [gate] and returns the resulting state (may be the same instance for
         * diagonal gates). Throws [QuantumException] with RESOURCE_STOP when the populated
         * support would exceed [supportCap].
         */
        fun apply(state: SparseState, gate: QuantumGate, supportCap: Int, qubits: Int): SparseState {
            when (gate) {
                is QuantumGate.X -> {
                    val m = 1L shl gate.target
                    val next = SparseState(state.size)
                    state.forEach { k, r, i -> next.add(k xor m, r, i) }
                    return next
                }
                is QuantumGate.Cx -> {
                    val c = 1L shl gate.control; val t = 1L shl gate.target
                    val next = SparseState(state.size)
                    state.forEach { k, r, i -> next.add(if ((k and c) != 0L) k xor t else k, r, i) }
                    return next
                }
                is QuantumGate.Z -> {
                    val m = 1L shl gate.target
                    val k = state.keys
                    for (s in k.indices) if (k[s] != EMPTY && (k[s] and m) != 0L) {
                        state.re[s] = -state.re[s]; state.im[s] = -state.im[s]
                    }
                    return state
                }
                is QuantumGate.Cp -> {
                    val both = (1L shl gate.control) or (1L shl gate.target)
                    val pc = cos(gate.angle); val ps = sin(gate.angle)
                    val k = state.keys
                    for (s in k.indices) if (k[s] != EMPTY && (k[s] and both) == both) {
                        val r = state.re[s]; val i = state.im[s]
                        state.re[s] = r * pc - i * ps; state.im[s] = r * ps + i * pc
                    }
                    return state
                }
                is QuantumGate.Rz -> {
                    val m = 1L shl gate.target
                    val c = cos(gate.angle / 2.0); val sn = sin(gate.angle / 2.0)
                    val k = state.keys
                    for (s in k.indices) if (k[s] != EMPTY) {
                        val ps = if ((k[s] and m) != 0L) sn else -sn
                        val r = state.re[s]; val i = state.im[s]
                        state.re[s] = r * c - i * ps; state.im[s] = r * ps + i * c
                    }
                    return state
                }
                is QuantumGate.H, is QuantumGate.Rx, is QuantumGate.Ry -> {
                    val target = when (gate) {
                        is QuantumGate.H -> gate.target
                        is QuantumGate.Rx -> gate.target
                        is QuantumGate.Ry -> gate.target
                        else -> 0
                    }
                    val m = 1L shl target
                    // 2x2 matrix [[a, b], [c, d]] as complex entries
                    val (ar, ai, br, bi) = when (gate) {
                        is QuantumGate.H -> doubleArrayOf(INV_SQRT2, 0.0, INV_SQRT2, 0.0)
                        is QuantumGate.Rx -> doubleArrayOf(cos(gate.angle / 2), 0.0, 0.0, -sin(gate.angle / 2))
                        is QuantumGate.Ry -> doubleArrayOf(cos(gate.angle / 2), 0.0, -sin(gate.angle / 2), 0.0)
                        else -> doubleArrayOf(1.0, 0.0, 0.0, 0.0)
                    }
                    val (cr, ci, dr, di) = when (gate) {
                        is QuantumGate.H -> doubleArrayOf(INV_SQRT2, 0.0, -INV_SQRT2, 0.0)
                        is QuantumGate.Rx -> doubleArrayOf(0.0, -sin(gate.angle / 2), cos(gate.angle / 2), 0.0)
                        is QuantumGate.Ry -> doubleArrayOf(sin(gate.angle / 2), 0.0, cos(gate.angle / 2), 0.0)
                        else -> doubleArrayOf(0.0, 0.0, 1.0, 0.0)
                    }
                    val next = SparseState((state.size * 2).coerceAtMost(supportCap + 1))
                    val k = state.keys
                    for (s in k.indices) {
                        val key = k[s]
                        if (key == EMPTY) continue
                        val low = key and m.inv(); val high = key or m
                        // Process each (low, high) pair exactly once, from whichever member exists first.
                        if (key == high) { if (state.indexOf(low) >= 0) continue }
                        val li = if (key == low) s else state.indexOf(low)
                        val hi = if (key == high) s else state.indexOf(high)
                        val xr = if (li >= 0) state.re[li] else 0.0; val xi = if (li >= 0) state.im[li] else 0.0
                        val yr = if (hi >= 0) state.re[hi] else 0.0; val yi = if (hi >= 0) state.im[hi] else 0.0
                        val nlr = ar * xr - ai * xi + br * yr - bi * yi
                        val nli = ar * xi + ai * xr + br * yi + bi * yr
                        val nhr = cr * xr - ci * xi + dr * yr - di * yi
                        val nhi = cr * xi + ci * xr + dr * yi + di * yr
                        if (nlr * nlr + nli * nli > PRUNE) next.add(low, nlr, nli)
                        if (nhr * nhr + nhi * nhi > PRUNE) next.add(high, nhr, nhi)
                        if (next.size > supportCap) throw QuantumException(
                            "RESOURCE_STOP: Active sparse states exceeded support cap (${"%,d".format(supportCap)}) on $qubits-qubit circuit."
                        )
                    }
                    return next
                }
            }
        }

        private val INV_SQRT2 = 1.0 / sqrt(2.0)
    }
}

