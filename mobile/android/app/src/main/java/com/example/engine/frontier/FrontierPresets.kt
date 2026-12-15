package com.example.engine.frontier

import kotlin.math.PI
import kotlin.random.Random

/**
 * Frontier Lab presets. GHZ and cluster states are analytic controls; they show the engine is right on states
 * with a closed form, not that it can simulate arbitrary circuits. The adversarial preset is expected to stop.
 */
object FrontierPresets {
    class Preset(val id: String, val title: String, val note: String, val source: String, val budget: BudgetPreset)

    enum class BudgetPreset(val label: String, val budget: MpsEngine.Budget) {
        NUMERICAL_128("No truncation · bond ≤ 128", MpsEngine.Budget(128, 512L shl 20, 20_000_000_000L, 120_000, MpsEngine.Policy.NO_TRUNCATION, null)),
        BOUNDED_32("Truncate to 32 · bound ≤ 1e-2", MpsEngine.Budget(32, 512L shl 20, 20_000_000_000L, 120_000, MpsEngine.Policy.TRUNCATE_TO_MAX_BOND, 1e-2)),
        EXPLORE_16("Truncate to 16 · no tolerance", MpsEngine.Budget(16, 512L shl 20, 20_000_000_000L, 120_000, MpsEngine.Policy.TRUNCATE_TO_MAX_BOND, null)),
    }

    private fun bits(r: Random, n: Int) = String(CharArray(n) { if (r.nextBoolean()) '1' else '0' })

    fun ghz(n: Int): String = buildString {
        append("// GHZ control: (|0...0> + |1...1>)/sqrt2, closed form known\nquantum ghz_$n {\n  qubits $n;\n  h 0;\n")
        for (k in 0 until n - 1) append("  cx $k ${k + 1};\n")
        append("  amplitude ${"0".repeat(n)};\n  amplitude ${"1".repeat(n)};\n  amplitude ${"0".repeat(n - 1)}1;\n")
        append("  expect Z0 Z${n - 1};\n  expect ${(0 until n).joinToString(" ") { "X$it" }};\n}\n")
    }

    fun cluster(n: Int): String = buildString {
        val r = Random(n)
        append("// Linear cluster control: H on all, CZ chain; stabilisers Z X Z have expectation 1\nquantum cluster_$n {\n  qubits $n;\n")
        for (k in 0 until n) append("  h $k;\n")
        for (k in 0 until n - 1) append("  cz $k ${k + 1};\n")
        repeat(3) { append("  amplitude ${bits(r, n)};\n") }
        val m = n / 2
        append("  expect X0 Z1;\n  expect Z${m - 1} X$m Z${m + 1};\n  expect Z0;\n}\n")
    }

    /** Connected non-Clifford brickwork: ry/rz on every qubit, T on every third, alternating CZ / CX bricks. */
    fun brick(n: Int, depth: Int, seed: Int): String = buildString {
        val r = Random(seed)
        append("// Connected non-Clifford brickwork, $depth layers, seed $seed\nquantum brick_${n}_d$depth {\n  qubits $n;\n")
        for (layer in 0 until depth) {
            for (q in 0 until n) {
                append("  ry ${(r.nextDouble() * 2 - 1) * PI} $q;\n  rz ${(r.nextDouble() * 2 - 1) * PI} $q;\n")
            }
            for (q in layer % 2 until n step 3) append("  t $q;\n")
            val op = if (layer % 2 == 0) "cz" else "cx"
            for (q in layer % 2 until n - 1 step 2) append("  $op $q ${q + 1};\n")
        }
        append("  amplitude ${"0".repeat(n)};\n")
        repeat(3) { append("  amplitude ${bits(r, n)};\n") }
        val m = n / 2
        append("  expect Z0;\n  expect Z$m Z${m + 1};\n  expect X$m;\n}\n")
    }

    /** Random long-range entangling layers: entanglement grows quickly; expected to exceed the budget. */
    fun adversarial(n: Int, layers: Int, seed: Int): String = buildString {
        val r = Random(seed)
        append("// Adversarial: random long-range entanglers; expected to exceed the budget\nquantum adversarial_$n {\n  qubits $n;\n")
        repeat(layers) {
            for (q in 0 until n) append("  ry ${(r.nextDouble() * 2 - 1) * PI} $q;\n")
            val order = (0 until n).shuffled(r)
            for (i in 0 until n - 1 step 2) append("  cx ${order[i]} ${order[i + 1]};\n")
        }
        append("  amplitude ${"0".repeat(n)};\n  expect Z0;\n}\n")
    }

    val ALL: List<Preset> = listOf(
        Preset("ghz100", "GHZ · 100 qubits", "Control with a closed form", ghz(100), BudgetPreset.NUMERICAL_128),
        Preset("cluster60", "Cluster · 60 qubits", "Control with a closed form", cluster(60), BudgetPreset.NUMERICAL_128),
        Preset("brick50", "Brickwork · 50q · depth 4", "Connected non-Clifford", brick(50, 4, 50_4), BudgetPreset.NUMERICAL_128),
        Preset("brick30d10", "Brickwork · 30q · depth 10", "Entanglement grows with depth", brick(30, 10, 30_10), BudgetPreset.NUMERICAL_128),
        Preset("brick30d14", "Brickwork · 30q · depth 14", "Truncated to bond 32; stops if the bound passes 1e-2", brick(30, 14, 30_14), BudgetPreset.BOUNDED_32),
        Preset("adv30", "Adversarial · 30 qubits", "Expected to exceed the budget", adversarial(30, 10, 30), BudgetPreset.NUMERICAL_128),
    )

    /** One workload of the benchmark suite: the same list runs in the development container and on the phone. */
    class Workload(val id: String, val family: String, val source: String, val budget: BudgetPreset)

    /**
     * The WP8 benchmark suite: analytic controls (GHZ, cluster) and connected brickwork at 20..100 qubits, a depth
     * sweep where bond dimension grows, truncated runs, and adversarial circuits expected to exhaust the budget.
     */
    val BENCHMARK: List<Workload> = buildList {
        val sizes = listOf(20, 30, 40, 50, 60, 100)
        for (n in sizes) add(Workload("ghz_$n", "ghz (control)", ghz(n), BudgetPreset.NUMERICAL_128))
        for (n in sizes) add(Workload("cluster_$n", "cluster (control)", cluster(n), BudgetPreset.NUMERICAL_128))
        for (n in sizes) add(Workload("brick_${n}_d4", "brickwork depth 4", brick(n, 4, n * 10 + 4), BudgetPreset.NUMERICAL_128))
        for (d in listOf(6, 8, 10, 12)) add(Workload("brick_30_d$d", "brickwork depth sweep", brick(30, d, 300 + d), BudgetPreset.NUMERICAL_128))
        add(Workload("brick_30_d14_bounded", "truncated, tolerance 1e-2", brick(30, 14, 314), BudgetPreset.BOUNDED_32))
        add(Workload("brick_30_d14_explore", "truncated, no tolerance", brick(30, 14, 314), BudgetPreset.EXPLORE_16))
        for (n in listOf(20, 30, 40)) add(Workload("adversarial_$n", "adversarial", adversarial(n, 10, n), BudgetPreset.NUMERICAL_128))
    }
}
