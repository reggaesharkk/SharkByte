// SPDX-License-Identifier: Apache-2.0
#![forbid(unsafe_code)]
use std::io::{self, Read, Write};

use sharkbyte_quantum_worker::{simulate, MAX_REQUEST};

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
    use sharkbyte_quantum_worker::MAX_GATES;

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
