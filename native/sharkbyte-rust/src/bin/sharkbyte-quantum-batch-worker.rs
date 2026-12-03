// SPDX-License-Identifier: Apache-2.0
#![forbid(unsafe_code)]

use sharkbyte_quantum_worker::{simulate, MAX_REQUEST};
use std::io::{self, Read, Write};
use std::time::{Duration, Instant};

const MAGIC: &[u8; 4] = b"SBB2";
const MAX_FRAMES: usize = 1_000;
const MAX_BATCH_REQUEST: usize = 6 + MAX_FRAMES * (4 + MAX_REQUEST);
const MAX_STATE_VISITS: usize = 16_384_000;

fn take<'a>(source: &mut &'a [u8], count: usize) -> Result<&'a [u8], &'static str> {
    if count > source.len() {
        return Err("truncated SBB2 request");
    }
    let (value, rest) = source.split_at(count);
    *source = rest;
    Ok(value)
}

fn take_u16(source: &mut &[u8]) -> Result<usize, &'static str> {
    let raw = take(source, 2)?;
    Ok(usize::from(u16::from_le_bytes([raw[0], raw[1]])))
}

fn add_u16(result: &mut Vec<u8>, value: usize) -> Result<(), &'static str> {
    let value = u16::try_from(value).map_err(|_| "SBB2 field overflow")?;
    result.extend_from_slice(&value.to_le_bytes());
    Ok(())
}

fn batch_response(mut source: &[u8]) -> Result<Vec<u8>, &'static str> {
    let batch_start = Instant::now();
    if source.len() > MAX_BATCH_REQUEST {
        return Err("oversized SBB2 request");
    }
    if take(&mut source, 4)? != MAGIC {
        return Err("invalid SBB2 magic");
    }
    let count = take_u16(&mut source)?;
    if !(1..=MAX_FRAMES).contains(&count) {
        return Err("invalid SBB2 record count");
    }

    let mut frames = Vec::with_capacity(count);
    let mut visits = 0_usize;
    let mut response_size = 6_usize;
    for expected_index in 0..count {
        if take_u16(&mut source)? != expected_index {
            return Err("invalid SBB2 frame index");
        }
        let request_size = take_u16(&mut source)?;
        if !(5..=MAX_REQUEST).contains(&request_size) {
            return Err("invalid SBB2 frame length");
        }
        let request = take(&mut source, request_size)?;

        // Validate the dimensions before counting work or allocating a state;
        // the shared simulator separately validates all SBQ1 gate operands.
        if &request[..4] != b"SBQ1" || (request_size - 5) % 3 != 0 {
            return Err("invalid nested SBQ1 request");
        }
        let n = request[4];
        if !(1..=6).contains(&n) {
            return Err("invalid nested qubit count");
        }
        let state_count = 1_usize << n;
        let gate_count = ((request_size - 5) / 3).max(1);
        visits = visits
            .checked_add(state_count * gate_count)
            .filter(|total| *total <= MAX_STATE_VISITS)
            .ok_or("SBB2 aggregate work limit exceeded")?;
        response_size = response_size
            .checked_add(6 + request_size + state_count * 8)
            .ok_or("SBB2 response size overflow")?;
        frames.push(request);
    }
    if !source.is_empty() {
        return Err("trailing SBB2 request bytes");
    }

    let mut result = Vec::with_capacity(response_size);
    result.extend_from_slice(MAGIC);
    add_u16(&mut result, count)?;
    for (index, request) in frames.into_iter().enumerate() {
        let started = Instant::now();
        let state = simulate(request)?;
        if started.elapsed() >= Duration::from_secs(5)
            || batch_start.elapsed() >= Duration::from_secs(30)
        {
            return Err("SBB2 computation deadline exceeded");
        }
        add_u16(&mut result, index)?;
        add_u16(&mut result, request.len())?;
        result.extend_from_slice(request);
        add_u16(&mut result, state.len() * 8)?;
        for amplitude in state {
            result.extend_from_slice(&amplitude.to_le_bytes());
        }
    }
    Ok(result)
}

fn run() -> Result<(), Box<dyn std::error::Error>> {
    let mut request = Vec::new();
    io::stdin()
        .lock()
        .take((MAX_BATCH_REQUEST + 1) as u64)
        .read_to_end(&mut request)?;

    // Buffer at most 6 + 1000*(6+773+512) logical bytes and flush once.
    // No partial result is published for a malformed later input frame.
    let response = batch_response(&request)
        .map_err(|error| io::Error::new(io::ErrorKind::InvalidData, error))?;
    let mut stdout = io::stdout().lock();
    stdout.write_all(&response)?;
    stdout.flush()?;
    Ok(())
}

fn main() {
    if let Err(error) = run() {
        eprintln!("SharkByte Rust batch worker: {error}");
        std::process::exit(1);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn batch(frames: &[&[u8]]) -> Vec<u8> {
        let mut request = MAGIC.to_vec();
        add_u16(&mut request, frames.len()).unwrap();
        for (i, payload) in frames.iter().enumerate() {
            add_u16(&mut request, i).unwrap();
            add_u16(&mut request, payload.len()).unwrap();
            request.extend_from_slice(payload);
        }
        request
    }

    #[test]
    fn response_binds_order_exact_payload_and_state_bytes() {
        let inputs: &[&[u8]] = &[b"SBQ1\x02h\x00\x00c\x00\x01", b"SBQ1\x01x\x00\x00"];
        let response = batch_response(&batch(inputs)).unwrap();
        let mut source = response.as_slice();
        assert_eq!(take(&mut source, 4).unwrap(), MAGIC);
        assert_eq!(take_u16(&mut source).unwrap(), 2);
        for (i, request) in inputs.iter().enumerate() {
            assert_eq!(take_u16(&mut source).unwrap(), i);
            assert_eq!(take_u16(&mut source).unwrap(), request.len());
            assert_eq!(take(&mut source, request.len()).unwrap(), *request);
            let expected = simulate(request).unwrap();
            assert_eq!(take_u16(&mut source).unwrap(), expected.len() * 8);
            for value in expected {
                assert_eq!(take(&mut source, 8).unwrap(), value.to_le_bytes());
            }
        }
        assert!(source.is_empty());
    }

    #[test]
    fn rejects_truncation_bad_index_and_trailing_bytes() {
        let mut request = batch(&[b"SBQ1\x01", b"SBQ1\x01"]);
        for end in 0..request.len() {
            assert!(batch_response(&request[..end]).is_err(), "prefix {end}");
        }
        request.push(0);
        assert_eq!(
            batch_response(&request).unwrap_err(),
            "trailing SBB2 request bytes"
        );
        request.pop();
        request[15] = 0; // Second index must be 1, not a duplicate of 0.
        assert_eq!(
            batch_response(&request).unwrap_err(),
            "invalid SBB2 frame index"
        );
    }

    #[test]
    fn rejects_container_and_nested_limits() {
        assert!(batch_response(&vec![0; MAX_BATCH_REQUEST + 1]).is_err());
        assert!(batch_response(b"SBB1\x01\x00").is_err());
        assert!(batch_response(b"SBB2\x00\x00").is_err());
        assert!(batch_response(b"SBB2\xe9\x03").is_err());
        assert!(batch_response(b"SBB2\x01\x00\x00\x00\x06\x03").is_err());
        for bad in [
            &b"SBQ0\x01"[..],
            b"SBQ1\x07",
            b"SBQ1\x01x",
            b"SBQ1\x01r\x00\x00",
            b"SBQ1\x02c\x00\x00",
        ] {
            assert!(batch_response(&batch(&[b"SBQ1\x01", bad])).is_err());
        }
    }

    #[test]
    fn accepts_exact_frame_count_request_size_and_work_limits() {
        let mut payload = b"SBQ1\x06".to_vec();
        for _ in 0..sharkbyte_quantum_worker::MAX_GATES {
            payload.extend_from_slice(b"x\x05\x00");
        }
        let frames = vec![payload.as_slice(); MAX_FRAMES];
        let request = batch(&frames);
        assert_eq!(request.len(), MAX_BATCH_REQUEST);
        let response = batch_response(&request).unwrap();
        assert_eq!(response.len(), 6 + MAX_FRAMES * (6 + MAX_REQUEST + 512));
    }
}
