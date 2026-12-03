// SPDX-License-Identifier: Apache-2.0
#![forbid(unsafe_code)]
use std::io::{self, Read, Write};

const MAX_GATES: usize = 256;
const MAX_REQUEST: usize = 5 + 3 * MAX_GATES;

fn simulate(request: &[u8]) -> Result<Vec<f64>, &'static str> {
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

fn run() -> Result<(), Box<dyn std::error::Error>> {
    let mut request = Vec::new();
    io::stdin()
        .lock()
        .take((MAX_REQUEST + 1) as u64)
        .read_to_end(&mut request)?;
    let state = simulate(&request)
        .map_err(|err| io::Error::new(io::ErrorKind::InvalidData, err))?;
    let mut output = io::stdout().lock();
    for amplitude in state {
        output.write_all(&amplitude.to_le_bytes())?;
    }
    output.flush()?;
    Ok(())
}

fn main() {
    if let Err(error) = run() {
        eprintln!("SharkByte Rust worker: {error}");
        std::process::exit(1);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bell_and_phase() {
        let state = simulate(b"SBQ1\x02h\x00\x00c\x00\x01z\x01\x00").unwrap();
        let h = f64::from_bits(0x3fe6_a09e_667f_3bcc);
        assert_eq!(state, [h, 0.0, 0.0, -h]);
        assert_eq!(simulate(b"SBQ1\x01x\x00\x00").unwrap(), [0.0, 1.0]);
    }

    #[test]
    fn rejects_invalid_requests() {
        let bad: &[&[u8]] = &[
            b"", b"SBQ0\x02", b"SBQ1\x00", b"SBQ1\x07", b"SBQ1\x02h",
            b"SBQ1\x02r\x00\x00", b"SBQ1\x02c\x00\x00",
            b"SBQ1\x02x\x00\x01", b"SBQ1\x02c\x00\x02",
        ];
        for request in bad {
            assert!(simulate(request).is_err());
        }
        let mut request = b"SBQ1\x06".to_vec();
        for _ in 0..MAX_GATES {
            request.extend(b"x\x05\x00");
        }
        assert_eq!(simulate(&request).unwrap()[0], 1.0);
        request.extend(b"x\x05\x00");
        assert!(simulate(&request).is_err());
    }
}
