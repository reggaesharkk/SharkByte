package com.example.engine.frontier

import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.sqrt

/**
 * Singular value decomposition A = U S V^H of a complex m x n matrix by one-sided (Hestenes) Jacobi
 * rotations. Matrices are column-major with separate real and imaginary arrays.
 *
 * One-sided Jacobi is used because it is short, has no external dependency, and computes small singular
 * values to high relative accuracy, which matters when the engine decides what is a numerical zero.
 */
object ComplexSvd {
    const val MAX_SWEEPS = 60
    private const val EPS = 2.220446049250313e-16
    const val NEGLIGIBLE = 1e-100
    /** Columns count as orthogonal when |a^H b| <= tol(m) * ||a|| ||b||. The inner product itself carries a
     *  rounding error of about m * EPS * ||a|| ||b||, so a fixed tolerance below that may never be met. */
    fun tolerance(m: Int): Double = maxOf(1e-15, 4.0 * m * EPS)

    class Result(
        val m: Int, val n: Int, val p: Int,
        val uRe: DoubleArray, val uIm: DoubleArray,   // m x p, columns for nonzero s are orthonormal
        val s: DoubleArray,                            // p values, descending
        val vRe: DoubleArray, val vIm: DoubleArray,   // n x p, orthonormal columns
        val sweeps: Int,
        val work: Long,                                // complex multiply-adds performed
    )

    class NoConvergence(message: String) : Exception(message)

    fun svd(m: Int, n: Int, aRe: DoubleArray, aIm: DoubleArray, check: () -> Unit = {}): Result {
        if (m >= n) return tall(m, n, aRe.copyOf(m * n), aIm.copyOf(m * n), check)
        // A^H = U' S V'^H  =>  A = V' S U'^H.
        val hRe = DoubleArray(n * m); val hIm = DoubleArray(n * m)
        for (j in 0 until n) for (i in 0 until m) { hRe[j + i * n] = aRe[i + j * m]; hIm[j + i * n] = -aIm[i + j * m] }
        val r = tall(n, m, hRe, hIm, check)
        return Result(m, n, r.p, r.vRe, r.vIm, r.s, r.uRe, r.uIm, r.sweeps, r.work)
    }

    /** m >= n. W starts as A and V as the identity; rotations keep A = W V^H until W's columns are orthogonal. */
    private fun tall(m: Int, n: Int, wRe: DoubleArray, wIm: DoubleArray, check: () -> Unit): Result {
        val vRe = DoubleArray(n * n); val vIm = DoubleArray(n * n)
        for (j in 0 until n) vRe[j + j * n] = 1.0
        val tol = tolerance(m)
        // Rotations preserve the Frobenius norm. Columns below NEGLIGIBLE * ||A||_F are left alone: they sit far
        // below the engine's 1e-12 floor, and rotating denormal noise is what made the test never pass.
        var fro2 = 0.0
        for (i in 0 until m * n) fro2 += wRe[i] * wRe[i] + wIm[i] * wIm[i]
        val tiny = NEGLIGIBLE * sqrt(fro2)
        var work = 0L
        var sweeps = 0
        var converged = n < 2
        while (!converged) {
            if (sweeps == MAX_SWEEPS) throw NoConvergence("Jacobi SVD did not converge in $MAX_SWEEPS sweeps (${m}x$n)")
            sweeps++
            check()
            var rotated = false
            for (p in 0 until n - 1) {
                val op = p * m
                for (q in p + 1 until n) {
                    val oq = q * m
                    var alpha = 0.0; var beta = 0.0; var gr = 0.0; var gi = 0.0
                    for (i in 0 until m) {
                        val ar = wRe[op + i]; val ai = wIm[op + i]; val br = wRe[oq + i]; val bi = wIm[oq + i]
                        alpha += ar * ar + ai * ai
                        beta += br * br + bi * bi
                        gr += ar * br + ai * bi      // conj(a) * b
                        gi += ar * bi - ai * br
                    }
                    work += 3L * m
                    val g = hypot(gr, gi)
                    val na = sqrt(alpha); val nb = sqrt(beta)
                    // sqrt(alpha) * sqrt(beta), not sqrt(alpha * beta): the product can underflow to zero.
                    if (g == 0.0 || na <= tiny || nb <= tiny || g <= tol * na * nb) continue
                    rotated = true
                    val er = gr / g; val ei = gi / g                      // e^{i phi}
                    val zeta = (beta - alpha) / (2 * g)
                    val t = (if (zeta >= 0) 1.0 else -1.0) / (abs(zeta) + sqrt(1 + zeta * zeta))
                    val c = 1 / sqrt(1 + t * t)
                    val s = c * t
                    rotate(wRe, wIm, op, oq, m, er, ei, c, s)
                    rotate(vRe, vIm, p * n, q * n, n, er, ei, c, s)
                    work += 2L * (m + n)
                }
            }
            converged = !rotated
        }
        // Column norms are the singular values; sort them in descending order.
        val norms = DoubleArray(n) { j -> var acc = 0.0; for (i in 0 until m) { val r = wRe[j * m + i]; val im = wIm[j * m + i]; acc += r * r + im * im }; sqrt(acc) }
        val order = (0 until n).sortedByDescending { norms[it] }
        val uRe = DoubleArray(m * n); val uIm = DoubleArray(m * n)
        val sv = DoubleArray(n)
        val vR = DoubleArray(n * n); val vI = DoubleArray(n * n)
        for ((k, j) in order.withIndex()) {
            val sj = norms[j]
            sv[k] = sj
            if (sj > 0) for (i in 0 until m) { uRe[k * m + i] = wRe[j * m + i] / sj; uIm[k * m + i] = wIm[j * m + i] / sj }
            for (i in 0 until n) { vR[k * n + i] = vRe[j * n + i]; vI[k * n + i] = vIm[j * n + i] }
        }
        return Result(m, n, n, uRe, uIm, sv, vR, vI, sweeps, work + m.toLong() * n)
    }

    /** [a, b] <- [c a - s e^{-i phi} b, s a + c e^{-i phi} b]: a unitary column rotation. */
    private fun rotate(re: DoubleArray, im: DoubleArray, op: Int, oq: Int, len: Int, er: Double, ei: Double, c: Double, s: Double) {
        for (i in 0 until len) {
            val ar = re[op + i]; val ai = im[op + i]
            val qr = re[oq + i]; val qi = im[oq + i]
            val br = qr * er + qi * ei; val bi = qi * er - qr * ei   // b * e^{-i phi}
            re[op + i] = c * ar - s * br; im[op + i] = c * ai - s * bi
            re[oq + i] = s * ar + c * br; im[oq + i] = s * ai + c * bi
        }
    }
}
