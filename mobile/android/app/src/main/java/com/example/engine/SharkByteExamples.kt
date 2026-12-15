package com.example.engine

enum class ComputeMode(val label: String, val badge: String) {
    CLASSICAL("Classical VM", "SharkVM v2"),
    QUANTUM("Quantum (1–6q)", "Dense CPU"),
    HYBRID("Bounded Hybrid", "2–6q Loop"),
    FRONTIER("Frontier30", "Sparse ≤40q")
}

data class BundledExample(
    val id: String,
    val title: String,
    val mode: ComputeMode,
    val source: String
)

object SharkByteExamples {
    val CLASSICAL_HELLO = """
// Bundled example.sb — Classical SharkVM integer arithmetic
let answer = 40 + 2;
print answer;
""".trimIndent()

    val CLASSICAL_DRAWDOWN = """
// Offline fixed-point demo of the IntentSeal soft-wall risk multiplier.
// Inputs: limit 500, drawdown 485, epsilon 30, quantity 5 (ppm integer math).
let scale = 1000000;
let limit = 500;
let current_drawdown = 485;
let epsilon = 30;
let remaining = limit - current_drawdown;
let x = remaining * scale / epsilon;

let multiplier_ppm = scale;
if (x <= 0) {
    multiplier_ppm = 0;
} else {
    if (x >= 6000000) {
        multiplier_ppm = scale;
    } else {
        let x2 = x * x / scale;
        let x4 = x2 * x2 / scale;
        let x6 = x4 * x2 / scale;
        let numerator = 135135 * scale + 17325 * x2 + 378 * x4 + x6;
        let denominator = 135135 * scale + 62370 * x2 + 3150 * x4 + 28 * x6;
        multiplier_ppm = x * numerator / denominator;
        if (multiplier_ppm > scale) {
            multiplier_ppm = scale;
        }
    }
}

let example_quantity = 5;
let scaled_quantity_micro = example_quantity * multiplier_ppm;
print x;
print multiplier_ppm;
print scaled_quantity_micro;
""".trimIndent()

    val CLASSICAL_FUNCTIONS_ARRAYS = """
// SharkVM v0.5 functions, recursion, and bounded heap arrays
fun fib(n) {
    if (n <= 1) {
        return n;
    }
    return fib(n - 1) + fib(n - 2);
}

let table = array(8);
let i = 0;
while (i < 8) {
    table[i] = fib(i + 2);
    print table[i];
    i = i + 1;
}
""".trimIndent()

    val QUANTUM_BELL = """
quantum bell {
    qubits 2;
    shots 1024;
    seed 42;
    h 0;
    cx 0 1;
    measure_all;
}
""".trimIndent()

    val QUANTUM_PHASE_RECOVERY = """
quantum phase_flip_recovery {
    qubits 5;
    shots 1024;
    seed 42;

    // Prepare a relative phase of +pi/3 on q0.
    h 0;
    x 3; cp 1.0471975511965976 3 0; x 3;
    cx 0 1; cx 0 2;
    h 0; h 1; h 2;

    // Inject one phase flip (single Z error on q1).
    z 1;

    // Rotate into repetition basis and record two syndromes.
    h 0; h 1; h 2;
    cx 0 3; cx 1 3;
    cx 1 4; cx 2 4;

    // Recovery: Syndrome q4 q3 = 01 -> flip q0
    x 4;
    h 0; cp 1.5707963267948966 4 0;
    cx 3 4; cp -1.5707963267948966 4 0; cx 3 4;
    cp 1.5707963267948966 3 0; h 0;
    x 4;

    // Syndrome q4 q3 = 11 -> flip q1
    h 1; cp 1.5707963267948966 4 1;
    cx 3 4; cp -1.5707963267948966 4 1; cx 3 4;
    cp 1.5707963267948966 3 1; h 1;

    // Syndrome q4 q3 = 10 -> flip q2
    x 3;
    h 2; cp 1.5707963267948966 4 2;
    cx 3 4; cp -1.5707963267948966 4 2; cx 3 4;
    cp 1.5707963267948966 3 2; h 2;
    x 3;

    // Decode back to |0> on q0
    cx 0 2; cx 0 1;
    cp -1.0471975511965976 1 0;
    x 1; cp -1.0471975511965976 1 0; x 1;
    h 0;
    measure_all;
}
""".trimIndent()

    val QUANTUM_TWO_ERROR_CONTROL = QUANTUM_PHASE_RECOVERY.replace(
        "    // Inject one phase flip (single Z error on q1).\n    z 1;",
        "    // Two-error control: two simultaneous Z errors exceed distance-3 code.\n    z 1; z 2;"
    )

    val HYBRID_ADAPTIVE = """
hybrid adaptive_phase {
    prepare {
        qubits = 2;
        shots = 2048;
        seed = 20261110;
        theta = 2.0943951023931953;
        step = 0.5235987755982988;
        iterations = 4;
    }
    quantum {
        h 0;
        h 1;
        cp theta 0 1;
        h 0;
        h 1;
        measure_all;
    }
    feedback {
        print count_00;
        if (count_00 > count_11) {
            print 1;
        } else {
            print 0;
        }
    }
    update {
        if (count_00 < 1750) {
            theta = theta - step;
        } else {
            theta = theta;
        }
    }
}
""".trimIndent()

    val FRONTIER_GHZ_30 = """
quantum ghz_phase_30 {
    qubits 30;
    shots 4096;
    seed 20261115;
    h 0;
    cx 0 1; cx 1 2; cx 2 3; cx 3 4; cx 4 5;
    cx 5 6; cx 6 7; cx 7 8; cx 8 9; cx 9 10;
    cx 10 11; cx 11 12; cx 12 13; cx 13 14; cx 14 15;
    cx 15 16; cx 16 17; cx 17 18; cx 18 19; cx 19 20;
    cx 20 21; cx 21 22; cx 22 23; cx 23 24; cx 24 25;
    cx 25 26; cx 26 27; cx 27 28; cx 28 29;
    cp 2.0943951023931953 0 14;
    cp 2.0943951023931953 14 29;
    cp 2.0943951023931953 7 22;
    cx 28 29; cx 27 28; cx 26 27; cx 25 26; cx 24 25;
    cx 23 24; cx 22 23; cx 21 22; cx 20 21; cx 19 20;
    cx 18 19; cx 17 18; cx 16 17; cx 15 16; cx 14 15;
    cx 13 14; cx 12 13; cx 11 12; cx 10 11; cx 9 10;
    cx 8 9; cx 7 8; cx 6 7; cx 5 6; cx 4 5;
    cx 3 4; cx 2 3; cx 1 2; cx 0 1;
    h 0;
    measure_all;
}
""".trimIndent()

    val FRONTIER_SPARSE_40 = """
quantum frontier_sparse_40 {
    qubits 40;
    h 0; h 2; h 4; h 6; h 8; h 10;
    h 12; h 14; h 16; h 18; h 20; h 22;
    cx 0 1; cx 2 3; cx 4 5; cx 6 7; cx 8 9; cx 10 11;
    cx 12 13; cx 14 15; cx 16 17; cx 18 19; cx 20 21; cx 22 23;
    cx 0 24; cx 2 25; cx 4 26; cx 6 27; cx 8 28; cx 10 29;
    cx 12 30; cx 14 31; cx 16 32; cx 18 33; cx 20 34; cx 22 35;
    cx 0 36; cx 2 37; cx 4 38; cx 6 39;
    cp 1.0471975511965976 0 12;
    cp -0.7853981633974483 4 16;
    cp 0.5235987755982988 8 20;
    cp 0.39269908169872414 2 29;
    h 0; h 4; h 8; h 10;
    measure_all;
}
""".trimIndent()

    val CLASSICAL_THROUGHPUT = """
// SharkVM throughput: 1.5 million iterations of an integer LCG checksum.
// Executes tens of millions of bounded VM instructions (limit 50,000,000).
let n = 1500000;
let i = 0;
let x = 42;
let sum = 0;
while (i < n) {
    x = (x * 1103515245 + 12345) % 2147483648;
    sum = sum + x % 1000;
    i = i + 1;
}
print x;
print sum;
""".trimIndent()

    /** The repository's million-state workload (2^20 populated states on a 40-qubit register). */
    val FRONTIER_MILLION: String get() = ScaleEngine.sourceFor(20)

    val ALL_EXAMPLES = listOf(
        BundledExample("drawdown", "Drawdown Risk (Padé)", ComputeMode.CLASSICAL, CLASSICAL_DRAWDOWN),
        BundledExample("hello", "Hello 42", ComputeMode.CLASSICAL, CLASSICAL_HELLO),
        BundledExample("fib_arr", "Functions & Arrays", ComputeMode.CLASSICAL, CLASSICAL_FUNCTIONS_ARRAYS),
        BundledExample("throughput", "VM Throughput (1.5M loop)", ComputeMode.CLASSICAL, CLASSICAL_THROUGHPUT),
        BundledExample("bell", "Bell Entanglement", ComputeMode.QUANTUM, QUANTUM_BELL),
        BundledExample("phase_rec", "5q Phase-Flip Recovery", ComputeMode.QUANTUM, QUANTUM_PHASE_RECOVERY),
        BundledExample("phase_fail", "Two-Error Control", ComputeMode.QUANTUM, QUANTUM_TWO_ERROR_CONTROL),
        BundledExample("adaptive", "Adaptive Phase Loop", ComputeMode.HYBRID, HYBRID_ADAPTIVE),
        BundledExample("ghz30", "GHZ Phase 30q", ComputeMode.FRONTIER, FRONTIER_GHZ_30),
        BundledExample("sparse40", "Frontier Sparse 40q", ComputeMode.FRONTIER, FRONTIER_SPARSE_40),
        BundledExample("million", "Million-State 40q", ComputeMode.FRONTIER, FRONTIER_MILLION)
    )

    fun defaultFor(mode: ComputeMode): BundledExample =
        ALL_EXAMPLES.first { it.mode == mode }

    fun forMode(mode: ComputeMode): List<BundledExample> =
        ALL_EXAMPLES.filter { it.mode == mode }
}
