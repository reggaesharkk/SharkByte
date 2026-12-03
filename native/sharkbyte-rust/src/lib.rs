// SPDX-License-Identifier: Apache-2.0
#![forbid(unsafe_code)]

pub const MAX_GATES: usize = 256;
pub const MAX_REQUEST: usize = 5 + 3 * MAX_GATES;

/// Decode a bounded SBQ1 request and run the existing real-amplitude simulator.
pub fn simulate(request: &[u8]) -> Result<Vec<f64>, &'static str> {
    if !(5..=MAX_REQUEST).contains(&request.len())
        || &request[..4] != b"SBQ1"
        || (request.len() - 5) % 3 != 0
    {
        return Err("invalid SBQ1 request");
    }
    let n = request[4];
    if !(1..=6).contains(&n) {
        return Err("invalid qubit count");
    }
    let mut state = vec![0.0; 1 << n];
    state[0] = 1.0;
    // Exact binary64 value of Python's 1.0 / math.sqrt(2.0).
    let h_coeff = f64::from_bits(0x3fe6_a09e_667f_3bcc);
    for gate in request[5..].chunks_exact(3) {
        let (op, q, target) = (gate[0], gate[1], gate[2]);
        if q >= n || (op == b'c' && (target >= n || target == q))
            || (op != b'c' && target != 0)
        {
            return Err("invalid qubit operand");
        }
        let mask = 1 << q;
        match op {
            b'x' | b'h' => {
                for low in 0..state.len() {
                    if low & mask == 0 {
                        let high = low | mask;
                        if op == b'x' {
                            state.swap(low, high);
                        } else {
                            let (a, b) = (state[low], state[high]);
                            state[low] = (a + b) * h_coeff;
                            state[high] = (a - b) * h_coeff;
                        }
                    }
                }
            }
            b'z' => {
                for (i, amplitude) in state.iter_mut().enumerate() {
                    if i & mask != 0 {
                        *amplitude = -*amplitude;
                    }
                }
            }
            b'c' => {
                let other = 1 << target;
                for low in 0..state.len() {
                    if low & mask != 0 && low & other == 0 {
                        state.swap(low, low | other);
                    }
                }
            }
            _ => return Err("unknown gate"),
        }
    }
    Ok(state)
}
