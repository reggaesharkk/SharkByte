// SPDX-License-Identifier: Apache-2.0
//! Isolated research probe. This example is not an installed SharkByte backend.
#![forbid(unsafe_code)]
use std::io::{self, Read, Write};

const REQUEST_MAGIC: &[u8; 4] = b"SBC1";
const TRACE_MAGIC: &[u8; 4] = b"SBT1";
const MAX_QUBITS: u8 = 6;
const MAX_GATES: u8 = 64;
const HEADER: usize = 6;
const PAIR_BYTES: usize = 16;
const MAX_CELLS: usize = 1 << MAX_QUBITS;
const MAX_REQUEST: usize = HEADER + MAX_CELLS * PAIR_BYTES + (MAX_GATES as usize) * 3;
const SIGN: u64 = 1 << 63;
const COEFF: u64 = 0x3fe6_a09e_667f_3bcc;
type Pair = [u64; 2];

fn encode_state(trace: &mut Vec<u8>, state: &[Pair]) {
    for [real, imag] in state {
        trace.extend(real.to_le_bytes());
        trace.extend(imag.to_le_bytes());
    }
}

fn hadamard(a: Pair, b: Pair) -> Result<(Pair, Pair), &'static str> {
    let mut low = [0; 2];
    let mut high = [0; 2];
    let c = f64::from_bits(COEFF);
    for component in 0..2 {
        let x = f64::from_bits(a[component]);
        let y = f64::from_bits(b[component]);
        let sum = x + y;
        let diff = x - y;
        if !sum.is_finite() || !diff.is_finite() {
            return Err("nonfinite H intermediate");
        }
        let p = sum * c;
        let q = diff * c;
        if !p.is_finite() || !q.is_finite() {
            return Err("nonfinite H result");
        }
        low[component] = p.to_bits();
        high[component] = q.to_bits();
    }
    Ok((low, high))
}

fn trace_request(request: &[u8]) -> Result<Vec<u8>, &'static str> {
    if request.len() < HEADER || &request[..4] != REQUEST_MAGIC {
        return Err("invalid SBC1 header");
    }
    let (n, gate_count) = (request[4], request[5]);
    if !(1..=MAX_QUBITS).contains(&n) || gate_count > MAX_GATES {
        return Err("SBC1 limit exceeded");
    }
    let cells = 1usize << n;
    let state_end = HEADER + PAIR_BYTES * cells;
    if request.len() != state_end + 3 * usize::from(gate_count) {
        return Err("noncanonical SBC1 length");
    }
    let mut state = Vec::with_capacity(cells);
    for pair in request[HEADER..state_end].chunks_exact(PAIR_BYTES) {
        let (mut real, mut imag) = ([0; 8], [0; 8]);
        real.copy_from_slice(&pair[..8]);
        imag.copy_from_slice(&pair[8..]);
        let words = [u64::from_le_bytes(real), u64::from_le_bytes(imag)];
        if !words.iter().all(|word| f64::from_bits(*word).is_finite()) {
            return Err("nonfinite SBC1 initial word");
        }
        state.push(words);
    }
    let mut trace = Vec::with_capacity(HEADER + PAIR_BYTES * cells * (usize::from(gate_count) + 1));
    trace.extend(TRACE_MAGIC);
    trace.extend([n, gate_count]);
    encode_state(&mut trace, &state);
    for gate in request[state_end..].chunks_exact(3) {
        let (op, a, b) = (gate[0], gate[1], gate[2]);
        if !matches!(op, b'x' | b'z' | b'c' | b'h') {
            return Err("unsupported SBC1 operation");
        }
        if a >= n || (op == b'c' && (b >= n || a == b)) || (op != b'c' && b != 0) {
            return Err("invalid SBC1 gate operands");
        }
        let bit = 1usize << a;
        match op {
            b'x' | b'h' => {
                for i in 0..cells {
                    if i & bit == 0 {
                        let j = i | bit;
                        if op == b'x' {
                            state.swap(i, j);
                        } else {
                            (state[i], state[j]) = hadamard(state[i], state[j])?;
                        }
                    }
                }
            }
            b'z' => {
                for (i, pair) in state.iter_mut().enumerate() {
                    if i & bit != 0 {
                        pair[0] ^= SIGN;
                        pair[1] ^= SIGN;
                    }
                }
            }
            b'c' => {
                let toggle = 1usize << b;
                for i in 0..cells {
                    if i & bit != 0 && i & toggle == 0 {
                        state.swap(i, i | toggle);
                    }
                }
            }
            _ => unreachable!("opcode already validated"),
        }
        encode_state(&mut trace, &state);
    }
    Ok(trace)
}

fn main() -> io::Result<()> {
    let mut request = Vec::with_capacity(MAX_REQUEST + 1);
    io::stdin()
        .lock()
        .take((MAX_REQUEST + 1) as u64)
        .read_to_end(&mut request)?;
    // No successful prefix bytes are emitted on refusal, including late overflow.
    let trace = trace_request(&request).map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;
    io::stdout().lock().write_all(&trace)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn small(cells: &[Pair], gates: &[&[u8; 3]]) -> Vec<u8> {
        let mut request = b"SBC1".to_vec();
        request.extend([1, gates.len() as u8]);
        encode_state(&mut request, cells);
        for gate in gates {
            request.extend(gate.iter());
        }
        request
    }

    #[test]
    fn z_preserves_both_sign_bits_and_x_moves_the_pair() {
        let request = small(&[[1.0f64.to_bits(), 0], [0, 0]], &[b"z\0\0", b"x\0\0"]);
        let trace = trace_request(&request).unwrap();
        let negative_zero = SIGN.to_le_bytes();
        for offset in [HEADER + 3 * 16, HEADER + 4 * 16] {
            assert_eq!(&trace[offset..offset + 8], &negative_zero);
            assert_eq!(&trace[offset + 8..offset + 16], &negative_zero);
        }
    }

    #[test]
    fn h_refuses_overflow_at_intermediate_not_output() {
        let max = f64::MAX.to_bits();
        let request = small(&[[max, 0], [max, 0]], &[b"h\0\0"]);
        assert_eq!(trace_request(&request), Err("nonfinite H intermediate"));
    }

    #[test]
    fn refuses_malformed_requests_and_nonfinite_input() {
        let mut missing = small(&[[0, 0], [0, 0]], &[b"x\0\0"]);
        missing.pop();
        assert!(trace_request(&missing).is_err());
        let mut trailing = small(&[[0, 0], [0, 0]], &[]);
        trailing.push(0);
        assert!(trace_request(&trailing).is_err());
        assert!(trace_request(&small(&[[f64::NAN.to_bits(), 0], [0, 0]], &[])).is_err());
        assert!(trace_request(&small(&[[0, 0], [0, 0]], &[b"x\0\x01"])).is_err());
        assert!(trace_request(&small(&[[0, 0], [0, 0]], &[b"r\0\0"])).is_err());
    }
}
