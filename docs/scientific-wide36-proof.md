# V36 bounded arithmetic contract: mathematical proof

Scope: mathematical algorithms, not a machine-code proof or a performance theorem. All integer widths w in the admitted set {128,256,512,1024,2048,4096}, all n in [1,65536], all signed operands, each independently batched row.

1. Signed representation: let B=2^64, K=w/64, and X=sum(x_i B^i). With top sign bit s, the represented integer is X-s B^K. Magnitude conversion uses the identity ~X+1=B^K-X modulo B^K, including the minimum negative value. Thus each operand magnitude is at most 2^(w-1).

2. Result width: each |a_i b_i| <=2^(2w-2). By the triangle inequality, the absolute dot sum is at most n*2^(2w-2) <=2^(2w+14). The same bound holds separately for the positive and negative accumulators. A signed 2w+64-bit result has range [-2^(2w+63),2^(2w+63)-1], so the exact integer fits. Modular subtraction of the two nonnegative accumulators therefore decodes uniquely to the mathematical signed answer.

3. Schoolbook/fused arithmetic: write operands as sums of limbs times B^i. Distributivity gives the pairwise product sum. Each multiply-add intermediate is <=(B-1)^2+2(B-1)=B^2-1, so it fits an unsigned 128-bit word. Splitting into remainder and quotient by B is exact. Propagating the carry preserves the encoded integer. Fused accumulation removes leading zero limbs and skips zero multiplicands; those terms equal zero, so the sum is unchanged. The bound in (2) prevents overflow of the full positive/negative accumulator.

4. Karatsuba: let q=B^(K/2), a=a0+q*a1 and b=b0+q*b1. Set z0=a0*b0, z2=a1*b1 and d=(a1-a0)*(b1-b0). Expanding gives z0+z2-d=a0*b1+a1*b0. Therefore a*b=z0+q*(z0+z2-d)+q^2*z2. The middle term is nonnegative and <2*q^2, so K+1 limbs suffice. Magnitude-based signed difference exactly represents d; add/subtract implements the identity. Since each recursive argument has half the limbs, induction from exact schoolbook leaves proves the recursive integer algorithm for every admitted K.

5. Alternative base-32 replay: represent each signed operand in radix 2^32, with sign adjustment of the top digit. There are D=w/32<=128 digits. Each convolution diagonal sums at most n*D products of absolute value <=(2^32-1)^2, so magnitude <2^87, well within signed 128-bit capacity. Carry normalization uses Euclidean quotient and remainder; the residue equals the exact sum modulo 2^(2w+64). Part (2) proves unique signed decoding. The benchmark also calls the external GMP mpz implementation separately when present.

6. GPU digit reconstruction: a radix-2^16 signed digit has magnitude <=65535. Every matrix cell is an integer sum with absolute partial sums <=n*65535^2<2^48. In binary64, exact integer products and sums in this range are representable (assuming the implementation performs those binary64 operations, not lower-precision approximations). Each diagonal has at most 256 terms, so its absolute magnitude <2^56; carry remains well within signed 64-bit range. Radix normalization and (2) give the same signed integer.

7. Receipt boundary: recomputation must equal the candidate bytes and request/result metadata must match the expected request. This supports equality under the stated execution trust assumptions; hashes are not signatures, proofs of execution, or policy authorization.

The proofs above concern ideal arithmetic and explicit machine-word bounds. The C++/Rust/GPU implementations are tested, not formally refined to the mathematical definitions or kernel checked. Hardware faults, compiler behavior, ABI correctness, and implementation correctness are distinct assumptions. Timings cannot prove universal speed superiority. The Lean candidate records two foundational algebraic identities, not verified source correspondence.
